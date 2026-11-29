"""Command-line interface for commit-scoped function search."""

import argparse
import json
import sqlite3
import sys
from dataclasses import asdict
from pathlib import Path

from app.ingestion import IngestionError
from app.intelligence.explain import DEFAULT_EVIDENCE_LIMIT, ExplanationError, explain_feature

from .search import DEFAULT_INDEX_DIR, SearchError, index_repository, search_functions


def main() -> None:
    parser = argparse.ArgumentParser(prog="python3 -m app.retrieval", description="Index, search, and explain Python code.")
    commands = parser.add_subparsers(dest="command", required=True)
    index = commands.add_parser("index", help="index a repository revision")
    index.add_argument("repository", help="Git repository URL or local path")
    index.add_argument("--ref", help="branch, tag, or commit (default: HEAD)")
    search = commands.add_parser("search", help="search functions in an indexed commit")
    search.add_argument("repository", help="repository URL or path used when indexing")
    search.add_argument("query", help="function name, qualified name, or description of its behavior")
    search.add_argument("--commit", required=True, help="full commit SHA returned by indexing")
    search.add_argument("--limit", type=int, default=10, help="maximum number of references (default: 10)")
    search.add_argument("--exact", action="store_true", help="return only exact symbol matches")
    explain = commands.add_parser("explain", help="explain a feature using excerpts from an indexed commit")
    explain.add_argument("repository", help="repository URL or path used when indexing")
    explain.add_argument("question", help="question about where or how the feature is implemented")
    explain.add_argument("--commit", required=True, help="full commit SHA returned by indexing")
    explain.add_argument("--limit", type=int, default=DEFAULT_EVIDENCE_LIMIT, help="maximum number of source excerpts")
    for command in (index, search, explain):
        command.add_argument("--index-dir", type=Path, default=DEFAULT_INDEX_DIR, help="index directory (default: .altas)")

    args = parser.parse_args()
    try:
        if args.command == "index":
            output = index_repository(args.repository, args.ref, index_dir=args.index_dir)
        elif args.command == "explain":
            output = explain_feature(
                args.repository, args.commit, args.question, index_dir=args.index_dir, limit=args.limit
            )
        else:
            output = search_functions(
                args.repository, args.commit, args.query, index_dir=args.index_dir, limit=args.limit, exact=args.exact
            )
    except ImportError as error:
        parser.exit(1, f"Search dependency unavailable. Install requirements.txt. {error}\n")
    except (IngestionError, SearchError, ExplanationError, OSError, sqlite3.Error) as error:
        parser.exit(1, f"{error}\n")
    json.dump(asdict(output), sys.stdout, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
