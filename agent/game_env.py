"""``python -m agent.game_env``: print the active game's adapter values as shell assignments for ``eval``."""

from __future__ import annotations

import os
import shlex
import sys

from agent import registry
from agent.adapter import GameAdapter


def shell_assignments(game: GameAdapter) -> str:
    values = {
        "GAME_ID": game.id,
        "GAME_DISPLAY_NAME": game.display_name,
        "GAME_DIR": str(registry.game_dir(game)),
        "GAME_STEAM_APP_ID": str(game.steam_app_id),
        "GAME_STEAM_PLATFORM": game.steam_platform,
        "GAME_STEAM_ENTITLEMENT_HINT": game.steam_entitlement_hint,
        "GAME_SERVER_EXECUTABLE": game.launch.executable,
        "GAME_FALLBACK_EXECUTABLE": game.launch.fallback_executable,
        "GAME_NEEDS_XVFB": "true" if game.launch.needs_xvfb else "false",
        "GAME_MIN_CPU_CORES": str(game.min_resources.cpu_cores),
        "GAME_MIN_MEMORY_MIB": str(game.min_resources.memory_mib),
    }
    return "".join(f"{key}={shlex.quote(value)}\n" for key, value in values.items())


def main() -> int:
    try:
        game = registry.load(os.environ.get("GAME"))
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    sys.stdout.write(shell_assignments(game))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
