import hashlib
import http.server
import io
import json
import os
import stat
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["CRAFTLAUNCHER_DIR"] = tempfile.mkdtemp(prefix="cl-test-launcher-")

from core import assets as assets_mod  
from core import fabric as fabric_mod  
from core import java as java_mod  
from core import launch as launch_mod  
from core import libraries as libs_mod 
from core import natives as natives_mod  
from core import settings as settings_mod  
from core import versions as versions_mod  
from core.accounts import add_account 
from core.http import download_file, make_session  

sha1 = lambda b: hashlib.sha1(b).hexdigest()  


def make_zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


class FakeMojang:
    """Servidor local con manifiesto, versiones, bibliotecas y assets de mentira."""

    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.fail_paths: set[str] = set()
        self.server = None

    def add(self, path: str, data: bytes | dict):
        self.files[path] = json.dumps(data).encode() if isinstance(data, dict) else data
        return self.url(path)

    def url(self, path):
        return f"http://127.0.0.1:{self.server.server_port}{path}"

    def start(self):
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path in outer.fail_paths or self.path not in outer.files:
                    self.send_error(500 if self.path in outer.fail_paths else 404)
                    return
                body = outer.files[self.path]
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


def fake_java(directory: Path, name: str, major_text: str, body: str = "") -> Path:
    path = directory / name
    script = (
        "#!/bin/sh\n"
        'if [ "$1" = "-version" ]; then\n'
        f'  echo \'openjdk version "{major_text}" 2024-01-01\' 1>&2\n'
        "  exit 0\n"
        "fi\n"
        f"{body}\n"
    )
    path.write_text(script)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


class BaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.net = FakeMojang()
        cls.net.start()

    @classmethod
    def tearDownClass(cls):
        cls.net.stop()

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cl-test-"))
        self.session = make_session()
        self.session.mount("http://", __import__("requests").adapters.HTTPAdapter(max_retries=0))
        self.net.fail_paths.clear()


class HttpTests(BaseTest):
    def test_download_ok_and_skip(self):
        data = b"hola" * 1000
        url = self.net.add("/f.bin", data)
        dest = self.tmp / "a" / "f.bin"
        self.assertTrue(download_file(self.session, url, dest, sha1(data)))
        self.assertEqual(dest.read_bytes(), data)
        self.assertFalse(download_file(self.session, url, dest, sha1(data)))  

    def test_bad_hash_leaves_no_part_files(self):
        url = self.net.add("/bad.bin", b"contenido")
        dest = self.tmp / "bad.bin"
        with self.assertRaises(RuntimeError):
            download_file(self.session, url, dest, "0" * 40)
        self.assertFalse(dest.exists())
        self.assertEqual(list(self.tmp.glob("*.part.*")), [])

    def test_http_error_leaves_no_part_files(self):
        self.net.fail_paths.add("/boom.bin")
        with self.assertRaises(Exception):
            download_file(self.session, self.net.url("/boom.bin"), self.tmp / "boom.bin")
        self.assertEqual(list(self.tmp.glob("*.part.*")), [])

    def test_zero_byte_existing_file_is_replaced(self):
        """Bug original: un archivo vacío sin sha1 se conservaba y la descarga nueva se descartaba."""
        url = self.net.add("/mod.jar", b"JARDATA")
        dest = self.tmp / "mod.jar"
        dest.write_bytes(b"")
        download_file(self.session, url, dest)
        self.assertEqual(dest.read_bytes(), b"JARDATA")


class NativesTests(unittest.TestCase):
    def test_zip_slip_is_blocked(self):
        tmp = Path(tempfile.mkdtemp())
        jar = tmp / "n.jar"
        jar.write_bytes(make_zip({"lib.so": b"ok", "../evil.txt": b"x", "META-INF/m": b"x", "sub/b.so": b"y"}))
        out = tmp / "natives"
        natives_mod.extract_jar(jar, out, ["META-INF/"])
        self.assertTrue((out / "lib.so").is_file())
        self.assertTrue((out / "sub" / "b.so").is_file())
        self.assertFalse((tmp / "evil.txt").exists())
        self.assertFalse((out / "META-INF").exists())

    def test_arch_placeholder_is_resolved(self):
        lib = {"natives": {"windows": "natives-windows-${arch}"}}
        name = natives_mod.native_classifier_name(lib, "windows")
        self.assertIn(name, ("natives-windows-64", "natives-windows-32"))
        self.assertNotIn("${arch}", name)


