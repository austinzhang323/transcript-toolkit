#!/bin/bash
# Legacy entry point — launches the web UI.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
exec "$ROOT/scripts/run_web.sh" "$@"
