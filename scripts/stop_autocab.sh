#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
PID_FILE="${LAB_DIR}/data/autocab.pid"

if [[ ! -f "${PID_FILE}" ]]; then
    echo "AutoCAB is not running (PID file ${PID_FILE} not found)."
    exit 0
fi

PID="$(cat "${PID_FILE}" 2>/dev/null || true)"
if [[ -z "${PID}" ]]; then
    rm -f "${PID_FILE}"
    echo "Cleaned up empty PID file."
    exit 0
fi

if kill -0 "${PID}" 2>/dev/null; then
    echo "Stopping AutoCAB process (PID ${PID})..."
    kill "${PID}" || true
    # Wait up to 10 seconds for graceful shutdown
    for i in {1..10}; do
        if kill -0 "${PID}" 2>/dev/null; then
            sleep 1
        else
            break
        fi
    done
    if kill -0 "${PID}" 2>/dev/null; then
        echo "Process did not terminate gracefully, sending SIGKILL..."
        kill -9 "${PID}" || true
    fi
    echo "AutoCAB stopped."
else
    echo "Process ${PID} was not running."
fi

rm -f "${PID_FILE}"