class LibrariesTests(unittest.TestCase):
    def test_dedupe_and_foreign_natives(self):
        art = lambda p: {"path": p, "url": "http://x/" + p, "sha1": "0" * 40}  # noqa: E731
        version = {
            "libraries": [
                {"name": "a.b:core:1.0", "downloads": {"artifact": art("a/b/core/1.0/core-1.0.jar")}},
                {"name": "a.b:core:2.0", "downloads": {"artifact": art("a/b/core/2.0/core-2.0.jar")}},
                {"name": "a.b:other:1.0", "downloads": {"artifact": art("a/b/other/1.0/other-1.0.jar")}},
                {  # nativos que solo existen para Windows: no debe tocarse en Linux
                    "name": "x.y:old:1.0",
                    "natives": {"windows": "natives-windows"},
                    "downloads": {"classifiers": {"natives-windows": art("x/y/old/1.0/old-1.0-natives-windows.jar")}},
                },
                {
                    "name": "org.lwjgl:lwjgl:3.3.1:natives-linux",
                    "downloads": {"artifact": art("org/lwjgl/lwjgl/3.3.1/lwjgl-3.3.1-natives-linux.jar")},
                    "rules": [{"action": "allow", "os": {"name": "linux"}}],
                },
            ]
        }
        cp, nat = libs_mod.collect_libraries([version], "linux", "x86_64", {})
        names = [lib["name"] for lib, _ in cp]
        self.assertEqual(names, ["a.b:core:2.0", "a.b:other:1.0"])  
        self.assertEqual([lib["name"] for lib, _ in nat], ["org.lwjgl:lwjgl:3.3.1:natives-linux"])


class JavaTests(unittest.TestCase):
    def test_parse_versions(self):
        cases = {
            'java version "1.8.0_392"': 8,
            'openjdk version "17.0.9" 2023': 17,
            'openjdk version "21" 2023': 21,
            'openjdk version "22-ea" 2024': 22,
            'openjdk version "1.7.0_80"': 7,
        }
        for text, major in cases.items():
            self.assertEqual(java_mod.parse_java_version(text)[0], major, text)
        self.assertIsNone(java_mod.parse_java_version("nada"))

    def test_javaw_is_probed_through_java_exe(self):
        """Bug original: `javaw.exe -version` no imprime nada, así que Java nunca se detectaba en Windows."""
        tmp = Path(tempfile.mkdtemp())
        bin_dir = tmp / "bin"
        bin_dir.mkdir()
        silent = bin_dir / "javaw.exe"
        silent.write_text("#!/bin/sh\nexit 0\n")  
        fake_java(bin_dir, "java.exe", "17.0.1")
        info = java_mod.probe_java(silent)
        self.assertIsNotNone(info)
        self.assertEqual(info.major, 17)
        self.assertEqual(java_mod.launch_executable(info).name, "java.exe")


class ConfigTests(unittest.TestCase):
    def test_settings_roundtrip_and_coercion(self):
        cfg = settings_mod.load_settings()
        cfg["ram_mb"] = "abc"
        cfg["fullscreen"] = "true"
        cfg["resolution_width"] = "1280"
        settings_mod.save_settings(cfg)
        loaded = settings_mod.load_settings()
        self.assertEqual(loaded["ram_mb"], settings_mod.DEFAULTS["ram_mb"])
        self.assertIs(loaded["fullscreen"], True)
        self.assertEqual(loaded["resolution_width"], 1280)

    def test_corrupt_files_do_not_crash(self):
        settings_mod.CONFIG_FILE.write_text("{ esto no es json")
        self.assertEqual(settings_mod.load_settings()["ram_mb"], settings_mod.DEFAULTS["ram_mb"])
        from core import accounts

        accounts._ACCOUNTS_FILE.write_text('{"no": "es lista"}')
        self.assertEqual(accounts.load_accounts(), [])
        with self.assertRaises(ValueError):
            add_account("a")

    def test_fabric_merge_keeps_legacy_detection(self):
        base = {"id": "1.12.2", "libraries": [], "minecraftArguments": "--x"}
        merged = fabric_mod.merge_profiles(base, {"id": "fab", "libraries": []})
        self.assertNotIn("arguments", merged)
        self.assertEqual(merged["minecraftArguments"], "--x")


