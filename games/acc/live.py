"""Thread-safe live state reconstructed from accServer.exe output.

Laps come from the ``lap closed`` lines; finished sessions are exposed through ``results``.
Unknown lines are ignored and Steam IDs are never stored.
"""

from __future__ import annotations

import re
import threading
from collections import deque

_REQUEST = re.compile(r"New connection request: id \d+ (.+?) S\d{10,20} on car model (\d+)")
_CAR = re.compile(r"Creating new car connection: carId (\d+), carModel (\d+), raceNumber #(\d+)")
_CAR_GONE = re.compile(r"car (\d+) has no driving connection anymore")
_ONLINE = re.compile(r"(\d+) client\(s\) online")
_ALIVE = re.compile(r"Alive connections: (\d+)")
_SPECTATOR = re.compile(r"connectionId \d+ enters as spectator")
_RESET = re.compile(r"No drivers around, resetting session")
_LAP_CLOSED = re.compile(r"CarID (\d+) : lap closed \((\d+)\)")
_LAP = re.compile(r"Lap +carId (\d+), driverId \d+, lapTime (\d+):(\d{1,2}):(\d{3}),")
_SESSION_CHANGED = re.compile(r"Session changed: (\w+) -> (\w+) \d+")
_PHASE = re.compile(r"Detected sessionPhase <[^>]*> -> <([^>]+)> \((\w+)\)")
_SESSIONS = {"Practice": "practice", "Qualifying": "qualifying", "Race": "race"}

_lock = threading.Lock()
_drivers: dict[int, dict] = {}
_lap_times: dict[int, list[tuple[int, bool]]] = {}
_open_lap: dict[int, int] = {}
_pending: deque[tuple[str, int]] = deque(maxlen=64)
_players = 0
_generation = 0
_session: str | None = None
_phase: str | None = None


def _clear_drivers() -> None:
    _drivers.clear()
    _lap_times.clear()
    _open_lap.clear()


def _forget_car(car_id: int) -> None:
    _drivers.pop(car_id, None)
    _lap_times.pop(car_id, None)
    _open_lap.pop(car_id, None)


def _set_players(count: int) -> None:
    global _players
    _players = count
    if count == 0:
        _clear_drivers()
        _pending.clear()


def _claim_name(car_model: int) -> str:
    for index, (name, model) in enumerate(_pending):
        if model == car_model:
            del _pending[index]
            return name
    return ""


def _lap_ms(minutes: str, seconds: str, millis: str) -> int:
    return (int(minutes) * 60 + int(seconds)) * 1000 + int(millis)


def _update_session(raw_session: str, phase: str | None) -> None:
    global _session, _phase
    session = _SESSIONS.get(raw_session)
    if session is None:
        return
    _session, _phase = session, phase


def _refresh_laps(car_id: int) -> None:
    times = _lap_times.get(car_id, [])
    valid = [lap_ms for lap_ms, cut in times if not cut]
    _drivers[car_id]["laps"] = len(times)
    _drivers[car_id]["last_lap_ms"] = times[-1][0] if times else None
    _drivers[car_id]["best_lap_ms"] = min(valid) if valid else None


def consume_line(line: bytes | str, generation: int | None = None) -> None:
    """Consume one complete server-output line without retaining personal IDs."""
    if isinstance(line, bytes):
        line = line.decode("utf-8", errors="replace")
    if not isinstance(line, str):
        return

    global _players
    with _lock:
        if generation is not None and generation != _generation:
            return
        if (hit := _REQUEST.search(line)) is not None:
            _pending.append((hit.group(1).strip(), int(hit.group(2))))
            _players = max(_players, 1)
        elif (hit := _CAR.search(line)) is not None:
            car_id, car_model = int(hit.group(1)), int(hit.group(2))
            _forget_car(car_id)
            _drivers[car_id] = {
                "car_id": car_id,
                "name": _claim_name(car_model),
                "car": car_model,
                "number": int(hit.group(3)),
                "laps": 0,
                "last_lap_ms": None,
                "best_lap_ms": None,
            }
            _players = max(_players, 1)
        elif (hit := _LAP_CLOSED.search(line)) is not None:
            car_id, lap_ms = int(hit.group(1)), int(hit.group(2))
            if car_id in _drivers:
                _lap_times.setdefault(car_id, []).append((lap_ms, False))
                _open_lap[car_id] = lap_ms
                _refresh_laps(car_id)
        elif (hit := _LAP.search(line)) is not None:
            car_id = int(hit.group(1))
            lap_ms = _lap_ms(hit.group(2), hit.group(3), hit.group(4))
            if _open_lap.get(car_id) == lap_ms:
                del _open_lap[car_id]
                _lap_times[car_id][-1] = (lap_ms, line.rstrip().endswith("hasCut"))
                _refresh_laps(car_id)
        elif (hit := _CAR_GONE.search(line)) is not None:
            _forget_car(int(hit.group(1)))
        elif (hit := _ONLINE.search(line)) is not None or (hit := _ALIVE.search(line)) is not None:
            _set_players(int(hit.group(1)))
        elif _SPECTATOR.search(line) is not None:
            _players = max(_players, 1)
        elif _RESET.search(line) is not None:
            _clear_drivers()
            _pending.clear()
        elif (hit := _SESSION_CHANGED.search(line)) is not None:
            _update_session(hit.group(2), None)
        elif (hit := _PHASE.search(line)) is not None:
            _update_session(hit.group(2), hit.group(1))


def reset() -> int:
    """Clear state and return a token for the next server-output stream."""
    global _generation, _players, _session, _phase
    with _lock:
        _clear_drivers()
        _pending.clear()
        _players = 0
        _session = None
        _phase = None
        _generation += 1
        return _generation


def snapshot() -> dict:
    with _lock:
        drivers = [dict(driver) for driver in _drivers.values()]
        players = _players
        session = _session
        phase = _phase
    drivers.sort(key=lambda driver: driver["car_id"])
    return {"players": players, "drivers": drivers, "session": session, "phase": phase}
