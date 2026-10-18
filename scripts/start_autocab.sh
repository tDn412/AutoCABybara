#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
DATA_DIR="${LAB_DIR}/data"
PID_FILE="${DATA_DIR}/autocab.pid"
VENV_PYTHON="${LAB_DIR}/.venv/bin/python"

# Default configuration
PORT="${PORT:-8000}"
HOST="${HOST:-127.0.0.1}"
# Auto-detect Neo4j on default port
if (echo > /dev/tcp/127.0.0.1/7687) 2>/dev/null; then
    DEFAULT_GRAPH="true"
else
    DEFAULT_GRAPH="false"
fi
WITH_GRAPH="${AUTOCAB_GRAPH_ENABLED:-$DEFAULT_GRAPH}"

FOREGROUND="false"

for arg in "$@"; do
    case "${arg}" in
        --with-graph)
            WITH_GRAPH="true"
            ;;
        --no-graph|--without-graph)
            WITH_GRAPH="false"
            ;;
        --foreground|-f)
            FOREGROUND="true"
            ;;
        --help|-h)
            echo "Usage: $0 [--with-graph|--no-graph] [--foreground|-f] [PORT]"
            echo "  --with-graph: Enable Neo4j connection attempt (requires Neo4j running)"
            echo "  --no-graph: Run in degraded mode without Neo4j"
            echo "  --foreground|-f: Run in foreground (interactive / docker mode)"
            echo "  Default: Auto-detect Neo4j on 127.0.0.1:7687 (current: ${WITH_GRAPH})"
            exit 0
            ;;
        *)
            if [[ "${arg}" =~ ^[0-9]+$ ]]; then
                PORT="${arg}"
            fi
            ;;
    esac
done

if [[ -f "${PID_FILE}" ]]; then
    OLD_PID="$(cat "${PID_FILE}" 2>/dev/null || true)"
    if [[ -n "${OLD_PID}" ]] && kill -0 "${OLD_PID}" 2>/dev/null; then
        echo "AutoCAB is already running with PID ${OLD_PID} on port ${PORT}."
        exit 0
    else
        rm -f "${PID_FILE}"
    fi
fi

mkdir -p "${DATA_DIR}/artifacts" "${DATA_DIR}/cab"

echo "============================================================"
echo " Starting AutoCAB Unified System (FastAPI + CAB Studio Shell)"
echo " Workspace: ${LAB_DIR}"
echo " Host: ${HOST}:${PORT}"
echo " Graph profile: ${WITH_GRAPH}"
echo "============================================================"

export AUTOCAB_GRAPH_ENABLED="${WITH_GRAPH}"
export AUTOCAB_CR_DB="${DATA_DIR}/autocab.db"
export AUTOCAB_ARTIFACT_DIR="${DATA_DIR}/artifacts"
export AUTOCAB_ADVISOR_DB="${DATA_DIR}/advisor.db"
export AUTOCAB_IMPACT_MAP_WARMUP="${AUTOCAB_IMPACT_MAP_WARMUP:-1}"

if [[ ! -x "${VENV_PYTHON}" ]]; then
    echo "Error: Virtual environment python not found at ${VENV_PYTHON}" >&2
    exit 1
fi

cd "${LAB_DIR}"

if [[ "${FOREGROUND}" == "true" ]]; then
    echo "Starting in foreground on http://${HOST}:${PORT}..."
    exec "${VENV_PYTHON}" -m uvicorn app.main:app \
        --host "${HOST}" \
        --port "${PORT}" \
        --log-level info
fi

nohup "${VENV_PYTHON}" -m uvicorn app.main:app \
    --host "${HOST}" \
    --port "${PORT}" \
    --log-level info \
    < /dev/null > "${DATA_DIR}/autocab.log" 2>&1 &

NEW_PID=$!
disown "${NEW_PID}" 2>/dev/null || true
echo "${NEW_PID}" > "${PID_FILE}"

# Wait briefly to confirm startup
sleep 1
if kill -0 "${NEW_PID}" 2>/dev/null; then
    echo "AutoCAB started successfully (PID ${NEW_PID})."
    echo "Access URL: http://${HOST}:${PORT}/cab/ (CAB Studio) or http://${HOST}:${PORT}/ (Core Dashboard)"
    echo "Health check: http://${HOST}:${PORT}/api/health"
    echo "Logs: ${DATA_DIR}/autocab.log"
else
    echo "AutoCAB failed to start. Showing last log lines:"
    tail -n 20 "${DATA_DIR}/autocab.log"
    rm -f "${PID_FILE}"
    exit 1
fi
