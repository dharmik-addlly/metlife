"""Validate evidence manifests and coverage before generating or running a build.

These checks enforce approval identities, paths and coverage. They do not invent an
application, implement business rules or treat the model's own assertions as evidence.
"""

import ast
import hashlib
import re
from collections import Counter
from pathlib import Path, PurePosixPath

from core.v1.services.build.native_contract import (
    validate_native_project,
    validate_native_suite,
)
from core.v1.services.build.schemas import (
    BuildBundle,
    BuildProject,
    DeferredAcceptanceCase,
    ProjectFile,
    VerificationSuite,
)
from core.v1.services.build.verification_integrity import (
    case_requirement_links,
    reject_placeholder_assertions,
)
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.planning.preflight import (
    require_named_fixtures,
    require_test_owners,
)
from core.v1.services.planning.schemas import ImplementationTask, PlanningBundle
from core.v1.services.planning.test_dependencies import UNMAPPED_TEST_NOTE
from core.v1.services.prototype.preview import render_preview
from core.v1.services.prototype.schemas import PrototypeBundle, PrototypeInput
from core.v1.services.requirements.case_baseline import (
    deferred_tests,
    optional_case_holds,
    post_deployment_cases,
)
from model.api.v1.build_runtime import BuildRuntimeProfile
from utils.v1.errors import ConflictError


def _generation_policy(before_correction_review: bool) -> str:
    """Read the controller sources once while importing this worker."""
    root = Path(__file__).parent
    digest = hashlib.sha256()
    for name in (
        "validation.py",
        "preflight.py",
        "checkpoint.py",
        "correction_review.py",
        "coding_agent.py",
        "coding_tools.py",
        "diagnosis.py",
        "source_evidence.py",
        "runtime_seeds.py",
        "client_preflight.py",
        "drafting.py",
        "editing.py",
        "model_generation.py",
        "outcome_review.py",
        "prompt_context.py",
        "runtime_selection.py",
        "structured_generation.py",
        "task_generation.py",
        "verification_generation.py",
        "verification_integrity.py",
        "verification_revision.py",
        "verification_strength.py",
        "task_scope.py",
        "../planning/test_dependencies.py",
        "../planning/preflight.py",
        "../requirements/case_baseline.py",
        "../agents/runtime/quality_review.py",
        "../agents/runtime/code_evidence.py",
        "../agents/runtime/review_references.py",
    ):
        if before_correction_review and name == "correction_review.py":
            # This reviewer runs only after the native execution receipt exists.
            continue
        digest.update(name.encode() + b"\0" + (root / name).read_bytes())
    return digest.hexdigest()


_GENERATION_POLICIES = {before: _generation_policy(before) for before in (False, True)}


def generation_policy_identity(*, before_correction_review: bool = False) -> str:
    """Use the resident generation code for the lifetime of this worker."""
    return _GENERATION_POLICIES[before_correction_review]


def build_decision_id(note: str) -> str:
    """Give the exact wording a stable identifier."""
    return "DEC-" + hashlib.sha256(note.encode()).hexdigest()[:16]


def task_is_runnable(task: ImplementationTask) -> bool:
    """A proposed task can run unless the approved task has an explicit blocker."""
    return task.readiness != "blocked" and not task.blockers


def plan_decisions(plan: PlanningBundle, prototype: PrototypeBundle) -> set[str]:
    """Collect the questions shown in Conversation and supplied to Build."""
    return set(
        plan.plan.open_decisions
        + prototype.plan.open_decisions
        + [note for task in plan.plan.tasks for note in task.open_decisions]
        + [note for screen in prototype.plan.screens for note in screen.open_decisions]
    )


def deferred_acceptance_cases(
    baseline: str, candidates: set[str]
) -> list[DeferredAcceptanceCase]:
    """Record selected holds and operational checks separately from executed tests."""
    if not candidates:
        return []
    holds = deferred_tests(baseline)
    selected = candidates.intersection(holds)
    if not selected:
        return []
    links = case_requirement_links(baseline)
    return [
        DeferredAcceptanceCase(
            test_id=key, requirement_ids=sorted(links[key]), reason=holds[key]
        )
        for key in sorted(selected)
    ]


