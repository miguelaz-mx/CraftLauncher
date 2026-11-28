from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from .. import skins
from . import theme
from .util import make_modal
from .widgets import ghost_button, label, primary_button


class SkinDialog(ctk.CTkToplevel):
    def __init__(self, master, app, username: str):
        super().__init__(master, fg_color=theme.BG)
        self.title("Gestionar skin")
        self.app, self.username = app, username
        make_modal(self, master, 460, 440)
        self.avatar = ctk.CTkLabel(self, text="")
        self.avatar.pack(pady=(26, 8))
        label(self, username, 20, "bold").pack()
        self.info_label = label(self, "", 12, color=theme.MUTED, wraplength=380, justify="center")
        self.info_label.pack(pady=(4, 2), padx=24)
        label(self, "Selecciona un archivo .PNG (64x64 o 64x32)", 12, color=theme.DIM).pack(pady=(0, 16))
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack()
        primary_button(row, "Seleccionar PNG…", self._select, width=170).pack(side="left", padx=6)
        ghost_button(row, "Cerrar", self.destroy, width=110).pack(side="left", padx=6)
        self.status = label(self, "", 12, wraplength=380, justify="center")
        self.status.pack(pady=14, padx=24)
        label(self, "Nota: el skin se guarda en el launcher; para verlo en el juego hace falta un mod/servidor\nde skins compatible con cuentas offline.",
              11, color=theme.DIM, wraplength=390, justify="center").pack(padx=24)
        self._refresh()

    def _refresh(self):
        self.avatar.configure(image=self.app.images.avatar(self.username, 96))
        info = skins.get_skin_for(self.username)
        self.info_label.configure(text=f"Skin personalizado: {Path(info['path']).name}" if info else "Sin skin personalizado (se usará el de Minecraft)")

    def _select(self):
        path = filedialog.askopenfilename(parent=self, title="Seleccionar skin PNG", filetypes=[("PNG", "*.png"), ("Todos", "*.*")])
        if not path:
            return
        try:
            skins.import_skin(self.username, path)
        except Exception as exc:  # noqa: BLE001
            self.status.configure(text=f"Error: {exc}", text_color=theme.DANGER)
            return
        self.status.configure(text="Skin importado correctamente", text_color=theme.ACCENT)
        self._refresh()
        self.app.on_skin_changed()
