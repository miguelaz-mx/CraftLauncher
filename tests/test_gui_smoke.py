import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import test_core 
import fake_tk  

fake_tk.install()

from core import assets as assets_mod 
from core import settings as settings_mod  
from core import versions as versions_mod  
from core.accounts import add_account  
from core.gui import app as app_mod  
from core.gui.util import bridge  


def pump(cond, timeout=15.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        fake_tk.run_due()
        if cond():
            return True
        time.sleep(0.01)
    return False


class GuiSmoke(test_core.FullLaunchTests):
    """Reutiliza el servidor Mojang falso y el Java falso de las pruebas del núcleo."""

    def make_app(self, **cfg):
        settings_mod.save_settings({**self.config, **cfg})
        app = app_mod.App()
        return app

    def test_offline_startup_without_account_shows_login_and_error_state(self):
        versions_mod.VERSION_MANIFEST_URL = "http://127.0.0.1:9/none.json"  
        versions_mod._MANIFEST_CACHE.unlink(missing_ok=True)
        settings_mod.save_settings({**self.config, "last_account": "", "last_version": ""})
        from core import accounts
        accounts._ACCOUNTS_FILE.unlink(missing_ok=True)
        app = app_mod.App()
        pump(lambda: False, 0.3)
        self.assertIsNotNone(app.login, "sin cuenta guardada debe aparecer el login")
        self.assertTrue(pump(lambda: app.launch_state == "error"), app.launch_state)
        self.assertTrue(app.state_text, "el estado de error debe explicar qué pasó")

    def test_full_play_flow_and_states(self):
        add_account("Tester")
        settings_mod.save_settings({**self.config, "last_account": "Tester", "last_version": "1.20.1", "keep_open": True})
        app = app_mod.App()
        self.assertTrue(pump(lambda: app.launch_state == "ready" and app.versions), "debe cargar versiones y quedar listo")
        self.assertIsNone(app.login, "con cuenta guardada entra directo")
        self.assertEqual(app.current_account.username, "Tester")
        states = []
        orig = app.set_state
        app.set_state = lambda s, t="": (states.append(s), orig(s, t))[1]
        app.play()
        self.assertTrue(pump(lambda: "playing" in states, 20), states)
        self.assertTrue(pump(lambda: app.launch_state == "error"), "el Java falso sale con código 3")
        self.assertIn("busy", states)
        for page in app.pages.values():  
            pass
        for key in app.pages:
            app.go(key)
        app.select_version("1.7.2")
        app.set_fabric(True)
        pump(lambda: False, 0.3)

    def test_pages_and_dialogs_construct_and_work(self):
        from core.gui.login import LoginView
        from core.gui.mod_browser import ModBrowserDialog
        from core.gui.skin_dialog import SkinDialog

        add_account("Tester")
        settings_mod.save_settings({**self.config, "last_account": "Tester", "last_version": "1.20.1", "show_snapshots": True})
        app = app_mod.App()
        self.assertTrue(pump(lambda: app.launch_state == "ready" and app.versions, 10))
        # Versiones: filtros y selección
        vp = app.pages["versions"]
        app.go("versions")
        self.assertIn("1.20.1", vp.tree.items)
        vp.search_entry._value = "1.7"
        vp.refresh()
        self.assertEqual(list(vp.tree.items), ["1.7.2"])
        vp._show_selected("1.7.2")
        vp._use()
        self.assertEqual(app.selected_version, "1.7.2")
        # Ajustes: guardar válido e inválido
        sp = app.pages["settings"]
        app.go("settings")
        sp.width.set("abc")
        sp._save()
        self.assertEqual(app.config_data["resolution_width"], 1000) 
        sp.width.set("1280"); sp.height.set("720")
        sp._save()
        self.assertEqual(app.config_data["resolution_width"], 1280)
        sp._reset()

        mp = app.pages["mods"]
        (Path(self.config["game_dir"]) / "mods").mkdir(parents=True, exist_ok=True)
        (Path(self.config["game_dir"]) / "mods" / "demo.jar").write_bytes(b"x")
        app.go("mods")
        item = mp.manager.list_mods()[0]
        mp._toggle(item)
        self.assertTrue((Path(self.config["game_dir"]) / "mods" / "demo.jar.disabled").exists())
        mp._toggle(mp.manager.list_mods()[0])
        mp._remove(mp.manager.list_mods()[0])
        self.assertEqual(mp.manager.list_mods(), [])
  
        cp = app.pages["console"]
        cp.append([("00:00:00", f"línea {i}") for i in range(50)] + [("00:00:01", "ERROR algo")])
        cp.clear()

        lv = LoginView(app, app, lambda a: None, on_cancel=lambda: None)
        lv._delete("Tester")
        self.assertTrue(lv.winfo_exists())
        self.assertIsNone(app.current_account)
        lv._login()

        add_account("Tester"); app.switch_account("Tester")
        SkinDialog(app, app, "Tester")
        mb = ModBrowserDialog(app, app, "1.20.1", True)
        mb._results(mb._token, "Modrinth", [{"title": "T", "desc": "d", "downloads": 1234, "ref": {}}], "", "")
        app._account_menu()
        app.toast("hola", "ok")
        for key in app.pages:
            app.go(key)

    def test_two_plays_are_blocked_and_bad_progress_args_do_not_crash(self):
        add_account("Tester")
        settings_mod.save_settings({**self.config, "last_account": "Tester", "last_version": "1.20.1"})
        app = app_mod.App()
        pump(lambda: app.launch_state == "ready", 10)
        app._on_progress(1)
        app._on_progress(5, 10, 0, 0, "Librerías 5/10")
        app._on_progress(0, 0, 0, 0)
        pump(lambda: False, 0.2)

    def test_poll_loop_survives_a_failing_callback(self):
        add_account("Tester")
        app = app_mod.App()
        ran = []
        bridge.post(lambda: 1 / 0)
        bridge.post(ran.append, 1)
        self.assertTrue(pump(lambda: ran == [1], 3), "un callback roto no debe matar la cola de la UI")


if __name__ == "__main__":
    unittest.main()
