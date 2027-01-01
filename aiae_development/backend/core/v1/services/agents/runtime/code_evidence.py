"""Resolve a review citation inside the body of one executable test.

Python comparisons use complete statements. Native test runners share a
token scanner with the assertion index to exclude comments and literals.
"""

import ast
import re
from collections.abc import Iterator

CALL_TOKENS = re.compile(
    r"/\*.*?\*/|//[^\n]*|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'"
    r"|`(?:\\.|[^`\\])*`|[()]",
    re.S,
)


def native_test_call_end(source: str, start: int, stop: int) -> int | None:
    """Close a named test() call without reading trailing helpers or sibling tests."""
    depth = 1  # The test declaration already consumed the call opener and title.
    for token in CALL_TOKENS.finditer(source, start, stop):
        if token[0] == "(":
            depth += 1
        elif token[0] == ")":
            depth -= 1
            if depth == 0:
                return token.start()
    return None


_ASSERT_CALL = re.compile(r"(?<![\w$.])(?:assert|expect|check)(?:\.\w+)*\s*\(")
_HELPER_CALL = re.compile(
    r"(?:^|(?<=[;{}]))[ \t]*(?P<call>(?:await\s+)?[A-Za-z_$][\w$]*(?:\.[\w$]+)*\s*\()",
    re.M,
)


def visible_native_code(body: str) -> str:
    """Mask comments and strings while keeping original character offsets."""
    return CALL_TOKENS.sub(
        lambda token: token[0] if token[0] in ("(", ")") else " " * len(token[0]),
        body,
    )


def _native_calls(body: str, pattern: re.Pattern[str]) -> Iterator[str]:
    """Keep the complete invocation and chained matchers, skipping quoted code."""
    visible = visible_native_code(body)
    for match in pattern.finditer(visible):
        end = native_test_call_end(body, match.end(), len(body))
        if end is None:
            continue
        # Include the matcher when the runner uses expect(value).toEqual(...).
        while method := re.compile(r"(?:\.\w+)+\s*\(").match(visible, end + 1):
            stop = native_test_call_end(body, method.end(), len(body))
            if stop is None:
                break
            end = stop
        yield body[match.start(match.lastindex or 0) : end + 1]


def native_assertions(body: str) -> Iterator[str]:
    """Index only assertion calls, leaving ordinary helpers for explicit quotes."""
    return _native_calls(body, _ASSERT_CALL)


def matches_scoped_quote(path: str, quote: str, source: str) -> bool:
    """Bind code evidence to its case while tolerating Python formatting changes."""
    if not quote.strip():
        return False
    if not path.endswith(".py"):
        call = quote.strip().removesuffix(";")
        return call in native_assertions(source) or call in _native_calls(
            source, _HELPER_CALL
        )

    def parse_statements(content: str) -> list[ast.stmt]:
        """Parse an indented test body without changing multiline string values."""
        try:
            return ast.parse(content).body
        except IndentationError:
            wrapper = ast.parse("def _citation_scope():\n" + content)
            return wrapper.body[0].body

    try:
        quoted = parse_statements(quote)
        original = ast.Module(body=parse_statements(source), type_ignores=[])
    except SyntaxError, ValueError:
        return False
    if not quoted or any(
        isinstance(
            item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Pass)
        )
        or (
            isinstance(item, ast.Expr)
            and not isinstance(item.value, (ast.Call, ast.Await))
        )
        for item in quoted
    ):
        return False
    expected = [ast.dump(statement) for statement in quoted]
    pending = [original]
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        pending.extend(ast.iter_child_nodes(node))
        for _, value in ast.iter_fields(node):
            if (
                not isinstance(value, list)
                or not value
                or not all(isinstance(statement, ast.stmt) for statement in value)
            ):
                continue
            statements = [ast.dump(statement) for statement in value]
            if any(
                statements[index : index + len(expected)] == expected
                for index in range(len(statements) - len(expected) + 1)
            ):
                return True
    return False
