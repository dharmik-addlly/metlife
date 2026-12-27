"""Reject obvious unconditional test successes before accepting an AI test suite.

This checks test structure, not business semantics. Real assertions and independent
review remain necessary. Rejecting a constant truth does not establish accuracy.
"""

import ast
import re
from collections import Counter
from collections.abc import Iterator
from pathlib import PurePosixPath

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.build.client_preflight import client_issues
from core.v1.services.build.schemas import ProjectFile, VerificationSuite
from core.v1.services.requirements.case_baseline import (
    case_requirement_links as case_requirement_links,
)
from core.v1.services.requirements.case_baseline import (
    case_sections,
    has_browser_reload,
)

_CALL_TOKENS = re.compile(
    r"/\*.*?\*/|//[^\n]*|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'"
    r"|`(?:\\.|[^`\\])*`|[()]",
    re.S,
)
_DATE_LITERAL = re.compile(r"\d{4}-\d{2}-\d{2}(?:T[^\s\"']+)?\Z")
_CALENDAR_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_RELATIVE_DATE_RULE = re.compile(
    r"\b(?:before|after|earlier than|later than|prior to|equal to|match(?:es|ing)?)"
    r"\s+(?:(?:the|task|its)\s+)*(?:creation(?: date| timestamp)?|today|now|"
    r"current (?:\w+ )?(?:date|time))\b"
    r"|\b(?:days? (?:in the future|ago)|future date)\b",
    re.I,
)
_SCHEDULE_DATE_FIELDS = {
    "due_date",
    "preferred_date",
    "appointment_date",
    "scheduled_date",
    "follow_up_date",
}
_FIXTURE_SCOPE = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)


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


def manual_denial_case(sources: tuple[AISource, ...], case_id: str) -> bool:
    """Identify a manual denial from the original case, never the test name."""
    sections = [
        section
        for src in sources
        if src.category == "test_case_baseline" and isinstance(src.content, str)
        if (section := case_sections(src.content).get(case_id))
    ]
    return bool(
        len(sections) == 1
        and re.search(r"\bmanual(?:ly)?\b", sections[0], re.I)
        and re.search(r"\bden(?:y|ies|ied|ial)\b", sections[0], re.I)
    )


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
    for file in suite.files:
        if not file.path.endswith(".py") or "aiae_between_polls" not in file.content:
            continue
        names = {
            fn.name
            for fn in ast.parse(file.content).body
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))
            and any(
                isinstance(d, ast.Attribute) and d.attr == "aiae_between_polls"
                for d in fn.decorator_list
            )
        }
        for case in suite.cases:
            if case.test_name in names and not manual_denial_case(
                sources, case.test_id
            ):
                raise ValueError("Only a manual denial can run between polls.")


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


_ASSERT_CALL = re.compile(r"(?<![\w$.])(?:assert|expect|check)(?:\.\w+)*\s*\(")


def _native_assertions(body: str) -> Iterator[str]:
    """Index literal assertion calls in a named test, skipping comments and strings."""
    # Preserve offsets so the reviewer sees the original text, including literals.
    visible = _CALL_TOKENS.sub(
        lambda token: token[0] if token[0] in ("(", ")") else " " * len(token[0]),
        body,
    )
    for match in _ASSERT_CALL.finditer(visible):
        end = _native_test_call_end(body, match.end(), len(body))
        if end is None:
            continue
        # Include the matcher when the runner uses expect(value).toEqual(...).
        while method := re.compile(r"(?:\.\w+)+\s*\(").match(visible, end + 1):
            stop = _native_test_call_end(body, method.end(), len(body))
            if stop is None:
                break
            end = stop
        yield body[match.start() : end + 1]


