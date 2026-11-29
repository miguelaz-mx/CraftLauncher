
import json
import os
from copy import deepcopy
from pathlib import Path

from .constants import config_dir, current_os
from .http import atomic_write_text


CONFIG_FILE = config_dir() / "config.json"


def default_game_dir() -> str:
    """Devuelve la ubicación predeterminada de Minecraft."""
    if current_os() == "windows":
        appdata = os.environ.get("APPDATA")
        if appdata:
            return str(Path(appdata) / ".minecraft")

    return str(Path.home() / ".minecraft")


DEFAULTS = {
    "game_dir": default_game_dir(),
    "ram_mb": 4096,
    "java_path": "",
    "resolution_width": 0,
    "resolution_height": 0,
    "fullscreen": False,
    "extra_jvm_args": "",
    "keep_open": True,
    "show_snapshots": False,
    "last_version": "",
    "last_account": "",
    "use_fabric": False,
    "fabric_loader": "",
    "show_news": True,
    "modrinth_installed": {},
}

RAM_MIN_MB = 512
RAM_MAX_MB = 65536


def _coerce(key: str, value, default):
    """Convierte un valor leído del JSON al tipo del valor por defecto; si no se puede, usa el default."""
    if isinstance(default, bool):
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "yes", "si", "sí", "on")
        return bool(value) if isinstance(value, (int, float)) else default

    if isinstance(default, int):
        try:
            number = int(float(value))
        except (TypeError, ValueError):
            return default

        if key == "ram_mb":
            return max(RAM_MIN_MB, min(RAM_MAX_MB, number))

        return max(0, number)

    if isinstance(default, str):
        return value if isinstance(value, str) else default

    if isinstance(default, dict):
        return value if isinstance(value, dict) else deepcopy(default)

    return value


def load_settings() -> dict:
    config = deepcopy(DEFAULTS)

    if CONFIG_FILE.is_file():
        try:
            loaded = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            loaded = None

        if isinstance(loaded, dict):
            for key, value in loaded.items():
                if key in config:
                    config[key] = _coerce(key, value, DEFAULTS[key])

    if not str(config.get("game_dir") or "").strip():
        config["game_dir"] = DEFAULTS["game_dir"]

    return config


def save_settings(config: dict) -> None:
    payload = {
        key: _coerce(key, config.get(key, DEFAULTS[key]), DEFAULTS[key])
        for key in DEFAULTS
    }

    atomic_write_text(CONFIG_FILE, json.dumps(payload, indent=2))


def game_paths(config: dict) -> dict:
    game_dir = Path(
        config.get("game_dir") or DEFAULTS["game_dir"]
    ).expanduser()

    return {
        "game_dir": game_dir,
        "versions": game_dir / "versions",
        "libraries": game_dir / "libraries",
        "assets": game_dir / "assets",
        "asset_indexes": game_dir / "assets" / "indexes",
        "asset_objects": game_dir / "assets" / "objects",
        "log_configs": game_dir / "assets" / "log_configs",
        "logs": game_dir / "logs",
        "mods": game_dir / "mods",
        "resourcepacks": game_dir / "resourcepacks",
        "shaderpacks": game_dir / "shaderpacks",
        "saves": game_dir / "saves",
    }


def ensure_game_dirs(config: dict) -> Path:
    paths = game_paths(config)

    for path in paths.values():
        path.mkdir(parents=True, exist_ok=True)

    return paths["game_dir"]
