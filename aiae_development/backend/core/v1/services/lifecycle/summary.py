"""Read exact-version workflow progress and review records.

The module assembles saved revisions, approver decisions and active run metadata
for the project's lifecycle and version history views.
"""

import json
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.jobs.build_runs import build_runs, is_build_execution
from core.v1.services.lifecycle.case_plan_hold import saved_test_plan_coverage
from core.v1.services.lifecycle.deliverable import (
    PENDING_ARCHITECTURE_DECISIONS,
    PENDING_TEST_DECISIONS,
)
from core.v1.services.lifecycle.evidence_queries import requirement_titles
from core.v1.services.lifecycle.execution_service import ExecutionService
from core.v1.services.lifecycle.review_draft import (
    ER_ANSWERS_REQUIRED,
    MODEL_QUESTIONS_PENDING,
    review_metadata,
)
from model.database.v1 import (
    AgentRun,
    Approval,
    ApprovalInput,
    Artifact,
    Conversation,
    Execution,
    Message,
)
from utils.v1.enum import MessageKind
from utils.v1.errors import NotFoundError, public_build_pause, public_review_message

REVIEWED_KINDS = (
    "understanding",
    "context_package",
    "requirement_baseline",
    "data_source_catalog",
    "data_mapping_feasibility",
    "data_flow_design",
    "entity_relationship_design",
    "architecture_design",
    "test_case_baseline",
    "html_prototype",
    "synthetic_dataset",
    "implementation_plan",
    "build_candidate",
    "final_test_report",
)


async def load_review_versions(
    session: AsyncSession, system_id: UUID, version_id: UUID, kind: str
) -> list[dict]:
    """List review records for an artifact kind in the requested project version."""
    if kind not in REVIEWED_KINDS:
        raise NotFoundError("Review history not found.")
    artifacts = list(
        await session.scalars(
            select(Artifact)
            .where(
                Artifact.system_id == system_id,
                Artifact.introduced_in_version_id == version_id,
                Artifact.kind == kind,
            )
            .order_by(Artifact.artifact_revision.desc(), Artifact.id.desc())
        )
    )
    return await artifact_review_records(
        session, system_id, version_id, artifacts, historical=True
    )


async def load_lifecycle_summary(
    session: AsyncSession,
    system_id: UUID,
    version_id: UUID,
    current_stage: str,
) -> dict:
    """Return the current artifact, approval and run records for each stage."""
    ranked = (
        select(
            Artifact.id,
            func.row_number()
            .over(
                partition_by=Artifact.kind,
                order_by=(Artifact.artifact_revision.desc(), Artifact.id.desc()),
            )
            .label("rank"),
        )
        .where(
            Artifact.system_id == system_id,
            Artifact.introduced_in_version_id == version_id,
            Artifact.kind.in_(REVIEWED_KINDS),
        )
        .subquery()
    )
    artifacts = list(
        await session.scalars(
            select(Artifact)
            .join(ranked, Artifact.id == ranked.c.id)
            .where(ranked.c.rank == 1)
        )
    )
    return {
        "current_stage": current_stage,
        "clarification": await _clarification_counts(session, system_id, version_id)
        if current_stage == "context"
        else None,
        "artifacts": {
            artifact.kind: record
            for artifact, record in zip(
                artifacts,
                await artifact_review_records(
                    session, system_id, version_id, artifacts
                ),
                strict=True,
            )
        },
        "runs": await _recent_runs(session, system_id, version_id, current_stage),
    }


