"""Stdlib HTTP server: routes the JSON API and gates everything behind a Bearer token.

Kept dependency-free (``http.server``) to match the repo's zero-runtime-dependency design.
"""

from __future__ import annotations

import hmac
import json
import os
import signal
import sys
import threading
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import event_poller, event_store, registry, server_control
from .adapter import ApiError

MIN_TOKEN_LENGTH = 32
MODS_UNSUPPORTED = {"error": "mods not supported for this game"}


def _auto_start_enabled() -> bool:
    return os.environ.get("AUTO_START_SERVER", "true").strip().lower() in {"1", "true", "yes", "y", "on"}


@dataclass
class DashboardConfig:
    config_path: Path
    token: str

    def __post_init__(self) -> None:
        require_valid_token(self.token)


def require_valid_token(token: str | None) -> None:
    if len(token or "") < MIN_TOKEN_LENGTH:
        raise ValueError(f"API_TOKEN is required and must be at least {MIN_TOKEN_LENGTH} characters long.")


def _is_mods_route(route: str) -> bool:
    return route == "/api/mods" or route.startswith("/api/mods/")


def check_bearer_token(header: str | None, token: str) -> bool:
    """Constant-time check of an ``Authorization: Bearer <token>`` header."""
    if not header or not header.startswith("Bearer "):
        return False
    return hmac.compare_digest(header[7:].strip().encode("utf-8"), token.encode("utf-8"))


