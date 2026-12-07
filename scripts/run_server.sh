#!/usr/bin/env bash
# Runs the GAME's dedicated server once, in the foreground (its lifetime = the server's).
# Invoked by the agent (agent/server_control.py) on Start / Restart, NOT by the
# container entrypoint — so a Steam/server failure here never takes the agent down.
# Assumes the PUID/PGID switch already happened in start.sh.
set -euo pipefail

is_true() {
  local value="${1:-}"
  case "${value,,}" in
    1 | true | yes | y | on) return 0 ;;
    *) return 1 ;;
  esac
}

GAME_ENV="$(python3 -m agent.game_env)" || exit 1
eval "${GAME_ENV}"

APP_ID="${GAME_STEAM_APP_ID}"
SERVER_INSTALL_DIR=/data/server
DEDICATED_EXE_NAME="${GAME_SERVER_EXECUTABLE}"
LAUNCHER_EXE_NAME="${GAME_FALLBACK_EXECUTABLE}"
PROTON_BIN=/usr/local/bin/proton
WINE_SERVER_BIN=/usr/local/bin/files/bin/wineserver
XVFB_BIN=/usr/bin/Xvfb
XVFB_DISPLAY="${XVFB_DISPLAY:-:99}"
XVFB_SERVER_ARGS=(-screen 0 1024x768x24 -nolisten tcp -ac +extension GLX +render)
FORCE_SOFTWARE_RENDERING="${FORCE_SOFTWARE_RENDERING:-true}"
XDG_RUNTIME_DIR=/tmp/game-server-xdg-runtime
STEAM_COMPAT_CLIENT_INSTALL_PATH=/root/.steam/steam
COMPATDATA_ROOT="${SERVER_INSTALL_DIR}/steamapps/compatdata"
STEAM_COMPAT_DATA_PATH="${SERVER_INSTALL_DIR}/steamapps/compatdata/${APP_ID}"
WINEPREFIX="${STEAM_COMPAT_DATA_PATH}/pfx"
MIN_CPU_CORES="${GAME_MIN_CPU_CORES}"
MIN_MEM_BYTES=$((GAME_MIN_MEMORY_MIB * 1024 * 1024))
MAX_SERVER_START_ATTEMPTS=3
SERVER_RETRY_DELAY_SECONDS=2

export STEAM_COMPAT_CLIENT_INSTALL_PATH
export STEAM_COMPAT_DATA_PATH
export WINEPREFIX
export SERVER_INSTALL_DIR
export XDG_RUNTIME_DIR

mkdir -p "${SERVER_INSTALL_DIR}"
mkdir -p "${COMPATDATA_ROOT}"
mkdir -p "${STEAM_COMPAT_DATA_PATH}"
mkdir -p "${WINEPREFIX}"
mkdir -p "${XDG_RUNTIME_DIR}"
chmod 700 "${XDG_RUNTIME_DIR}" 2>/dev/null || true

[[ -x "${PROTON_BIN}" ]] || {
  echo "ERROR: Proton launcher missing: ${PROTON_BIN}" >&2
  exit 1
}
if is_true "${GAME_NEEDS_XVFB}"; then
  [[ -x "${XVFB_BIN}" ]] || {
    echo "ERROR: Xvfb missing: ${XVFB_BIN}" >&2
    exit 1
  }
fi

GAME_SERVER_ARGS=()
if [[ -f "${GAME_DIR}/game.sh" ]]; then
  # shellcheck source=/dev/null
  source "${GAME_DIR}/game.sh"
fi

XVFB_PID=""
RESOURCE_BELOW_MIN=false
RESOURCE_CPU_LIMIT="unknown"
RESOURCE_MEM_MIB="unknown"

print_minimum_requirements_hint() {
  local min_memory="${GAME_MIN_MEMORY_MIB} MiB"
  if ((GAME_MIN_MEMORY_MIB % 1024 == 0)); then
    min_memory="$((GAME_MIN_MEMORY_MIB / 1024)) GiB"
  fi
  echo "Recommendation: allocate at least ${MIN_CPU_CORES} CPU cores and ${min_memory} RAM to the container." >&2
}

