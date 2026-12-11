"""Reject obvious unconditional test successes before accepting an AI test suite.

This checks test structure, not business semantics. Real assertions and independent
review remain necessary. Rejecting a constant truth does not establish accuracy.
"""

import ast
import re
from pathlib import PurePosixPath

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.build.schemas import ProjectFile, VerificationSuite
from core.v1.services.requirements.case_baseline import case_sections

_CALL_TOKENS = re.compile(
    r"/\*.*?\*/|//[^\n]*|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'"
    r"|`(?:\\.|[^`\\])*`|[()]",
    re.S,
)


def _native_test_call_end(source: str, start: int, stop: int) -> int | None:
    """Close a named test() call without reading trailing helpers or sibling tests."""
    depth = 1  # The test declaration already consumed the call opener and title.
    for token in _CALL_TOKENS.finditer(source, start, stop):
        if token[0] == "(":
            depth += 1
        elif token[0] == ")":
            depth -= 1
            if depth == 0:
                return token.start()
    return None


def baseline_case_links(sources: tuple[AISource, ...]) -> dict[str, set[str]]:
    """Read exact baseline ownership without interpreting execution responsibility."""
    expected: dict[str, set[str]] = {}
    for source in sources:
        if source.category == "test_case_baseline":
            links = case_requirement_links(str(source.content))
            if expected.keys() & links.keys():
                raise ValueError("Duplicate cases across test-case baselines.")
            expected.update(links)
    if not expected:
        raise ValueError("A parseable test-case baseline is required.")
    return expected


def case_requirement_links(baseline: str) -> dict[str, set[str]]:
    """Parse ownership from rendered Markdown or the compact import format."""
    expected = {}
    for key, section in case_sections(baseline).items():
        block = section.split(key, 1)[1]
        line = re.search(r"(?m)^- \*\*Requirements:\*\*[ \t]*(.*)$", block)
        compact = re.match(r":\s*(REQ-\d{3,}(?:\s*,\s*REQ-\d{3,})*)\s*:", block)
        ownership = line[1] if line else compact[1] if compact else ""
        links = set(re.findall(r"\bREQ-\d{3,}\b", ownership))
        if not links:
            raise ValueError(
                f"{key} has no linked requirement in the approved test cases. "
                "Link it to its requirement before starting the build."
            )
        expected[key] = links
    return expected


def validate_case_links(
    suite: VerificationSuite, sources: tuple[AISource, ...]
) -> None:
    """Preserve exact ownership across runtime and controller-executed cases."""
    expected = baseline_case_links(sources)
    mismatches = [
        case.test_id
        for case in [*suite.cases, *suite.platform_cases]
        if case.test_id not in expected
        or set(case.requirement_ids) != expected[case.test_id]
    ]
    if mismatches:
        raise ValueError(
            "Preserve exact baseline case requirement links: " + ", ".join(mismatches)
        )


def verification_case_citations(
    suite: VerificationSuite, case_ids: set[str]
) -> dict[str, tuple[str, str]]:
    """Find the exact named case body, never a comment or another test's assertions."""
    names = {
        case.test_name: case.test_id for case in suite.cases if case.test_id in case_ids
    }
    citations = {}

    def add(name: str, path: str, content: str) -> None:
        """Retain evidence only for files included in this verification set."""
        if name not in names:
            return
        case_id = names[name]
        if case_id in citations:
            raise ValueError(f"{case_id}: test declaration {name!r} is ambiguous.")
        citations[case_id] = (path, content)

    for file in suite.files:
        if not any(name in file.content for name in names):
            continue
        if file.path.endswith(".py"):
            lines = file.content.splitlines()
            for node in ast.walk(ast.parse(file.content, filename=file.path)):
                if (
                    isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and node.name in names
                ):
                    add(
                        node.name,
                        file.path,
                        "\n".join(lines[node.body[0].lineno - 1 : node.end_lineno]),
                    )
        else:
            # Stable literal test titles in native test()/it() runners. Bound each
            # span by the next declaration so one case cannot cite its neighbor.
            declarations = list(
                re.finditer(
                    r"(?m)^[ \t]*(?:[\w.]+\.)?(?:test|it)\s*\(\s*"
                    r"(['\"])([^\n]*?)\1\s*,",
                    file.content,
                )
            )
            for index, match in enumerate(declarations):
                stop = (
                    declarations[index + 1].start()
                    if index + 1 < len(declarations)
                    else len(file.content)
                )
                end = _native_test_call_end(file.content, match.end(), stop)
                if end is not None:
                    add(match[2], file.path, file.content[match.end() : end])
    if missing := set(names.values()) - citations.keys():
        raise ValueError(
            "Use unique named native test declarations for "
            + ", ".join(sorted(missing))
        )
    return citations


