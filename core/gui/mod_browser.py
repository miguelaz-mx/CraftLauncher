
import threading

import customtkinter as ctk

from ..mod_sources.modrinth import ModrinthClient
from ..mods import ModsManager
from ..sysutil import describe_error
from . import theme
from .util import alive, bridge, make_modal
from .widgets import (
    chip,
    entry,
    ghost_button,
    label,
    primary_button,
)


class ModBrowserDialog(ctk.CTkToplevel):

    def __init__(self, master, app, game_version: str, use_fabric: bool):
        super().__init__(master, fg_color=theme.BG)

        self.title("Buscar mods · Modrinth")
        make_modal(self, master, 860, 640)

        self.app = app
        self.cfg = app.config_data
        self.game_version = game_version
        self.use_fabric = use_fabric

        self.manager = ModsManager(self.cfg)
        self.modrinth = ModrinthClient()

        self._token = 0
        self._installing = False

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=18, pady=(18, 6))

        self.query = entry(
            top,
            placeholder_text="Buscar mods (p. ej. sodium, lithium, iris)…",
        )
        self.query.pack(side="left", fill="x", expand=True)
        self.query.bind("<Return>", lambda _e: self._search())


        primary_button(
            top,
            "Buscar",
            self._search,
            width=100,
        ).pack(side="left")

        loader_text = (
            "Fabric"
            if use_fabric
            else "Cualquier loader (activa Fabric para filtrar)"
        )

        label(
            self,
            f"Minecraft {game_version}  ·  {loader_text}",
            12,
            color=theme.MUTED,
            anchor="w",
        ).pack(fill="x", padx=20, pady=(0, 6))

        self.list = ctk.CTkScrollableFrame(
            self,
            fg_color=theme.PANEL,
            border_width=1,
            border_color=theme.BORDER,
            corner_radius=14,
            scrollbar_button_color=theme.BORDER,
        )
        self.list.pack(
            fill="both",
            expand=True,
            padx=18,
            pady=6,
        )

        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(fill="x", padx=18, pady=(6, 16))

        self.status = label(
            bottom,
            "",
            12,
            color=theme.MUTED,
        )
        self.status.pack(side="left")

        ghost_button(
            bottom,
            "Cerrar",
            self.destroy,
            width=100,
        ).pack(side="right")

        self.after(200, self.query.focus_set)

    # ---------------------------------------------------------
    # INTERFAZ
    # ---------------------------------------------------------

    def _say(self, text: str, color: str = theme.MUTED):
        if alive(self):
            self.status.configure(
                text=text,
                text_color=color,
            )

    def _clear(self):
        for child in self.list.winfo_children():
            child.destroy()


    def _search(self):
        text = self.query.get().strip()

        if not text:
            return

        self._token += 1
        token = self._token

        self._say("Buscando…", theme.INFO)
        self._clear()

        def worker():
            try:
                data = self.modrinth.search(
                    text,
                    self.game_version,
                    "fabric" if self.use_fabric else None,
                    limit=25,
                )

                rows = [
                    {
                        "title": hit.get("title") or hit.get("slug"),
                        "desc": hit.get("description") or "",
                        "downloads": hit.get("downloads", 0),
                        "ref": hit,
                    }
                    for hit in data.get("hits") or []
                ]

            except Exception as exc:
                bridge.post(
                    self._results,
                    token,
                    [],
                    f"Error: {describe_error(exc)}",
                    theme.DANGER,
                )
                return

            bridge.post(
                self._results,
                token,
                rows,
                "",
                theme.MUTED,
            )

        threading.Thread(
            target=worker,
            daemon=True,
        ).start()


    def _results(self, token, *args):
        # Compatibilidad con llamadas antiguas y nuevas.
        if len(args) == 4:
            _, rows, message, color = args
        elif len(args) == 3:
            rows, message, color = args
        else:
            raise TypeError("Argumentos inválidos para _results")

        if token != self._token or not alive(self):
            return

        self._clear()

        if message:
            self._say(message, color)
            return

        self._say(
            f"{len(rows)} resultados" if rows else "Sin resultados"
        )

        if not rows:
            label(
                self.list,
                "Sin resultados",
                13,
                color=theme.MUTED,
            ).pack(pady=30)

        for row in rows:
            self._row(row)


    def _row(self, row):
        frame = ctk.CTkFrame(
            self.list,
            fg_color=theme.PANEL_ALT,
            corner_radius=10,
        )
        frame.pack(fill="x", pady=3, padx=4)

        text = ctk.CTkFrame(
            frame,
            fg_color="transparent",
        )
        text.pack(
            side="left",
            fill="x",
            expand=True,
            padx=12,
            pady=8,
        )

        label(
            text,
            row["title"],
            14,
            "bold",
            anchor="w",
        ).pack(fill="x")

        label(
            text,
            row["desc"][:110],
            12,
            color=theme.MUTED,
            anchor="w",
        ).pack(fill="x")

        chip(
            frame,
            f"{row['downloads']:,} descargas".replace(",", "."),
            theme.DIM,
        ).pack(side="left", padx=6)

        primary_button(
            frame,
            "Descargar",
            lambda r=row["ref"]: self._download(r),
            width=104,
            height=32,
        ).pack(side="right", padx=10)

    # ---------------------------------------------------------
    # DESCARGAS
    # ---------------------------------------------------------

    def _download(self, ref):
        if self._installing:
            return

        self._installing = True
        self._say("Preparando descarga…", theme.INFO)

        if self.use_fabric:
            threading.Thread(
                target=self._prepare_modrinth_install,
                args=(ref,),
                daemon=True,
            ).start()
            return

        threading.Thread(
            target=self._download_standard,
            args=(ref,),
            daemon=True,
        ).start()

    def _download_standard(self, ref):
        try:
            best = self.modrinth.pick_best_version(
                self.modrinth.get_versions(
                    ref["project_id"],
                    self.game_version,
                    None,
                )
            )

            if not best:
                raise RuntimeError(
                    "Sin versión compatible con esta versión de Minecraft"
                )

            dest = self.modrinth.download_version(
                best,
                self.manager.mods_dir,
            )

            bridge.post(
                self._standard_downloaded,
                dest,
                "",
            )

        except Exception as exc:
            bridge.post(
                self._standard_downloaded,
                None,
                f"Error: {describe_error(exc)}",
            )

    def _standard_downloaded(self, dest, error):
        self._installing = False

        if error:
            self._say(error, theme.DANGER)
            self.app.toast(error, "error")
            return

        self._say(
            f"Descargado: {dest.name}",
            theme.ACCENT,
        )

        self.app.toast(
            f"Mod descargado: {dest.name}",
            "ok",
        )

        self.app.on_mods_changed()

    # ---------------------------------------------------------
    # RESOLUCIÓN DE DEPENDENCIAS DE MODRINTH
    # ---------------------------------------------------------

    def _get_optional_version(self, dependency):
        version_id = dependency.get("version_id")
        project_id = dependency.get("project_id")

        if version_id:
            version = self.modrinth.get_version(version_id)
        elif project_id:
            candidates = self.modrinth.get_versions(
                project_id,
                self.game_version,
                "fabric",
            )

            version = self.modrinth.pick_best_version(candidates)

            if not version:
                return None
        else:
            return None

        if project_id and version.get("project_id") != project_id:
            raise RuntimeError(
                "Una dependencia opcional apunta a otro proyecto"
            )

        if not self.modrinth.is_compatible(
            version,
            self.game_version,
            "fabric",
        ):
            return None

        return version

    def _prepare_modrinth_install(self, ref):
        try:
            project_id = ref["project_id"]

            installed = self.manager.get_installed_modrinth_ids()

            if project_id in installed:
                raise FileExistsError(
                    "Este mod de Modrinth ya está instalado"
                )

            candidates = self.modrinth.get_versions(
                project_id,
                self.game_version,
                "fabric",
            )

            root = self.modrinth.pick_best_version(candidates)

            if not root:
                raise RuntimeError(
                    "No existe una versión compatible con Minecraft "
                    "y Fabric"
                )

            plan = self.modrinth.resolve_dependencies(
                root,
                self.game_version,
                "fabric",
                installed_project_ids=installed,
            )

            optional_choices = []

            for dependency in plan["optional"]:
                optional_version = self._get_optional_version(
                    dependency
                )

                if not optional_version:
                    continue

                optional_project = optional_version["project_id"]

                if optional_project in installed:
                    continue

                if optional_project == project_id:
                    continue

                optional_choices.append({
                    "project_id": optional_project,
                    "version": optional_version,
                    "name": optional_version.get(
                        "name",
                        optional_project,
                    ),
                })

            bridge.post(
                self._show_install_confirmation,
                root,
                plan,
                optional_choices,
                ref.get("title") or ref.get("slug") or project_id,
            )

        except Exception as exc:
            bridge.post(
                self._installation_error,
                f"Error: {describe_error(exc)}",
            )

    # ---------------------------------------------------------
    # CONFIRMACIÓN Y DEPENDENCIAS OPCIONALES
    # ---------------------------------------------------------

    def _show_install_confirmation(
        self,
        root,
        plan,
        optional_choices,
        root_name,
    ):
        if not alive(self):
            self._installing = False
            return

        dialog = ctk.CTkToplevel(self)
        dialog.title("Confirmar instalación")
        dialog.configure(fg_color=theme.BG)

        width = 540
        height = min(
            620,
            300 + len(optional_choices) * 55,
        )

        make_modal(
            dialog,
            self,
            width,
            height,
        )

        content = ctk.CTkFrame(
            dialog,
            fg_color="transparent",
        )
        content.pack(
            fill="both",
            expand=True,
            padx=20,
            pady=18,
        )

        label(
            content,
            "Preparar instalación",
            20,
            "bold",
            anchor="w",
        ).pack(fill="x", pady=(0, 8))

        label(
            content,
            f"Mod principal: {root_name}",
            13,
            color=theme.ACCENT,
            anchor="w",
        ).pack(fill="x", pady=3)

        required = plan["dependencies"]

        label(
            content,
            f"Dependencias obligatorias: {len(required)}",
            14,
            "bold",
            anchor="w",
        ).pack(fill="x", pady=(12, 4))

        if required:
            required_names = [
                item.get("name") or item.get("project_id")
                for item in required
            ]

            for name in required_names:
                label(
                    content,
                    f"• {name}",
                    12,
                    color=theme.MUTED,
                    anchor="w",
                ).pack(fill="x", padx=8, pady=1)
        else:
            label(
                content,
                "No se necesitan dependencias adicionales.",
                12,
                color=theme.MUTED,
                anchor="w",
            ).pack(fill="x", padx=8)

        checkboxes = []

        if optional_choices:
            label(
                content,
                "Dependencias opcionales",
                14,
                "bold",
                anchor="w",
            ).pack(fill="x", pady=(14, 4))

            for choice in optional_choices:
                variable = ctk.BooleanVar(value=False)

                checkbox = ctk.CTkCheckBox(
                    content,
                    text=choice["name"],
                    variable=variable,
                    font=("Segoe UI", 12),
                    checkbox_width=18,
                    checkbox_height=18,
                )
                checkbox.pack(
                    fill="x",
                    padx=8,
                    pady=5,
                )

                checkboxes.append(
                    (variable, choice)
                )

        else:
            label(
                content,
                "No hay dependencias opcionales disponibles.",
                12,
                color=theme.MUTED,
                anchor="w",
            ).pack(fill="x", pady=(12, 4))

        buttons = ctk.CTkFrame(
            content,
            fg_color="transparent",
        )
        buttons.pack(
            side="bottom",
            fill="x",
            pady=(18, 0),
        )

        def cancel():
            self._installing = False
            dialog.destroy()
            self._say("Instalación cancelada")

        def confirm():
            selected = [
                choice["version"]
                for variable, choice in checkboxes
                if variable.get()
            ]

            dialog.destroy()

            self._say(
                "Descargando y verificando dependencias…",
                theme.INFO,
            )

            threading.Thread(
                target=self._install_modrinth_plan,
                args=(root, plan, selected),
                daemon=True,
            ).start()

        ghost_button(
            buttons,
            "Cancelar",
            cancel,
            width=110,
        ).pack(side="right", padx=(8, 0))

        primary_button(
            buttons,
            "Instalar",
            confirm,
            width=120,
        ).pack(side="right")

    # ---------------------------------------------------------
    # CONSTRUIR E INSTALAR EL PLAN
    # ---------------------------------------------------------

    def _install_modrinth_plan(
        self,
        root,
        plan,
        selected_optional,
    ):
        try:
            versions_by_project = {}

            def add_version(version):
                project_id = version.get("project_id")
                version_id = version.get("id")

                if not project_id or not version_id:
                    raise RuntimeError(
                        "Una versión no tiene identificadores válidos"
                    )

                previous = versions_by_project.get(project_id)

                if previous:
                    if previous["id"] != version_id:
                        raise RuntimeError(
                            f"Conflicto: se requieren dos versiones "
                            f"de {project_id}"
                        )
                    return

                versions_by_project[project_id] = version

            for version in plan["dependencies"]:
                add_version(version)

            add_version(root)

            installed = self.manager.get_installed_modrinth_ids()

            for optional_root in selected_optional:
                optional_plan = self.modrinth.resolve_dependencies(
                    optional_root,
                    self.game_version,
                    "fabric",
                    installed_project_ids=installed,
                )

                for version in optional_plan["dependencies"]:
                    add_version(version)

                add_version(optional_root)

            # No instalar proyectos que ya estaban registrados.
            for project_id in installed:
                versions_by_project.pop(project_id, None)

            versions = list(versions_by_project.values())

            installed_paths = self.manager.install_modrinth_versions(
                self.modrinth,
                versions,
            )

            bridge.post(
                self._modrinth_installed,
                installed_paths,
            )

        except Exception as exc:
            bridge.post(
                self._installation_error,
                f"Error: {describe_error(exc)}",
            )

    # ---------------------------------------------------------
    # RESULTADOS
    # ---------------------------------------------------------

    def _installation_error(self, error):
        self._installing = False

        if not alive(self):
            return

        self._say(error, theme.DANGER)
        self.app.toast(error, "error")

    def _modrinth_installed(self, paths):
        self._installing = False

        if not alive(self):
            return

        if not paths:
            self._say("No se instalaron archivos", theme.WARNING)
            return

        names = ", ".join(path.name for path in paths)

        message = (
            f"Instalación completada: {len(paths)} mods"
        )

        self._say(message, theme.ACCENT)
        self.app.toast(
            f"Mods instalados: {names}",
            "ok",
        )

        self.app.on_mods_changed()
