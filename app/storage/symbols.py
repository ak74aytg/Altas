"""SQLite catalog for language-aware code chunks."""

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from pathlib import Path

from app.ingestion.chunks import CodeChunk

CATALOG = "symbols.sqlite3"
SCHEMA_VERSION = 2


def write_catalog(directory: Path, commit_sha: str, chunks: Sequence[CodeChunk]) -> None:
    with closing(sqlite3.connect(directory / CATALOG)) as database, database:
        database.executescript(
            """
            CREATE TABLE snapshot (version INTEGER, commit_sha TEXT, chunk_count INTEGER);
            CREATE TABLE chunks (
                id INTEGER PRIMARY KEY,
                path BLOB NOT NULL,
                language TEXT NOT NULL,
                start_line INTEGER NOT NULL,
                end_line INTEGER NOT NULL
            );
            """
        )
        database.execute("INSERT INTO snapshot VALUES (?, ?, ?)", (SCHEMA_VERSION, commit_sha, len(chunks)))
        database.executemany(
            "INSERT INTO chunks VALUES (?, ?, ?, ?, ?)",
            (
                (index, chunk.path.encode("utf-8", "surrogatepass"), chunk.language,
                 chunk.start_line, chunk.end_line)
                for index, chunk in enumerate(chunks)
            ),
        )

@contextmanager
def open_catalog(directory: Path) -> Iterator[sqlite3.Connection]:
    uri = (directory / CATALOG).resolve().as_uri()
    with closing(sqlite3.connect(f"{uri}?mode=ro", uri=True)) as database:
        database.row_factory = sqlite3.Row
        yield database
