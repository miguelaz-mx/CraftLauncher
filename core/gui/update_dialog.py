
import customtkinter as ctk

from . import theme
from .theme import font
from .util import make_modal
from .widgets import ghost_button, label, primary_button


class UpdateDialog(ctk.CTkToplevel):
    def __init__(self, app, release):
        super().__init__(app)

        self.app = app
        self.release = release
        self.installer_path = None

        self.title("Actualización de CraftLauncher")
        self.geometry("650x570")
        self.minsize(560, 480)
        self.configure(fg_color=theme.BG)
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(22, 8))

        label(
            header,
            "Nueva actualización disponible",
            21,
            "bold",
            color=theme.ACCENT,
        ).pack(anchor="w")

        label(
            header,
            f"CraftLauncher {release.version}",
            15,
            "bold",
        ).pack(anchor="w", pady=(8, 0))

        label(
            header,
            f"Versión instalada: {app_version()}",
            12,
            color=theme.MUTED,
        ).pack(anchor="w", pady=(3, 0))

        notes_card = ctk.CTkFrame(
            self,
            fg_color=theme.PANEL,
            border_width=1,
            border_color=theme.BORDER,
            corner_radius=14,
        )
        notes_card.grid(
            row=1,
            column=0,
            sticky="nsew",
            padx=24,
            pady=12,
        )
        notes_card.grid_columnconfigure(0, weight=1)
        notes_card.grid_rowconfigure(1, weight=1)

        label(
            notes_card,
            "Notas de lanzamiento",
            14,
            "bold",
        ).grid(row=0, column=0, sticky="w", padx=16, pady=(14, 8))

        self.notes = ctk.CTkTextbox(
            notes_card,
            fg_color=theme.PANEL_ALT,
            text_color=theme.TEXT,
            border_width=0,
            corner_radius=9,
            wrap="word",
            font=font(12),
        )
        self.notes.grid(
            row=1,
            column=0,
            sticky="nsew",
            padx=14,
            pady=(0, 14),
        )
        self.notes.insert("1.0", release.notes or "Sin notas de lanzamiento.")
        self.notes.configure(state="disabled")

        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.grid(
            row=2,
            column=0,
            sticky="ew",
            padx=24,
            pady=(8, 20),
        )
        bottom.grid_columnconfigure(0, weight=1)

        self.status = label(
            bottom,
            "La descarga verificará la integridad del instalador.",
            12,
            color=theme.MUTED,
            anchor="w",
            wraplength=560,
        )
        self.status.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))

        self.progress = ctk.CTkProgressBar(
            bottom,
            height=9,
            progress_color=theme.ACCENT,
            fg_color=theme.BORDER,
            corner_radius=8,
        )
        self.progress.grid(
            row=1,
            column=0,
            columnspan=2,
            sticky="ew",
            pady=(0, 14),
        )
        self.progress.set(0)

        self.close_btn = ghost_button(
            bottom,
            "Cerrar",
            self.destroy,
            width=110,
        )
        self.close_btn.grid(row=2, column=0, sticky="w")

        self.action_btn = primary_button(
            bottom,
            "Descargar actualización",
            self._download,
            width=210,
        )
        self.action_btn.grid(row=2, column=1, sticky="e")

        make_modal(self, app, 650, 570)

    def _download(self):
        self.action_btn.configure(state="disabled")
        self.close_btn.configure(state="disabled")
        self.status.configure(
            text="Preparando descarga...",
            text_color=theme.INFO,
        )
        self.app.download_update(self.release, self)

    def set_progress(self, done, total):
        if not self.winfo_exists():
            return

        if total:
            fraction = max(0.0, min(1.0, done / total))
            self.progress.set(fraction)
            percent = fraction * 100
            self.status.configure(
                text=f"Descargando instalador... {percent:.1f}%",
                text_color=theme.INFO,
            )
        else:
            self.status.configure(
                text="Descargando instalador...",
                text_color=theme.INFO,
            )

    def download_finished(self, path):
        if not self.winfo_exists():
            return

        self.installer_path = path
        self.progress.set(1)
        self.status.configure(
            text="Descarga completada. SHA-256 verificado correctamente.",
            text_color=theme.ACCENT,
        )
        self.close_btn.configure(state="normal")
        self.action_btn.configure(
            state="normal",
            text="Instalar actualización",
            command=self._install,
        )

    def download_failed(self, error):
        if not self.winfo_exists():
            return

        self.status.configure(
            text=f"No se pudo descargar: {error}",
            text_color=theme.DANGER,
        )
        self.close_btn.configure(state="normal")
        self.action_btn.configure(
            state="normal",
            text="Reintentar descarga",
            command=self._download,
        )

    def _install(self):
        if self.installer_path is None:
            return

        self.app.install_update(self.installer_path)


def app_version():
    from ..constants import LAUNCHER_VERSION
    return LAUNCHER_VERSION
