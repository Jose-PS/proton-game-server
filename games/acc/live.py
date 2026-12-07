"""Thread-safe live state reconstructed from accServer.exe output.

accServer logs connections and cars but no lap lines, so ``laps`` and lap times stay empty here
(finished sessions are exposed through ``results``). Unknown lines are ignored and Steam IDs
are never stored.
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

_lock = threading.Lock()
_drivers: dict[int, dict] = {}
_pending: deque[tuple[str, int]] = deque(maxlen=64)
_players = 0
_generation = 0


def _set_players(count: int) -> None:
    global _players
    _players = count
    if count == 0:
        _drivers.clear()
        _pending.clear()


def _claim_name(car_model: int) -> str:
    for index, (name, model) in enumerate(_pending):
        if model == car_model:
            del _pending[index]
            return name
    return ""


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
        elif (hit := _CAR_GONE.search(line)) is not None:
            _drivers.pop(int(hit.group(1)), None)
        elif (hit := _ONLINE.search(line)) is not None or (hit := _ALIVE.search(line)) is not None:
            _set_players(int(hit.group(1)))
        elif _SPECTATOR.search(line) is not None:
            _players = max(_players, 1)
        elif _RESET.search(line) is not None:
            _drivers.clear()
            _pending.clear()


def reset() -> int:
    """Clear state and return a token for the next server-output stream."""
    global _generation, _players
    with _lock:
        _drivers.clear()
        _pending.clear()
        _players = 0
        _generation += 1
        return _generation


def snapshot() -> dict:
    with _lock:
        drivers = [dict(driver) for driver in _drivers.values()]
        players = _players
    drivers.sort(key=lambda driver: driver["car_id"])
    return {"players": players, "drivers": drivers}
