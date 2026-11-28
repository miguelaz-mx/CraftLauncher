from pathlib import Path

import requests

from .constants import LIBRARIES_BASE
from .http import download_file
from .natives import native_artifact
from .rules import rules_allow


def maven_path(name: str) -> str:
    parts = name.split(":")
    if len(parts) < 3:
        raise ValueError(f"Coordenada maven inválida: {name}")
    group, artifact, version = parts[0], parts[1], parts[2]
    classifier = parts[3] if len(parts) > 3 else None
    filename = f"{artifact}-{version}-{classifier}.jar" if classifier else f"{artifact}-{version}.jar"
    return f"{group.replace('.', '/')}/{artifact}/{version}/{filename}"


def lib_download_info(lib: dict, classifier_artifact: dict | None = None) -> tuple[str, str | None, str]:
    if classifier_artifact is not None:
        url = classifier_artifact.get("url") or LIBRARIES_BASE + classifier_artifact["path"]
        return url, classifier_artifact.get("sha1"), classifier_artifact["path"]
    artifact = lib.get("downloads", {}).get("artifact")
    if artifact and artifact.get("path"):
        url = artifact.get("url") or LIBRARIES_BASE + artifact["path"]
        return url, artifact.get("sha1"), artifact["path"]
    base = lib.get("url") or LIBRARIES_BASE
    if not base.endswith("/"):
        base += "/"
    rel = maven_path(lib["name"])
    sha1 = lib.get("sha1")
    return base + rel, sha1, rel


def _dedupe_key(lib: dict) -> str:
    """group:artifact[:classifier] sin versión: dos versiones de la misma biblioteca chocan."""
    parts = lib.get("name", "").split(":")
    if len(parts) >= 4:
        return ":".join([parts[0], parts[1], parts[3]])
    return ":".join(parts[:2]) if len(parts) >= 2 else lib.get("name", "")


def collect_libraries(version_jsons: list[dict], system: str, arch: str, features: dict):
    """Devuelve (bibliotecas del classpath, descargas de nativos).

    Si una misma biblioteca aparece con versiones distintas (p. ej. vanilla + Fabric), se queda
    con la última, igual que el launcher oficial.
    """
    classpath: dict[str, tuple[dict, None]] = {}
    native_downloads = []
    native_seen = set()
    for version_json in version_jsons:
        for lib in version_json.get("libraries", []):
            if not rules_allow(lib, system=system, arch=arch, features=features):
                continue
            artifact, _classifier = native_artifact(lib, system)
            if artifact is not None:
                marker = artifact.get("path") or lib.get("name")
                if marker not in native_seen:
                    native_seen.add(marker)
                    native_downloads.append((lib, artifact))
                if not modern_is_natives_only(lib):
                    artifact_entry = lib.get("downloads", {}).get("artifact")
                    if artifact_entry and artifact_entry.get("path"):
                        classpath[_dedupe_key(lib)] = (lib, None)
                continue
            if lib.get("natives"):
                continue  
            try:
                if not lib.get("downloads", {}).get("artifact", {}).get("path"):
                    maven_path(lib["name"])
            except (ValueError, KeyError):
                continue
            classpath[_dedupe_key(lib)] = (lib, None)
    return list(classpath.values()), native_downloads


def modern_is_natives_only(lib: dict) -> bool:
    parts = lib.get("name", "").split(":")
    return len(parts) >= 4 and parts[3].startswith("natives")


def ensure_libraries(
    session: requests.Session,
    classpath_libs: list[tuple[dict, dict | None]],
    native_downloads: list[tuple[dict, dict]],
    libraries_dir: Path,
    progress=None,
) -> list[Path]:
    from concurrent.futures import ThreadPoolExecutor, as_completed

    tasks = {}
    for lib, artifact in classpath_libs:
        url, sha1, rel = lib_download_info(lib, artifact)
        tasks[libraries_dir / rel] = (url, sha1)
    for lib, artifact in native_downloads:
        url, sha1, rel = lib_download_info(lib, artifact)
        tasks[libraries_dir / rel] = (url, sha1)
    total = len(tasks)
    done = 0
    errors: list[str] = []
    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = {
            pool.submit(download_file, session, url, dest, sha1, None, 60.0): dest
            for dest, (url, sha1) in tasks.items()
        }
        for future in as_completed(futures):
            try:
                future.result()
            except Exception as exc: 
                errors.append(f"{futures[future].name}: {exc}")
            done += 1
            if progress:
                progress(done, total, 0, 0)
    if errors:
        first = "; ".join(errors[:3])
        more = f" (+{len(errors) - 3} más)" if len(errors) > 3 else ""
        raise RuntimeError(f"No se pudieron descargar {len(errors)} bibliotecas: {first}{more}")
    results = []
    for lib, artifact in classpath_libs:
        _url, _sha1, rel = lib_download_info(lib, artifact)
        results.append(libraries_dir / rel)
    return results
