"""Single governed agent-stream API tests."""

import hashlib
import json
import unittest
from collections.abc import AsyncIterator
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from core.v1.api.agents.agent_stream_api import router
from core.v1.integrations.gemini.dependency import get_agent_stream_provider
from core.v1.services.agents.graph import get_agent_graph
from core.v1.services.auth import get_current_principal
from core.v1.storage.artifact_storage import AsyncReadable, StoredArtifactObject
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.auth import CurrentPrincipal
from utils.v1.connections import get_db
from utils.v1.enum import (
    RoleKey,
)
from utils.v1.errors import DomainError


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

    async def prepare_retry_stream(
        self, _state, _runtime, *, recovery_checkpoint_id=None
    ):
        return _iterator(self.updates)

    async def prepare_data_design_decision_stream(self, _state, _payload, _runtime):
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
        if not frame or frame.startswith(":"):
            continue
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
            container_name="memory",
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


class AgentStreamApiCase(unittest.IsolatedAsyncioTestCase):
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
        self.invocation = SimpleNamespace(
            state={"safe": "state", "system_version_id": str(uuid4())}, runtime=object()
        )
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
        self.session = SimpleNamespace(rollback=AsyncMock())
        self.app.dependency_overrides[get_db] = lambda: self.session
        self.app.dependency_overrides[get_agent_stream_provider] = lambda: object()
        self.app.dependency_overrides[get_artifact_storage] = lambda: object()

    async def _post(
        self,
        payload: dict[str, object],
        graph: FakeGraph,
    ):
        payload = {"conversation_id": str(self.conversation_id), **payload}
        self.app.dependency_overrides[get_agent_graph] = lambda: graph
        lock = SimpleNamespace(acquire=AsyncMock(), release=AsyncMock())
        with (
            patch(
                "core.v1.api.agents.agent_stream_api.require_command_editor",
                new_callable=AsyncMock,
            ),
            patch(
                "core.v1.services.telemetry.observations.WorkflowObservations.persist",
                new_callable=AsyncMock,
            ),
            patch(
                "core.v1.services.agents.workflow.service."
                "AgentWorkflowService._create_invocation",
                AsyncMock(return_value=self.invocation),
            ),
            patch(
                "core.v1.services.agents.workflow.service.ConversationExecutionLock",
                return_value=lock,
            ),
        ):
            async with AsyncClient(
                transport=ASGITransport(app=self.app),
                base_url="http://test",
            ) as client:
                return await client.post(
                    f"/systems/{self.system_id}/agent-stream",
                    json=payload,
                )