cleanup_xvfb() {
  if [[ -n "${XVFB_PID}" ]] && kill -0 "${XVFB_PID}" 2>/dev/null; then
    kill -TERM "${XVFB_PID}" 2>/dev/null || true
    wait "${XVFB_PID}" 2>/dev/null || true
  fi
}

cleanup_wine() {
  if [[ -x "${WINE_SERVER_BIN}" ]]; then
    "${WINE_SERVER_BIN}" -k >/dev/null 2>&1 || true
    "${WINE_SERVER_BIN}" -w >/dev/null 2>&1 || true
  fi
}

cleanup_runtime() {
  cleanup_wine
  cleanup_xvfb
}

start_xvfb() {
  if ! is_true "${GAME_NEEDS_XVFB}"; then
    return 0
  fi
  export DISPLAY="${XVFB_DISPLAY}"
  export SDL_VIDEODRIVER="${SDL_VIDEODRIVER:-x11}"
  if is_true "${FORCE_SOFTWARE_RENDERING}"; then
    export PROTON_USE_WINED3D=1
    export LIBGL_ALWAYS_SOFTWARE=1
    export MESA_LOADER_DRIVER_OVERRIDE=llvmpipe
    export GALLIUM_DRIVER=llvmpipe
  fi
  "${XVFB_BIN}" "${XVFB_DISPLAY}" "${XVFB_SERVER_ARGS[@]}" >/dev/null 2>&1 &
  XVFB_PID=$!
  sleep 1
  if ! kill -0 "${XVFB_PID}" 2>/dev/null; then
    echo "ERROR: Failed to start Xvfb on display ${XVFB_DISPLAY}." >&2
    exit 1
  fi
}

trap cleanup_runtime EXIT

run_gracefully() {
  local label="$1"
  shift

  "$@" &
  local child_pid=$!
  echo "Started ${label} (pid=${child_pid})"

  trap 'echo "Stopping ${label} (pid=${child_pid})"; kill -TERM "${child_pid}" 2>/dev/null || true' INT TERM

  set +e
  wait "${child_pid}"
  local exit_code=$?
  set -e

  trap - INT TERM
  echo "${label} exited with code ${exit_code}"
  return "${exit_code}"
}

detect_cpu_limit() {
  local host_cpus quota period
  host_cpus="$(getconf _NPROCESSORS_ONLN 2>/dev/null || nproc 2>/dev/null || echo 1)"

  if [[ -r /sys/fs/cgroup/cpu.max ]]; then
    read -r quota period < /sys/fs/cgroup/cpu.max || true
    if [[ -n "${quota:-}" && "${quota}" != "max" && "${period:-0}" =~ ^[0-9]+$ && "${period}" -gt 0 ]]; then
      awk -v q="${quota}" -v p="${period}" 'BEGIN { printf "%.2f", q / p }'
      return
    fi
  fi

  if [[ -r /sys/fs/cgroup/cpu/cpu.cfs_quota_us && -r /sys/fs/cgroup/cpu/cpu.cfs_period_us ]]; then
    quota="$(cat /sys/fs/cgroup/cpu/cpu.cfs_quota_us 2>/dev/null || echo -1)"
    period="$(cat /sys/fs/cgroup/cpu/cpu.cfs_period_us 2>/dev/null || echo 100000)"
    if [[ "${quota}" =~ ^-?[0-9]+$ && "${period}" =~ ^[0-9]+$ && "${quota}" -gt 0 && "${period}" -gt 0 ]]; then
      awk -v q="${quota}" -v p="${period}" 'BEGIN { printf "%.2f", q / p }'
      return
    fi
  fi

  echo "${host_cpus}"
}

