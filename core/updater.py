
from __future__ import annotations

import hashlib
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import requests

from .constants import LAUNCHER_VERSION, cache_dir
from .http import download_file, make_session


GITHUB_REPOSITORY = "miguelaz-mx/CraftLauncher"

RELEASES_API = (
    f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases/latest"
)

INSTALLER_PATTERN = re.compile(
    r"^CraftLauncher-Setup-(\d+(?:\.\d+)+)\.exe$",
    re.IGNORECASE,
)


class UpdateError(Exception):
    """Error relacionado con la comprobación o descarga de actualizaciones."""


@dataclass(frozen=True)
class ReleaseInfo:
    version: str
    tag: str
    name: str
    notes: str
    installer_url: str
    installer_name: str
    sha256: str


def _version_tuple(version: str) -> tuple[int, ...]:
    """Convierte una versión numérica en una tupla comparable."""
    version = version.strip().removeprefix("v")

    if not re.fullmatch(r"\d+(?:\.\d+)*", version):
        raise UpdateError(f"Versión no válida: {version}")

    return tuple(int(part) for part in version.split("."))


def is_newer_version(remote: str, local: str = LAUNCHER_VERSION) -> bool:
    """Indica si la versión remota es superior a la instalada."""
    return _version_tuple(remote) > _version_tuple(local)


def _safe_github_url(url: str) -> bool:
    """Solo permite direcciones HTTPS de GitHub o su CDN de descargas."""
    parsed = urlparse(url)

    return (
        parsed.scheme == "https"
        and parsed.hostname in (
            "github.com",
            "objects.githubusercontent.com",
            "release-assets.githubusercontent.com",
        )
    )


def _find_checksum(session, assets: list, installer: dict) -> str:
    """Obtiene el SHA-256 desde el digest de GitHub o un archivo .sha256."""

    digest = installer.get("digest")

    if isinstance(digest, str) and digest.startswith("sha256:"):
        checksum = digest.partition(":")[2].lower()

        if re.fullmatch(r"[a-f0-9]{64}", checksum):
            return checksum

    checksum_name = installer["name"] + ".sha256"

    checksum_asset = next(
        (
            asset
            for asset in assets
            if asset.get("name") == checksum_name
        ),
        None,
    )

    if not checksum_asset:
        raise UpdateError(
            "La publicación no contiene una suma SHA-256 verificable."
        )

    checksum_url = checksum_asset.get("browser_download_url", "")

    if not _safe_github_url(checksum_url):
        raise UpdateError("La dirección del archivo SHA-256 no es válida.")

    response = session.get(checksum_url, timeout=30)
    response.raise_for_status()

    content = response.text.strip()
    checksum = content.split()[0].lower() if content else ""

    if not re.fullmatch(r"[a-f0-9]{64}", checksum):
        raise UpdateError("El archivo SHA-256 tiene un formato incorrecto.")

    return checksum


def check_for_update(session=None) -> ReleaseInfo | None:
    """
    Consulta la última publicación estable de GitHub.

    Devuelve ReleaseInfo si existe una versión más reciente.
    Devuelve None si el launcher ya está actualizado.
    """

    if session is None:
        session = make_session()

    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    try:
        response = session.get(
            RELEASES_API,
            headers=headers,
            timeout=20,
        )
        response.raise_for_status()
        release = response.json()

    except (requests.RequestException, ValueError) as exc:
        raise UpdateError(
            f"No se pudo consultar GitHub Releases: {exc}"
        ) from exc

    if not isinstance(release, dict):
        raise UpdateError("GitHub devolvió una publicación no válida.")

    if release.get("draft") or release.get("prerelease"):
        raise UpdateError("La publicación no es una versión estable.")

    tag = str(release.get("tag_name") or "").strip()
    version = tag.removeprefix("v")

    if not version:
        raise UpdateError("La publicación no contiene una versión.")

    if not is_newer_version(version):
        return None

    assets = release.get("assets")

    if not isinstance(assets, list):
        raise UpdateError("La publicación no contiene archivos válidos.")

    installer = None

    for asset in assets:
        if not isinstance(asset, dict):
            continue

        name = str(asset.get("name") or "")
        match = INSTALLER_PATTERN.fullmatch(name)

        if match and match.group(1) == version:
            installer = asset
            break

    if not installer:
        raise UpdateError(
            f"No se encontró el instalador de Windows para {version}."
        )

    installer_url = installer.get("browser_download_url", "")

    if not _safe_github_url(installer_url):
        raise UpdateError("La dirección del instalador no es válida.")

    try:
        checksum = _find_checksum(session, assets, installer)
    except (requests.RequestException, ValueError) as exc:
        raise UpdateError(
            f"No se pudo verificar la publicación: {exc}"
        ) from exc

    return ReleaseInfo(
        version=version,
        tag=tag,
        name=str(release.get("name") or f"CraftLauncher {version}"),
        notes=str(release.get("body") or "Sin notas de versión."),
        installer_url=installer_url,
        installer_name=installer["name"],
        sha256=checksum,
    )


def download_update(
    release: ReleaseInfo,
    session=None,
    progress=None,
) -> Path:
    """
    Descarga el instalador y comprueba su SHA-256.

    Nunca devuelve el archivo si la verificación falla.
    """

    if sys.platform != "win32":
        raise UpdateError(
            "El instalador .exe solamente puede descargarse desde Windows."
        )

    if not _safe_github_url(release.installer_url):
        raise UpdateError("La dirección del instalador no es segura.")

    if not re.fullmatch(r"[a-f0-9]{64}", release.sha256):
        raise UpdateError("La suma SHA-256 no es válida.")

    if session is None:
        session = make_session()

    destination = cache_dir() / "updates" / release.installer_name

    try:
        download_file(
            session,
            release.installer_url,
            destination,
            sha256=release.sha256,
            progress=progress,
            timeout=120,
        )
    except (requests.RequestException, OSError, RuntimeError) as exc:
        destination.unlink(missing_ok=True)
        raise UpdateError(
            f"No se pudo descargar o verificar la actualización: {exc}"
        ) from exc

    if not destination.is_file():
        raise UpdateError("El instalador descargado no existe.")

    digest = hashlib.sha256()

    try:
        with destination.open("rb") as installer:
            for chunk in iter(lambda: installer.read(65536), b""):
                digest.update(chunk)
    except OSError as exc:
        raise UpdateError(
            f"No se pudo verificar el instalador: {exc}"
        ) from exc

    if digest.hexdigest() != release.sha256:
        destination.unlink(missing_ok=True)
        raise UpdateError(
            "La verificación SHA-256 falló. El instalador fue rechazado."
        )

    return destination
