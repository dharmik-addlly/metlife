import json
import unittest
from collections.abc import AsyncIterator
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient

from config.v1.database import get_db
from core.v1.ai.dependencies import get_ai_provider
from core.v1.api.context.agent_stream_api import _event_body, router
from core.v1.services.agents.graph import get_agent_graph
from core.v1.services.auth import get_current_principal
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.auth import CurrentPrincipal
from utils.v1.enum import RoleKey
from utils.v1.errors import AuthorizationError, DomainError


class FakeGraph:
    def __init__(self, updates: list[dict[str, object]]) -> None:
        self.updates = updates
        self.closed = False

    def _updates(self) -> AsyncIterator[dict[str, object]]:
        async def iterate() -> AsyncIterator[dict[str, object]]:
            try:
                for update in self.updates:
                    yield update
            finally:
                self.closed = True

        return iterate()

    def stream(self, _state, _runtime) -> AsyncIterator[dict[str, object]]:
        return self._updates()

    def stream_answers(
        self, _state, _payload, _runtime
    ) -> AsyncIterator[dict[str, object]]:
        return self._updates()

    def stream_decision(
        self, _state, _payload, _runtime
    ) -> AsyncIterator[dict[str, object]]:
        return self._updates()


class FailingGraph(FakeGraph):
    def _updates(self) -> AsyncIterator[dict[str, object]]:
        async def iterate() -> AsyncIterator[dict[str, object]]:
            raise RuntimeError(
                "postgresql://admin:secret@db/internal prompt PRIVATE KEY"
            )
            yield {}

        return iterate()