detect_mem_limit_bytes() {
  local limit=""

  if [[ -r /sys/fs/cgroup/memory.max ]]; then
    limit="$(tr -d '\n' < /sys/fs/cgroup/memory.max)"
  elif [[ -r /sys/fs/cgroup/memory/memory.limit_in_bytes ]]; then
    limit="$(tr -d '\n' < /sys/fs/cgroup/memory/memory.limit_in_bytes)"
  fi

  if [[ -n "${limit}" && "${limit}" != "max" && "${limit}" =~ ^[0-9]+$ ]]; then
    if awk -v l="${limit}" 'BEGIN { exit !(l > 900000000000000000) }'; then
      limit=""
    fi
  else
    limit=""
  fi

  if [[ -z "${limit}" ]]; then
    limit="$(awk '/MemTotal:/ {printf "%.0f", $2 * 1024; exit}' /proc/meminfo 2>/dev/null || echo 0)"
  fi

  echo "${limit:-0}"
}

report_resource_limits() {
  local cpu_limit mem_bytes mem_mib
  cpu_limit="$(detect_cpu_limit)"
  mem_bytes="$(detect_mem_limit_bytes)"
  mem_mib="$(awk -v b="${mem_bytes}" 'BEGIN { printf "%.0f", b / 1024 / 1024 }')"

  RESOURCE_CPU_LIMIT="${cpu_limit}"
  RESOURCE_MEM_MIB="${mem_mib}"

  echo "Runtime resources detected: cpu_limit=${cpu_limit} mem_limit=${mem_mib} MiB"

  if ! awk -v c="${cpu_limit}" -v min="${MIN_CPU_CORES}" 'BEGIN { exit !(c >= min) }'; then
    RESOURCE_BELOW_MIN=true
  fi
  if [[ "${mem_bytes}" -lt "${MIN_MEM_BYTES}" ]]; then
    RESOURCE_BELOW_MIN=true
  fi

  if [[ "${RESOURCE_BELOW_MIN}" == "true" ]]; then
    echo "WARNING: Resource limits are below recommended minimum for ${GAME_DISPLAY_NAME}." >&2
    print_minimum_requirements_hint
  fi
}

configure_proton_runtime() {
  export WINEDLLOVERRIDES="${WINEDLLOVERRIDES:-winemenubuilder.exe=d}"
  export WINEDEBUG="${WINEDEBUG:--all}"
  export DXVK_LOG_LEVEL="${DXVK_LOG_LEVEL:-none}"
  export VKD3D_DEBUG="${VKD3D_DEBUG:-none}"
}

log_fingerprint() {
  local proton_version
  proton_version="$("${PROTON_BIN}" --version 2>/dev/null | head -n 1 || true)"
  [[ -n "${proton_version}" ]] || proton_version="unknown"

  echo "Runtime fingerprint: proton='${proton_version}' app_id=${APP_ID} install_dir=${SERVER_INSTALL_DIR} display=${XVFB_DISPLAY}"
  echo "Runtime rendering: FORCE_SOFTWARE_RENDERING=${FORCE_SOFTWARE_RENDERING}"
}

bootstrap_wine_prefix_if_needed() {
  if [[ -f "${WINEPREFIX}/system.reg" && -f "${WINEPREFIX}/user.reg" ]]; then
    return 0
  fi

  echo "Detected fresh/partial Wine prefix at ${WINEPREFIX}; bootstrapping via Proton wineboot ..."
  set +e
  "${PROTON_BIN}" run wineboot -u > /tmp/game-server-wineboot.log 2>&1
  local wineboot_exit=$?
  set -e

  if [[ "${wineboot_exit}" -ne 0 ]]; then
    echo "WARNING: wineboot bootstrap exited with code ${wineboot_exit}." >&2
    if [[ -f /tmp/game-server-wineboot.log ]]; then
      tail -n 120 /tmp/game-server-wineboot.log || true
    fi
    return "${wineboot_exit}"
  fi

  echo "Wine prefix bootstrap finished."
  return 0
}

print_crash_hint() {
  local exit_code="$1"
  local label="$2"

  if [[ "${exit_code}" -ne 0 && "${exit_code}" -ne 130 && "${exit_code}" -ne 143 ]]; then
    echo "ERROR: ${label} exited unexpectedly (code ${exit_code})." >&2
    print_minimum_requirements_hint
    echo "Detected resource limits: cpu=${RESOURCE_CPU_LIMIT} mem=${RESOURCE_MEM_MIB} MiB" >&2
  fi
}

