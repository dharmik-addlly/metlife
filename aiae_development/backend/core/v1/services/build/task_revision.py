"""Let the model select existing tasks affected by feedback.

Cache only matching inputs and prevent expansion beyond the approved task set.
"""

from __future__ import annotations

import hashlib
import json
import logging
from contextlib import suppress
from dataclasses import replace
from functools import partial
from itertools import batched
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import Field, create_model

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    request_digest,
)
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.build.checkpoint import extends_reviewed_qa, save_snapshot
from core.v1.services.build.correction_review import (
    CorrectionCriteria,
    CorrectionCriterion,
    current_task_review,
    revision_catalog,
)
from core.v1.services.build.model_generation import generate_checked
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import BuildBundle, BuildModel
from core.v1.services.build.validation import files_hash, input_manifest
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.planning.schemas import PlanningBundle
from model.database.v1 import GitHubConnection


class AffectedTask(BuildModel):
    """Identify the kind of work the original reviewer requested for one task."""

    task_id: str = Field(pattern=r"^TASK-[0-9]{3,}$")
    kind: Literal["application_source", "verification_or_evidence"]
    feedback_quote: str = Field(min_length=1)


class TaskRevisionSelection(BuildModel):
    """Select affected approved tasks with an explicit, evidence-bound repair kind."""

    targets: list[AffectedTask]
    rationale: str = Field(min_length=1)

    @property
    def task_ids(self) -> list[str]:
        """Retain the selected task order for scheduling and progress reporting."""
        return [target.task_id for target in self.targets]


class TaskRevisionTarget(AffectedTask):
    """Attach the current changes owned by an already selected task."""

    correction_ids: list[str]


class AllocatedTaskRevision(TaskRevisionSelection):
    """Schedule current task fixes and preserve regression checks for final review."""

    targets: list[TaskRevisionTarget] = Field(min_length=1)
    integrated_correction_ids: list[str] = Field(default_factory=list)


def revision_baseline_digest(
    evidence: ApprovedEvidence,
    integrated: BuildBundle,
    ancestor_id: str,
    destination: GitHubConnection | None,
    task_id: str,
) -> str | None:
    """Bind a revision to its approved inputs, integrated head and destination."""
    if evidence.prior is None:
        return None
    repository = None
    if destination is not None:
        if not all(
            (
                destination.id,
                destination.repository_id,
                destination.base_branch,
                destination.base_sha,
            )
        ):
            return None
        repository = [
            str(destination.id),
            destination.repository_id,
            destination.base_branch,
            destination.base_sha,
        ]
    identity = {
        "version": str(evidence.system_version_id),
        "inputs": [row.model_dump(mode="json") for row in input_manifest(evidence)],
        "prior": [str(evidence.prior.artifact_id), evidence.prior.checksum_sha256],
        "task": task_id,
        "ancestor": ancestor_id,
        "project": files_hash(integrated.project.files),
        "suite": integrated.verification.model_dump(mode="json"),
        "revisions": [
            row.model_dump(mode="json") for row in integrated.verification_revisions
        ],
        "repository": repository,
        "answers": evidence.build_decision_answers,
        "decisions": [
            (message.role, message.text) for message in evidence.decision_messages
        ],
    }
    encoded = json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def retains_reviewed_qa(candidate: BuildBundle, baseline: BuildBundle) -> bool:
    """Accept the same protected suite or an independently recorded successor."""
    return (
        candidate.verification == baseline.verification
        and candidate.verification_revisions == baseline.verification_revisions
    ) or extends_reviewed_qa(
        candidate, baseline.verification, baseline.verification_revisions
    )


def revision_draft_seed(
    saved: tuple[UUID, BuildBundle] | None,
    baseline: str | None,
    fingerprint: str,
    task_id: str,
    integrated: BuildBundle,
    *,
    unpublished: bool = False,
) -> tuple[str, BuildBundle] | None:
    """Reuse a measured, unfinished draft only under its original approved scope."""
    if not baseline or saved is None:
        return None
    artifact_id, candidate = saved
    metadata = candidate.task_execution
    if (
        not metadata
        or metadata.mode != "revision"
        or metadata.task_id != task_id
        or not metadata.revision_fingerprint
        or metadata.revision_fingerprint == fingerprint
        or metadata.revision_baseline_sha256 != baseline
        or candidate.inputs != integrated.inputs
        or set(metadata.completed_task_ids)
        != {row.task_id for row in integrated.project.tasks}
    ):
        return None
    checked = candidate.checks[-1]
    if candidate.status == "checks_passed" and not (
        unpublished
        and checked.passed
        and set(checked.executed_test_ids or ())
        == {case.test_id for case in candidate.verification.cases}
        and candidate.project.files != integrated.project.files
    ):
        return None
    if (
        checked.purpose != "baseline"
        or checked.project_sha256 != files_hash(candidate.project.files)
        or checked.verification_sha256 != files_hash(candidate.verification.files)
        or not retains_reviewed_qa(candidate, integrated)
    ):
        return None
    return str(artifact_id), candidate


