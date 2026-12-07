"""Game-agnostic agent: HTTP API, server-process supervision and event store; games plug in via ``agent.adapter``."""

from __future__ import annotations

__all__ = ["adapter", "app", "config_store", "event_store", "registry", "server_control"]
