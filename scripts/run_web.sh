#!/bin/bash
# Launch the Transcript Toolkit web UI (browser + local server).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

if [ -f "$ROOT/.venv/bin/python" ]; then
  PYTHON="$ROOT/.venv/bin/python"
else
  PYTHON="${PYTHON:-python3}"
fi

if ! "$PYTHON" -c "import fastapi, uvicorn" 2>/dev/null; then
  echo "Missing web dependencies. Install with:" >&2
  echo "  python3 -m venv .venv && .venv/bin/pip install -r requirements-web.txt" >&2
  exit 1
fi

exec "$PYTHON" "$ROOT/run_web.py" --open "$@"
