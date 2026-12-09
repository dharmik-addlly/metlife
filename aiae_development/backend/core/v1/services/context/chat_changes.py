"""Start exact-version revisions from explicit project Conversation messages.

The model selects the target and wording. This module checks the user's message,
project role and current artifact, then delegates mutations to the existing lifecycle.
"""

import re
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.conversation.scope_service import ConversationScope
from core.v1.services.lifecycle.change_requests import request_artifact_changes
from core.v1.services.lifecycle.evidence_queries import (
    deliverable_stage,
    required_roles,
)
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.build import DecideBuildAction
from model.api.v1.context import DecideContextPackageAction, RefreshContextAction
from model.api.v1.conversation import RequirementChangeProposal, StageChangeProposal
from model.api.v1.data_design import DataDesignStep, DecideDataDesignAction
from model.api.v1.delivery_stage import (
    DecideArchitectureAction,
    DecideFinalTestsAction,
    DecideSyntheticDataAction,
)
from model.api.v1.planning import DecidePlanningAction
from model.api.v1.prototype import DecidePrototypeAction
from model.api.v1.requirements import ChangeRequestCreate, DecideTestCasesAction
from model.database.v1 import Approval, Artifact, Execution, Message
from utils.v1.enum import (
    ApprovalStatus,
    ContextDecision,
    RoleKey,
    SystemStatus,
)
from utils.v1.errors import AuthorizationError, ConflictError

_CONFIRM = re.compile(r"(?:do it|go ahead|apply (?:it|that|the change))\s*[.!]?", re.I)
_QUESTION = re.compile(
    r"^(?:what|why|when|where|who|how|does|is|are|should|would|could it)\b", re.I
)
_SUPPRESS = re.compile(
    r"\b(?:do not|don['’]t|never)\s+"
    r"(?:save|apply|execute|update|change|edit|revise|set|remove|add|replace|touch)"
    r"|\b(?:hypothetical|what if|only explain|just show|just explain|example of)\b",
    re.I,
)
_CHANGE = re.compile(
    r"\b(?:change|update|revise|make|set|add|remove|replace|fix|require|rename"
    r"|move|reorder|increase|reduce|shorten|extend|disable|enable"
    r"|should|must|needs to|needs? (?:at least|at most))\b",
    re.I,
)
_DATA_STEPS = {
    "data_mapping_feasibility": DataDesignStep.MAPPING,
    "data_flow_design": DataDesignStep.FLOW,
    "entity_relationship_design": DataDesignStep.MODEL,
}
_REVIEW_ACTIONS = {
    "architecture_design": (DecideArchitectureAction, "decide_architecture"),
    "test_case_baseline": (DecideTestCasesAction, "decide_test_cases"),
    "html_prototype": (DecidePrototypeAction, "decide_prototype"),
    "synthetic_dataset": (DecideSyntheticDataAction, "decide_synthetic_data"),
    "implementation_plan": (DecidePlanningAction, "decide_planning"),
    "build_candidate": (DecideBuildAction, "decide_build"),
    "final_test_report": (DecideFinalTestsAction, "decide_final_tests"),
}


def confirms_change(text: str) -> bool:
    """Recognize an unambiguous short confirmation of the latest proposal."""
    return bool(_CONFIRM.fullmatch(text.strip()))


def may_request_change(text: str) -> bool:
    """Never mutate the project for questions, examples, or explicit opt-outs."""
    text = text.strip()
    if text.startswith(('"', "'", "“", "‘", "`", ">")):
        return False
    return confirms_change(text) or bool(
        not _QUESTION.match(text)
        and not _SUPPRESS.search(text)
        and _CHANGE.search(text)
    )


async def previous_proposal(
    session: AsyncSession,
    human_turn: Message,
    principal: CurrentPrincipal,
) -> tuple[RequirementChangeProposal | None, StageChangeProposal | None, bool]:
    """Read the immediate prior reply to this user, preventing repeat application."""
    previous = await session.scalar(
        select(Message).where(
            Message.conversation_id == human_turn.conversation_id,
            Message.sequence_no == human_turn.sequence_no - 1,
        )
    )
    if previous is None or previous.reply_to_message_id is None:
        return None, None, False
    origin = await session.get(Message, previous.reply_to_message_id)
    if origin is None or origin.sender_id != principal.user_id:
        return None, None, False
    return (
        RequirementChangeProposal.model_validate(previous.requirement_change)
        if previous.requirement_change and not previous.change_run_id
        else None,
        StageChangeProposal.model_validate(previous.stage_change)
        if previous.stage_change and not previous.change_run_id
        else None,
        previous.change_run_id is not None,
    )


async def _pending_thread(
    session: AsyncSession, system_id: UUID, artifact_id: UUID
) -> UUID | None:
    """Find the generation checkpoint for an exact artifact still under review."""
    pending = await session.scalar(
        select(Approval.id)
        .where(
            Approval.system_id == system_id,
            Approval.subject_id == artifact_id,
            Approval.status == ApprovalStatus.PENDING,
            Approval.invalidated_at.is_(None),
            Approval.superseded_by_id.is_(None),
        )
        .limit(1)
    )
    if pending is None:
        return None
    thread = await session.scalar(
        select(Execution.thread_id)
        .where(
            Execution.system_id == system_id,
            Execution.output_artifact_id == artifact_id,
            Execution.status == "succeeded",
            Execution.thread_id.is_not(None),
        )
        .order_by(Execution.started_at.desc())
        .limit(1)
    )
    return UUID(thread) if thread else None


