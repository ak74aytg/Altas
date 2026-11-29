"""Extract Python definitions and imports with inclusive source line ranges."""

import ast
import io
import tokenize
from bisect import bisect_right
from dataclasses import dataclass, field


@dataclass
class SourceRange:
    start_line: int
    end_line: int


@dataclass
class Definition(SourceRange):
    name: str
    qualified_name: str
    definition_line: int


@dataclass
class Function(Definition):
    is_async: bool


@dataclass
class Alias:
    name: str
    asname: str | None


@dataclass
class Import(SourceRange):
    kind: str
    scope: str | None
    module: str | None
    level: int
    names: list[Alias]


@dataclass
class ParseError:
    message: str
    line: int | None = None
    column: int | None = None


@dataclass
class PythonFile:
    path: str
    functions: list[Function] = field(default_factory=list)
    classes: list[Definition] = field(default_factory=list)
    imports: list[Import] = field(default_factory=list)
    error: ParseError | None = None


def decode_python(content: bytes) -> str:
    """Decode a source blob using its Python encoding cookie and universal newlines."""
    normalized = content.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    header = io.BytesIO(normalized)

    def read_header_line() -> bytes:
        # A comment before the cookie can contain bytes in the declared encoding.
        return header.readline().decode("utf-8", errors="replace").encode("utf-8")

    encoding, _ = tokenize.detect_encoding(read_header_line)
    return normalized.decode(encoding)


def _decorator_lines(content: bytes) -> list[int]:
    """Find decorator markers, including those above a parenthesized expression."""
    source = io.StringIO(decode_python(content))
    lines: list[int] = []
    statement_start = True
    for token in tokenize.generate_tokens(source.readline):
        if token.type == tokenize.NEWLINE:
            statement_start = True
        elif token.type not in (tokenize.INDENT, tokenize.DEDENT, tokenize.NL, tokenize.COMMENT):
            if statement_start and token.type == tokenize.OP and token.string == "@":
                lines.append(token.start[0])
            statement_start = False
    return lines


class _Extractor(ast.NodeVisitor):
    def __init__(self, result: PythonFile, content: bytes) -> None:
        self.result = result
        self.content = content
        self.decorator_lines: list[int] | None = None
        self.scope: list[str] = []

    def _definition(self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> None:
        start_line = node.lineno
        if node.decorator_list:
            if self.decorator_lines is None:
                self.decorator_lines = _decorator_lines(self.content)
            expression_line = node.decorator_list[0].lineno
            decorator_index = bisect_right(self.decorator_lines, expression_line) - 1
            start_line = self.decorator_lines[decorator_index]

        self.scope.append(node.name)
        definition = Definition(start_line, node.end_lineno, node.name, ".".join(self.scope), node.lineno)
        if isinstance(node, ast.ClassDef):
            self.result.classes.append(definition)
        else:
            self.result.functions.append(
                Function(**vars(definition), is_async=isinstance(node, ast.AsyncFunctionDef))
            )
        for statement in node.body:
            self.visit(statement)
        self.scope.pop()

    visit_FunctionDef = _definition
    visit_AsyncFunctionDef = _definition
    visit_ClassDef = _definition

    def visit_Import(self, node: ast.Import | ast.ImportFrom) -> None:
        from_import = isinstance(node, ast.ImportFrom)
        self.result.imports.append(
            Import(
                start_line=node.lineno,
                end_line=node.end_lineno,
                kind="from" if from_import else "import",
                scope=".".join(self.scope) or None,
                module=node.module if from_import else None,
                level=node.level if from_import else 0,
                names=[Alias(alias.name, alias.asname) for alias in node.names],
            )
        )

    visit_ImportFrom = visit_Import


def parse_python(path: str, content: bytes) -> PythonFile:
    """Parse a source blob according to its Python encoding declaration."""
    result = PythonFile(path)
    try:
        tree = ast.parse(content, filename=path)
        _Extractor(result, content).visit(tree)
    except SyntaxError as error:
        return PythonFile(path, error=ParseError(error.msg, error.lineno, error.offset))
    except (UnicodeError, RecursionError, tokenize.TokenError) as error:
        return PythonFile(path, error=ParseError(str(error)))
    return result
