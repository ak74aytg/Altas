"""Clone a Git repository and extract Python metadata from one commit."""

import os
import subprocess
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from .python_ast import PythonFile, parse_python


class IngestionError(Exception):
    """A repository could not be acquired or read."""


@dataclass
class RepositorySnapshot:
    commit_sha: str
    files: list[PythonFile]


def _git_env() -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        GIT_ALLOW_PROTOCOL="file:git:http:https:ssh",
        GIT_NO_REPLACE_OBJECTS="1",
        GIT_TERMINAL_PROMPT="0",
    )
    return env


def _git(args: list[str], error_message: str) -> bytes:
    try:
        return subprocess.run(
            ["git", *args], check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=_git_env()
        ).stdout
    except FileNotFoundError as error:
        raise IngestionError("Git is required and could not be found on PATH.") from error
    except (OSError, subprocess.CalledProcessError) as error:
        raise IngestionError(error_message) from error


def _python_entries(repo: list[str], commit_sha: str) -> Iterator[tuple[str, bytes]]:
    tree = _git([*repo, "ls-tree", "-r", "-z", commit_sha], "Could not list files in the selected commit.")
    for entry in tree.split(b"\0"):
        if not entry:
            continue
        metadata, raw_path = entry.split(b"\t", 1)
        mode, _, object_id = metadata.split()
        if mode not in (b"100644", b"100755"):
            continue
        path = os.fsdecode(raw_path)
        if PurePosixPath(path).suffix in (".py", ".pyi"):
            yield path, object_id


def _python_sources(repo: list[str], commit_sha: str) -> Iterator[tuple[str, bytes]]:
    entries = _python_entries(repo, commit_sha)
    try:
        with subprocess.Popen(
            ["git", *repo, "cat-file", "--batch"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=_git_env(),
        ) as process:
            with process.stdin as requests, process.stdout as responses:
                for path, object_id in entries:
                    requests.write(object_id + b"\n")
                    requests.flush()
                    header = responses.readline().split()
                    if len(header) != 3 or header[:2] != [object_id, b"blob"]:
                        raise IngestionError(f"Could not read Python source {path!r}.")
                    size = int(header[2])
                    content = responses.read(size)
                    if len(content) != size or responses.read(1) != b"\n":
                        raise IngestionError(f"Git returned an incomplete blob for {path!r}.")
                    yield path, content
            if process.wait():
                raise IngestionError("Git failed while reading Python source files.")
    except OSError as error:
        raise IngestionError("Could not read Python source files from Git.") from error


@contextmanager
def open_repository(
    repository_url: str, ref: str | None = None
) -> Iterator[tuple[str, Iterator[tuple[str, bytes]]]]:
    """Yield a pinned commit and its tracked Python sources while the clone is open."""
    if not repository_url or "\0" in repository_url:
        raise IngestionError("A valid Git repository URL or local path is required.")
    if ref is not None and (not ref or "\0" in ref):
        raise IngestionError("A valid Git ref is required.")

    with TemporaryDirectory(prefix="altas-") as temporary_dir:
        clone = Path(temporary_dir) / "repo.git"
        _git(
            ["clone", "--bare", "--no-local", "--template=", "--", repository_url, str(clone)],
            "Could not clone the repository. Check its URL and access permissions.",
        )
        repo = ["--git-dir", str(clone)]
        revision = ref if ref is not None else "HEAD"
        resolution_error = f"Could not resolve {revision!r} to a commit in the cloned repository."
        commit_sha = _git(
            [*repo, "rev-parse", "--verify", "--end-of-options", f"{revision}^{{commit}}"],
            resolution_error,
        ).decode("ascii").strip()
        if _git([*repo, "cat-file", "-t", commit_sha], resolution_error).strip() != b"commit":
            raise IngestionError(resolution_error)

        with closing(_python_sources(repo, commit_sha)) as sources:
            yield commit_sha, sources


def ingest_repository(repository_url: str, ref: str | None = None) -> RepositorySnapshot:
    """Analyze tracked .py and .pyi files at HEAD or a selected Git ref."""
    with open_repository(repository_url, ref) as (commit_sha, sources):
        return RepositorySnapshot(commit_sha, [parse_python(path, content) for path, content in sources])
