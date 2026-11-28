import json
import os
import subprocess
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

import requests

from . import fabric as fabric_mod
from . import java as java_mod
from . import libraries as libs_mod
from .accounts import Account
from .assets import ensure_assets, virtual_assets_dir
from .constants import (
    LAUNCHER_NAME,
    LAUNCHER_VERSION,
    LOG4J_NO_LOOKUPS,
    current_arch,
    current_os,
)
from .http import download_file, file_ok, make_session
from .natives import extract_all
from .rules import DEFAULT_FEATURES, rules_allow
from .settings import ensure_game_dirs, game_paths
from .sysutil import describe_error
from .versions import VersionService

LEGACY_JVM_ARGS = [
    "-Djava.library.path=${natives_directory}",
    "-Dminecraft.launcher.brand=${launcher_name}",
    "-Dminecraft.launcher.version=${launcher_version}",
    "-cp",
    "${classpath}",
]

_NO_WINDOW = 0x08000000  

@dataclass
class LaunchPlan:
    command: list[str]
    cwd: Path
    version_id: str
    base_version_id: str
    java: java_mod.JavaInfo | None
    required_java: int
    java_status: str
    log_file: Path
    natives_dir: Path
    warnings: list[str] = field(default_factory=list)


def _int_setting(config: dict, key: str, default: int = 0) -> int:
    try:
        return int(config.get(key) or default)
    except (TypeError, ValueError):
        return default


def _split_args(text: str) -> list[str]:
    """Divide argumentos de JVM respetando comillas; nunca lanza por comillas sin cerrar."""
    import shlex

    text = (text or "").strip()
    if not text:
        return []
    if os.name == "nt":
        text = text.replace("\\", "/")  
    try:
        return shlex.split(text)
    except ValueError:
        return text.split()


def _resolve_natives_dir_arg(jvm_args: list, natives_dir: Path) -> Path:
    for arg in jvm_args:
        if isinstance(arg, str) and "java.library.path=" in arg:
            value = arg.split("java.library.path=", 1)[1]
            suffix = value.replace("${natives_directory}", "").strip("/\\")
            if suffix:
                return natives_dir / suffix
    return natives_dir


def _build_replacements(
    account: Account,
    version_id: str,
    paths: dict,
    natives_dir: Path,
    classpath: str,
    version_type: str,
    config: dict,
    logging_path: str = "",
) -> dict:
    width = _int_setting(config, "resolution_width")
    height = _int_setting(config, "resolution_height")
    return {
        "auth_player_name": account.username,
        "version_name": version_id,
        "game_directory": str(paths["game_dir"]),
        "assets_root": str(paths["assets"]),
        "game_assets": str(paths["assets"]),
        "assets_index_name": "",
        "auth_uuid": account.uuid,
        "auth_access_token": "0",
        "auth_session": "0",
        "user_properties": "{}",
        "user_type": "legacy",
        "profile_name": account.username,
        "user_name": account.username,
        "uuid": account.uuid,
        "launcher_name": LAUNCHER_NAME,
        "launcher_version": LAUNCHER_VERSION,
        "natives_directory": str(natives_dir),
        "classpath": classpath,
        "classpath_separator": ";" if current_os() == "windows" else ":",
        "library_directory": str(paths["libraries"]),
        "version_type": version_type,
        "resolution_width": str(width or 854),
        "resolution_height": str(height or 480),
        "clientid": "",
        "auth_xuid": "",
        "primary_jar": "",
        "path": logging_path,
    }


def _substitute(value: str, replacements: dict) -> str:
    for key, replacement in replacements.items():
        value = value.replace("${" + key + "}", replacement)
    return value


def _expand_args(args: list, replacements: dict, features: dict, system: str, arch: str) -> list[str]:
    out = []
    for arg in args or []:
        if isinstance(arg, str):
            out.append(_substitute(arg, replacements))
            continue
        if not rules_allow(arg, system=system, arch=arch, features=features):
            continue
        value = arg.get("value")
        values = value if isinstance(value, list) else [value]
        for item in values:
            if item is None:
                continue
            out.append(_substitute(str(item), replacements))
    return out


def _features_from_config(config: dict) -> dict:
    features = dict(DEFAULT_FEATURES)
    if _int_setting(config, "resolution_width") > 0 and _int_setting(config, "resolution_height") > 0:
        features["has_custom_resolution"] = True
    return features


