"""Project workflow projections, durable outbox delivery and recipient-only reads.

The outbox is written in the domain transaction. Projection can be retried by
workers or a bell refresh; stable business keys preserve personal read state.
"""

import json
from collections import defaultdict
from collections.abc import Collection, Iterable, Sequence
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Literal, Required, TypedDict, Unpack
from uuid import UUID

from pydantic import JsonValue
from sqlalchemy import (
    ColumnElement,
    Row,
    Select,
    String,
    and_,
    case,
    cast,
    exists,
    func,
    or_,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from core.v1.services.agents.jobs.build_runs import is_build_execution
from core.v1.services.lifecycle.review_sections import REVIEW_SECTIONS as SECTIONS
from core.v1.services.notifications.live import signal_recipient
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import (
    AccessAssignment,
    AgentRun,
    Approval,
    Artifact,
    ArtifactChangeRequest,
    Conversation,
    Execution,
    GitHubDelivery,
    Message,
    Notification,
    NotificationOutbox,
    System,
    User,
)
from utils.v1.errors import (
    ENGINEERING_PROVIDER_ERRORS,
    PROVIDER_REQUEST_REJECTED,
    QUALITY_REVIEW_PAUSE,
    NotFoundError,
)
from utils.v1.project_access import project_open_condition
from utils.v1.section_access import can_edit_section

type NotificationRow = Row[
    tuple[Notification, str | None, str | None, str | None, bool, str]
]
type NotificationPayload = dict[str, JsonValue | UUID | datetime | list[UUID]]


class NotificationPagePayload(TypedDict):
    """A page of grouped notifications and the size of the visible result set."""

    items: list[NotificationPayload]
    total: int
    limit: int
    offset: int


class NotificationFields(TypedDict, total=False):
    """Stored event fields shared by the projector and the recipient upsert."""

    key: Required[str]
    kind: Required[str]
    title: Required[str]
    section: str | None
    subject_id: UUID | None
    revision: int | None
    href: str | None
    actor_id: UUID | None
    occurred_at: datetime | None
    actionable: bool
    details: dict[str, JsonValue] | None


GATES = dict(
    zip(
        (
            "context",
            "requirements",
            "data_mapping",
            "data_flow",
            "data_model",
            "architecture",
            "test_cases",
            "prototype",
            "synthetic_data",
            "implementation_planning",
            "build",
            "final_tests",
        ),
        SECTIONS.values(),
        strict=True,
    )
)


FAILURE_REASONS = {
    "provider_unavailable": "The AI service is temporarily unavailable.",
    "provider_timeout": "The AI service did not respond within the required time.",
    "provider_rate_limit": "The AI service is currently receiving more requests "
    "than it can process.",
    "provider_quota": "The AI service has reached its configured capacity limit.",
    "provider_invalid_response": "The AI response did not pass the required "
    "validation checks.",
    "provider_output_truncated": (
        "The model reached its output limit before the response "
        "finished. Review the affected section before retrying."
    ),
    "provider_invalid_request": PROVIDER_REQUEST_REJECTED,
    "provider_safety": (
        "The provider declined this generation. Review the inputs before resubmitting."
    ),
    "workflow_failed": "The workflow could not complete the requested step.",
}


async def failure_reason(session: AsyncSession, run: AgentRun) -> str:
    """Translate governed failure evidence into a project-safe notification reason."""
    generic = FAILURE_REASONS.get(run.error_code, FAILURE_REASONS["workflow_failed"])
    if run.error_code != "provider_invalid_response":
        return generic
    summaries = await session.scalars(
        select(Execution.result_summary)
        .where(
            Execution.system_id == run.system_id,
            Execution.system_version_id == run.system_version_id,
            Execution.correlation_id == run.correlation_id,
            Execution.status == "failed",
        )
        .order_by(Execution.started_at.desc())
        .limit(12)
    )
    for summary in summaries:
        try:
            record = json.loads(summary or "")
        except ValueError, TypeError:
            continue
        if not isinstance(record, dict):
            continue
        validation = record.get("validation")
        if isinstance(validation, dict) and isinstance(validation.get("category"), str):
            reason = {
                "schema": (
                    "The generated fields did not match the required format. "
                    "Review the affected artifact before retrying."
                ),
                "json": (
                    "The model returned an invalid JSON document. The incomplete "
                    "response was rejected."
                ),
                "empty": "The model returned no structured content.",
                "incomplete": "The model stopped before the document was complete.",
                "truncated": FAILURE_REASONS["provider_output_truncated"],
            }.get(validation.get("category"))
            if reason:
                return reason
        if record.get("failure_type") == "QualityReviewError":
            return QUALITY_REVIEW_PAUSE
        if record.get("failure_type") == "InvalidReviewResponseError":
            return (
                "The quality review could not substantiate its verdict. The "
                "artifact still needs a verified review."
            )
    return {
        "synthetic_data": (
            "The test dataset failed its fixture or coverage checks. "
            "Review its rows and setup against the approved ER and test "
            "cases."
        ),
        "test_cases": (
            "The acceptance tests failed their baseline or traceability "
            "checks. Review the case IDs, replacements and expected "
            "results."
        ),
        "prototype": (
            "The prototype failed validation. Inspect the screen, "
            "navigation or review findings in the project run."
        ),
        "data_model": (
            "The ER design failed a validation check. Review the entity "
            "keys, relationships and cited source material."
        ),
        "data_flow": (
            "The data flow failed validation. Open the run to check its cited "
            "sources, requirement coverage, branches and reachable outcomes."
        ),
    }.get(run.current_stage, generic)


def identity(value: str) -> str:
    """Derive the stored hash from a stable workflow event key."""
    return sha256(str(value).encode()).hexdigest()


def ids(value: UUID | str | list[UUID | str] | None) -> set[UUID]:
    """Normalize both legacy single reviewers and saved reviewer lists."""
    if not value:
        return set()
    return {UUID(str(item)) for item in (value if isinstance(value, list) else [value])}


async def membership(
    session: AsyncSession, project: System
) -> tuple[dict[UUID, set[str]], set[UUID], set[UUID]]:
    """Load active project roles, workspace administrators and workspace members."""
    rows = (
        (
            await session.execute(
                select(AccessAssignment)
                .join(User, User.id == AccessAssignment.user_id)
                .where(
                    User.status == "active",
                    AccessAssignment.status == "active",
                    or_(
                        AccessAssignment.workspace_id == project.workspace_id,
                        AccessAssignment.system_id == project.id,
                    ),
                )
            )
        )
        .scalars()
        .all()
    )
    workspace = {
        row.user_id for row in rows if row.workspace_id == project.workspace_id
    }
    admins = {
        row.user_id
        for row in rows
        if row.workspace_id == project.workspace_id
        and row.role_key == "workspace_admin"
    }
    roles = defaultdict(set)
    for row in rows:
        if row.system_id == project.id and row.user_id in workspace:
            roles[row.user_id].add(row.role_key)
    return roles, admins, workspace


async def put(
    session: AsyncSession,
    workspace_id: UUID,
    system_id: UUID | None,
    recipients: Iterable[UUID],
    *,
    key: str,
    kind: str,
    title: str,
    section: str | None = None,
    subject_id: UUID | None = None,
    revision: int | None = None,
    href: str | None = None,
    actor_id: UUID | None = None,
    occurred_at: datetime | None = None,
    actionable: bool = True,
    details: dict[str, JsonValue] | None = None,
) -> None:
    """Upsert each recipient's event and signal changes while preserving read state."""
    for user_id in sorted(set(recipients), key=str):
        statement = insert(Notification).values(
            workspace_id=workspace_id,
            system_id=system_id,
            user_id=user_id,
            actor_id=actor_id,
            event_key=identity(key),
            kind=kind,
            title=title[:240],
            details=details or {},
            section=section,
            subject_id=subject_id,
            section_revision=revision,
            href=href,
            requires_action=actionable,
            state="active",
            occurred_at=occurred_at or datetime.now(UTC),
        )
        excluded = statement.excluded
        changed = await session.scalar(
            statement.on_conflict_do_update(
                constraint="uq_notifications_recipient_event",
                set_={
                    "state": excluded.state,
                    "requires_action": excluded.requires_action,
                    "title": excluded.title,
                    "href": excluded.href,
                    "details": excluded.details,
                },
                where=or_(
                    Notification.state.is_distinct_from(excluded.state),
                    Notification.requires_action.is_distinct_from(
                        excluded.requires_action
                    ),
                    Notification.title.is_distinct_from(excluded.title),
                    Notification.href.is_distinct_from(excluded.href),
                    cast(Notification.details, JSONB).is_distinct_from(
                        cast(excluded.details, JSONB)
                    ),
                ),
            ).returning(Notification.id)
        )
        if changed is not None:
            await signal_recipient(session, workspace_id, user_id)


async def project_notifications(session: AsyncSession, system_id: UUID) -> None:
    """Reconcile the project's personal notifications with current workflow records."""
    project = await session.get(System, system_id, populate_existing=True)
    if project is None:
        return
    active = project.status not in {"archived", "deleted"}
    roles, admins, _ = await membership(session, project)
    owners = {user for user, values in roles.items() if "project_owner" in values}
    technical = {user for user, values in roles.items() if "technical_owner" in values}
    base = f"/systems/{project.id}/"
    candidates: list[tuple[UUID, NotificationFields]] = []

    def add(users: Iterable[UUID], **values: Unpack[NotificationFields]) -> None:
        """Collect an event for each distinct potential recipient."""
        for user in set(users):
            candidates.append((user, values))

    artifacts = (
        list(
            (
                await session.scalars(
                    select(Artifact)
                    .where(
                        Artifact.system_id == project.id,
                        Artifact.introduced_in_version_id == project.working_version_id,
                        Artifact.kind.in_(SECTIONS),
                    )
                    .order_by(Artifact.artifact_revision.desc(), Artifact.id.desc())
                )
            ).all()
        )
        if active
        else []
    )
    latest = {}
    for artifact in artifacts:
        latest.setdefault(artifact.kind, artifact)
    artifacts_by_id = {item.id: item for item in latest.values()}
    approvals = (
        list(
            (
                await session.scalars(
                    select(Approval).where(
                        Approval.system_id == project.id,
                        Approval.subject_id.in_(artifacts_by_id),
                        Approval.superseded_by_id.is_(None),
                        Approval.invalidated_at.is_(None),
                    )
                )
            ).all()
        )
        if artifacts_by_id
        else []
    )
    for approval in approvals:
        artifact = artifacts_by_id[approval.subject_id]
        section, path = SECTIONS[artifact.kind]
        if approval.status == "pending" and not approval.review_optional:
            named = ids(approval.reviewer_ids)
            eligible = {
                user
                for user, values in roles.items()
                if approval.required_role_key in values
                or (named and "reviewer" in values)
            }
            recipients = (
                named & eligible
                if named
                else {
                    user
                    for user, values in roles.items()
                    if approval.required_role_key in values
                }
            )
            if recipients:
                add(
                    recipients,
                    key=f"approval:{approval.id}",
                    kind="approval_required",
                    title=f"Review and approval required: {section}",
                    section=section,
                    subject_id=approval.id,
                    revision=artifact.artifact_revision,
                    href=f"{base}{path}?version={artifact.artifact_revision}",
                    occurred_at=approval.requested_at,
                )
            else:
                add(
                    admins,
                    key=f"unassigned:{approval.id}",
                    kind="assignment_changed",
                    title=f"Reviewer assignment required: {section}",
                    section=section,
                    subject_id=approval.id,
                    href=f"{base}settings#system-settings-reviews",
                    occurred_at=approval.requested_at,
                )
        elif approval.status == "changes_requested":
            add(
                (
                    owners
                    | {artifact.created_by_id}
                    | (technical if artifact.kind == "build_candidate" else set())
                )
                - {approval.approver_id},
                key=f"decision:{approval.id}",
                kind="changes_requested",
                title=f"Revision requested: {section}",
                section=section,
                subject_id=approval.id,
                revision=artifact.artifact_revision,
                href=f"{base}{path}?version={artifact.artifact_revision}",
                actor_id=approval.approver_id,
                occurred_at=approval.decided_at,
            )
    if artifacts_by_id:
        for request in await session.scalars(
            select(ArtifactChangeRequest).where(
                ArtifactChangeRequest.artifact_id.in_(artifacts_by_id)
            )
        ):
            artifact = artifacts_by_id[request.artifact_id]
            section, path = SECTIONS[artifact.kind]
            add(
                (
                    owners
                    | {artifact.created_by_id}
                    | (technical if artifact.kind == "build_candidate" else set())
                )
                - {request.requested_by_id},
                key=f"change:{request.id}",
                kind="changes_requested",
                title=f"Revision requested: {section}",
                section=section,
                subject_id=request.id,
                revision=artifact.artifact_revision,
                href=f"{base}{path}?version={artifact.artifact_revision}",
                actor_id=request.requested_by_id,
                occurred_at=request.created_at,
            )
    if active and project.current_stage == "context":
        reply = aliased(Message)
        question_rows = (
            await session.execute(
                select(
                    Message,
                    Conversation,
                    exists(
                        select(reply.id).where(
                            reply.reply_to_message_id == Message.id,
                            reply.sender_type == "user",
                        )
                    ).label("answered"),
                )
                .join(Conversation, Conversation.id == Message.conversation_id)
                .where(
                    Conversation.system_id == project.id,
                    Conversation.system_version_id == project.working_version_id,
                    Message.message_kind == "clarification_question",
                )
            )
        ).all()
        batches = {}
        for question, conversation, answered in question_rows:
            if question.question_batch_id:
                batches.setdefault(question.question_batch_id, ([], conversation))[
                    0
                ].append((question, answered))
        # Only the latest batch in each conversation is actionable.
        newest = {}
        for batch_id, (questions, conversation) in batches.items():
            current = newest.get(conversation.id)
            if current is None or max(q.created_at for q, _ in questions) > max(
                q.created_at for q, _ in current[1]
            ):
                newest[conversation.id] = (batch_id, questions, conversation)
        for batch_id, batch_questions, conversation in newest.values():
            questions = [
                q
                for q, answered in batch_questions
                if not answered and q.is_required is not False
            ]
            if not questions:
                continue
            eligible = {conversation.created_by_id} & (set(roles) | admins)
            add(
                eligible or admins,
                key=f"questions:{batch_id}",
                kind="human_input_required",
                title=(
                    "Clarification response required"
                    if len(questions) == 1
                    else f"Clarification responses required: {len(questions)} questions"
                ),
                section="Clarification questions",
                subject_id=batch_id,
                href=f"{base}context/clarification",
                occurred_at=min(q.created_at for q in questions),
            )
    run = (
        await session.scalar(
            select(AgentRun)
            .where(
                AgentRun.system_id == project.id,
                AgentRun.system_version_id == project.working_version_id,
                AgentRun.action != "chat",
            )
            .order_by(AgentRun.created_at.desc(), AgentRun.id.desc())
            .limit(1)
        )
        if active
        else None
    )
    if run:
        decision = (
            run.status == "waiting_human"
            and run.error_code == "build_decision_required"
        )
        if decision:
            answerers = {
                user
                for user, values in roles.items()
                if can_edit_section(project, user, values, "build_candidate")
            }
            add(
                answerers,
                key=f"build-decision:{run.id}",
                kind="human_input_required",
                title="Decision required: Code build",
                section="Code build",
                subject_id=run.id,
                href=f"{base}build/tasks?conversation=build",
                occurred_at=run.updated_at,
            )
        if (
            run.status == "failed"
            and run.error_code != "build_decision_required"
            and run.error_code not in ENGINEERING_PROVIDER_ERRORS
        ):
            stage_kinds = {
                "context": "context_package",
                "context_package": "context_package",
                "requirements": "requirement_baseline",
                "data_mapping": "data_mapping_feasibility",
                "data_flow": "data_flow_design",
                "data_model": "entity_relationship_design",
                "data_design": "data_mapping_feasibility",
                "solution_design": "architecture_design",
                "test_cases": "test_case_baseline",
                "interactive_prototype": "html_prototype",
                "synthetic_data": "synthetic_dataset",
                "planning": "implementation_plan",
                "build": "build_candidate",
                "test": "final_test_report",
            }
            stage = "build" if is_build_execution(run) else run.current_stage
            kind = stage_kinds.get(
                stage,
                stage_kinds.get(project.current_stage, "context_package"),
            )
            section, path = SECTIONS[kind]
            # Automated Build failures have an engineering alert and project activity.
            if kind != "build_candidate":
                add(
                    technical
                    | owners
                    | (
                        {run.created_by_id}
                        if project.current_stage != "build"
                        else set()
                    )
                    or admins,
                    key=f"incident:{run.id}",
                    kind="workflow_attention",
                    title=f"Workflow requires attention: {section}",
                    section=section,
                    subject_id=run.id,
                    href=f"{base}{path}",
                    occurred_at=run.completed_at or run.updated_at,
                    details={
                        "message": f"The {section} workflow could not complete. "
                        "Previously saved work and recorded approvals have been "
                        "retained.",
                        "guidance": "Review the section status and available results. "
                        "If a retry is available, address the reported issue before "
                        "retrying. "
                        "Contact your project owner or workspace administrator if "
                        "assistance is required.",
                        "reference": str(run.id),
                        "reason": await failure_reason(session, run),
                    },
                )
    if active and artifacts_by_id:
        for delivery in await session.scalars(
            select(GitHubDelivery).where(
                GitHubDelivery.system_id == project.id,
                GitHubDelivery.artifact_id.in_(artifacts_by_id),
            )
        ):
            if delivery.receipt.get("status") in {"failed", "blocked"}:
                add(
                    technical or admins,
                    key=f"delivery:{delivery.id}",
                    kind="workflow_attention",
                    title="Repository delivery requires attention",
                    section="Code build",
                    subject_id=delivery.id,
                    href=f"{base}build/tasks",
                    occurred_at=delivery.updated_at,
                    details={
                        "message": "The validated application could not be delivered "
                        "to the connected repository. Recorded validation results "
                        "have been retained.",
                        "guidance": "Review the repository connection and delivery "
                        "status before retrying.",
                        "reference": str(delivery.id),
                        "reason": "Repository delivery could not be confirmed.",
                    },
                )
    wanted = {
        (user, identity(values["key"]))
        for user, values in candidates
        if user in roles or user in admins
    }
    existing = list(
        (
            await session.scalars(
                select(Notification).where(
                    Notification.system_id == project.id,
                    Notification.state == "active",
                    Notification.requires_action.is_(True),
                )
            )
        ).all()
    )
    changed_recipients = set()
    for row in existing:
        if (row.user_id, row.event_key) not in wanted:
            changed_recipients.add(row.user_id)
            row.state = (
                "superseded"
                if not active
                or any(
                    a.id == row.subject_id and a.status == "pending" for a in approvals
                )
                or (
                    row.kind == "workflow_attention"
                    and run is not None
                    and (
                        row.subject_id != run.id
                        or row.section == SECTIONS["build_candidate"][0]
                        or run.error_code in ENGINEERING_PROVIDER_ERRORS
                    )
                    and row.event_key == identity(f"incident:{row.subject_id}")
                )
                or row.section_revision
                and not any(
                    SECTIONS[a.kind][0] == row.section
                    and a.artifact_revision == row.section_revision
                    for a in latest.values()
                )
                else "resolved"
            )
            row.requires_action = False
    for user_id in changed_recipients:
        await signal_recipient(session, project.workspace_id, user_id)
    for user, values in sorted(
        candidates, key=lambda item: (str(item[0]), item[1]["key"])
    ):
        if user in roles or user in admins:
            await put(session, project.workspace_id, project.id, {user}, **values)


async def person_names(session: AsyncSession, user_ids: Collection[UUID]) -> str:
    """Format reviewer names for display, summarizing long recipient lists."""
    users = (
        list(
            await session.scalars(
                select(User)
                .where(User.id.in_(user_ids))
                .order_by(User.username, User.email)
            )
        )
        if user_ids
        else []
    )
    names = [
        (user.username or user.email.split("@")[0])
        .replace(".", " ")
        .replace("_", " ")
        .replace("-", " ")
        .title()
        for user in users
    ]
    if len(names) > 4:
        return ", ".join(names[:3]) + f" and {len(names) - 3} others"
    return (
        ", ".join(names[:-1]) + " and " + names[-1]
        if len(names) > 1
        else names[0]
        if names
        else "the assigned reviewer"
    )


async def section_reviewers(session: AsyncSession, project: System, kind: str) -> str:
    """Describe the project members currently eligible to edit this section."""
    roles, _, _ = await membership(session, project)
    eligible = {
        user
        for user, values in roles.items()
        if can_edit_section(project, user, values, kind)
    }
    return await person_names(session, eligible)


async def next_review_handoff(session: AsyncSession, project: System, kind: str) -> str:
    """Describe the next outstanding section review or completed handover."""
    following = list(SECTIONS)[list(SECTIONS).index(kind) + 1 :]
    artifacts = (
        list(
            await session.scalars(
                select(Artifact)
                .where(
                    Artifact.system_id == project.id,
                    Artifact.introduced_in_version_id == project.working_version_id,
                    Artifact.kind.in_(following),
                )
                .order_by(Artifact.artifact_revision.desc(), Artifact.id.desc())
            )
        )
        if following
        else []
    )
    latest = {}
    for artifact in artifacts:
        latest.setdefault(artifact.kind, artifact)
    approvals = (
        list(
            await session.scalars(
                select(Approval).where(
                    Approval.subject_id.in_(
                        [artifact.id for artifact in latest.values()]
                    ),
                    Approval.invalidated_at.is_(None),
                    Approval.superseded_by_id.is_(None),
                )
            )
        )
        if latest
        else []
    )
    for next_kind in following:
        artifact = latest.get(next_kind)
        decisions = [
            approval
            for approval in approvals
            if artifact and approval.subject_id == artifact.id
        ]
        if decisions and all(approval.status == "approved" for approval in decisions):
            continue
        names = await section_reviewers(session, project, next_kind)
        label = SECTIONS[next_kind][0]
        return (
            f"{label} is ready for review and approval by {names}."
            if decisions and any(approval.status == "pending" for approval in decisions)
            else f"Next, {label} will be prepared for review and approval by {names}."
        )
    roles, _, _ = await membership(session, project)
    owners = {user for user, values in roles.items() if "project_owner" in values}
    names = await person_names(session, owners) if owners else "the project team"
    return (
        "All lifecycle reviews are complete. "
        f"The handover package is available for {names} to review."
    )


async def review_context(
    session: AsyncSession, project: System, notice: Notification
) -> dict[str, str]:
    """Describe the current outcome and next action for a saved approval notice."""
    approval = await session.get(Approval, notice.subject_id)
    artifact = await session.get(Artifact, approval.subject_id) if approval else None
    if (
        not artifact
        or artifact.system_id != project.id
        or artifact.kind not in SECTIONS
    ):
        return {}
    label = SECTIONS[artifact.kind][0]
    reviewers = await section_reviewers(session, project, artifact.kind)
    if (
        approval.invalidated_at
        or approval.superseded_by_id
        or artifact.introduced_in_version_id != project.working_version_id
    ):
        return {
            "title": f"{label} review updated",
            "message": f"This {label} review request has been replaced.",
            "guidance": (
                f"Continue with the current {label} review assigned to {reviewers}."
            ),
        }
    decisions = list(
        await session.scalars(
            select(Approval).where(
                Approval.subject_id == artifact.id,
                Approval.invalidated_at.is_(None),
                Approval.superseded_by_id.is_(None),
            )
        )
    )
    approved = [item for item in decisions if item.status == "approved"]
    if approved:
        names = await person_names(
            session, {item.approver_id for item in approved if item.approver_id}
        )
        completed = all(item.status == "approved" for item in decisions)
        return {
            "title": f"{label} approved" if completed else f"{label} approval recorded",
            "message": f"{label} was approved by {names}."
            if completed
            else (
                f"{names} recorded approval for {label}. "
                "Additional approval is required before this section is complete."
            ),
            "guidance": await next_review_handoff(session, project, artifact.kind)
            if completed
            else (
                f"Complete the remaining {label} approvals. "
                f"Review responsibility is assigned to {reviewers}."
            ),
        }
    if approval.status == "changes_requested":
        names = await person_names(
            session, {approval.approver_id} if approval.approver_id else set()
        )
        return {
            "title": f"Changes requested: {label}",
            "message": f"{names} requested changes to {label}.",
            "guidance": (
                "Address the recorded feedback, then submit the updated "
                f"{label} section for review by {reviewers}."
            ),
        }
    if notice.state != "active":
        return {
            "title": f"{label} reviewer updated",
            "message": f"Review responsibility for {label} has been updated.",
            "guidance": (
                f"{label} is now assigned to {reviewers} for review and approval."
            ),
        }
    return {
        "guidance": (
            f"Review {label} and record your approval or request changes. "
            "After the required approvals are complete, "
        )
        + (await next_review_handoff(session, project, artifact.kind)).removeprefix(
            "Next, "
        )
    }


async def assignment_notifications(
    session: AsyncSession, event: NotificationOutbox
) -> None:
    """Project workspace access and gate reviewer changes to eligible recipients."""
    payload = event.payload
    actor = UUID(payload["actor_id"]) if payload.get("actor_id") else None
    if event.system_id:
        project = await session.get(System, event.system_id)
        if project is None or project.status in {"archived", "deleted"}:
            return
        roles, admins, workspace = await membership(session, project)
        eligible = set(roles) | admins
    else:
        eligible = set(
            await session.scalars(
                select(AccessAssignment.user_id).where(
                    AccessAssignment.workspace_id == event.workspace_id,
                    AccessAssignment.status == "active",
                )
            )
        )
    if event.event_type == "access_assignments" and payload.get("user_id"):
        user = UUID(payload["user_id"])
        named_reviewer = (
            event.system_id
            and payload.get("role_key") == "reviewer"
            and any(
                user in ids(value)
                for value in (project.review_gate_approvers or {}).values()
            )
        )
        if user in eligible and user != actor and not named_reviewer:
            await put(
                session,
                event.workspace_id,
                event.system_id,
                {user},
                key=f"assignment:{event.id}",
                kind="assignment_changed",
                title="Project responsibilities updated"
                if event.system_id
                else "Workspace access updated",
                subject_id=event.subject_id,
                actor_id=actor,
                href=None,
                details={
                    "message": "Your project responsibilities have been updated."
                    if event.system_id
                    else "Your workspace access has been updated.",
                    "guidance": "Review your assigned responsibilities with your "
                    "project owner or workspace administrator. Review and approval "
                    "requests will be sent separately when the relevant section is "
                    "ready.",
                },
                occurred_at=event.created_at,
                actionable=False,
            )
    if event.event_type == "systems":
        before, after = (
            payload.get("old_reviewers") or {},
            payload.get("reviewers") or {},
        )
        changes = defaultdict(list)
        replacements = []
        for gate, (section, _) in GATES.items():
            if ids(before.get(gate)) == ids(after.get(gate)):
                continue
            if ids(before.get(gate)) and ids(after.get(gate)):
                replacements.append(
                    {
                        "label": section,
                        "previous_reviewers": [
                            await person_names(session, ids(before.get(gate)))
                        ],
                        "reviewers": [
                            await person_names(session, ids(after.get(gate)))
                        ],
                    }
                )
                continue
            for user in (ids(before.get(gate)) | ids(after.get(gate))) & eligible:
                changes[user].append(
                    {
                        "label": section,
                        "change": "assigned"
                        if user in ids(after.get(gate))
                        else "removed",
                    }
                )
        for user, sections in changes.items():
            assigned = [item for item in sections if item["change"] == "assigned"]
            title = (
                f"Reviewer assignment confirmed: {assigned[0]['label']}"
                if len(sections) == 1 and assigned
                else f"Reviewer assignments confirmed for {len(assigned)} sections"
                if len(assigned) == len(sections)
                else "Reviewer assignments updated"
            )
            await put(
                session,
                event.workspace_id,
                event.system_id,
                {user},
                key=f"reviewer:{event.id}",
                kind="assignment_changed",
                title=title,
                section=sections[0]["label"] if len(sections) == 1 else None,
                subject_id=event.id,
                occurred_at=event.created_at,
                actionable=False,
                details={
                    "message": "Your section reviewer assignments for this project "
                    "are listed below. This is an assignment summary; no review "
                    "or approval decision is requested by this notification.",
                    "guidance": "You will receive a separate notification when an "
                    "assigned section is available for review and approval. "
                    "That notification will include a link to the section.",
                    "sections": sections,
                },
            )

        if replacements:
            summary = " ".join(
                (
                    f"{item['reviewers'][0]} will continue the review and approval "
                    f"of {item['label']}, replacing {item['previous_reviewers'][0]}."
                )
                for item in replacements
            )
            await put(
                session,
                event.workspace_id,
                event.system_id,
                set(roles),
                key=f"reviewer-replacement:{event.id}",
                kind="assignment_changed",
                title="Project reviewer responsibilities updated",
                subject_id=event.id,
                actor_id=actor,
                occurred_at=event.created_at,
                actionable=False,
                details={
                    "message": summary,
                    "guidance": (
                        "The newly assigned reviewers will receive review requests "
                        "when their sections are ready. Other project responsibilities "
                        "and recorded approvals remain unchanged."
                    ),
                    "sections": replacements,
                },
            )


async def drain(session: AsyncSession, workspace_id: UUID | None = None) -> int:
    """Project a locked batch of pending outbox events and return its size."""
    query = (
        select(NotificationOutbox)
        .where(NotificationOutbox.processed_at.is_(None))
        .order_by(NotificationOutbox.created_at, NotificationOutbox.id)
        .limit(200)
        .with_for_update(skip_locked=True)
    )
    if workspace_id:
        query = query.where(NotificationOutbox.workspace_id == workspace_id)
    events = list((await session.scalars(query)).all())
    for event in events:
        if event.event_type in {"access_assignments", "systems"}:
            await assignment_notifications(session, event)
    dirty = {event.system_id for event in events if event.system_id}
    workspaces = {
        event.workspace_id
        for event in events
        if event.event_type == "access_assignments" and not event.system_id
    }
    if workspaces:
        dirty.update(
            await session.scalars(
                select(System.id).where(System.workspace_id.in_(workspaces))
            )
        )
    for system_id in sorted(dirty, key=str):
        await project_notifications(session, system_id)
    now = datetime.now(UTC)
    for event in events:
        event.processed_at = now
    await session.flush()
    return len(events)


def visible(
    principal: CurrentPrincipal, system_id: UUID | None = None
) -> Select[tuple[Notification]]:
    """Select recipient-owned notifications within the user's visible projects."""
    assigned = exists(
        select(AccessAssignment.id).where(
            AccessAssignment.user_id == principal.user_id,
            AccessAssignment.system_id == System.id,
            AccessAssignment.status == "active",
        )
    )
    statement = (
        select(Notification)
        .outerjoin(System, System.id == Notification.system_id)
        .where(
            Notification.workspace_id == principal.workspace_id,
            Notification.user_id == principal.user_id,
            or_(
                Notification.system_id.is_(None),
                and_(
                    System.workspace_id == principal.workspace_id,
                    System.status != "deleted",
                    project_open_condition(principal),
                    True if principal.is_workspace_admin else assigned,
                ),
            ),
        )
    )
    if system_id:
        statement = statement.where(Notification.system_id == system_id)
    return statement


async def refresh(session: AsyncSession, principal: CurrentPrincipal) -> None:
    """Commit available outbox work for the requesting user's workspace."""
    await drain(session, principal.workspace_id)
    await session.commit()


def group_key() -> ColumnElement[str]:
    """Group role notices by artifact and simultaneous assignments by project."""
    artifact_id = (
        select(Approval.subject_id)
        .where(Approval.id == Notification.subject_id)
        .correlate(Notification)
        .scalar_subquery()
    )
    return case(
        (
            Notification.kind == "approval_required",
            func.concat(
                "review:",
                cast(func.coalesce(artifact_id, Notification.id), String),
            ),
        ),
        (
            and_(
                Notification.kind == "assignment_changed",
                Notification.requires_action.is_(False),
                Notification.section.is_not(None),
            ),
            func.concat(
                "assignment:",
                cast(Notification.system_id, String),
                ":",
                cast(Notification.occurred_at, String),
            ),
        ),
        else_=cast(Notification.id, String),
    )


def historical_incident() -> ColumnElement[bool]:
    """Keep closed incidents and legacy engineering notices in history."""
    engineering_run = exists(
        select(AgentRun.id).where(
            AgentRun.id == Notification.subject_id,
            AgentRun.system_id == Notification.system_id,
            or_(
                Notification.section == SECTIONS["build_candidate"][0],
                AgentRun.error_code.in_(ENGINEERING_PROVIDER_ERRORS),
                AgentRun.status != "failed",
            ),
        )
    )
    return (Notification.kind == "workflow_attention") & (
        (Notification.state != "active") | engineering_run
    )


def feed_groups(
    statement: Select[tuple[Notification]],
    key: ColumnElement[str],
    *,
    view: Literal["inbox", "history"] = "inbox",
    unread_only: bool = False,
) -> Select[tuple[str, datetime, bool, bool]]:
    """Aggregate visible groups for the requested inbox or read-history view."""
    unread = func.bool_or(Notification.read_at.is_(None))
    historical = historical_incident()
    action = func.bool_or(
        and_(
            Notification.state == "active",
            Notification.requires_action.is_(True),
            ~historical,
        )
    )
    archived = or_(
        func.bool_and(historical),
        and_(
            ~action,
            ~unread,
            func.max(Notification.read_at) <= datetime.now(UTC) - timedelta(days=1),
        ),
    )
    groups = (
        statement.with_only_columns(
            key.label("group_id"),
            func.max(Notification.occurred_at).label("latest"),
            unread.label("unread"),
            action.label("needs_action"),
        )
        .group_by(key)
        .having(archived if view == "history" else ~archived)
    )
    return groups.having(unread) if unread_only else groups


def representative(rows: Sequence[NotificationRow]) -> NotificationRow:
    """Choose an actionable approval over a resolved role in the same group."""
    if rows[0][0].kind != "approval_required":
        return rows[0]
    # A completed role must not hide an actionable role on the same review.
    return max(
        rows,
        key=lambda result: (
            result[0].state == "active" and result[0].requires_action,
            result[0].state == "resolved",
        ),
    )


def item_payload(rows: Sequence[NotificationRow]) -> NotificationPayload:
    """Combine one group's display, recipient read state and available action."""
    newest = rows[0][0]
    row, name, project_key, actor, historical, _ = representative(rows)
    notifications = [item[0] for item in rows]
    combined = len(notifications) > 1
    return {
        **{
            key: getattr(row, key)
            for key in (
                "kind",
                "section",
                "section_revision",
            )
        },
        "state": "superseded" if historical and row.state == "active" else row.state,
        "requires_action": bool(row.requires_action and not historical),
        "id": newest.id,
        "occurred_at": newest.occurred_at,
        "title": (
            f"Reviewer assignments updated for {len(rows)} sections"
            if combined and row.kind == "assignment_changed"
            else f"Earlier issue in {row.section or 'the workflow'}"
            if historical
            else row.title
        ),
        "read_at": None
        if any(item.read_at is None for item in notifications)
        else max(item.read_at for item in notifications),
        "system_id": row.system_id,
        "project_name": name or project_key,
        "actor_email": actor,
        "notification_ids": [item.id for item in notifications],
        "section_count": 1
        if row.kind == "approval_required"
        else len(rows)
        if combined
        else len((row.details or {}).get("sections", [])) or 1,
        "opens_details": combined
        or row.kind in {"assignment_changed", "workflow_attention", "changes_requested"}
        or row.state != "active",
        "href": row.href
        if not combined
        and row.state == "active"
        and row.kind not in {"assignment_changed", "workflow_attention"}
        else None,
    }


async def notification_rows(
    session: AsyncSession, statement: Select[tuple[Notification]]
) -> Sequence[NotificationRow]:
    """Load selected notices with display names and group keys, newest first."""
    return (
        await session.execute(
            statement.add_columns(
                System.display_name,
                System.system_key,
                User.email,
                historical_incident(),
                group_key(),
            )
            .outerjoin(User, User.id == Notification.actor_id)
            .order_by(Notification.occurred_at.desc(), Notification.id.desc())
        )
    ).all()


async def list_notifications(
    session: AsyncSession,
    principal: CurrentPrincipal,
    *,
    system_id: UUID | None = None,
    unread_only: bool = False,
    limit: int = 20,
    offset: int = 0,
    view: Literal["inbox", "history"] = "inbox",
) -> NotificationPagePayload:
    """Page recipient-visible groups before loading their individual notices."""
    await refresh(session, principal)
    statement = visible(principal, system_id)
    key = group_key()
    groups = feed_groups(statement, key, view=view, unread_only=unread_only)
    total = await session.scalar(select(func.count()).select_from(groups.subquery()))
    page_keys = list(
        await session.scalars(
            groups.order_by(func.max(Notification.occurred_at).desc(), key.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    grouped = defaultdict(list)
    if page_keys:
        for result in await notification_rows(
            session, statement.where(key.in_(page_keys))
        ):
            value = result[-1]
            grouped[value].append(result)
    return {
        "items": [
            item_payload(grouped[value]) for value in page_keys if grouped[value]
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


async def counts(
    session: AsyncSession, principal: CurrentPrincipal, system_id: UUID | None = None
) -> dict[str, int]:
    """Count unread and actionable groups using the same inbox filter as the feed."""
    await refresh(session, principal)
    groups = feed_groups(visible(principal, system_id), group_key()).subquery()
    unread, needs_action = (
        await session.execute(
            select(
                func.count().filter(groups.c.unread),
                func.count().filter(groups.c.needs_action),
            ).select_from(groups)
        )
    ).one()
    return {"unread": unread, "needs_action": needs_action}


async def available_href(
    session: AsyncSession,
    principal: CurrentPrincipal,
    row: Notification,
    project: System | None,
) -> str | None:
    """Resolve a destination after checking current project and section authority."""
    if not project or project.status == "archived" or row.state != "active":
        return None
    if row.kind == "assignment_changed":
        return (
            row.href if row.requires_action and principal.is_workspace_admin else None
        )
    if row.kind == "approval_required":
        approval = await session.get(Approval, row.subject_id, populate_existing=True)
        if (
            not approval
            or approval.status != "pending"
            or approval.invalidated_at
            or approval.superseded_by_id
        ):
            return None
        artifact = await session.get(Artifact, approval.subject_id)
        if (
            not artifact
            or artifact.introduced_in_version_id != project.working_version_id
        ):
            return None
        latest_id = await session.scalar(
            select(Artifact.id)
            .where(
                Artifact.system_id == project.id,
                Artifact.kind == artifact.kind,
                Artifact.introduced_in_version_id == project.working_version_id,
            )
            .order_by(Artifact.artifact_revision.desc(), Artifact.id.desc())
            .limit(1)
        )
        roles, admins, _ = await membership(session, project)
        named = ids(approval.reviewer_ids)
        allowed = approval.required_role_key in roles.get(principal.user_id, set()) or (
            named and "reviewer" in roles.get(principal.user_id, set())
        )
        if (
            latest_id != artifact.id
            or not allowed
            or (named and principal.user_id not in named)
        ):
            return None
        label, path = SECTIONS[artifact.kind]
        return f"/systems/{project.id}/{path}?version={artifact.artifact_revision}"
    if row.kind == "human_input_required":
        # Projection revalidates the current question batch or blocking build run.
        return row.href if row.requires_action else None
    kind = next(
        (kind for kind, (label, _) in SECTIONS.items() if label == row.section), None
    )
    if kind and await session.scalar(
        select(Artifact.id)
        .where(
            Artifact.system_id == project.id,
            Artifact.kind == kind,
            Artifact.introduced_in_version_id == project.working_version_id,
        )
        .limit(1)
    ):
        return row.href
    return None


async def notification_detail(
    session: AsyncSession, principal: CurrentPrincipal, notification_id: UUID
) -> NotificationPayload:
    """Read an authorized notification group with current guidance and actions."""
    await refresh(session, principal)
    row = await session.scalar(
        visible(principal).where(Notification.id == notification_id)
    )
    if row is None:
        raise NotFoundError("Notification not found.")
    if row.system_id:
        # A click rechecks the selected project's current facts even if the worker
        # is still draining earlier events. A notice never unlocks a section.
        await project_notifications(session, row.system_id)
        await session.commit()
        await session.refresh(row)
    statement = visible(principal).where(Notification.id == row.id)
    if row.kind == "approval_required" or (
        row.kind == "assignment_changed" and not row.requires_action and row.section
    ):
        selected_key = await session.scalar(
            select(group_key()).where(Notification.id == row.id)
        )
        statement = visible(principal, row.system_id).where(group_key() == selected_key)
    rows = await notification_rows(session, statement)
    if not rows:
        raise NotFoundError("Notification not found.")
    item = item_payload(rows)
    row = representative(rows)[0]
    project = await session.get(System, row.system_id) if row.system_id else None
    details = row.details or {}
    sections = []
    if row.kind == "assignment_changed" and not row.requires_action:
        for notice, *_ in rows:
            assigned_sections = (notice.details or {}).get("sections", [])
            if not assigned_sections and notice.section:
                assigned_sections = [
                    {
                        "label": notice.section,
                        "change": "removed"
                        if notice.title.startswith("Your reviewer assignment")
                        else "assigned",
                    }
                ]
            sections.extend({**section, "href": None} for section in assigned_sections)
    else:
        for notice, *_ in rows:
            href = await available_href(session, principal, notice, project)
            sections.append(
                {
                    "label": notice.section or "Project details",
                    "revision": notice.section_revision,
                    "href": href,
                    "change": "review" if notice.kind == "approval_required" else None,
                }
            )
    if row.kind == "approval_required":
        sections = [
            next((section for section in sections if section["href"]), sections[0])
        ]
    messages = {
        "approval_required": "This section is available for your review and approval. "
        "Review its content before recording your decision.",
        "assignment_changed": "Your reviewer responsibilities for this project "
        "have been updated. "
        "This notification confirms the assignment only and does not request "
        "an approval decision.",
        "changes_requested": "A reviewer has requested revisions to this section. "
        "Review the recorded feedback before submitting an updated section for "
        "approval.",
        "human_input_required": "Your input is required before this workflow "
        "can continue. "
        "Review the outstanding questions or decisions in the relevant section.",
        "workflow_attention": "This workflow requires attention. Previously saved work "
        "and recorded approvals have been retained.",
    }
    if row.kind == "approval_required" and row.state != "active":
        messages["approval_required"] = (
            "This notification records an earlier review request. The request has "
            "been completed or replaced and cannot be used to approve an "
            "earlier revision."
        )
    guidance = details.get("guidance") or (
        "You will receive a separate notification when an assigned section is "
        "available "
        "for review and approval. That notification will include a link to the section."
        if row.kind == "assignment_changed" and not row.requires_action
        else (
            f"Review the requested action for {row.section or 'this project'} "
            "and complete the outstanding work."
        )
    )
    if row.kind == "assignment_changed" and not row.system_id:
        messages["assignment_changed"] = (
            "Your workspace access or role has been updated. "
            "This notification is provided for your information."
        )
        guidance = (
            "Contact your workspace administrator if you have questions "
            "about your access."
        )
    if row.kind == "assignment_changed" and row.requires_action:
        messages["assignment_changed"] = (
            "This section does not currently have an eligible reviewer. "
            "A workspace administrator must update the review policy before "
            "approval can proceed."
        )
    reason = details.get("reason")
    if (
        row.kind == "workflow_attention"
        and row.subject_id
        and reason in {None, FAILURE_REASONS["provider_invalid_response"]}
    ):
        run = await session.get(AgentRun, row.subject_id)
        if run and run.system_id == row.system_id:
            reason = await failure_reason(session, run)
    message = details.get("message") or messages[row.kind]
    if row.kind == "workflow_attention" and item["state"] != "active":
        message = "This entry records an earlier workflow interruption."
        guidance = ""
    destination = sections[0].get("href") if len(sections) == 1 else None
    return {
        **item,
        "href": destination,
        "opens_details": destination is None,
        "message": message,
        "guidance": guidance,
        "reference": details.get("reference"),
        "reason": reason,
        "sections": sections,
        **(
            await review_context(session, project, row)
            if row.kind == "approval_required" and project
            else {}
        ),
    }


async def mark_read(
    session: AsyncSession,
    principal: CurrentPrincipal,
    notification_id: UUID,
    is_read: bool,
    notification_ids: Collection[UUID] | None = None,
) -> None:
    """Verify every notice is visible before updating the group's read status."""
    requested = set(notification_ids or [notification_id]) | {notification_id}
    rows = list(
        await session.scalars(visible(principal).where(Notification.id.in_(requested)))
    )
    if len(rows) != len(requested):
        raise NotFoundError("Notification not found.")
    changed = False
    for row in rows:
        if bool(row.read_at) != is_read:
            row.read_at = datetime.now(UTC) if is_read else None
            changed = True
    if changed:
        await signal_recipient(session, principal.workspace_id, principal.user_id)
    await session.commit()


async def read_all(
    session: AsyncSession, principal: CurrentPrincipal, system_id: UUID | None = None
) -> None:
    """Mark unread inbox notices in the requested project or workspace as read."""
    ids_query = (
        visible(principal, system_id)
        .where(~historical_incident())
        .with_only_columns(Notification.id)
    )
    changed = await session.execute(
        update(Notification)
        .where(Notification.id.in_(ids_query), Notification.read_at.is_(None))
        .values(read_at=datetime.now(UTC))
    )
    if changed.rowcount:
        await signal_recipient(session, principal.workspace_id, principal.user_id)
    await session.commit()
