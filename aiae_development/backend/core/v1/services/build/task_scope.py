"""Constrain a task to its approved requirements and cumulative tests.

Preserve frozen acceptance identities and separate pending work.
"""

import ast
import hashlib
import json
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from textwrap import dedent
from uuid import UUID

from core.v1.services.build.schemas import (
    BuildBundle,
    BuildProject,
    ProjectFile,
    RevisionReviewScope,
    TaskBuildExecution,
    VerificationSuite,
)
from core.v1.services.build.verification_integrity import (
    developer_test_names,
    verification_case_citations,
)
from core.v1.services.data_design.evidence import pack_rows
from core.v1.services.planning.schemas import ImplementationTask, PlanningBundle
from utils.v1.errors import ConflictError

_API_PATH = re.compile(r"/api/[A-Za-z0-9_.{}\-/]+")
_PATH_PARAMETER = re.compile(r"\{[^}]+\}")
_CONTROL = re.compile(
    r"""#[A-Za-z][\w-]*|\[(?:data-action|data-testid|data-field|name)=(['"])[\w-]+\1\]"""
)
_HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}


def complex_implementation(tasks: list[ImplementationTask]) -> bool:
    """Detect work spanning multiple tasks, dependencies or shared interfaces."""
    if len(tasks) > 1:
        return True
    return any(
        len(task.requirement_ids) > 1
        or len(task.depends_on) > 1
        or bool(task.write_keys)
        or (task.ui_impact == "screens" and bool(task.data_references))
        for task in tasks
    )


def coding_task(task: ImplementationTask) -> str:
    """Keep each outcome once and preserve its source links in the coding prompt."""
    original = task.model_dump_json()
    if not task.source_criteria:
        return original
    indexes = {text: i for i, text in enumerate(task.acceptance_criteria)}
    links = []
    for source in task.source_criteria:
        if not all(text in indexes for text in source.acceptance_criteria):
            return original
        links.append(
            {
                "requirement_id": source.requirement_id,
                "source_quote": source.source_quote,
                "acceptance_criteria_indexes_zero_based": [
                    indexes[text] for text in source.acceptance_criteria
                ],
            }
        )
    payload = task.model_dump(mode="json", exclude={"source_criteria"})
    compact = json.dumps(
        {**payload, "source_criteria": links}, ensure_ascii=False, separators=(",", ":")
    )
    return compact if len(compact) < len(original) else original


def coding_verification(
    suite: VerificationSuite, active: set[str] | None
) -> VerificationSuite:
    """Expose cumulative obligations; retain the full suite for execution."""
    if active is None:
        return suite
    cases = [case for case in suite.cases if case.test_id in active]
    names = {case.test_name for case in cases}
    return suite.model_copy(
        update={
            "cases": cases,
            "platform_cases": [
                case for case in suite.platform_cases if case.test_id in active
            ],
            "files": [
                file
                for file in suite.files
                if any(name in file.content for name in names)
            ],
        }
    )


def _operation_path(value: ast.expr) -> str:
    """Read literal route segments without exposing fixture values or expressions."""
    if isinstance(value, ast.Constant) and isinstance(value.value, str):
        return value.value
    if isinstance(value, ast.JoinedStr):
        return "".join(
            part.value if isinstance(part, ast.Constant) else "{parameter}"
            for part in value.values
        )
    if isinstance(value, ast.BinOp) and isinstance(value.op, ast.Add):
        return _operation_path(value.left) + _operation_path(value.right)
    return ""


def _operation_nodes(node: ast.AST) -> Iterator[ast.AST]:
    """Exclude unused definitions and literal dead branches from call evidence."""
    if isinstance(
        node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
    ):
        return
    yield node
    if isinstance(node, ast.If) and isinstance(node.test, ast.Constant):
        children = node.body if node.test.value else node.orelse
    else:
        children = ast.iter_child_nodes(node)
    for child in children:
        yield from _operation_nodes(child)


class _UnprovableOperationCounts(ValueError):
    """An advisory scan can omit counts that a strict repair cannot establish."""


