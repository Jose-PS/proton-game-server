"""Resolves the ``GAME`` id to its adapter and holds the one active for this process."""

from __future__ import annotations

import importlib
from pathlib import Path

from .adapter import GameAdapter

REPO_ROOT = Path(__file__).resolve().parent.parent
ADAPTER_MODULES = {"evo": "games.evo.adapter", "acc": "games.acc.adapter"}

_active: GameAdapter | None = None


class UnknownGameError(ValueError):
    pass


def _valid_values() -> str:
    return ", ".join(sorted(ADAPTER_MODULES))


def load(game_id: str | None) -> GameAdapter:
    game_id = (game_id or "").strip()
    if not game_id:
        raise UnknownGameError(f"GAME is required (valid values: {_valid_values()}).")
    module_name = ADAPTER_MODULES.get(game_id)
    if module_name is None:
        raise UnknownGameError(f"Unknown GAME '{game_id}' (valid values: {_valid_values()}).")
    return importlib.import_module(module_name).ADAPTER


def game_dir(adapter: GameAdapter) -> Path:
    return REPO_ROOT / "games" / adapter.id


def activate(game: str | GameAdapter | None) -> GameAdapter:
    global _active
    _active = game if not isinstance(game, str | None) else load(game)
    return _active


def active() -> GameAdapter:
    if _active is None:
        raise RuntimeError("no game adapter is active; set GAME")
    return _active
