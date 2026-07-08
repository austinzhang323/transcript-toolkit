#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="${PYTHON:-python3}"

cd "$ROOT"

if [ -f "$ROOT/.venv/bin/python" ]; then
  PYTHON="$ROOT/.venv/bin/python"
fi

echo "Building frontend..."
(cd web/frontend && npm run build)

echo "Installing build dependencies..."
"$PYTHON" -m pip install -r requirements-build.txt -r requirements-web.txt

echo "Building .app..."
"$PYTHON" -m PyInstaller transcript_toolkit.spec --noconfirm
echo "Built: $ROOT/dist/Transcript Toolkit.app"
