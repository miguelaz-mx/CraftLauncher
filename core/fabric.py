import json
import time
from pathlib import Path

import requests

from .constants import FABRIC_META_BASE, launcher_dir
from .http import atomic_write_text, get_json, save_json

_CACHE = launcher_dir() / "cache" / "fabric.json"
_TTL = 6 * 3600


def _cache_load(ignore_ttl: bool = False) -> dict | None:
    if not _CACHE.is_file():
        return None
    if not ignore_ttl and time.time() - _CACHE.stat().st_mtime >= _TTL:
        return None
    try:
        data = json.loads(_CACHE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) and data.get("loaders") else None


def _cache_save(data: dict) -> None:
    atomic_write_text(_CACHE, json.dumps(data))


def fetch_fabric_meta(session: requests.Session, force: bool = False) -> dict:
    if not force:
        cached = _cache_load()
        if cached:
            return cached
    try:
        loaders = get_json(session, f"{FABRIC_META_BASE}/versions/loader")
        games = get_json(session, f"{FABRIC_META_BASE}/versions/game")
    except (requests.RequestException, ValueError):
        stale = _cache_load(ignore_ttl=True)  
        if stale:
            return stale
        raise
    data = {
        "loaders": [{"version": item["version"], "stable": bool(item.get("stable"))} for item in loaders],
        "games": [{"version": item["version"], "stable": bool(item.get("stable"))} for item in games],
        "fetched_at": time.time(),
    }
    _cache_save(data)
    return data


def loader_versions(session: requests.Session, stable_only: bool = False) -> list[str]:
    meta = fetch_fabric_meta(session)
    versions = [item["version"] for item in meta["loaders"]]
    if not versions:
        raise RuntimeError("Fabric no devolvió ninguna versión de loader")
    if stable_only:
        stable = [item["version"] for item in meta["loaders"] if item["stable"]]
        return stable or versions
    return versions


def supported_game_versions(session: requests.Session) -> set[str]:
    meta = fetch_fabric_meta(session)
    return {item["version"] for item in meta["games"]}


def get_profile(session: requests.Session, game_version: str, loader_version: str) -> dict:
    url = f"{FABRIC_META_BASE}/versions/loader/{game_version}/{loader_version}/profile/json"
    return get_json(session, url)


def save_profile(paths: dict, profile: dict) -> Path:
    version_id = profile["id"]
    dest = paths["versions"] / version_id / f"{version_id}.json"
    save_json(dest, profile)
    return dest


def merge_profiles(base: dict, profile: dict) -> dict:
    merged = {
        "id": profile["id"],
        "inheritsFrom": base["id"],
        "type": profile.get("type", "release"),
        "mainClass": profile.get("mainClass", base.get("mainClass")),
        "time": profile.get("time", base.get("time")),
        "releaseTime": profile.get("releaseTime", base.get("releaseTime")),
        "assets": base.get("assets"),
        "assetIndex": base.get("assetIndex"),
        "downloads": base.get("downloads"),
        "javaVersion": base.get("javaVersion"),
        "logging": base.get("logging"),
        "libraries": list(base.get("libraries", [])) + list(profile.get("libraries", [])),
    }
    base_args = base.get("arguments")
    prof_args = profile.get("arguments") or {}
    if base_args or prof_args:
        merged["arguments"] = {
            "jvm": list(prof_args.get("jvm", [])) + list((base_args or {}).get("jvm", [])),
            "game": list((base_args or {}).get("game", [])) + list(prof_args.get("game", [])),
        }
    if "minecraftArguments" in base:
        merged["minecraftArguments"] = base["minecraftArguments"]
    return merged
