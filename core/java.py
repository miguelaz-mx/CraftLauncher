import os
import re
import shutil
import stat
import subprocess
import tarfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import requests

from .constants import ADOPTIUM_API, current_arch, current_os, launcher_dir
from .http import download_file, get_json

_VERSION_RE = re.compile(r'version\s+"([^"]+)"')
_NO_WINDOW = 0x08000000  
_PROBE_CACHE: dict[tuple[str, float], "JavaInfo | None"] = {}


@dataclass
class JavaInfo:
    path: Path
    major: int
    raw_version: str

    def __str__(self) -> str:
        return f"Java {self.major} ({self.path})"


def parse_java_version(text: str) -> tuple[int, str] | None:
    match = _VERSION_RE.search(text or "")
    if not match:
        return None
    raw = match.group(1)
    numbers = re.match(r"(\d+)(?:\.(\d+))?", raw)
    if not numbers:
        return None
    if raw.startswith("1."):  
        major = int(numbers.group(2) or 8)
    else:  # 17.0.9, 21, 21-ea
        major = int(numbers.group(1))
    return major, raw


def _probe_target(java_path: Path) -> Path:
    """`javaw.exe` no imprime nada en consola; para leer la versión hay que usar `java.exe`."""
    if java_path.name.lower() == "javaw.exe":
        sibling = java_path.with_name("java.exe")
        if sibling.is_file():
            return sibling
    return java_path


def launch_executable(info: "JavaInfo") -> Path:
    """Ejecutable con el que se lanza el juego (en Windows java.exe + sin ventana de consola)."""
    return _probe_target(info.path)


