import sys

# Superficies
BG = "#0a0c0f"
SIDEBAR = "#0e1115"
PANEL = "#12161b"
PANEL_ALT = "#181d24"
PANEL_HOVER = "#1f2630"
BORDER = "#252d38"

# Texto
TEXT = "#e8eef5"
MUTED = "#8793a1"
DIM = "#586373"

# Acentos
ACCENT = "#22d36b"
ACCENT_HOVER = "#1bb55a"
ACCENT_DARK = "#0f3d24"
ON_ACCENT = "#04140a"
DANGER = "#ef4444"
DANGER_HOVER = "#dc2626"
WARNING = "#f5a524"
INFO = "#38bdf8"

STATES = {
    "loading": ("Cargando…", WARNING),
    "ready": ("Listo para jugar", ACCENT),
    "busy": ("Preparando…", INFO),
    "playing": ("Jugando", ACCENT),
    "error": ("Error", DANGER),
}

if sys.platform.startswith("win"):
    FAMILY, MONO = "Segoe UI", "Consolas"
elif sys.platform == "darwin":
    FAMILY, MONO = "Helvetica Neue", "Menlo"
else:
    FAMILY, MONO = "Noto Sans", "DejaVu Sans Mono"

_fonts: dict = {}


def font(size: int = 13, weight: str = "normal", mono: bool = False):
    """CTkFont cacheada (debe llamarse cuando ya existe la ventana raíz)."""
    import customtkinter as ctk

    key = (size, weight, mono)
    if key not in _fonts:
        _fonts[key] = ctk.CTkFont(family=MONO if mono else FAMILY, size=size, weight=weight)
    return _fonts[key]


def short_path(path: str, limit: int = 38) -> str:
    path = str(path)
    return path if len(path) <= limit else "…" + path[-(limit - 1):]
