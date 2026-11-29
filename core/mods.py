
import shutil
import tempfile
from pathlib import Path

from .settings import game_paths, save_settings
from .sysutil import open_path, safe_filename


class ModsManager:
    def __init__(self, config: dict):
        self.config = config
        paths = game_paths(config)
        self.mods_dir = paths["mods"]
        self.mods_dir.mkdir(parents=True, exist_ok=True)

        if not isinstance(self.config.get("modrinth_installed"), dict):
            self.config["modrinth_installed"] = {}

    def _save_registry(self) -> None:
        save_settings(self.config)

    def get_installed_modrinth_ids(self) -> set[str]:
        """Devuelve los IDs de proyectos de Modrinth que siguen instalados."""
        registry = self.config["modrinth_installed"]
        installed = set()
        changed = False

        for project_id, info in list(registry.items()):
            if not isinstance(info, dict):
                registry.pop(project_id)
                changed = True
                continue

            filename = info.get("filename")

            if not isinstance(filename, str) or not filename:
                registry.pop(project_id)
                changed = True
                continue

            mod_path = self.mods_dir / safe_filename(filename)
            disabled_path = mod_path.with_name(mod_path.name + ".disabled")

            if mod_path.is_file() or disabled_path.is_file():
                installed.add(project_id)
            else:
                registry.pop(project_id)
                changed = True

        if changed:
            self._save_registry()

        return installed

    def register_modrinth_project(
        self,
        project_id: str,
        filename: str,
        version_id: str,
        version_number: str,
        name: str,
    ) -> None:
        """Registra un proyecto de Modrinth instalado."""
        if not project_id or not filename:
            raise ValueError("Falta el ID del proyecto o el nombre del archivo")

        self.config["modrinth_installed"][project_id] = {
            "filename": safe_filename(filename),
            "version_id": version_id,
            "version_number": version_number,
            "name": name,
        }

        self._save_registry()

    def unregister_modrinth_file(self, filename: str | Path) -> None:
        """Elimina del registro los proyectos asociados a un archivo."""
        filename = Path(filename).name

        if filename.lower().endswith(".disabled"):
            filename = filename[:-len(".disabled")]

        registry = self.config["modrinth_installed"]
        removed = [
            project_id
            for project_id, info in registry.items()
            if isinstance(info, dict)
            and info.get("filename") == filename
        ]

        for project_id in removed:
            registry.pop(project_id, None)

        if removed:
            self._save_registry()

    def list_mods(self) -> list[dict]:
        items = []

        if not self.mods_dir.exists():
            return items

        for p in sorted(self.mods_dir.iterdir(), key=lambda x: x.name.lower()):
            if p.is_dir():
                continue

            lower = p.name.lower()

            try:
                size_kb = round(p.stat().st_size / 1024, 1)
            except OSError:
                continue

            if lower.endswith(".jar"):
                items.append({
                    "name": p.name,
                    "path": p,
                    "enabled": True,
                    "size_kb": size_kb,
                })

            elif lower.endswith(".jar.disabled"):
                shown = p.name[:-len(".disabled")]

                items.append({
                    "name": shown + " (desactivado)",
                    "real_name": p.name,
                    "path": p,
                    "enabled": False,
                    "size_kb": size_kb,
                })

        return items

    def add_mod(self, src_path: str | Path) -> Path:
        src = Path(src_path).expanduser()

        if not src.is_file():
            raise FileNotFoundError("Archivo no encontrado")

        if src.suffix.lower() != ".jar":
            raise ValueError("Solo se permiten archivos .JAR")

        dest = self.mods_dir / safe_filename(src.name)

        if dest.exists():
            raise FileExistsError(f"Ya existe {src.name} en mods/")

        shutil.copy2(src, dest)
        return dest

    def remove_mod(self, item: dict) -> None:
        path = Path(item["path"])
        path.unlink(missing_ok=True)
        self.unregister_modrinth_file(path.name)

    def toggle_mod(self, item: dict) -> None:
        p = Path(item["path"])

        if not p.exists():
            return

        if item["enabled"]:
            p.rename(p.with_name(p.name + ".disabled"))

        elif p.name.lower().endswith(".jar.disabled"):
            target = p.with_name(p.name[:-len(".disabled")])

            if target.exists():
                raise FileExistsError(
                    f"Ya existe {target.name}; elimina uno de los dos"
                )

            p.rename(target)


    def install_modrinth_versions(
        self,
        client,
        versions: list[dict],
    ) -> list[Path]:
        """
        Descarga, verifica e instala un conjunto de versiones
        de Modrinth. Si ocurre un error, elimina los archivos
        instalados durante esta operación.
        """
        if not versions:
            raise ValueError("No hay mods para instalar")

        installed_ids = self.get_installed_modrinth_ids()
        projects = set()
        filenames = set()
        prepared = []

        for version in versions:
            project_id = version.get("project_id")
            version_id = version.get("id")

            if not project_id or not version_id:
                raise ValueError(
                    "Una versión no contiene project_id o id"
                )

            if project_id in projects:
                raise ValueError(
                    f"El proyecto {project_id} aparece más de una vez"
                )

            if project_id in installed_ids:
                raise FileExistsError(
                    f"El proyecto {project_id} ya está instalado"
                )

            files = version.get("files") or []
            if not files:
                raise RuntimeError(
                    f"El proyecto {project_id} no tiene archivos"
                )

            primary = next(
                (item for item in files if item.get("primary")),
                files[0],
            )

            filename = safe_filename(
                primary.get("filename") or "",
                "mod.jar",
            )

            if not filename.lower().endswith(".jar"):
                raise ValueError(
                    f"El archivo {filename} no es un JAR"
                )

            if filename.lower() in filenames:
                raise FileExistsError(
                    f"Dos mods utilizan el archivo {filename}"
                )

            if (self.mods_dir / filename).exists():
                raise FileExistsError(
                    f"Ya existe {filename} en la carpeta de mods"
                )

            if (self.mods_dir / f"{filename}.disabled").exists():
                raise FileExistsError(
                    f"Ya existe {filename}.disabled"
                )

            projects.add(project_id)
            filenames.add(filename.lower())
            prepared.append((version, filename))

        committed = []
        registry = self.config["modrinth_installed"]
        previous_registry = dict(registry)

        try:
            with tempfile.TemporaryDirectory(
                prefix=".craftlauncher-staging-",
                dir=self.mods_dir,
            ) as staging:
                staging_dir = Path(staging)
                downloaded = []

                # Descargar y verificar todos los archivos primero.
                for version, filename in prepared:
                    staged_file = client.download_version(
                        version,
                        staging_dir,
                    )

                    if staged_file.name != filename:
                        raise RuntimeError(
                            "El nombre del archivo descargado "
                            "no coincide con el esperado"
                        )

                    downloaded.append((version, staged_file, filename))

                # Instalar únicamente cuando todas las descargas terminaron.
                for version, staged_file, filename in downloaded:
                    destination = self.mods_dir / filename

                    if destination.exists():
                        raise FileExistsError(
                            f"Ya existe {filename}"
                        )

                    staged_file.replace(destination)
                    committed.append(destination)

                    registry[version["project_id"]] = {
                        "filename": filename,
                        "version_id": version["id"],
                        "version_number": version.get(
                            "version_number", ""
                        ),
                        "name": version.get(
                            "name", version["project_id"]
                        ),
                    }

                # Guardar el registro una sola vez.
                self._save_registry()

            return committed

        except Exception:
            # Restaurar el registro anterior.
            registry.clear()
            registry.update(previous_registry)

            # Eliminar cualquier archivo instalado en esta operación.
            for path in committed:
                path.unlink(missing_ok=True)

            raise


    def open_mods_folder(self) -> None:
        open_path(self.mods_dir)
