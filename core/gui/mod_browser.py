import threading

import customtkinter as ctk

from ..mod_sources.curseforge import CurseForgeClient, MissingApiKey
from ..mod_sources.modrinth import ModrinthClient
from ..mods import ModsManager
from ..sysutil import describe_error
from . import theme
from .theme import font
from .util import alive, bridge, make_modal
from .widgets import chip, entry, ghost_button, label, option_menu, primary_button


class ModBrowserDialog(ctk.CTkToplevel):
    def __init__(self, master, app, game_version: str, use_fabric: bool):
        super().__init__(master, fg_color=theme.BG)
        self.title("Buscar mods · Modrinth / CurseForge")
        make_modal(self, master, 860, 640)
        self.app = app
        self.cfg = app.config_data  
        self.game_version, self.use_fabric = game_version, use_fabric
        self.manager = ModsManager(self.cfg)
        self.modrinth = ModrinthClient()
        self.curseforge = CurseForgeClient(api_key=self.cfg.get("curseforge_api_key") or None)
        self._token = 0  

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=18, pady=(18, 6))
        self.query = entry(top, placeholder_text="Buscar mods (p. ej. sodium, lithium, iris)…")
        self.query.pack(side="left", fill="x", expand=True)
        self.query.bind("<Return>", lambda _e: self._search())
        self.source = option_menu(top, values=["Modrinth", "CurseForge"], width=130)
        self.source.pack(side="left", padx=8)
        primary_button(top, "Buscar", self._search, width=100).pack(side="left")
        label(self, f"Minecraft {game_version}  ·  {'Fabric' if use_fabric else 'Cualquier loader (activa Fabric para filtrar)'}",
              12, color=theme.MUTED, anchor="w").pack(fill="x", padx=20, pady=(0, 6))
        self.list = ctk.CTkScrollableFrame(self, fg_color=theme.PANEL, border_width=1, border_color=theme.BORDER,
                                           corner_radius=14, scrollbar_button_color=theme.BORDER)
        self.list.pack(fill="both", expand=True, padx=18, pady=6)
        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(fill="x", padx=18, pady=(6, 16))
        self.status = label(bottom, "", 12, color=theme.MUTED)
        self.status.pack(side="left")
        ghost_button(bottom, "Cerrar", self.destroy, width=100).pack(side="right")
        self.after(200, self.query.focus_set)

    def _say(self, text: str, color: str = theme.MUTED):
        if alive(self):
            self.status.configure(text=text, text_color=color)

    def _clear(self):
        for child in self.list.winfo_children():
            child.destroy()

    def _search(self):
        text = self.query.get().strip()
        if not text:
            return
        self._token += 1
        token, source = self._token, self.source.get()
        self._say("Buscando…", theme.INFO)
        self._clear()

        def worker():
            try:
                if source == "Modrinth":
                    data = self.modrinth.search(text, self.game_version, "fabric" if self.use_fabric else None, limit=25)
                    rows = [{"title": h.get("title") or h.get("slug"), "desc": h.get("description") or "",
                             "downloads": h.get("downloads", 0), "ref": h} for h in data.get("hits") or []]
                else:
                    data = self.curseforge.search(text, self.game_version, 4 if self.use_fabric else None, page_size=25)
                    rows = [{"title": m.get("name") or "", "desc": m.get("summary") or "",
                             "downloads": m.get("downloadCount", 0), "ref": m} for m in (data.get("data") or [])]
            except MissingApiKey as exc:
                bridge.post(self._results, token, source, [], str(exc), theme.WARNING)
                return
            except Exception as exc:  
                bridge.post(self._results, token, source, [], f"Error: {describe_error(exc)}", theme.DANGER)
                return
            bridge.post(self._results, token, source, rows, "", theme.MUTED)

        threading.Thread(target=worker, daemon=True).start()

    def _results(self, token, source, rows, message, color):
        if token != self._token or not alive(self):
            return
        self._clear()
        if message:
            self._say(message, color)
            return
        self._say(f"{len(rows)} resultados" if rows else "Sin resultados")
        if not rows:
            label(self.list, "Sin resultados", 13, color=theme.MUTED).pack(pady=30)
        for row in rows:
            self._row(source, row)

    def _row(self, source, row):
        frame = ctk.CTkFrame(self.list, fg_color=theme.PANEL_ALT, corner_radius=10)
        frame.pack(fill="x", pady=3, padx=4)
        text = ctk.CTkFrame(frame, fg_color="transparent")
        text.pack(side="left", fill="x", expand=True, padx=12, pady=8)
        label(text, row["title"], 14, "bold", anchor="w").pack(fill="x")
        label(text, row["desc"][:110], 12, color=theme.MUTED, anchor="w").pack(fill="x")
        chip(frame, f"{row['downloads']:,} descargas".replace(",", "."), theme.DIM).pack(side="left", padx=6)
        primary_button(frame, "Descargar", lambda r=row["ref"]: self._download(source, r), width=104, height=32).pack(side="right", padx=10)

    def _download(self, source, ref):
        self._say("Descargando…", theme.INFO)

        def worker():
            try:
                if source == "Modrinth":
                    loader = "fabric" if self.use_fabric else None
                    best = self.modrinth.pick_best_version(self.modrinth.get_versions(ref["project_id"], self.game_version, loader))
                    if not best:
                        bridge.post(self._downloaded, None, "Sin versión compatible con esta versión de Minecraft")
                        return
                    dest = self.modrinth.download_version(best, self.manager.mods_dir)
                else:
                    mt = 4 if self.use_fabric else None
                    files = (self.curseforge.get_files(ref["id"], self.game_version, mt).get("data") or [])
                    if not files:
                        bridge.post(self._downloaded, None, "Sin archivo compatible con esta versión de Minecraft")
                        return
                    best = next((f for f in files if f.get("releaseType") == 1), files[0])
                    dest = self.curseforge.download_file(best["id"], ref["id"], self.manager.mods_dir, best.get("fileName"))
            except Exception as exc:  # noqa: BLE001
                bridge.post(self._downloaded, None, f"Error: {describe_error(exc)}")
                return
            bridge.post(self._downloaded, dest, "")

        threading.Thread(target=worker, daemon=True).start()

    def _downloaded(self, dest, error: str):
        if error:
            self._say(error, theme.DANGER)
            self.app.toast(error, "error")
            return
        self._say(f"Descargado: {dest.name}", theme.ACCENT)
        self.app.toast(f"Mod descargado: {dest.name}", "ok")
        self.app.on_mods_changed()
