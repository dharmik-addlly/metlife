"""Constrain a task to its approved requirements and cumulative tests.

Preserve frozen acceptance identities and separate pending work.
"""

import ast
import json
import re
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
from core.v1.services.build.verification_integrity import verification_case_citations
from core.v1.services.planning.schemas import ImplementationTask, PlanningBundle
from utils.v1.errors import ConflictError

_API_PATH = re.compile(r"/api/[A-Za-z0-9_.{}\-/]+")
_PATH_PARAMETER = re.compile(r"\{[^}]+\}")
_HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}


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


def coding_api_operations(
    suite: VerificationSuite, active: set[str] | None
) -> dict[str, list[str]]:
    """Surface the exact API operations used by active Python acceptance cases."""
    selected = {case.test_id for case in suite.cases} if active is None else active
    approved = {
        _PATH_PARAMETER.sub("{parameter}", path)
        for path in _API_PATH.findall(suite.contract)
    }
    if not approved:
        return {}
    operations: dict[str, list[str]] = {}
    for test_id, (path, body) in verification_case_citations(suite, selected).items():
        if not path.endswith(".py"):
            continue
        for node in ast.walk(ast.parse(dedent(body))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in _HTTP_METHODS
                and node.args
                and (match := _API_PATH.search(_operation_path(node.args[0])))
                and match[0] in approved
            ):
                operation = f"{node.func.attr.upper()} {match[0]}"
                linked = operations.setdefault(operation, [])
                if test_id not in linked:
                    linked.append(test_id)
    return {key: sorted(value) for key, value in sorted(operations.items())}


def coding_contract(suite: VerificationSuite, active: set[str] | None) -> str:
    """Expose required interfaces without sharing the frozen acceptance source."""
    context = coding_verification(suite, active).model_dump(exclude={"files"})
    if operations := coding_api_operations(suite, active):
        context["active_case_api_operations"] = operations
    return json.dumps(context, ensure_ascii=False, separators=(",", ":"))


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
