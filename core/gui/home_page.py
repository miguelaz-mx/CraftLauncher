import threading

import customtkinter as ctk

from .. import news as news_mod
from ..constants import launcher_dir
from ..settings import game_paths
from ..sysutil import open_path
from . import theme
from .theme import font, short_path
from .util import alive, bridge, open_url
from .widgets import card, chip, ghost_button, label

BANNER_H = 220

PLAY_STYLES = {
    "loading": ("CARGANDO…", False, theme.PANEL_ALT, theme.PANEL_ALT, theme.DIM),
    "ready": ("JUGAR", True, theme.ACCENT, theme.ACCENT_HOVER, theme.ON_ACCENT),
    "busy": ("PREPARANDO…", False, theme.PANEL_ALT, theme.PANEL_ALT, theme.INFO),
    "playing": ("JUGANDO", False, theme.ACCENT_DARK, theme.ACCENT_DARK, theme.ACCENT),
    "error": ("REINTENTAR", True, theme.DANGER, theme.DANGER_HOVER, "#ffffff"),
}


class NewsCard(ctk.CTkFrame):
    IMG_W, IMG_H = 214, 120

    def __init__(self, master, app, item: dict):
        super().__init__(master, fg_color=theme.PANEL, border_width=1, border_color=theme.BORDER, corner_radius=14)
        self.app, self.item = app, item
        self.grid_columnconfigure(0, weight=1)
        art = ctk.CTkLabel(self, text="", image=app.images.news(item, self.IMG_W, self.IMG_H), fg_color="transparent")
        art.grid(row=0, column=0, padx=1, pady=(1, 0))
        meta = ctk.CTkFrame(self, fg_color="transparent")
        meta.grid(row=1, column=0, sticky="ew", padx=12, pady=(10, 0))
        chip(meta, item.get("tag", "Novedad"), theme.ACCENT).pack(side="left")
        if item.get("date"):
            label(meta, item["date"], 11, color=theme.DIM).pack(side="left", padx=8)
        title = label(self, item.get("title", ""), 14, "bold", anchor="w", justify="left", wraplength=190)
        title.grid(row=2, column=0, sticky="ew", padx=12, pady=(8, 0))
        text = label(self, item.get("text", ""), 12, color=theme.MUTED, anchor="w", justify="left", wraplength=190)
        text.grid(row=3, column=0, sticky="ew", padx=12, pady=(2, 14))
        for widget in (self, art, meta, title, text):
            widget.bind("<Button-1>", lambda _e: self._open())
            widget.bind("<Enter>", lambda _e: self.configure(border_color=theme.ACCENT))
            widget.bind("<Leave>", lambda _e: self.configure(border_color=theme.BORDER))

    def _open(self):
        if self.item.get("page"):
            self.app.go(self.item["page"])
        elif self.item.get("url"):
            open_url(self.item["url"])


