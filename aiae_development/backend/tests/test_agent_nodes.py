import hashlib
import unittest
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from langgraph.graph import StateGraph
from langgraph.runtime import Runtime
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.graph.data_design import (
    attach_data_design_workflow,
    flow_gate,
)
from core.v1.services.agents.nodes import (
    clarification_agent,
    context_chat_agent,
    context_package_agent,
    data_flow_agent,
    data_mapping_agent,
    data_model_agent,
)
from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.agents.runtime.state import (
    AgentOperation,
    AgentResultSink,
    AgentRuntimeContext,
    ContextAgentState,
    create_context_state,
)
from core.v1.services.context.clarification_service import ClarificationService
from core.v1.services.context.context_chat_service import ContextChatService
from core.v1.services.context.context_package_service import ContextPackageService
from core.v1.services.data_design.model_integrity import FlowRevisionRequired
from core.v1.services.lifecycle.review_draft import RECHECK_FLOW
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import (
    ClarificationBatchResponse,
    ContextPackageResponse,
)
from model.api.v1.conversation import MessageResponse
from model.api.v1.data_design import DataDesignStep
from utils.v1.enum import ApprovalStatus, MessageKind, MessageSenderType, RoleKey
from utils.v1.errors import MappingRevisionRequired


class AgentNodeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.workspace_id = uuid4()
        self.system_id = uuid4()
        self.version_id = uuid4()
        self.conversation_id = uuid4()
        self.actor_id = uuid4()
        self.correlation_id = uuid4()
        self.artifact_ids = [uuid4(), uuid4()]
        self.principal = CurrentPrincipal(
            user_id=self.actor_id,
            tenant_id="tenant",
            object_id="object",
            email="owner@example.com",
            workspace_id=self.workspace_id,
            workspace_role=RoleKey.DATA_OWNER,
            is_workspace_admin=False,
        )
        self.session = cast(AsyncSession, object())
        self.provider = cast(AIProvider, object())
        self.storage = cast(ArtifactStorage, object())
        self.results = AgentResultSink()
        self.runtime = Runtime(
            context=AgentRuntimeContext(
                session=self.session,
                principal=self.principal,
                provider=self.provider,
                storage=self.storage,
                correlation_id=self.correlation_id,
                results=self.results,
            )
        )

    async def test_durable_er_generation_requests_a_revised_mapping_for_approval(self):
        runtime = Runtime(
            context=replace(self.runtime.context, agent_run_id=uuid4()),
            stream_writer=lambda _event: None,
        )
        state = self._state("data_sources")
        error = MappingRevisionRequired("STEP-002 needs a separate history record.")
        error.draft_reference = "working-copy"
        with patch(
            "core.v1.services.agents.nodes.data_design._generate",
            new_callable=AsyncMock,
            side_effect=error,
        ):
            update = await data_model_agent(state, runtime)
            self.assertEqual(update["phase"], "data_mapping_repair")
            self.assertEqual(update["data_mapping_blocker"], error.message)
            self.assertEqual(update["blocked_model_reference"], "working-copy")
            self.assertNotIn("data_design_artifact_id", update)
            with self.assertRaises(MappingRevisionRequired):
                await data_model_agent({**state, **update}, runtime)
            update["mapping_repair_steps"].append("STEP-003")
            update["data_mapping_repair_sha256"] = "different-step-set"
            with self.assertRaises(MappingRevisionRequired):
                await data_model_agent({**state, **update}, runtime)

    async def test_flow_worker_receives_and_consumes_er_creation_reference(self):
        state = self._state("data_sources")
        error = FlowRevisionRequired("STEP-001 needs its generated field.")
        error.generated_write_reference = {"binding": "test"}
        service = (
            "core.v1.services.agents.nodes.data_design."
            "DataDesignGenerationService.generate"
        )
        with patch(service, new_callable=AsyncMock, side_effect=error):
            repair = await data_model_agent(state, self.runtime)
        self.assertEqual(repair["phase"], "data_flow_repair")
        self.assertEqual(
            repair["generated_write_reference"], error.generated_write_reference
        )
        with patch(service, new_callable=AsyncMock) as generate:
            generate.return_value.artifact_id = uuid4()
            generate.return_value.approval_ids = []
            finished = await data_flow_agent({**state, **repair}, self.runtime)
            self.assertEqual(
                generate.await_args.kwargs["mapping_blocker"], error.message
            )
            self.assertEqual(
                generate.await_args.kwargs["generated_write_reference"],
                error.generated_write_reference,
            )
        self.assertIsNone(finished["generated_write_reference"])
        self.assertIsNone(finished["flow_write_blocker"])
        self.assertEqual(finished["phase"], "waiting_for_data_flow_approval")

        # The next normal Fix and recheck resumes this gate without reviving
        # the transient blocker or losing the exact reason for its handoff.
        head = {**state, **repair, **finished}
        gate = "core.v1.services.agents.graph.data_design"
        decision = dict(
            artifact_id=finished["data_design_artifact_id"],
            step="flow",
            decision="request_changes",
            revise_after_request=True,
            comment=RECHECK_FLOW,
        )
        with (
            patch(f"{gate}.optional_review", return_value=False),
            patch(f"{gate}.interrupt", return_value=decision),
            patch(
                f"{gate}.DataDesignDecisionService.decide",
                return_value=SimpleNamespace(
                    step=DataDesignStep.FLOW,
                    status=ApprovalStatus.CHANGES_REQUESTED,
                    approval_id=uuid4(),
                    remaining_roles=[],
                ),
            ),
            patch(service, new_callable=AsyncMock) as revise,
        ):
            delta = await flow_gate(head, self.runtime)
            self.assertEqual(delta["phase"], "data_design_revising")
            await data_flow_agent({**head, **delta}, self.runtime)
            self.assertEqual(
                revise.await_args.kwargs["failed_model_diagnosis"], error.diagnosis
            )
            self.assertIsNone(revise.await_args.kwargs["mapping_blocker"])

    async def test_legacy_mapping_repair_rechecks_model_once_before_revising(self):
        blocker = "STEP-001 needs an activity timestamp."
        state = {
            **self._state("data_sources"),
            "phase": "data_mapping_repair",
            "data_mapping_blocker": blocker,
            "data_mapping_repair_sha256": hashlib.sha256(blocker.encode()).hexdigest(),
        }
        with patch(
            "core.v1.services.agents.nodes.data_design._generate",
            new_callable=AsyncMock,
        ) as generate:
            update = await data_mapping_agent(state, self.runtime)
            generate.assert_not_awaited()
            self.assertEqual(update["phase"], "data_model_started")
            self.assertIsNone(update["data_mapping_blocker"])
            state["data_mapping_repair_sha256"] = hashlib.sha256(
                b"er-v2:STEP-001"
            ).hexdigest()
            await data_mapping_agent(state, self.runtime)
            generate.assert_awaited_once()

    async def test_legacy_checkpoint_routes_directly_to_model_approval(self):
        builder = StateGraph(ContextAgentState, context_schema=AgentRuntimeContext)
        attach_data_design_workflow(builder)
        builder.add_node("architecture_agent", lambda state: {})
        builder.set_entry_point("data_mapping_agent")
        graph = builder.compile(
            interrupt_before=["data_model_gate", "data_mapping_gate"]
        )
        blocker = "STEP-013: initialize the activity timestamp."
        state = {
            **self._state("data_sources"),
            "phase": "data_mapping_repair",
            "data_mapping_blocker": blocker,
            "data_mapping_repair_sha256": hashlib.sha256(blocker.encode()).hexdigest(),
        }
        with patch(
            "core.v1.services.agents.nodes.data_design._generate",
            new_callable=AsyncMock,
            return_value={"phase": "waiting_for_data_model_approval"},
        ) as generate:
            result = await graph.ainvoke(state, context=self.runtime.context)
        self.assertEqual(result["phase"], "waiting_for_data_model_approval")
        generate.assert_awaited_once()
        self.assertEqual(generate.await_args.args[2].value, "model")
        self.assertIsNone(generate.await_args.args[0]["data_mapping_blocker"])

    async def test_clarification_agent_routes_empty_batch_to_context_draft(
        self,
    ) -> None:
        response = ClarificationBatchResponse(
            question_batch_id=uuid4(),
            questions=[],
        )
        service = AsyncMock(return_value=response)

        with patch.object(ClarificationService, "generate", service):
            update = await clarification_agent(self._state("lifecycle"), self.runtime)

        self.assertEqual(update["question_batch_id"], str(response.question_batch_id))
        self.assertEqual(update["phase"], "context_draft_started")
        self.assertIs(self.results.require("clarification", type(response)), response)
        self._assert_generate_call(service)
        self._assert_safe_update(update)

    async def test_agent_preserves_omitted_source_selection(self) -> None:
        response = ClarificationBatchResponse(
            question_batch_id=uuid4(),
            questions=[],
        )
        service = AsyncMock(return_value=response)
        state = create_context_state(
            operation="lifecycle",
            workspace_id=self.workspace_id,
            system_id=self.system_id,
            system_version_id=self.version_id,
            conversation_id=self.conversation_id,
            actor_id=self.actor_id,
            correlation_id=self.correlation_id,
        )

        with patch.object(ClarificationService, "generate", service):
            await clarification_agent(state, self.runtime)

        self.assertIsNone(service.await_args.args[4].artifact_ids)

    async def test_context_package_agent_delegates_and_checkpoints_only_ids(
        self,
    ) -> None:
        response = ContextPackageResponse(
            message=self._message(MessageKind.AGENT_RESPONSE),
            artifact_id=uuid4(),
            approval_id=uuid4(),
        )
        service = AsyncMock(return_value=response)

        with patch.object(ContextPackageService, "generate", service):
            update = await context_package_agent(self._state("lifecycle"), self.runtime)

        self.assertEqual(
            update,
            {
                "context_package_artifact_id": str(response.artifact_id),
                "context_package_direct": True,
                "replaces_context_package_id": None,
                "permission_scope_follow_up": False,
                "approval_id": str(response.approval_id),
                "phase": "waiting_for_approval",
            },
        )
        self.assertIs(self.results.require("context_package", type(response)), response)
        self.assertEqual(service.await_args.kwargs["permission_scope"], "clarify")
        self._assert_generate_call(service)
        self._assert_safe_update(update)

    async def test_context_refresh_repairs_scope_outside_the_clarification_stage(self):
        state = self._state("context_refresh")
        state["refresh_base_artifact_id"] = str(uuid4())
        response = ContextPackageResponse(
            message=self._message(MessageKind.AGENT_RESPONSE),
            artifact_id=uuid4(),
            approval_id=uuid4(),
        )
        with patch.object(
            ContextPackageService, "generate", return_value=response
        ) as draft:
            update = await context_package_agent(state, self.runtime)
        self.assertEqual(draft.await_args.kwargs["permission_scope"], "repair")
        self.assertEqual(update["phase"], "waiting_for_approval")

    async def test_context_chat_agent_is_advisory_and_keeps_lifecycle_fields(
        self,
    ) -> None:
        response = self._message(MessageKind.AGENT_RESPONSE)
        service = AsyncMock(return_value=response)
        state = self._state("chat")
        request_message_id = uuid4()
        state["request_message_id"] = str(request_message_id)
        state["approval_id"] = str(uuid4())

        with patch.object(ContextChatService, "respond", service):
            update = await context_chat_agent(state, self.runtime)

        self.assertEqual(update["chat_message_id"], str(response.id))
        self.assertEqual(update["phase"], "chat_completed")
        self.assertNotIn("approval_id", update)
        self.assertIs(self.results.require("chat", type(response)), response)
        self.assertEqual(service.await_args.args[4], request_message_id)
        args = service.await_args.args
        self.assertEqual(args[5].artifact_ids, self.artifact_ids)
        self.assertIs(args[6], self.provider)
        self.assertIs(args[7], self.storage)
        self.assertEqual(args[8], self.correlation_id)
        self._assert_safe_update(update)

    async def test_agent_propagates_service_failure_without_result_or_content(
        self,
    ) -> None:
        service = AsyncMock(side_effect=RuntimeError("provider failed"))

        with (
            patch.object(ClarificationService, "generate", service),
            self.assertRaisesRegex(RuntimeError, "provider failed"),
        ):
            await clarification_agent(self._state("lifecycle"), self.runtime)

        with self.assertRaises(LookupError):
            self.results.require("clarification", ClarificationBatchResponse)

    def _state(self, operation: str) -> ContextAgentState:
        return create_context_state(
            operation=cast(AgentOperation, operation),
            workspace_id=self.workspace_id,
            system_id=self.system_id,
            system_version_id=self.version_id,
            conversation_id=self.conversation_id,
            actor_id=self.actor_id,
            correlation_id=self.correlation_id,
            artifact_ids=self.artifact_ids,
        )

    def _assert_generate_call(self, service: AsyncMock) -> None:
        args = service.await_args.args
        self.assertIs(args[0], self.session)
        self.assertIs(args[1], self.principal)
        self.assertEqual(args[2], self.system_id)
        self.assertEqual(args[3], self.conversation_id)
        self.assertEqual(args[4].artifact_ids, self.artifact_ids)
        self.assertIs(args[5], self.provider)
        self.assertIs(args[6], self.storage)
        self.assertEqual(args[7], self.correlation_id)

    def _assert_safe_update(self, update: dict[str, object]) -> None:
        serialized = str(update).lower()
        for forbidden in ("document body", "prompt", "credential", "provider"):
            self.assertNotIn(forbidden, serialized)

    def _message(self, kind: MessageKind) -> MessageResponse:
        return MessageResponse(
            id=uuid4(),
            conversation_id=self.conversation_id,
            sender_id=None,
            reply_to_message_id=None,
            generated_by_execution_id=uuid4(),
            sender_type=MessageSenderType.AGENT,
            sequence_no=1,
            body="Generated content that must stay outside checkpoint state.",
            message_kind=kind,
            question_batch_id=None,
            question_topic=None,
            question_reason=None,
            question_answer_mode=None,
            question_source_references_text=None,
            suggested_answers_text=None,
            is_required=None,
            artifact_ids=[],
            created_at=datetime.now(UTC),
        )


if __name__ == "__main__":
    unittest.main()
