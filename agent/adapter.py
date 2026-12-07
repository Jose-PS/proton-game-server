"""Contract every game adapter under ``games/<id>/`` implements for the agent core."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Protocol


class ApiError(RuntimeError):
    """Adapter failure the API returns as ``{"error": ...}`` with ``status``."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class ResourceMinimums:
    cpu_cores: int
    memory_mib: int


@dataclass(frozen=True)
class LaunchSpec:
    """Executable searched under the install dir; its directory is the working dir, args come from ``game.sh``."""

    executable: str
    fallback_executable: str = ""
    needs_xvfb: bool = False


class LiveTracker(Protocol):
    def consume_line(self, line: bytes | str, generation: int | None = None) -> None: ...

    def reset(self) -> int: ...

    def snapshot(self) -> dict: ...


class ModManager(Protocol):
    def prepare_storage(self) -> Path: ...

    def inventory(self) -> dict: ...

    def upload_status(self, upload_id: object) -> dict: ...

    def start_upload(self, filename: object, total_size: object, last_modified: object, config_path: Path) -> dict: ...

    def upload(self, stream: BinaryIO, content_length: int, filename: object, *, config_path: Path) -> dict: ...

    def upload_chunk(
        self, stream: BinaryIO, content_length: object, upload_id: object, offset: object, config_path: Path
    ) -> dict: ...

    def delete(self, filename: object, config_path: Path) -> dict: ...


class EventPoller(Protocol):
    """Optional adapter capability: new event lines read from game files, polled by the agent."""

    def poll_events(self) -> list[str]: ...


class GameAdapter(Protocol):
    id: str
    display_name: str
    steam_app_id: int
    steam_platform: str
    steam_entitlement_hint: str
    launch: LaunchSpec
    min_resources: ResourceMinimums
    default_config_path: Path
    ignored_log_markers: tuple[str, ...]
    live: LiveTracker
    mods: ModManager | None

    def metadata(self) -> dict: ...

    def read_config(self, config_path: Path, env: Mapping[str, str]) -> dict: ...

    def apply_config(self, form: dict, config_path: Path, env: Mapping[str, str]) -> dict: ...
