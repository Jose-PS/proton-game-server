# HTTP API

The agent listens on `API_PORT` (default `8090`) and speaks JSON. There is no web interface.

Examples use `$API` for the base URL (`http://localhost:8090`) and `$API_TOKEN` for the token.

```bash
curl -H "Authorization: Bearer $API_TOKEN" "$API/api/server/status"
```

## Authentication

Every request, on every route, needs `Authorization: Bearer <API_TOKEN>`. `API_TOKEN` is mandatory, at least 32 characters, and the agent does not start without it.

A missing or wrong token answers `401` with the header `WWW-Authenticate: Bearer` and:

```json
{ "error": "authentication required" }
```

The comparison is constant-time. The API has no TLS: put it behind a reverse proxy or a private network.

## Conventions

- Responses are `application/json; charset=utf-8`.
- Failures are `{"error": "<message>"}` with the HTTP status that applies: `400` invalid input, `404` unknown route or resource, `409` conflict, `500` unexpected failure.
- Unknown routes answer `404` with `{"error": "not found"}`.
- `POST` routes that take JSON answer `400` with `{"error": "invalid JSON body"}` when the body is not valid JSON.
- Server control endpoints report their own failures with `"ok": false` and an `error` message, usually with status `200`.
- Mods endpoints (`/api/mods*`) answer `404` with `{"error": "mods not supported for this game"}` when the active game has no mods.
- Response fields of the game-specific endpoints (`metadata`, `config`, `apply`, `live`, mods) are described for `GAME=evo`; [AC Competizione](#ac-competizione-gameacc) lists what differs.

## Server

### `GET /api/server/status`

Process state of the game server.

```json
{ "running": true, "state": "running", "pid": 123, "last_exit_code": null }
```

`state` is `running` or `stopped`. `pid` is `null` when stopped. `last_exit_code` is the exit code of the last run, or `null`.

### `GET /api/server/live`

Live snapshot built from the server output. When the server is stopped it is `{"running": false, "players": 0, "drivers": [], "session": null, "phase": null}`.

```json
{
  "running": true,
  "players": 2,
  "drivers": [
    {
      "car_id": "…",
      "name": "Driver",
      "car": "…",
      "number": 7,
      "laps": 3,
      "last_lap_ms": 123456,
      "best_lap_ms": 121000
    }
  ]
}
```

Drivers are sorted by best lap (drivers without one last), then by name. Lap times are in milliseconds, `null` until set.

### `GET /api/server/logs`

Query: `tail` (integer, default `200`): number of last lines.

```json
{ "ok": true, "lines": "line 1\nline 2" }
```

With no log yet: `{"ok": true, "lines": "", "message": "no server log yet — start the server"}`. If the file cannot be read: `{"ok": false, "error": "…", "lines": ""}`.

### `GET /api/server/events`

Server output lines stored in SQLite, for incremental polling.

Query:

| Parameter | Default | Description                                       |
| --------- | ------- | ------------------------------------------------- |
| `after`   | `0`     | Return events with `id` greater than this value.  |
| `limit`   | `1000`  | Maximum events to return, between `1` and `5000`. |

```json
{ "events": [{ "id": 11, "line": "…" }], "first_id": 11, "last_id": 11 }
```

`first_id` and `last_id` are `null` when `events` is empty. Errors: `400` with `{"error": "after and limit must be integers"}` or `{"error": "after or limit out of range"}`.

### `POST /api/server/start`

No body. Starts the game server.

- Started: `{"ok": true, "running": true, "pid": 123}`
- Already running: `{"ok": true, "running": true, "message": "server already running"}`
- Failure: `{"ok": false, "error": "…"}`

### `POST /api/server/stop`

No body. Stops the game server and its process group.

- Stopped: `{"ok": true, "running": false}`
- Not running: `{"ok": true, "running": false, "message": "server not running"}`

### `POST /api/server/restart`

No body. Stops the server, waits a moment and starts it again. The response is the one of `start`.

## Configuration

### `GET /api/metadata`

Static data the clients need to build a configuration form. For `evo`:

```json
{
  "cars": [],
  "pi_min": 0.0,
  "pi_max": 100.0,
  "tracks": { "practice": [], "race_weekend": [] },
  "enums": {},
  "categories": [],
  "defaults": {}
}
```

### `GET /api/config`

Effective configuration the server runs with.

```json
{
  "config_path": "/data/server_launcher.json",
  "form": {},
  "config_source": "env",
  "environment_available": true,
  "dashboard_available": false,
  "source_switch_available": false,
  "source_warning": ""
}
```

- `form`: game-specific settings, in the same shape `apply` accepts.
- `config_source`: `env` (environment variables win) or `dashboard` (the saved config file wins).
- `dashboard_available`: a valid saved config file exists. `environment_available`: configuration variables are set.
- `source_warning`: explanation when the requested source cannot be honoured, empty otherwise.

### `POST /api/server/apply`

Validates and saves the configuration, makes the saved file the active source, and restarts the server if it is running.

Body: `{"form": {…}}`, or the form object directly.

```json
{
  "warnings": [],
  "report": {},
  "env_conflicts": [],
  "ok": true,
  "state_path": "/data/…",
  "config_source": "dashboard",
  "environment_available": true,
  "dashboard_available": true,
  "source_switch_available": true,
  "source_warning": "",
  "path": "/data/server_launcher.json",
  "restarted": true,
  "server": { "ok": true, "running": true, "pid": 123 }
}
```

- `warnings`: non-fatal problems found while validating.
- `env_conflicts`: names of environment variables whose value differs from the saved form.
- `restarted` is `false` when the server was stopped; `server` is only present when it restarted.
- If the restart fails: `ok` is `false` and `error` holds the reason.
- Invalid form: `400` with `{"error": "…"}`.

## Mods

Only for games with mods (`evo`: `.kspkg` car packages). Installing and deleting needs the game server to be stopped (`409` otherwise). File names must be plain `.kspkg` names.

### `GET /api/mods`

```json
{
  "mods_dir": "/data/mods",
  "mods": [
    {
      "filename": "car.kspkg",
      "size": 1048576,
      "cars": [
        {
          "display_name": "…",
          "runtime_name": "…",
          "variants": [{ "preset_id": "…", "display_name": "…" }]
        }
      ],
      "preset_ids": ["…"],
      "official_preset_ids": [],
      "variant_count": 1,
      "status": "…",
      "error": null
    }
  ],
  "total_size": 1048576,
  "running": false
}
```

`status` is `ready` for a usable package and `conflict` when its preset IDs clash with another package; `error` carries the reason for invalid packages. The top-level `running` tells whether the game server is running.

### Chunked upload (resumable)

Three steps. Each one answers with the session object described below.

Step 1, `POST /api/mods/upload/start`, JSON body `{"filename": "car.kspkg", "size": 1048576, "last_modified": 1700000000000}`. Starting again with the same name, size and `last_modified` resumes the existing session.

Step 2, `POST /api/mods/upload/chunk?upload_id=<id>&offset=<bytes>`, raw bytes as body, `Content-Length` of at most 8 MiB. `offset` must equal the bytes the server already has, otherwise `409` with `upload offset mismatch; server has N bytes`. When the last chunk arrives the package is validated and installed; the response then also carries the inventory, `"complete": true`, `"installed": "car.kspkg"` and `"deselected": []`.

Step 3, `GET /api/mods/upload/status?upload_id=<id>`, returns the session object so a client can learn the offset to resume from. Unknown or expired id: `404`.

Session object:

```json
{
  "upload_id": "…",
  "filename": "car.kspkg",
  "offset": 0,
  "total_size": 1048576,
  "chunk_size": 8388608,
  "expires_at": "2026-01-01T00:00:00Z",
  "complete": false
}
```

`chunk_size` is the maximum chunk size in bytes. A session expires 24 hours after its last activity (`404`, `upload session expired`). Starting an upload whose file is already complete returns the final result of that upload.

### `POST /api/mods/upload`

Single-request upload. Query: `filename`. Body: the raw file, with `Content-Length`. Response: the `GET /api/mods` object plus `"installed": "<filename>"` and `"deselected": []`.

Errors: `411` missing `Content-Length`, `409` file already installed or server running, `507` not enough free storage, `400` invalid name or package.

### `POST /api/mods/delete`

JSON `{"name": "car.kspkg"}` (`filename` is also accepted). Removes the file and its cars from the active car selection. Response: the `GET /api/mods` object plus `"deleted": "<name>"` and `"deselected": []` (the preset IDs removed from the selection).

Errors: `404` mod not found, `409` server running.

## AC Competizione (`GAME=acc`)

Same routes and authentication. `status`, `logs`, `start`, `stop` and `restart` behave as above; the mods routes answer `404`. Only the game-specific payloads differ.

### `GET /api/metadata`

```json
{
  "tracks": [{ "id": "spa", "name": "Spa-Francorchamps", "dlc": false, "pit_boxes": 82, "max_slots": 82 }],
  "carGroups": [{ "id": "GT3", "name": "GT3", "dlc": false }],
  "cars": [{ "id": 35, "name": "McLaren 720S GT3 Evo 2023", "carGroup": "GT3", "dlc": true }],
  "enums": { "sessionType": [{ "value": "P", "label": "Practice", "code": 0 }] },
  "limits": { "cloudLevel": { "min": 0.0, "max": 1.0 } },
  "defaults": {}
}
```

- `tracks[].id` is the value of the `track` field. `dlc` marks content that needs a paid DLC. `pit_boxes` and `max_slots` are the unique pit boxes and the private server slots from the ACC Server Admin Handbook.
- `carGroups[].id` is the value of `carGroup`: `GT3`, `GT4`, `GT2`, `GTC`, `TCX` or `FreeForAll`.
- `cars[].id` is the `carModel` integer that appears in the results and the server log; `carGroup` is one of `GT3`, `GT4`, `GT2`, `GTC` or `TCX`, and `dlc` marks cars that need a paid DLC.
- `enums.sessionType`: `P` practice, `Q` qualifying, `R` race (`code` is the number the game uses in result files).
- `limits`: the ranges `apply` enforces. `defaults`: a valid form.

### `GET /api/config`

Same envelope as above with `config_source` always `dashboard`, `environment_available` and `source_switch_available` always `false`, and `config_path` `/data/acc_config.json`. `dashboard_available` is `false` (and `form` holds the defaults) until a form has been applied; if the saved file is invalid, `source_warning` says so.

The form (`apply` accepts the same object; missing keys take the defaults):

```json
{
  "serverName": "ACC Server",
  "password": "",
  "track": "spa",
  "carGroup": "GT3",
  "maxCarSlots": 30,
  "ambientTemp": 22,
  "cloudLevel": 0.1,
  "rain": 0.0,
  "weatherRandomness": 1,
  "preRaceWaitingTimeSeconds": 80,
  "sessionOverTimeSeconds": 180,
  "sessions": [
    { "hourOfDay": 10, "dayOfWeekend": 1, "timeMultiplier": 1, "sessionType": "P", "sessionDurationMinutes": 20 }
  ]
}
```

An empty `password` means an open server. `cloudLevel` and `rain` go from `0.0` to `1.0`, `weatherRandomness` from `0` to `7`, `hourOfDay` from `0` to `23`, `dayOfWeekend` from `1` (Friday) to `3` (Sunday) and `timeMultiplier` from `0` to `24`. `sessions` has 1 to 10 items and at least one must be `P` or `Q`. The admin password is never part of the form: it comes only from `SERVER_ADMIN_PASSWORD`.

### `POST /api/server/apply`

Validates the form, saves it to `/data/acc_config.json`, writes the five `cfg/*.json` files of accServer and restarts the server if it is running. The files are UTF-16 LE, as accServer requires. The server also rewrites them from the saved form at every start.

```json
{
  "ok": true,
  "path": "/data/acc_config.json",
  "cfg_dir": "/data/server/server/cfg",
  "warnings": [],
  "config_source": "dashboard",
  "environment_available": false,
  "dashboard_available": true,
  "source_switch_available": false,
  "source_warning": "",
  "restarted": true,
  "server": { "ok": true, "running": true, "pid": 123 }
}
```

Invalid form: `400` with `{"error": "…"}`. These settings are always enforced, whatever the form says: `ignorePrematureDisconnects` `0` (otherwise accServer detects Wine and exits), `dumpLeaderboards` `1`, `registerToLobby` `1`, `lanDiscovery` `0`, both ports from `SERVER_TCP_PORT` and `SERVER_UDP_PORT` (default `9231`), `maxConnections` equal to `maxCarSlots + 10`. `eventRules.json` and `assistRules.json` are written with fixed defaults.

### `GET /api/server/live`

Built from the server output. `players` counts live connections, spectators included. `drivers` lists the cars on the server with `laps`, `last_lap_ms` and `best_lap_ms` taken from the `CarID <id> : lap closed (<ms>)` line that accServer prints, matched to its `Lap carId …` line (the one with `lapTime m:ss:mmm`). A lap whose line ends in `hasCut` counts in `laps` and `last_lap_ms` but never in `best_lap_ms`. A closed lap without its line counts as valid. Partial `Lap` lines (no real time) are ignored. Steam IDs are never stored.

```json
{
  "running": true,
  "players": 1,
  "drivers": [
    { "car_id": 1001, "name": "Driver", "car": 35, "number": 93, "laps": 0, "last_lap_ms": null, "best_lap_ms": null }
  ],
  "session": "qualifying",
  "phase": "waiting for drivers"
}
```

`car_id` is the server's `carId`, `car` its `carModel` (see the handbook's car model list) and drivers are sorted by `car_id`. `session` is `practice`, `qualifying` or `race`, taken from the last `Session changed: <X> -> <Y>` or `Detected sessionPhase … (<Tipo>)` line; `phase` is the text of the `<…>` after the arrow in the last `Detected sessionPhase` line (`waiting for drivers`, `pre session`, `session`…) and is `null` right after a session change until the next phase line. Both are `null` until accServer reports a session, and after the server stops.

### `GET /api/server/events`

Besides the server output lines, every 15 seconds the agent reads `results/` (next to `accServer.exe`) and adds one line per new `*.json` result file, with the file name and the whole document as compact JSON:

```
ACC_RESULT 250101_120000_R.json {"sessionType":"R","trackName":"silverstone","sessionResult":{…},"laps":[…],"penalties":[…]}
```

The document is the one in the handbook's "Session results" section (leaderboard, all laps, penalties), unchanged, so it includes the `playerId` Steam IDs of the drivers. Each file is added once: the processed names are kept in `/data/acc_results_seen.json` (`ACC_RESULTS_STATE`) and the store also drops identical lines. A file that cannot be parsed yet (still being written) is retried on the next pass.
