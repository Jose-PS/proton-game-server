# shellcheck shell=bash
# Sourced by scripts/run_server.sh: game_prepare_launch rewrites the cfg files accServer.exe reads.

game_prepare_launch() {
  echo "Writing ACC server configuration ..."
  python3 -m games.acc.config_io || {
    echo "ERROR: Could not write the ACC server configuration." >&2
    exit 1
  }
}
