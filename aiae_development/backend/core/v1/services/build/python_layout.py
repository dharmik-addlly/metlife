"""Normalize long Python string literals without changing the executable AST.

Reparse the rewritten module before accepting a layout change.
"""

import ast
import io
import tokenize
import unicodedata
from textwrap import TextWrapper

from core.v1.services.build.schemas import BuildProject

_LINE_LIMIT = 88


def _columns(text: str) -> int:
    """Account for full-width glyphs before the native Ruff gate."""
    if text.isascii():
        return len(text)
    return len(text) + sum(unicodedata.east_asian_width(c) in "WF" for c in text)


def _wide_parts(value: str, width: int) -> list[str]:
    """Budget for the escaped literal, including CJK text without spaces."""
    parts = []
    start = 0
    for index in range(len(value)):
        if index - start > width or _columns(repr(value[start : index + 1])) > width:
            parts.append(value[start:index])
            start = index
    parts.append(value[start:])
    return parts


def _split_formatted(node: ast.JoinedStr, line: str) -> tuple[int, int, str] | None:
    """Split at field boundaries only. Never move comments or cut expressions."""
    if node.end_lineno != node.lineno or not 2 <= len(node.values) <= 32:
        return None
    raw = line.encode()
    literal = raw[node.col_offset : node.end_col_offset].decode()
    if not literal.startswith(('f"', "f'")) or "#" in literal:
        return None
    indent = line[: len(line) - len(line.lstrip())]
    padding = indent + "    "
    width = _LINE_LIMIT - len(padding)
    if len(literal) > 2 * width:
        return None

    def part(values: list[ast.expr]) -> str:
        """Avoid an unused f-prefix on fragments without a replacement field."""
        if len(values) == 1 and isinstance(values[0], ast.Constant):
            return repr(values[0].value)
        return ast.unparse(ast.JoinedStr(values=values))

    for index in range(1, len(node.values)):
        left = part(node.values[:index])
        if _columns(left) > width:
            break
        right = part(node.values[index:])
        if _columns(right) <= width:
            start = len(raw[: node.col_offset].decode())
            wrapped = f"(\n{padding}{left}\n{padding}{right}\n{indent})"
            return start, start + len(literal), wrapped
    return None


def wrap_long_python_strings(source: str) -> str:
    """Wrap literals only when the parsed program stays exactly the same."""
    lines = source.splitlines(keepends=True)
    long_rows = {
        i
        for i, line in enumerate(lines, 1)
        if _columns(line.rstrip("\r\n")) > _LINE_LIMIT
    }
    if not long_rows:
        return source
    try:
        tree = ast.parse(source, type_comments=True)
        original = ast.dump(tree)
        edits = {}
        adjacent = set()
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and node.end_lineno != node.lineno
            ):
                adjacent.update((node.lineno, node.end_lineno))
            if (
                isinstance(node, ast.JoinedStr)
                and node.lineno in long_rows
                and node.lineno not in edits
                and (edit := _split_formatted(node, lines[node.lineno - 1]))
            ):
                edits[node.lineno] = edit
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            row, start = token.start
            end_row, end = token.end
            if (
                token.type != tokenize.STRING
                or row != end_row
                or row not in long_rows
                or not token.string.startswith(("'", '"'))
                or token.string.startswith(("'''", '"""'))
                or row in edits
            ):
                continue
            value = ast.literal_eval(token.string)
            if not isinstance(value, str) or not value.isprintable():
                continue
            indent = lines[row - 1][
                : len(lines[row - 1]) - len(lines[row - 1].lstrip())
            ]
            if row in adjacent:
                # A parenthesized piece next to another literal can become a
                # call. Retain implicit concatenation, including after "or".
                available = _LINE_LIMIT - max(start, len(indent) + 1)
                if available >= 12:
                    parts = _wide_parts(value, available)
                    if len(parts) > 1:
                        edits[row] = (
                            start,
                            end,
                            ("\n" + indent).join(map(repr, parts)),
                        )
                continue
            if _columns(value) > len(value):
                # Adding parentheses around one adjacent literal can turn
                # concatenation into a call. Keep standalone fragments adjacent.
                fragment = start == len(indent) and not lines[row - 1][end:].strip()
                padding = indent if fragment else indent + "    "
                available = _LINE_LIMIT - len(padding)
                if available < 12:
                    continue
                parts = _wide_parts(value, available)
                joined = ("\n" + padding).join(map(repr, parts))
                if not fragment:
                    joined = f"(\n{padding}{joined}\n{indent})"
                edits[row] = (start, end, joined)
                continue
            # Even when the literal fits on its own, the original line may
            # overflow because of a dictionary key or a function argument.
            width = min(_LINE_LIMIT - len(indent) - 8, len(value) - 1)
            if width < 20:
                continue
            parts = TextWrapper(
                width=width,
                break_long_words=False,
                break_on_hyphens=False,
                replace_whitespace=False,
                drop_whitespace=False,
            ).wrap(value)
            if len(parts) < 2 or any(
                len(repr(part)) + len(indent) + 4 > _LINE_LIMIT for part in parts
            ):
                continue
            edits[row] = (
                start,
                end,
                "(\n"
                + "".join(f"{indent}    {part!r}\n" for part in parts)
                + f"{indent})",
            )
        for row, (start, end, replacement) in edits.items():
            lines[row - 1] = lines[row - 1][:start] + replacement + lines[row - 1][end:]
        candidate = "".join(lines)
        return (
            candidate
            if ast.dump(ast.parse(candidate, type_comments=True)) == original
            else source
        )
    except SyntaxError, tokenize.TokenError, ValueError, RecursionError:
        return source


def normalize_python_layout(
    project: BuildProject, protected_paths: frozenset[str]
) -> BuildProject:
    """Preserve runtime-managed files and keep unchanged projects untouched."""
    files = []
    changed = False
    for file in project.files:
        content = (
            wrap_long_python_strings(file.content)
            if file.path.endswith(".py") and file.path not in protected_paths
            else file.content
        )
        if content != file.content:
            file = file.model_copy(update={"content": content})
            changed = True
        files.append(file)
    return project.model_copy(update={"files": files}) if changed else project
