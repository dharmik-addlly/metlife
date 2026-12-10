"""Normalize long Python string literals without changing the executable AST.

Reparse the rewritten module before accepting a layout change.
"""

import ast
import io
import tokenize
from textwrap import TextWrapper

from core.v1.services.build.schemas import BuildProject

_LINE_LIMIT = 88


def wrap_long_python_strings(source: str) -> str:
    """Wrap plain literals only when the parsed program stays exactly the same."""
    lines = source.splitlines(keepends=True)
    if not any(len(line.rstrip("\r\n")) > _LINE_LIMIT for line in lines):
        return source
    try:
        original = ast.dump(ast.parse(source, type_comments=True))
        edits = {}
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            row, start = token.start
            end_row, end = token.end
            if (
                token.type != tokenize.STRING
                or row != end_row
                or len(lines[row - 1].rstrip("\r\n")) <= _LINE_LIMIT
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
    except SyntaxError, tokenize.TokenError, ValueError:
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
