"""Assetto Corsa Competizione dedicated server adapter."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from agent.adapter import LaunchSpec, ResourceMinimums

from . import config_io, live, metadata, results


class AccAdapter:
    id = "acc"
    display_name = "AC Competizione"
    steam_app_id = 1430110
    steam_platform = "windows"
    steam_entitlement_hint = "Dedicated server app 1430110 needs a Steam account that owns Assetto Corsa Competizione."
    launch = LaunchSpec(executable="accServer.exe", needs_xvfb=False)
    min_resources = ResourceMinimums(cpu_cores=1, memory_mib=512)
    default_config_path = config_io.DEFAULT_CONFIG_PATH
    ignored_log_markers = ()
    live = live
    mods = None

    def metadata(self) -> dict:
        return metadata.build_metadata()

    def read_config(self, config_path: Path, env: Mapping[str, str]) -> dict:
        return config_io.read_config(config_path, env)

    def apply_config(self, form: dict, config_path: Path, env: Mapping[str, str]) -> dict:
        return config_io.apply(form, config_path, env)

    def poll_events(self) -> list[str]:
        return results.collect(config_io.server_dir(os.environ) / "results")


ADAPTER = AccAdapter()
