"""Project the approval ledger into a read-only workspace inbox.

The inbox groups reviews visible to the signed-in user and resolves each
artifact's section so reviewers can navigate to the relevant project version.
"""

from collections import defaultdict
from collections.abc import Collection, Mapping
from uuid import UUID

from sqlalchemy import Select, and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from core.v1.services.lifecycle.evidence_queries import deliverable_stage
from core.v1.services.lifecycle.review_sections import REVIEW_SECTIONS
from model.api.v1.approval_inbox import ApprovalInbox, ApprovalInboxItem, ApprovalPerson
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import (
    AccessAssignment,
    Approval,
    Artifact,
    System,
    SystemVersion,
    User,
)
from utils.v1.project_access import project_open_condition
from utils.v1.review_gates import REVIEW_GATE_KINDS
from utils.v1.section_access import can_edit_section


def inbox_records(
    principal: CurrentPrincipal,
) -> Select[tuple[Approval, Artifact, System, int]]:
    """Select visible current review requests and recorded human decisions."""
    newer = aliased(Artifact)
    newer_revision = (
        select(newer.id)
        .where(
            newer.system_id == Artifact.system_id,
            newer.introduced_in_version_id == Artifact.introduced_in_version_id,
            newer.kind == Artifact.kind,
            or_(
                newer.artifact_revision > Artifact.artifact_revision,
                and_(
                    newer.artifact_revision == Artifact.artifact_revision,
                    newer.id > Artifact.id,
                ),
            ),
        )
        .correlate(Artifact)
        .exists()
    )
    project_member = (
        select(AccessAssignment.id)
        .where(
            AccessAssignment.system_id == System.id,
            AccessAssignment.user_id == principal.user_id,
            AccessAssignment.status == "active",
        )
        .correlate(System)
        .exists()
    )
    return (
        select(Approval, Artifact, System, SystemVersion.version_no)
        .join(
            Artifact,
            and_(
                Artifact.id == Approval.subject_id,
                Artifact.system_id == Approval.system_id,
                Artifact.introduced_in_version_id == Approval.system_version_id,
            ),
        )
        .join(System, System.id == Approval.system_id)
        .join(SystemVersion, SystemVersion.id == Approval.system_version_id)
        .where(
            System.workspace_id == principal.workspace_id,
            System.status != "deleted",
            project_open_condition(principal),
            True if principal.is_workspace_admin else project_member,
            or_(
                *(
                    and_(Approval.gate_key == gate, Artifact.kind == kind)
                    for gate, kind in REVIEW_GATE_KINDS.items()
                )
            ),
            or_(
                and_(
                    Approval.status == "pending",
                    Approval.review_optional.is_(False),
                    Approval.invalidated_at.is_(None),
                    Approval.superseded_by_id.is_(None),
                    Approval.system_version_id == System.working_version_id,
                    System.status != "archived",
                    ~newer_revision,
                ),
                and_(
                    Approval.status.in_(["approved", "changes_requested", "rejected"]),
                    Approval.approver_id.is_not(None),
                    Approval.decided_at.is_not(None),
                ),
            ),
        )
        .order_by(Approval.requested_at.desc(), Approval.id.desc())
    )


async def active_project_roles(
    session: AsyncSession, workspace_id: UUID, project_ids: Collection[UUID]
) -> dict[UUID, dict[UUID, set[str]]]:
    """Index the active roles of current workspace members by project and user."""
    if not project_ids:
        return {}
    assignment = aliased(AccessAssignment)
    active_workspace_member = (
        select(assignment.id)
        .where(
            assignment.user_id == AccessAssignment.user_id,
            assignment.workspace_id == workspace_id,
            assignment.status == "active",
        )
        .correlate(AccessAssignment)
        .exists()
    )
    roles = defaultdict(lambda: defaultdict(set))
    for system_id, user_id, role in await session.execute(
        select(
            AccessAssignment.system_id,
            AccessAssignment.user_id,
            AccessAssignment.role_key,
        )
        .join(User, User.id == AccessAssignment.user_id)
        .where(
            AccessAssignment.system_id.in_(project_ids),
            AccessAssignment.status == "active",
            User.status == "active",
            active_workspace_member,
        )
    ):
        roles[system_id][user_id].add(role)
    return roles


def eligible_reviewers(
    project: System, approval: Approval, roles: Mapping[UUID, set[str]]
) -> set[UUID]:
    """Find eligible signers for this approval in its project and assigned pool."""
    named = set(approval.reviewer_ids)
    return {
        user_id
        for user_id, keys in roles.items()
        if can_edit_section(project, user_id, keys, approval.gate_key)
        and (not named or str(user_id) in named)
        and (approval.required_role_key in keys or (named and "reviewer" in keys))
    }


async def load_approval_inbox(
    session: AsyncSession, principal: CurrentPrincipal
) -> ApprovalInbox:
    """Assemble pending requests and past decisions visible to this principal."""
    rows = (await session.execute(inbox_records(principal))).all()
    roles = await active_project_roles(
        session,
        principal.workspace_id,
        {
            project.id
            for approval, _, project, _ in rows
            if approval.status == "pending"
        },
    )
    pending = {}
    completed = []
    stopped_groups = set()
    person_ids = set()
    for approval, artifact, project, version in rows:
        section, path = REVIEW_SECTIONS[artifact.kind]
        # Stage links resolve revisions in the working project version only.
        href = (
            f"/systems/{project.id}/{path}?version={artifact.artifact_revision}"
            if project.working_version_id == approval.system_version_id
            else None
        )
        values = dict(
            project_id=project.id,
            project_name=project.display_name or project.system_key,
            project_version=version,
            section=section,
            revision=artifact.artifact_revision,
            status=approval.status,
            href=href,
        )
        key = (artifact.id, approval.approval_group_id)
        if approval.status == "pending":
            if project.current_stage != deliverable_stage(artifact.kind):
                continue
            reviewers = eligible_reviewers(project, approval, roles.get(project.id, {}))
            person_ids.update(reviewers)
            person_ids.add(approval.requested_by_id)
            item = pending.setdefault(key, (approval, values, set()))
            item[2].update(reviewers)
        else:
            if approval.status in {"changes_requested", "rejected"}:
                stopped_groups.add(key)
            person_ids.add(approval.approver_id)
            completed.append((approval, values))

    names = {}
    if person_ids:
        for user_id, username, email in await session.execute(
            select(User.id, User.username, User.email).where(User.id.in_(person_ids))
        ):
            name = username or email.split("@", 1)[0]
            if name == name.lower():
                name = (
                    name.replace(".", " ").replace("_", " ").replace("-", " ").title()
                )
            names[user_id] = ApprovalPerson(id=user_id, name=name)

    inbox = ApprovalInbox()
    for key, (approval, values, reviewer_ids) in pending.items():
        if key in stopped_groups:
            continue
        item = ApprovalInboxItem(
            id=approval.approval_group_id,
            occurred_at=approval.requested_at,
            requested_by=names.get(approval.requested_by_id),
            reviewers=sorted(
                (names[user_id] for user_id in reviewer_ids if user_id in names),
                key=lambda person: (person.name.casefold(), person.id),
            ),
            **values,
        )
        (inbox.for_you if principal.user_id in reviewer_ids else inbox.waiting).append(
            item
        )
    for approval, values in sorted(
        completed, key=lambda row: (row[0].decided_at, row[0].id), reverse=True
    ):
        inbox.completed.append(
            ApprovalInboxItem(
                id=approval.id,
                occurred_at=approval.decided_at,
                decided_by=names.get(approval.approver_id),
                **values,
            )
        )
    return inbox
