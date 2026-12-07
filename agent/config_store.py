"""Atomic config-file writes with all-or-nothing rollback, shared by every game adapter."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

write_lock = threading.RLock()


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        try:
            os.remove(temporary)
        except FileNotFoundError:
            pass


def atomic_write_json(path: Path, document: dict) -> None:
    atomic_write_bytes(path, json.dumps(document, indent=2).encode("utf-8"))


@contextmanager
def rollback_on_error(*paths: Path) -> Iterator[None]:
    """Restore each path to its previous bytes (or absence) if the block raises."""
    previous = {path: path.read_bytes() if path.exists() else None for path in paths}
    try:
        yield
    except Exception:
        for path, data in previous.items():
            if data is None:
                try:
                    path.unlink()
                except FileNotFoundError:
                    pass
            else:
                atomic_write_bytes(path, data)
        raise
