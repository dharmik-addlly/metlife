"""Single governed agent-stream API tests."""

import hashlib
import json
import re
import unittest
from collections.abc import AsyncIterator, Sequence
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import func, select

from config.v1.database import get_db
from core.v1.api.agents.agent_stream_api import _event_body, router
from core.v1.integrations.gemini.dependency import get_ai_provider
from core.v1.services.agents.graph import AgentGraphManager, get_agent_graph
from core.v1.services.agents.provider_contracts import AIRequest, AIResult
from core.v1.services.agents.schemas import (
    ClarificationBatchOutput,
    ClarificationQuestionOutput,
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
    UnderstandingOutput,
    UnderstandingSectionOutput,
    UnderstandingStatementOutput,
)
from core.v1.services.agents.workflow_service import (
    AgentStreamEvent,
    PreparedAgentStream,
)
from core.v1.services.auth import AuthService, get_current_principal
from core.v1.services.conversation.message_service import MessageService
from core.v1.services.foundation_seed_service import FoundationSeedService
from core.v1.services.source.source_category_seed_service import (
    SourceCategorySeedService,
)
from core.v1.services.system import SystemService
from core.v1.storage.artifact_storage import AsyncReadable, StoredArtifactObject
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import MessageCreateRequest
from model.api.v1.system import SystemCreateRequest
from model.database.v1 import AccessAssignment, Artifact, Conversation, Message, System
from tests.foundation_fakes import FoundationDatabaseTestCase
from utils.v1.enum import (
    AssignmentStatus,
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
    QuestionAnswerMode,
    RoleKey,
)
from utils.v1.errors import AuthorizationError, DomainError


def _iterator(updates: list[dict[str, object]]) -> AsyncIterator[dict[str, object]]:
    async def iterate() -> AsyncIterator[dict[str, object]]:
        for update in updates:
            yield update

    return iterate()


class FakeGraph:
    def __init__(self, updates: list[dict[str, object]]) -> None:
        self.updates = updates

    async def prepare_stream(self, _state, _runtime):
        return _iterator(self.updates)

    async def prepare_answers_stream(self, _state, _payload, _runtime):
        return _iterator(self.updates)

    async def prepare_decision_stream(self, _state, _payload, _runtime):
        return _iterator(self.updates)

    async def prepare_retry_stream(self, _state, _runtime):
        return _iterator(self.updates)


class FailingGraph(FakeGraph):
    @staticmethod
    def _failure() -> AsyncIterator[dict[str, object]]:
        async def iterate() -> AsyncIterator[dict[str, object]]:
            raise RuntimeError(
                "postgresql://admin:secret@db/internal prompt PRIVATE KEY"
            )
            yield {}

        return iterate()

    async def prepare_stream(self, _state, _runtime):
        return self._failure()


def parse_sse(body: str) -> list[tuple[str, dict[str, object]]]:
    events: list[tuple[str, dict[str, object]]] = []
    for frame in body.strip().split("\n\n"):
        lines = frame.splitlines()
        name = lines[0].removeprefix("event: ")
        data = json.loads(lines[1].removeprefix("data: "))
        events.append((name, data))
    return events


class MemoryArtifactStorage:
    def __init__(self) -> None:
        self.values: dict[str, bytes] = {}

    async def save(
        self,
        *,
        object_key: str,
        content: AsyncReadable,
        content_type: str,
    ) -> StoredArtifactObject:
        data = bytearray()
        while chunk := await content.read(1024):
            data.extend(chunk)
        value = bytes(data)
        self.values[object_key] = value
        return StoredArtifactObject(
            object_key=object_key,
            blob_version_id=uuid4().hex,
            checksum_sha256=hashlib.sha256(value).hexdigest(),
            content_type=content_type,
            size_bytes=len(value),
        )

    def stream(self, object_key: str) -> AsyncIterator[bytes]:
        async def chunks() -> AsyncIterator[bytes]:
            yield self.values[object_key]

        return chunks()

    async def delete(self, object_key: str) -> None:
        self.values.pop(object_key, None)