async def artifact_review_records(
    session: AsyncSession,
    system_id: UUID,
    version_id: UUID,
    artifacts: list[Artifact],
    *,
    historical: bool = False,
) -> list[dict]:
    """Return workflow links and decisions for the requested artifact revisions."""
    artifact_ids = [artifact.id for artifact in artifacts]
    titles = await requirement_titles(
        session,
        version_id,
        {a.artifact_revision for a in artifacts if a.kind == "requirement_baseline"},
    )
    executions = {
        execution.output_artifact_id: execution
        for execution in await session.scalars(
            select(Execution)
            .where(
                Execution.system_id == system_id,
                Execution.output_artifact_id.in_(artifact_ids),
                Execution.thread_id.is_not(None),
            )
            .order_by(Execution.started_at, Execution.id)
        )
    }
    approvals = {artifact_id: [] for artifact_id in artifact_ids}
    answer_scopes = {}
    query = select(Approval).where(
        Approval.system_id == system_id,
        Approval.system_version_id == version_id,
        Approval.subject_id.in_(artifact_ids),
        Approval.superseded_by_id.is_(None),
    )
    if not historical:
        query = query.where(Approval.invalidated_at.is_(None))
    for approval in await session.scalars(
        query.order_by(Approval.requested_at, Approval.id)
    ):
        if approval.scope_text in {
            MODEL_QUESTIONS_PENDING,
            PENDING_ARCHITECTURE_DECISIONS,
            PENDING_TEST_DECISIONS,
        }:
            answer_scopes[approval.subject_id] = approval.scope_text
        approvals[approval.subject_id].append(
            {
                "role": approval.required_role_key,
                "assigned_user_ids": approval.reviewer_ids,
                "assigned_user_id": str(approval.assigned_user_id)
                if approval.assigned_user_id
                else None,
                "approver_id": str(approval.approver_id)
                if approval.approver_id
                else None,
                "status": approval.status,
                "comment": approval.comment,
                "review_waived": bool(
                    approval.review_optional
                    and approval.status == "approved"
                    and approval.approver_id is None
                ),
            }
        )
    dataset_ids = [
        artifact.id for artifact in artifacts if artifact.kind == "synthetic_dataset"
    ]
    dataset_designs = {}
    context_ids = [
        artifact.id for artifact in artifacts if artifact.kind == "context_package"
    ]
    context_bases = {}
    if context_ids:
        rows = await session.execute(
            select(Approval.subject_id, ApprovalInput.artifact_id)
            .join(
                ApprovalInput,
                ApprovalInput.approval_id == Approval.id,
            )
            .where(
                Approval.system_id == system_id,
                Approval.system_version_id == version_id,
                Approval.subject_id.in_(context_ids),
                ApprovalInput.input_role == "context_refresh_base",
            )
        )
        context_bases = dict(rows.all())
    if dataset_ids:
        design_rows = await session.execute(
            select(Approval.subject_id, ApprovalInput.artifact_id)
            .join(ApprovalInput, ApprovalInput.approval_id == Approval.id)
            .where(
                Approval.system_id == system_id,
                Approval.system_version_id == version_id,
                Approval.subject_id.in_(dataset_ids),
                ApprovalInput.input_role == "entity_relationship_design",
            )
            .distinct()
        )
        dataset_designs = dict(design_rows.all())
    records = []
    for artifact in artifacts:
        execution = executions.get(artifact.id)
        record = {
            "artifact_id": artifact.id,
            "revision": artifact.artifact_revision,
            "conversation_id": execution.thread_id if execution else None,
            "approvals": approvals[artifact.id],
        }
        if (
            artifact.kind == "entity_relationship_design"
            and answer_scopes.get(artifact.id) == MODEL_QUESTIONS_PENDING
        ):
            record["requires_er_answers"] = True
        if (
            artifact.kind == "architecture_design"
            and answer_scopes.get(artifact.id) == PENDING_ARCHITECTURE_DECISIONS
        ):
            record["requires_architecture_answers"] = True
        if artifact.kind == "test_case_baseline":
            coverage = None
            summary = execution.result_summary if execution else None
            if summary and summary.startswith('{"test_coverage":'):
                coverage = json.loads(summary)["test_coverage"]
            legacy_hold = answer_scopes.get(artifact.id) == PENDING_TEST_DECISIONS
            if legacy_hold and coverage is None:
                coverage = await saved_test_plan_coverage(
                    session, system_id, artifact.id
                )
            if coverage:
                record["test_coverage"] = coverage
            if legacy_hold and (coverage is None or coverage["blocked"]):
                record["test_approval_blocker"] = PENDING_TEST_DECISIONS
        if (
            artifact.kind in {"data_flow_design", "requirement_baseline"}
            and execution is not None
        ):
            record.update(review_metadata(execution.result_summary))
        if artifact.kind == "requirement_baseline":
            record["requirement_titles"] = titles.get(artifact.artifact_revision, {})
        if artifact.kind == "data_source_catalog" and execution is not None:
            selection = execution.source_selection_text
            if selection is not None and "," not in selection:
                record["source_artifact_ids"] = (
                    ExecutionService.decode_source_selection(selection)
                )
        if artifact.id in dataset_designs:
            record["entity_design_artifact_id"] = dataset_designs[artifact.id]
        if artifact.id in context_bases:
            record["based_on_artifact_id"] = context_bases[artifact.id]
        if (
            execution is not None
            and execution.agent_key == "requirements_working_draft"
        ):
            record["based_on_artifact_id"] = execution.source_selection_text
        records.append(record)
    return records


