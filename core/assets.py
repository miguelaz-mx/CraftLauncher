import json
import shutil
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

from .constants import RESOURCES_BASE
from .http import download_file, file_ok


def object_path(objects_dir: Path, digest: str) -> Path:
    return objects_dir / digest[:2] / digest


def virtual_assets_dir(assets_dir: Path, index_id: str) -> Path:
    return assets_dir / "virtual" / index_id


def _object_ok(dest: Path, size: int) -> bool:
    if not file_ok(dest):
        return False
    try:
        return size <= 0 or dest.stat().st_size == size
    except OSError:
        return False


def _populate_copy(objects: dict, objects_dir: Path, target_root: Path) -> None:
    root = target_root.resolve()
    for name, obj in objects.items():
        source = object_path(objects_dir, obj["hash"])
        target = (target_root / name).resolve()
        if root not in target.parents or not source.is_file():
            continue
        if target.is_file() and target.stat().st_size == source.stat().st_size:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)


def ensure_assets(
    session: requests.Session,
    index_url: str,
    index_id: str,
    assets_dir: Path,
    progress=None,
    max_workers: int = 16,
    game_dir: Path | None = None,
) -> int:
    indexes_dir = assets_dir / "indexes"
    objects_dir = assets_dir / "objects"
    indexes_dir.mkdir(parents=True, exist_ok=True)
    objects_dir.mkdir(parents=True, exist_ok=True)
    index_file = indexes_dir / f"{index_id}.json"
    data = None
    if file_ok(index_file):
        try:
            data = json.loads(index_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            data = None  # índice corrupto: se vuelve a descargar
    if data is None:
        index_file.unlink(missing_ok=True)
        download_file(session, index_url, index_file, timeout=120)
        data = json.loads(index_file.read_text(encoding="utf-8"))
    objects = data.get("objects", {})

    pending = []
    total_bytes = 0
    seen_digests = set()
    for obj in objects.values():
        digest = obj["hash"]
        if digest in seen_digests:
            continue
        seen_digests.add(digest)
        dest = object_path(objects_dir, digest)
        size = int(obj.get("size") or 0)
        if not _object_ok(dest, size):
            pending.append((digest, dest, size))
            total_bytes += size

    if pending:
        done_count = 0
        total_bytes_done = 0
        errors: list[str] = []

        def fetch(item):
            digest, dest, size = item
            url = RESOURCES_BASE + digest[:2] + "/" + digest
            if dest.exists() and not file_ok(dest, digest):
                dest.unlink(missing_ok=True)  
            download_file(session, url, dest, digest, timeout=90)
            return size

        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {pool.submit(fetch, item): item for item in pending}
            for future in as_completed(futures):
                try:
                    total_bytes_done += future.result()
                except Exception as exc:
                    errors.append(f"{futures[future][0][:8]}: {exc}")
                done_count += 1
                if progress:
                    progress(done_count, len(pending), total_bytes_done, total_bytes)
        if errors:
            raise RuntimeError(f"Fallaron {len(errors)} assets: {'; '.join(errors[:3])}")
    elif progress:
        progress(0, 0, 0, 0)

    if data.get("virtual"):
        _populate_copy(objects, objects_dir, virtual_assets_dir(assets_dir, index_id))
    if data.get("map_to_resources") and game_dir is not None:
        _populate_copy(objects, objects_dir, game_dir / "resources")
    return len(pending)
