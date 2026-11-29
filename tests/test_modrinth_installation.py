
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from core.mods import ModsManager


def make_version(project_id, filename, version_id=None):
    return {
        "project_id": project_id,
        "id": version_id or f"{project_id}-version",
        "version_number": "1.0.0",
        "name": project_id.capitalize(),
        "files": [
            {
                "filename": filename,
                "primary": True,
                "hashes": {"sha1": "fake"},
                "url": "https://example.com/mod.jar",
            }
        ],
    }


class ModrinthInstallationTests(unittest.TestCase):

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.game_dir = Path(self.temp.name) / "minecraft"

        self.config = {
            "game_dir": str(self.game_dir),
            "modrinth_installed": {},
        }

        self.manager = ModsManager(self.config)
        self.client = Mock()

    def fake_download(self, version, dest_dir):
        filename = version["files"][0]["filename"]
        path = Path(dest_dir) / filename
        path.write_bytes(b"verified mod")
        return path

    @patch("core.mods.save_settings")
    def test_installs_multiple_mods(self, save_settings):
        versions = [
            make_version("mod-a", "mod-a.jar"),
            make_version("mod-b", "mod-b.jar"),
        ]

        self.client.download_version.side_effect = self.fake_download

        installed = self.manager.install_modrinth_versions(
            self.client,
            versions,
        )

        self.assertEqual(len(installed), 2)
        self.assertTrue((self.manager.mods_dir / "mod-a.jar").is_file())
        self.assertTrue((self.manager.mods_dir / "mod-b.jar").is_file())

        self.assertEqual(
            self.manager.get_installed_modrinth_ids(),
            {"mod-a", "mod-b"},
        )

        save_settings.assert_called_once()

    def test_rejects_duplicate_filenames(self):
        versions = [
            make_version("mod-a", "same.jar"),
            make_version("mod-b", "same.jar"),
        ]

        with self.assertRaises(FileExistsError):
            self.manager.install_modrinth_versions(
                self.client,
                versions,
            )

        self.client.download_version.assert_not_called()

    def test_download_failure_leaves_no_installed_files(self):
        versions = [
            make_version("mod-a", "mod-a.jar"),
            make_version("mod-b", "mod-b.jar"),
        ]

        def download_with_failure(version, dest_dir):
            if version["project_id"] == "mod-b":
                raise RuntimeError("Download failed")

            return self.fake_download(version, dest_dir)

        self.client.download_version.side_effect = download_with_failure

        with self.assertRaisesRegex(RuntimeError, "Download failed"):
            self.manager.install_modrinth_versions(
                self.client,
                versions,
            )

        self.assertEqual(list(self.manager.mods_dir.iterdir()), [])
        self.assertEqual(self.config["modrinth_installed"], {})

    @patch("core.mods.save_settings", side_effect=OSError("Save failed"))
    def test_registry_failure_rolls_back_installed_files(self, save_settings):
        versions = [
            make_version("mod-a", "mod-a.jar"),
            make_version("mod-b", "mod-b.jar"),
        ]

        self.client.download_version.side_effect = self.fake_download

        with self.assertRaisesRegex(OSError, "Save failed"):
            self.manager.install_modrinth_versions(
                self.client,
                versions,
            )

        self.assertEqual(list(self.manager.mods_dir.iterdir()), [])
        self.assertEqual(self.config["modrinth_installed"], {})


if __name__ == "__main__":
    unittest.main()