async def _recent_runs(
    session: AsyncSession, system_id: UUID, version_id: UUID, current_stage: str
) -> list[dict]:
    """Read the 30 latest non-chat workflow runs for this project version."""
    runs = await session.scalars(
        select(AgentRun)
        .where(
            AgentRun.system_id == system_id,
            AgentRun.system_version_id == version_id,
            AgentRun.action != "chat",
        )
        .order_by(AgentRun.created_at.desc(), AgentRun.id.desc())
        .limit(30)
    )
    runs = list(runs)
    active = [
        run.id
        for run in runs
        if run.status == "running" or (run.status == "queued" and run.started_at)
    ]
    stages = {}
    if active:
        # A run can span several deliverables and retry one of them. Identify
        # the latest deliverable, but time it from its first attempt.
        for run_id, kind, started in await session.execute(
            select(
                AgentRun.id,
                Execution.run_type,
                func.min(Execution.started_at),
            )
            .join(Execution, Execution.correlation_id == AgentRun.correlation_id)
            .where(
                AgentRun.id.in_(active),
                Execution.system_id == system_id,
                Execution.system_version_id == version_id,
                Execution.started_at
                >= func.coalesce(AgentRun.started_at, AgentRun.created_at),
                Execution.run_type.in_((*REVIEWED_KINDS, "context_clarification")),
            )
            .group_by(AgentRun.id, Execution.run_type)
            .order_by(func.max(Execution.started_at), Execution.run_type)
        ):
            stages[run_id] = {"stage_started_at": started, "stage_run_type": kind}
    build_ids = {run.id for run in runs if is_build_execution(run)}
    unstaged = [
        run.id
        for run in runs
        if run.action == "retry_current_step"
        and run.current_stage is None
        and run.status in {"queued", "running"}
    ]
    if unstaged and current_stage == "build":
        build_ids.update(
            await session.scalars(
                build_runs(system_id, version_id, include_unstaged=True)
                .where(AgentRun.id.in_(unstaged))
                .with_only_columns(AgentRun.id)
            )
        )
    current_build = next((run.id for run in runs if run.id in build_ids), None)
    return [
        {
            "id": run.id,
            "action": run.action,
            "is_build_execution": run.id in build_ids,
            "conversation_id": run.conversation_id,
            "status": run.status,
            "current_stage": run.current_stage,
            "current_step": run.current_step,
            "cancel_requested_at": run.cancel_requested_at,
            "created_at": run.created_at,
            "started_at": run.started_at,
            "event_sequence": run.event_sequence,
            **stages.get(run.id, {}),
            **(
                {"retry_eligible_at": run.lease_expires_at}
                if run.status == "queued"
                and run.current_step == "build_retry_scheduled"
                and run.lease_expires_at
                else {}
            ),
            **(
                {"data_design_step": run.request_payload.get("step")}
                if run.action in {"decide_data_design", "revise_data_design"}
                else {}
            ),
            "message": (
                public_build_pause(run.error_code, earlier=run.id != current_build)
                if run.id in build_ids and run.status == "failed"
                else None
            )
            or (
                public_review_message(run.current_message)
                if run.current_message
                else None
            ),
            "technical_pause": run.id == current_build
            and run.status == "failed"
            and public_build_pause(run.error_code) is not None,
            "error_code": run.error_code,
            **(
                {"requires_er_answers_for": run.request_payload.get("artifact_id")}
                if run.status == "failed"
                and run.action == "decide_data_design"
                and run.request_payload.get("step") == "model"
                and run.request_payload.get("decision") == "approve"
                and run.current_message == ER_ANSWERS_REQUIRED
                else {}
            ),
            **(
                {
                    "requires_architecture_answers_for": run.request_payload.get(
                        "artifact_id"
                    )
                }
                if run.status == "failed"
                and run.action == "decide_architecture"
                and run.request_payload.get("decision") == "approve"
                and run.current_message == PENDING_ARCHITECTURE_DECISIONS
                else {}
            ),
            **(
                {
                    "deferred": run.status == "queued"
                    and current_stage in {"intake", "context"},
                    "source_artifact_id": run.request_payload.get("source_artifact_id"),
                    "removes_artifact_id": run.request_payload.get(
                        "removes_artifact_id"
                    ),
                    **(
                        {
                            "replaces_artifact_id": run.request_payload[
                                "replaces_artifact_id"
                            ]
                        }
                        if run.request_payload.get("replaces_artifact_id")
                        else {}
                    ),
                    "feedback_id": run.request_payload.get("feedback_id"),
                    "base_artifact_id": run.request_payload.get("base_artifact_id"),
                }
                if run.action == "refresh_context"
                else {}
            ),
            **(
                {"replaces_package_id": run.request_payload["replaces_package_id"]}
                if run.action == "submit_answers"
                and run.request_payload.get("replaces_package_id")
                else {}
            ),
            **(
                {"source_artifact_ids": run.request_payload.get("source_artifact_ids")}
                if run.action == "start_data_design"
                else {}
            ),
        }
        for run in runs
    ]


