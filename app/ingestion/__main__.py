"""Command-line entry point for repository ingestion."""

import argparse
import json
import sys
from dataclasses import asdict

from .repository import IngestionError, ingest_repository


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="python3 -m app.ingestion",
        description="Clone a Git repository and extract Python definitions and imports as JSON."
    )
    parser.add_argument("repository_url", help="Git repository URL")
    parser.add_argument("--ref", help="branch, tag, or commit to analyze (default: HEAD)")
    args = parser.parse_args()
    try:
        snapshot = ingest_repository(args.repository_url, args.ref)
    except IngestionError as error:
        parser.exit(1, f"Ingestion failed: {error}\n")
    json.dump(asdict(snapshot), sys.stdout, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