def verification_case_references(
    suite: VerificationSuite,
    case_ids: set[str],
    *,
    citations: dict[str, tuple[str, str]] | None = None,
) -> dict[str, dict[str, tuple[str, str]]]:
    """Bind each host reference to one assertion in its named native test."""
    names = {
        case.test_name: case.test_id for case in suite.cases if case.test_id in case_ids
    }
    if citations is None:
        citations = verification_case_citations(suite, case_ids)
    references = {
        case_id: {
            f"{case_id}/statement/{i}": (path, text)
            for i, text in enumerate(_native_assertions(body), 1)
        }
        for case_id, (path, body) in citations.items()
        if case_id in case_ids and not path.endswith(".py")
    }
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


def _discarded_loop_lines(scope: ast.AST, error_results: set[str]) -> list[int]:
    """Find bare loop calls that may return an uninspected result."""
    lines = set()
    for loop in _fixture_scope_nodes(scope):
        if not isinstance(loop, (ast.For, ast.AsyncFor, ast.While)):
            continue
        for node in _fixture_scope_nodes(loop):
            if not isinstance(node, ast.Expr):
                continue
            call = node.value.value if isinstance(node.value, ast.Await) else node.value
            match call:
                case ast.Call(func=ast.Name(id=name)) if name in error_results:
                    lines.add(node.lineno)
                case ast.Call(
                    func=ast.Attribute(
                        attr="post" | "put" | "patch" | "delete" | "request"
                    )
                ):
                    lines.add(node.lineno)
    return sorted(lines)


def discarded_setup_calls(
    suite: VerificationSuite, case_ids: set[str]
) -> dict[str, dict[str, list[int]]]:
    """Locate loop results to inspect in selected tests and their direct helpers."""
    selected = {
        case.test_name: case.test_id for case in suite.cases if case.test_id in case_ids
    }
    hints = {}
    for file in suite.files:
        if not file.path.endswith(".py") or not any(
            name in file.content for name in selected
        ):
            continue
        tree = ast.parse(file.content, filename=file.path)
        functions = (ast.FunctionDef, ast.AsyncFunctionDef)
        helpers = {node.name: node for node in tree.body if isinstance(node, functions)}
        error_results = {
            name
            for name, fn in helpers.items()
            if any(
                isinstance(node, ast.ExceptHandler)
                and any(
                    isinstance(child, ast.Return)
                    for child in _fixture_scope_nodes(node)
                )
                for node in _fixture_scope_nodes(fn)
            )
        }
        for fn in ast.walk(tree):
            if not isinstance(fn, functions) or fn.name not in selected:
                continue
            locations = {}
            scopes = [(fn.lineno, fn)]
            for call in _fixture_scope_nodes(fn):
                if (
                    isinstance(call, ast.Call)
                    and isinstance(call.func, ast.Name)
                    and call.func.id in helpers
                ):
                    scopes.append((call.lineno, helpers[call.func.id]))
            for call_line, scope in scopes:
                if lines := _discarded_loop_lines(scope, error_results):
                    locations[f"{file.path}:{call_line} → {scope.name}"] = lines
            if locations:
                hints[selected[fn.name]] = locations
    return hints


def _developer_selector(node: ast.AST) -> tuple[str, str] | None:
    """Read two static selector strings without evaluating verification code."""
    if not (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "assert_developer_result"
        and len(node.args) + len(node.keywords) == 2
    ):
        return None
    args = dict(zip(("report", "name"), node.args, strict=False))
    args.update({kw.arg: kw.value for kw in node.keywords if kw.arg})
    values: dict[str, str] = {}
    for key in ("report", "name"):
        arg = args.get(key)
        if not isinstance(arg, ast.Constant) or not isinstance(arg.value, str):
            return None
        if not arg.value.isprintable() or not 0 < len(arg.value) <= 240:
            return None
        values[key] = arg.value
    return values["report"], values["name"]