def verification_case_references(
    suite: VerificationSuite, case_ids: set[str]
) -> dict[str, dict[str, tuple[str, str]]]:
    """Index assertion statements within each native Python test for review."""
    names = {
        case.test_name: case.test_id for case in suite.cases if case.test_id in case_ids
    }
    references = {}
    for file in suite.files:
        if not file.path.endswith(".py"):
            continue
        tree = ast.parse(file.content, filename=file.path)
        for function in ast.walk(tree):
            if (
                not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef))
                or function.name not in names
            ):
                continue
            statements = []
            for node in ast.walk(function):
                if isinstance(node, ast.Assert):
                    statements.append(node)
                elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
                    target = node.value.func
                    name = getattr(target, "attr", None) or getattr(target, "id", "")
                    if name.startswith(("assert", "expect", "check")):
                        statements.append(node)
            case_id = names[function.name]
            references[case_id] = {
                f"{case_id}/statement/{index}": (
                    file.path,
                    ast.get_source_segment(file.content, statement),
                )
                for index, statement in enumerate(
                    sorted(statements, key=lambda node: (node.lineno, node.col_offset)),
                    start=1,
                )
            }
    return references


def reject_duplicate_keys(files: list[ProjectFile]) -> None:
    """Catch overwritten fixture values before freezing new tests and helpers."""
    for file in files:
        if not file.path.endswith(".py"):
            continue
        tree = ast.parse(file.content, filename=file.path)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Dict):
                continue
            seen: set[str] = set()
            for key in node.keys:
                if not isinstance(key, ast.Constant) or not isinstance(key.value, str):
                    continue
                if key.value in seen:
                    raise ValueError(
                        f"{file.path}:{key.lineno}: duplicate dictionary key "
                        f"{key.value!r} "
                        "silently drops earlier values. For repeated query parameters, "
                        "pass key/value pairs to urlencode."
                    )
                seen.add(key.value)


def reject_placeholder_assertions(files: list[ProjectFile]) -> None:
    """Report all Python tests containing blatant pass-through assertions at once."""
    invalid = []
    for file in files:
        if not file.path.endswith(".py"):
            continue
        tree = ast.parse(file.content, filename=file.path)
        if not PurePosixPath(file.path).name.startswith("test"):
            continue
        parents = {
            child: parent
            for parent in ast.walk(tree)
            for child in ast.iter_child_nodes(parent)
        }
        for call in ast.walk(tree):
            if not (
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Attribute)
                and call.func.attr == "encode"
                and isinstance(call.func.value, ast.Constant)
                and isinstance(call.func.value.value, str)
                and all(isinstance(arg, ast.Constant) for arg in call.args)
                and all(
                    isinstance(item.value, ast.Constant) and item.arg
                    for item in call.keywords
                )
            ):
                continue
            ancestor = parents.get(call)
            expected_error = False
            while ancestor:
                if isinstance(ancestor, (ast.With, ast.Try)):
                    expected_error = True
                ancestor = parents.get(ancestor)
            if expected_error:
                continue
            try:
                call.func.value.value.encode(
                    *[arg.value for arg in call.args],
                    **{item.arg: item.value.value for item in call.keywords},
                )
            except UnicodeError, LookupError, TypeError:
                raise ValueError(
                    f"{file.path}:{call.lineno}: literal test payload cannot encode. "
                    "Use json.dumps(..., ensure_ascii=True).encode('utf-8') "
                    "so the request actually reaches the application."
                ) from None
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if not node.name.startswith("test"):
                continue
            for child in ast.walk(node):
                value = child.test if isinstance(child, ast.Assert) else None
                if (
                    isinstance(child, ast.Call)
                    and isinstance(child.func, ast.Attribute)
                    and child.func.attr == "assertTrue"
                    and child.args
                ):
                    value = child.args[0]
                if (
                    isinstance(value, ast.Constant)
                    and value.value is True
                    or (
                        isinstance(value, ast.BoolOp)
                        and isinstance(value.op, ast.Or)
                        and any(
                            isinstance(v, ast.Constant) and v.value is True
                            for v in value.values
                        )
                    )
                ):
                    invalid.append(f"{file.path}:{node.name}:{child.lineno}")
    if invalid:
        raise ValueError(
            "Replace every unconditional pass (assert True/assertTrue(True)/or True) "
            "with an executed observable check; preserve all other tests: "
            + ", ".join(sorted(set(invalid)))
        )
