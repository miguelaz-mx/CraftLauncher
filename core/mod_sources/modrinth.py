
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

    def _get(self, endpoint: str, params=None):
        response = self.session.get(
            f"{self.BASE}{endpoint}",
            params=params,
            timeout=30,
        )
        response.raise_for_status()
        return response.json()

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

        params = {
            "query": query,
            "limit": limit,
            "offset": offset,
            "facets": json.dumps(facets),
        }

        return self._get("/search", params)

    def get_project(self, project_id: str) -> dict[str, Any]:
        return self._get(f"/project/{project_id}")

    def get_version(self, version_id: str) -> dict[str, Any]:
        return self._get(f"/version/{version_id}")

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

        return self._get(f"/project/{project_id}/version", params)

    @staticmethod
    def is_compatible(
        version: dict[str, Any],
        game_version: str,
        loader: str,
    ) -> bool:
        game_versions = version.get("game_versions") or []
        loaders = version.get("loaders") or []

        return (
            game_version in game_versions
            and loader in loaders
        )

    def pick_best_version(
        self,
        versions: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        if not versions:
            return None

        for version in versions:
            if version.get("version_type") == "release":
                return version

        return versions[0]

    def resolve_dependencies(
        self,
        root_version: dict[str, Any],
        game_version: str,
        loader: str,
        installed_project_ids: set[str] | None = None,
    ) -> dict[str, Any]:
        """
        Resuelve dependencias obligatorias de forma recursiva.

        No descarga archivos. Devuelve un plan para revisar
        antes de instalar.
        """
        installed = set(installed_project_ids or set())

        root_project = root_version.get("project_id")
        if not root_project:
            raise ValueError("La versión principal no tiene project_id")

        if not self.is_compatible(root_version, game_version, loader):
            raise RuntimeError(
                "La versión principal no es compatible "
                "con Minecraft y el loader seleccionados"
            )

        selected: dict[str, dict[str, Any]] = {}
        visiting: set[str] = set()
        visited: set[str] = set()

        optional = []
        incompatible = []

        def visit(version: dict[str, Any]):
            project_id = version.get("project_id")

            if not project_id:
                raise RuntimeError(
                    "Se encontró una dependencia sin project_id"
                )

            if project_id in visiting:
                raise RuntimeError(
                    f"Se detectó un ciclo de dependencias: {project_id}"
                )

            if project_id in visited or project_id in installed:
                return

            previous = selected.get(project_id)

            if previous:
                if previous["id"] != version["id"]:
                    raise RuntimeError(
                        f"Conflicto: se requieren dos versiones "
                        f"distintas del proyecto {project_id}"
                    )
                return

            if not self.is_compatible(version, game_version, loader):
                raise RuntimeError(
                    f"La dependencia {project_id} no es compatible "
                    f"con Minecraft {game_version} y {loader}"
                )

            visiting.add(project_id)

            dependencies = version.get("dependencies") or []

            for dependency in dependencies:
                dep_type = dependency.get("dependency_type")
                dep_project = dependency.get("project_id")
                dep_version = dependency.get("version_id")

                if dep_type == "embedded":
                    continue

                if dep_type == "optional":
                    optional.append(dependency)
                    continue

                if dep_type == "incompatible":
                    incompatible.append(dependency)
                    continue

                if dep_type != "required":
                    continue

                if not dep_project and not dep_version:
                    raise RuntimeError(
                        "Dependencia obligatoria sin identificador"
                    )
                # No consultar proyectos ya instalados o resueltos.
                if dep_project:
                    if dep_project in installed:
                        continue

                    if dep_project in visited:
                        continue

                    if dep_project in visiting:
                        raise RuntimeError(
                            f"Se detectó un ciclo de dependencias: {dep_project}"
                        )

                if dep_version:
                    resolved = self.get_version(dep_version)
                else:
                    candidates = self.get_versions(
                        dep_project,
                        game_version,
                        loader,
                    )
                    resolved = self.pick_best_version(candidates)

                    if not resolved:
                        raise RuntimeError(
                            f"No existe una versión compatible "
                            f"para la dependencia {dep_project}"
                        )

                resolved_project = resolved.get("project_id")

                if dep_project and resolved_project != dep_project:
                    raise RuntimeError(
                        "La versión encontrada no corresponde "
                        "al proyecto solicitado"
                    )

                visit(resolved)

            visiting.remove(project_id)
            visited.add(project_id)

            if project_id != root_project:
                selected[project_id] = version

        visit(root_version)

        # Comprobar incompatibilidades con mods ya instalados
        # y con los que se han incluido en el plan.
        planned_ids = set(selected) | installed | {root_project}

        for dependency in incompatible:
            incompatible_project = dependency.get("project_id")

            if not incompatible_project and dependency.get("version_id"):
                incompatible_version = self.get_version(
                    dependency["version_id"]
                )
                incompatible_project = incompatible_version.get("project_id")

            if incompatible_project in planned_ids:
                raise RuntimeError(
                    f"Conflicto: {incompatible_project} "
                    "está marcado como incompatible"
                )

        return {
            "dependencies": list(selected.values()),
            "optional": optional,
            "incompatible": incompatible,
        }

    def download_version(
        self,
        version: dict[str, Any],
        dest_dir: str | Path,
    ) -> Path:
        files = version.get("files") or []

        if not files:
            raise RuntimeError(
                "No hay archivos para descargar este mod"
            )

        primary = next(
            (file for file in files if file.get("primary")),
            files[0],
        )

        filename = safe_filename(
            primary.get("filename") or "",
            "mod.jar",
        )

        destination = Path(dest_dir)
        destination.mkdir(parents=True, exist_ok=True)

        dest = destination / filename

        if dest.exists():
            raise FileExistsError(
                f"Ya existe un archivo llamado {filename}"
            )

        hashes = primary.get("hashes") or {}
        sha1 = hashes.get("sha1")

        download_file(
            self.session,
            primary["url"],
            dest,
            sha1,
        )

        return dest
