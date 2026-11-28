from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from ..http import download_file, make_session
from ..sysutil import safe_filename

ENV_KEY = "CURSEFORGE_API_KEY"


class MissingApiKey(RuntimeError):
    """CurseForge exige una API key propia (https://console.curseforge.com/)."""


class CurseForgeClient:
    BASE = "https://api.curseforge.com/v1"

    def __init__(self, session=None, api_key: str | None = None):
        self.session = session or make_session()
        self.api_key = (api_key or os.environ.get(ENV_KEY) or "").strip()

    @property
    def has_key(self) -> bool:
        return bool(self.api_key)

    def _get(self, path: str, **kwargs):
        if not self.api_key:
            raise MissingApiKey(
                "CurseForge necesita una API key. Agrégala en Ajustes → Integraciones "
                f"o en la variable de entorno {ENV_KEY}. Mientras tanto usa Modrinth."
            )
        headers = {"x-api-key": self.api_key, "Accept": "application/json"}
        resp = self.session.get(f"{self.BASE}{path}", headers=headers, timeout=30, **kwargs)
        resp.raise_for_status()
        return resp

    def search(
        self,
        query: str,
        game_version: str | None = None,
        mod_loader_type: int | None = None,
        page_size: int = 20,
        index: int = 0,
    ) -> dict[str, Any]:
        params = {"gameId": 432, "classId": 6, "searchFilter": query, "pageSize": page_size, "index": index}
        if game_version:
            params["gameVersion"] = game_version
        if mod_loader_type is not None:
            params["modLoaderType"] = mod_loader_type
        return self._get("/mods/search", params=params).json()

    def get_files(
        self,
        mod_id: int,
        game_version: str | None = None,
        mod_loader_type: int | None = None,
    ) -> dict[str, Any]:
        params = {}
        if game_version:
            params["gameVersion"] = game_version
        if mod_loader_type is not None:
            params["modLoaderType"] = mod_loader_type
        return self._get(f"/mods/{mod_id}/files", params=params).json()

    def download_file(self, file_id: int, mod_id: int, dest_dir, file_name: str | None = None):
        data = self._get(f"/mods/{mod_id}/files/{file_id}/download-url").json()
        url = data.get("data") or data
        if isinstance(url, dict):
            url = url.get("downloadUrl") or url.get("url")
        if not url or not isinstance(url, str):
            raise RuntimeError("El autor de este mod no permite descargarlo desde launchers externos")
        name = safe_filename(file_name or Path(urlparse(url).path).name, f"{file_id}.jar")
        dest = Path(dest_dir) / name
        download_file(make_session(), url, dest)
        return dest