def _called_operations(
    body: str, helpers: dict[str, ast.FunctionDef | ast.AsyncFunctionDef]
) -> Counter[str]:
    """Count literal call sites, preserving repeated local helper invocations.

    This is structural evidence, not an execution proof. Dynamic paths, imported
    helpers and loop iteration counts still require independent review.
    """
    cached: dict[str, Counter[str]] = {}

    def count(tree: ast.AST, visiting: frozenset[str]) -> Counter[str]:
        """Memoize helper bodies without flattening repeated calls into one."""
        result: Counter[str] = Counter()
        for node in _operation_nodes(tree):
            if not isinstance(node, ast.Call):
                continue
            if isinstance(node.func, ast.Name) and node.func.id in helpers:
                name = node.func.id
                if name in visiting:
                    raise _UnprovableOperationCounts(
                        "Cannot establish operation counts for recursive helper "
                        f"{name}."
                    )
                if name not in cached:
                    helper = ast.Module(body=helpers[name].body, type_ignores=[])
                    cached[name] = count(helper, visiting | {name})
                result.update(cached[name])
                continue
            if not node.args:
                continue
            if isinstance(node.func, ast.Attribute) and node.func.attr in _HTTP_METHODS:
                method = node.func.attr
            elif (isinstance(node.func, ast.Name) and node.func.id == "Request") or (
                isinstance(node.func, ast.Attribute) and node.func.attr == "Request"
            ):
                method = next(
                    (
                        arg.value.value
                        for arg in node.keywords
                        if arg.arg == "method" and isinstance(arg.value, ast.Constant)
                    ),
                    None,
                )
                if not isinstance(method, str) or method.lower() not in _HTTP_METHODS:
                    continue
            else:
                continue
            if match := _API_PATH.search(_operation_path(node.args[0])):
                route = _PATH_PARAMETER.sub("{parameter}", match[0])
                result[f"{method.upper()} {route}"] += 1
        return result

    return count(ast.parse(dedent(body)), frozenset())


def case_api_operation_counts(
    suite: VerificationSuite, active: set[str] | None = None
) -> dict[str, Counter[str]]:
    """Keep mutation multiplicity and case identity, including unlisted routes."""
    selected = {case.test_id for case in suite.cases} if active is None else active
    files = {file.path: file for file in suite.files}
    helpers = {}
    operations = {}
    for test_id, (path, body) in verification_case_citations(suite, selected).items():
        if not path.endswith(".py"):
            continue
        if path not in helpers:
            helpers[path] = {
                node.name: node
                for node in ast.parse(files[path].content).body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and not node.name.startswith("test_")
            }
        operations[test_id] = _called_operations(body, helpers[path])
    return operations


def coding_api_operations(
    suite: VerificationSuite, active: set[str] | None
) -> dict[str, list[str]]:
    """Surface proven API hints without blocking coding on recursive helpers."""
    approved = {
        _PATH_PARAMETER.sub("{parameter}", path)
        for path in _API_PATH.findall(suite.contract)
    }
    if not approved:
        return {}
    try:
        cases = case_api_operation_counts(suite, active)
    except _UnprovableOperationCounts:
        # Hints are optional. Required contracts, test cases and strict repair
        # validation remain intact when static call counts cannot be established.
        return {}
    operations: dict[str, list[str]] = {}
    for test_id, counts in cases.items():
        for operation in counts:
            if operation.split(" ", 1)[1] in approved:
                operations.setdefault(operation, []).append(test_id)
    return {key: sorted(value) for key, value in sorted(operations.items())}


def _router_prefix(call: ast.Call) -> str:
    """Dynamic mounts are ambiguous. Fall back to checking the existing source."""
    for keyword in call.keywords:
        if keyword.arg == "prefix":
            if isinstance(keyword.value, ast.Constant) and isinstance(
                keyword.value.value, str
            ):
                return keyword.value.value
            raise ValueError("Nonliteral router prefix")
    return ""


