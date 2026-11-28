import os
import shutil
import zipfile
from pathlib import Path

from .constants import current_arch, current_os
from .http import download_file


def _arch_bits() -> str:
    return "32" if current_arch() == "x86" else "64"


def native_classifier_name(lib: dict, system: str) -> str | None:
    natives = lib.get("natives")
    if not natives:
        return None
    classifier = natives.get(system)
    if not classifier:
        return None
    classifier = classifier.replace("${arch}", _arch_bits())
    rules = lib.get("rules")
    if rules:
        from .rules import rules_allow

        if not rules_allow({"rules": rules}, system=system):
            return None
    return classifier


def modern_native_classifier(lib: dict) -> str | None:
    parts = lib.get("name", "").split(":")
    if len(parts) >= 4 and parts[3].startswith("natives"):
        return parts[3]
    return None


def native_artifact(lib: dict, system: str) -> tuple[dict | None, str | None]:
    classifier = native_classifier_name(lib, system)
    if classifier:
        classifiers = lib.get("downloads", {}).get("classifiers", {})
        artifact = classifiers.get(classifier)
        if artifact:
            return artifact, classifier
        return None, None
    classifier = modern_native_classifier(lib)
    if classifier:
        artifact = lib.get("downloads", {}).get("artifact")
        if artifact:
            return artifact, classifier
    return None, None


def download_natives(session, entries: list[tuple[dict, dict]], libraries_dir: Path, progress=None) -> list[Path]:
    paths = []
    for lib, artifact in entries:
        rel = artifact["path"]
        dest = libraries_dir / rel
        download_file(session, artifact["url"], dest, artifact.get("sha1"), progress=progress)
        paths.append(dest)
    return paths


def extract_jar(jar_path: Path, dest_dir: Path, exclude: list[str] | None = None) -> None:
    """Extrae un .jar de nativos. Ignora entradas que intenten salirse de `dest_dir` (zip-slip)."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    exclude = exclude or []
    root = os.path.realpath(dest_dir)
    with zipfile.ZipFile(jar_path) as archive:
        for info in archive.infolist():
            name = info.filename
            if name.endswith("/"):
                continue
            if any(name.startswith(prefix) for prefix in exclude):
                continue
            target = os.path.realpath(os.path.join(root, name))
            if target != root and not target.startswith(root + os.sep):
                continue  # ruta maliciosa: se descarta
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with archive.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)


def extract_all(entries: list[tuple[dict, dict, Path]], dest_dir: Path, system: str | None = None) -> None:
    system = system or current_os()
    if dest_dir.exists():
        shutil.rmtree(dest_dir, ignore_errors=True)
    dest_dir.mkdir(parents=True, exist_ok=True)
    for lib, _artifact, jar_path in entries:
        exclude = lib.get("extract", {}).get("exclude", ["META-INF/"])
        extract_jar(jar_path, dest_dir, exclude)
