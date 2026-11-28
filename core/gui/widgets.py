import customtkinter as ctk

from . import theme
from .theme import font


def card(master, **kw) -> ctk.CTkFrame:
    kw.setdefault("fg_color", theme.PANEL)
    kw.setdefault("border_width", 1)
    kw.setdefault("border_color", theme.BORDER)
    kw.setdefault("corner_radius", 14)
    return ctk.CTkFrame(master, **kw)


def primary_button(master, text, command, image=None, **kw) -> ctk.CTkButton:
    kw.setdefault("height", 38)
    kw.setdefault("corner_radius", 10)
    return ctk.CTkButton(
        master, text=text, command=command, image=image, compound="left",
        fg_color=theme.ACCENT, hover_color=theme.ACCENT_HOVER, text_color=theme.ON_ACCENT,
        font=font(13, "bold"), **kw,
    )


def ghost_button(master, text, command, image=None, anchor="center", **kw) -> ctk.CTkButton:
    kw.setdefault("height", 36)
    kw.setdefault("corner_radius", 10)
    return ctk.CTkButton(
        master, text=text, command=command, image=image, compound="left", anchor=anchor,
        fg_color=theme.PANEL_ALT, hover_color=theme.PANEL_HOVER, text_color=theme.TEXT,
        border_width=1, border_color=theme.BORDER, font=font(13), **kw,
    )


def danger_button(master, text, command, image=None, **kw) -> ctk.CTkButton:
    kw.setdefault("height", 32)
    kw.setdefault("corner_radius", 10)
    return ctk.CTkButton(
        master, text=text, command=command, image=image, compound="left",
        fg_color=theme.DANGER, hover_color=theme.DANGER_HOVER, text_color="white", font=font(12, "bold"), **kw,
    )


def chip(master, text, color=theme.MUTED) -> ctk.CTkLabel:
    return ctk.CTkLabel(
        master, text=f" {text} ", font=font(11, "bold"), text_color=color,
        fg_color=theme.PANEL_ALT, corner_radius=8, height=22,
    )


def label(master, text, size=13, weight="normal", color=theme.TEXT, **kw) -> ctk.CTkLabel:
    return ctk.CTkLabel(master, text=text, font=font(size, weight), text_color=color, **kw)


def entry(master, **kw) -> ctk.CTkEntry:
    kw.setdefault("height", 36)
    return ctk.CTkEntry(
        master, fg_color=theme.PANEL_ALT, border_color=theme.BORDER, text_color=theme.TEXT,
        placeholder_text_color=theme.DIM, corner_radius=10, font=font(13), **kw,
    )


def option_menu(master, **kw) -> ctk.CTkOptionMenu:
    kw.setdefault("height", 34)
    return ctk.CTkOptionMenu(
        master, fg_color=theme.PANEL_ALT, button_color=theme.PANEL_HOVER, button_hover_color=theme.BORDER,
        text_color=theme.TEXT, dropdown_fg_color=theme.PANEL_ALT, dropdown_hover_color=theme.PANEL_HOVER,
        dropdown_text_color=theme.TEXT, corner_radius=10, font=font(13), dropdown_font=font(13), **kw,
    )


def switch(master, text, **kw) -> ctk.CTkSwitch:
    return ctk.CTkSwitch(
        master, text=text, progress_color=theme.ACCENT, button_color=theme.TEXT,
        button_hover_color="white", fg_color=theme.BORDER, text_color=theme.TEXT, font=font(13), **kw,
    )


class ToastHost(ctk.CTkLabel):
    """Aviso flotante (esquina superior derecha) para confirmar acciones o mostrar errores."""

    COLORS = {"info": theme.INFO, "ok": theme.ACCENT, "warn": theme.WARNING, "error": theme.DANGER}

    def __init__(self, master):
        super().__init__(
            master, text="", font=font(13, "bold"), text_color=theme.TEXT, fg_color=theme.PANEL_ALT,
            corner_radius=12, height=44, anchor="w", wraplength=420, justify="left",
        )
        self._job = None

    def show(self, text: str, kind: str = "info", ms: int = 4200) -> None:
        color = self.COLORS.get(kind, theme.INFO)
        self.configure(text=f"  ●  {text}  ", text_color=color)
        self.place(relx=1.0, y=82, x=-24, anchor="ne")
        self.lift()
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(ms, self.place_forget)
