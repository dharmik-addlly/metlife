"""Reject obvious unconditional test successes before accepting an AI test suite.

This checks test structure, not business semantics. Real assertions and independent
review remain necessary. Rejecting a constant truth does not establish accuracy.
"""

import ast
import re
from pathlib import PurePosixPath

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.build.schemas import ProjectFile, VerificationSuite


def baseline_case_links(sources: tuple[AISource, ...]) -> dict[str, set[str]]:
    """Read exact baseline ownership without interpreting execution responsibility."""
    expected: dict[str, set[str]] = {}
    for source in sources:
        if source.category != "test_case_baseline":
            continue
        # Accept the rendered baseline and the compact fixture/import format.
        blocks = re.split(r"(?m)^(?:#{1,6}\s+)?(TC-\d{3,})\b", source.content)
        for index in range(1, len(blocks), 2):
            key, block = blocks[index], blocks[index + 1]
            line = re.search(r"(?m)^- \*\*Requirements:\*\*\s*(.*)$", block)
            compact = re.match(r":\s*(REQ-\d{3,}(?:\s*,\s*REQ-\d{3,})*)\s*:", block)
            ownership = line[1] if line else compact[1] if compact else ""
            links = set(re.findall(r"\bREQ-\d{3,}\b", ownership))
            if key in expected or not links:
                raise ValueError(
                    f"Missing or duplicate baseline requirement ownership: {key}"
                )
            expected[key] = links
        referenced = set(
            re.findall(r"(?m)^(?:#{1,6}\s+)?(TC-\d{3,})\b", source.content)
        )
        if not referenced <= expected.keys():
            raise ValueError(
                "Unparsed baseline cases: "
                + ", ".join(sorted(referenced - expected.keys()))
            )
    if not expected:
        raise ValueError("A parseable test-case baseline is required.")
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


def reject_placeholder_assertions(files: list[ProjectFile]) -> None:
    """Report all Python tests containing blatant pass-through assertions at once."""
    invalid = []
    for file in files:
        if not file.path.endswith(".py") or not PurePosixPath(
            file.path
        ).name.startswith("test"):
            continue
        tree = ast.parse(file.content, filename=file.path)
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
