from tkinter import ttk

import customtkinter as ctk

from . import theme
from .theme import font
from .util import fmt_date
from .widgets import card, chip, entry, ghost_button, label, option_menu, primary_button, switch

TYPE_NAMES = {"release": "Release", "snapshot": "Snapshot", "old_beta": "Beta", "old_alpha": "Alpha"}
MAX_ROWS = 1500


class VersionsPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.pending: str = ""  
        self._filter_job = None
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self._build_header()
        self._build_body()
        self._style_tree()

    def _build_header(self):
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", padx=26, pady=(18, 10))
        self.search_entry = entry(bar, width=260, placeholder_text="Buscar versión…")
        self.search_entry.pack(side="left")
        self.search_entry.bind("<KeyRelease>", lambda _e: self._debounced_refresh())
        self.kind = ctk.CTkSegmentedButton(
            bar, values=["Releases"], command=lambda _v: self.refresh(), height=34, font=font(12, "bold"),
            fg_color=theme.PANEL_ALT, selected_color=theme.ACCENT, selected_hover_color=theme.ACCENT_HOVER,
            unselected_color=theme.PANEL_ALT, unselected_hover_color=theme.PANEL_HOVER, text_color=theme.TEXT,
        )
        self.kind.pack(side="left", padx=14)
        self.snap_switch = switch(bar, "Snapshots", command=self._toggle_snapshots)
        self.snap_switch.pack(side="left", padx=6)
        ghost_button(bar, "Actualizar", self.app.reload_versions, image=self.app.images.icon("refresh", 16, theme.MUTED), width=120).pack(side="right")
        self.count = label(bar, "", 12, color=theme.MUTED)
        self.count.pack(side="right", padx=14)

    def _build_body(self):
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.grid(row=1, column=0, sticky="nsew", padx=26, pady=(0, 22))
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(0, weight=1)

        left = card(body)
        left.grid(row=0, column=0, sticky="nsew")
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(left, columns=("id", "type", "date", "state"), show="headings", style="CL.Treeview", selectmode="browse")
        for col, text, width, anchor in (("id", "Versión", 170, "w"), ("type", "Tipo", 100, "w"), ("date", "Fecha", 110, "w"), ("state", "Estado", 110, "w")):
            self.tree.heading(col, text=text, anchor="w")
            self.tree.column(col, width=width, anchor=anchor, stretch=(col == "id"))
        self.tree.grid(row=0, column=0, sticky="nsew", padx=(8, 0), pady=8)
        sb = ctk.CTkScrollbar(left, command=self.tree.yview, button_color=theme.BORDER, button_hover_color=theme.DIM)
        sb.grid(row=0, column=1, sticky="ns", padx=(2, 6), pady=8)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Double-1>", lambda _e: self._use())
        self.tree.bind("<Return>", lambda _e: self._use())

        right = card(body, width=310)
        right.grid(row=0, column=1, sticky="ns", padx=(16, 0))
        right.grid_propagate(False)
        right.configure(width=310)
        label(right, "Perfil de lanzamiento", 12, color=theme.MUTED).pack(anchor="w", padx=20, pady=(18, 0))
        self.sel_title = label(right, "—", 24, "bold", anchor="w")
        self.sel_title.pack(anchor="w", padx=20, pady=(2, 6))
        self.sel_chips = ctk.CTkFrame(right, fg_color="transparent")
        self.sel_chips.pack(anchor="w", padx=20)
        self.use_btn = primary_button(right, "Usar esta versión", self._use, image=self.app.images.icon("check", 16, theme.ON_ACCENT), width=270)
        self.use_btn.pack(padx=20, pady=(16, 6))
        self.current_label = label(right, "", 12, color=theme.MUTED, wraplength=260, anchor="w", justify="left")
        self.current_label.pack(anchor="w", padx=20)
        ctk.CTkFrame(right, height=1, fg_color=theme.BORDER).pack(fill="x", padx=20, pady=18)
        label(right, "Mods (Fabric)", 14, "bold").pack(anchor="w", padx=20)
        self.fabric_switch = switch(right, "Usar Fabric", command=self._on_fabric)
        self.fabric_switch.pack(anchor="w", padx=20, pady=(10, 8))
        self.loader_menu = option_menu(right, values=["(cargando…)"], width=270, command=self._on_loader, state="disabled")
        self.loader_menu.pack(padx=20)
        self.fabric_note = label(right, "", 12, color=theme.MUTED, wraplength=260, anchor="w", justify="left")
        self.fabric_note.pack(anchor="w", padx=20, pady=(10, 0))

    def _style_tree(self):
        try:
            style = ttk.Style(self)
            style.theme_use("clam")
            style.configure("CL.Treeview", background=theme.PANEL, fieldbackground=theme.PANEL, foreground=theme.TEXT,
                            borderwidth=0, rowheight=34, font=(theme.FAMILY, 11))
            style.map("CL.Treeview", background=[("selected", theme.ACCENT_DARK)], foreground=[("selected", theme.ACCENT)])
            style.configure("CL.Treeview.Heading", background=theme.PANEL_ALT, foreground=theme.MUTED, relief="flat",
                            borderwidth=0, font=(theme.FAMILY, 10, "bold"), padding=(8, 6))
            style.map("CL.Treeview.Heading", background=[("active", theme.PANEL_HOVER)])
            style.layout("CL.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        except Exception:  
            pass
        self.tree.tag_configure("snapshot", foreground=theme.WARNING)
        self.tree.tag_configure("old", foreground=theme.DIM)
        self.tree.tag_configure("current", foreground=theme.ACCENT)

    def _kinds(self) -> list[str]:
        kinds = ["Releases", "Instaladas"]
        if self.app.config_data.get("show_snapshots"):
            kinds += ["Snapshots", "Todas"]
        return kinds

    def _debounced_refresh(self):
        if self._filter_job:
            self.after_cancel(self._filter_job)
        self._filter_job = self.after(180, self.refresh)

    def _toggle_snapshots(self):
        self.app.update_config({"show_snapshots": bool(self.snap_switch.get())})
        self.refresh()

    def refresh(self):
        self._filter_job = None
        app = self.app
        kinds = self._kinds()
        current_kind = self.kind.get() if self.kind.get() in kinds else kinds[0]
        self.kind.configure(values=kinds)
        self.kind.set(current_kind)
        if app.config_data.get("show_snapshots"):
            self.snap_switch.select()
        else:
            self.snap_switch.deselect()
        query = self.search_entry.get().strip().lower()
        rows = []
        for entry_ in app.versions:
            vid, vtype = entry_["id"], entry_.get("type", "release")
            if query and query not in vid.lower():
                continue
            if current_kind == "Releases" and vtype != "release":
                continue
            if current_kind == "Snapshots" and vtype != "snapshot":
                continue
            if current_kind == "Instaladas" and vid not in app.installed:
                continue
            rows.append(entry_)
        self.tree.delete(*self.tree.get_children())
        for entry_ in rows[:MAX_ROWS]:
            vid, vtype = entry_["id"], entry_.get("type", "release")
            tags = ("current",) if vid == app.selected_version else (("snapshot",) if vtype == "snapshot" else (("old",) if vtype.startswith("old") else ()))
            self.tree.insert("", "end", iid=vid, tags=tags, values=(
                vid, TYPE_NAMES.get(vtype, vtype), fmt_date(entry_.get("releaseTime", "")),
                "Instalada" if vid in app.installed else "—"))
        self.count.configure(text=f"{len(rows)} versiones" if rows else "Sin resultados")
        target = app.selected_version if self.tree.exists(app.selected_version or "") else ""
        if target:
            self.tree.selection_set(target)
            self.tree.see(target)
        elif not self.tree.selection():
            self._show_selected("")
        self.sync_fabric()

    def _on_select(self, _event=None):
        selection = self.tree.selection()
        self._show_selected(selection[0] if selection else "")

    def _show_selected(self, vid: str):
        self.pending = vid
        self.sel_title.configure(text=vid or "—")
        for child in self.sel_chips.winfo_children():
            child.destroy()
        entry_ = next((e for e in self.app.versions if e["id"] == vid), None)
        if entry_:
            chip(self.sel_chips, TYPE_NAMES.get(entry_.get("type", "release"), "Release"), theme.ACCENT).pack(side="left", padx=(0, 6))
            chip(self.sel_chips, "Instalada" if vid in self.app.installed else "Se descargará", theme.INFO if vid in self.app.installed else theme.WARNING).pack(side="left", padx=(0, 6))
            if entry_.get("releaseTime"):
                chip(self.sel_chips, fmt_date(entry_["releaseTime"]), theme.MUTED).pack(side="left")
        active = bool(vid)
        self.use_btn.configure(state="normal" if active else "disabled")
        self.current_label.configure(text=f"Versión activa: {self.app.selected_version}" if self.app.selected_version else "")

    def _use(self):
        if self.pending:
            self.app.select_version(self.pending)
            self.refresh()

    def sync_fabric(self):
        app = self.app
        if app.use_fabric:
            self.fabric_switch.select()
        else:
            self.fabric_switch.deselect()
        if app.use_fabric and app.fabric_loaders:
            self.loader_menu.configure(values=app.fabric_loaders[:80], state="normal")
            self.loader_menu.set(app.fabric_loader if app.fabric_loader in app.fabric_loaders else app.fabric_loaders[0])
        elif app.use_fabric:
            self.loader_menu.configure(values=["(cargando…)"], state="disabled")
            self.loader_menu.set("(cargando…)")
        else:
            self.loader_menu.configure(state="disabled")
        if app.use_fabric and app.fabric_supported is False:
            self.fabric_note.configure(text=f"Fabric no está disponible para {app.selected_version}.", text_color=theme.WARNING)
        elif app.use_fabric:
            self.fabric_note.configure(text="Se instalará automáticamente al jugar.", text_color=theme.MUTED)
        else:
            self.fabric_note.configure(text="Actívalo para usar mods de Modrinth/CurseForge.", text_color=theme.MUTED)

    def _on_fabric(self):
        self.app.set_fabric(bool(self.fabric_switch.get()))

    def _on_loader(self, value: str):
        self.app.set_loader(value)
