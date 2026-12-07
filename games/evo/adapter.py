"""Assetto Corsa EVO dedicated server adapter."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from agent.adapter import LaunchSpec, ResourceMinimums

from . import config_io, live, metadata, mods


class EvoAdapter:
    id = "evo"
    display_name = "AC EVO"
    steam_app_id = 4564210
    steam_platform = "windows"
    steam_entitlement_hint = "Owning app 3058630 does not always include dedicated server app 4564210."
    launch = LaunchSpec(
        executable="AssettoCorsaEVOServer.exe",
        fallback_executable="ServerLauncher.exe",
        needs_xvfb=True,
    )
    min_resources = ResourceMinimums(cpu_cores=2, memory_mib=4096)
    default_config_path = Path("/data/server_launcher.json")
    ignored_log_markers = ("] Received Ping",)
    live = live
    mods = mods

    def metadata(self) -> dict:
        return metadata.build_metadata()

    def read_config(self, config_path: Path, env: Mapping[str, str]) -> dict:
        form = config_io.effective_runtime_form(config_path, env)
        return {"form": form, **config_io.config_source_info(config_path, env)}

    def apply_config(self, form: dict, config_path: Path, env: Mapping[str, str]) -> dict:
        return config_io.apply(form, config_path, env=env)


ADAPTER = EvoAdapter()
