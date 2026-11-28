import customtkinter as ctk

from ..accounts import add_account, load_accounts, remove_account
from ..constants import LAUNCHER_NAME
from . import theme
from .theme import font
from .widgets import card, danger_button, entry, ghost_button, label, primary_button


class LoginView(ctk.CTkFrame):

    def __init__(self, master, app, on_login, on_cancel=None):
        super().__init__(master, fg_color=theme.BG, corner_radius=0)
        self.app, self.on_login, self.on_cancel = app, on_login, on_cancel
        box = card(self, width=460, corner_radius=18)
        box.place(relx=0.5, rely=0.5, anchor="center")
        pad = {"padx": 36}
        ctk.CTkLabel(box, text="", image=app.images.logo(64)).pack(pady=(34, 6))
        label(box, LAUNCHER_NAME, 26, "bold").pack()
        label(box, "Juega Minecraft Java en modo offline", 13, color=theme.MUTED).pack(pady=(2, 20))
        label(box, "Nombre de jugador", 12, color=theme.MUTED, anchor="w").pack(fill="x", **pad)
        self.username = entry(box, placeholder_text="Steve", height=42, width=388)
        self.username.pack(pady=(4, 6), **pad)
        self.username.bind("<Return>", lambda _e: self._login())
        self.error = label(box, "", 12, color=theme.DANGER, wraplength=380, justify="center")
        self.error.pack(**pad)
        primary_button(box, "Entrar", self._login, height=44, width=388).pack(pady=(6, 4), **pad)
        self.saved = ctk.CTkFrame(box, fg_color="transparent")
        self.saved.pack(fill="x", padx=30, pady=(10, 0))
        self.footer = ctk.CTkFrame(box, fg_color="transparent", height=10)
        self.footer.pack(fill="x", pady=(0, 24))
        if on_cancel:
            ghost_button(self.footer, "Cancelar", on_cancel, width=120).pack(pady=(10, 0))
        self.render_accounts()
        self.after(150, self.username.focus_set)

    def render_accounts(self):
        for child in self.saved.winfo_children():
            child.destroy()
        accounts = load_accounts()[:6]
        if not accounts:
            return
        label(self.saved, "Cuentas guardadas", 12, color=theme.MUTED).pack(anchor="w", padx=6, pady=(0, 6))
        for account in accounts:
            row = ctk.CTkFrame(self.saved, fg_color=theme.PANEL_ALT, corner_radius=10)
            row.pack(fill="x", pady=3)
            ctk.CTkButton(
                row, text=f"  {account.username}", image=self.app.images.avatar(account.username, 30), compound="left",
                anchor="w", fg_color="transparent", hover_color=theme.PANEL_HOVER, text_color=theme.TEXT, height=42,
                font=font(14, "bold"), command=lambda n=account.username: self._quick(n),
            ).pack(side="left", fill="x", expand=True, padx=(4, 0), pady=2)
            ctk.CTkButton(
                row, text="", width=36, height=32, image=self.app.images.icon("trash", 16, theme.DANGER),
                fg_color="transparent", hover_color=theme.PANEL_HOVER, command=lambda n=account.username: self._delete(n),
            ).pack(side="right", padx=6)

    def _login(self):
        try:
            account = add_account(self.username.get())
        except ValueError as exc:
            self.error.configure(text=str(exc))
            return
        self.on_login(account)

    def _quick(self, username: str):
        try:
            account = add_account(username)
        except ValueError as exc:  
            self.error.configure(text=str(exc))
            return
        self.on_login(account)

    def _delete(self, username: str):
        remove_account(username)
        self.app.on_account_removed(username)
        self.render_accounts()  