def _router_mounts(tree: ast.Module, module: str) -> Iterator[tuple[str, str, str]]:
    """Link local and imported names to the parent that mounts each router."""
    imports = {}
    for node in tree.body:
        if not isinstance(node, ast.ImportFrom):
            continue
        base = node.module or ""
        if node.level:
            package = module.split(".")[: -node.level]
            base = ".".join([*package, base]) if base else ".".join(package)
        for name in node.names:
            imports[name.asname or name.name] = f"{base}.{name.name}"
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute):
            continue
        if call.func.attr != "include_router":
            continue
        if not call.args or not isinstance(call.func.value, ast.Name):
            raise ValueError("Dynamic router mount")
        match call.args[0]:
            case ast.Name(id=name):
                child = imports.get(name, f"{module}.{name}")
            case ast.Attribute(value=ast.Name(id=name), attr=attr) if name in imports:
                child = f"{imports[name]}.{attr}"
            case _:
                raise ValueError("Dynamic router mount")
        parent = f"{module}.{call.func.value.id}"
        yield child, parent, _router_prefix(call)


def _router_handlers(
    files: list[ProjectFile],
) -> dict[str, list[ast.FunctionDef | ast.AsyncFunctionDef]]:
    """Resolve literal router prefixes and include_router mounts across modules."""
    prefixes: dict[str, str] = {}
    parents: dict[str, list[tuple[str, str]]] = {}
    modules = {}
    for file in files:
        if not file.path.startswith("backend/") or not file.path.endswith(".py"):
            continue
        module = file.path[:-3].replace("/", ".")
        tree = ast.parse(file.content)
        names = {}
        modules[module] = tree, names
        for node in tree.body:
            if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Call):
                continue
            target = node.targets[0]
            func = node.value.func
            factory = (
                func.attr
                if isinstance(func, ast.Attribute)
                else getattr(func, "id", None)
            )
            if isinstance(target, ast.Name) and factory in {"APIRouter", "FastAPI"}:
                key = f"{module}.{target.id}"
                names[target.id] = key
                prefixes[key] = _router_prefix(node.value)
        for child, parent, prefix in _router_mounts(tree, module):
            parents.setdefault(child, []).append((parent, prefix))

    resolved: dict[str, set[str]] = {}

    def resolve(key: str, path: frozenset[str]) -> set[str]:
        """Collect every mounted prefix for this router, rejecting cycles."""
        if key in path:
            raise ValueError("Cyclic router mounts")
        if key not in resolved:
            mounts = set()
            for parent, mount in parents.get(key, ()):
                mounts.update(base + mount for base in resolve(parent, path | {key}))
                if len(mounts) > 64:
                    raise ValueError("Ambiguous router mounts")
            resolved[key] = {base + prefixes.get(key, "") for base in mounts or {""}}
        return resolved[key]

    routes = {}
    for tree, names in modules.values():
        paths = {name: resolve(key, frozenset()) for name, key in names.items()}
        for route, handler in _declared_routes(tree, paths):
            routes.setdefault(route, []).append(handler)
    return routes


def _declared_routes(
    tree: ast.Module, prefixes: dict[str, set[str]]
) -> Iterator[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]]:
    """Index literal FastAPI decorators without importing generated code."""
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call) or not decorator.args:
                continue
            method = decorator.func
            if (
                not isinstance(method, ast.Attribute)
                or method.attr not in _HTTP_METHODS
            ):
                continue
            if not isinstance(method.value, ast.Name):
                continue
            for prefix in prefixes.get(method.value.id, {""}):
                path = prefix + _operation_path(decorator.args[0])
                if path.startswith("/api/"):
                    route = (
                        method.attr.upper()
                        + " "
                        + _PATH_PARAMETER.sub("{parameter}", path)
                    )
                    yield route, node


def _positive_control_calls(tree: ast.Module) -> Iterator[str]:
    """Read direct locator actions and simple single-assignment aliases only."""
    aliases: dict[str, ast.expr] = {}
    writes: dict[str, int] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            writes[node.id] = writes.get(node.id, 0) + 1
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name):
                aliases[target.id] = node.value

    for call in ast.walk(tree):
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute):
            continue
        if call.func.attr not in {
            "click",
            "fill",
            "select_option",
            "check",
            "focus",
            "press",
        }:
            continue
        target = call.func.value
        if isinstance(target, ast.Name) and writes.get(target.id) == 1:
            target = aliases.get(target.id, target)
        if isinstance(target, ast.Attribute) and target.attr in {"first", "last"}:
            target = target.value
        match target:
            case ast.Call(
                func=ast.Attribute(attr="locator"),
                args=[ast.Constant(value=str(selector))],
            ) if _CONTROL.fullmatch(selector):
                yield selector


