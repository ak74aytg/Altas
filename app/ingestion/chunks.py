"""Create language-aware code chunks with Chonkie's Tree-sitter chunker."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import lru_cache
from pathlib import PurePosixPath

from tree_sitter_language_pack import detect_language as detect_language_from_path


CHUNK_SIZE = 128


@dataclass(frozen=True)
class CodeChunk:
    path: str
    language: str
    ordinal: int
    start_line: int
    end_line: int
    source: str


@lru_cache(maxsize=64)
def _code_chunker(language: str):
    from chonkie import CodeChunker

    return CodeChunker(language=language, tokenizer="word", chunk_size=CHUNK_SIZE)


def _decode_source(path: str, content: bytes) -> str:
    return content.decode("utf-8-sig")



def code_chunks(sources: Iterable[tuple[str, bytes]]) -> Iterator[CodeChunk]:
    """Split tracked source files using the Tree-sitter grammar for each path."""
    for path, content in sources:
        language = detect_language_from_path(path)
        if language is None:
            continue
        try:
            source = _decode_source(path, content)
        except UnicodeDecodeError:
            continue
        if not source.strip():
            continue

        chunks = _code_chunker(language).chunk(source)
        source_bytes = source.encode("utf-8")
        for ordinal, chunk in enumerate(chunks):
            start_byte = max(0, min(chunk.start_index, len(source_bytes)))
            end_byte = max(start_byte, min(chunk.end_index, len(source_bytes)))
            start_line = source_bytes[:start_byte].count(b"\n") + 1
            chunk_bytes = source_bytes[start_byte:end_byte]
            line_count = chunk_bytes.count(b"\n")
            if chunk_bytes and chunk_bytes.endswith(b"\n"):
                line_count -= 1
            end_line = max(start_line, start_line + line_count)
            yield CodeChunk(
                path=path,
                language=language,
                ordinal=ordinal,
                start_line=start_line,
                end_line=end_line,
                source=chunk.text,
            )