async def queue_chat_change(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    scope: ConversationScope,
    human_turn: Message,
    deliverables: dict[str, UUID],
    proposal: RequirementChangeProposal | None,
    stage_change: StageChangeProposal | None,
    correlation_id: UUID,
) -> UUID:
    """Save the requested change and queue one revision in the caller's transaction."""
    from core.v1.services.agents.jobs.service import AgentRunService
    from core.v1.services.requirements.approved_revision import queue_requirement_change

    if scope.system.status != SystemStatus.ACTIVE:
        raise ConflictError("This project is not active.")
    if proposal is not None:
        if deliverables.get("requirement_baseline") != proposal.artifact_id:
            raise ConflictError(
                "Requirements have changed. Request the change on the current version."
            )
        kind, artifact_id = "requirement_baseline", proposal.artifact_id
        target = (
            "New requirement"
            if proposal.requirement_id == "NEW"
            else proposal.requirement_id
        )
        change = f"{target} · {proposal.change}"
    elif (
        stage_change is not None
        and deliverables.get(stage_change.kind) == stage_change.artifact_id
    ):
        kind, artifact_id, change = (
            stage_change.kind,
            stage_change.artifact_id,
            stage_change.change,
        )
    else:
        raise ConflictError("Name the requirement or deliverable you want to change.")
    feedback_id = uuid5(NAMESPACE_URL, f"aiae:chat-change:{human_turn.id}")
    artifact = await session.get(Artifact, artifact_id)
    if (
        artifact is None
        or artifact.introduced_in_version_id != scope.system.working_version_id
    ):
        raise ConflictError("This change belongs to an earlier project version.")

    if kind in _DATA_STEPS or kind in _REVIEW_ACTIONS:
        if scope.system.current_stage != deliverable_stage(kind):
            raise ConflictError("This stage is no longer open for review.")
        if not scope.system_roles.intersection(required_roles(kind)):
            raise AuthorizationError(
                "An assigned reviewer must request changes to this version."
            )
        thread = await _pending_thread(session, system_id, artifact_id)
        if thread is None:
            raise ConflictError(
                "Chat can revise this deliverable while it awaits review."
            )
        change_request = dict(
            conversation_id=thread,
            artifact_id=artifact_id,
            decision=ContextDecision.REQUEST_CHANGES,
            comment=change,
            revise_after_request=True,
        )
        if kind in _DATA_STEPS:
            command = DecideDataDesignAction(
                action="decide_data_design", step=_DATA_STEPS[kind], **change_request
            )
        else:
            action_type, action = _REVIEW_ACTIONS[kind]
            command = action_type(action=action, **change_request)
        return (
            await AgentRunService.submit(
                session,
                principal,
                system_id,
                command,
                correlation_id,
                idempotency_key=f"chat-change-{human_turn.id}",
                commit=False,
            )
        ).id

    if kind == "context_package":
        thread = await _pending_thread(session, system_id, artifact_id)
        if thread is not None:
            if RoleKey.DATA_OWNER not in scope.system_roles:
                raise AuthorizationError(
                    "A Data Owner must request changes during Context review."
                )
            command = DecideContextPackageAction(
                action="decide_context_package",
                conversation_id=thread,
                package_artifact_id=artifact_id,
                decision=ContextDecision.REQUEST_CHANGES,
                comment=change,
                revise_after_request=True,
            )
            return (
                await AgentRunService.submit(
                    session,
                    principal,
                    system_id,
                    command,
                    correlation_id,
                    idempotency_key=f"chat-change-{human_turn.id}",
                    commit=False,
                )
            ).id
        if not principal.is_workspace_admin and not scope.system_roles.intersection(
            {
                RoleKey.DATA_OWNER,
                RoleKey.BUSINESS_OWNER,
                RoleKey.TECHNICAL_OWNER,
            }
        ):
            raise AuthorizationError(
                "A project owner must request changes to approved Context."
            )
    await request_artifact_changes(
        session,
        principal,
        system_id,
        artifact_id,
        ChangeRequestCreate(id=feedback_id, comment=change),
        correlation_id,
        commit=False,
    )
    if kind == "requirement_baseline":
        return (
            await queue_requirement_change(
                session,
                principal,
                system_id,
                artifact_id,
                feedback_id,
                correlation_id,
                commit=False,
            )
        ).id
    command = RefreshContextAction(
        action="refresh_context", base_artifact_id=artifact_id, feedback_id=feedback_id
    )
    return (
        await AgentRunService.submit(
            session,
            principal,
            system_id,
            command,
            correlation_id,
            idempotency_key=f"chat-change-{human_turn.id}",
            commit=False,
        )
    ).id