def developer_test_names(
    suite: VerificationSuite, case_ids: set[str]
) -> dict[str, dict[str, list[str]]]:
    """Expose only literal report selectors from direct calls to the runner fixture."""
    selected = {c.test_name: c.test_id for c in suite.cases if c.test_id in case_ids}
    proofs: dict[str, dict[str, list[str]]] = {}
    fixture = "assert_developer_result"
    for file in suite.files:
        if not file.path.endswith(".py") or fixture not in file.content:
            continue
        for fn in ast.walk(ast.parse(file.content)):
            if (
                not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))
                or fn.name not in selected
            ):
                continue
            if not any(
                arg.arg == fixture for arg in (*fn.args.args, *fn.args.kwonlyargs)
            ):
                continue
            for node in _fixture_scope_nodes(fn):
                selector = _developer_selector(node)
                if selector is None:
                    continue
                report, name = selector
                names = proofs.setdefault(selected[fn.name], {}).setdefault(report, [])
                if name not in names:
                    names.append(name)
    return proofs


def developer_report_sites(
    suite: VerificationSuite, case_ids: set[str]
) -> dict[str, list[str]]:
    """Locate report readers and their case-specific call sites."""
    selected = {
        case.test_name: case.test_id for case in suite.cases if case.test_id in case_ids
    }
    channel = "AIAE_ACCEPTANCE_DEVELOPER_REPORTS_DIR"
    sites: dict[str, list[str]] = {}
    for file in suite.files:
        if (
            not selected
            or not file.path.endswith(".py")
            or (
                channel not in file.content
                and "assert_developer_result" not in file.content
            )
        ):
            continue
        tree = ast.parse(file.content)
        functions = (ast.FunctionDef, ast.AsyncFunctionDef)
        readers = {
            fn.name: fn.lineno
            for fn in tree.body
            if isinstance(fn, functions)
            and any(
                isinstance(n, ast.Constant) and n.value == channel
                for n in _fixture_scope_nodes(fn)
            )
        }
        for fn in ast.walk(tree):
            if not isinstance(fn, functions) or fn.name not in selected:
                continue
            locations = [f"{file.path}:{fn.lineno}"] if fn.name in readers else []
            for node in _fixture_scope_nodes(fn):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and (
                        node.func.id in readers
                        or node.func.id == "assert_developer_result"
                    )
                ):
                    target = node.func.id
                    location = f"{file.path}:{node.lineno} calls {target}"
                    if target in readers:
                        location += f" at line {readers[target]}"
                    locations.append(location)
            if locations:
                sites[selected[fn.name]] = locations
    return sites


def _check_setup_returns(
    node: ast.FunctionDef | ast.AsyncFunctionDef, path: str
) -> None:
    """Reject an exact JSON null returned directly as a non-null scalar."""
    if not isinstance(node.returns, ast.Name) or node.returns.id not in {
        "str",
        "int",
        "float",
        "bool",
    }:
        return
    for assignment, result in zip(node.body, node.body[1:], strict=False):
        match assignment:
            case ast.Assign(
                targets=[ast.Name(id=name)],
                value=ast.Call(func=ast.Name(id="assert_http_setup"), keywords=options),
            ):
                pass
            case _:
                continue
        match result:
            case ast.Return(
                value=ast.Subscript(
                    value=ast.Name(id=returned),
                    slice=ast.Constant(value=str() as field),
                )
            ) if returned == name:
                pass
            case _:
                continue
        fields = next((k.value for k in options if k.arg == "expected_fields"), None)
        if not isinstance(fields, ast.Dict) or None in fields.keys:
            continue
        for key, value in zip(fields.keys, fields.values, strict=True):
            if (
                isinstance(key, ast.Constant)
                and key.value == field
                and isinstance(value, ast.Constant)
                and value.value is None
            ):
                raise ValueError(
                    f"{path}:{value.lineno}: expected_fields requires JSON null "
                    f"for {field!r}, but {node.name} returns it as {node.returns.id}. "
                    "Use expected_fields={} and explicitly assert the required "
                    "type and value before returning."
                )


def _uses_controller(url: ast.expr, helpers: set[str]) -> bool:
    """Recognize explicit runner URL origins, never infer one from a path."""
    match url:
        case ast.Subscript(
            value=ast.Attribute(value=ast.Name(id="os"), attr="environ"),
            slice=ast.Constant(value="AIAE_ACCEPTANCE_CONTROL_URL"),
        ):
            return True
        case ast.Call(func=ast.Attribute(value=base, attr="rstrip")):
            return _uses_controller(base, helpers)
        case ast.Call(func=ast.Name(id=name), args=[], keywords=[]):
            return name in helpers
        case (
            ast.JoinedStr(values=[ast.FormattedValue(value=base), *_])
            | ast.BinOp(left=base, op=ast.Add())
        ):
            return _uses_controller(base, helpers)
    return False


