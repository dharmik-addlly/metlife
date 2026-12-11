"""Lifecycle interaction is granted by section assignment, not administration."""

from sqlalchemy import select

from model.database.v1 import AgentRun, Artifact
from utils.v1.enum import ReviewGate
from utils.v1.errors import AuthorizationError
from utils.v1.review_gates import (
    NAMED_REVIEW_GATE_ROLES,
    REVIEW_GATE_KINDS,
    REVIEW_GATE_ROLES,
)

KIND_GATES = {kind: gate for gate, kind in REVIEW_GATE_KINDS.items()}
KIND_GATES.update(
    understanding=ReviewGate.CONTEXT,
    source_document=ReviewGate.CONTEXT,
    data_source_catalog=ReviewGate.DATA_MAPPING,
)
STAGE_GATES = {
    "intake": ReviewGate.CONTEXT,
    "context": ReviewGate.CONTEXT,
    "clarification": ReviewGate.CONTEXT,
    "context_package": ReviewGate.CONTEXT,
    "requirements": ReviewGate.REQUIREMENTS,
    "data_design": ReviewGate.DATA_MAPPING,
    "data_mapping": ReviewGate.DATA_MAPPING,
    "data_flow": ReviewGate.DATA_FLOW,
    "data_model": ReviewGate.DATA_MODEL,
    "solution_design": ReviewGate.ARCHITECTURE,
    "architecture": ReviewGate.ARCHITECTURE,
    "test_cases": ReviewGate.TEST_CASES,
    "interactive_prototype": ReviewGate.PROTOTYPE,
    "prototype": ReviewGate.PROTOTYPE,
    "synthetic_data": ReviewGate.SYNTHETIC_DATA,
    "planning": ReviewGate.IMPLEMENTATION_PLANNING,
    "build": ReviewGate.BUILD,
    "test": ReviewGate.FINAL_TESTS,
    "final_tests": ReviewGate.FINAL_TESTS,
}


def can_edit_section(system, user_id, roles, kind_or_gate):
    if getattr(system, "status", "active") in {"archived", "deleted"}:
        return False
    gate = KIND_GATES.get(kind_or_gate, kind_or_gate)
    try:
        gate = ReviewGate(gate)
    except ValueError, TypeError:
        return False
    named = (system.review_gate_approvers or {}).get(gate)
    named = named if isinstance(named, list) else [named] if named else []
    eligible = bool(
        set(roles)
        & set((NAMED_REVIEW_GATE_ROLES if named else REVIEW_GATE_ROLES)[gate])
    )
    return eligible and (
        str(user_id) in {str(value) for value in named} if named else True
    )


def require_section_editor(scope, principal, kind_or_gate):
    if not can_edit_section(
        scope.system, principal.user_id, scope.system_roles, kind_or_gate
    ):
        raise AuthorizationError(
            "This section is read-only. Only its assigned reviewer may make changes."
        )


async def require_command_editor(session, principal, system_id, payload):
    from core.v1.services.conversation.scope_service import ConversationScopeService

    scope = await ConversationScopeService.load_visible(
        session,
        principal,
        system_id,
        conversation_id=getattr(payload, "conversation_id", None),
    )
    data = payload.model_dump()
    action = data["action"]
    artifact_id = data.get("artifact_id") or data.get("package_artifact_id")
    artifact = await session.get(Artifact, artifact_id) if artifact_id else None
    if artifact and artifact.system_id == system_id:
        gate = KIND_GATES.get(artifact.kind)
    elif action in {
        "start_context",
        "submit_answers",
        "refresh_context",
        "revise_context_package",
        "decide_context_package",
    }:
        gate = ReviewGate.CONTEXT
    elif action == "chat":
        conversation = scope.conversation
        stored_kind = (
            (conversation.view_key or "").removeprefix("project-conversation:")
            if conversation
            and (conversation.view_key or "").startswith("project-conversation:")
            else None
        )
        if stored_kind and data.get("section_kind") not in {None, stored_kind}:
            raise AuthorizationError(
                "This conversation belongs to a different section."
            )
        claimed = stored_kind or data.get("section_kind")
        stage = (
            conversation.stage_key
            if conversation
            else data.get("stage_key") or scope.system.current_stage
        )
        if claimed and (
            KIND_GATES.get(claimed)
            not in {
                ReviewGate.DATA_MAPPING,
                ReviewGate.DATA_FLOW,
                ReviewGate.DATA_MODEL,
            }
            if stage == "data_design"
            else KIND_GATES.get(claimed) != STAGE_GATES.get(stage)
        ):
            raise AuthorizationError(
                "This conversation belongs to a different section."
            )
        gate = KIND_GATES.get(claimed) or STAGE_GATES.get(stage)
    elif action == "retry_current_step":
        prior = await session.scalar(
            select(AgentRun)
            .where(
                AgentRun.system_id == system_id,
                AgentRun.action != "chat",
                AgentRun.status.in_(["failed", "cancelled"]),
            )
            .order_by(AgentRun.created_at.desc(), AgentRun.id.desc())
            .limit(1)
        )
        gate = STAGE_GATES.get(
            (prior.current_stage if prior else None) or scope.system.current_stage
        )
    elif "data_design" in action:
        gate = {"flow": ReviewGate.DATA_FLOW, "model": ReviewGate.DATA_MODEL}.get(
            data.get("step"), ReviewGate.DATA_MAPPING
        )
    else:
        suffix = (
            action.removeprefix("start_")
            .removeprefix("revise_")
            .removeprefix("decide_")
        )
        gate = STAGE_GATES.get(suffix, STAGE_GATES.get(scope.system.current_stage))
    if gate is None:
        raise AuthorizationError("This section is read-only.")
    require_section_editor(scope, principal, gate)
