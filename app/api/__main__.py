"""Run the Altas HTTP API."""

import argparse
from pathlib import Path

from aiohttp import web

from app.retrieval.search import DEFAULT_INDEX_DIR

from .service import create_app


def main() -> None:
    parser = argparse.ArgumentParser(prog="python3 -m app.api", description="Run the Altas HTTP API.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--index-dir", type=Path, default=DEFAULT_INDEX_DIR)
    parser.add_argument("--allow-origin", action="append", default=[], help="browser origin allowed by CORS (repeatable)")
    args = parser.parse_args()

    web.run_app(create_app(args.index_dir, origins=tuple(args.allow_origin)), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