def _check_setup_origin(tree: ast.Module, path: str) -> None:
    """Catch direct and adjacent request bindings to the wrong HTTP fixture."""
    helpers = {
        fn.name
        for fn in tree.body
        if isinstance(fn, ast.FunctionDef)
        and len(fn.body) == 1
        and isinstance(fn.body[0], ast.Return)
        and fn.body[0].value is not None
        and _uses_controller(fn.body[0].value, set())
    }
    for fn in tree.body:
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for i, stmt in enumerate(fn.body):
            call = getattr(stmt, "value", None)
            if not (
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Name)
                and call.func.id == "assert_http_setup"
                and call.args
            ):
                continue
            req = call.args[0]
            if i and isinstance(req, ast.Name):
                match fn.body[i - 1]:
                    case ast.Assign(targets=[ast.Name(id=name)], value=value) if (
                        name == req.id
                    ):
                        req = value
            if not isinstance(req, ast.Call):
                continue
            # Wrappers often take the method or relative path first, with
            # the actual origin supplied separately as a keyword argument.
            origins = [
                *req.args[:1],
                *(
                    kw.value
                    for kw in req.keywords
                    if kw.arg in {"base", "base_url", "url", "full_url"}
                ),
            ]
            if any(_uses_controller(origin, helpers) for origin in origins):
                raise ValueError(
                    f"{path}:{stmt.lineno}: assert_http_setup accepts only the "
                    "application URL. Call the isolated runner separately and "
                    "assert its status and expected response."
                )


def _unbound_setup_reads(tree: ast.Module) -> Iterator[ast.keyword]:
    """Find status-only fixture calls whose next statement reads a JSON record."""
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if not any(
            arg.arg == "assert_http_setup"
            for arg in (*fn.args.args, *fn.args.kwonlyargs)
        ):
            continue
        for stmt, use in zip(fn.body, fn.body[1:], strict=False):
            match stmt:
                case ast.Assign(
                    targets=[ast.Name(id=name)],
                    value=ast.Call(
                        func=ast.Name(id="assert_http_setup"), keywords=[step]
                    ),
                ) if step.arg == "step":
                    pass
                case _:
                    continue
            match use:
                case (
                    ast.Assign(value=expr)
                    | ast.Expr(value=expr)
                    | ast.Return(value=expr)
                ):
                    pass
                case ast.If(test=expr) | ast.Assert(test=expr):
                    pass
                case _:
                    continue
            # Conditional reads can deliberately handle None. A nested scope may
            # shadow the fixture result. Leave ambiguous intent for the reviewer.
            if expr is None or any(
                isinstance(
                    n,
                    (
                        ast.BoolOp,
                        ast.IfExp,
                        ast.Lambda,
                        ast.comprehension,
                        ast.NamedExpr,
                    ),
                )
                for n in ast.walk(expr)
            ):
                continue
            for read in ast.walk(expr):
                match read:
                    case (
                        ast.Subscript(value=ast.Name(id=var), ctx=ast.Load())
                        | ast.Attribute(value=ast.Name(id=var), attr="get")
                    ) if var == name:
                        yield step
                        break


def bind_setup_json(file: ProjectFile) -> ProjectFile:
    """Request a JSON object for unambiguous reads before independent review."""
    if not file.path.endswith(".py") or "assert_http_setup" not in file.content:
        return file
    tree = ast.parse(file.content, filename=file.path)
    edits = sorted((k.lineno - 1, k.col_offset) for k in _unbound_setup_reads(tree))
    if not edits:
        return file
    # Python AST offsets are UTF-8 bytes. Preserve surrounding code and all assertions.
    lines = file.content.encode().splitlines(keepends=True)
    for line, offset in reversed(edits):
        row = lines[line]
        lines[line] = row[:offset] + b"expected_fields={}, " + row[offset:]
    return ProjectFile.model_validate(
        {**file.model_dump(), "content": b"".join(lines).decode()}
    )