class DashboardHandler(BaseHTTPRequestHandler):
    config: DashboardConfig = None  # bound per-server by make_server
    server_version = "GameServerAgent/1.0"
    protocol_version = "HTTP/1.1"

    # --- helpers ---------------------------------------------------------------------------

    def log_message(self, fmt: str, *args) -> None:
        return

    def _authorized(self) -> bool:
        return check_bearer_token(self.headers.get("Authorization"), self.config.token)

    def _send_bytes(self, data: bytes, status: int, content_type: str, extra_headers: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, obj, status: int = 200) -> None:
        self._send_bytes(json.dumps(obj).encode("utf-8"), status, "application/json; charset=utf-8")

    def _send_401(self) -> None:
        self._send_bytes(
            b'{"error":"authentication required"}',
            401,
            "application/json; charset=utf-8",
            {"WWW-Authenticate": "Bearer"},
        )

    def _read_json_body(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return None
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        if not raw:
            return {}
        try:
            return json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None

    # --- routing ---------------------------------------------------------------------------

    def do_GET(self) -> None:
        if not self._authorized():
            return self._send_401()
        parts = urlsplit(self.path)
        route = parts.path
        game = registry.active()
        if _is_mods_route(route) and game.mods is None:
            return self._send_json(MODS_UNSUPPORTED, 404)
        try:
            if route == "/api/metadata":
                return self._send_json(game.metadata())
            if route == "/api/config":
                config = game.read_config(self.config.config_path, os.environ)
                return self._send_json({"config_path": str(self.config.config_path), **config})
            if route == "/api/server/status":
                return self._send_json(server_control.status())
            if route == "/api/server/live":
                current = server_control.status()
                idle = {"players": 0, "drivers": [], "session": None, "phase": None}
                snapshot = game.live.snapshot() if current["running"] else idle
                return self._send_json({"running": current["running"], **snapshot})
            if route == "/api/server/logs":
                tail = int((parse_qs(parts.query).get("tail") or ["200"])[0] or 200)
                return self._send_json(server_control.logs(tail=tail))
            if route == "/api/server/events":
                query = parse_qs(parts.query)
                try:
                    after = int((query.get("after") or ["0"])[0] or 0)
                    limit = int(
                        (query.get("limit") or [str(event_store.DEFAULT_LIMIT)])[0] or event_store.DEFAULT_LIMIT
                    )
                except ValueError:
                    return self._send_json({"error": "after and limit must be integers"}, 400)
                if after < 0 or not 1 <= limit <= event_store.MAX_LIMIT:
                    return self._send_json({"error": "after or limit out of range"}, 400)
                return self._send_json(event_store.fetch(after=after, limit=limit))
            if route == "/api/mods/upload/status":
                upload_id = (parse_qs(parts.query).get("upload_id") or [""])[0]
                return self._send_json(game.mods.upload_status(upload_id))
            if route == "/api/mods":
                result = game.mods.inventory()
                result["running"] = server_control.status()["running"]
                return self._send_json(result)
        except ApiError as exc:
            return self._send_json({"error": str(exc)}, exc.status)
        except Exception as exc:  # noqa: BLE001 - surface any failure as JSON, never 500-crash the loop
            return self._send_json({"error": str(exc)}, 500)
        return self._send_json({"error": "not found"}, 404)

    def do_POST(self) -> None:
        if not self._authorized():
            return self._send_401()
        parts = urlsplit(self.path)
        route = parts.path
        game = registry.active()
        if _is_mods_route(route) and game.mods is None:
            self.close_connection = True
            return self._send_json(MODS_UNSUPPORTED, 404)
        if route == "/api/mods/upload":
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return self._send_json({"error": "invalid Content-Length"}, 400)
            filename = (parse_qs(parts.query).get("filename") or [""])[0]
            try:
                return self._send_json(
                    game.mods.upload(self.rfile, length, filename, config_path=self.config.config_path)
                )
            except ApiError as exc:
                self.close_connection = True
                return self._send_json({"error": str(exc)}, exc.status)
            except Exception as exc:  # noqa: BLE001
                self.close_connection = True
                return self._send_json({"error": str(exc)}, 500)

        if route == "/api/mods/upload/chunk":
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return self._send_json({"error": "invalid Content-Length"}, 400)
            query = parse_qs(parts.query)
            upload_id = (query.get("upload_id") or [""])[0]
            offset = (query.get("offset") or [""])[0]
            try:
                return self._send_json(
                    game.mods.upload_chunk(
                        self.rfile,
                        length,
                        upload_id,
                        offset,
                        self.config.config_path,
                    )
                )
            except ApiError as exc:
                self.close_connection = True
                return self._send_json({"error": str(exc)}, exc.status)
            except Exception as exc:  # noqa: BLE001
                self.close_connection = True
                return self._send_json({"error": str(exc)}, 500)

        body = self._read_json_body()
        if body is None:
            return self._send_json({"error": "invalid JSON body"}, 400)
        form = body.get("form", body) if isinstance(body, dict) else {}
        name = body.get("name") if isinstance(body, dict) else None
        try:
            if route == "/api/mods/upload/start":
                if not isinstance(body, dict):
                    return self._send_json({"error": "JSON body must be an object"}, 400)
                return self._send_json(
                    game.mods.start_upload(
                        body.get("filename"),
                        body.get("size"),
                        body.get("last_modified"),
                        self.config.config_path,
                    )
                )
            if route == "/api/server/apply":
                result = game.apply_config(form, self.config.config_path, os.environ)
                current = server_control.status()
                if current.get("running"):
                    restart = server_control.restart()
                    result["restarted"] = True
                    result["server"] = restart
                    if not restart.get("ok"):
                        result["ok"] = False
                        result["error"] = restart.get("error", "server restart failed")
                else:
                    result["restarted"] = False
                return self._send_json(result)
            if route == "/api/server/start":
                return self._send_json(server_control.start())
            if route == "/api/server/stop":
                return self._send_json(server_control.stop())
            if route == "/api/server/restart":
                return self._send_json(server_control.restart())
            if route == "/api/mods/delete":
                return self._send_json(game.mods.delete(name or body.get("filename"), self.config.config_path))
        except ApiError as exc:
            return self._send_json({"error": str(exc)}, exc.status)
        except Exception as exc:  # noqa: BLE001
            return self._send_json({"error": str(exc)}, 500)
        return self._send_json({"error": "not found"}, 404)


def make_server(config: DashboardConfig, host: str = "0.0.0.0", port: int = 8090) -> ThreadingHTTPServer:
    handler = type("BoundDashboardHandler", (DashboardHandler,), {"config": config})
    return ThreadingHTTPServer((host, port), handler)


def serve(config: DashboardConfig, host: str = "0.0.0.0", port: int = 8090) -> None:
    httpd = make_server(config, host, port)

    def _shutdown(_signum, _frame):
        print("Shutting down: stopping server process ...", file=sys.stderr)
        try:
            server_control.stop()
        except Exception as exc:  # noqa: BLE001 - best-effort cleanup
            print(f"  (server stop failed: {exc})", file=sys.stderr)
        threading.Thread(target=httpd.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    game = registry.active()
    event_poller.start(game)
    if _auto_start_enabled():
        print(f"Auto-starting {game.display_name} server: {server_control.start()}")

    print(f"{game.display_name} agent listening on http://{host}:{port}  (config file: {config.config_path})")
    try:
        httpd.serve_forever()
    finally:
        httpd.server_close()
