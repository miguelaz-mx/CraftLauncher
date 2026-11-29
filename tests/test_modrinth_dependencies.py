
import unittest
from unittest.mock import Mock

from core.mod_sources.modrinth import ModrinthClient


GAME = "1.20.1"
LOADER = "fabric"


def make_version(
    version_id,
    project_id,
    dependencies=None,
    game_versions=None,
    loaders=None,
    version_type="release",
):
    return {
        "id": version_id,
        "project_id": project_id,
        "version_number": version_id,
        "version_type": version_type,
        "game_versions": game_versions or [GAME],
        "loaders": loaders or [LOADER],
        "dependencies": dependencies or [],
        "files": [],
    }


def dependency(project_id, dep_type="required", version_id=None):
    return {
        "project_id": project_id,
        "version_id": version_id,
        "dependency_type": dep_type,
    }


class ModrinthDependencyTests(unittest.TestCase):

    def setUp(self):
        self.client = ModrinthClient(session=Mock())

    def test_required_dependency_is_resolved(self):
        root = make_version(
            "root-v1",
            "root",
            [dependency("library")],
        )

        library = make_version("library-v1", "library")

        self.client.get_versions = Mock(return_value=[library])

        plan = self.client.resolve_dependencies(
            root, GAME, LOADER
        )

        self.assertEqual(
            [v["project_id"] for v in plan["dependencies"]],
            ["library"],
        )

    def test_transitive_dependencies_are_resolved(self):
        root = make_version(
            "root-v1",
            "root",
            [dependency("library")],
        )

        library = make_version(
            "library-v1",
            "library",
            [dependency("core")],
        )

        core = make_version("core-v1", "core")

        versions = {
            "library": [library],
            "core": [core],
        }

        self.client.get_versions = Mock(
            side_effect=lambda project, *_: versions[project]
        )

        plan = self.client.resolve_dependencies(
            root, GAME, LOADER
        )

        projects = {
            v["project_id"] for v in plan["dependencies"]
        }

        self.assertEqual(projects, {"library", "core"})

    def test_installed_dependency_is_skipped(self):
        root = make_version(
            "root-v1",
            "root",
            [dependency("library")],
        )

        self.client.get_versions = Mock()

        plan = self.client.resolve_dependencies(
            root,
            GAME,
            LOADER,
            installed_project_ids={"library"},
        )

        self.assertEqual(plan["dependencies"], [])
        self.client.get_versions.assert_not_called()

    def test_cycle_is_detected(self):
        root = make_version(
            "root-v1",
            "root",
            [dependency("library")],
        )

        library = make_version(
            "library-v1",
            "library",
            [dependency("root")],
        )

        versions = {
            "library": [library],
            "root": [root],
        }

        self.client.get_versions = Mock(
            side_effect=lambda project, *_: versions[project]
        )

        with self.assertRaisesRegex(RuntimeError, "ciclo"):
            self.client.resolve_dependencies(
                root, GAME, LOADER
            )

    def test_missing_compatible_dependency_fails(self):
        root = make_version(
            "root-v1",
            "root",
            [dependency("library")],
        )

        self.client.get_versions = Mock(return_value=[])

        with self.assertRaisesRegex(
            RuntimeError, "No existe una versión compatible"
        ):
            self.client.resolve_dependencies(
                root, GAME, LOADER
            )

    def test_incompatible_mod_is_detected(self):
        root = make_version(
            "root-v1",
            "root",
            [dependency("bad-mod", "incompatible")],
        )

        bad_mod = make_version("bad-v1", "bad-mod")

        self.client.get_versions = Mock(
            return_value=[bad_mod]
        )

        # La versión incompatible ya está instalada.
        with self.assertRaisesRegex(RuntimeError, "incompatible"):
            self.client.resolve_dependencies(
                root,
                GAME,
                LOADER,
                installed_project_ids={"bad-mod"},
            )

    def test_optional_dependency_is_not_installed_automatically(self):
        root = make_version(
            "root-v1",
            "root",
            [dependency("optional-mod", "optional")],
        )

        plan = self.client.resolve_dependencies(
            root, GAME, LOADER
        )

        self.assertEqual(plan["dependencies"], [])
        self.assertEqual(len(plan["optional"]), 1)
        self.assertEqual(
            plan["optional"][0]["project_id"],
            "optional-mod",
        )

    def test_incompatible_root_version_is_rejected(self):
        root = make_version(
            "root-v1",
            "root",
            game_versions=["1.19.4"],
        )

        with self.assertRaisesRegex(
            RuntimeError, "no es compatible"
        ):
            self.client.resolve_dependencies(
                root, GAME, LOADER
            )


if __name__ == "__main__":
    unittest.main()
