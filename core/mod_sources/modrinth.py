from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..http import download_file, make_session
from ..sysutil import safe_filename


class ModrinthClient:
    BASE = "https://api.modrinth.com/v2"

    def __init__(self, session=None):
        self.session = session or make_session()

    def search(
        self,
        query: str,
        game_version: str | None = None,
        loader: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> dict[str, Any]:
        facets = [["project_type:mod"]]
        if game_version:
            facets.append([f"versions:{game_version}"])
        if loader:
            facets.append([f"categories:{loader}"])
        params = {"query": query, "limit": limit, "offset": offset, "facets": json.dumps(facets)}
        resp = self.session.get(f"{self.BASE}/search", params=params, timeout=30)
        resp.raise_for_status()
        return resp.json()

    def get_versions(
        self,
        project_id: str,
        game_version: str | None = None,
        loader: str | None = None,
    ) -> list[dict[str, Any]]:
        params = {}
        if game_version:
            params["game_versions"] = json.dumps([game_version])
        if loader:
            params["loaders"] = json.dumps([loader])
        resp = self.session.get(f"{self.BASE}/project/{project_id}/version", params=params, timeout=30)
        resp.raise_for_status()
        return resp.json()

    def pick_best_version(self, versions: list[dict[str, Any]]):
        if not versions:
            return None
        for v in versions:
            if v.get("version_type") == "release":
                return v
        return versions[0]

    def download_version(self, version: dict[str, Any], dest_dir):
        files = version.get("files") or []
        if not files:
            raise RuntimeError("No hay archivos para descargar este mod")
        primary = next((f for f in files if f.get("primary")), files[0])
        filename = safe_filename(primary.get("filename") or "", "mod.jar")
        dest = Path(dest_dir) / filename
        sha1 = (primary.get("hashes") or {}).get("sha1")
        download_file(self.session, primary["url"], dest, sha1)
        return dest
