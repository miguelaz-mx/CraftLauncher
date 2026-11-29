import threading
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from .. import java as java_mod
from ..http import make_session
from ..settings import DEFAULTS, RAM_MAX_MB, RAM_MIN_MB
from ..sysutil import describe_error
from . import theme
from .theme import font
from .util import alive, bridge
from .widgets import card, entry, ghost_button, label, option_menu, primary_button, switch
from ..constants import LAUNCHER_VERSION

class SettingsPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", padx=26, pady=(18, 8))
        label(bar, "Ajustes", 17, "bold").pack(side="left")
        primary_button(bar, "Guardar cambios", self._save, image=app.images.icon("check", 16, theme.ON_ACCENT), width=170).pack(side="right")
        ghost_button(bar, "Restablecer", self._reset, width=110).pack(side="right", padx=8)
        self.body = ctk.CTkScrollableFrame(self, fg_color="transparent", scrollbar_button_color=theme.BORDER)
        self.body.grid(row=1, column=0, sticky="nsew", padx=14, pady=(0, 14))
        self.body.grid_columnconfigure(0, weight=1)
        self._build()
        self.load()

    def _section(self, title: str, hint: str = "") -> ctk.CTkFrame:
        box = card(self.body)
        box.pack(fill="x", padx=12, pady=7)
        box.grid_columnconfigure(0, weight=1)
        label(box, title, 14, "bold").pack(anchor="w", padx=18, pady=(14, 0))
        if hint:
            label(box, hint, 12, color=theme.MUTED, anchor="w", wraplength=640, justify="left").pack(anchor="w", padx=18)
        inner = ctk.CTkFrame(box, fg_color="transparent")
        inner.pack(fill="x", padx=18, pady=(10, 16))
        inner.grid_columnconfigure(0, weight=1)
        return inner

    def _build(self):
        icons = self.app.images.icon
        s = self._section("Carpeta del juego", "Donde se guardan versiones, mods y mundos (.minecraft).")
        self.game_dir = ctk.StringVar()
        entry(s, textvariable=self.game_dir).grid(row=0, column=0, sticky="ew")
        ghost_button(s, "Examinar", lambda: self._browse_dir(self.game_dir), image=icons("folder", 16, theme.MUTED), width=110).grid(row=0, column=1, padx=(8, 0))

        s = self._section("Memoria RAM", "Más no siempre es mejor: 4–6 GB para Vanilla, 6–8 GB para modpacks.")
        self.ram = ctk.IntVar(value=4096)
        top = ctk.CTkFrame(s, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew")
        self.ram_label = label(top, "4.0 GB", 16, "bold", color=theme.ACCENT)
        self.ram_label.pack(side="left")
        self.ram_slider = ctk.CTkSlider(s, from_=RAM_MIN_MB * 2, to=16384, number_of_steps=(16384 - RAM_MIN_MB * 2) // 512,
                                        progress_color=theme.ACCENT, button_color=theme.TEXT, button_hover_color="white",
                                        fg_color=theme.BORDER, command=self._ram_changed)
        self.ram_slider.grid(row=1, column=0, sticky="ew", pady=(8, 0))

        s = self._section("Java", "Vacío = detección automática (y descarga si hace falta).")
        self.java = ctk.StringVar()
        entry(s, textvariable=self.java, placeholder_text="Ruta a java / javaw").grid(row=0, column=0, sticky="ew")
        ghost_button(s, "Examinar", self._browse_java, width=110).grid(row=0, column=1, padx=(8, 0))
        actions = ctk.CTkFrame(s, fg_color="transparent")
        actions.grid(row=1, column=0, columnspan=2, sticky="w", pady=(10, 0))
        self.detect_btn = ghost_button(actions, "Detectar Java", self._detect_java, width=130)
        self.detect_btn.pack(side="left")
        self.dl_version = option_menu(actions, values=["8", "17", "21"], width=80)
        self.dl_version.pack(side="left", padx=(16, 6))
        self.dl_btn = ghost_button(actions, "Descargar Java", self._download_java, image=icons("download", 16, theme.MUTED), width=150)
        self.dl_btn.pack(side="left")
        self.java_status = label(s, "", 12, color=theme.MUTED, anchor="w", wraplength=620, justify="left")
        self.java_status.grid(row=2, column=0, columnspan=2, sticky="w", pady=(8, 0))

        s = self._section("Pantalla")
        row = ctk.CTkFrame(s, fg_color="transparent")
        row.grid(row=0, column=0, sticky="w")
        self.width = ctk.StringVar()
        self.height = ctk.StringVar()
        label(row, "Ancho", 12, color=theme.MUTED).pack(side="left")
        entry(row, textvariable=self.width, width=84).pack(side="left", padx=(6, 16))
        label(row, "Alto", 12, color=theme.MUTED).pack(side="left")
        entry(row, textvariable=self.height, width=84).pack(side="left", padx=6)
        label(row, "(0 = predeterminada)", 12, color=theme.DIM).pack(side="left", padx=10)
        self.fullscreen = switch(s, "Pantalla completa")
        self.fullscreen.grid(row=1, column=0, sticky="w", pady=(12, 0))

        s = self._section("Argumentos JVM extra", "Opciones avanzadas, p. ej. -XX:+UseG1GC")
        self.extra = ctk.StringVar()
        entry(s, textvariable=self.extra, placeholder_text="-XX:+UseG1GC ...").grid(row=0, column=0, sticky="ew")

        s = self._section("Launcher")
        self.keep_open = switch(s, "Mantener el lanzador abierto tras iniciar el juego")
        self.keep_open.grid(row=0, column=0, sticky="w")
        self.snapshots = switch(s, "Mostrar snapshots y versiones antiguas en la lista")
        self.snapshots.grid(row=1, column=0, sticky="w", pady=(10, 0))
        self.show_news = switch(s, "Mostrar novedades en línea en Inicio")
        self.show_news.grid(row=2, column=0, sticky="w", pady=(10, 0))
        s = self._section(
            "Actualizaciones",
            "Comprueba si existe una nueva versión de CraftLauncher."
        )

        self.update_status = label(
            s,
            f"Versión instalada: {LAUNCHER_VERSION}",
            12,
            color=theme.MUTED,
            anchor="w",
        )
        self.update_status.grid(row=0, column=0, sticky="w")

        self.update_btn = ghost_button(
            s,
            "Buscar actualizaciones",
            self._check_updates,
            width=190,
        )
        self.update_btn.grid(row=1, column=0, sticky="w", pady=(12, 0))

    def load(self, source: dict | None = None):
        cfg = source or self.app.config_data
        self.game_dir.set(str(cfg.get("game_dir", "")))
        self.ram.set(int(cfg.get("ram_mb", 4096)))
        self.ram_slider.set(max(RAM_MIN_MB * 2, min(16384, self.ram.get())))
        self._ram_changed(self.ram.get())
        self.java.set(str(cfg.get("java_path", "")))
        self.width.set(str(cfg.get("resolution_width", 0)))
        self.height.set(str(cfg.get("resolution_height", 0)))
        self.extra.set(str(cfg.get("extra_jvm_args", "")))
        for widget, key in ((self.fullscreen, "fullscreen"), (self.keep_open, "keep_open"),
                            (self.snapshots, "show_snapshots"), (self.show_news, "show_news")):
            widget.select() if cfg.get(key) else widget.deselect()

    def _ram_changed(self, value):
        mb = max(RAM_MIN_MB, int(round(float(value) / 256) * 256))
        self.ram.set(mb)
        self.ram_label.configure(text=f"{mb / 1024:.1f} GB  ·  {mb} MB")

    def _browse_dir(self, var):
        chosen = filedialog.askdirectory(parent=self.winfo_toplevel(), title="Carpeta del juego")
        if chosen:
            var.set(chosen)

    def _browse_java(self):
        chosen = filedialog.askopenfilename(parent=self.winfo_toplevel(), title="Seleccionar binario de Java")
        if chosen:
            self.java.set(chosen)

    def _reset(self):
        self.load({**DEFAULTS, "last_version": self.app.config_data.get("last_version", "")})
        self.app.toast("Valores por defecto cargados (pulsa Guardar para aplicarlos)", "info")

    def _save(self):
        try:
            width, height = int(self.width.get() or 0), int(self.height.get() or 0)
            if min(width, height) < 0:
                raise ValueError
        except ValueError:
            self.app.toast("Ancho y alto deben ser números enteros (0 o mayor)", "error")
            return
        game_dir = self.game_dir.get().strip()
        if not game_dir:
            self.app.toast("La carpeta del juego no puede estar vacía", "error")
            return
        try:
            Path(game_dir).expanduser().mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self.app.toast(f"No se puede usar esa carpeta: {describe_error(exc)}", "error")
            return
        self.app.update_config({
            "game_dir": game_dir, "ram_mb": int(self.ram.get()), "java_path": self.java.get().strip(),
            "resolution_width": width, "resolution_height": height, "fullscreen": bool(self.fullscreen.get()),
            "extra_jvm_args": self.extra.get().strip(), "keep_open": bool(self.keep_open.get()),
            "show_snapshots": bool(self.snapshots.get()), "show_news": bool(self.show_news.get()),
        }, reload=True)
        self.app.toast("Ajustes guardados", "ok")

    def _set_status(self, text: str, color: str = theme.MUTED):
        if alive(self):
            self.java_status.configure(text=text, text_color=color)

    def _detect_java(self):
        self.detect_btn.configure(state="disabled")
        self._set_status("Buscando instalaciones de Java…")

        def worker():
            try:
                infos = java_mod.detect_all()
            except Exception as exc:  # noqa: BLE001
                bridge.post(self._detect_done, [], describe_error(exc))
                return
            bridge.post(self._detect_done, infos, "")

        threading.Thread(target=worker, daemon=True).start()

    def _detect_done(self, infos, error: str):
        if not alive(self):
            return
        self.detect_btn.configure(state="normal")
        if error:
            self._set_status(f"Error al buscar Java: {error}", theme.DANGER)
        elif not infos:
            self._set_status("No se detectó ninguna instalación de Java. Puedes descargar una.", theme.WARNING)
        else:
            self._set_status("Detectadas: " + " | ".join(f"Java {i.major} → {i.path}" for i in infos[:6]), theme.TEXT)
            self.java.set(str(max(infos, key=lambda j: j.major).path))

    def _download_java(self):
        major = int(self.dl_version.get())
        self.dl_btn.configure(state="disabled")
        self._set_status(f"Descargando Java {major}… (puede tardar)", theme.INFO)

        def worker():
            try:
                path = java_mod.ensure_runtime(major, make_session(), log=lambda m: bridge.post(self._set_status, m, theme.INFO))
            except Exception as exc:  # noqa: BLE001
                bridge.post(self._download_done, None, describe_error(exc))
                return
            bridge.post(self._download_done, path, "")

        threading.Thread(target=worker, daemon=True).start()

    def _download_done(self, path, error: str):
        if not alive(self):
            return
        self.dl_btn.configure(state="normal")
        if error:
            self._set_status(f"No se pudo descargar Java: {error}", theme.DANGER)
        else:
            self.java.set(str(path))
            self._set_status(f"Java listo: {path}", theme.ACCENT)

    def _check_updates(self):
        self.app.check_for_updates(manual=True)

    def set_update_available(self, release):
        if not alive(self):
            return

        self.update_status.configure(
            text=f"Nueva versión disponible: {release.version}",
            text_color=theme.ACCENT,
        )
        self.update_btn.configure(
            text="Ver actualización",
            command=self.app.open_update_dialog,
        )
