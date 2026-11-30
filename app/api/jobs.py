"""Track background indexing jobs in the API's local SQLite catalog."""

import logging
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from app.ingestion import IngestionError
from app.retrieval.search import index_repository

logger = logging.getLogger(__name__)
MAX_ACTIVE_JOBS = 8


class QueueFullError(Exception):
    """The server has reached its indexing queue limit."""


@dataclass(frozen=True)
class Job:
    id: str
    repository_url: str
    status: str
    commit_sha: str | None = None
    function_count: int | None = None
    error: str | None = None


class JobStore:
    def __init__(self, index_dir: Path):
        self.index_dir = index_dir.resolve()
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.index_dir / "api-jobs.sqlite3"
        with closing(self._connect()) as database, database:
            database.execute(
                """
                CREATE TABLE IF NOT EXISTS indexing_jobs (
                    id TEXT PRIMARY KEY,
                    repository_url TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('queued', 'indexing', 'ready', 'failed')),
                    commit_sha TEXT,
                    function_count INTEGER,
                    error TEXT
                )
                """
            )
            self._fail_interrupted(database)
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="altas-index")

    def _connect(self) -> sqlite3.Connection:
        database = sqlite3.connect(self.path)
        database.row_factory = sqlite3.Row
        return database

    def _fail_interrupted(self, database: sqlite3.Connection) -> None:
        database.execute(
            """
            UPDATE indexing_jobs SET status = 'failed', error = 'Indexing was interrupted. Submit the repository again.'
            WHERE status IN ('queued', 'indexing')
            """
        )

    def close(self) -> None:
        self.executor.shutdown(cancel_futures=True)
        with closing(self._connect()) as database, database:
            self._fail_interrupted(database)

    def get(self, job_id: str) -> Job | None:
        with closing(self._connect()) as database:
            row = database.execute("SELECT * FROM indexing_jobs WHERE id = ?", (job_id,)).fetchone()
        return Job(**dict(row)) if row is not None else None

    def submit(self, repository_url: str) -> Job:
        with closing(self._connect()) as database, database:
            database.execute("BEGIN IMMEDIATE")
            active = database.execute(
                "SELECT * FROM indexing_jobs WHERE status IN ('queued', 'indexing')"
            ).fetchall()
            for row in active:
                if row["repository_url"] == repository_url:
                    return Job(**dict(row))
            if len(active) >= MAX_ACTIVE_JOBS:
                raise QueueFullError
            job = Job(uuid4().hex, repository_url, "queued")
            database.execute(
                "INSERT INTO indexing_jobs (id, repository_url, status) VALUES (?, ?, ?)",
                (job.id, job.repository_url, job.status),
            )
        self.executor.submit(self._index, job)
        return job

    def _index(self, job: Job) -> None:
        with closing(self._connect()) as database, database:
            database.execute("UPDATE indexing_jobs SET status = 'indexing' WHERE id = ?", (job.id,))

        try:
            result = index_repository(job.repository_url, index_dir=self.index_dir, public_github=True)
        except IngestionError as error:
            self._fail(job.id, str(error))
        except Exception:
            logger.exception("Index build failed for %s", job.id)
            self._fail(job.id, "Could not build the repository index.")
        else:
            with closing(self._connect()) as database, database:
                database.execute(
                    """
                    UPDATE indexing_jobs SET status = 'ready', commit_sha = ?, function_count = ? WHERE id = ?
                    """,
                    (result.commit_sha, result.function_count, job.id),
                )

    def _fail(self, job_id: str, message: str) -> None:
        with closing(self._connect()) as database, database:
            database.execute(
                "UPDATE indexing_jobs SET status = 'failed', error = ? WHERE id = ?", (message, job_id)
            )