def validate_fixture_literals(files: list[ProjectFile]) -> None:
    """Catch contradictory or overwritten setup values before freezing tests."""
    for file in files:
        if not file.path.endswith(".py"):
            continue
        tree = ast.parse(file.content, filename=file.path)
        if issues := client_issues(file):
            raise ValueError("\n".join(issues))
        if "assert_http_setup" in file.content and (
            step := next(_unbound_setup_reads(tree), None)
        ):
            raise ValueError(
                f"{file.path}:{step.lineno}: setup without expected_fields "
                "checks status only and returns None. Use expected_fields={} "
                "to request a JSON object before reading fields."
            )
        if (
            "AIAE_ACCEPTANCE_CONTROL_URL" in file.content
            and "assert_http_setup" in file.content
        ):
            _check_setup_origin(tree, file.path)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                _check_setup_returns(node, file.path)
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


def fixed_due_date_fixtures(
    files: list[ProjectFile], sources: tuple[AISource, ...]
) -> dict[str, list[str]]:
    """Keep ordinary scheduling fixtures valid as the execution day changes."""
    pinned = {
        date
        for source in sources
        if source.category == "test_case_baseline"
        for section in case_sections(str(source.content)).values()
        if not _RELATIVE_DATE_RULE.search(section)
        for date in _CALENDAR_DATE.findall(section)
    }
    issues: dict[str, list[str]] = {}
    for file in files:
        if not file.path.endswith(".py"):
            continue
        tree = ast.parse(file.content, filename=file.path)
        by_location = {
            (value.lineno, value.value)
            for value in _due_date_literals(tree)
            if value.value[:10] not in pinned
        }
        if by_location:
            issues[file.path] = [
                f"line {line} ({value})" for line, value in sorted(by_location)
            ]
    return issues


def _fixture_scope_nodes(root: ast.AST) -> Iterator[ast.AST]:
    """Yield descendants belonging to this fixture scope, excluding nested scopes."""
    for node in ast.iter_child_nodes(root):
        if not isinstance(node, _FIXTURE_SCOPE):
            yield node
            yield from _fixture_scope_nodes(node)


def _due_date_literals(tree: ast.Module) -> Iterator[ast.Constant]:
    """Resolve direct payload values and local names with one literal assignment."""
    scopes = [
        tree,
        *(node for node in ast.walk(tree) if isinstance(node, _FIXTURE_SCOPE)),
    ]
    for root in scopes:
        scope = list(_fixture_scope_nodes(root))
        writes = Counter(
            node.id
            for node in scope
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
        )
        constants = {
            target.id: node.value
            for node in scope
            if isinstance(node, ast.Assign)
            for target in node.targets
            if isinstance(target, ast.Name)
            and writes[target.id] == 1
            and isinstance(node.value, ast.Constant)
        }
        # Helpers often accept the same scheduling fields as named arguments.
        # Do not guess the meaning of positional dates or **kwargs.
        values = [
            node.value
            for node in scope
            if isinstance(node, ast.keyword) and node.arg in _SCHEDULE_DATE_FIELDS
        ]
        values.extend(
            value
            for payload in scope
            if isinstance(payload, ast.Dict)
            for key, value in zip(payload.keys, payload.values, strict=True)
            if isinstance(key, ast.Constant) and key.value in _SCHEDULE_DATE_FIELDS
        )
        for value in values:
            if (
                isinstance(value, ast.Name)
                and (constant := constants.get(value.id))
                and constant.lineno < value.lineno
            ):
                value = constant
            if (
                isinstance(value, ast.Constant)
                and isinstance(value.value, str)
                and _DATE_LITERAL.fullmatch(value.value)
            ):
                yield value


