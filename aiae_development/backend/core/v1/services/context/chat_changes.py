"""Start exact-version revisions from explicit project Conversation messages.

The model selects the target and wording. This module checks the user's message,
project role and current artifact, then delegates mutations to the existing lifecycle.
"""

import re
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.schemas import (
    GroundedChatOutput,
    SavedAnswerAssessment,
)
from core.v1.services.conversation.review_questions import REVIEW_TITLES
from core.v1.services.conversation.scope_service import ConversationScope
from core.v1.services.lifecycle.change_requests import request_artifact_changes
from core.v1.services.lifecycle.decision_records import dependent_artifact_ids
from core.v1.services.lifecycle.evidence_queries import (
    deliverable_stage,
)
from core.v1.services.lifecycle.summary import load_revision_impact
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
from model.database.v1 import (
    AgentRun,
    Approval,
    Artifact,
    Conversation,
    Execution,
    Message,
)
from utils.v1.constant import REQUIREMENT_CHANGE_VIEW_PREFIX
from utils.v1.enum import (
    ApprovalStatus,
    ContextDecision,
    SystemStatus,
)
from utils.v1.errors import ConflictError, DomainError
from utils.v1.section_access import require_section_editor

_CONTEXT_REQUEST = re.compile(r"^Request changes to Context review:\s*", re.I)
_RUN_REPLIES = {
    "queued": "That change is queued.",
    "running": "That change is in progress.",
    "waiting_human": "That change is waiting for review.",
    "completed": "That change has finished.",
}
_LEGACY_RUN_REPLY = "I already started that change. Its status is shown above."
_QUESTION = re.compile(
    r"^(?:what|why|when|where|who|how|does|is|are|should|would|could it)\b", re.I
)
_REDRAW_VERB = r"re-?(?:create|generate|draw)"
_REDRAW_REQUEST = re.compile(
    r"^(?:(?:hey|hi|hello),?\s+)?(?:(?:can|could|would) you\s+)?"
    rf"(?:please\s+)?{_REDRAW_VERB}\b",
    re.I,
)
_FLOW_TARGET = re.compile(r"\s+(?:the\s+)?(?:actual\s+)?data[ -]?flow\b", re.I)
_KEEP_REQUIREMENTS = re.compile(
    r"\b(?:do not|don['’]t)\s+(?:change|update|edit|revise|touch)\s+"
    r"(?:the\s+)?approved\s+(?:business\s+)?requirements(?=\s*(?:[.!?;]|$))",
    re.I,
)
_SUPPRESS = re.compile(
    r"\b(?:do not|don['’]t|never)\s+"
    rf"(?:save|apply|execute|update|change|edit|revise|set|remove|add|replace|touch|{_REDRAW_VERB})"
    r"|\b(?:chat only|here only|only (?:in (?:the )?chat|here))\b"
    r"|\b(?:hypothetical|what if|only explain|just show|just explain|example of)\b",
    re.I,
)
_CHANGE = re.compile(
    r"\b(?:change|update|revise|make|set|add|remove|replace|fix|require|rename|include|reconstruct|redraw"
    r"|split|separate|divide|extract|decompose|normali[sz]e|create"
    r"|move|reorder|increase|reduce|shorten|extend|disable|enable|use|standardize|standardise"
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


def standalone_rename(text: str) -> tuple[str, str] | None:
    """Extract a single rename without any additional change instructions."""
    match = re.fullmatch(
        r"(?:please +)?(?:rename +(?:the +)?(?:title of +)?(?:requirement +)?"
        r"(?P<name>.+?)|(?P<old>.+?)\.? +rename +this) +to +(?P<new>.+?)\.?",
        text.strip(),
        re.I,
    )
    if not match:
        return None
    name = (match["name"] or match["old"]).strip(" \"'“”")
    new = match["new"].strip()
    if new[:1] in {'"', "'", "“"}:
        if new[-1:] != ("”" if new[0] == "“" else new[0]):
            return None
        new = new[1:-1].strip()
    elif re.search(
        r"[.;:!?\r\n\"]|\b(?:then|also|but|without|while|so that)\b"
        r"|\band +(?:change|update|add|remove|modify|set|revise|delete|rename|"
        r"make|require|include|use|keep|ensure|allow|prevent|disable|enable)\b",
        new,
        re.I,
    ):
        return None
    return (name, new) if name and new else None


def er_field_rename(text: str, section: str | None) -> tuple[str, str] | None:
    """Resolve a single field edit with an explicit ER target or ER page scope."""
    prefix = re.match(
        r"(?:please +)?in +(?:the +)?er +diagram[:,]? +", text.strip(), re.I
    )
    if not prefix and section != "entity_relationship_design":
        return None
    command = text.strip()[prefix.end() :] if prefix else text
    names = standalone_rename(command)
    if not names:
        return None
    old, new = (value.strip("`") for value in names)
    identifier = r"[A-Za-z_][A-Za-z0-9_]{0,119}"
    if re.fullmatch(rf"(?:[\w-]+\.)?{identifier}", old) and re.fullmatch(
        identifier, new
    ):
        return old, new
    return None


def requirement_rename(
    text: str, titles: dict[str, str]
) -> tuple[str, str, str] | None:
    """Recognize only a standalone rename with one exact saved target."""
    change = standalone_rename(text)
    if not change:
        return None
    name, new = change
    keys = [
        key
        for key, title in titles.items()
        if key.casefold() == name.casefold() or title.casefold() == name.casefold()
    ]
    if len(keys) != 1:
        return None
    key = keys[0]
    return key, titles[key], new


def context_request_text(text: str) -> str | None:
    """Keep the exact instructions entered in the Context change form."""
    text = text.strip()
    if match := _CONTEXT_REQUEST.match(text):
        return text[match.end() :] or None
    return None


def is_redraw_request(text: str) -> bool:
    """Recognize a redraw command even when the request also mentions versions."""
    return bool(_REDRAW_REQUEST.match(text.lstrip()))


def may_request_change(text: str) -> bool:
    """Never mutate the project for questions, examples, or explicit opt-outs."""
    text = text.strip()
    redraw = _REDRAW_REQUEST.match(text)
    if redraw and _FLOW_TARGET.match(text, redraw.end()):
        # A restriction on the inputs is compatible with revising the diagram.
        text = _KEEP_REQUIREMENTS.sub("", text)
    if text.startswith(('"', "'", "“", "‘", "`", ">")) or _SUPPRESS.search(text):
        return False
    return bool(redraw or (not _QUESTION.match(text) and _CHANGE.search(text)))


async def previous_proposal(
    session: AsyncSession,
    human_turn: Message,
    principal: CurrentPrincipal,
) -> tuple[Message | None, AgentRun | None, str | None]:
    """Follow this user's confirmations back to the proposal and its saved run."""
    before = human_turn.sequence_no
    linked_context = _CONTEXT_REQUEST.match(human_turn.body.strip())
    while True:
        reply = await session.scalar(
            select(Message).where(
                Message.conversation_id == human_turn.conversation_id,
                Message.sequence_no == before - 1,
            )
        )
        if reply is None or reply.reply_to_message_id is None:
            return None, None, None
        origin = await session.get(Message, reply.reply_to_message_id)
        if (
            origin is None
            or origin.sender_id != principal.user_id
            or origin.conversation_id != human_turn.conversation_id
        ):
            return None, None, None
        if linked_context and (
            reply.requirement_change
            or (reply.stage_change or {}).get("kind") != "context_package"
        ):
            # The linked editor must never confirm a different section's proposal.
            return None, None, None
        if reply.change_run_id:
            run = await session.get(AgentRun, reply.change_run_id)
            if run is None:
                return None, None, "The change record is unavailable."
            if run.status in {"failed", "cancelled"} and reply.requirement_change:
                # The saved request can also be retried from the Requirements screen.
                thread = await session.get(Conversation, run.conversation_id)
                if thread and (thread.view_key or "").startswith(
                    REQUIREMENT_CHANGE_VIEW_PREFIX
                ):
                    latest = await session.scalar(
                        select(AgentRun)
                        .where(
                            AgentRun.conversation_id == thread.id,
                            AgentRun.system_id == run.system_id,
                            AgentRun.action == run.action,
                        )
                        .order_by(AgentRun.created_at.desc(), AgentRun.id.desc())
                        .limit(1)
                    )
                    if latest is not None:
                        run = latest
            return reply, run, _RUN_REPLIES.get(run.status)
        if reply.requirement_change or reply.stage_change:
            return reply, None, None
        if reply.body != _LEGACY_RUN_REPLY and reply.body not in _RUN_REPLIES.values():
            return None, None, None
        before = origin.sequence_no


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


async def record_related_changes(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    version_id: UUID,
    turn: Message,
    deliverables: dict[str, UUID],
    sources: tuple[AISource, ...],
    primary: RequirementChangeProposal | StageChangeProposal,
    output: GroundedChatOutput,
    correlation_id: UUID,
) -> str:
    """Record specific impacts on approved evidence without overwriting approvals."""
    impact = await load_revision_impact(
        session, system_id, version_id, primary.artifact_id
    )
    to_check = {item["kind"]: item["artifact_id"] for item in impact}
    requested = []
    visible = {
        source.artifact_id for source in sources if source.category.startswith("saved_")
    }
    changes = (
        output.related_changes if isinstance(output, SavedAnswerAssessment) else []
    )
    seen = {primary.artifact_id}
    for change in changes:
        target = deliverables.get(change.kind)
        if target in seen or target not in visible:
            continue
        seen.add(target)
        if target != to_check.get(change.kind):
            # Upstream corrections must also be linked by stored approval inputs.
            consumers = dependent_artifact_ids(system_id, version_id, target).subquery()
            if not await session.scalar(
                select(consumers.c.id).where(consumers.c.id == primary.artifact_id)
            ):
                continue
        try:
            async with session.begin_nested():
                await request_artifact_changes(
                    session,
                    principal,
                    system_id,
                    target,
                    ChangeRequestCreate(
                        id=uuid5(NAMESPACE_URL, f"aiae:answer:{turn.id}:{target}"),
                        comment=change.change,
                    ),
                    correlation_id,
                    commit=False,
                )
        except DomainError:
            # A pending review or a different owner can prevent an automatic edit.
            to_check[change.kind] = target
        else:
            to_check.pop(change.kind, None)
            requested.append(change.kind)
    notice = ""
    for label, kinds in (
        ("Change requested for", requested),
        ("Review needed for", to_check),
    ):
        if kinds:
            names = [REVIEW_TITLES.get(key, key.replace("_", " ")) for key in kinds]
            notice += f" {label} {', '.join(names)}."
    return notice


def bind_proposal_selection[T: (StageChangeProposal, RequirementChangeProposal)](
    proposal: T | None,
    selection: dict | None,
) -> T | None:
    """Keep a selected item only on the exact artifact chosen by the assessment."""
    if (
        proposal is None
        or not selection
        or selection.get("artifact_id") != str(proposal.artifact_id)
    ):
        return proposal
    if (
        isinstance(proposal, RequirementChangeProposal)
        and selection["target_id"] != proposal.requirement_id
    ):
        return proposal
    return proposal.model_copy(
        update={
            key: selection[key]
            for key in ("target_id", "revision_mode")
            if key in selection
        }
    )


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
    retry_run: AgentRun | None = None,
    *,
    record_approved_followup: bool = False,
) -> UUID | None:
    """Save the requested change and queue one revision in the caller's transaction."""
    from core.v1.services.agents.jobs.service import AgentRunService
    from core.v1.services.requirements.approved_revision import queue_requirement_change
    from core.v1.services.requirements.revision_questions import chat_change_id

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
        if kind == "data_flow_design" and is_redraw_request(human_turn.body):
            # Keep the user's exact instructions and any resolved discussion references.
            instructions = human_turn.body.strip()
            change = (
                instructions
                if change in instructions
                else f"{instructions}\n\n{change}"
            )
    else:
        raise ConflictError("Name the requirement or deliverable you want to change.")
    feedback_id = chat_change_id(human_turn.id)
    selected = (proposal or stage_change).selection()
    artifact = await session.get(Artifact, artifact_id)
    if (
        artifact is None
        or artifact.introduced_in_version_id != scope.system.working_version_id
    ):
        raise ConflictError("This change belongs to an earlier project version.")

    if retry_run is not None:
        if (
            retry_run.system_id != system_id
            or retry_run.system_version_id != scope.system.working_version_id
            or retry_run.created_by_id != principal.user_id
            or retry_run.status not in {"failed", "cancelled"}
        ):
            raise ConflictError("Reopen the current change before retrying.")
        if kind == "requirement_baseline":
            thread = await session.get(Conversation, retry_run.conversation_id)
            if thread is None or not thread.view_key.startswith(
                REQUIREMENT_CHANGE_VIEW_PREFIX
            ):
                raise ConflictError("The saved requirement change could not be found.")
            feedback_id = UUID(
                thread.view_key.removeprefix(REQUIREMENT_CHANGE_VIEW_PREFIX)
            )
        elif retry_run.action == "refresh_context":
            feedback_id = UUID(retry_run.request_payload["feedback_id"])
        elif kind == "data_flow_design" and retry_run.action == "decide_data_design":
            change = retry_run.request_payload["comment"]

    if kind in _DATA_STEPS or kind in _REVIEW_ACTIONS:
        current = scope.system.current_stage == deliverable_stage(kind)
        if not current and not record_approved_followup:
            raise ConflictError("This stage is no longer open for review.")
        require_section_editor(scope, principal, kind)
        thread = (
            await _pending_thread(session, system_id, artifact_id) if current else None
        )
        if thread is None and record_approved_followup:
            await request_artifact_changes(
                session,
                principal,
                system_id,
                artifact_id,
                ChangeRequestCreate(id=feedback_id, comment=change, **selected),
                correlation_id,
                commit=False,
            )
            return None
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
            **selected,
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
        require_section_editor(scope, principal, kind)
        thread = await _pending_thread(session, system_id, artifact_id)
        if thread is not None:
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
    await request_artifact_changes(
        session,
        principal,
        system_id,
        artifact_id,
        ChangeRequestCreate(id=feedback_id, comment=change, **selected),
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
