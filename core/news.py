from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from urllib.parse import urljoin

import requests

from .constants import NEWS_CONTENT_BASE, NEWS_FEED_URL, NEWS_PAGE_URL, launcher_dir
from .http import atomic_write_text, download_file

_CACHE_DIR = launcher_dir() / "cache"
_FEED_CACHE = _CACHE_DIR / "news.json"
_IMAGES_DIR = _CACHE_DIR / "news"
_TTL = 3 * 3600


def local_news() -> list[dict]:
    """Tarjetas siempre disponibles (sin conexión): sirven también como respaldo visual."""
    return [
        {
            "title": "Mods con Fabric en un clic",
            "tag": "Consejo",
            "text": "Activa Fabric en Versiones y busca mods en Modrinth sin salir del launcher.",
            "image": None,
            "url": "",
            "page": "mods",
            "seed": 3,
        },
        {
            "title": "Ajusta la memoria RAM",
            "tag": "Rendimiento",
            "text": "Entre 4 y 6 GB suele ir perfecto para Vanilla; más para modpacks pesados.",
            "image": None,
            "url": "",
            "page": "settings",
            "seed": 11,
        },
        {
            "title": "Tu mundo, tus reglas",
            "tag": "Launcher",
            "text": "Cambia de cuenta, skin o versión desde la barra superior cuando quieras.",
            "image": None,
            "url": "",
            "page": "versions",
            "seed": 19,
        },
    ]


def _read_feed_cache(ignore_ttl: bool = False) -> list | None:
    try:
        if not ignore_ttl and time.time() - _FEED_CACHE.stat().st_mtime > _TTL:
            return None
        data = json.loads(_FEED_CACHE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    return data if isinstance(data, list) else None


def _parse_entries(payload) -> list[dict]:
    """Interpreta el feed de forma defensiva: cualquier campo puede faltar."""
    entries = payload.get("entries") if isinstance(payload, dict) else None
    items = []
    for entry in entries or []:
        if not isinstance(entry, dict) or not entry.get("title"):
            continue
        image = entry.get("image") if isinstance(entry.get("image"), dict) else {}
        image_url = image.get("url") or ""
        items.append(
            {
                "title": str(entry["title"]),
                "tag": str(entry.get("type") or "novedad").capitalize(),
                "text": str(entry.get("shortText") or entry.get("version") or ""),
                "image_url": urljoin(NEWS_CONTENT_BASE, image_url.lstrip("/")) if image_url else "",
                "url": NEWS_PAGE_URL,
                "date": str(entry.get("date") or "")[:10],
            }
        )
    return items


def fetch_news(session: requests.Session, limit: int = 3, timeout: float = 12.0) -> list[dict]:
    """Devuelve `limit` tarjetas. Nunca lanza: ante cualquier fallo regresa las tarjetas locales."""
    items = _read_feed_cache()
    if items is None:
        try:
            response = session.get(NEWS_FEED_URL, timeout=timeout)
            response.raise_for_status()
            items = _parse_entries(response.json())
            if items:
                atomic_write_text(_FEED_CACHE, json.dumps(items))
        except (requests.RequestException, ValueError, OSError):
            items = _read_feed_cache(ignore_ttl=True) or []
    items = items[:limit]
    for item in items:
        item["image"] = None
        url = item.get("image_url")
        if not url:
            continue
        name = hashlib.sha1(url.encode("utf-8")).hexdigest()[:16] + ".img"
        dest = _IMAGES_DIR / name
        try:
            if not dest.is_file():
                download_file(session, url, dest, timeout=timeout)
            item["image"] = str(dest)
        except (requests.RequestException, RuntimeError, OSError):
            item["image"] = None
    if len(items) < limit:
        items += local_news()[: limit - len(items)]
    return items
