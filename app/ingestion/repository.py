"""Clone a Git repository and read tracked Python files from one commit."""

import os
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from langchain_community.document_loaders.generic import GenericLoader
from langchain_core.document_loaders import BaseBlobParser
from langchain_core.documents import Document

from .python_ast import PythonFile, parse_python


class IngestionError(Exception):
    """A repository could not be acquired or read."""


@dataclass
class RepositorySnapshot:
    commit_sha: str
    files: list[PythonFile]


class _SourceBlobParser(BaseBlobParser):
    """Preserve source bytes while adapting files to LangChain documents."""

    def lazy_parse(self, blob):
        source = blob.as_bytes().decode("utf-8", errors="surrogateescape")
        yield Document(page_content=source, metadata={"source": blob.source})


def _git(args: list[str], error_message: str) -> bytes:
    try:
        return subprocess.run(
            ["git", *args], check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=_git_env()
        ).stdout
    except FileNotFoundError as error:
        raise IngestionError("Git is required and could not be found on PATH.") from error
    except (OSError, subprocess.CalledProcessError) as error:
        raise IngestionError(error_message) from error


def _git_env() -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        GIT_ALLOW_PROTOCOL="file:git:http:https:ssh",
        GIT_NO_REPLACE_OBJECTS="1",
        GIT_TERMINAL_PROMPT="0",
    )
    return env


def _python_paths(repository: Path, commit_sha: str) -> Iterator[str]:
    tree = _git(
        ["-C", str(repository), "ls-tree", "-r", "-z", commit_sha],
        "Could not list files in the selected commit.",
    )
    for entry in tree.split(b"\0"):
        if not entry:
            continue
        metadata, raw_path = entry.split(b"\t", 1)
        mode, _, _ = metadata.split()
        if mode not in (b"100644", b"100755"):
            continue
        path = os.fsdecode(raw_path)
        if PurePosixPath(path).suffix in (".py", ".pyi"):
            yield path


def _python_sources(repository: Path, commit_sha: str) -> Iterator[tuple[str, bytes]]:
    parser = _SourceBlobParser()
    for path in _python_paths(repository, commit_sha):
        try:
            documents = GenericLoader.from_filesystem(
                repository / path,
                parser=parser,
            ).load()
        except (OSError, ValueError) as error:
            raise IngestionError(f"Could not read Python source {path!r}.") from error
        if len(documents) != 1:
            raise IngestionError(f"Expected one source document for {path!r}.")
        # Reverse the parser's surrogateescape decode so existing Python encoding
        # cookie handling continues to receive the original bytes.
        yield path, documents[0].page_content.encode("utf-8", errors="surrogateescape")


@contextmanager
def open_repository(
    repository_url: str, ref: str | None = None
) -> Iterator[tuple[str, Iterator[tuple[str, bytes]]]]:
    """Yield a pinned commit and its tracked Python sources from a temporary checkout."""
    if not repository_url or "\0" in repository_url:
        raise IngestionError("A valid Git repository URL or local path is required.")
    if ref is not None and (not ref or "\0" in ref):
        raise IngestionError("A valid Git ref is required.")

    with TemporaryDirectory(prefix="altas-") as temporary_dir:
        clone = Path(temporary_dir) / "repo"
        _git(
            ["clone", "--", repository_url, str(clone)],
            "Could not clone the repository. Check its URL and access permissions.",
        )
        revision = ref if ref is not None else "HEAD"
        resolution_error = f"Could not resolve {revision!r} to a commit in the cloned repository."
        commit_sha = _git(
            ["-C", str(clone), "rev-parse", "--verify", "--end-of-options", f"{revision}^{{commit}}"],
            resolution_error,
        ).decode("ascii").strip()
        if _git(["-C", str(clone), "cat-file", "-t", commit_sha], resolution_error).strip() != b"commit":
            raise IngestionError(resolution_error)
        _git(
            ["-C", str(clone), "checkout", "--detach", commit_sha],
            f"Could not check out commit {commit_sha}.",
        )

        yield commit_sha, _python_sources(clone, commit_sha)


def ingest_repository(repository_url: str, ref: str | None = None) -> RepositorySnapshot:
    """Analyze tracked .py and .pyi files at HEAD or a selected Git ref."""
    with open_repository(repository_url, ref) as (commit_sha, sources):
        return RepositorySnapshot(commit_sha, [parse_python(path, content) for path, content in sources])
