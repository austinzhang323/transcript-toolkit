#!/usr/bin/env python3
"""Launch the Transcript Toolkit web UI."""

from __future__ import annotations

import argparse
import sys
import webbrowser
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Transcript Toolkit web server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--open", action="store_true", help="Open browser on startup")
    parser.add_argument("--reload", action="store_true", help="Dev auto-reload")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    from toolkit._scripts import ensure_scripts_path

    ensure_scripts_path()

    url = f"http://{args.host}:{args.port}"
    if args.open:
        webbrowser.open(url)

    import uvicorn

    uvicorn.run(
        "toolkit.web.app:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