def reviewed_head_qa(
    evidence: ApprovedEvidence,
    bound: GitHubConnection,
    integrated: BuildBundle,
    anchor_id: str,
    newest_first: list[tuple[UUID, BuildBundle]],
    *,
    initial_baseline_id: str | None = None,
) -> tuple[str, BuildBundle] | None:
    """Recover protected fixtures checked on the same delivered source and branch."""
    current, ancestor = integrated, anchor_id
    baseline_id = initial_baseline_id or anchor_id
    seed = None
    source = files_hash(integrated.project.files)
    expected = {row.test_id for row in integrated.verification.cases}
    for artifact_id, candidate in reversed(newest_first):
        task, check = candidate.task_execution, candidate.checks[-1]
        if (
            task is None
            or task.mode != "revision"
            or not task.revision_baseline_sha256
            or task.previous_artifact_id != ancestor
            or task.base_sha != bound.base_sha
            or candidate.inputs != integrated.inputs
            or candidate.runtime != integrated.runtime
            or not check.passed
            or set(check.executed_test_ids or ()) != expected
            or check.project_sha256 != source
            or files_hash(candidate.project.files) != source
            or check.verification_sha256 != files_hash(candidate.verification.files)
            or task.revision_baseline_sha256
            != revision_baseline_digest(
                evidence, current, baseline_id, bound, task.task_id
            )
        ):
            continue
        if (
            candidate.verification != current.verification
            or candidate.verification_revisions != current.verification_revisions
        ):
            if not extends_reviewed_qa(
                candidate, current.verification, current.verification_revisions
            ):
                continue
            seed = (
                str(artifact_id),
                candidate.model_copy(
                    update={"verification_policy_sha256": None, "diagnoses": []}
                ),
            )
        current, ancestor = candidate, str(artifact_id)
        baseline_id = ancestor
    return seed