class HomePage(ctk.CTkScrollableFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent", corner_radius=0,
                         scrollbar_button_color=theme.BORDER, scrollbar_button_hover_color=theme.DIM)
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self._banner_w = 0
        self._resize_job = None
        self._news_loading = False
        self._build_hero()
        self._build_lower()
        self.render_news(news_mod.local_news())

    def _build_hero(self):
        hero = card(self, corner_radius=16)
        hero.grid(row=0, column=0, sticky="ew", padx=26, pady=(18, 14))
        hero.grid_columnconfigure(0, weight=1)
        self.hero = hero
        self.banner = ctk.CTkLabel(hero, text="", fg_color="transparent")
        self.banner.grid(row=0, column=0, padx=1, pady=(1, 0), sticky="ew")
        hero.bind("<Configure>", self._on_resize)

        strip = ctk.CTkFrame(hero, fg_color="transparent")
        strip.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 20))
        strip.grid_columnconfigure(0, weight=1)

        info = ctk.CTkFrame(strip, fg_color="transparent")
        info.grid(row=0, column=0, sticky="w")
        self.hero_title = label(info, "Minecraft", 26, "bold", anchor="w")
        self.hero_title.pack(anchor="w")
        self.chips = ctk.CTkFrame(info, fg_color="transparent")
        self.chips.pack(anchor="w", pady=(6, 8))
        status = ctk.CTkFrame(info, fg_color="transparent")
        status.pack(anchor="w")
        self.dot = label(status, "●", 14, color=theme.WARNING)
        self.dot.pack(side="left")
        self.status = label(status, "Cargando…", 13, color=theme.MUTED)
        self.status.pack(side="left", padx=(6, 0))

        play = ctk.CTkFrame(strip, fg_color="transparent")
        play.grid(row=0, column=1, sticky="e", padx=(20, 0))
        self.play_btn = ctk.CTkButton(
            play, text="CARGANDO…", width=260, height=62, corner_radius=14, font=font(20, "bold"),
            image=self.app.images.icon("play", 22, theme.ON_ACCENT), compound="left", command=self.app.play,
        )
        self.play_btn.pack()
        self.progress = ctk.CTkProgressBar(play, width=260, height=6, progress_color=theme.ACCENT, fg_color=theme.PANEL_ALT)
        self.progress.set(0)
        self.progress.pack(pady=(12, 4))
        self.progress_text = label(play, "", 11, color=theme.MUTED)
        self.progress_text.pack()

    def _on_resize(self, event):
        if abs(event.width - 2 - self._banner_w) < 8:
            return
        if self._resize_job:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(70, self._render_banner)

    def _render_banner(self):
        self._resize_job = None
        width = max(300, self.hero.winfo_width() - 2)
        self._banner_w = width
        self.banner.configure(image=self.app.images.banner(width, BANNER_H))

    def _build_lower(self):
        lower = ctk.CTkFrame(self, fg_color="transparent")
        lower.grid(row=1, column=0, sticky="ew", padx=26, pady=(0, 24))
        lower.grid_columnconfigure(0, weight=1)

        left = ctk.CTkFrame(lower, fg_color="transparent")
        left.grid(row=0, column=0, sticky="new")
        left.grid_columnconfigure(0, weight=1)
        head = ctk.CTkFrame(left, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        label(head, "Novedades", 17, "bold").pack(side="left")
        ghost_button(head, "", self.load_news, image=self.app.images.icon("refresh", 16, theme.MUTED), width=36, height=30).pack(side="right")
        self.news_row = ctk.CTkFrame(left, fg_color="transparent")
        self.news_row.grid(row=1, column=0, sticky="ew")

        side = ctk.CTkFrame(lower, fg_color="transparent")
        side.grid(row=0, column=1, sticky="new", padx=(18, 0))
        label(side, "Accesos rápidos", 17, "bold").pack(anchor="w", pady=(0, 10))
        quick = card(side, width=290)
        quick.pack(fill="x")
        icons = self.app.images.icon
        actions = [
            ("Carpeta del juego", "folder", lambda: self._open("game_dir")),
            ("Carpeta de mods", "cube", lambda: self._open("mods")),
            ("Cambiar skin", "shirt", self.app.open_skin),
            ("Buscar mods", "search", self.app.open_mod_browser),
            ("Registros", "terminal", lambda: self.app.go("console")),
        ]
        for text, icon, command in actions:
            ghost_button(quick, text, command, image=icons(icon, 18, theme.ACCENT), anchor="w", width=262).pack(padx=14, pady=(14 if text == actions[0][0] else 4, 4 if text != actions[-1][0] else 14))
        self.summary = card(side)
        self.summary.pack(fill="x", pady=(14, 0))
        self.summary_labels = {}
        for key in ("RAM", "Java", "Carpeta"):
            row = ctk.CTkFrame(self.summary, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=(12 if key == "RAM" else 2, 12 if key == "Carpeta" else 2))
            label(row, key, 12, color=theme.MUTED).pack(side="left")
            value = label(row, "", 12, "bold")
            value.pack(side="right")
            self.summary_labels[key] = value

    def _open(self, key: str):
        try:
            path = game_paths(self.app.config_data)[key]
            path.mkdir(parents=True, exist_ok=True)
            open_path(path)
        except Exception as exc:  # noqa: BLE001
            self.app.toast(f"No se pudo abrir la carpeta: {exc}", "error")

    def load_news(self):
        if self._news_loading or not self.app.config_data.get("show_news", True):
            return
        self._news_loading = True

        def worker():
            try:
                items = news_mod.fetch_news(self.app.session, limit=3)
            except Exception:  
                items = news_mod.local_news()
            bridge.post(self.render_news, items)

        threading.Thread(target=worker, daemon=True).start()

    def render_news(self, items: list[dict]):
        self._news_loading = False
        if not alive(self):
            return
        for child in self.news_row.winfo_children():
            child.destroy()
        for col in range(3):
            self.news_row.grid_columnconfigure(col, weight=1, uniform="news")
        for col, item in enumerate(items[:3]):
            NewsCard(self.news_row, self.app, item).grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 7, 7 if col < 2 else 0))

    def refresh(self):
        app = self.app
        version = app.selected_version or "—"
        self.hero_title.configure(text=f"Minecraft {version}")
        for child in self.chips.winfo_children():
            child.destroy()
        loader = f"Fabric {app.fabric_loader}" if app.use_fabric and app.fabric_loader else ("Fabric" if app.use_fabric else "Vanilla")
        chip(self.chips, loader, theme.ACCENT if app.use_fabric else theme.MUTED).pack(side="left", padx=(0, 6))
        chip(self.chips, "Instalada" if version in app.installed else "Se descargará", theme.INFO if version in app.installed else theme.WARNING).pack(side="left", padx=(0, 6))
        if app.current_account:
            chip(self.chips, app.current_account.username, theme.TEXT).pack(side="left")
        cfg = app.config_data
        self.summary_labels["RAM"].configure(text=f"{cfg.get('ram_mb', 4096) / 1024:.1f} GB")
        self.summary_labels["Java"].configure(text="Manual" if cfg.get("java_path") else "Automático")
        self.summary_labels["Carpeta"].configure(text=short_path(cfg.get("game_dir", ""), 22))
        self.refresh_state()

    def refresh_state(self):
        app = self.app
        text, color = theme.STATES.get(app.launch_state, theme.STATES["ready"])
        self.dot.configure(text_color=color)
        self.status.configure(text=app.state_text or text)
        label_text, enabled, bg, hover, fg = PLAY_STYLES.get(app.launch_state, PLAY_STYLES["ready"])
        if app.launch_state == "ready" and not app.selected_version:
            label_text, enabled, bg, hover, fg = PLAY_STYLES["loading"]
        icon = self.app.images.icon("play", 22, fg) if enabled or app.launch_state == "playing" else None
        self.play_btn.configure(
            text=label_text, state="normal" if enabled else "disabled", fg_color=bg, hover_color=hover,
            text_color=fg, text_color_disabled=fg, image=icon or self.app.images.icon("play", 22, fg),
        )

    def set_progress(self, fraction: float | None, text: str = ""):
        self.progress.set(0 if fraction is None else max(0.0, min(1.0, fraction)))
        self.progress_text.configure(text=text)
