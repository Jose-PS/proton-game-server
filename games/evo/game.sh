# shellcheck shell=bash
# Sourced by scripts/run_server.sh: game_prepare_launch must fill GAME_SERVER_ARGS.

EVO_PAYLOAD_GENERATOR="${GAME_DIR}/launch_payloads.py"
EVO_SERVER_PAYLOAD_PATH=/tmp/game-server-serverconfig.b64
EVO_SEASON_PAYLOAD_PATH=/tmp/game-server-seasondefinition.b64
EVO_PAYLOAD_REPORT_PATH=/tmp/game-server-resolved-env.json

game_prepare_launch() {
  local generator_exit server_payload season_payload

  [[ -f "${EVO_PAYLOAD_GENERATOR}" ]] || {
    echo "ERROR: Launch payload generator missing: ${EVO_PAYLOAD_GENERATOR}" >&2
    exit 1
  }

  echo "Generating launch payload blobs from ENV ..."
  set +e
  python3 "${EVO_PAYLOAD_GENERATOR}" \
    --server-out "${EVO_SERVER_PAYLOAD_PATH}" \
    --season-out "${EVO_SEASON_PAYLOAD_PATH}" \
    --report-out "${EVO_PAYLOAD_REPORT_PATH}"
  generator_exit=$?
  set -e

  if [[ "${generator_exit}" -ne 0 ]]; then
    echo "ERROR: Launch payload generator failed with exit code ${generator_exit}." >&2
    exit "${generator_exit}"
  fi

  server_payload="$(< "${EVO_SERVER_PAYLOAD_PATH}")"
  season_payload="$(< "${EVO_SEASON_PAYLOAD_PATH}")"
  [[ -n "${server_payload}" ]] || {
    echo "ERROR: Empty server payload." >&2
    exit 1
  }
  [[ -n "${season_payload}" ]] || {
    echo "ERROR: Empty season payload." >&2
    exit 1
  }

  GAME_SERVER_ARGS=(-serverconfig "${server_payload}" -seasondefinition "${season_payload}")
}
