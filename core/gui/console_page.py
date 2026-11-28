import customtkinter as ctk

from ..settings import game_paths
from ..sysutil import open_path
from . import theme
from .theme import font
from .widgets import ghost_button, label

MAX_LINES = 3000
TRIM_LINES = 600


class ConsolePage(ctk.CTkFrame):

    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", padx=26, pady=(18, 8))
        label(bar, "Consola", 17, "bold").pack(side="left")
        ghost_button(bar, "Carpeta de logs", self._open_logs, image=app.images.icon("folder", 16, theme.MUTED), width=150).pack(side="right", padx=(8, 0))
        ghost_button(bar, "Copiar", self._copy, width=90).pack(side="right", padx=(8, 0))
        ghost_button(bar, "Limpiar", self.clear, image=app.images.icon("trash", 16, theme.MUTED), width=100).pack(side="right")
        self.box = ctk.CTkTextbox(self, font=font(12, mono=True), fg_color=theme.PANEL, text_color=theme.TEXT,
                                  border_width=1, border_color=theme.BORDER, corner_radius=14, wrap="word",
                                  scrollbar_button_color=theme.BORDER)
        self.box.grid(row=1, column=0, sticky="nsew", padx=26, pady=(0, 22))
        self.box.tag_config("error", foreground=theme.DANGER)
        self.box.tag_config("warn", foreground=theme.WARNING)
        self.box.tag_config("stamp", foreground=theme.DIM)
        self.box.configure(state="disabled")

    def append(self, lines: list[tuple[str, str]]):
        if not lines:
            return
        self.box.configure(state="normal")
        for stamp, text in lines:
            lower = text.lower()
            tag = "error" if ("error" in lower or "exception" in lower or "fatal" in lower) else ("warn" if "warn" in lower or text.startswith("Aviso") else None)
            self.box.insert("end", f"[{stamp}] ", "stamp")
            self.box.insert("end", text + "\n", tag) if tag else self.box.insert("end", text + "\n")
        total = int(self.box.index("end-1c").split(".")[0])
        if total > MAX_LINES:
            self.box.delete("1.0", f"{TRIM_LINES}.0")
        self.box.see("end")
        self.box.configure(state="disabled")

    def clear(self):
        self.box.configure(state="normal")
        self.box.delete("1.0", "end")
        self.box.configure(state="disabled")

    def _copy(self):
        try:
            self.clipboard_clear()
            self.clipboard_append(self.box.get("1.0", "end-1c"))
            self.app.toast("Registro copiado al portapapeles", "ok")
        except Exception as exc:  # noqa: BLE001
            self.app.toast(f"No se pudo copiar: {exc}", "error")

    def _open_logs(self):
        try:
            logs = game_paths(self.app.config_data)["logs"]
            logs.mkdir(parents=True, exist_ok=True)
            open_path(logs)
        except Exception as exc:  # noqa: BLE001
            self.app.toast(f"No se pudo abrir la carpeta: {exc}", "error")
