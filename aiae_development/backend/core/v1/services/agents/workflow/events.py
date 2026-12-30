"""Unified application boundary for governed agent workflows and chat.

The formatter converts raw graph and code-run updates into stable events
consumed by the server-sent-event API. It includes accepted identifiers,
completion data and safe failure information without exposing internal objects.
"""

from collections.abc import AsyncIterator, Mapping
from uuid import UUID

from langgraph.types import Interrupt

from core.v1.services.agents.workflow.data_design_events import (
    data_design_interrupt,
    data_design_update_events,
)
from core.v1.services.agents.workflow.planning_events import planning_update_events
from core.v1.services.agents.workflow.progress_events import progress_event
from core.v1.services.agents.workflow.prototype_events import prototype_update_events
from core.v1.services.agents.workflow.types import (
    WORKFLOW_STARTED_EVENTS,
    AgentStreamEvent,
)

_SAFE_UPDATE_KEYS = {
    "final_tests_artifact_id",
    "architecture_artifact_id",
    "synthetic_data_artifact_id",
    "question_batch_id",
    "context_package_artifact_id",
    "approval_id",
    "approval_ids",
    "remaining_roles",
    "requirement_baseline_artifact_id",
    "test_case_baseline_artifact_id",
    "build_artifact_id",
    "github_delivery_status",
    "prototype_artifact_id",
    "implementation_plan_artifact_id",
    "data_design_artifact_id",
    "data_design_step",
    "chat_message_id",
    "updated_display_artifact_id",
    "message_id",
    "error_code",
}

_WAITING_STAGES = {
    "waiting_for_answers": "clarification",
    "waiting_for_approval": "context_package",
    "waiting_for_requirements_approval": "requirements",
    "waiting_for_test_case_approval": "test_cases",
    "waiting_for_planning_approval": "planning",
    "waiting_for_architecture_approval": "architecture",
    "waiting_for_synthetic_data_approval": "synthetic_data",
    "waiting_for_final_tests_approval": "final_tests",
    "waiting_for_build_approval": "build",
    "waiting_for_prototype_approval": "prototype",
    "waiting_for_data_sources": "data_design",
    "waiting_for_data_mapping_approval": "data_mapping",
    "waiting_for_data_flow_approval": "data_flow",
    "waiting_for_data_model_approval": "data_model",
}