def parse_sse(body: str) -> list[tuple[str, dict[str, object]]]:
    events: list[tuple[str, dict[str, object]]] = []
    for frame in body.strip().split("\n\n"):
        lines = frame.splitlines()
        name = lines[0].removeprefix("event: ")
        data = json.loads(lines[1].removeprefix("data: "))
        events.append((name, data))
    return events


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
        self.app.dependency_overrides[get_agent_graph] = lambda: graph
        with patch(
            "core.v1.api.context.agent_stream_api.create_agent_invocation",
            return_value=self.invocation,
        ):
            async with AsyncClient(
                transport=ASGITransport(app=self.app),
                base_url="http://test",
            ) as client:
                return await client.post(
                    f"/systems/{self.system_id}/conversations/"
                    f"{self.conversation_id}/agent-events",
                    json=payload,
                )

    async def test_lifecycle_emits_safe_ordered_events(self) -> None:
        graph = FakeGraph(
            [
                {
                    "clarification_agent": {
                        "phase": "waiting_for_answers",
                        "question_batch_id": str(uuid4()),
                        "prompt": "do not expose",
                        "document": "private source text",
                    }
                },
                {
                    "__interrupt__": (
                        {"kind": "clarification_answers", "credentials": "secret"},
                    )
                },
            ]
        )

        response = await self._post({"operation": "lifecycle"}, graph)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers["content-type"],
            "text/event-stream; charset=utf-8",
        )
        events = parse_sse(response.text)
        self.assertEqual(
            [name for name, _ in events],
            [
                "clarification_started",
                "clarification_completed",
                "waiting_for_answers",
            ],
        )
        serialized = response.text.lower()
        self.assertNotIn("do not expose", serialized)
        self.assertNotIn("private source", serialized)
        self.assertNotIn("credentials", serialized)
        self.assertTrue(graph.closed)

    async def test_answers_emit_generation_and_approval_wait(self) -> None:
        graph = FakeGraph(
            [
                {"understanding_agent": {"phase": "understanding_completed"}},
                {"context_package_agent": {"phase": "waiting_for_approval"}},
                {"__interrupt__": ({"kind": "data_owner_decision"},)},
            ]
        )
        question_id = uuid4()

        response = await self._post(
            {
                "operation": "answers",
                "question_batch_id": str(uuid4()),
                "answers": [
                    {
                        "question_id": str(question_id),
                        "custom_answer": "Email",
                    }
                ],
            },
            graph,
        )

        self.assertEqual(
            [name for name, _ in parse_sse(response.text)],
            [
                "understanding_started",
                "understanding_completed",
                "context_package_completed",
                "waiting_for_approval",
            ],
        )

    async def test_decision_and_revision_events_are_explicit(self) -> None:
        decision_graph = FakeGraph(
            [{"decision_gate": {"phase": "revision_discussion"}}]
        )
        package_id = uuid4()
        decision = await self._post(
            {
                "operation": "decision",
                "package_artifact_id": str(package_id),
                "decision": "request_changes",
                "comment": "Correct the channel rules.",
            },
            decision_graph,
        )
        self.assertEqual(
            [name for name, _ in parse_sse(decision.text)],
            ["revision_discussion"],
        )

        revision_graph = FakeGraph(
            [
                {"understanding_agent": {"phase": "understanding_completed"}},
                {"context_package_agent": {"phase": "waiting_for_approval"}},
                {"__interrupt__": ({"kind": "data_owner_decision"},)},
            ]
        )
        revision = await self._post({"operation": "revision"}, revision_graph)
        self.assertEqual(
            [name for name, _ in parse_sse(revision.text)],
            [
                "revision_started",
                "understanding_completed",
                "context_package_completed",
                "revision_completed",
                "waiting_for_approval",
            ],
        )

    async def test_approve_emits_workflow_completed(self) -> None:
        graph = FakeGraph([{"decision_gate": {"phase": "completed"}}])
        response = await self._post(
            {
                "operation": "decision",
                "package_artifact_id": str(uuid4()),
                "decision": "approve",
            },
            graph,
        )
        self.assertEqual(
            [name for name, _ in parse_sse(response.text)],
            ["workflow_completed"],
        )

    async def test_failure_event_redacts_raw_exception(self) -> None:
        response = await self._post({"operation": "lifecycle"}, FailingGraph([]))

        self.assertEqual(response.status_code, 200)
        events = parse_sse(response.text)
        self.assertEqual(events[-1][0], "workflow_failed")
        self.assertEqual(events[-1][1]["error_code"], "workflow_failed")
        self.assertNotIn("postgresql", response.text.lower())
        self.assertNotIn("secret", response.text.lower())
        self.assertNotIn("private key", response.text.lower())

    async def test_disconnect_closes_graph_stream_without_more_events(self) -> None:
        class DisconnectedRequest:
            async def is_disconnected(self) -> bool:
                return True

        graph = FakeGraph(
            [{"clarification_agent": {"phase": "waiting_for_answers"}}]
        )
        chunks = [
            chunk
            async for chunk in _event_body(
                DisconnectedRequest(),
                "lifecycle",
                graph.stream({}, object()),
                self.system_id,
                self.conversation_id,
            )
        ]

        self.assertEqual(len(chunks), 1)
        self.assertIn(b"event: clarification_started", chunks[0])
        self.assertTrue(graph.closed)

    async def test_unknown_operation_and_extra_fields_are_rejected(self) -> None:
        unknown = await self._post({"operation": "unknown"}, FakeGraph([]))
        extra = await self._post(
            {"operation": "lifecycle", "private_key": "secret"}, FakeGraph([])
        )

        self.assertEqual(unknown.status_code, 422)
        self.assertEqual(extra.status_code, 422)

    async def test_authorization_and_scope_fail_before_streaming(self) -> None:
        async def unauthorized_invocation(**_kwargs):
            raise AuthorizationError("Conversation is outside this system.")

        graph = FakeGraph([])
        self.app.dependency_overrides[get_agent_graph] = lambda: graph
        with patch(
            "core.v1.api.context.agent_stream_api.create_agent_invocation",
            side_effect=unauthorized_invocation,
        ):
            async with AsyncClient(
                transport=ASGITransport(app=self.app), base_url="http://test"
            ) as client:
                response = await client.post(
                    f"/systems/{self.system_id}/conversations/"
                    f"{self.conversation_id}/agent-events",
                    json={"operation": "lifecycle"},
                )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(graph.closed)

        def unauthenticated():
            raise HTTPException(status_code=401)

        self.app.dependency_overrides[get_current_principal] = unauthenticated
        response = await self._post({"operation": "lifecycle"}, graph)
        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
