"""Create searchable function chunks from Python source blobs."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from .python_ast import Function, decode_python, parse_python


@dataclass(frozen=True)
class FunctionChunk:
    path: str
    function: Function
    source: str


def function_chunks(sources: Iterable[tuple[str, bytes]]) -> Iterator[FunctionChunk]:
    for path, content in sources:
        parsed = parse_python(path, content)
        if not parsed.functions:
            continue
        # Python AST lines use universal newlines. Split only on those newlines.
        lines = decode_python(content).split("\n")
        for function in parsed.functions:
            snippet = "\n".join(lines[function.start_line - 1:function.end_line])
            yield FunctionChunk(path, function, snippet)