def _missing_controls(
    project: BuildProject, suite: VerificationSuite, added: set[str]
) -> set[str]:
    """Use positive actions on contracted controls as coding hints only."""
    controls = {m[0].replace('"', "'") for m in _CONTROL.finditer(suite.contract)}
    if not controls:
        return set()
    sources = [
        f.content
        for f in project.files
        if f.path.startswith("frontend/src/") and f.path.endswith((".tsx", ".jsx"))
    ]
    if not sources:
        return set()
    needed = {}
    for path, body in verification_case_citations(suite, added).values():
        if not path.endswith(".py"):
            continue
        for selector in _positive_control_calls(ast.parse(dedent(body))):
            if selector.replace('"', "'") in controls:
                needed[selector] = (
                    selector[1:]
                    if selector.startswith("#")
                    else selector.split("=")[1][1:-2]
                )
    return {
        s for s, value in needed.items() if not any(value in src for src in sources)
    }


def _missing_backend_tests(
    project: BuildProject, suite: VerificationSuite, added: set[str]
) -> set[str]:
    """Spot required, named Python developer checks absent from inherited code."""
    required = {
        name
        for reports in developer_test_names(suite, added).values()
        for name in reports.get("backend.xml", ())
        if re.fullmatch(r"test_\w+", name)
    }
    return {
        f"backend.xml: {name}"
        for name in required
        if not any(name in f.content for f in project.files if f.path.endswith(".py"))
    }


def missing_route_declarations(
    project: BuildProject, suite: VerificationSuite, active: set[str]
) -> list[str]:
    """Identify likely missing methods on the active contract without importing code."""
    if not active:
        return []
    try:
        expected = coding_api_operations(suite, active)
        declared = _router_handlers(project.files) if expected else {}
    except SyntaxError, ValueError, RecursionError:
        return []
    return sorted(expected.keys() - declared.keys()) if declared else []


def _cleared_collections(body: str) -> Iterator[tuple[str, str]]:
    """Find a populated collection, a mutation, then an explicit empty assertion."""
    nodes = list(_operation_nodes(ast.parse(dedent(body))))
    populated = {}
    for node in nodes:
        match node:
            case ast.Subscript(
                value=ast.Subscript(slice=ast.Constant(value=str(field))),
                slice=ast.Constant(value=0),
            ):
                populated.setdefault(field, node.lineno)
    if not populated:
        return
    actions = []
    for node in nodes:
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        method = node.func.attr
        if method in {"put", "patch", "delete", "post"} and node.args:
            path = _API_PATH.search(_operation_path(node.args[0]))
            if path:
                actions.append(
                    (
                        node.lineno,
                        method.upper()
                        + " "
                        + _PATH_PARAMETER.sub("{parameter}", path[0]),
                    )
                )
        elif method == "click" and isinstance(node.func.value, ast.Call):
            locator = node.func.value
            if (
                isinstance(locator.func, ast.Attribute)
                and locator.func.attr == "locator"
                and locator.args
            ):
                match = re.search(
                    r"""\[data-action=['"]([\w-]+)['"]\]""",
                    _operation_path(locator.args[0]),
                )
                if match:
                    actions.append((node.lineno, match[1].replace("-", "_")))
    for node in nodes:
        if not isinstance(node, ast.Assert):
            continue
        match node.test:
            case ast.Compare(
                left=ast.Subscript(slice=ast.Constant(value=str(field))),
                ops=[ast.Eq()],
                comparators=[ast.List(elts=[])],
            ):
                if field in populated:
                    candidates = [
                        action
                        for line, action in actions
                        if populated[field] < line < node.lineno
                    ]
                    if len(candidates) == 1:
                        yield candidates[0], field


