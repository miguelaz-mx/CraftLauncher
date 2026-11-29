
import os
import platform
import shutil
import sys
from pathlib import Path

LAUNCHER_NAME = "CraftLauncher"
LAUNCHER_VERSION = "1.1.2"
USER_AGENT = f"{LAUNCHER_NAME}/{LAUNCHER_VERSION}"

VERSION_MANIFEST_URL = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
LIBRARIES_BASE = "https://libraries.minecraft.net/"
RESOURCES_BASE = "https://resources.download.minecraft.net/"
FABRIC_META_BASE = "https://meta.fabricmc.net/v2"
ADOPTIUM_API = "https://api.adoptium.net/v3"
NEWS_FEED_URL = "https://launchercontent.mojang.com/v2/javaPatchNotes.json"
NEWS_CONTENT_BASE = "https://launchercontent.mojang.com/"
NEWS_PAGE_URL = "https://www.minecraft.net/en-us/updates"

LOG4J_NO_LOOKUPS = "-Dlog4j2.formatMsgNoLookups=true"

APP_DIR = "CraftLauncher"

def current_os() -> str:
    system = platform.system()
    return {
        "Linux": "linux",
        "Darwin": "osx",
        "Windows": "windows",
    }.get(system, system.lower())


def _xdg_dir(variable: str, fallback: Path) -> Path:
    value = os.environ.get(variable)
    return Path(value).expanduser() / APP_DIR if value else fallback / APP_DIR


def config_dir() -> Path:
    override = os.environ.get("CRAFTLAUNCHER_DIR")

    if override:
        path = Path(override).expanduser() / "config"
    elif current_os() == "windows":
        base = Path(os.environ.get("APPDATA", Path.home()))
        path = base / APP_DIR
    else:
        path = _xdg_dir(
            "XDG_CONFIG_HOME",
            Path.home() / ".config"
        )

    path.mkdir(parents=True, exist_ok=True)
    return path


def data_dir() -> Path:
    override = os.environ.get("CRAFTLAUNCHER_DIR")

    if override:
        path = Path(override).expanduser()
    elif current_os() == "windows":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home()))
        path = base / APP_DIR / "data"
    else:
        path = _xdg_dir(
            "XDG_DATA_HOME",
            Path.home() / ".local" / "share"
        )

    path.mkdir(parents=True, exist_ok=True)
    return path


def cache_dir() -> Path:
    override = os.environ.get("CRAFTLAUNCHER_DIR")

    if override:
        path = Path(override).expanduser() / "cache"
    elif current_os() == "windows":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home()))
        path = base / APP_DIR / "cache"
    else:
        path = _xdg_dir(
            "XDG_CACHE_HOME",
            Path.home() / ".cache"
        )

    path.mkdir(parents=True, exist_ok=True)
    return path

def launcher_dir() -> Path:
    """Directorio persistente de datos del launcher."""
    return data_dir()


def _migrate_legacy_data() -> None:
    """Migra los datos antiguos sin sobrescribir archivos existentes."""
    legacy = Path.home() / ".craftlauncher"

    if not legacy.is_dir():
        return

    destinations = {
        "config.json": config_dir(),
        "accounts.json": data_dir(),
        "skins.json": data_dir(),
        "skins": data_dir(),
        "java": data_dir(),
        "cache": cache_dir(),
    }

    for name, destination in destinations.items():
        source = legacy / name
        target = destination / name

        if not source.exists():
            continue

        if target.exists():
            continue

        try:
            shutil.move(str(source), str(target))
        except OSError:
            pass

def app_root() -> Path:
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen:
        return Path(frozen)
    return Path(__file__).resolve().parent.parent


def assets_dir() -> Path:
    override = os.environ.get("CRAFTLAUNCHER_ASSETS")
    return Path(override) if override else app_root() / "assets"


def current_os() -> str:
    system = platform.system()
    return {
        "Linux": "linux",
        "Darwin": "osx",
        "Windows": "windows"
    }.get(system, system.lower())


_migrate_legacy_data()


def current_arch() -> str:
    machine = platform.machine().lower()

    if machine in ("x86", "i386", "i686"):
        return "x86"

    if machine in ("arm64", "aarch64"):
        return "arm64"

    return "x86_64"


def is_windows() -> bool:
    return current_os() == "windows"


def is_macos() -> bool:
    return current_os() == "osx"