def _client_jar_path(paths: dict, version_json: dict) -> Path | None:
    downloads = version_json.get("downloads") or {}
    client = downloads.get("client")
    if not client:
        return None
    vid = version_json["id"]
    return paths["versions"] / vid / f"{vid}.jar"


def _legacy_assets_path(paths: dict, index_id: str) -> str:
    """Ruta para ${game_assets} en versiones antiguas (assets 'virtual' o 'map_to_resources')."""
    try:
        data = json.loads((paths["asset_indexes"] / f"{index_id}.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return ""
    if data.get("map_to_resources"):
        return str(paths["game_dir"] / "resources")
    if data.get("virtual"):
        return str(virtual_assets_dir(paths["assets"], index_id))
    return ""


def prepare_launch(
    config: dict,
    account: Account,
    version_id: str,
    *,
    use_fabric: bool = False,
    fabric_loader: str = "",
    log=None,
    progress=None,
    session: requests.Session | None = None,
    download: bool = True,
) -> LaunchPlan:
    def say(message: str):
        if log:
            log(message)

    session = session or make_session()
    ensure_game_dirs(config)
    paths = game_paths(config)
    system = current_os()
    arch = current_arch()
    warnings: list[str] = []
    vs = VersionService(paths, session)

    say(f"Preparando {version_id}...")
    base_json = vs.version_json(version_id)
    effective_id = base_json["id"]
    base_id = base_json["id"]
    merged = base_json

    if use_fabric:
        if not fabric_loader:
            fabric_loader = fabric_mod.loader_versions(session, stable_only=True)[0]
        say(f"Instalando Fabric Loader {fabric_loader}...")
        profile = fabric_mod.get_profile(session, base_id, fabric_loader)
        fabric_mod.save_profile(paths, profile)
        merged = fabric_mod.merge_profiles(base_json, profile)
        effective_id = profile["id"]
        say(f"Perfil: {effective_id}")

    modern_args = merged.get("arguments") or {}
    is_legacy = "minecraftArguments" in merged and not modern_args.get("game")
    jvm_args = list(modern_args.get("jvm", []))
    game_args = list(modern_args.get("game", []))
    if is_legacy:
        jvm_args = LEGACY_JVM_ARGS + jvm_args
        game_args = (merged.get("minecraftArguments") or "").split()

    java_version = merged.get("javaVersion") or {}
    required_java = int(java_version.get("majorVersion") or 8)

    client_jar = _client_jar_path(paths, base_json)
    if client_jar is None:
        raise RuntimeError(
            f"La versión {base_id} no declara cliente descargable; usa una versión 1.6 o superior"
        )

    features = _features_from_config(config)

    classpath_libs, native_downloads = libs_mod.collect_libraries(
        [merged], system=system, arch=arch, features=features
    )

    asset_index = base_json.get("assetIndex") or {}
    logging_cfg = (merged.get("logging") or {}).get("client") or {}
    logging_file = logging_cfg.get("file") or {}

    if download:
        say("Descargando cliente y bibliotecas...")

        def lib_progress(done, total, _b, _t):
            if progress:
                progress(done, total, 0, 0, f"Librerías {done}/{total}")

        if not file_ok(client_jar):
            client_info = base_json["downloads"]["client"]
            say(f"Descargando cliente {base_id} ({client_info['size'] // (1 << 20)} MB)...")

            def client_progress(written, total_size):
                if progress:
                    progress(written, total_size or client_info["size"], written, total_size, f"Cliente {base_id}")

            download_file(
                session,
                client_info["url"],
                client_jar,
                client_info.get("sha1"),
                progress=client_progress,
                timeout=300,
            )
        libs_mod.ensure_libraries(
            session, classpath_libs, native_downloads, paths["libraries"], progress=lib_progress
        )

        if logging_file.get("url") and logging_file.get("id"):
            download_file(session, logging_file["url"], paths["log_configs"] / logging_file["id"], logging_file.get("sha1"))

        if asset_index.get("url"):
            say("Descargando assets...")

            def asset_progress(done, total, bdone, btotal, label=""):
                if progress:
                    progress(done, total, bdone, btotal, f"Assets {done}/{total}")

            ensure_assets(
                session,
                asset_index["url"],
                asset_index["id"],
                paths["assets"],
                progress=asset_progress,
                game_dir=paths["game_dir"],
            )

    logging_path = ""
    if logging_file.get("id"):
        candidate = paths["log_configs"] / logging_file["id"]
        if candidate.is_file():
            logging_path = str(candidate)
    jvm_args = [a for a in jvm_args if not (isinstance(a, str) and "${path}" in a)]
    if logging_path and logging_cfg.get("argument"):
        jvm_args.append(_substitute(logging_cfg["argument"], {"path": logging_path}))

    natives_root = paths["versions"] / effective_id / "natives"
    extract_target = _resolve_natives_dir_arg(jvm_args, natives_root)
    native_entries = []
    for lib, artifact in native_downloads:
        _url, _sha1, rel = libs_mod.lib_download_info(lib, artifact)
        jar = paths["libraries"] / rel
        if jar.is_file():
            native_entries.append((lib, artifact, jar))
    if native_entries:
        say(f"Extrayendo nativos ({len(native_entries)})...")
        try:
            extract_all(native_entries, extract_target, system)
        except OSError as exc:
            if not extract_target.is_dir() or not any(extract_target.iterdir()):
                raise RuntimeError(f"No se pudieron extraer los nativos: {describe_error(exc)}") from exc
            warnings.append(f"No se pudieron actualizar los nativos (¿otro Minecraft abierto?): {exc}")

    classpath_jars = []
    for lib, artifact in classpath_libs:
        _url, _sha1, rel = libs_mod.lib_download_info(lib, artifact)
        classpath_jars.append(str(paths["libraries"] / rel))
    for lib, artifact in native_downloads:
        if lib.get("natives"):
            continue
        _url, _sha1, rel = libs_mod.lib_download_info(lib, artifact)
        jar = str(paths["libraries"] / rel)
        if jar not in classpath_jars:
            classpath_jars.append(jar)
    classpath_jars.append(str(client_jar))
    classpath = (";" if system == "windows" else ":").join(classpath_jars)

    replacements = _build_replacements(
        account,
        effective_id,
        paths,
        natives_root,
        classpath,
        merged.get("type", "release"),
        config,
        logging_path=logging_path,
    )
    index_id = asset_index.get("id", "legacy")
    replacements["assets_index_name"] = index_id
    replacements["game_assets"] = _legacy_assets_path(paths, index_id) or str(paths["assets"])
    replacements["primary_jar"] = str(client_jar)

    resolved_jvm = _expand_args(jvm_args, replacements, features, system, arch)
    resolved_game = _expand_args(game_args, replacements, features, system, arch)

    width = _int_setting(config, "resolution_width")
    height = _int_setting(config, "resolution_height")
    if is_legacy and width > 0 and height > 0 and "--width" not in resolved_game:
        resolved_game += ["--width", str(width), "--height", str(height)]
    if config.get("fullscreen") and "--fullscreen" not in resolved_game:
        resolved_game.append("--fullscreen")

    if LOG4J_NO_LOOKUPS not in resolved_jvm:
        resolved_jvm.insert(0, LOG4J_NO_LOOKUPS)

    java_path, status = java_mod.pick_java(required_java, config.get("java_path", ""))
    if status == "override-missing":
        warnings.append(f"La ruta de Java configurada no existe o no es válida: {config.get('java_path')}")
        java_path, status = java_mod.pick_java(required_java, "")

    if status in ("none", "too-old") and download:
        if java_path:
            say(f"Java {java_path.major} es demasiado antiguo para esta versión; se descargará Java {required_java}...")
        else:
            say(f"Java {required_java} no encontrado; se descargará uno compatible...")

        def java_progress(written, total):
            if progress:
                progress(written, total, written, total, f"Java {required_java}")

        try:
            runtime = java_mod.ensure_runtime(required_java, session, log=say, progress=java_progress)
            info = java_mod.probe_java(runtime)
            if info:
                java_path = info
                status = "ok" if info.major == required_java else "ok-newer"
        except Exception as exc:
            if java_path is None:
                raise RuntimeError(
                    f"No se encontró Java {required_java} y no se pudo descargar: {describe_error(exc)}"
                ) from exc
            warnings.append(f"No se pudo descargar Java {required_java} ({describe_error(exc)})")

    if not java_path:
        raise RuntimeError(f"No se encontró Java {required_java}. Instálalo o descárgalo desde Ajustes.")
    if status == "too-old":
        warnings.append(
            f"Se encontró Java {java_path.major} pero la versión necesita Java {required_java}; "
            "el juego podría fallar"
        )
    elif status == "ok-newer" and java_path.major != required_java:
        say(f"Usando Java {java_path.major} (se recomendaba {required_java})")

    ram = max(512, _int_setting(config, "ram_mb", 4096))
    memory_args = [f"-Xmx{ram}M"]
    if ram >= 2048:
        memory_args.append(f"-Xms{min(1024, ram // 2)}M")
    extra_args = _split_args(config.get("extra_jvm_args") or "")

    command = [
        str(java_mod.launch_executable(java_path)),
        *memory_args,
        *extra_args,
        *resolved_jvm,
        merged.get("mainClass", "net.minecraft.client.main.Main"),
        *resolved_game,
    ]

    logs_dir = paths["logs"]
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_file = logs_dir / f"{effective_id}-{time.strftime('%Y%m%d-%H%M%S')}.log"

    say(f"Java: {java_path}")
    say(f"Preparado: {effective_id}")
    for warning in warnings:
        say(f"Aviso: {warning}")

    return LaunchPlan(
        command=command,
        cwd=paths["game_dir"],
        version_id=effective_id,
        base_version_id=base_id,
        java=java_path,
        required_java=required_java,
        java_status=status,
        log_file=log_file,
        natives_dir=natives_root,
        warnings=warnings,
    )


def _format_command(command: list[str]) -> str:
    if os.name == "nt":
        return subprocess.list2cmdline(command)
    import shlex

    return " ".join(shlex.quote(part) for part in command)


def run_launch(plan: LaunchPlan, log=None, on_exit=None, detach: bool = False) -> subprocess.Popen:

    def say(message: str):
        if log:
            log(message)

    say(f"Lanzando {plan.version_id}...")
    plan.log_file.parent.mkdir(parents=True, exist_ok=True)
    kwargs: dict = {}
    if os.name == "nt":
        kwargs["creationflags"] = _NO_WINDOW
    elif detach:
        kwargs["start_new_session"] = True

    header = _format_command(plan.command) + "\n\n"
    log_handle = None
    try:
        if detach:
            log_handle = plan.log_file.open("a", encoding="utf-8")
            log_handle.write(header)
            log_handle.flush()
            handle = subprocess.Popen(
                plan.command,
                cwd=str(plan.cwd),
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                **kwargs,
            )
        else:
            handle = subprocess.Popen(
                plan.command,
                cwd=str(plan.cwd),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                **kwargs,
            )
    except OSError as exc:
        raise RuntimeError(f"No se pudo ejecutar Java: {exc}") from exc
    finally:
        if log_handle is not None:
            log_handle.close()  

    tail: deque = deque(maxlen=40)
    handle.tail = tail  

    def reader():
        if not detach and handle.stdout is not None:
            try:
                with plan.log_file.open("a", encoding="utf-8") as handle_log:
                    handle_log.write(header)
                    for line in handle.stdout:
                        handle_log.write(line)
                        text = line.rstrip("\n")
                        tail.append(text)
                        if log:
                            log(text)
            except (OSError, ValueError):
                pass
            finally:
                try:
                    handle.stdout.close()
                except OSError:
                    pass
        code = handle.wait()
        if log:
            log(f"El juego terminó (código {code})")
        if on_exit:
            try:
                on_exit(code)
            except Exception as exc:  
                say(f"Error en on_exit: {exc}")

    threading.Thread(target=reader, daemon=True, name="game-output").start()
    return handle


def launch(
    config: dict,
    account: Account,
    version_id: str,
    *,
    use_fabric: bool = False,
    fabric_loader: str = "",
    log=None,
    progress=None,
    on_exit=None,
) -> LaunchPlan:
    plan = prepare_launch(
        config,
        account,
        version_id,
        use_fabric=use_fabric,
        fabric_loader=fabric_loader,
        log=log,
        progress=progress,
    )
    run_launch(plan, log=log, on_exit=on_exit)
    return plan