def _missing_collection_changes(
    project: BuildProject,
    suite: VerificationSuite,
    added: set[str],
    routes: dict[str, list[ast.FunctionDef | ast.AsyncFunctionDef]],
) -> set[str]:
    """Recognize a missing side effect on an existing, statically mapped entity.

    This only selects the first drafting path. Runtime checks still establish
    whether the implementation satisfies the original assertions.
    """
    expected = [
        (case_id, action, field)
        for case_id, (path, body) in verification_case_citations(suite, added).items()
        if path.endswith(".py")
        for action, field in _cleared_collections(body)
    ]
    if not expected:
        return set()
    entities = {}
    functions = {}
    for file in project.files:
        if (
            not file.path.startswith("backend/")
            or not file.path.endswith(".py")
            or "/tests/" in file.path
        ):
            continue
        tree = ast.parse(file.content)
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                for item in node.body:
                    match item:
                        case ast.Assign(
                            targets=[ast.Name(id="__tablename__")],
                            value=ast.Constant(value=str(table)),
                        ):
                            entities.setdefault(table, set()).add(node.name)
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            functions.setdefault(node.name, []).append((file.path, node))
    hints = set()
    for case_id, action, field in expected:
        if len(entities.get(field, ())) != 1:
            continue
        [entity] = entities[field]
        if action in routes:
            if len(routes[action]) != 1:
                continue
            calls = {
                call.func.id
                for call in _operation_nodes(
                    ast.Module(body=routes[action][0].body, type_ignores=[])
                )
                if isinstance(call, ast.Call)
                and isinstance(call.func, ast.Name)
                and call.func.id in functions
            }
            if len(calls) != 1:
                continue
            [action] = calls
        if len(functions.get(action, [])) != 1:
            continue
        path, handler = functions[action][0]
        if "/services/" not in path:
            continue
        if any(
            isinstance(node, ast.Name) and node.id == entity
            for node in ast.walk(handler)
        ):
            continue
        hints.add(
            f"{case_id}: inspect {path}::{action} for the required empty "
            f"{field} collection after the action"
        )
    return hints


def missing_task_operations(
    previous: BuildBundle, suite: VerificationSuite, added: set[str]
) -> list[str]:
    """A scheduling hint only. Every patch still needs full independent checks."""
    if not added or not previous.runtime or previous.runtime.id != "react-fastapi":
        return []
    try:
        needed = coding_api_operations(suite, added)
        missing = _missing_controls(previous.project, suite, added)
        missing.update(_missing_backend_tests(previous.project, suite, added))
        routes = _router_handlers(previous.project.files) if needed else {}
        missing.update(
            _missing_collection_changes(previous.project, suite, added, routes)
        )
        if routes:
            missing.update(needed.keys() - routes.keys())
    except SyntaxError, ValueError, RecursionError:
        return []
    return sorted(missing)


def regression_case_index(
    plan: PlanningBundle, scope: TaskBuildExecution, suite: VerificationSuite
) -> dict[str, dict]:
    """Page public case metadata only for unrelated completed work."""
    if scope.mode != "implementation" or not scope.completed_task_ids:
        return {}
    tasks = {task.task_id: task for task in plan.plan.tasks}
    current = tasks.get(scope.task_id)
    active = set(scope.active_test_ids)
    assigned = [key for task in plan.plan.tasks for key in task.test_ids]
    links = {item.test_id: item for item in plan.test_dependencies}
    cases = [case for case in suite.cases if case.test_id in active]
    # A partial suite, a legacy plan or ambiguous ownership needs the original
    # contract. None of these projections determines which cases execute.
    if (
        not current
        or not current.test_ids
        or len(tasks) != len(plan.plan.tasks)
        or tasks.keys() != {*scope.completed_task_ids, scope.task_id}
        or not set(current.depends_on) <= tasks.keys()
        or set(current.requirement_ids) != set(scope.requirement_ids)
        or set(assigned) != active
        or len(assigned) != len(active)
        or links.keys() != active
        or len(links) != len(plan.test_dependencies)
        or len(cases) != len(active)
        or {case.test_id for case in cases} != active
        or any(
            link.status != "mapped"
            or not link.required_task_ids
            or not set(link.required_task_ids) <= tasks.keys()
            for link in links.values()
        )
    ):
        return {}
    related = {current.task_id, *current.depends_on}
    for key in current.test_ids:
        related.update(links[key].required_task_ids)
    inline = {key for task_id in related for key in tasks[task_id].test_ids}
    requirements = set(current.requirement_ids).union(
        *(case.requirement_ids for case in cases if case.test_id in current.test_ids)
    )
    return {
        case.test_id: case.model_dump()
        for case in cases
        if case.test_id not in inline and requirements.isdisjoint(case.requirement_ids)
    }