RELATIVE_DUE_DATE_CORRECTION = (
    "Compute scheduling dates, including due and preferred dates, "
    "relative to the test clock. "
    "Preserve date direction and existing date relationships. Reuse computed "
    "values in assertions and filter inputs. Changing the calendar literal "
    "has the same defect."
)


def reject_fixed_due_date_fixtures(
    files: list[ProjectFile], sources: tuple[AISource, ...]
) -> None:
    """Send all exact locations to the bounded repair loop."""
    issues = fixed_due_date_fixtures(files, sources)
    if issues:
        raise ValueError(
            RELATIVE_DUE_DATE_CORRECTION
            + "\n"
            + "\n".join(
                f"{path}: {', '.join(entries)}" for path, entries in issues.items()
            )
        )


def missing_browser_reloads(
    suite: VerificationSuite, sources: tuple[AISource, ...]
) -> dict[str, list[str]]:
    """Require a browser action inside native tests for explicit reload scenarios."""
    required = {
        test_id
        for source in sources
        if source.category == "test_case_baseline"
        for test_id, section in case_sections(str(source.content)).items()
        if has_browser_reload(section)
    } & {case.test_id for case in suite.cases}
    issues: dict[str, list[str]] = {}
    names = {
        case.test_id: case.test_name for case in suite.cases if case.test_id in required
    }
    files = {file.path: file.content for file in suite.files}
    parsed: dict[str, ast.Module] = {}
    for case_id, (path, body) in verification_case_citations(suite, required).items():
        if path.endswith(".py"):
            if path not in parsed:
                parsed[path] = ast.parse(files[path], filename=path)
            function = next(
                node
                for node in ast.walk(parsed[path])
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name == names[case_id]
            )
            reloaded = any(
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and (
                    node.func.attr == "reload"
                    or node.func.attr == "refresh"
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id in {"driver", "browser"}
                )
                for node in _fixture_scope_nodes(function)
            )
        else:
            code = _CALL_TOKENS.sub(
                lambda match: match[0] if match[0] in {"(", ")"} else " ", body
            )
            reloaded = bool(re.search(r"\.\s*reload\s*\(", code))
        if not reloaded:
            issues.setdefault(path, []).append(
                f"{case_id}: reload the browser page and assert the same record "
                "remains visible."
            )
    return issues


def reject_swallowed_http_setup(files: list[ProjectFile]) -> None:
    """Keep the original HTTP failure visible when test setup cannot finish."""

    def masks_failure(statement: ast.stmt) -> bool:
        """Find exception handling that can swallow a failed HTTP setup assertion."""
        if isinstance(statement, (ast.Pass, ast.Continue)):
            return True
        if not isinstance(statement, ast.Assign):
            return False
        value = statement.value
        return (
            isinstance(value, (ast.List, ast.Tuple))
            and not value.elts
            or isinstance(value, ast.Dict)
            and not value.keys
        )

    for file in files:
        if not file.path.endswith(".py"):
            continue
        for node in ast.walk(ast.parse(file.content, filename=file.path)):
            if not isinstance(node, ast.Try):
                continue
            calls_urlopen = any(
                isinstance(part, ast.Call)
                and (
                    isinstance(part.func, ast.Attribute)
                    and part.func.attr == "urlopen"
                    or isinstance(part.func, ast.Name)
                    and part.func.id == "urlopen"
                )
                for statement in node.body
                for part in ast.walk(statement)
            )
            if not calls_urlopen:
                continue
            for handler in node.handlers:
                broad = handler.type is None or (
                    isinstance(handler.type, ast.Name)
                    and handler.type.id in {"Exception", "BaseException"}
                )
                if broad and all(
                    masks_failure(statement) for statement in handler.body
                ):
                    raise ValueError(
                        f"{file.path}:{handler.lineno}: HTTP test setup swallows "
                        "request failures. Let the exception surface or fail with "
                        "the endpoint and response status. Verify the setup outcome."
                    )


def reject_placeholder_assertions(
    files: list[ProjectFile], *, test_prefix: str = "test"
) -> None:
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
            if not node.name.startswith(test_prefix):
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