def open_build_decisions(evidence: ApprovedEvidence) -> set[str]:
    """Collect notes without deciding which ones require business authority."""
    sources = {s.category: s.content for s in evidence.execution_sources()}
    plan = PlanningBundle.model_validate_json(sources["implementation_plan"])
    return actionable_plan_decisions(
        plan,
        PrototypeBundle.model_validate_json(sources["html_prototype"]),
        str(sources["test_case_baseline"]),
    )


def actionable_plan_decisions(
    plan: PlanningBundle, prototype: PrototypeBundle, test_baseline: str
) -> set[str]:
    """Use the same decision inventory in Build and Conversation."""
    unmapped = {
        case.test_id for case in plan.test_dependencies if case.status == "unmapped"
    }
    deferred = unmapped.intersection(deferred_tests(test_baseline))
    prefixes = tuple(key + UNMAPPED_TEST_NOTE for key in deferred)
    return {
        note
        for note in plan_decisions(plan, prototype)
        if not note.startswith(prefixes)
    }


class TaskInputBlocked(ConflictError):
    """An approved task or its prototype coverage blocks this task's implementation."""


def source_contract(
    evidence: ApprovedEvidence,
    resolved_decisions: set[str] = frozenset(),
    *,
    active_task_ids: set[str] | None = None,
) -> tuple[PlanningBundle, set[str]]:
    """Require the exact same approved baseline in the plan and prototype."""
    rows = (evidence, *evidence.additional)
    sources = {s.category: s.content for s in evidence.execution_sources()}
    plan = PlanningBundle.model_validate_json(sources["implementation_plan"])
    prototype = PrototypeBundle.model_validate_json(sources["html_prototype"])
    actual = {
        (r.artifact_id, r.object_id, r.source.category, r.checksum_sha256) for r in rows
    }
    from core.v1.services.lifecycle.evidence_queries import deliverable_inputs

    for bundle, kind in ((plan, "implementation_plan"), (prototype, "html_prototype")):
        expected = {
            (i.artifact_id, i.object_id, i.kind, i.checksum_sha256)
            for i in bundle.inputs
        }
        categories = {"requirement_baseline", *deliverable_inputs(kind)}
        if expected != {i for i in actual if i[2] in categories}:
            raise ConflictError("Build inputs differ from the approved plan/prototype.")
    baseline = str(sources["test_case_baseline"])
    unmapped = {
        case.test_id for case in plan.test_dependencies if case.status == "unmapped"
    }
    try:
        cases = set(case_requirement_links(baseline))
        deferred = set(post_deployment_cases(baseline)) | unmapped.intersection(
            optional_case_holds(baseline)
        )
    except ValueError as error:
        raise ConflictError(str(error)) from error
    scoped_tasks = [
        t
        for t in plan.plan.tasks
        if active_task_ids is None or t.task_id in active_task_ids
    ]
    scoped_requirements = {key for t in scoped_tasks for key in t.requirement_ids}
    owners = {key for t in plan.plan.tasks for key in t.requirement_ids}
    if any(not task_is_runnable(t) for t in scoped_tasks) or any(
        c.disposition == "blocked"
        and (
            active_task_ids is None
            or c.requirement_id in scoped_requirements
            or c.requirement_id not in owners
        )
        for c in prototype.plan.coverage
    ):
        raise TaskInputBlocked("Resolve approved-plan/prototype blockers before Build.")
    require_named_fixtures(baseline, str(sources["synthetic_dataset"]))
    require_test_owners(plan, baseline)
    if actionable_plan_decisions(plan, prototype, baseline) - resolved_decisions:
        raise ConflictError("Resolve approved-plan/prototype blockers before Build.")
    if not cases - deferred:
        raise ConflictError(
            "Build requires identifiable, executable baseline test cases."
        )
    active_plan = (
        plan.plan.model_copy(
            update={
                "tasks": [
                    task.model_copy(
                        update={
                            "test_ids": [
                                key for key in task.test_ids if key not in deferred
                            ]
                        }
                    )
                    for task in plan.plan.tasks
                ]
            }
        )
        if deferred
        else plan.plan
    )
    if plan.test_dependencies:
        from core.v1.services.planning.schemas import TestPrerequisites
        from core.v1.services.planning.test_dependencies import (
            validate_prerequisites,
            validate_test_placement,
        )

        validate_prerequisites(
            TestPrerequisites(cases=plan.test_dependencies),
            plan.plan,
            baseline,
        )
        active = [
            case for case in plan.test_dependencies if case.test_id not in deferred
        ]
        validate_test_placement(active_plan, active)
        if deferred:
            plan = plan.model_copy(update={"test_dependencies": active})
    if deferred:
        plan = plan.model_copy(update={"plan": active_plan})
    return plan, cases - deferred


