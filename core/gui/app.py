import sys
import threading
import time
import tkinter as tk
import traceback
from datetime import datetime

import customtkinter as ctk

from .. import fabric as fabric_mod
from ..accounts import Account, get_account, load_accounts
from ..constants import LAUNCHER_NAME, LAUNCHER_VERSION, cache_dir
from ..http import make_session
from ..launch import prepare_launch, run_launch
from ..settings import game_paths, load_settings, save_settings
from ..sysutil import describe_error
from ..versions import VersionService, sort_versions
from . import theme
from .console_page import ConsolePage
from .home_page import HomePage
from .images import ImageStore
from .login import LoginView
from .mod_browser import ModBrowserDialog
from .mods_page import ModsPage
from .settings_page import SettingsPage
from .skin_dialog import SkinDialog
from .theme import font
from .util import alive, bridge
from .versions_page import VersionsPage
from .widgets import ToastHost
from tkinter import messagebox

from .. import updater
from .update_dialog import UpdateDialog

NAV = [("home", "Inicio", "home"), ("versions", "Versiones", "layers"), ("mods", "Mods", "cube"), ("console", "Consola", "terminal")]
TITLES = {
    "home": ("Inicio", "Tu launcher de Minecraft"),
    "versions": ("Versiones", "Elige la versión y el loader"),
    "mods": ("Mods", "Gestiona los mods instalados"),
    "console": ("Consola", "Registro del launcher y del juego"),
    "settings": ("Ajustes", "Rendimiento, Java y preferencias"),
}
SHORT_STATE = {"loading": "Cargando", "ready": "Listo", "busy": "Ocupado", "playing": "Jugando", "error": "Error"}


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(LAUNCHER_NAME)
        self.configure(fg_color=theme.BG)
        self.minsize(1000, 640)
        width, height = 1180, 760
        x = max(0, (self.winfo_screenwidth() - width) // 2)
        y = max(0, (self.winfo_screenheight() - height) // 3)
        self.geometry(f"{width}x{height}+{x}+{y}")

        self.config_data = load_settings()
        self.session = make_session()
        self.images = ImageStore()
        self.launch_state, self.state_text = "loading", "Cargando versiones…"
        self.versions: list[dict] = []
        self.installed: set[str] = set()
        self.selected_version: str = self.config_data.get("last_version") or ""
        self.use_fabric: bool = bool(self.config_data.get("use_fabric"))
        self.fabric_loader: str = self.config_data.get("fabric_loader") or ""
        self.fabric_loaders: list[str] = []
        self.fabric_supported: bool | None = None
        self.current_account: Account | None = None
        self.login: LoginView | None = None
        self.page = ""
        self._log_buf: list[tuple[str, str]] = []
        self._log_job = None
        self._last_progress = 0.0
        self._dialogs: dict = {}
        self._closing = False
        self._pending_release = None
        self._update_checking = False
        self._update_downloading = False

        bridge.attach(self)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()
        self._build_main()
        self.toast_host = ToastHost(self)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(60, self._startup)

    def _nav_button(self, parent, key, text, icon):
        holder = ctk.CTkFrame(parent, fg_color="transparent", width=84, height=66)
        holder.pack(pady=2)
        holder.pack_propagate(False)
        indicator = ctk.CTkFrame(holder, width=3, height=34, fg_color=theme.ACCENT, corner_radius=2)
        button = ctk.CTkButton(
            holder, text=text, image=self.images.icon(icon, 24, theme.MUTED), compound="top", width=66, height=58,
            corner_radius=12, fg_color="transparent", hover_color=theme.PANEL_ALT, text_color=theme.MUTED,
            font=font(10, "bold"), command=lambda: self.go(key),
        )
        button.place(relx=0.5, rely=0.5, anchor="center")
        self.nav[key] = (button, indicator, icon)

    def _build_sidebar(self):
        sb = ctk.CTkFrame(self, width=84, corner_radius=0, fg_color=theme.SIDEBAR)
        sb.grid(row=0, column=0, sticky="ns")
        sb.pack_propagate(False)
        sb.grid_propagate(False)
        ctk.CTkFrame(self, width=1, fg_color=theme.BORDER, corner_radius=0).grid(row=0, column=0, sticky="nse")
        self.nav: dict = {}
        bottom = ctk.CTkFrame(sb, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", pady=(0, 12))
        ctk.CTkLabel(sb, text="", image=self.images.logo(44)).pack(pady=(18, 18))
        for key, text, icon in NAV:
            self._nav_button(sb, key, text, icon)
        self._nav_button(bottom, "settings", "Ajustes", "gear")
        self.side_dot = ctk.CTkLabel(bottom, text="●", font=font(12), text_color=theme.WARNING)
        self.side_dot.pack(pady=(10, 0))
        self.side_state = ctk.CTkLabel(bottom, text="Cargando", font=font(10, "bold"), text_color=theme.MUTED)
        self.side_state.pack()
        ctk.CTkLabel(bottom, text=f"v{LAUNCHER_VERSION}", font=font(10), text_color=theme.DIM).pack(pady=(2, 0))

    def _build_main(self):
        main = ctk.CTkFrame(self, fg_color=theme.BG, corner_radius=0)
        main.grid(row=0, column=1, sticky="nsew")
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(2, weight=1)

        top = ctk.CTkFrame(main, fg_color=theme.BG, corner_radius=0, height=72)
        top.grid(row=0, column=0, sticky="ew")
        top.grid_propagate(False)
        top.grid_columnconfigure(1, weight=1)
        titles = ctk.CTkFrame(top, fg_color="transparent")
        titles.grid(row=0, column=0, sticky="w", padx=(26, 0), pady=10)
        self.page_title = ctk.CTkLabel(titles, text="", font=font(20, "bold"), text_color=theme.TEXT, anchor="w")
        self.page_title.pack(anchor="w")
        self.page_sub = ctk.CTkLabel(titles, text="", font=font(12), text_color=theme.MUTED, anchor="w")
        self.page_sub.pack(anchor="w")
        right = ctk.CTkFrame(top, fg_color="transparent")
        right.grid(row=0, column=2, sticky="e", padx=(0, 22))
        self.profile_btn = ctk.CTkButton(
            right, text="—", image=self.images.icon("cube", 18, theme.ACCENT), compound="left", height=44, corner_radius=12,
            fg_color=theme.PANEL, hover_color=theme.PANEL_ALT, border_width=1, border_color=theme.BORDER,
            text_color=theme.TEXT, font=font(13, "bold"), command=lambda: self.go("versions"),
        )
        self.profile_btn.pack(side="left", padx=(0, 10))
        self.account_btn = ctk.CTkButton(
            right, text="Sin cuenta", compound="left", height=44, corner_radius=12, fg_color=theme.PANEL,
            hover_color=theme.PANEL_ALT, border_width=1, border_color=theme.BORDER, text_color=theme.TEXT,
            font=font(13, "bold"), anchor="w", command=self._account_menu,
        )
        self.account_btn.pack(side="left")
        ctk.CTkFrame(main, height=1, fg_color=theme.BORDER, corner_radius=0).grid(row=1, column=0, sticky="ew")

        host = ctk.CTkFrame(main, fg_color="transparent")
        host.grid(row=2, column=0, sticky="nsew")
        host.grid_columnconfigure(0, weight=1)
        host.grid_rowconfigure(0, weight=1)
        self.pages = {
            "home": HomePage(host, self),
            "versions": VersionsPage(host, self),
            "mods": ModsPage(host, self),
            "console": ConsolePage(host, self),
            "settings": SettingsPage(host, self),
        }

    def go(self, key: str):
        if key not in self.pages:
            return
        if self.page and self.page != key:
            self.pages[self.page].grid_remove()
        self.page = key
        page = self.pages[key]
        page.grid(row=0, column=0, sticky="nsew")
        if hasattr(page, "refresh"):
            page.refresh()
        title, sub = TITLES[key]
        self.page_title.configure(text=title)
        self.page_sub.configure(text=sub)
        for name, (button, indicator, icon) in self.nav.items():
            active = name == key
            button.configure(fg_color=theme.PANEL_ALT if active else "transparent",
                             text_color=theme.ACCENT if active else theme.MUTED,
                             image=self.images.icon(icon, 24, theme.ACCENT if active else theme.MUTED))
            if active:
                indicator.place(x=0, rely=0.5, anchor="w")
            else:
                indicator.place_forget()

    def refresh_topbar(self):
        loader = f"Fabric {self.fabric_loader}".strip() if self.use_fabric else "Vanilla"
        self.profile_btn.configure(text=f"  {self.selected_version or '—'}  ·  {loader}")
        if self.current_account:
            name = self.current_account.username
            self.account_btn.configure(text=f"  {name}\n  Cuenta offline", image=self.images.avatar(name, 30))
        else:
            self.account_btn.configure(text="  Iniciar sesión", image=self.images.icon("user", 20, theme.MUTED))

    def refresh_all(self):
        self.refresh_topbar()
        self.pages["home"].refresh()
        if self.page in ("versions", "mods"):
            self.pages[self.page].refresh()

    def set_state(self, state: str, text: str = ""):
        self.launch_state, self.state_text = state, text
        color = theme.STATES[state][1]
        self.side_dot.configure(text_color=color)
        self.side_state.configure(text=SHORT_STATE[state])
        self.pages["home"].refresh_state()

    def toast(self, text: str, kind: str = "info"):
        if alive(self.toast_host):
            self.toast_host.show(text, kind)

    def log(self, message: str):
        if not message:
            return
        self._log_buf.append((datetime.now().strftime("%H:%M:%S"), message))
        if self._log_job is None:
            self._log_job = self.after(60, self._flush_log)

    def _flush_log(self):
        self._log_job = None
        batch, self._log_buf = self._log_buf, []
        self.pages["console"].append(batch)

    def _startup(self):
        self._set_icon()
        self.go("home")
        self.refresh_topbar()
        last = get_account(self.config_data.get("last_account", ""))
        if last:
            self._enter(last)
        else:
            self.show_login(cancelable=False)
        self.reload_versions()
        if self.use_fabric:
            self._load_loaders()
        self.pages["home"].load_news()
         # Comprobación discreta de actualizaciones después del arranque.
        if sys.platform == "win32":
            self.after(3000, lambda: self.check_for_updates(manual=False))

    def _set_icon(self):
        try:
            pil = self.images.logo_pil(256)
            if sys.platform.startswith("win"):
                ico = cache_dir() / "icon.ico"
                ico.parent.mkdir(parents=True, exist_ok=True)
                pil.save(ico, sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])
                self.after(300, lambda: self._safe(lambda: self.iconbitmap(str(ico))))
            else:
                from PIL import ImageTk

                self._icon = ImageTk.PhotoImage(pil)
                self.iconphoto(True, self._icon)
        except Exception:
            pass

    @staticmethod
    def _safe(fn):
        try:
            fn()
        except Exception:
            pass

    def show_login(self, cancelable: bool = True):
        if self.login is not None and alive(self.login):
            self.login.destroy()
        cancel = self.hide_login if (cancelable and self.current_account) else None
        self.login = LoginView(self, self, self._enter, on_cancel=cancel)
        self.login.place(x=0, y=0, relwidth=1, relheight=1)
        self.login.lift()

    def hide_login(self):
        if self.login is not None and alive(self.login):
            self.login.destroy()
        self.login = None

    def _enter(self, account: Account):
        self.current_account = account
        self.update_config({"last_account": account.username})
        self.hide_login()
        self.refresh_all()
        self.log(f"Cuenta activa: {account.username}")

    def switch_account(self, username: str):
        account = get_account(username)
        if account:
            self._enter(account)

    def on_account_removed(self, username: str):
        if self.current_account and self.current_account.username.lower() == username.lower():
            self.current_account = None
            self.update_config({"last_account": ""})
            self.refresh_all()

    def on_skin_changed(self):
        self.refresh_topbar()

    def _account_menu(self):
        menu = tk.Menu(self, tearoff=0, bg=theme.PANEL_ALT, fg=theme.TEXT, activebackground=theme.ACCENT_DARK,
                       activeforeground=theme.ACCENT, bd=0, relief="flat", font=(theme.FAMILY, 11))
        for account in load_accounts():
            mark = "✓  " if self.current_account and account.username == self.current_account.username else "     "
            menu.add_command(label=f"{mark}{account.username}", command=lambda n=account.username: self.switch_account(n))
        menu.add_separator()
        menu.add_command(label="Añadir o gestionar cuentas…", command=lambda: self.show_login(cancelable=True))
        menu.add_command(label="Cambiar skin…", command=self.open_skin)
        try:
            menu.tk_popup(self.account_btn.winfo_rootx(), self.account_btn.winfo_rooty() + self.account_btn.winfo_height() + 4)
        finally:
            menu.grab_release()

    def update_config(self, changes: dict, reload: bool = False):
        self.config_data.update(changes)
        try:
            save_settings(self.config_data)
        except OSError as exc:
            self.toast(f"No se pudo guardar la configuración: {describe_error(exc)}", "error")
        if reload:
            self.use_fabric = bool(self.config_data.get("use_fabric"))
            self.reload_versions()
            self.refresh_all()

    def reload_versions(self):
        if self.launch_state not in ("busy", "playing"):
            self.set_state("loading", "Cargando versiones…")
        paths = game_paths(self.config_data)
        session = self.session

        def worker():
            service = VersionService(paths, session)
            error = ""
            versions: list = []
            try:
                versions = sort_versions(service.list_versions())
            except Exception as exc:  # noqa: BLE001
                error = describe_error(exc)
            try:
                installed = service.installed_ids()
            except OSError:
                installed = set()
            bridge.post(self._versions_loaded, versions, installed, service.offline, error)

        threading.Thread(target=worker, daemon=True, name="versions").start()

    def _versions_loaded(self, versions, installed, offline, error):
        self.versions, self.installed = versions, installed
        if error:
            self.log(f"Error al obtener versiones: {error}")
        if not self.selected_version:
            pick = next((v for v in versions if v.get("type") == "release"), versions[0] if versions else None)
            if pick:
                self.selected_version = pick["id"]
                self.update_config({"last_version": self.selected_version})
        if self.launch_state in ("loading", "error"):
            if error and not versions:
                if self.selected_version:
                    self.set_state("ready", "Sin conexión: se usará la versión instalada")
                else:
                    self.set_state("error", "No se pudo cargar la lista de versiones")
                self.toast(error, "error")
            else:
                self.set_state("ready", "Listo para jugar")
                if offline:
                    self.toast("Sin conexión: mostrando versiones en caché o instaladas", "warn")
        self.refresh_all()
        self._check_fabric()

    def select_version(self, version_id: str):
        self.selected_version = version_id
        self.update_config({"last_version": version_id})
        self.fabric_supported = None
        self.refresh_all()
        self._check_fabric()
        self.toast(f"Versión seleccionada: {version_id}", "ok")

    def set_fabric(self, enabled: bool):
        self.use_fabric = enabled
        self.update_config({"use_fabric": enabled})
        if enabled and not self.fabric_loaders:
            self._load_loaders()
        self._check_fabric()
        self.refresh_all()

    def set_loader(self, loader: str):
        if loader and not loader.startswith("("):
            self.fabric_loader = loader
            self.update_config({"fabric_loader": loader})
            self.refresh_topbar()
            self.pages["home"].refresh()

    def _load_loaders(self):
        def worker():
            try:
                loaders = fabric_mod.loader_versions(make_session(), stable_only=False)
                bridge.post(self._loaders_loaded, loaders, "")
            except Exception as exc:  # noqa: BLE001
                bridge.post(self._loaders_loaded, [], describe_error(exc))

        threading.Thread(target=worker, daemon=True, name="fabric-loaders").start()

    def _loaders_loaded(self, loaders, error):
        if error:
            self.log(f"Error al obtener loaders de Fabric: {error}")
            self.toast("No se pudieron cargar las versiones de Fabric", "error")
            return
        self.fabric_loaders = loaders
        if self.fabric_loader not in loaders and loaders:
            self.fabric_loader = loaders[0]
            self.update_config({"fabric_loader": self.fabric_loader})
        self.refresh_all()

    def _check_fabric(self):
        version = self.selected_version
        if not version:
            return

        def worker():
            try:
                ok = version in fabric_mod.supported_game_versions(make_session())
            except Exception:
                ok = None
            bridge.post(self._fabric_checked, version, ok)

        threading.Thread(target=worker, daemon=True, name="fabric-check").start()

    def _fabric_checked(self, version, ok):
        if version != self.selected_version:
            return
        self.fabric_supported = ok
        if ok is False and self.use_fabric:
            self.toast(f"Fabric no está disponible para {version}", "warn")
        if self.page == "versions":
            self.pages["versions"].sync_fabric()

    def _open_dialog(self, key: str, factory):
        existing = self._dialogs.get(key)
        if existing is not None and alive(existing):
            existing.lift()
            existing.focus_force()
            return
        self._dialogs[key] = factory()

    def open_skin(self):
        if not self.current_account:
            self.toast("Inicia sesión primero", "warn")
            return
        self._open_dialog("skin", lambda: SkinDialog(self, self, self.current_account.username))

    def open_mod_browser(self):
        if not self.selected_version:
            self.toast("Selecciona una versión primero", "warn")
            return
        self._open_dialog("mods", lambda: ModBrowserDialog(self, self, self.selected_version, self.use_fabric))

    def on_mods_changed(self):
        if self.page == "mods":
            self.pages["mods"].refresh()

    def play(self):
        if self.launch_state in ("busy", "playing"):
            return
        if not self.current_account:
            self.toast("Inicia sesión primero", "warn")
            self.show_login(cancelable=False)
            return
        if not self.selected_version:
            self.toast("Selecciona una versión primero", "warn")
            self.go("versions")
            return
        loader = self.fabric_loader if self.use_fabric else ""
        if self.use_fabric:
            if not loader or loader.startswith("("):
                self.toast("Espera a que carguen las versiones de Fabric", "warn")
                self._load_loaders()
                return
            if self.fabric_supported is False:
                self.toast(f"Fabric no está disponible para {self.selected_version}", "error")
                return
        self.update_config({"use_fabric": self.use_fabric, "fabric_loader": loader})
        self.set_state("busy", "Preparando…")
        self.pages["home"].set_progress(0, "")
        config = dict(self.config_data)
        args = (config, self.current_account, self.selected_version, self.use_fabric, loader, not config.get("keep_open", True))
        threading.Thread(target=self._launch_worker, args=args, daemon=True, name="launch").start()

    def _launch_worker(self, config, account, version_id, use_fabric, loader, detach):
        post = bridge.post
        box: dict = {}
        try:
            plan = prepare_launch(
                config, account, version_id, use_fabric=use_fabric, fabric_loader=loader,
                log=lambda m: post(self.log, m), progress=self._on_progress, session=make_session(),
            )
            post(self.set_state, "busy", "Iniciando Minecraft…")
            box["handle"] = run_launch(
                plan, log=lambda m: post(self.log, m),
                on_exit=lambda code: post(self._on_game_exit, code, plan, box.get("handle")), detach=detach,
            )
        except Exception as exc:
            post(self._on_launch_error, exc, traceback.format_exc())
            return
        post(self._on_game_started, plan, detach)

    def _on_progress(self, *args):
        now = time.monotonic()
        if now - self._last_progress < 0.05:
            return
        self._last_progress = now
        done, total = (args + (0, 0))[:2]
        bdone, btotal = (args + (0, 0, 0, 0))[2:4]
        fraction = bdone / btotal if btotal else (done / total if total else None)
        text = args[4] if len(args) > 4 and args[4] else ""
        bridge.post(self._apply_progress, fraction, text)

    def _apply_progress(self, fraction, text):
        if self.launch_state != "busy":
            return
        self.pages["home"].set_progress(fraction, f"{text}  {fraction * 100:.0f}%" if fraction is not None and text else text)
        if text:
            self.state_text = text
            self.pages["home"].refresh_state()

    def _on_game_started(self, plan, detach):
        self.set_state("playing", f"Jugando Minecraft {plan.version_id}")
        self.pages["home"].set_progress(1.0, "")
        self.toast("¡Minecraft iniciado! Disfruta", "ok")
        if detach:
            self.after(900, self._on_close)

    def _on_game_exit(self, code, plan, handle):
        if self._closing:
            return
        self.pages["home"].set_progress(0, "")
        if code == 0:
            self.set_state("ready", "Listo para jugar")
            return
        tail = "\n".join(getattr(handle, "tail", []) or [])
        self.log(f"El juego se cerró con código {code}. Registro completo: {plan.log_file}")
        if tail:
            self.log("Últimas líneas:\n" + tail)
        self.set_state("error", f"El juego se cerró con error (código {code})")
        self.toast(f"Minecraft se cerró con error (código {code}). Revisa la Consola.", "error")

    def _on_launch_error(self, exc, trace):
        message = describe_error(exc)
        self.log(f"Error: {message}")
        self.log(trace)
        self.pages["home"].set_progress(0, "")
        self.set_state("error", message[:90])
        self.toast(message, "error")

    def check_for_updates(self, manual=False):
        if sys.platform != "win32":
            if manual:
                self.toast(
                    "Las actualizaciones automáticas estarán disponibles "
                    "en Windows. El paquete Debian se integrará más adelante.",
                    "info",
                )
            return

        if self._update_checking:
            if manual:
                self.toast("Ya se está comprobando si hay actualizaciones.", "info")
            return

        self._update_checking = True

        if manual:
            self.toast("Buscando actualizaciones...", "info")

        def worker():
            try:
                release = updater.check_for_update(make_session())
                bridge.post(self._update_check_done, release, "", manual)
            except Exception as exc:
                bridge.post(
                    self._update_check_done,
                    None,
                    describe_error(exc),
                    manual,
                )

        threading.Thread(
            target=worker,
            daemon=True,
            name="update-check",
        ).start()

    def _update_check_done(self, release, error, manual):
        self._update_checking = False

        if self._closing:
            return

        if error:
            if manual:
                self.toast(f"No se pudo buscar actualizaciones: {error}", "error")
            else:
                self.log(f"Comprobación automática de actualizaciones: {error}")
            return

        if release is None:
            if manual:
                self.toast("CraftLauncher ya está actualizado.", "ok")
            return

        self._pending_release = release

        settings = self.pages.get("settings")
        if settings and alive(settings):
            settings.set_update_available(release)

        self.toast(
            f"CraftLauncher {release.version} está disponible.",
            "ok",
        )

        if manual:
            self.open_update_dialog()

    def open_update_dialog(self):
        if sys.platform != "win32":
            self.toast(
                "El instalador de Windows no se puede ejecutar en Debian.",
                "warn",
            )
            return

        if not self._pending_release:
            self.check_for_updates(manual=True)
            return

        self._open_dialog(
            "update",
            lambda: UpdateDialog(self, self._pending_release),
        )

    def download_update(self, release, dialog):
        if self.launch_state in ("busy", "playing"):
            dialog.download_failed(
                "No puedes actualizar mientras Minecraft está ejecutándose."
            )
            return

        if self._update_downloading:
            dialog.download_failed("Ya hay una descarga en curso.")
            return

        self._update_downloading = True

        def report_progress(done, total, *extra):
            bridge.post(dialog.set_progress, done, total)

        def worker():
            try:
                path = updater.download_update(
                    release,
                    make_session(),
                    progress=report_progress,
                )
                bridge.post(self._update_download_done, dialog, path, "")
            except Exception as exc:
                bridge.post(
                    self._update_download_done,
                    dialog,
                    None,
                    describe_error(exc),
                )

        threading.Thread(
            target=worker,
            daemon=True,
            name="update-download",
        ).start()

    def _update_download_done(self, dialog, path, error):
        self._update_downloading = False

        if self._closing or not alive(dialog):
            return

        if error:
            self.log(f"Error al descargar actualización: {error}")
            dialog.download_failed(error)
            return

        dialog.download_finished(path)
        self.toast("Actualización descargada y verificada.", "ok")

    def install_update(self, installer_path):
        if sys.platform != "win32":
            self.toast("Este instalador solo funciona en Windows.", "error")
            return

        if self.launch_state in ("busy", "playing"):
            self.toast(
                "Cierra Minecraft antes de instalar la actualización.",
                "warn",
            )
            return

        from pathlib import Path

        installer = Path(installer_path)

        if not installer.is_file():
            self.toast("No se encuentra el instalador descargado.", "error")
            return

        confirmed = messagebox.askyesno(
            "Instalar actualización",
            (
                f"Se instalará CraftLauncher "
                f"{self._pending_release.version}.\n\n"
                "CraftLauncher se cerrará para iniciar el instalador.\n"
                "Tus cuentas, configuraciones, mods y mundos se conservarán.\n\n"
                "¿Deseas continuar?"
            ),
            parent=self,
        )

        if not confirmed:
            return

        try:
            import ctypes

            result = ctypes.windll.shell32.ShellExecuteW(
                None,
                "runas",
                str(installer),
                None,
                str(installer.parent),
                1,
            )

            if result <= 32:
                raise OSError(
                    f"Windows no pudo iniciar el instalador (código {result})."
                )

            self._on_close()

        except Exception as exc:
            self.toast(
                f"No se pudo iniciar el instalador: {describe_error(exc)}",
                "error",
            )


    def _on_close(self):
        if self._closing:
            return
        self._closing = True
        bridge.detach()
        try:
            self.destroy()
        except Exception:
            pass


def run_app():
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("green")
    App().mainloop()
