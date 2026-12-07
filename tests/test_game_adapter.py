import io
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from agent import __main__ as agent_main
from agent import app, event_poller, event_store, registry
from agent.adapter import LaunchSpec, ResourceMinimums
from games.evo import live as evo_live

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "k" * 40


class FakeAdapter:
    id = "fake"
    display_name = "Fake"
    steam_app_id = 1
    steam_platform = "linux"
    steam_entitlement_hint = ""
    launch = LaunchSpec(executable="fake-server")
    min_resources = ResourceMinimums(cpu_cores=1, memory_mib=1024)
    default_config_path = Path("/tmp/fake.json")
    ignored_log_markers = ("SKIPME",)
    live = evo_live
    mods = None

    def metadata(self) -> dict:
        return {}

    def read_config(self, config_path: Path, env: dict) -> dict:
        return {"form": {}}

    def apply_config(self, form: dict, config_path: Path, env: dict) -> dict:
        return {"ok": True}


class FakeAdapterTestCase(unittest.TestCase):
    def setUp(self):
        registry.activate(FakeAdapter())
        self.addCleanup(registry.activate, "evo")


class RegistryTests(unittest.TestCase):
    def test_resolves_evo(self):
        adapter = registry.load("evo")
        self.assertEqual(adapter.id, "evo")
        self.assertEqual(adapter.steam_app_id, 4564210)
        self.assertIsNotNone(adapter.mods)

    def test_resolves_acc_without_mods(self):
        adapter = registry.load("acc")
        self.assertEqual((adapter.id, adapter.steam_app_id), ("acc", 1430110))
        self.assertIsNone(adapter.mods)

    def test_rejects_missing_or_unknown_game(self):
        for value in (None, "", "nope"):
            with self.assertRaises(registry.UnknownGameError):
                registry.load(value)


class StartupGameTests(unittest.TestCase):
    def run_main(self, env):
        stderr = io.StringIO()
        with patch.dict(os.environ, env, clear=True), patch.object(app.sys, "stderr", stderr):
            with patch.object(app, "serve") as serve:
                code = agent_main.main([])
        return code, stderr.getvalue(), serve

    def test_refuses_to_start_without_game(self):
        code, error, serve = self.run_main({"API_TOKEN": TOKEN})
        self.assertEqual(code, 1)
        self.assertIn("GAME is required", error)
        serve.assert_not_called()

    def test_refuses_to_start_with_unknown_game(self):
        code, error, serve = self.run_main({"API_TOKEN": TOKEN, "GAME": "nope"})
        self.assertEqual(code, 1)
        self.assertIn("Unknown GAME 'nope'", error)
        serve.assert_not_called()

    def test_shell_scripts_get_adapter_values_and_fail_without_game(self):
        command = 'eval "$(python3 -m agent.game_env)" && echo "${GAME_STEAM_APP_ID} ${GAME_SERVER_EXECUTABLE}"'
        env = {key: value for key, value in os.environ.items() if key != "GAME"}
        ok = subprocess.run(
            ["bash", "-c", command], cwd=ROOT, env={**env, "GAME": "evo"}, capture_output=True, text=True
        )
        self.assertEqual(ok.stdout.strip(), "4564210 AssettoCorsaEVOServer.exe", ok.stderr)
        missing = subprocess.run(
            ["bash", "-c", 'game_env="$(python3 -m agent.game_env)" || exit 1'],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(missing.returncode, 1)
        self.assertIn("GAME is required", missing.stderr)

    def test_memory_minimum_is_exported_in_mib(self):
        command = 'eval "$(python3 -m agent.game_env)" && echo "${GAME_MIN_CPU_CORES} ${GAME_MIN_MEMORY_MIB}"'
        env = {key: value for key, value in os.environ.items() if key != "GAME"}
        for game, expected in (("evo", "2 4096"), ("acc", "1 512")):
            result = subprocess.run(
                ["bash", "-c", command], cwd=ROOT, env={**env, "GAME": game}, capture_output=True, text=True
            )
            self.assertEqual(result.stdout.strip(), expected, result.stderr)


class EventPollerTests(FakeAdapterTestCase):
    def test_adapter_without_poll_events_is_left_alone(self):
        game = registry.active()
        self.assertEqual(event_poller.poll_once(game), 0)
        self.assertIsNone(event_poller.start(game))

    def test_polled_lines_land_in_the_store_once(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        batches = [["one", "two"], ["two", "three"]]

        class Poller(FakeAdapter):
            def poll_events(self) -> list[str]:
                return batches.pop(0)

        with patch.object(event_store, "DB_PATH", tmp / "events.sqlite"):
            self.assertEqual(event_poller.poll_once(Poller()), 2)
            self.assertEqual(event_poller.poll_once(Poller()), 1)
            self.assertEqual([event["line"] for event in event_store.fetch()["events"]], ["one", "two", "three"])


class ModsUnsupportedTests(FakeAdapterTestCase):
    def test_mod_routes_return_404_without_mod_support(self):
        config = app.DashboardConfig(config_path=Path("nonexistent.json"), token=TOKEN)
        httpd = app.make_server(config, host="127.0.0.1", port=0)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        port = httpd.server_address[1]
        headers = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
        requests = (
            urllib.request.Request(f"http://127.0.0.1:{port}/api/mods", headers=headers),
            urllib.request.Request(
                f"http://127.0.0.1:{port}/api/mods/upload/start", data=b"{}", headers=headers, method="POST"
            ),
        )
        for request in requests:
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(request, timeout=5)
            self.assertEqual(ctx.exception.code, 404)
            self.assertEqual(json.loads(ctx.exception.read()), {"error": "mods not supported for this game"})
            ctx.exception.close()


class IgnoredLinesTests(FakeAdapterTestCase):
    def test_event_store_ignores_the_active_adapter_markers(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        with patch.object(event_store, "DB_PATH", tmp / "events.sqlite"):
            self.assertFalse(event_store.record("[a] SKIPME line"))
            self.assertTrue(event_store.record("[b] Received Ping from 1"))
            event_store.flush()
            self.assertEqual([event["line"] for event in event_store.fetch()["events"]], ["[b] Received Ping from 1"])


if __name__ == "__main__":
    unittest.main()