class LifecycleProvider:
    def __init__(self, results: Sequence[AIResult]) -> None:
        self.results = list(results)
        self.requests: list[AIRequest] = []

    async def generate(self, request: AIRequest) -> AIResult:
        self.requests.append(request)
        result = self.results.pop(0)
        if not isinstance(result.output, ContextPackageOutput):
            return result
        match = re.search(
            r"\[Understanding \| ([0-9a-f-]+)\]",
            request.messages[-1].text,
        )
        if match is None:
            raise AssertionError("Understanding reference was not supplied")
        reference = f"Understanding | {match.group(1)}"
        output = result.output.model_copy(deep=True)
        for section in output.sections:
            for statement in section.statements:
                statement.source_references = [
                    reference if value == "CURRENT_UNDERSTANDING" else value
                    for value in statement.source_references
                ]
        return AIResult(
            output=output,
            provider=result.provider,
            model=result.model,
            input_token_count=result.input_token_count,
            output_token_count=result.output_token_count,
            latency_ms=result.latency_ms,
            response_hash=result.response_hash,
        )

    async def aclose(self) -> None:
        return None


def _agent_result(output: object, marker: str) -> AIResult:
    return AIResult(
        output=output,
        provider="fake-provider",
        model="gemini-test",
        input_token_count=12,
        output_token_count=8,
        latency_ms=4,
        response_hash=marker * 64,
    )


def _understanding_result(text: str) -> AIResult:
    return _agent_result(
        UnderstandingOutput(
            sections=[
                UnderstandingSectionOutput(
                    heading="Scope",
                    statements=[
                        UnderstandingStatementOutput(
                            text=text,
                            classification="assumption",
                            source_references=[],
                        )
                    ],
                )
            ]
        ),
        "u",
    )


def _package_result(suffix: str) -> AIResult:
    headings = (
        "Goal",
        "Scope",
        "Journeys",
        "Sources and fields",
        "Channels",
        "Rules",
        "Handoff",
        "Measures",
        "Assumptions",
        "Open items",
    )
    return _agent_result(
        ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading=heading,
                    statements=[
                        ContextPackageStatementOutput(
                            text=f"Confirm {heading.lower()} {suffix}.",
                            classification=(
                                "assumption"
                                if heading == "Assumptions"
                                else "open_item"
                                if heading == "Open items"
                                else "supported"
                            ),
                            source_references=(
                                []
                                if heading in {"Assumptions", "Open items"}
                                else ["CURRENT_UNDERSTANDING"]
                            ),
                        )
                    ],
                )
                for heading in headings
            ]
        ),
        "p",
    )


class AgentStreamApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.system_id = uuid4()
        self.conversation_id = uuid4()
        self.principal = CurrentPrincipal(
            user_id=uuid4(),
            tenant_id="tenant",
            object_id="object",
            email="owner@metlife.com",
            workspace_id=uuid4(),
            workspace_role=RoleKey.DATA_OWNER,
            is_workspace_admin=False,
        )
        self.invocation = SimpleNamespace(state={"safe": "state"}, runtime=object())
        self.app = FastAPI()

        @self.app.exception_handler(DomainError)
        async def domain_error_handler(_request, error: DomainError):
            from fastapi.responses import JSONResponse

            return JSONResponse(
                status_code=error.status_code,
                content={"message": error.message},
            )

        self.app.include_router(router, prefix="/systems")
        self.app.dependency_overrides[get_current_principal] = lambda: self.principal
        self.app.dependency_overrides[get_db] = lambda: object()
        self.app.dependency_overrides[get_ai_provider] = lambda: object()
        self.app.dependency_overrides[get_artifact_storage] = lambda: object()

    async def _post(
        self,
        payload: dict[str, object],
        graph: FakeGraph,
    ):
        payload = {"conversation_id": str(self.conversation_id), **payload}
        self.app.dependency_overrides[get_agent_graph] = lambda: graph
        with patch(
            "core.v1.services.agents.workflow_service."
            "AgentWorkflowService._create_invocation",
            AsyncMock(return_value=self.invocation),
        ):
            async with AsyncClient(
                transport=ASGITransport(app=self.app),
                base_url="http://test",
            ) as client:
                return await client.post(
                    f"/systems/{self.system_id}/agent-stream",
                    json=payload,
                )

    async def test_all_actions_emit_ordered_safe_events(self) -> None:
        question_batch_id = uuid4()
        package_id = uuid4()
        cases = (
            (
                {"action": "start_context"},
                [
                    {
                        "clarification_agent": {
                            "question_batch_id": str(question_batch_id),
                            "prompt": "do not expose",
                        }
                    },
                    {
                        "__interrupt__": (
                            {"kind": "clarification_answers", "secret": "hidden"},
                        )
                    },
                ],
                [
                    "clarification_started",
                    "clarification_completed",
                    "waiting_for_answers",
                ],
            ),
            (
                {
                    "action": "submit_answers",
                    "question_batch_id": str(question_batch_id),
                    "answers": [],
                },
                [
                    {"understanding_agent": {"phase": "understanding_completed"}},
                    {
                        "context_package_agent": {
                            "context_package_artifact_id": str(package_id)
                        }
                    },
                    {"__interrupt__": ({"kind": "data_owner_decision"},)},
                ],
                [
                    "understanding_started",
                    "understanding_completed",
                    "context_package_completed",
                    "waiting_for_approval",
                ],
            ),
            (
                {
                    "action": "decide_context_package",
                    "package_artifact_id": str(package_id),
                    "decision": "request_changes",
                    "comment": "Correct the channel rules.",
                },
                [{"decision_gate": {"phase": "revision_discussion"}}],
                ["revision_discussion"],
            ),
            (
                {"action": "revise_context_package"},
                [
                    {"understanding_agent": {"phase": "understanding_completed"}},
                    {
                        "context_package_agent": {
                            "context_package_artifact_id": str(uuid4())
                        }
                    },
                    {"__interrupt__": ({"kind": "data_owner_decision"},)},
                ],
                [
                    "revision_started",
                    "understanding_completed",
                    "context_package_completed",
                    "revision_completed",
                    "waiting_for_approval",
                ],
            ),
            (
                {"action": "retry_current_step"},
                [
                    {
                        "clarification_agent": {
                            "question_batch_id": str(question_batch_id)
                        }
                    },
                    {"__interrupt__": ({"kind": "clarification_answers"},)},
                ],
                ["clarification_completed", "waiting_for_answers"],
            ),
        )

        for payload, updates, expected_names in cases:
            with self.subTest(action=payload["action"]):
                response = await self._post(payload, FakeGraph(updates))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    [name for name, _ in parse_sse(response.text)],
                    expected_names,
                )
                serialized = response.text.lower()
                self.assertNotIn("do not expose", serialized)
                self.assertNotIn("secret", serialized)

    async def test_approve_emits_workflow_completed(self) -> None:
        response = await self._post(
            {
                "action": "decide_context_package",
                "package_artifact_id": str(uuid4()),
                "decision": "approve",
            },
            FakeGraph([{"decision_gate": {"phase": "completed"}}]),
        )

        self.assertEqual(
            [name for name, _ in parse_sse(response.text)],
            ["workflow_completed"],
        )

    async def test_unknown_action_and_cross_action_fields_are_rejected(self) -> None:
        unknown = await self._post({"action": "unknown"}, FakeGraph([]))
        extra = await self._post(
            {"action": "start_context", "question_batch_id": str(uuid4())},
            FakeGraph([]),
        )

        self.assertEqual(unknown.status_code, 422)
        self.assertEqual(extra.status_code, 422)

    async def test_preflight_domain_and_auth_errors_return_http_status(self) -> None:
        graph = FakeGraph([])
        graph.prepare_stream = AsyncMock(
            side_effect=AuthorizationError("Conversation is outside this system.")
        )
        response = await self._post({"action": "start_context"}, graph)
        self.assertEqual(response.status_code, 403)

        def unauthenticated():
            raise HTTPException(status_code=401)

        self.app.dependency_overrides[get_current_principal] = unauthenticated
        response = await self._post({"action": "start_context"}, FakeGraph([]))
        self.assertEqual(response.status_code, 401)

    async def test_failure_event_redacts_raw_exception(self) -> None:
        response = await self._post(
            {"action": "start_context"},
            FailingGraph([]),
        )

        events = parse_sse(response.text)
        self.assertEqual(events[-1][0], "workflow_failed")
        self.assertEqual(events[-1][1]["error_code"], "workflow_failed")
        self.assertNotIn("postgresql", response.text.lower())
        self.assertNotIn("secret", response.text.lower())
        self.assertNotIn("private key", response.text.lower())

    async def test_disconnect_closes_prepared_stream(self) -> None:
        class DisconnectedRequest:
            async def is_disconnected(self) -> bool:
                return True

        closed = False

        async def events() -> AsyncIterator[AgentStreamEvent]:
            nonlocal closed
            try:
                yield AgentStreamEvent(name="clarification_started", data={})
                yield AgentStreamEvent(name="clarification_completed", data={})
            finally:
                closed = True

        prepared = PreparedAgentStream(
            conversation_id=self.conversation_id,
            events=events(),
            updates=_iterator([]),
        )
        chunks = [
            chunk
            async for chunk in _event_body(
                DisconnectedRequest(),
                prepared,
                self.system_id,
            )
        ]

        self.assertEqual(len(chunks), 1)
        self.assertIn(b"event: clarification_started", chunks[0])
        self.assertTrue(closed)


class AgentLifecycleRegressionTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        await FoundationSeedService.seed(self.session, self.foundation_config)
        await SourceCategorySeedService.seed(self.session)
        self.principal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)
        created = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"stream-lifecycle-{uuid4().hex[:8]}",
                market_code="IN",
                lifecycle_template_key="aiae-standard",
                owners=[],
            ),
            uuid4(),
        )
        self.system = await self.session.get(System, created.id)
        assert self.system is not None
        self.system.current_stage = LifecycleStage.CONTEXT
        self.conversation = Conversation(
            system_id=self.system.id,
            system_version_id=created.working_version_id,
            created_by_id=self.principal.user_id,
            stage_key=LifecycleStage.CONTEXT,
            view_key="clarification",
            status=ConversationStatus.OPEN,
        )
        self.session.add(self.conversation)
        await self.session.flush()
        self.session.add_all(
            [
                Message(
                    conversation_id=self.conversation.id,
                    sender_id=self.principal.user_id,
                    sender_type=MessageSenderType.USER,
                    sequence_no=1,
                    body="Build an India lead-nurturing journey.",
                    message_kind=MessageKind.COMMENT,
                ),
                AccessAssignment(
                    user_id=self.principal.user_id,
                    workspace_id=None,
                    system_id=self.system.id,
                    role_key=RoleKey.DATA_OWNER,
                    is_primary=True,
                    status=AssignmentStatus.ACTIVE,
                    assigned_by_id=self.principal.user_id,
                ),
            ]
        )
        await self.session.commit()
        self.storage = MemoryArtifactStorage()
        self.provider = LifecycleProvider(
            [
                _agent_result(
                    ClarificationBatchOutput(
                        questions=[
                            ClarificationQuestionOutput(
                                topic="scope",
                                question="What is in scope?",
                                reason="Needed to define the first version.",
                                required=True,
                                source_references=[],
                                answer_mode=QuestionAnswerMode.FREE_TEXT,
                                suggested_answers=[],
                            )
                        ]
                    ),
                    "c",
                ),
                _understanding_result("India lead nurturing is in scope."),
                _package_result("before review"),
                _understanding_result(
                    "India lead nurturing uses the revised channel rule."
                ),
                _package_result("after review"),
            ]
        )
        self.graph = AgentGraphManager(checkpointer=InMemorySaver())
        await self.graph.connect()
        self.app = FastAPI()

        @self.app.exception_handler(DomainError)
        async def domain_error_handler(_request, error: DomainError):
            from fastapi.responses import JSONResponse

            return JSONResponse(
                status_code=error.status_code,
                content={"message": error.message},
            )

        self.app.include_router(router, prefix="/systems")
        self.app.dependency_overrides[get_db] = self.database_override
        self.app.dependency_overrides[get_current_principal] = lambda: self.principal
        self.app.dependency_overrides[get_ai_provider] = lambda: self.provider
        self.app.dependency_overrides[get_artifact_storage] = lambda: self.storage
        self.app.dependency_overrides[get_agent_graph] = lambda: self.graph
        self.client = AsyncClient(
            transport=ASGITransport(app=self.app),
            base_url="http://test",
        )

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        await self.graph.disconnect()
        await self.close_foundation_database()

    async def _stream(self, payload: dict[str, object]):
        payload = {"conversation_id": str(self.conversation.id), **payload}
        return await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json=payload,
        )

    @staticmethod
    def _event_data(
        response,
        event_name: str,
    ) -> dict[str, object]:
        return next(
            data for name, data in parse_sse(response.text) if name == event_name
        )

    async def test_complete_context_lifecycle_preserves_exact_approval_target(
        self,
    ) -> None:
        started = await self._stream({"action": "start_context"})
        self.assertEqual(started.status_code, 200)
        question_batch_id = UUID(
            str(
                self._event_data(started, "clarification_completed")[
                    "question_batch_id"
                ]
            )
        )
        question = await self.session.scalar(
            select(Message).where(
                Message.conversation_id == self.conversation.id,
                Message.question_batch_id == question_batch_id,
                Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
            )
        )
        assert question is not None

        answered = await self._stream(
            {
                "action": "submit_answers",
                "question_batch_id": str(question_batch_id),
                "answers": [
                    {
                        "question_id": str(question.id),
                        "custom_answer": "India lead nurturing.",
                    }
                ],
            }
        )
        self.assertEqual(answered.status_code, 200)
        first_package_id = UUID(
            str(
                self._event_data(answered, "context_package_completed")[
                    "context_package_artifact_id"
                ]
            )
        )

        wrong_target = await self._stream(
            {
                "action": "decide_context_package",
                "package_artifact_id": str(uuid4()),
                "decision": "approve",
            }
        )
        self.assertEqual(wrong_target.status_code, 409)
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.CONTEXT)

        changes = await self._stream(
            {
                "action": "decide_context_package",
                "package_artifact_id": str(first_package_id),
                "decision": "request_changes",
                "comment": "Use the confirmed India channel rule.",
            }
        )
        self.assertEqual(changes.status_code, 200)
        self.assertEqual(parse_sse(changes.text)[-1][0], "revision_discussion")
        feedback = await MessageService.create(
            self.session,
            self.principal,
            self.system.id,
            self.conversation.id,
            MessageCreateRequest(
                body="The approved channel for this version is SMS."
            ),
            uuid4(),
        )
        self.assertEqual(feedback.body, "The approved channel for this version is SMS.")

        revised = await self._stream({"action": "revise_context_package"})
        self.assertEqual(revised.status_code, 200)
        revised_package_id = UUID(
            str(
                self._event_data(revised, "context_package_completed")[
                    "context_package_artifact_id"
                ]
            )
        )
        self.assertNotEqual(revised_package_id, first_package_id)
        package_count = await self.session.scalar(
            select(func.count(Artifact.id)).where(
                Artifact.system_id == self.system.id,
                Artifact.kind == "context_package",
            )
        )
        self.assertEqual(package_count, 2)

        stale_approval = await self._stream(
            {
                "action": "decide_context_package",
                "package_artifact_id": str(first_package_id),
                "decision": "approve",
            }
        )
        self.assertEqual(stale_approval.status_code, 409)
        approved = await self._stream(
            {
                "action": "decide_context_package",
                "package_artifact_id": str(revised_package_id),
                "decision": "approve",
            }
        )
        self.assertEqual(approved.status_code, 200)
        self.assertEqual(parse_sse(approved.text)[-1][0], "workflow_completed")
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.REQUIREMENTS)
        self.assertEqual(len(self.provider.requests), 5)


if __name__ == "__main__":
    unittest.main()
