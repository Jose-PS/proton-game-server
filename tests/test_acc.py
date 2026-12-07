"""ACC adapter: UTF-16 cfg files with forced values, form validation, live parsing and session results."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from agent.adapter import ApiError
from games.acc import config_io, live, results
from games.acc import metadata
from games.acc.adapter import ADAPTER

ROOT = Path(__file__).resolve().parents[1]
RESULT_SAMPLE = ROOT / "tests" / "fixtures" / "acc_result_sample.json"
LIVE_LINES = [
    "825011: Sending initData with -1 carIndex, meaning connectionId 0 enters as spectator",
    "958966: 1 client(s) online",
    "958966: New connection request: id 1 Jose PS S76561190000000002 on car model 35",
    "958966: Creating new car connection: carId 1001, carModel 35, raceNumber #93",
]
LEAVE_LINES = [
    "1301551: Removing dead connection 1  (last lastUdpPaketReceived 5092)",
    "1301551: Alive connections: 0",
    "1301551: car 1001 has no driving connection anymore, will remove it",
    "1301551: 0 client(s) online",
    "1301551: No drivers around, resetting session",
]
LAP_SAMPLE = [
    "218969: New Split: 218933 for carId 1001 with lapstates:  (raw 0)",
    "218969: Lap carId 1001, driverId 0, lapTime 35791:23:647, timestampMS 218933.000000, flags: %d0, S1 0:31:967, fuel 0.000000",
    "250595: Lap  carId 1001, driverId 0, lapTime 35791:23:647, timestampMS 250559.000000, flags: %d1, S1 0:31:967, S2 0:31:625, fuel 0.000000, hasCut",
    "282361: CarID 1001 : lap closed (95315)",
    "282361: Lap carId 1001, driverId 0, lapTime 1:35:315, timestampMS 282283.000000, flags: %d1, S1 0:31:967, S2 0:31:625, S3 0:31:722, fuel 57.000000, hasCut",
]
CAR_1002_LINE = "958966: Creating new car connection: carId 1002, carModel 35, raceNumber #7"
SESSION_LINES = [
    "243: Session changed: Qualifying -> Qualifying 0",
    "243: Detected sessionPhase <waiting for drivers> -> <waiting for drivers> (Qualifying)",
    "958966: Detected sessionPhase <waiting for drivers> -> <pre session> (Practice)",
    "961967: Detected sessionPhase <session> -> <session> (Practice)",
    "1528261: Session changed: Race -> Practice 0",
    "1301551: Detected sessionPhase <session> -> <waiting for drivers> (Practice)",
]


def lap_lines(car_id: int, lap_ms: int, cut: bool) -> list[str]:
    minutes, rest = divmod(lap_ms, 60000)
    seconds, millis = divmod(rest, 1000)
    flags = ", hasCut" if cut else ""
    return [
        f"300000: CarID {car_id} : lap closed ({lap_ms})",
        f"300000: Lap carId {car_id}, driverId 0, lapTime {minutes}:{seconds}:{millis:03d}, timestampMS 300000.000000, flags: %d0, fuel 0.000000{flags}",
    ]


class TempDirTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.config_path = self.tmp / "acc_config.json"
        self.env = {"SERVER_INSTALL_DIR": str(self.tmp / "install")}
        self.cfg_dir = self.tmp / "install" / "server" / "cfg"

    def cfg(self, name: str) -> dict:
        return json.loads((self.cfg_dir / name).read_bytes().decode("utf-16"))


class CarCatalogTests(unittest.TestCase):
    def test_metadata_lists_cars_with_unique_ids_and_known_groups(self) -> None:
        cars = ADAPTER.metadata()["cars"]
        ids = [car["id"] for car in cars]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue({car["carGroup"] for car in cars} <= set(metadata.CAR_GROUP_IDS) - {"FreeForAll"})
        self.assertEqual({"id", "name", "carGroup", "dlc"}, set(cars[0]))
        self.assertIn(35, ids)


class ConfigFilesTests(TempDirTestCase):
    def form(self, **changes: object) -> dict:
        return {**ADAPTER.metadata()["defaults"], **changes}

    def test_apply_writes_five_utf16_le_files(self) -> None:
        result = ADAPTER.apply_config(self.form(serverName="Ñandú ✓"), self.config_path, self.env)
        self.assertTrue(result["ok"])
        for name in config_io.CFG_FILES:
            raw = (self.cfg_dir / name).read_bytes()
            self.assertEqual(raw[:2], b"{\x00", name)
            self.assertEqual(json.loads(raw.decode("utf-16-le")), self.cfg(name))
        self.assertEqual(self.cfg("settings.json")["serverName"], "Ñandú ✓")
        self.assertEqual(json.loads(self.config_path.read_text())["serverName"], "Ñandú ✓")

    def test_forced_values_win_over_the_form_and_ports_come_from_env(self) -> None:
        env = {**self.env, "SERVER_TCP_PORT": "9300", "SERVER_UDP_PORT": "9301", "SERVER_ADMIN_PASSWORD": "root"}
        ADAPTER.apply_config(
            self.form(ignorePrematureDisconnects=1, dumpLeaderboards=0, adminPassword="x", tcpPort=1),
            self.config_path,
            env,
        )
        settings, configuration = self.cfg("settings.json"), self.cfg("configuration.json")
        self.assertEqual(settings["ignorePrematureDisconnects"], 0)
        self.assertEqual(settings["dumpLeaderboards"], 1)
        self.assertEqual(settings["adminPassword"], "root")
        self.assertEqual((configuration["tcpPort"], configuration["udpPort"]), (9300, 9301))
        self.assertEqual((configuration["registerToLobby"], configuration["lanDiscovery"]), (1, 0))
        self.assertEqual(configuration["configVersion"], 1)
        self.assertNotIn("adminPassword", json.loads(self.config_path.read_text()))

    def test_ports_default_to_9231_and_admin_password_is_never_returned(self) -> None:
        ADAPTER.apply_config(self.form(), self.config_path, {**self.env, "SERVER_ADMIN_PASSWORD": "root"})
        self.assertEqual(
            (self.cfg("configuration.json")["tcpPort"], self.cfg("configuration.json")["udpPort"]), (9231, 9231)
        )
        self.assertNotIn("root", json.dumps(ADAPTER.read_config(self.config_path, self.env)))

    def test_bad_port_in_env_fails_without_touching_the_saved_form(self) -> None:
        with self.assertRaises(ValueError):
            ADAPTER.apply_config(self.form(), self.config_path, {**self.env, "SERVER_TCP_PORT": "abc"})
        self.assertFalse(self.config_path.exists())

    def test_regenerate_uses_saved_form_then_defaults_and_creates_results(self) -> None:
        config_io.regenerate(self.config_path, self.env)
        self.assertEqual(self.cfg("settings.json")["serverName"], ADAPTER.metadata()["defaults"]["serverName"])
        self.assertTrue((self.cfg_dir.parent / "results").is_dir())

        ADAPTER.apply_config(self.form(serverName="Saved"), self.config_path, self.env)
        (self.cfg_dir / "settings.json").write_bytes(config_io.encode_document({"ignorePrematureDisconnects": 1}))
        config_io.regenerate(self.config_path, self.env)
        self.assertEqual(self.cfg("settings.json")["serverName"], "Saved")
        self.assertEqual(self.cfg("settings.json")["ignorePrematureDisconnects"], 0)

    def test_invalid_saved_form_falls_back_to_defaults(self) -> None:
        self.config_path.write_text(json.dumps(self.form(track="atlantis")))
        config_io.regenerate(self.config_path, self.env)
        self.assertEqual(self.cfg("event.json")["track"], ADAPTER.metadata()["defaults"]["track"])
        info = ADAPTER.read_config(self.config_path, self.env)
        self.assertFalse(info["dashboard_available"])
        self.assertIn("invalid", info["source_warning"])

    def test_failed_apply_rolls_back_every_file(self) -> None:
        ADAPTER.apply_config(self.form(serverName="Before"), self.config_path, self.env)
        original = config_io.atomic_write_bytes

        def failing(path: Path, data: bytes) -> None:
            if path.name == "event.json":
                raise OSError("disk full")
            original(path, data)

        config_io.atomic_write_bytes = failing
        self.addCleanup(setattr, config_io, "atomic_write_bytes", original)
        with self.assertRaises(OSError):
            ADAPTER.apply_config(self.form(serverName="After"), self.config_path, self.env)
        self.assertEqual(self.cfg("settings.json")["serverName"], "Before")
        self.assertEqual(json.loads(self.config_path.read_text())["serverName"], "Before")

    def test_cli_writes_the_configuration(self) -> None:
        env = {**os.environ, **self.env, "CONFIG_PATH": str(self.config_path)}
        done = subprocess.run(
            ["python3", "-m", "games.acc.config_io"], cwd=ROOT, env=env, capture_output=True, text=True
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.cfg("settings.json")["dumpLeaderboards"], 1)


class FormValidationTests(unittest.TestCase):
    def validate(self, **changes: object) -> dict:
        return config_io.validate_form({**ADAPTER.metadata()["defaults"], **changes})

    def assertRejected(self, **changes: object) -> None:
        with self.assertRaises(ApiError) as caught:
            self.validate(**changes)
        self.assertEqual(caught.exception.status, 400)

    def test_defaults_are_valid_and_partial_forms_take_defaults(self) -> None:
        defaults = ADAPTER.metadata()["defaults"]
        self.assertEqual(config_io.validate_form(defaults), defaults)
        self.assertEqual(config_io.validate_form({"serverName": "Only name"})["track"], defaults["track"])

    def test_empty_password_means_open_server(self) -> None:
        self.assertEqual(self.validate(password="")["password"], "")
        self.assertEqual(self.validate(password=None)["password"], "")

    def test_numeric_ranges(self) -> None:
        for field, bad in (
            ("cloudLevel", 1.5),
            ("rain", -0.1),
            ("weatherRandomness", 8),
            ("maxCarSlots", 0),
            ("maxCarSlots", 30.5),
            ("ambientTemp", True),
            ("preRaceWaitingTimeSeconds", 10),
        ):
            with self.subTest(field=field, bad=bad):
                self.assertRejected(**{field: bad})
        self.assertEqual(self.validate(cloudLevel="0.5", weatherRandomness="7")["weatherRandomness"], 7)

    def test_choices_and_names(self) -> None:
        for field, bad in (("track", "atlantis"), ("carGroup", "gt3"), ("serverName", "  "), ("serverName", 5)):
            with self.subTest(field=field, bad=bad):
                self.assertRejected(**{field: bad})

    def test_sessions(self) -> None:
        session = {
            "hourOfDay": 10,
            "dayOfWeekend": 1,
            "timeMultiplier": 1,
            "sessionType": "P",
            "sessionDurationMinutes": 20,
        }
        self.assertRejected(sessions=[])
        self.assertRejected(sessions=[{**session, "sessionType": "R"}])
        self.assertRejected(sessions=[{**session, "hourOfDay": 24}])
        self.assertRejected(sessions=[{**session, "dayOfWeekend": 4}])
        self.assertRejected(sessions=[{**session, "sessionType": "X"}])
        self.assertRejected(sessions=[{k: v for k, v in session.items() if k != "sessionDurationMinutes"}])
        self.assertRejected(sessions=["P"])
        self.assertEqual(len(self.validate(sessions=[session, {**session, "sessionType": "R"}])["sessions"]), 2)

    def test_metadata_flags_dlc(self) -> None:
        meta = ADAPTER.metadata()
        tracks = {track["id"]: track["dlc"] for track in meta["tracks"]}
        self.assertEqual((tracks["spa"], tracks["suzuka"]), (False, True))
        self.assertEqual({group["id"]: group["dlc"] for group in meta["carGroups"]}["GT3"], False)
        self.assertEqual([item["value"] for item in meta["enums"]["sessionType"]], ["P", "Q", "R"])


class LiveTests(unittest.TestCase):
    def setUp(self) -> None:
        live.reset()
        self.addCleanup(live.reset)

    def test_tracks_players_spectators_and_drivers_without_steam_id(self) -> None:
        for line in LIVE_LINES[:2]:
            live.consume_line(line)
        self.assertEqual(live.snapshot(), {"players": 1, "drivers": [], "session": None, "phase": None})
        for line in LIVE_LINES[2:]:
            live.consume_line(line.encode())
        snapshot = live.snapshot()
        self.assertEqual(snapshot["players"], 1)
        self.assertEqual(
            snapshot["drivers"],
            [
                {
                    "car_id": 1001,
                    "name": "Jose PS",
                    "car": 35,
                    "number": 93,
                    "laps": 0,
                    "last_lap_ms": None,
                    "best_lap_ms": None,
                }
            ],
        )
        self.assertNotIn("S76561190000000002", json.dumps(snapshot))

    def test_leaving_clears_the_driver_and_players(self) -> None:
        for line in LIVE_LINES:
            live.consume_line(line)
        for line in LEAVE_LINES[:3]:
            live.consume_line(line)
        self.assertEqual(live.snapshot(), {"players": 0, "drivers": [], "session": None, "phase": None})

    def test_unknown_lines_and_stale_generations_are_ignored(self) -> None:
        live.consume_line("1: Server was running late for 3 step(s), not enough CPU power")
        stale = live.reset() - 1
        live.consume_line(LIVE_LINES[1], stale)
        self.assertEqual(live.snapshot(), {"players": 0, "drivers": [], "session": None, "phase": None})

    def session_state(self) -> tuple[str | None, str | None]:
        snapshot = live.snapshot()
        return snapshot["session"], snapshot["phase"]

    def test_session_and_phase_follow_the_last_log_line(self) -> None:
        for line in SESSION_LINES[:2]:
            live.consume_line(line)
        self.assertEqual(self.session_state(), ("qualifying", "waiting for drivers"))
        for line in SESSION_LINES[2:4]:
            live.consume_line(line)
        self.assertEqual(self.session_state(), ("practice", "session"))
        live.consume_line(SESSION_LINES[4])
        self.assertEqual(self.session_state(), ("practice", None))
        live.consume_line(SESSION_LINES[5])
        self.assertEqual(self.session_state(), ("practice", "waiting for drivers"))

    def test_reset_clears_session_and_phase(self) -> None:
        for line in SESSION_LINES:
            live.consume_line(line)
        live.reset()
        self.assertEqual(self.session_state(), (None, None))

    def test_unknown_session_names_and_partial_phase_lines_are_ignored(self) -> None:
        for line in SESSION_LINES[:2]:
            live.consume_line(line)
        for line in (
            "1: Session changed: Race -> Lobby 0",
            "1: Detected sessionPhase <a> -> <b> (Warmup)",
            "1: Detected sessionPhase <a> -> <b>",
            "1: Detected sessionPhase <a> -> <> (Race)",
        ):
            live.consume_line(line)
        self.assertEqual(self.session_state(), ("qualifying", "waiting for drivers"))


class LapTimeTests(unittest.TestCase):
    def setUp(self) -> None:
        live.reset()
        self.addCleanup(live.reset)
        self.feed(LIVE_LINES[2:])

    def feed(self, lines: list[str]) -> None:
        for line in lines:
            live.consume_line(line)

    def laps(self, car_id: int = 1001) -> tuple[int, int | None, int | None]:
        driver = next(driver for driver in live.snapshot()["drivers"] if driver["car_id"] == car_id)
        return driver["laps"], driver["last_lap_ms"], driver["best_lap_ms"]

    def test_closed_lap_with_its_line_is_valid(self) -> None:
        self.feed(lap_lines(1001, 95315, cut=False))
        self.assertEqual(self.laps(), (1, 95315, 95315))

    def test_closed_lap_without_its_line_still_counts_as_valid(self) -> None:
        self.feed(["282361: CarID 1001 : lap closed (95315)"])
        self.assertEqual(self.laps(), (1, 95315, 95315))

    def test_cut_lap_counts_and_is_last_but_never_best(self) -> None:
        self.feed(lap_lines(1001, 95315, cut=True))
        self.assertEqual(self.laps(), (1, 95315, None))
        self.feed(lap_lines(1001, 100000, cut=False))
        self.assertEqual(self.laps(), (2, 100000, 100000))

    def test_production_sample_ignores_partial_line_and_reads_the_cut_lap(self) -> None:
        self.feed(LAP_SAMPLE)
        self.assertEqual(self.laps(), (1, 95315, None))

    def test_partial_line_never_closes_or_cuts_a_lap(self) -> None:
        self.feed([LAP_SAMPLE[1]])
        self.assertEqual(self.laps(), (0, None, None))
        self.feed(["282361: CarID 1001 : lap closed (95315)", LAP_SAMPLE[2]])
        self.assertEqual(self.laps(), (1, 95315, 95315))

    def test_lap_line_pairs_with_the_closed_lap_of_its_own_car(self) -> None:
        self.feed([CAR_1002_LINE])
        self.feed(lap_lines(1001, 95315, cut=False))
        self.feed(lap_lines(1002, 90000, cut=True))
        self.assertEqual(self.laps(1002), (1, 90000, None))
        self.assertEqual(self.laps(1001), (1, 95315, 95315))

    def test_malformed_and_unpaired_lines_are_ignored(self) -> None:
        self.feed(
            [
                "282361: CarID 1001 : lap closed (abc)",
                "282361: CarID x : lap closed (95315)",
                "282361: Lap carId 1001, driverId 0, lapTime 1:xx:315, timestampMS 282283.000000, flags: %d1",
                "282361: Lap carId 1001, driverId 0, lapTime 1:35:315, timestampMS 282283.000000, flags: %d1, hasCut",
                "282361: lap closed (95315)",
            ]
        )
        self.assertEqual(self.laps(), (0, None, None))

    def test_leaving_or_reconnecting_drops_the_laps(self) -> None:
        self.feed(lap_lines(1001, 95315, cut=False))
        self.feed(["1301551: car 1001 has no driving connection anymore, will remove it"])
        self.feed(LIVE_LINES[2:])
        self.assertEqual(self.laps(), (0, None, None))


class ResultsTests(TempDirTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.results_dir = self.tmp / "results"
        self.results_dir.mkdir()
        self.state = self.tmp / "seen.json"
        self.document = json.loads(RESULT_SAMPLE.read_text())

    def collect(self) -> list[str]:
        return results.collect(self.results_dir, self.state)

    def test_line_format_is_prefix_name_and_compact_json(self) -> None:
        (self.results_dir / "250101_120000_R.json").write_bytes(RESULT_SAMPLE.read_text().encode("utf-16"))
        (line,) = self.collect()
        prefix, name, payload = line.split(" ", 2)
        self.assertEqual((prefix, name), ("ACC_RESULT", "250101_120000_R.json"))
        self.assertNotIn("\n", line)
        self.assertEqual(json.loads(payload), self.document)
        self.assertNotIn(": ", payload)

    def test_decodes_utf16_with_and_without_bom_and_utf8(self) -> None:
        text = RESULT_SAMPLE.read_text()
        (self.results_dir / "a.json").write_bytes(text.encode("utf-16-le"))
        (self.results_dir / "b.json").write_bytes(text.encode("utf-16"))
        (self.results_dir / "c.json").write_bytes(text.encode("utf-8"))
        (self.results_dir / "d.json").write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
        lines = self.collect()
        self.assertEqual(len(lines), 4)
        self.assertEqual(
            {line.split(" ", 2)[2] for line in lines}, {results.result_line("x", self.document).split(" ", 2)[2]}
        )

    def test_each_file_is_returned_once_even_after_a_restart(self) -> None:
        (self.results_dir / "one.json").write_text(RESULT_SAMPLE.read_text())
        self.assertEqual(len(self.collect()), 1)
        self.assertEqual(self.collect(), [])
        (self.results_dir / "two.json").write_text(RESULT_SAMPLE.read_text())
        self.assertEqual([line.split(" ")[1] for line in self.collect()], ["two.json"])

    def test_broken_file_is_retried_and_never_raises(self) -> None:
        broken = self.results_dir / "broken.json"
        broken.write_bytes(RESULT_SAMPLE.read_text().encode("utf-16-le")[:101])
        (self.results_dir / "empty.json").write_bytes(b"")
        self.assertEqual(self.collect(), [])
        broken.write_bytes(RESULT_SAMPLE.read_text().encode("utf-16-le"))
        self.assertEqual([line.split(" ")[1] for line in self.collect()], ["broken.json"])

    def test_missing_results_dir_and_corrupt_state_are_tolerated(self) -> None:
        self.assertEqual(results.collect(self.tmp / "nope", self.state), [])
        self.state.write_text("not json")
        (self.results_dir / "one.json").write_text(RESULT_SAMPLE.read_text())
        self.assertEqual(len(self.collect()), 1)


if __name__ == "__main__":
    unittest.main()