async def load_revision_impact(
    session: AsyncSession, system_id: UUID, version_id: UUID, artifact_id: UUID
) -> list[dict]:
    """List the current downstream reviews that consume a version about to change."""
    from core.v1.services.lifecycle.decision_records import dependent_artifact_ids

    base = await session.get(Artifact, artifact_id)
    if (
        base is None
        or base.system_id != system_id
        or base.introduced_in_version_id != version_id
    ):
        raise NotFoundError("This version is not in the working project.")
    affected = select(Approval.subject_id).where(
        Approval.system_id == system_id,
        Approval.system_version_id == version_id,
        Approval.subject_id.in_(
            dependent_artifact_ids(system_id, version_id, artifact_id)
        ),
        Approval.invalidated_at.is_(None),
        Approval.superseded_by_id.is_(None),
        Approval.status.in_(("approved", "pending")),
    )
    rows = await session.execute(
        select(Artifact.id, Artifact.kind, Artifact.artifact_revision)
        .where(Artifact.id.in_(affected))
        .order_by(Artifact.artifact_revision.desc(), Artifact.id)
    )
    result = {}
    for id_, kind, revision in rows:
        result.setdefault(
            kind, {"artifact_id": id_, "kind": kind, "revision": revision}
        )
    return [result[kind] for kind in REVIEWED_KINDS if kind in result]


def latest_clarification_batch(system_id: UUID, version_id: UUID) -> Select:
    """Identify the batch used for this project's clarification progress."""
    return (
        select(Message.question_batch_id, Message.conversation_id)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(
            Conversation.system_id == system_id,
            Conversation.system_version_id == version_id,
            Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
            Message.question_batch_id.is_not(None),
        )
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(1)
    )


async def _clarification_counts(
    session: AsyncSession,
    system_id: UUID,
    version_id: UUID,
) -> dict | None:
    """Count required questions and answers for the active clarification batch."""
    latest = (
        await session.execute(latest_clarification_batch(system_id, version_id))
    ).first()
    if latest is None:
        return None
    batch_id, conversation_id = latest
    questions = list(
        await session.scalars(
            select(Message.id).where(
                Message.conversation_id == conversation_id,
                Message.question_batch_id == batch_id,
                Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
                Message.is_required.is_not(False),
            )
        )
    )
    answered = await session.scalar(
        select(func.count(Message.reply_to_message_id.distinct())).where(
            Message.conversation_id == conversation_id,
            Message.question_batch_id == batch_id,
            Message.message_kind == MessageKind.CLARIFICATION_ANSWER,
            Message.reply_to_message_id.in_(questions),
        )
    )
    return {"required": len(questions), "answered": answered or 0}