run_dedicated_server() {
  local dedicated_dir="$1"
  local dedicated_name="$2"
  local attempt dedicated_exit

  for ((attempt = 1; attempt <= MAX_SERVER_START_ATTEMPTS; attempt++)); do
    if [[ "${attempt}" -gt 1 ]]; then
      echo "Retrying dedicated server start (${attempt}/${MAX_SERVER_START_ATTEMPTS}) after runtime cleanup ..." >&2
      cleanup_wine
      cleanup_xvfb
      sleep "${SERVER_RETRY_DELAY_SECONDS}"
      start_xvfb
    fi

    set +e
    (
      cd "${dedicated_dir}"
      run_gracefully "${dedicated_name}" \
        "${PROTON_BIN}" runinprefix "./${dedicated_name}" "${GAME_SERVER_ARGS[@]}"
    )
    dedicated_exit=$?
    set -e

    if [[ "${dedicated_exit}" -eq 0 || "${dedicated_exit}" -eq 130 || "${dedicated_exit}" -eq 143 ]]; then
      return "${dedicated_exit}"
    fi
    if [[ "${attempt}" -lt "${MAX_SERVER_START_ATTEMPTS}" ]]; then
      echo "WARNING: ${dedicated_name} start attempt ${attempt} exited with code ${dedicated_exit}." >&2
      continue
    fi
    return "${dedicated_exit}"
  done
}

configure_proton_runtime
log_fingerprint
report_resource_limits

if declare -F game_prepare_launch > /dev/null; then
  game_prepare_launch
fi

start_xvfb
bootstrap_wine_prefix_if_needed || true

DEDICATED_EXE_PATH="$(find "${SERVER_INSTALL_DIR}" -type f -name "${DEDICATED_EXE_NAME}" | head -n 1 || true)"
if [[ -n "${DEDICATED_EXE_PATH}" ]]; then
  DEDICATED_EXE_DIR="$(dirname "${DEDICATED_EXE_PATH}")"
  chmod +x "${DEDICATED_EXE_PATH}"
  if is_true "${GAME_NEEDS_XVFB}"; then
    echo "Starting dedicated server with Proton + Xvfb (${XVFB_DISPLAY}): ${DEDICATED_EXE_PATH}"
  else
    echo "Starting dedicated server with Proton: ${DEDICATED_EXE_PATH}"
  fi

  set +e
  run_dedicated_server "${DEDICATED_EXE_DIR}" "${DEDICATED_EXE_NAME}"
  dedicated_exit=$?
  set -e

  print_crash_hint "${dedicated_exit}" "${DEDICATED_EXE_NAME}"
  exit "${dedicated_exit}"
fi

LAUNCHER_EXE_PATH=""
if [[ -n "${LAUNCHER_EXE_NAME}" ]]; then
  LAUNCHER_EXE_PATH="$(find "${SERVER_INSTALL_DIR}" -type f -name "${LAUNCHER_EXE_NAME}" | head -n 1 || true)"
fi
if [[ -n "${LAUNCHER_EXE_PATH}" ]]; then
  LAUNCHER_EXE_DIR="$(dirname "${LAUNCHER_EXE_PATH}")"
  chmod +x "${LAUNCHER_EXE_PATH}"
  echo "WARNING: '${DEDICATED_EXE_NAME}' not found. Falling back to '${LAUNCHER_EXE_NAME}'." >&2
  echo "Starting launcher with Proton: ${LAUNCHER_EXE_PATH}"

  set +e
  (
    cd "${LAUNCHER_EXE_DIR}"
    run_gracefully "${LAUNCHER_EXE_NAME}" \
      "${PROTON_BIN}" runinprefix "./${LAUNCHER_EXE_NAME}"
  )
  launcher_exit=$?
  set -e

  print_crash_hint "${launcher_exit}" "${LAUNCHER_EXE_NAME}"
  exit "${launcher_exit}"
fi

echo "ERROR: Could not find '${DEDICATED_EXE_NAME}' or '${LAUNCHER_EXE_NAME}' in '${SERVER_INSTALL_DIR}'." >&2
exit 1
