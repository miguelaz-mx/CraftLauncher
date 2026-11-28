import json
import time
from pathlib import Path

import requests

from .constants import VERSION_MANIFEST_URL, launcher_dir
from .http import atomic_write_text, get_json

_CACHE_DIR = launcher_dir() / "cache"
_MANIFEST_CACHE = _CACHE_DIR / "manifest.json"
_MANIFEST_TTL = 6 * 3600


class VersionService:
    def __init__(self, paths: dict, session: requests.Session):
        self.paths = paths
        self.session = session
        self._manifest = None
        self.offline = False  
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)

    # ---- manifiesto -------------------------------------------------------------------------
    def _read_cache(self) -> dict | None:
        try:
            data = json.loads(_MANIFEST_CACHE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            return None
        return data if isinstance(data, dict) and isinstance(data.get("versions"), list) else None

    def manifest(self, force: bool = False) -> dict:
        if self._manifest and not force:
            return self._manifest
        if not force and _MANIFEST_CACHE.is_file():
            age = time.time() - _MANIFEST_CACHE.stat().st_mtime
            if age < _MANIFEST_TTL:
                cached = self._read_cache()
                if cached:
                    self._manifest = cached
                    return cached
        try:
            data = get_json(self.session, VERSION_MANIFEST_URL)
            if not isinstance(data, dict) or not isinstance(data.get("versions"), list):
                raise ValueError("Manifiesto de versiones con formato inesperado")
        except (requests.RequestException, ValueError):

            stale = self._read_cache()
            if stale:
                self.offline = True
                self._manifest = stale
                return stale
            raise
        atomic_write_text(_MANIFEST_CACHE, json.dumps(data))
        self.offline = False
        self._manifest = data
        return data

    def version_entry(self, version_id: str) -> dict:
        for entry in self.manifest()["versions"]:
            if entry["id"] == version_id:
                return entry
        raise KeyError(f"Versión no encontrada en el manifiesto: {version_id}")

  
    def installed_ids(self) -> set[str]:
        """IDs de versiones con .json y .jar completos en disco."""
        found = set()
        root = self.paths["versions"]
        if not root.is_dir():
            return found
        for child in root.iterdir():
            if (child / f"{child.name}.json").is_file() and (child / f"{child.name}.jar").is_file():
                found.add(child.name)
        return found

    def _installed_only_entries(self, known: set[str]) -> list[dict]:
        """Versiones locales que no están en el manifiesto (útil sin conexión)."""
        entries = []
        root = self.paths["versions"]
        if not root.is_dir():
            return entries
        for child in root.iterdir():
            jar = child / f"{child.name}.jar"
            meta = child / f"{child.name}.json"
            if child.name in known or not (jar.is_file() and meta.is_file()):
                continue
            try:
                data = json.loads(meta.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError, UnicodeDecodeError):
                continue
            if data.get("inheritsFrom") or not (data.get("downloads") or {}).get("client"):
                continue  
            entries.append(
                {
                    "id": child.name,
                    "type": data.get("type", "release"),
                    "releaseTime": data.get("releaseTime", ""),
                    "local": True,
                }
            )
        return entries

    def list_versions(self) -> list[dict]:
        try:
            entries = list(self.manifest()["versions"])
        except (requests.RequestException, ValueError, KeyError, OSError):
            local = self._installed_only_entries(set())
            if not local:
                raise
            self.offline = True
            return local
        return entries + self._installed_only_entries({e["id"] for e in entries})


    def version_json(self, version_id: str, force: bool = False) -> dict:
        local = self.paths["versions"] / version_id / f"{version_id}.json"
        if local.is_file() and not force:
            try:
                data = json.loads(local.read_text(encoding="utf-8"))
                if data.get("id") == version_id or data.get("inheritsFrom"):
                    return data
            except (OSError, json.JSONDecodeError, UnicodeDecodeError):
                pass
        entry = self.version_entry(version_id)
        data = get_json(self.session, entry["url"])
        atomic_write_text(local, json.dumps(data, indent=2))
        return data

    def download_version_json(self, data: dict) -> Path:
        version_id = data["id"]
        local = self.paths["versions"] / version_id / f"{version_id}.json"
        atomic_write_text(local, json.dumps(data, indent=2))
        return local


def sort_versions(entries: list[dict]) -> list[dict]:
    def by_time(items):
        return sorted(items, key=lambda e: e.get("releaseTime", ""), reverse=True)

    releases = by_time([e for e in entries if e.get("type") == "release"])
    snapshots = by_time([e for e in entries if e.get("type") == "snapshot"])
    old = by_time([e for e in entries if e.get("type") not in ("release", "snapshot")])
    return releases + snapshots + old
