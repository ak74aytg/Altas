"""SQLite catalog and exact symbol lookup for one indexed commit."""

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from pathlib import Path

from app.ingestion.chunks import FunctionChunk

CATALOG = "symbols.sqlite3"
SCHEMA_VERSION = 1


def write_catalog(directory: Path, commit_sha: str, chunks: Sequence[FunctionChunk]) -> None:
    with closing(sqlite3.connect(directory / CATALOG)) as database, database:
        database.executescript(
            """
            CREATE TABLE snapshot (version INTEGER, commit_sha TEXT, function_count INTEGER);
            CREATE TABLE functions (
                id INTEGER PRIMARY KEY,
                path BLOB NOT NULL,
                name TEXT NOT NULL,
                qualified_name TEXT NOT NULL,
                start_line INTEGER NOT NULL,
                end_line INTEGER NOT NULL
            );
            CREATE INDEX function_name ON functions (name);
            CREATE INDEX function_qualified_name ON functions (qualified_name);
            """
        )
        database.execute("INSERT INTO snapshot VALUES (?, ?, ?)", (SCHEMA_VERSION, commit_sha, len(chunks)))
        database.executemany(
            "INSERT INTO functions VALUES (?, ?, ?, ?, ?, ?)",
            (
                (index, chunk.path.encode("utf-8", "surrogatepass"), chunk.function.name,
                 chunk.function.qualified_name, chunk.function.start_line, chunk.function.end_line)
                for index, chunk in enumerate(chunks)
            ),
        )


@contextmanager
def open_catalog(directory: Path) -> Iterator[sqlite3.Connection]:
    uri = (directory / CATALOG).resolve().as_uri()
    with closing(sqlite3.connect(f"{uri}?mode=ro", uri=True)) as database:
        database.row_factory = sqlite3.Row
        yield database


def exact_symbol_ids(database: sqlite3.Connection, name: str) -> set[int]:
    if not all(part.isidentifier() for part in name.split(".")):
        return set()
    return {
        row["id"] for row in database.execute(
            "SELECT id FROM functions WHERE name = ? OR qualified_name = ?", (name, name)
        )
    }
