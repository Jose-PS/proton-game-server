"""``python -m agent.mods``: prepare mod storage at container start when the active game supports mods."""

from __future__ import annotations

import os
import sys

from agent import registry


def main() -> int:
    try:
        game = registry.load(os.environ.get("GAME"))
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    if game.mods is not None:
        game.mods.prepare_storage()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
