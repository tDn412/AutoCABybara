#!/usr/bin/env bash
# One-shot setup on a fresh machine: venv, dependencies, .env, data folders, then tests and the golden set.
# Usage: ./scripts/setup.sh [--skip-tests]
# Safe to re-run: keeps an existing .venv and .env.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
SKIP_TESTS="false"
[[ "${1:-}" == "--skip-tests" ]] && SKIP_TESTS="true"

PYTHON="${PYTHON:-python3}"
if ! command -v "${PYTHON}" >/dev/null 2>&1; then
    echo "error: ${PYTHON} not found. Install Python 3.12 (python3.12 python3.12-venv) or set PYTHON=/path/to/python3.12" >&2
    exit 1
fi
PY_VERSION="$("${PYTHON}" -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
if ! "${PYTHON}" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'; then
    echo "error: Python ${PY_VERSION} is too old; need 3.11+ (3.12 is what CI and the Dockerfile use)" >&2
    exit 1
fi
echo "[1/5] Python ${PY_VERSION} ($(command -v "${PYTHON}"))"

if [[ ! -x .venv/bin/python ]]; then
    echo "[2/5] Creating .venv"
    "${PYTHON}" -m venv .venv
else
    echo "[2/5] .venv exists, reusing it"
fi

echo "[3/5] Installing requirements.txt"
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet -r requirements.txt

if [[ ! -f .env ]]; then
    cp .env.example .env
    chmod 600 .env
    echo "[4/5] Created .env from .env.example (fill LLM_MODEL_NAME / LLM_API_KEY to enable AI review)"
else
    echo "[4/5] .env exists, left untouched"
fi
mkdir -p data/artifacts data/cab data/packages

if [[ "${SKIP_TESTS}" == "true" ]]; then
    echo "[5/5] Tests skipped (--skip-tests)"
else
    echo "[5/5] Running tests and the golden set (about 7 minutes)"
    .venv/bin/pytest tests/ -q
    .venv/bin/python scripts/golden_evaluation.py --check
    .venv/bin/python scripts/golden_evaluation.py --check-prompts
fi

echo
echo "Done. Start the app:  ./scripts/start_autocab.sh   (then open http://127.0.0.1:8000/cab/)"
