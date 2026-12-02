"""Constrain a task to its approved requirements and cumulative tests.

Preserve frozen acceptance identities and separate pending work.
"""

from dataclasses import dataclass

from core.v1.services.build.schemas import (
    BuildBundle,
    ProjectFile,
    TaskBuildExecution,
    VerificationSuite,
)
from core.v1.services.planning.schemas import ImplementationTask, PlanningBundle
from utils.v1.errors import ConflictError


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

    def constrain(
        self, plan: PlanningBundle, case_ids: set[str]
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
        if not active or not active <= case_ids or not self.task.test_ids:
            raise ConflictError(
                "Every delivery task requires original acceptance cases."
            )
        if (
            not self.revision_fingerprint
            and self.previous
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
            title=self.task.title,
            requirement_ids=self.task.requirement_ids,
            completed_task_ids=list(self.completed_task_ids),
            active_test_ids=sorted(active),
            pending_test_ids=sorted(case_ids - active),
            previous_artifact_id=self.previous_artifact_id,
            base_sha=self.base_sha,
            commit_type="fix" if self.revision_fingerprint else self.task.commit_type,
        )
        return scoped, metadata
