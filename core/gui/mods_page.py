from tkinter import filedialog, messagebox

import customtkinter as ctk

from ..mods import ModsManager
from . import theme
from .theme import font
from .widgets import card, chip, danger_button, ghost_button, label, primary_button


class ModsPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        icons = app.images.icon

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", padx=26, pady=(18, 8))
        self.count = label(bar, "Mods instalados", 17, "bold")
        self.count.pack(side="left")
        ghost_button(bar, "Abrir carpeta", self._open_folder, image=icons("folder", 16, theme.MUTED), width=140).pack(side="right", padx=(8, 0))
        ghost_button(bar, "Añadir .JAR", self._add, image=icons("plus", 16, theme.MUTED), width=130).pack(side="right", padx=(8, 0))
        primary_button(bar, "Buscar mods", app.open_mod_browser, image=icons("search", 16, theme.ON_ACCENT), width=140).pack(side="right")

        self.hint = ctk.CTkFrame(self, fg_color=theme.PANEL, border_width=1, border_color=theme.BORDER, corner_radius=12)
        self.hint.grid(row=1, column=0, sticky="ew", padx=26, pady=(0, 10))
        self.hint_text = label(self.hint, "", 12, color=theme.MUTED, anchor="w")
        self.hint_text.pack(fill="x", padx=14, pady=10)

        self.list = ctk.CTkScrollableFrame(self, fg_color=theme.PANEL, border_width=1, border_color=theme.BORDER,
                                           corner_radius=14, scrollbar_button_color=theme.BORDER)
        self.list.grid(row=2, column=0, sticky="nsew", padx=26, pady=(0, 22))
        self.list.grid_columnconfigure(0, weight=1)

    def refresh(self):
        app = self.app
        if app.use_fabric:
            self.hint_text.configure(text=f"Fabric activo para Minecraft {app.selected_version}. Los mods de la carpeta se cargarán al jugar.")
        else:
            self.hint_text.configure(text="Fabric está desactivado: los mods se ignorarán al jugar. Actívalo en Versiones.", text_color=theme.WARNING)
        if app.use_fabric:
            self.hint_text.configure(text_color=theme.MUTED)
        for child in self.list.winfo_children():
            child.destroy()
        try:
            self.manager = ModsManager(app.config_data)
            mods = self.manager.list_mods()
        except OSError as exc:
            mods = []
            label(self.list, f"No se pudo leer la carpeta de mods: {exc}", 13, color=theme.DANGER).pack(pady=24)
        self.count.configure(text=f"Mods instalados ({len(mods)})")
        if not mods:
            label(self.list, "Aún no hay mods. Usa «Buscar mods» o «Añadir .JAR».", 13, color=theme.MUTED).pack(pady=36)
            return
        for item in mods:
            row = ctk.CTkFrame(self.list, fg_color=theme.PANEL_ALT, corner_radius=10)
            row.pack(fill="x", pady=3, padx=4)
            name = item.get("real_name", item["name"])
            label(row, name, 13, anchor="w", color=theme.TEXT if item["enabled"] else theme.DIM).pack(side="left", padx=12, pady=10, fill="x", expand=True)
            label(row, f"{item['size_kb']} KB", 11, color=theme.DIM).pack(side="left", padx=8)
            chip(row, "Activo" if item["enabled"] else "Desactivado", theme.ACCENT if item["enabled"] else theme.DIM).pack(side="left", padx=6)
            ghost_button(row, "Desactivar" if item["enabled"] else "Activar", lambda i=item: self._toggle(i), width=96, height=30).pack(side="left", padx=4)
            danger_button(row, "Eliminar", lambda i=item: self._remove(i), width=84).pack(side="left", padx=(4, 10))

    def _guard(self, action, ok_msg=""):
        try:
            action()
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Mods", str(exc), parent=self.winfo_toplevel())
            return
        self.refresh()
        if ok_msg:
            self.app.toast(ok_msg, "ok")

    def _add(self):
        path = filedialog.askopenfilename(parent=self.winfo_toplevel(), title="Añadir mod .JAR", filetypes=[("Mod JAR", "*.jar"), ("Todos", "*.*")])
        if path:
            self._guard(lambda: ModsManager(self.app.config_data).add_mod(path), "Mod añadido")

    def _toggle(self, item):
        self._guard(lambda: self.manager.toggle_mod(item))

    def _remove(self, item):
        name = item.get("real_name", item["name"])
        if messagebox.askyesno("Eliminar mod", f"¿Eliminar {name}?", parent=self.winfo_toplevel()):
            self._guard(lambda: self.manager.remove_mod(item), "Mod eliminado")

    def _open_folder(self):
        self._guard(lambda: ModsManager(self.app.config_data).open_mods_folder())