def previous_build(evidence: ApprovedEvidence) -> BuildBundle | None:
    """Preserve frozen verification when revising the same approved input set."""
    if evidence.prior is None:
        return None
    previous = BuildBundle.model_validate_json(evidence.prior.source.content)
    actual = {
        (r.artifact_id, r.object_id, r.source.category, r.checksum_sha256)
        for r in (evidence, *evidence.additional)
    }
    saved = {
        (i.artifact_id, i.object_id, i.kind, i.checksum_sha256) for i in previous.inputs
    }
    return previous if actual == saved else None


def validate_files(files: list[ProjectFile]) -> None:
    """Reject duplicate names, prefix collisions and oversized combined source."""
    names = [f.path.casefold() for f in files]
    seen = set()
    duplicates = set()
    for name in names:
        if name in seen:
            duplicates.add(name)
        seen.add(name)
    if duplicates:
        raise ValueError(
            "Duplicate file paths (case-insensitive): "
            + ", ".join(sorted(duplicates))
            + ". Return exactly one complete file per path; combine conflicting "
            "versions without losing required content."
        )
    if sum(len(f.content.encode()) for f in files) > 1_500_000:
        raise ValueError("Combined project source exceeds the 1,500,000-byte limit.")
    if any(
        str(parent) in seen for name in names for parent in PurePosixPath(name).parents
    ):
        raise ValueError("A file cannot also be a parent directory.")


_MODEL_SETTINGS = {"VERTEX_MODEL", "GEMINI_MODEL", "VERTEX_MODEL_ID", "GEMINI_MODEL_ID"}


def _required_environment_key(node: ast.AST) -> str | None:
    """Recognize deployment settings that must come from the environment."""
    if not isinstance(node, ast.Call) or not node.args:
        return None
    if ast.unparse(node.func) not in {"os.getenv", "os.environ.get"}:
        return None
    key = node.args[0]
    if (
        isinstance(key, ast.Constant)
        and isinstance(key.value, str)
        and (
            key.value in _MODEL_SETTINGS
            or key.value.endswith(
                (
                    "JWT_SECRET",
                    "JWT_SECRET_KEY",
                    "SESSION_SECRET",
                    "SIGNING_KEY",
                    "SIGNING_SECRET",
                )
            )
        )
    ):
        return key.value
    return None


def _jwt_validation_issues(tree: ast.Module, path: str) -> list[str]:
    """Reject explicit PyJWT validation bypasses in generated application code."""
    decoders = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            decoders.update(
                (alias.asname or alias.name) + ".decode"
                for alias in node.names
                if alias.name == "jwt"
            )
        elif isinstance(node, ast.ImportFrom) and node.module == "jwt":
            decoders.update(
                alias.asname or alias.name
                for alias in node.names
                if alias.name == "decode"
            )
    if not decoders:
        return []
    issues = []
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call) or ast.unparse(call.func) not in decoders:
            continue
        for arg in call.keywords:
            if arg.arg != "options" or not isinstance(arg.value, ast.Dict):
                continue
            for key, value in zip(arg.value.keys, arg.value.values, strict=True):
                if (
                    isinstance(key, ast.Constant)
                    and key.value
                    in {"verify_iat", "verify_exp", "verify_nbf", "verify_signature"}
                    and isinstance(value, ast.Constant)
                    and value.value is False
                ):
                    issues.append(
                        f"{path}:{call.lineno}: Keep JWT {key.value} enabled. "
                        "Use real UTC for token timestamps. Apply an isolated "
                        "session clock only to inactivity checks."
                    )
    return issues