def coding_contract(
    suite: VerificationSuite,
    active: set[str] | None,
    *,
    indexed: dict[str, dict] | None = None,
) -> str:
    """Expose required interfaces without sharing the frozen acceptance source."""
    context = coding_verification(suite, active).model_dump(exclude={"files"})
    if indexed:
        # Only the identity rows move. Every API and developer-test obligation
        # below remains inline, including those from preceding tasks.
        context["cases"] = [
            row for row in context["cases"] if row["test_id"] not in indexed
        ]
    # Each active case has the same three keys. Share the column names once
    # while preserving test names, IDs and every requirement link in order.
    context["cases"] = pack_rows(context["cases"])
    selected = {case.test_id for case in suite.cases} if active is None else active
    if names := developer_test_names(suite, selected):
        context["required_developer_tests"] = names
    if operations := coding_api_operations(suite, active):
        context["active_case_api_operations"] = operations
    return json.dumps(context, ensure_ascii=False, separators=(",", ":"))


@dataclass(frozen=True)
class PreparedCodingContract:
    """Bind read-only preparation to the complete reviewed suite and active cases."""

    suite_digest: str
    case_ids: frozenset[str]
    text: str

    @staticmethod
    def digest(suite: VerificationSuite) -> str:
        """Fingerprint all verification inputs in their original order."""
        return hashlib.sha256(suite.model_dump_json().encode()).hexdigest()

    def matches(self, suite: VerificationSuite, active: set[str] | None) -> bool:
        """Require both the same suite and the same active cases."""
        return self.case_ids == active and self.suite_digest == self.digest(suite)


@dataclass(frozen=True)
class RequestedSourceChange:
    """Bind a reviewer's source correction to the complete rejected application."""

    rejected_sha256: str
    feedback_quote: str

    def outstanding(self, project: BuildProject) -> bool:
        """An unchanged application cannot implement an assigned source correction."""
        from core.v1.services.build.validation import files_hash

        return files_hash(project.files) == self.rejected_sha256


