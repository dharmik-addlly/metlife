"""Single governed agent-stream API tests."""

import unittest
from uuid import uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from langgraph.checkpoint.memory import InMemorySaver

from core.v1.api.agents.agent_stream_api import router
from core.v1.integrations.gemini.dependency import get_agent_stream_provider
from core.v1.services.agents.graph import AgentGraphManager, get_agent_graph
from core.v1.services.agents.runtime.schemas import (
    ClarificationBatchOutput,
    ClarificationQuestionOutput,
)
from core.v1.services.auth import AuthService, get_current_principal
from core.v1.services.foundation import FoundationSeedService
from core.v1.services.source.source_category_seed_service import (
    SourceCategorySeedService,
)
from core.v1.services.system import SystemService
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.system import SystemCreateRequest
from model.database.v1 import AccessAssignment, Conversation, Message, System
from tests.agent_stream_fakes import MemoryArtifactStorage, parse_sse
from tests.agent_stream_results import (
    LifecycleProvider,
    _agent_result,
    _package_result,
    _understanding_result,
)
from tests.foundation_fakes import FoundationDatabaseTestCase
from utils.v1.connections import get_db
from utils.v1.enum import (
    AssignmentStatus,
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
    QuestionAnswerMode,
    RoleKey,
)
from utils.v1.errors import DomainError


class AgentLifecycleCase(FoundationDatabaseTestCase, unittest.IsolatedAsyncioTestCase):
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
        first_understanding = _understanding_result("India lead nurturing is in scope.")
        first_package = _package_result("before review")
        revised_understanding = _understanding_result(
            "India lead nurturing uses the revised channel rule."
        )
        revised_package = _package_result("after review")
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
                first_understanding,
                first_understanding,
                first_package,
                first_package,
                revised_understanding,
                revised_understanding,
                revised_package,
                revised_package,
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
        self.app.dependency_overrides[get_agent_stream_provider] = lambda: self.provider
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