class AgentEventFormatter:
    """Define the data and behavior for agent event formatter."""

    @classmethod
    async def _events(
        cls,
        action: str,
        updates: AsyncIterator[dict[str, object]],
        system_id: UUID,
        conversation_id: UUID,
        *,
        conversation_created: bool,
        accepted_message_id: UUID | None,
        checking_answers: bool = False,
        resumed: bool = False,
    ) -> AsyncIterator[AgentStreamEvent]:
        """Load and return ordered events for agent event formatter."""
        if conversation_created:
            yield AgentStreamEvent(
                name="conversation_started",
                data=cls._safe_data({}, system_id, conversation_id),
            )
        if accepted_message_id is not None:
            yield AgentStreamEvent(
                name="message_accepted",
                data=cls._safe_data(
                    {"message_id": str(accepted_message_id)},
                    system_id,
                    conversation_id,
                ),
            )
        started = (
            "clarification_started"
            if checking_answers
            else WORKFLOW_STARTED_EVENTS.get(action)
        )
        if started is not None and not resumed:
            yield AgentStreamEvent(
                name=started,
                data=cls._safe_data({}, system_id, conversation_id),
            )
        async for update in updates:
            for event in cls._events_for_update(
                action,
                update,
                system_id,
                conversation_id,
                checking_answers=checking_answers,
            ):
                yield event

    @classmethod
    def _events_for_update(
        cls,
        action: str,
        update: Mapping[str, object],
        system_id: UUID,
        conversation_id: UUID,
        *,
        checking_answers: bool = False,
    ) -> list[AgentStreamEvent]:
        """Translate a graph update into ordered events for the current run."""
        if progress := progress_event(update, system_id, conversation_id):
            return [progress]
        if update.get("__completed__") is True:
            return [
                AgentStreamEvent(
                    name="workflow_completed",
                    data=cls._safe_data({}, system_id, conversation_id),
                )
            ]
        interrupt_event = cls._interrupt_event(update)
        if interrupt_event is not None:
            return [
                AgentStreamEvent(
                    name=interrupt_event,
                    data={
                        **cls._safe_data({}, system_id, conversation_id),
                        "stage": _WAITING_STAGES[interrupt_event],
                        "step": interrupt_event,
                    },
                )
            ]

        events: list[AgentStreamEvent] = []
        for node, raw_value in update.items():
            value = raw_value if isinstance(raw_value, Mapping) else {}
            phase = value.get("phase")
            names: list[str] = []
            if (
                node == "clarification_agent"
                or (node == "context_package_agent" and phase == "waiting_for_answers")
                or (
                    node == "answer_gate"
                    and checking_answers
                    and phase == "context_draft_started"
                )
            ):
                names.append("clarification_completed")
                if phase == "context_draft_started":
                    names.append("context_package_started")
            elif node == "context_package_agent":
                if phase == "completed":
                    events.append(
                        AgentStreamEvent(
                            name="context_refresh_unchanged",
                            data={
                                **cls._safe_data(value, system_id, conversation_id),
                                "step": "source_already_covered",
                                "message": "The approved Context covers this change.",
                            },
                        )
                    )
                    continue
                names.append("context_package_completed")
                if action == "revise_context_package":
                    names.append("revision_completed")
            elif node == "context_chat_agent":
                names.append("chat_completed")
            elif node in {
                "architecture_agent",
                "synthetic_data_agent",
                "final_tests_agent",
            }:
                names.append(node.removesuffix("_agent") + "_completed")
            elif node == "post_build_tests_agent":
                names.append("final_tests_completed")
            elif node in {
                "architecture_decision_gate",
                "synthetic_data_decision_gate",
                "final_tests_decision_gate",
            }:
                stage = node.removesuffix("_decision_gate")
                names.append(stage + "_approval_recorded")
                if phase in {stage + "_revision", "revision_started"}:
                    names.append(stage + "_revision_requested")
                elif phase == "completed":
                    names.append("workflow_completed")
            elif node == "requirements_agent":
                names.append(
                    "workflow_completed"
                    if phase == "completed"
                    else "requirements_completed"
                )
            elif node == "test_cases_agent":
                names.append("test_cases_completed")
            elif node == "build_agent":
                if phase == "build_revision" and not value.get("build_artifact_id"):
                    # No task was selected, so no build or check result exists.
                    continue
                names.append("build_completed")
                if phase == "build_revision":
                    names.append("build_checks_failed")
            elif node == "build_decision_gate":
                names.append("build_approval_recorded")
                if phase in {"build_revision", "revision_started"}:
                    names.append("build_revision_requested")
            elif node == "build_delivery":
                names.extend(["github_delivery_updated", "workflow_completed"])
            elif (planning_events := planning_update_events(node, value)) is not None:
                names.extend(planning_events)
            elif (prototype_events := prototype_update_events(node, value)) is not None:
                names.extend(prototype_events)
            elif (data_events := data_design_update_events(node, value)) is not None:
                names.extend(data_events)
            elif node in {
                "requirements_decision_gate",
                "test_case_decision_gate",
            }:
                names.append("requirements_approval_recorded")
                if phase in {
                    "requirements_revision",
                    "test_cases_revision",
                    "revision_started",
                }:
                    names.append("requirements_revision_requested")
                elif phase == "completed":
                    names.append("workflow_completed")
            elif node == "decision_gate" and phase == "revision_discussion":
                names.append("revision_discussion")
            elif node == "decision_gate" and phase == "requirements_started":
                names.append("context_approval_recorded")
            for name in names:
                events.append(
                    AgentStreamEvent(
                        name=name,
                        data=cls._safe_data(
                            value,
                            system_id,
                            conversation_id,
                        ),
                    )
                )
        return events

    @classmethod
    def _interrupt_event(cls, update: Mapping[str, object]) -> str | None:
        """Build the workflow interruption event for event."""
        raw_interrupts = update.get("__interrupt__")
        if not isinstance(raw_interrupts, (list, tuple)):
            return None
        for item in raw_interrupts:
            value = item.value if isinstance(item, Interrupt) else item
            if not isinstance(value, Mapping):
                continue
            if value.get("kind") == "clarification_answers":
                return "waiting_for_answers"
            if value.get("kind") == "data_owner_decision":
                return "waiting_for_approval"
            if value.get("kind") == "requirements_decision":
                return "waiting_for_requirements_approval"
            if value.get("kind") == "test_cases_decision":
                return "waiting_for_test_case_approval"
            if value.get("kind") == "planning_decision":
                return "waiting_for_planning_approval"
            if value.get("kind") in {
                "architecture_decision",
                "synthetic_data_decision",
                "final_tests_decision",
            }:
                return (
                    "waiting_for_"
                    + str(value["kind"]).removesuffix("_decision")
                    + "_approval"
                )
            if value.get("kind") == "build_decision":
                return "waiting_for_build_approval"
            if value.get("kind") == "prototype_decision":
                return "waiting_for_prototype_approval"
            if event := data_design_interrupt(value):
                return event
        return None

    @classmethod
    def _safe_data(
        cls,
        update: Mapping[str, object],
        system_id: UUID,
        conversation_id: UUID,
    ) -> dict[str, object]:
        """Return a safe value for data."""
        data = dict(system_id=str(system_id), conversation_id=str(conversation_id))
        data.update({key: update[key] for key in _SAFE_UPDATE_KEYS if key in update})
        return data