@dataclass(frozen=True)
class TaskBuildScope:
    """Keep task selection and earlier source outside model control."""

    task: ImplementationTask
    completed_task_ids: tuple[str, ...]
    previous: BuildBundle | None = None
    previous_artifact_id: str | None = None
    base_sha: str | None = None
    revision_fingerprint: str | None = None
    baseline_files: tuple[ProjectFile, ...] = ()
    verification_seed: BuildBundle | None = None
    verification_seed_artifact_id: str | None = None
    delivered_artifact_id: str | None = None
    revision_rationale: str | None = None
    revision_review: RevisionReviewScope | None = None
    requested_source_change: RequestedSourceChange | None = None
    revision_baseline_sha256: str | None = None
    revision_seed: tuple[str, BuildBundle] | None = None
    requalify_integrated_source: bool = False
    agent_run_id: UUID | None = None
    delivery_base_artifact_id: str | None = None
    prepared_contract: PreparedCodingContract | None = None

    @property
    def failed_on_inherited_source(self) -> bool:
        """Recognize a retry that checked the completed tasks before writing code."""
        previous = self.previous
        execution = previous.task_execution if previous is not None else None
        return (
            previous is not None
            and execution is not None
            and execution.mode == "implementation"
            and execution.task_id == self.task.task_id
            and tuple(execution.completed_task_ids) == self.completed_task_ids
            and previous.status == "checks_failed"
            and {task.task_id for task in previous.project.tasks}
            == set(self.completed_task_ids)
        )

    def revision_checkpoint_scope(
        self, source_scope: dict[str, object], execution: TaskBuildExecution
    ) -> dict[str, object]:
        """Key interrupted revision drafts by command and execution inputs."""
        assert self.agent_run_id is not None and self.revision_fingerprint
        return {
            **source_scope,
            "version": "owned-task-revision-v1",
            "command": str(self.agent_run_id),
            "task": {
                "id": execution.task_id,
                "review": self.revision_fingerprint,
                "correction_scope": execution.revision_review.model_dump(mode="json")
                if execution.revision_review
                else None,
                "origin": self.revision_baseline_sha256,
                "seed": execution.revision_seed_artifact_id,
                **(
                    {"verification_seed": execution.verification_seed_artifact_id}
                    if execution.verification_seed_artifact_id
                    else {}
                ),
                "active": execution.active_test_ids,
                "pending": execution.pending_test_ids,
                "base_sha": execution.base_sha,
                "predecessor": execution.previous_artifact_id,
            },
        }

    def constrain(
        self,
        plan: PlanningBundle,
        case_ids: set[str],
        *,
        staging_verification: bool = False,
    ) -> tuple[PlanningBundle, TaskBuildExecution]:
        """Bind one approved task to its dependency-complete acceptance scope."""
        tasks = {task.task_id: task for task in plan.plan.tasks}
        completed = set(self.completed_task_ids)
        if (
            len(self.completed_task_ids) != len(completed)
            or len(tasks) != len(plan.plan.tasks)
            or completed
            and self.previous is None
            or self.task.task_id not in tasks
            or self.task != tasks[self.task.task_id]
            or (self.task.task_id in completed and not self.revision_fingerprint)
            or not completed <= tasks.keys()
            or not set(self.task.depends_on) <= completed
            or any(not set(tasks[key].depends_on) <= completed for key in completed)
        ):
            raise ConflictError(
                "Task scope differs from the approved dependency graph."
            )
        selected = completed | {self.task.task_id}
        active = {
            key
            for task in tasks.values()
            if task.task_id in selected
            for key in task.test_ids
        }
        if (
            not active
            or not active <= case_ids
            or (not self.task.test_ids and not staging_verification)
        ):
            raise ConflictError(
                "Every delivery task requires original acceptance cases."
            )
        if (
            not self.revision_fingerprint
            and self.previous
            and not self.failed_on_inherited_source
            and {task.task_id for task in self.previous.project.tasks}
            != completed
            | (
                {self.task.task_id}
                if self.previous.task_execution
                and self.previous.task_execution.task_id == self.task.task_id
                else set()
            )
        ):
            raise ConflictError(
                "Previous source does not match the completed task chain."
            )
        if self.revision_fingerprint and (
            completed != tasks.keys()
            or self.previous is None
            or {task.task_id for task in self.previous.project.tasks} != completed
        ):
            raise ConflictError(
                "Task revisions require the complete tested application."
            )
        scoped = plan.model_copy(
            update={
                "plan": plan.plan.model_copy(
                    update={
                        "tasks": [
                            task for task in plan.plan.tasks if task.task_id in selected
                        ]
                    }
                ),
                "test_dependencies": [
                    case for case in plan.test_dependencies if case.test_id in active
                ],
            }
        )
        metadata = TaskBuildExecution(
            task_id=self.task.task_id,
            mode="revision" if self.revision_fingerprint else "implementation",
            revision_fingerprint=self.revision_fingerprint,
            revision_review=self.revision_review,
            revision_baseline_sha256=self.revision_baseline_sha256,
            revision_seed_artifact_id=self.revision_seed[0]
            if self.revision_seed
            else None,
            verification_seed_artifact_id=self.verification_seed_artifact_id,
            title=self.task.title,
            requirement_ids=self.task.requirement_ids,
            completed_task_ids=list(self.completed_task_ids),
            active_test_ids=sorted(active),
            pending_test_ids=sorted(case_ids - active),
            previous_artifact_id=self.previous_artifact_id,
            base_sha=self.base_sha,
            delivery_base_artifact_id=self.delivery_base_artifact_id,
            commit_type="fix" if self.revision_fingerprint else self.task.commit_type,
        )
        return scoped, metadata
