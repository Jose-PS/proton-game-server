"""ACC form validation and the five UTF-16 LE ``cfg/*.json`` files accServer.exe reads at startup."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Mapping
from pathlib import Path

from agent.adapter import ApiError
from agent.config_store import atomic_write_bytes, atomic_write_json, rollback_on_error, write_lock

from . import metadata

DEFAULT_CONFIG_PATH = Path("/data/acc_config.json")
DEFAULT_INSTALL_DIR = "/data/server"
DEFAULT_PORT = 9231
CFG_FILES = ("configuration.json", "settings.json", "event.json", "eventRules.json", "assistRules.json")
MAX_CONNECTIONS_SPECTATOR_MARGIN = 10


def _integer(value: object, label: str, low: int, high: int) -> int:
    if isinstance(value, bool):
        raise ApiError(f"{label} must be an integer")
    try:
        number = float(value) if isinstance(value, str | int | float) else None
    except ValueError:
        number = None
    if number is None or not number.is_integer():
        raise ApiError(f"{label} must be an integer")
    if not low <= number <= high:
        raise ApiError(f"{label} must be between {low} and {high}")
    return int(number)


def _number(value: object, label: str, low: float, high: float) -> float:
    if isinstance(value, bool):
        raise ApiError(f"{label} must be a number")
    try:
        number = float(value) if isinstance(value, str | int | float) else None
    except ValueError:
        number = None
    if number is None or number != number:
        raise ApiError(f"{label} must be a number")
    if not low <= number <= high:
        raise ApiError(f"{label} must be between {low} and {high}")
    return number


def _choice(value: object, label: str, options: tuple[str, ...]) -> str:
    if not isinstance(value, str) or value not in options:
        raise ApiError(f"{label} must be one of: {', '.join(options)}")
    return value


def _text(value: object, label: str, max_length: int, *, required: bool) -> str:
    if value is None and not required:
        return ""
    if not isinstance(value, str):
        raise ApiError(f"{label} must be a string")
    value = value.strip()
    if required and not value:
        raise ApiError(f"{label} is required")
    if len(value) > max_length:
        raise ApiError(f"{label} must be at most {max_length} characters")
    return value


def _session(value: object, index: int) -> dict:
    label = f"sessions[{index}]"
    if not isinstance(value, Mapping):
        raise ApiError(f"{label} must be an object")
    limits = metadata.LIMITS
    return {
        "hourOfDay": _integer(value.get("hourOfDay"), f"{label}.hourOfDay", *limits["hourOfDay"]),
        "dayOfWeekend": _integer(value.get("dayOfWeekend"), f"{label}.dayOfWeekend", *limits["dayOfWeekend"]),
        "timeMultiplier": _integer(value.get("timeMultiplier"), f"{label}.timeMultiplier", *limits["timeMultiplier"]),
        "sessionType": _choice(value.get("sessionType"), f"{label}.sessionType", metadata.SESSION_TYPE_IDS),
        "sessionDurationMinutes": _integer(
            value.get("sessionDurationMinutes"), f"{label}.sessionDurationMinutes", *limits["sessionDurationMinutes"]
        ),
    }


def validate_form(form: object) -> dict:
    """Return the cleaned form (missing keys take the defaults) or raise ``ApiError`` with status 400."""
    if not isinstance(form, Mapping):
        raise ApiError("form must be an object")
    defaults = metadata.load_defaults()["form"]
    merged = {key: form.get(key, default) if key != "password" else form.get(key) for key, default in defaults.items()}
    limits = metadata.LIMITS
    sessions = merged["sessions"]
    if not isinstance(sessions, list) or not limits["sessions"][0] <= len(sessions) <= limits["sessions"][1]:
        raise ApiError(f"sessions must be a list of {limits['sessions'][0]} to {limits['sessions'][1]} items")
    clean_sessions = [_session(session, index) for index, session in enumerate(sessions)]
    if all(session["sessionType"] == "R" for session in clean_sessions):
        raise ApiError("sessions must include at least one practice or qualifying session")
    return {
        "serverName": _text(merged["serverName"], "serverName", 100, required=True),
        "password": _text(merged["password"], "password", 64, required=False),
        "track": _choice(merged["track"], "track", metadata.TRACK_IDS),
        "carGroup": _choice(merged["carGroup"], "carGroup", metadata.CAR_GROUP_IDS),
        "maxCarSlots": _integer(merged["maxCarSlots"], "maxCarSlots", *limits["maxCarSlots"]),
        "ambientTemp": _integer(merged["ambientTemp"], "ambientTemp", *limits["ambientTemp"]),
        "cloudLevel": _number(merged["cloudLevel"], "cloudLevel", *limits["cloudLevel"]),
        "rain": _number(merged["rain"], "rain", *limits["rain"]),
        "weatherRandomness": _integer(merged["weatherRandomness"], "weatherRandomness", *limits["weatherRandomness"]),
        "preRaceWaitingTimeSeconds": _integer(
            merged["preRaceWaitingTimeSeconds"], "preRaceWaitingTimeSeconds", *limits["preRaceWaitingTimeSeconds"]
        ),
        "sessionOverTimeSeconds": _integer(
            merged["sessionOverTimeSeconds"], "sessionOverTimeSeconds", *limits["sessionOverTimeSeconds"]
        ),
        "sessions": clean_sessions,
    }


def server_dir(env: Mapping[str, str]) -> Path:
    """Directory holding accServer.exe, ``cfg/`` and ``results/`` inside the Steam install."""
    return Path(env.get("SERVER_INSTALL_DIR") or DEFAULT_INSTALL_DIR) / "server"


def _port(env: Mapping[str, str], key: str) -> int:
    raw = (env.get(key) or "").strip()
    if not raw:
        return DEFAULT_PORT
    try:
        port = int(raw)
    except ValueError:
        port = 0
    if not 1 <= port <= 65535:
        raise ValueError(f"{key} must be a port between 1 and 65535, got '{raw}'")
    return port


def build_documents(form: dict, env: Mapping[str, str]) -> dict[str, dict]:
    """Map each cfg file name to its document; the forced values always win over the form."""
    defaults = metadata.load_defaults()
    return {
        "configuration.json": {
            "udpPort": _port(env, "SERVER_UDP_PORT"),
            "tcpPort": _port(env, "SERVER_TCP_PORT"),
            "maxConnections": form["maxCarSlots"] + MAX_CONNECTIONS_SPECTATOR_MARGIN,
            "lanDiscovery": 0,
            "registerToLobby": 1,
            "configVersion": 1,
        },
        "settings.json": {
            "serverName": form["serverName"],
            "adminPassword": env.get("SERVER_ADMIN_PASSWORD", ""),
            "carGroup": form["carGroup"],
            "trackMedalsRequirement": 0,
            "safetyRatingRequirement": 0,
            "racecraftRatingRequirement": 0,
            "password": form["password"],
            "spectatorPassword": "",
            "maxCarSlots": form["maxCarSlots"],
            "dumpLeaderboards": 1,
            "ignorePrematureDisconnects": 0,
            "configVersion": 1,
        },
        "event.json": {
            "track": form["track"],
            "preRaceWaitingTimeSeconds": form["preRaceWaitingTimeSeconds"],
            "sessionOverTimeSeconds": form["sessionOverTimeSeconds"],
            "ambientTemp": form["ambientTemp"],
            "cloudLevel": form["cloudLevel"],
            "rain": form["rain"],
            "weatherRandomness": form["weatherRandomness"],
            "sessions": form["sessions"],
            "configVersion": 1,
        },
        "eventRules.json": defaults["eventRules"],
        "assistRules.json": defaults["assistRules"],
    }


def encode_document(document: dict) -> bytes:
    return json.dumps(document, indent=2, ensure_ascii=False).encode("utf-16-le")


def _write_documents(cfg_dir: Path, documents: dict[str, dict]) -> None:
    for name, document in documents.items():
        atomic_write_bytes(cfg_dir / name, encode_document(document))


def saved_form(config_path: Path) -> dict | None:
    """The validated form stored by ``apply``, or ``None`` when missing or invalid."""
    try:
        return validate_form(json.loads(config_path.read_text(encoding="utf-8")))
    except (OSError, ValueError, ApiError):
        return None


def config_source_info(config_path: Path) -> dict:
    available = saved_form(config_path) is not None
    warning = "" if available or not config_path.exists() else "Saved configuration is invalid; defaults are active."
    return {
        "config_source": "dashboard",
        "environment_available": False,
        "dashboard_available": available,
        "source_switch_available": False,
        "source_warning": warning,
    }


def read_config(config_path: Path, env: Mapping[str, str]) -> dict:
    form = saved_form(config_path) or metadata.load_defaults()["form"]
    return {"form": form, **config_source_info(config_path)}


def apply(form: dict, config_path: Path, env: Mapping[str, str]) -> dict:
    clean = validate_form(form)
    documents = build_documents(clean, env)
    cfg_dir = server_dir(env) / "cfg"
    targets = [config_path, *(cfg_dir / name for name in CFG_FILES)]
    with write_lock, rollback_on_error(*targets):
        atomic_write_json(config_path, clean)
        _write_documents(cfg_dir, documents)
    info = config_source_info(config_path)
    return {"ok": True, "path": str(config_path), "cfg_dir": str(cfg_dir), "warnings": [], **info}


def regenerate(config_path: Path, env: Mapping[str, str]) -> Path:
    """Rewrite the cfg files from the saved form (or the defaults) and make sure ``results/`` exists."""
    form = saved_form(config_path)
    if form is None:
        if config_path.exists():
            print(f"WARNING: {config_path} is invalid; using the default ACC configuration.", file=sys.stderr)
        form = metadata.load_defaults()["form"]
    documents = build_documents(validate_form(form), env)
    base = server_dir(env)
    with write_lock:
        _write_documents(base / "cfg", documents)
        (base / "results").mkdir(parents=True, exist_ok=True)
    return base / "cfg"


def main() -> int:
    config_path = Path(os.environ.get("CONFIG_PATH") or DEFAULT_CONFIG_PATH)
    try:
        cfg_dir = regenerate(config_path, os.environ)
    except (OSError, ValueError, ApiError) as exc:
        print(f"ERROR: cannot write the ACC configuration: {exc}", file=sys.stderr)
        return 1
    print(f"ACC configuration written to {cfg_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
