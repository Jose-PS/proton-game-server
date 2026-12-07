"""Background thread that feeds the event store from adapters implementing ``poll_events``."""

from __future__ import annotations

import sys
import threading

from . import event_store
from .adapter import GameAdapter

POLL_INTERVAL_SECONDS = 15.0


def poll_once(game: GameAdapter) -> int:
    """Import the adapter's new event lines; returns how many were new to the store."""
    poll = getattr(game, "poll_events", None)
    if poll is None:
        return 0
    lines = poll()
    return event_store.import_lines(lines) if lines else 0


def _loop(game: GameAdapter, interval: float, stop: threading.Event) -> None:
    while not stop.wait(interval):
        try:
            poll_once(game)
        except Exception as exc:  # noqa: BLE001 - polling must never take the agent down
            try:
                sys.stderr.write(f"[agent] event poll failed: {exc}\n")
                sys.stderr.flush()
            except Exception:  # noqa: BLE001
                pass


def start(game: GameAdapter, interval: float = POLL_INTERVAL_SECONDS) -> threading.Event | None:
    """Start the polling thread when the adapter supports it; the returned event stops it."""
    if getattr(game, "poll_events", None) is None:
        return None
    stop = threading.Event()
    threading.Thread(target=_loop, args=(game, interval, stop), name="event-poller", daemon=True).start()
    return stop
