import json
import shutil
from pathlib import Path

from .constants import launcher_dir
from .http import atomic_write_text
from .sysutil import safe_filename

SKINS_DIR = launcher_dir() / "skins"
SKINS_DB = launcher_dir() / "skins.json"
VALID_SIZES = {(64, 64), (64, 32), (128, 128), (128, 64)}


def ensure_dirs() -> None:
    SKINS_DIR.mkdir(parents=True, exist_ok=True)


def load_skins_db() -> dict:
    ensure_dirs()
    if not SKINS_DB.is_file():
        return {}
    try:
        data = json.loads(SKINS_DB.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        pass
    return {}


def save_skins_db(data: dict) -> None:
    ensure_dirs()
    atomic_write_text(SKINS_DB, json.dumps(data, indent=2))


def _validate_png(path: Path) -> None:
    """Comprueba que sea un PNG real con un tamaño de skin válido (si Pillow está disponible)."""
    try:
        from PIL import Image
    except ImportError: 
        return
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            size = image.size
    except Exception as exc:
        raise ValueError("El archivo no es una imagen PNG válida") from exc
    if size not in VALID_SIZES:
        raise ValueError(f"Tamaño de skin no válido ({size[0]}x{size[1]}); usa 64x64 o 64x32")


def import_skin(username: str, src_path: str | Path, model: str = "classic") -> Path:
    ensure_dirs()
    src = Path(src_path).expanduser()
    if not src.is_file():
        raise FileNotFoundError("Archivo de skin no encontrado")
    if src.suffix.lower() != ".png":
        raise ValueError("El skin debe ser un archivo .PNG")
    _validate_png(src)
    dest = SKINS_DIR / f"{safe_filename(username, 'skin')}.png"
    shutil.copy2(src, dest)
    db = load_skins_db()
    db[username] = {"path": str(dest), "model": model}
    save_skins_db(db)
    return dest


def get_skin_for(username: str) -> dict | None:
    info = load_skins_db().get(username)
    if not info:
        return None
    if Path(info.get("path", "")).is_file():
        return info
    return None


def list_custom_skins() -> list[dict]:
    ensure_dirs()
    return [{"name": p.stem, "path": p} for p in SKINS_DIR.glob("*.png")]