def probe_java(java_path: Path) -> JavaInfo | None:
    java_path = Path(java_path)
    try:
        key = (str(java_path), java_path.stat().st_mtime)
    except OSError:
        return None
    if key in _PROBE_CACHE:
        return _PROBE_CACHE[key]
    kwargs = {"creationflags": _NO_WINDOW} if os.name == "nt" else {}
    try:
        result = subprocess.run(
            [str(_probe_target(java_path)), "-version"],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=15,
            stdin=subprocess.DEVNULL,
            **kwargs,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    parsed = parse_java_version((result.stderr or "") + (result.stdout or ""))
    info = JavaInfo(path=java_path, major=parsed[0], raw_version=parsed[1]) if parsed else None
    _PROBE_CACHE[key] = info
    return info


def _windows_candidates() -> list[Path]:
    roots = [
        os.environ.get("PROGRAMFILES", r"C:\Program Files"),
        os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
        os.environ.get("LOCALAPPDATA", ""),
    ]
    patterns = [
        r"Java\jdk*\bin\javaw.exe",
        r"Java\jre*\bin\javaw.exe",
        r"Eclipse Adoptium\jdk*\bin\javaw.exe",
        r"Eclipse Adoptium\jre*\bin\javaw.exe",
        r"Microsoft\jdk*\bin\javaw.exe",
        r"Zulu\zulu*\bin\javaw.exe",
        r"Amazon Corretto\jdk*\bin\javaw.exe",
        r"Semeru\jdk*\bin\javaw.exe",
        r"BellSoft\LibericaJDK*\bin\javaw.exe",
    ]
    found = []
    for root in roots:
        if not root:
            continue
        base = Path(root)
        for pattern in patterns:
            found.extend(sorted(base.glob(pattern), reverse=True))
    return found


def _mojang_runtime_candidates() -> list[Path]:
    """Runtimes que descarga el launcher oficial de Minecraft (si está instalado)."""
    exe = "javaw.exe" if current_os() == "windows" else "java"
    roots = [Path.home() / ".minecraft" / "runtime"]
    appdata = os.environ.get("APPDATA")
    if appdata:
        roots.append(Path(appdata) / ".minecraft" / "runtime")
    found = []
    for root in roots:
        if root.is_dir():
            try:
                found.extend(sorted(root.glob(f"*/*/*/bin/{exe}"), reverse=True))
            except OSError:
                pass
    return found


def _which_java() -> Path | None:
    name = "javaw.exe" if current_os() == "windows" else "java"
    found = shutil.which(name)
    return Path(found) if found else None


def find_all_javas() -> list[Path]:
    candidates: list[Path] = []
    system = current_os()
    java_home = os.environ.get("JAVA_HOME")
    if java_home:
        candidates.append(Path(java_home) / "bin" / ("javaw.exe" if system == "windows" else "java"))
    which = _which_java()
    if which:
        candidates.append(which)
    if system == "linux":
        jvm_dir = Path("/usr/lib/jvm")
        if jvm_dir.is_dir():
            for child in sorted(jvm_dir.iterdir(), reverse=True):
                candidates.append(child / "bin" / "java")
        sdkman = Path.home() / ".sdkman" / "candidates" / "java"
        if sdkman.is_dir():
            for child in sorted(sdkman.iterdir(), reverse=True):
                candidates.append(child / "bin" / "java")
    elif system == "osx":
        for root in (Path("/Library/Java/JavaVirtualMachines"), Path.home() / "Library" / "Java" / "JavaVirtualMachines"):
            if root.is_dir():
                for child in sorted(root.iterdir(), reverse=True):
                    candidates.append(child / "Contents" / "Home" / "bin" / "java")
    else:
        candidates.extend(_windows_candidates())
    candidates.extend(_mojang_runtime_candidates())
    bundled = launcher_dir() / "java"
    if bundled.is_dir():
        for child in sorted(bundled.iterdir(), reverse=True):
            if not child.is_dir():
                continue
            found = _find_java_binary(child)
            if found:
                candidates.append(found)
    unique = []
    seen = set()
    for path in candidates:
        try:
            resolved = path.resolve()
        except OSError:
            resolved = path
        if resolved in seen or not path.is_file():
            continue
        seen.add(resolved)
        unique.append(path)
    return unique


def detect_all() -> list[JavaInfo]:
    paths = find_all_javas()
    if not paths:
        return []
    with ThreadPoolExecutor(max_workers=min(6, len(paths))) as pool:  # cada sondeo puede tardar
        results = list(pool.map(probe_java, paths))
    return [info for info in results if info]


def pick_java(required_major: int, override_path: str = "") -> tuple[JavaInfo | None, str]:
    if override_path:
        info = probe_java(Path(override_path).expanduser())
        if not info:
            return None, "override-missing"
        if info.major == required_major:
            return info, "ok"
        if info.major > required_major:
            return info, "ok-newer"
        return info, "too-old"
    available = detect_all()
    if not available:
        return None, "none"
    exact = [j for j in available if j.major == required_major]
    if exact:
        return exact[0], "ok"
    newer = sorted([j for j in available if j.major > required_major], key=lambda j: j.major)
    if newer:
        return newer[0], "ok-newer"
    return max(available, key=lambda j: j.major), "too-old"


def _adoptium_os() -> str:
    return {"linux": "linux", "windows": "windows", "osx": "mac"}[current_os()]


def _adoptium_arch() -> str:
    arch = current_arch()
    if arch == "x86":
        return "x86"
    if arch == "arm64":
        return "aarch64"
    return "x64"


def ensure_runtime(major: int, session: requests.Session, log=None, progress=None) -> Path:
    def say(message):
        if log:
            log(message)

    dest_root = launcher_dir() / "java" / f"jdk-{major}"
    existing = _find_java_binary(dest_root)
    if existing and probe_java(existing):
        say(f"Usando Java ya instalado: {existing}")
        return existing
    say(f"Descargando Java {major} (Temurin)...")
    params = {
        "architecture": _adoptium_arch(),
        "image_type": "jdk",
        "os": _adoptium_os(),
        "vendor": "eclipse",
    }
    query = "&".join(f"{k}={v}" for k, v in params.items())
    assets = get_json(session, f"{ADOPTIUM_API}/assets/latest/{major}/hotspot?{query}")
    want = ".zip" if current_os() == "windows" else ".tar.gz"
    packages = [item.get("binary", {}).get("package", {}) for item in assets or []]
    packages = [p for p in packages if p.get("link")]
    chosen = next((p for p in packages if p["link"].endswith(want)), packages[0] if packages else None)
    if not chosen:
        raise RuntimeError(f"No se encontró una distribución de Java {major} para tu sistema en Adoptium")
    downloads = launcher_dir() / "java" / "downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    archive_path = downloads / Path(chosen["name"]).name
    say(f"Descargando {chosen['name']} ({int(chosen.get('size') or 0) // (1 << 20)} MB)...")
    total = int(chosen.get("size") or 0)

    def cb(written, _total):
        if progress and total:
            progress(written, total)

    download_file(
        session,
        chosen["link"],
        archive_path,
        None,
        progress=cb,
        timeout=600,
        sha256=chosen.get("checksum"),
    )
    say("Extrayendo Java...")
    if dest_root.exists():
        shutil.rmtree(dest_root, ignore_errors=True)  # restos de una extracción anterior incompleta
    dest_root.mkdir(parents=True, exist_ok=True)
    try:
        _extract_archive(archive_path, dest_root)
    finally:
        archive_path.unlink(missing_ok=True)
    java_bin = _find_java_binary(dest_root)
    if not java_bin:
        raise RuntimeError("La descarga de Java no contiene un binario ejecutable")
    _make_executable(java_bin)
    if not probe_java(java_bin):
        raise RuntimeError(f"El Java descargado no se pudo ejecutar: {java_bin}")
    say(f"Java {major} instalado en {dest_root}")
    return java_bin


def _find_java_binary(root: Path) -> Path | None:
    if not root.is_dir():
        return None
    name = "javaw.exe" if current_os() == "windows" else "java"
    direct = list(root.glob(f"*/bin/{name}")) + list(root.glob(f"bin/{name}"))
    if direct:
        return direct[0]
    for path in root.rglob(name):
        if path.is_file() and path.parent.name == "bin":
            return path
    return None


def _safe_extract_zip(archive_path: Path, dest: Path) -> None:
    root = os.path.realpath(dest)
    with zipfile.ZipFile(archive_path) as zf:
        for info in zf.infolist():
            target = os.path.realpath(os.path.join(root, info.filename))
            if target != root and not target.startswith(root + os.sep):
                raise RuntimeError(f"Archivo ZIP con ruta peligrosa: {info.filename}")
        zf.extractall(dest)


def _extract_archive(archive_path: Path, dest: Path) -> None:
    if archive_path.name.endswith(".zip"):
        _safe_extract_zip(archive_path, dest)
        return
    with tarfile.open(archive_path) as tar:
        try:
            tar.extractall(dest, filter="data")  # Python 3.12+ (y parches de 3.8-3.11)
        except TypeError:
            root = os.path.realpath(dest)
            for member in tar.getmembers():  # versiones antiguas: validación manual
                target = os.path.realpath(os.path.join(root, member.name))
                if target != root and not target.startswith(root + os.sep):
                    raise RuntimeError(f"Archivo TAR con ruta peligrosa: {member.name}")
            tar.extractall(dest)


def _make_executable(java_bin: Path) -> None:
    if os.name == "nt":
        return
    try:
        for entry in java_bin.parent.iterdir():
            if entry.is_file():
                entry.chmod(entry.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    except OSError:
        pass
