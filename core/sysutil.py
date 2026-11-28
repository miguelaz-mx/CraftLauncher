import errno
import os
import re
import subprocess
import sys
from pathlib import Path

_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_filename(name: str, default: str = "archivo") -> str:
    """Devuelve solo un nombre de archivo seguro (sin rutas ni caracteres prohibidos)."""
    name = (name or "").replace("\\", "/").split("/")[-1].strip().strip(".")
    name = _BAD_CHARS.sub("_", name)
    return name or default


def open_path(path) -> None:
    target = str(Path(path))
    if sys.platform.startswith("win"):
        os.startfile(target)  
    elif sys.platform == "darwin":
        subprocess.Popen(["open", target])
    else:
        subprocess.Popen(["xdg-open", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def describe_error(exc: BaseException) -> str:
    """Convierte excepciones técnicas en mensajes entendibles para el usuario."""
    try:
        import requests

        if isinstance(exc, requests.exceptions.SSLError):
            return "Error de certificado SSL al conectar. Revisa la fecha/hora del sistema o tu antivirus/proxy."
        if isinstance(exc, (requests.exceptions.ConnectionError, requests.exceptions.Timeout)):
            return "No se pudo conectar al servidor. Revisa tu conexión a internet."
        if isinstance(exc, requests.exceptions.HTTPError):
            code = getattr(getattr(exc, "response", None), "status_code", "?")
            return f"El servidor respondió con un error (HTTP {code})."
    except ImportError:  
        pass
    if isinstance(exc, PermissionError):
        return f"Sin permisos para acceder a: {getattr(exc, 'filename', None) or 'un archivo'}"
    if isinstance(exc, OSError) and exc.errno == errno.ENOSPC:
        return "No queda espacio en el disco."
    text = str(exc).strip()
    return text or exc.__class__.__name__