class FullLaunchTests(BaseTest):
    """prepare_launch + run_launch de principio a fin contra el servidor falso."""

    def setUp(self):
        super().setUp()
        net = self.net
        asset_data = b"OGG-SOUND"
        digest = sha1(asset_data)
        net.add(f"/res/{digest[:2]}/{digest}", asset_data)
        net.add("/assets/12.json", {"objects": {"minecraft/sounds/a.ogg": {"hash": digest, "size": len(asset_data)}}})
        net.add("/assets/legacy.json", {"virtual": True, "objects": {"sound/a.ogg": {"hash": digest, "size": len(asset_data)}}})

        lib_data = b"LIBJAR"
        net.add("/lib/core-1.0.jar", lib_data)
        nat_zip = make_zip({"liblwjgl.so": b"SO", "../evil.txt": b"x"})
        net.add("/lib/lwjgl-natives.jar", nat_zip)
        client = b"CLIENTJAR"
        net.add("/client.jar", client)

        def art(path, data, url):
            return {"path": path, "url": net.url(url), "sha1": sha1(data), "size": len(data)}

        net.add(
            "/v/1.20.1.json",
            {
                "id": "1.20.1",
                "type": "release",
                "mainClass": "net.minecraft.client.main.Main",
                "javaVersion": {"majorVersion": 17},
                "assetIndex": {"id": "12", "url": net.url("/assets/12.json")},
                "downloads": {"client": {"url": net.url("/client.jar"), "sha1": sha1(client), "size": len(client)}},
                "libraries": [
                    {"name": "a.b:core:1.0", "downloads": {"artifact": art("a/b/core/1.0/core-1.0.jar", lib_data, "/lib/core-1.0.jar")}},
                    {
                        "name": "org.lwjgl:lwjgl:3.3.1:natives-linux",
                        "rules": [{"action": "allow", "os": {"name": "linux"}}],
                        "downloads": {"artifact": art("org/lwjgl/lwjgl-natives.jar", nat_zip, "/lib/lwjgl-natives.jar")},
                    },
                ],
                "arguments": {
                    "jvm": ["-Djava.library.path=${natives_directory}", "-cp", "${classpath}"],
                    "game": [
                        "--username", "${auth_player_name}", "--version", "${version_name}",
                        "--assetsDir", "${assets_root}", "--assetIndex", "${assets_index_name}",
                        {"rules": [{"action": "allow", "features": {"has_custom_resolution": True}}],
                         "value": ["--width", "${resolution_width}", "--height", "${resolution_height}"]},
                    ],
                },
            },
        )
        net.add(
            "/v/1.7.2.json",
            {
                "id": "1.7.2",
                "type": "release",
                "mainClass": "net.minecraft.client.main.Main",
                "assetIndex": {"id": "legacy", "url": net.url("/assets/legacy.json")},
                "downloads": {"client": {"url": net.url("/client.jar"), "sha1": sha1(client), "size": len(client)}},
                "libraries": [],
                "minecraftArguments": "--username ${auth_player_name} --assetsDir ${game_assets} --gameDir ${game_directory}",
            },
        )
        net.add(
            "/manifest.json",
            {"versions": [
                {"id": "1.20.1", "type": "release", "url": net.url("/v/1.20.1.json"), "releaseTime": "2023-06-12T00:00:00+00:00"},
                {"id": "1.7.2", "type": "release", "url": net.url("/v/1.7.2.json"), "releaseTime": "2013-10-25T00:00:00+00:00"},
            ]},
        )

        self._orig = (assets_mod.RESOURCES_BASE, versions_mod.VERSION_MANIFEST_URL)
        assets_mod.RESOURCES_BASE = net.url("/res/")
        versions_mod.VERSION_MANIFEST_URL = net.url("/manifest.json")
        versions_mod._MANIFEST_CACHE.unlink(missing_ok=True)

        self.java17 = fake_java(self.tmp, "java17", "17.0.9", 'echo "GAME START $@"\necho "linea de error" 1>&2\nexit 3')
        self.config = {
            **settings_mod.DEFAULTS,
            "game_dir": str(self.tmp / "mc"),
            "java_path": str(self.java17),
            "ram_mb": 3072,
            "fullscreen": True,
            "resolution_width": 1000,
            "resolution_height": 600,
            "extra_jvm_args": '-Dfoo="bar baz" -XX:+UseG1GC',
        }
        self.account = add_account("Tester")

    def tearDown(self):
        assets_mod.RESOURCES_BASE, versions_mod.VERSION_MANIFEST_URL = self._orig

    def test_modern_version_end_to_end(self):
        progress_calls = []
        logs = []
        plan = launch_mod.prepare_launch(
            self.config, self.account, "1.20.1", log=logs.append,
            progress=lambda *a: progress_calls.append(a), session=self.session,
        )
        cmd = plan.command
        self.assertEqual(cmd[0], str(self.java17))
        self.assertIn("-Xmx3072M", cmd)
        self.assertIn("-Dfoo=bar baz", cmd) 
        self.assertIn("--fullscreen", cmd)  
        self.assertEqual(cmd[cmd.index("--width") + 1], "1000")
        self.assertEqual(cmd[cmd.index("--username") + 1], "Tester")
        cp = cmd[cmd.index("-cp") + 1]
        self.assertIn("core-1.0.jar", cp)
        self.assertTrue(cp.endswith("1.20.1.jar"))
        self.assertTrue(all(Path(p).is_file() for p in cp.split(os.pathsep)))

        self.assertTrue((plan.natives_dir / "liblwjgl.so").is_file())
        self.assertFalse((plan.natives_dir.parent / "evil.txt").exists())

        self.assertTrue(any(c[4].startswith("Assets") for c in progress_calls if len(c) > 4))
        client_calls = [c for c in progress_calls if len(c) > 4 and c[4].startswith("Cliente")]
        self.assertTrue(client_calls and all(c[1] > 0 for c in client_calls))
        self.assertEqual(plan.required_java, 17)

        tail_codes = []
        done = threading.Event()
        handle = launch_mod.run_launch(plan, log=logs.append, on_exit=lambda c: (tail_codes.append(c), done.set()))
        self.assertTrue(done.wait(10))
        self.assertEqual(tail_codes, [3])
        self.assertTrue(any("GAME START" in line for line in handle.tail))
        self.assertTrue(any("linea de error" in line for line in handle.tail))
        self.assertIn("GAME START", plan.log_file.read_text())

    def test_detached_launch_writes_straight_to_log(self):
        plan = launch_mod.prepare_launch(self.config, self.account, "1.20.1", session=self.session)
        done = threading.Event()
        launch_mod.run_launch(plan, on_exit=lambda c: done.set(), detach=True)
        self.assertTrue(done.wait(10))
        self.assertIn("GAME START", plan.log_file.read_text())

    def test_legacy_version_gets_virtual_assets(self):
        plan = launch_mod.prepare_launch(self.config, self.account, "1.7.2", session=self.session)
        cmd = plan.command
        game_assets = cmd[cmd.index("--assetsDir") + 1]
        self.assertTrue(game_assets.endswith(os.path.join("virtual", "legacy")))
        self.assertEqual((Path(game_assets) / "sound" / "a.ogg").read_bytes(), b"OGG-SOUND")
        self.assertIn("-cp", cmd) 
        self.assertEqual(cmd[cmd.index("--width") + 1], "1000")  

    def test_corrupt_asset_is_redownloaded(self):
        launch_mod.prepare_launch(self.config, self.account, "1.20.1", session=self.session)
        target = next(p for p in (Path(self.config["game_dir"]) / "assets" / "objects").rglob("*") if p.is_file())
        target.write_bytes(b"X")  
        launch_mod.prepare_launch(self.config, self.account, "1.20.1", session=self.session)
        self.assertEqual(target.read_bytes(), b"OGG-SOUND")

    def test_too_old_java_triggers_managed_runtime(self):
        old = fake_java(self.tmp, "java8", "1.8.0_392")
        cfg = {**self.config, "java_path": str(old)}
        calls = []
        orig = java_mod.ensure_runtime
        java_mod.ensure_runtime = lambda major, session, log=None, progress=None: (calls.append(major), self.java17)[1]
        try:
            plan = launch_mod.prepare_launch(cfg, self.account, "1.20.1", session=self.session)
        finally:
            java_mod.ensure_runtime = orig
        self.assertEqual(calls, [17])
        self.assertEqual(plan.java.major, 17)

    def test_library_download_failure_is_reported_clearly(self):
        self.net.fail_paths.add("/lib/core-1.0.jar")
        with self.assertRaises(RuntimeError) as ctx:
            launch_mod.prepare_launch(self.config, self.account, "1.20.1", session=self.session)
        self.assertIn("bibliotecas", str(ctx.exception))

    def test_offline_manifest_falls_back_to_stale_cache_and_installed(self):
        paths = settings_mod.game_paths(self.config)
        svc = versions_mod.VersionService(paths, self.session)
        self.assertEqual(len(svc.list_versions()), 2)

        os.utime(versions_mod._MANIFEST_CACHE, (0, 0)) 
        self.net.fail_paths.add("/manifest.json")
        svc2 = versions_mod.VersionService(paths, self.session)
        self.assertEqual(len(svc2.list_versions()), 2)
        self.assertTrue(svc2.offline)
  
        versions_mod._MANIFEST_CACHE.unlink()
        d = paths["versions"] / "1.20.1"
        d.mkdir(parents=True, exist_ok=True)
        (d / "1.20.1.json").write_text(json.dumps({"id": "1.20.1", "type": "release", "downloads": {"client": {"url": "x"}}}))
        (d / "1.20.1.jar").write_bytes(b"x")
        svc3 = versions_mod.VersionService(paths, self.session)
        ids = [e["id"] for e in svc3.list_versions()]
        self.assertEqual(ids, ["1.20.1"])
        self.assertIn("1.20.1", svc3.installed_ids())


if __name__ == "__main__":
    unittest.main()
