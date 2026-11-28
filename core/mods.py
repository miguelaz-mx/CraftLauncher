import shutil
from pathlib import Path

from .settings import game_paths
from .sysutil import open_path, safe_filename


class ModsManager:
    def __init__(self, config: dict):
        self.config = config
        paths = game_paths(config)
        self.mods_dir = paths["mods"]
        self.mods_dir.mkdir(parents=True, exist_ok=True)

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
                items.append({"name": p.name, "path": p, "enabled": True, "size_kb": size_kb})
            elif lower.endswith(".jar.disabled"):
                shown = p.name[: -len(".disabled")]
                items.append(
                    {
                        "name": shown + " (desactivado)",
                        "real_name": p.name,
                        "path": p,
                        "enabled": False,
                        "size_kb": size_kb,
                    }
                )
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
        Path(item["path"]).unlink(missing_ok=True)

    def toggle_mod(self, item: dict) -> None:
        p = Path(item["path"])
        if not p.exists():
            return
        if item["enabled"]:
            p.rename(p.with_name(p.name + ".disabled"))
        elif p.name.lower().endswith(".jar.disabled"):
            target = p.with_name(p.name[: -len(".disabled")])
            if target.exists():
                raise FileExistsError(f"Ya existe {target.name}; elimina uno de los dos")
            p.rename(target)

    def open_mods_folder(self) -> None:
        open_path(self.mods_dir)