async def revision_selection(
    provider: AIProvider,
    evidence: ApprovedEvidence,
    previous: BuildBundle,
    plan: PlanningBundle,
    root: Path,
) -> tuple[AllocatedTaskRevision, CorrectionCriteria] | None:
    """Cache only the exact source, feedback, model and instruction combination."""
    from core.v1.services.build.verification_generation import prototype_context

    instruction = load_agent_prompt(AgentPromptName.BUILD_TASK_REVISION)
    request = prototype_context(initial_request(evidence))
    selector = replace(
        request,
        system_instruction=instruction,
        response_schema=TaskRevisionSelection,
        prompt_version="build-task-revision-v3",
        thinking_level=gemini_config.GEMINI_ROUTING_THINKING_LEVEL,
        sources=tuple(
            sorted(
                (
                    source
                    for source in request.sources
                    if source.category
                    in {
                        "requirement_baseline",
                        "implementation_plan",
                        "test_case_baseline",
                    }
                ),
                key=lambda s: s.category != "implementation_plan",
            )
        ),
        messages=(
            *evidence.generation_messages,
            AIMessage(
                role="user",
                text=render_prompt(
                    "build/task_revision_messages",
                    "select_existing_feature_tasks_requiring_correction_current",
                    previous_project=json.dumps(
                        {
                            "task_mappings": {
                                t.task_id: t.paths
                                for t in previous.project.tasks
                            },
                            "files": {
                                f.path: len(f.content.splitlines())
                                for f in sorted(
                                    previous.project.files, key=lambda x: x.path
                                )
                            },
                        },
                        ensure_ascii=False,
                        separators=(",", ":"),
                    ),
                ),
            ),
        ),
    )
    digest = request_digest(
        selector,
        provider,
        evidence=evidence.fingerprint,
        source=files_hash(previous.project.files),
    )
    path = root / "task-revisions" / (digest + ".json")

    def validate(value: TaskRevisionSelection) -> None:
        """Reject invented task identities and duplicate revision selections."""
        if not value.rationale.strip():
            raise ValueError("Explain the selection or why no task requires revision.")
        if len(value.task_ids) != len(set(value.task_ids)) or not set(
            value.task_ids
        ) <= {task.task_id for task in plan.plan.tasks}:
            raise ValueError("Select unique existing approved task IDs only.")
        comments = [message.text for message in evidence.review_messages]
        for target in value.targets:
            if not target.feedback_quote.strip() or not any(
                target.feedback_quote in comment for comment in comments
            ):
                raise ValueError(
                    f"{target.task_id} needs an exact quote from the review."
                )

    selected = None
    if path.exists():
        try:
            selected = TaskRevisionSelection.model_validate_json(path.read_text())
            validate(selected)
        except ValueError:
            # Legacy task IDs and prose cannot establish application vs fixture work.
            selected = None
    if selected is None:
        selected = await generate_checked(
            provider,
            selector,
            validate,
            repair_checkpoint=path.with_suffix(".pending.json"),
        )
        save_snapshot(path, selected)

    # An empty shortlist is a routing result, never an approval or a reason
    # to manufacture a task from a heading in the reviewer's message.
    if not selected.targets:
        return None

    catalog = await revision_catalog(
        provider,
        request,
        evidence.review_messages,
        {c.test_id for c in previous.verification.cases},
        root / "correction-criteria",
    )
    named_review = current_task_review(evidence.review_messages)
    assigned_by_reviewer = {}
    if named_review and named_review[0] in {task.task_id for task in plan.plan.tasks}:
        task_id, heading, prose = named_review
        normalized_prose = " ".join(prose.split())
        assigned_by_reviewer = {
            row.criterion_id: task_id
            for row in catalog.criteria
            if " ".join(row.feedback_quote.split()) in normalized_prose
        }
        if assigned_by_reviewer and task_id not in selected.task_ids:
            selected = selected.model_copy(
                update={
                    "targets": [
                        *selected.targets,
                        AffectedTask(
                            task_id=task_id,
                            kind="verification_or_evidence",
                            feedback_quote=heading,
                        ),
                    ]
                }
            )

    # The fixed shortlist owns current work. Historic obligations may belong to
    # final integration without reopening the task that originally delivered them.
    task_details = {
        task.task_id: task.model_dump(
            include={"title", "acceptance_criteria", "test_ids"}
        )
        for task in plan.plan.tasks
        if task.task_id in selected.task_ids
    }
    routing = render_prompt("build/task_revision_messages", "assign_correction_owners")
    context = json.dumps(
        [
            dict(**target.model_dump(), **task_details[target.task_id])
            for target in selected.targets
        ],
        sort_keys=True,
        ensure_ascii=False,
    )
    groups = {key: [] for key in (*selected.task_ids, "integrated_review")}
    for criterion_id, owner in assigned_by_reviewer.items():
        groups[owner].append(criterion_id)
    # This bounds a single validation unit; the complete catalog has no size cap.
    catalog_digest = catalog.digest()
    unassigned = (
        row for row in catalog.criteria if row.criterion_id not in assigned_by_reviewer
    )

    async def allocate(batch: tuple[CorrectionCriterion, ...]) -> dict[str, str]:
        """Resolve independent owners against the same authorized task list."""
        rows = {
            row.criterion_id: row.model_dump(exclude={"criterion_id"}) for row in batch
        }
        message = context + "\n" + json.dumps(rows, sort_keys=True, ensure_ascii=False)
        group_digest = hashlib.sha256(
            json.dumps([digest, catalog_digest, routing, message]).encode()
        ).hexdigest()
        group_path = path.parent / "ownership" / (group_digest + ".json")
        owner_type = Literal[*groups]
        schema = create_model(
            "RevisionCorrectionOwners",
            __base__=BuildModel,
            **{key: (owner_type, ...) for key in rows},
        )
        assigned = None
        if group_path.exists():
            with suppress(ValueError):
                assigned = schema.model_validate_json(group_path.read_bytes())
        if assigned is None:
            try:
                assigned = await generate_checked(
                    provider,
                    replace(
                        request,
                        system_instruction=routing,
                        response_schema=schema,
                        prompt_version="build-correction-owners-v1",
                        thinking_level=gemini_config.GEMINI_ROUTING_THINKING_LEVEL,
                        sources=(),
                        messages=(AIMessage(role="user", text=message),),
                    ),
                    lambda _: None,
                    repair_checkpoint=group_path.with_suffix(".pending.json"),
                )
            except StructuredResponseError as exc:
                logging.getLogger(__name__).warning(
                    "Build correction ownership rejected for %s: %s",
                    tuple(rows),
                    exc.diagnostics,
                )
                raise
            save_snapshot(group_path, assigned)
        return assigned.model_dump()

    allocations = await run_independent(
        partial(allocate, batch) for batch in batched(unassigned, 16, strict=False)
    )
    for allocation in allocations:
        for key, owner in allocation.items():
            groups[owner].append(key)
    return AllocatedTaskRevision(
        targets=[
            TaskRevisionTarget(
                **target.model_dump(), correction_ids=groups[target.task_id]
            )
            for target in selected.targets
        ],
        rationale=selected.rationale,
        integrated_correction_ids=groups["integrated_review"],
    ), catalog
