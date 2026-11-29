
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from core.mods import ModsManager


class ModrinthRegistryTests(unittest.TestCase):

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.game_dir = Path(self.temp.name) / "minecraft"

        self.config = {
            "game_dir": str(self.game_dir),
            "modrinth_installed": {},
        }

        self.manager = ModsManager(self.config)

    @patch("core.mods.save_settings")
    def test_register_modrinth_project(self, save_settings):
        mod = self.manager.mods_dir / "example.jar"
        mod.write_bytes(b"mod")

        self.manager.register_modrinth_project(
            project_id="project123",
            filename="example.jar",
            version_id="version123",
            version_number="1.0.0",
            name="Example Mod",
        )

        self.assertIn(
            "project123",
            self.config["modrinth_installed"],
        )

        save_settings.assert_called_once_with(self.config)

    @patch("core.mods.save_settings")
    def test_installed_project_is_detected(self, save_settings):
        mod = self.manager.mods_dir / "example.jar"
        mod.write_bytes(b"mod")

        self.manager.register_modrinth_project(
            "project123",
            "example.jar",
            "version123",
            "1.0.0",
            "Example Mod",
        )

        installed = self.manager.get_installed_modrinth_ids()

        self.assertEqual(installed, {"project123"})

    @patch("core.mods.save_settings")
    def test_disabled_mod_is_detected(self, save_settings):
        mod = self.manager.mods_dir / "example.jar.disabled"
        mod.write_bytes(b"mod")

        self.config["modrinth_installed"]["project123"] = {
            "filename": "example.jar",
            "version_id": "version123",
            "version_number": "1.0.0",
            "name": "Example Mod",
        }

        installed = self.manager.get_installed_modrinth_ids()

        self.assertEqual(installed, {"project123"})

    @patch("core.mods.save_settings")
    def test_missing_file_removes_registry_entry(self, save_settings):
        self.config["modrinth_installed"]["project123"] = {
            "filename": "missing.jar",
            "version_id": "version123",
            "version_number": "1.0.0",
            "name": "Example Mod",
        }

        installed = self.manager.get_installed_modrinth_ids()

        self.assertEqual(installed, set())
        self.assertNotIn(
            "project123",
            self.config["modrinth_installed"],
        )

        save_settings.assert_called_once_with(self.config)

    @patch("core.mods.save_settings")
    def test_removing_mod_removes_registry_entry(self, save_settings):
        mod = self.manager.mods_dir / "example.jar"
        mod.write_bytes(b"mod")

        self.config["modrinth_installed"]["project123"] = {
            "filename": "example.jar",
            "version_id": "version123",
            "version_number": "1.0.0",
            "name": "Example Mod",
        }

        self.manager.remove_mod({
            "path": mod,
        })

        self.assertFalse(mod.exists())
        self.assertNotIn(
            "project123",
            self.config["modrinth_installed"],
        )

        save_settings.assert_called_once_with(self.config)


if __name__ == "__main__":
    unittest.main()
