import hashlib
import json
import os
import time
import uuid
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .constants import USER_AGENT


def make_session() -> requests.Session:
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    retry = Retry(total=4, backoff_factor=0.4, status_forcelist=(429, 500, 502, 503, 504))
    adapter = HTTPAdapter(max_retries=retry, pool_connections=16, pool_maxsize=16)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def get_json(session: requests.Session, url: str, timeout: float = 30.0):
    response = session.get(url, timeout=timeout)
    response.raise_for_status()
    return response.json()


def head_size(session: requests.Session, url: str, timeout: float = 20.0) -> int:
    try:
        response = session.head(url, timeout=timeout, allow_redirects=True)
        if response.status_code < 400:
            size = response.headers.get("Content-Length")
            if size is not None:
                return int(size)
    except (requests.RequestException, ValueError):
        pass
    return 0


def _hash_of(path: Path, algorithm: str) -> str:
    digest = hashlib.new(algorithm)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha1_of(path: Path) -> str:
    return _hash_of(path, "sha1")


def sha256_of(path: Path) -> str:
    return _hash_of(path, "sha256")


def file_ok(path: Path, sha1: str | None = None) -> bool:
    try:
        if not path.is_file() or path.stat().st_size == 0:
            return False
        if sha1:
            return sha1_of(path) == sha1.lower()
    except OSError:
        return False
    return True


def atomic_write_text(path: Path, text: str, encoding: str = "utf-8") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.tmp.{uuid.uuid4().hex[:8]}")
    try:
        temp.write_text(text, encoding=encoding)
        _replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _replace(src: Path, dest: Path, attempts: int = 5) -> None:
    for attempt in range(attempts):
        try:
            os.replace(src, dest)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.15 * (attempt + 1))


def download_file(
    session: requests.Session,
    url: str,
    dest: Path,
    sha1: str | None = None,
    progress=None,
    timeout: float = 60.0,
    sha256: str | None = None,
) -> bool:
    if sha256:
        if dest.is_file() and dest.stat().st_size > 0 and sha256_of(dest) == sha256.lower():
            return False
    elif file_ok(dest, sha1):
        return False

    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_name(dest.name + ".part." + uuid.uuid4().hex[:8])
    digest = hashlib.sha1()
    written = 0
    try:
        with session.get(url, stream=True, timeout=timeout) as response:
            response.raise_for_status()
            total = int(response.headers.get("Content-Length") or 0)
            with temp.open("wb") as handle:
                for chunk in response.iter_content(chunk_size=1 << 16):
                    if not chunk:
                        continue
                    handle.write(chunk)
                    digest.update(chunk)
                    written += len(chunk)
                    if progress:
                        progress(written, total)
        if written == 0:
            raise RuntimeError(f"Descarga vacía para {dest.name}: {url}")
        if sha1 and digest.hexdigest() != sha1.lower():
            raise RuntimeError(f"Hash incorrecto para {dest.name}: {url}")
        if sha256 and sha256_of(temp) != sha256.lower():
            raise RuntimeError(f"Hash SHA256 incorrecto para {dest.name}: {url}")
        _replace(temp, dest)
        return True
    finally:
        temp.unlink(missing_ok=True)


def save_json(path: Path, data) -> None:
    atomic_write_text(path, json.dumps(data, indent=2))
