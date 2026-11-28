import os
import platform
import sys
from pathlib import Path

LAUNCHER_NAME = "CraftLauncher"
LAUNCHER_VERSION = "1.1.0"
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


def launcher_dir() -> Path:
    override = os.environ.get("CRAFTLAUNCHER_DIR")
    base = Path(override) if override else Path.home() / ".craftlauncher"
    base.mkdir(parents=True, exist_ok=True)
    return base


def app_root() -> Path:
    """Carpeta del proyecto (o del bundle si se empaqueta con PyInstaller)."""
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen:
        return Path(frozen)
    return Path(__file__).resolve().parent.parent


def assets_dir() -> Path:
    """Carpeta `assets/` con logos, iconos y banners (opcional: hay fallback generado)."""
    override = os.environ.get("CRAFTLAUNCHER_ASSETS")
    return Path(override) if override else app_root() / "assets"


def current_os() -> str:
    system = platform.system()
    return {"Linux": "linux", "Darwin": "osx", "Windows": "windows"}.get(system, system.lower())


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
