"""Clone a Git repository and read tracked source files from one commit."""

import os
import re
import subprocess
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from http.client import HTTPException, HTTPSConnection
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from langchain_community.document_loaders.generic import GenericLoader
from langchain_core.document_loaders import BaseBlobParser
from langchain_core.documents import Document
from tree_sitter_language_pack import detect_language as detect_language_from_path



# Documentation outranked source code in retrieval, so Markdown files are not indexed.
EXCLUDED_LANGUAGES = frozenset({"markdown"})


class IngestionError(Exception):
    """A repository could not be acquired or read."""



class _SourceBlobParser(BaseBlobParser):
    """Preserve source bytes while adapting files to LangChain documents."""

    def lazy_parse(self, blob):
        source = blob.as_bytes().decode("utf-8", errors="surrogateescape")
        yield Document(page_content=source, metadata={"source": blob.source})


GITHUB_URL = re.compile(
    r"https://github\.com/([a-z0-9][a-z0-9-]{0,38})/([a-z0-9_.-]{1,104})/?",
    re.IGNORECASE | re.ASCII,
)


def normalize_github_url(url: str) -> str:
    """Accept a GitHub repository root and return its canonical HTTPS URL."""
    match = GITHUB_URL.fullmatch(url.strip())
    if match:
        owner, name = match.groups()
        name = name.lower().removesuffix(".git")
        if name not in ("", ".", "..") and not name.endswith(".git") and len(name) <= 100:
            return f"https://github.com/{owner.lower()}/{name}"
    raise ValueError("Use a GitHub repository URL such as https://github.com/owner/repo.")


def _git(
    args: list[str], error_message: str, *, env: dict[str, str] | None = None, timeout: int | None = None
) -> bytes:
    try:
        return subprocess.run(
            ["git", *args], check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env=env if env is not None else _git_env(), timeout=timeout,
        ).stdout
    except FileNotFoundError as error:
        raise IngestionError("Git is required and could not be found on PATH.") from error
    except subprocess.TimeoutExpired as error:
        raise IngestionError("Repository download timed out.") from error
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


def _clone_public_github(url: str, destination: Path) -> None:
    """Shallow-clone the default branch after GitHub confirms anonymous access."""
    path = url.removeprefix("https://github.com")
    with closing(HTTPSConnection("github.com", timeout=15)) as connection:
        try:
            connection.request("GET", f"{path}.git/info/refs?service=git-upload-pack")
            with connection.getresponse() as response:
                advertised = (
                    response.status == 200
                    and response.headers.get_content_type() == "application/x-git-upload-pack-advertisement"
                )
        except (OSError, HTTPException) as error:
            raise IngestionError("Could not connect to GitHub.") from error
    if not advertised:
        raise IngestionError(
            "GitHub did not advertise this repository for anonymous access. Check the public repository URL."
        )

    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(
        GIT_ALLOW_PROTOCOL="https",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_TERMINAL_PROMPT="0",
    )
    _git(
        ["-c", "core.askPass=", "-c", "credential.helper=", "-c", "http.followRedirects=false",
         "clone", "--depth=1", "--no-tags", "--template=", "--", f"{url}.git", str(destination)],
        "Could not clone the public GitHub repository.",
        env=env,
        timeout=180,
    )


def _source_paths(repository: Path, commit_sha: str) -> Iterator[str]:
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
        language = detect_language_from_path(path)
        if language is not None and language not in EXCLUDED_LANGUAGES:
            yield path


def _source_files(repository: Path, commit_sha: str) -> Iterator[tuple[str, bytes]]:
    parser = _SourceBlobParser()
    for path in _source_paths(repository, commit_sha):
        try:
            documents = GenericLoader.from_filesystem(
                repository / path,
                parser=parser,
            ).load()
        except (OSError, ValueError) as error:
            raise IngestionError(f"Could not read source file {path!r}.") from error
        if len(documents) != 1:
            raise IngestionError(f"Expected one source document for {path!r}.")
        # Reverse the parser's surrogateescape decode so existing Python encoding
        # cookie handling continues to receive the original bytes.
        yield path, documents[0].page_content.encode("utf-8", errors="surrogateescape")


@contextmanager
def open_repository(
    repository_url: str, ref: str | None = None, *, public_github: bool = False
) -> Iterator[tuple[str, Iterator[tuple[str, bytes]]]]:
    """Yield a pinned commit and its tracked Tree-sitter-supported source files."""
    if not repository_url or "\0" in repository_url:
        raise IngestionError("A valid Git repository URL or local path is required.")
    if ref is not None and (not ref or "\0" in ref):
        raise IngestionError("A valid Git ref is required.")

    with TemporaryDirectory(prefix="altas-") as temporary_dir:
        clone = Path(temporary_dir) / "repo"
        if public_github:
            if ref is not None:
                raise IngestionError("Public GitHub indexing uses the default branch.")
            _clone_public_github(normalize_github_url(repository_url), clone)
        else:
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

        yield commit_sha, _source_files(clone, commit_sha)

