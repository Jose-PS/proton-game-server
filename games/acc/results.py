"""Turns the ``results/*.json`` files accServer writes per finished session into event-store lines."""

from __future__ import annotations

import codecs
import json
import os
from pathlib import Path

from agent.config_store import atomic_write_json

STATE_PATH = Path(os.environ.get("ACC_RESULTS_STATE", "/data/acc_results_seen.json"))
LINE_PREFIX = "ACC_RESULT"


def decode_result(data: bytes) -> object:
    """Parse a result file in UTF-16 (BOM or not) or UTF-8; raises ``ValueError`` when unreadable."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        text = data.decode("utf-16")
    elif data.startswith(codecs.BOM_UTF8):
        text = data.decode("utf-8-sig")
    elif b"\x00" in data[:4]:
        text = data.decode("utf-16-le")
    else:
        text = data.decode("utf-8")
    return json.loads(text)


def result_line(name: str, document: object) -> str:
    return f"{LINE_PREFIX} {name} {json.dumps(document, separators=(',', ':'), ensure_ascii=False)}"


def _load_seen(state_path: Path) -> set[str]:
    try:
        names = json.loads(state_path.read_text(encoding="utf-8")).get("files", [])
    except (OSError, ValueError, AttributeError):
        return set()
    return {name for name in names if isinstance(name, str)}


def _save_seen(state_path: Path, seen: set[str]) -> None:
    atomic_write_json(state_path, {"files": sorted(seen)})


def collect(results_dir: Path, state_path: Path = STATE_PATH) -> list[str]:
    """Event lines for result files not processed yet; unreadable files are retried on the next call."""
    if not results_dir.is_dir():
        return []
    seen = _load_seen(state_path)
    lines: list[str] = []
    for path in sorted(results_dir.glob("*.json")):
        if path.name in seen:
            continue
        try:
            document = decode_result(path.read_bytes())
        except (OSError, ValueError):
            continue
        lines.append(result_line(path.name, document))
        seen.add(path.name)
    if lines:
        _save_seen(state_path, seen)
    return lines
