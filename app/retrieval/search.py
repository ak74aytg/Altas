"""Index Git commits and return ranked references into indexed Python source."""

import errno
import re
import sqlite3
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from urllib.request import url2pathname

from app.ingestion.chunks import function_chunks
from app.ingestion.repository import open_repository
from app.storage.search_indexes import lexical_ids, semantic_ids, source_documents, write_search_indexes
from app.storage.symbols import SCHEMA_VERSION, exact_symbol_ids, open_catalog, write_catalog

DEFAULT_INDEX_DIR = Path(".altas")
COMMIT_SHA = re.compile(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}")
RRF_CONSTANT = 60


class SearchError(Exception):
    """The requested index could not be built or searched."""


@dataclass(frozen=True)
class IndexedCommit:
    commit_sha: str
    function_count: int


@dataclass(frozen=True)
class FunctionReference:
    path: str
    name: str
    qualified_name: str
    start_line: int
    end_line: int
    exact_match: bool
    score: float


@dataclass(frozen=True)
class SearchResults:
    commit_sha: str
    results: list[FunctionReference]


@dataclass(frozen=True)
class FunctionEvidence:
    reference: FunctionReference
    source: str


def _index_path(index_dir: Path, repository: str, commit_sha: str) -> Path:
    identity = repository
    if repository.startswith("file://"):
        url = urlsplit(repository)
        if url.netloc in ("", "localhost"):
            identity = Path(url2pathname(url.path)).resolve().as_uri()
    elif ":" not in repository.partition("/")[0] or Path(repository).drive:
        identity = Path(repository).resolve().as_uri()
    repository_key = sha256(identity.encode("utf-8", "surrogatepass")).hexdigest()
    return index_dir.resolve() / repository_key / commit_sha


def _load_snapshot(database: sqlite3.Connection, commit_sha: str) -> IndexedCommit:
    snapshot = database.execute("SELECT version, commit_sha, function_count FROM snapshot").fetchone()
    if snapshot is None or snapshot["version"] != SCHEMA_VERSION or snapshot["commit_sha"] != commit_sha:
        raise SearchError(f"The index for {commit_sha} is incompatible or incomplete.")
    return IndexedCommit(commit_sha, snapshot["function_count"])


def index_repository(
    repository: str, ref: str | None = None, *, index_dir: Path = DEFAULT_INDEX_DIR, public_github: bool = False
) -> IndexedCommit:
    """Build a persistent index for the revision and publish it once complete."""
    with open_repository(repository, ref, public_github=public_github) as (commit_sha, sources):
        target = _index_path(index_dir, repository, commit_sha)
        if target.exists():
            with open_catalog(target) as database:
                return _load_snapshot(database, commit_sha)
        chunks = list(function_chunks(sources))

    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".build-", dir=target.parent) as temporary:
        staging = Path(temporary) / "index"
        staging.mkdir()
        if chunks:
            write_search_indexes(staging, commit_sha, chunks)
        write_catalog(staging, commit_sha, chunks)
        try:
            staging.rename(target)
        except OSError as error:
            if error.errno not in (errno.EEXIST, errno.ENOTEMPTY) or not target.is_dir():
                raise
            # Another indexer published this commit while this one was building it.
            with open_catalog(target) as database:
                return _load_snapshot(database, commit_sha)
    return IndexedCommit(commit_sha, len(chunks))


def _fuse_rankings(*rankings: list[int]) -> dict[int, float]:
    scores: dict[int, float] = defaultdict(float)
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] += 1 / (RRF_CONSTANT + rank)
    return scores


def _rank_functions(
    repository: str,
    commit_sha: str,
    query: str,
    *,
    index_dir: Path,
    limit: int,
    exact: bool,
) -> tuple[Path, str, dict[int, FunctionReference]]:
    if not COMMIT_SHA.fullmatch(commit_sha):
        raise SearchError("Use the full commit SHA returned by the index command.")
    if not query.strip() or limit < 1:
        raise SearchError("Provide a search query and a positive result limit.")
    commit_sha = commit_sha.lower()
    query = query.strip()
    target = _index_path(index_dir, repository, commit_sha)
    if not target.is_dir():
        raise SearchError(f"Commit {commit_sha} is not indexed for this repository.")

    with open_catalog(target) as database:
        snapshot = _load_snapshot(database, commit_sha)
        symbol = unicodedata.normalize("NFKC", query.strip("`").removesuffix("()"))
        exact_ids = exact_symbol_ids(database, symbol)
        scores = {}
        if snapshot.function_count and not exact:
            candidates = min(snapshot.function_count, max(50, limit * 5))
            scores = _fuse_rankings(
                lexical_ids(target, query, candidates),
                semantic_ids(target, commit_sha, query, candidates),
            )
        ranked = sorted(
            exact_ids | scores.keys(), key=lambda item: (item not in exact_ids, -scores.get(item, 0.0), item)
        )
        results = {}
        for chunk_id in ranked[:limit]:
            row = database.execute("SELECT * FROM functions WHERE id = ?", (chunk_id,)).fetchone()
            if row is None:
                raise SearchError(f"The search indexes for {commit_sha} disagree with the symbol catalog.")
            results[chunk_id] = FunctionReference(
                path=row["path"].decode("utf-8", "surrogatepass"),
                name=row["name"],
                qualified_name=row["qualified_name"],
                start_line=row["start_line"],
                end_line=row["end_line"],
                exact_match=chunk_id in exact_ids,
                score=scores.get(chunk_id, 0.0),
            )
    return target, commit_sha, results


def search_functions(
    repository: str,
    commit_sha: str,
    query: str,
    *,
    index_dir: Path = DEFAULT_INDEX_DIR,
    limit: int = 10,
    exact: bool = False,
) -> SearchResults:
    """Return exact or hybrid search results from a single indexed Git commit."""
    _, commit_sha, ranked = _rank_functions(repository, commit_sha, query, index_dir=index_dir, limit=limit, exact=exact)
    return SearchResults(commit_sha, list(ranked.values()))


def search_evidence(
    repository: str, commit_sha: str, query: str, *, index_dir: Path = DEFAULT_INDEX_DIR, limit: int = 6
) -> tuple[str, list[FunctionEvidence]]:
    """Return ranked references together with their original indexed source."""
    target, commit_sha, ranked = _rank_functions(
        repository, commit_sha, query, index_dir=index_dir, limit=limit, exact=False
    )
    if not ranked:
        return commit_sha, []
    documents = source_documents(target, commit_sha, list(ranked))
    if documents.keys() != ranked.keys():
        raise SearchError(f"The indexed sources for {commit_sha} disagree with the symbol catalog.")
    return commit_sha, [FunctionEvidence(reference, documents[chunk_id]) for chunk_id, reference in ranked.items()]