def _configuration_issues(files: list[ProjectFile]) -> list[str]:
    """Check deployment settings and token validation in application Python."""
    issues = []
    for file in files:
        path = PurePosixPath(file.path)
        if (
            path.suffix != ".py"
            or "tests" in path.parts
            or path.name.startswith("test_")
        ):
            continue
        try:
            tree = ast.parse(file.content)
        except SyntaxError:
            continue  # The runtime reports syntax errors with its own diagnostics.
        issues.extend(_jwt_validation_issues(tree, file.path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and (key := _required_environment_key(node)):
                defaults = [
                    *node.args[1:],
                    *(kw.value for kw in node.keywords if kw.arg == "default"),
                ]
            elif isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
                key = next(
                    (
                        key_value
                        for term in node.values[:-1]
                        if (key_value := _required_environment_key(term))
                    ),
                    None,
                )
                defaults = node.values[-1:]
            else:
                continue
            if key and any(
                isinstance(value, ast.Constant)
                and isinstance(value.value, (str, bytes))
                and value.value
                for value in defaults
            ):
                reason = (
                    "uses a hardcoded model fallback. Read the deployed model ID "
                    "from configuration and handle missing configuration explicitly."
                    if key in _MODEL_SETTINGS
                    else "uses a source-defined signing key fallback. Require operator "
                    "configuration at startup and give developer tests "
                    "explicit isolated values."
                )
                issues.append(f"{file.path}:{node.lineno}: {key} {reason}")
    return issues


def validate_project(
    project: BuildProject,
    plan: PlanningBundle,
    profile: BuildRuntimeProfile | None = None,
) -> None:
    """Require real files for every approved task without accepting new task IDs."""
    validate_files(project.files)
    paths = {f.path for f in project.files}
    issues = _configuration_issues(project.files)
    if profile:
        try:
            validate_native_project(project, profile)
        except ValueError as error:
            issues.append(str(error))
    elif project.runtime_id != "python-stdlib":
        raise ValueError(
            "Project runtime_id differs from the selected builtin profile."
        )
    elif not {"app.py", "README.md"}.issubset(paths):
        raise ValueError("Build requires app.py and README.md.")
    if not profile and not any(re.search(r"(^|/)test_\w+\.py$", p) for p in paths):
        raise ValueError("Build requires executable developer tests.")
    tasks = {t.task_id: set(t.requirement_ids) for t in plan.plan.tasks}
    counts = Counter(task.task_id for task in project.tasks)
    for task_id in sorted(tasks.keys() - counts.keys()):
        issues.append(
            f"Missing task mapping for {task_id}. Add its implemented paths and "
            f"requirement IDs {sorted(tasks[task_id])}. "
            "Omit unchanged mappings in repairs."
        )
    for task_id, count in counts.items():
        if task_id not in tasks:
            issues.append(f"Unapproved task mapping: {task_id}.")
        if count > 1:
            issues.append(f"Duplicate task mapping: {task_id}. Keep one entry.")
    for task in project.tasks:
        if task.task_id not in tasks:
            continue
        if set(task.requirement_ids) != tasks[task.task_id]:
            issues.append(
                f"{task.task_id} requires these exact requirement IDs: "
                f"{sorted(tasks[task.task_id])}."
            )
        if missing_paths := set(task.paths) - paths:
            issues.append(
                f"{task.task_id} source paths do not match. "
                f"Missing files: {sorted(missing_paths)}."
            )
    if issues:
        raise ValueError("\n".join(issues))


def reuse_approved_preview(
    project: BuildProject, evidence: ApprovedEvidence
) -> BuildProject:
    """Attach the canonical preview instead of asking the coder to redraw it."""
    source = next(
        row.source
        for row in evidence.additional
        if row.source.category == "html_prototype"
    )
    prototype = PrototypeBundle.model_validate_json(source.content)
    if not prototype.plan.screens:
        return project.model_copy(
            update={
                "files": [
                    file for file in project.files if file.path != "prototype.html"
                ]
            }
        )
    preview = ProjectFile(
        path="prototype.html",
        content=render_preview(
            prototype, notice="Approved prototype · simulated interactions"
        ),
    )
    files = [file for file in project.files if file.path != preview.path]
    return project.model_copy(update={"files": [*files, preview]})


def validate_suite(
    suite: VerificationSuite,
    cases: set[str],
    requirements: set[str],
    profile: BuildRuntimeProfile | None = None,
) -> None:
    """Verify independent tests have assertions for all original baseline IDs."""
    validate_files(suite.files)
    reject_placeholder_assertions(suite.files)
    methods = validate_native_suite(suite, profile) if profile else set()
    for file in () if profile else suite.files:
        if "/" in file.path or not re.fullmatch(r"test_\w+\.py", file.path):
            raise ValueError("Verification accepts only top-level test_*.py files.")
        for node in ast.walk(ast.parse(file.content)):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                if not any(
                    isinstance(n, ast.Assert)
                    or (
                        isinstance(n, ast.Call)
                        and isinstance(n.func, ast.Attribute)
                        and n.func.attr.startswith("assert")
                    )
                    for n in ast.walk(node)
                ):
                    raise ValueError("An independent test has no assertion.")
                methods.add(node.name)
    all_cases = [*suite.cases, *suite.platform_cases]
    if len(all_cases) != len(cases) or {c.test_id for c in all_cases} != cases:
        raise ValueError("Independent verification must cover every baseline case.")
    allowed = set(profile.platform_verification_capabilities) if profile else set()
    if any(c.capability not in allowed for c in suite.platform_cases):
        raise ValueError(
            "A platform case requires a provisioned controller capability."
        )
    for case in suite.cases:
        if (
            case.test_name not in methods
            or not set(case.requirement_ids) <= requirements
        ):
            raise ValueError(
                "Verification case references an unknown test/requirement."
            )


def files_hash(files: list[ProjectFile]) -> str:
    """Hash paths and bytes to bind real results to an exact source snapshot."""
    digest = hashlib.sha256()
    for file in sorted(files, key=lambda f: f.path):
        digest.update(file.path.encode() + b"\0" + file.content.encode() + b"\0")
        if file.executable:
            digest.update(b"executable\0")
    return digest.hexdigest()


def _executor_controller() -> str:
    """Fingerprint resident runner code separately from files copied at execution."""
    root = Path(__file__).parent
    digest = hashlib.sha256()
    for name in (
        "runner.py",
        "development.py",
        "profile_runner.py",
        "native_contract.py",
        "container_process.py",
        "formatting.py",
        "python_layout.py",
        "runtime_seeds.py",
        "coding_workspace.py",
        "coding_agent.py",
        "coding_tools.py",
        "coding_contracts.py",
        "coding_memory.py",
        "incremental_checks.py",
    ):
        digest.update(name.encode() + b"\0" + (root / name).read_bytes())
    return digest.hexdigest()


_EXECUTOR_CONTROLLER = _executor_controller()


def executor_identity() -> str:
    """Keep live inputs live when the executor copies them from disk."""
    root = Path(__file__).parent
    digest = hashlib.sha256(_EXECUTOR_CONTROLLER.encode())
    for name in (
        "check_harness.py",
        "coding_harness.py",
        "profile_harness.py",
        "runtime_profiles/react-fastapi.json",
    ):
        digest.update(name.encode() + b"\0" + (root / name).read_bytes())
    return digest.hexdigest()


def input_manifest(evidence: ApprovedEvidence) -> list[PrototypeInput]:
    """Preserve the immutable input identities used by every generated candidate."""
    return [
        PrototypeInput(
            artifact_id=r.artifact_id,
            object_id=r.object_id,
            kind=r.source.category,
            checksum_sha256=r.checksum_sha256,
        )
        for r in (evidence, *evidence.additional)
    ]
