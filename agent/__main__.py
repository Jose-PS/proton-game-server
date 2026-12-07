"""CLI entrypoint: ``python -m agent [--host H] [--port P] [--config PATH]``; requires ``API_TOKEN`` and ``GAME``."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent import app, registry  # noqa: E402  (after sys.path fix so `games` resolves when run anywhere)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m agent",
        description="HTTP API to configure and control a dedicated game server.",
    )
    parser.add_argument("--host", default=os.environ.get("API_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("API_PORT") or "8090"))
    parser.add_argument(
        "--config",
        default=os.environ.get("CONFIG_PATH"),
        help="Path to the game config file the agent reads/writes (default: the game's own).",
    )
    args = parser.parse_args(argv)

    token = os.environ.get("API_TOKEN", "")
    try:
        app.require_valid_token(token)
        adapter = registry.activate(os.environ.get("GAME"))
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    config = app.DashboardConfig(config_path=Path(args.config or adapter.default_config_path), token=token)
    app.serve(config, host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
