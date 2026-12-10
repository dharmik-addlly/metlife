"""Unified governed agent workflow service tests."""

import unittest
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.agents.workflow import AgentWorkflowService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import (
    BuildCodeAction,
)
from utils.v1.enum import RoleKey


async def _updates() -> AsyncIterator[dict[str, object]]:
    if False:
        yield {}


class RecordingGraph:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, object], object | None]] = []

    async def prepare_stream(self, state, runtime):
        self.calls.append(("start", state, None))
        return _updates()

    async def prepare_answers_stream(self, state, payload, runtime):
        self.calls.append(("answers", state, payload))
        return _updates()

    async def prepare_decision_stream(self, state, payload, runtime):
        self.calls.append(("decision", state, payload))
        return _updates()

    async def prepare_retry_stream(
        self, state, runtime, *, recovery_checkpoint_id=None
    ):
        self.calls.append(("retry", state, None))
        return _updates()


class CodeStreamWorkflowTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.system_id = uuid4()
        self.version_id = uuid4()
        self.conversation_id = uuid4()
        self.correlation_id = uuid4()
        self.principal = CurrentPrincipal(
            user_id=uuid4(),
            tenant_id="tenant",
            object_id="object",
            email="owner@metlife.com",
            workspace_id=uuid4(),
            workspace_role=RoleKey.DATA_OWNER,
            is_workspace_admin=False,
        )
        self.session = cast(AsyncSession, object())
        self.provider = cast(AIProvider, object())
        self.storage = cast(ArtifactStorage, object())
        self.graph = RecordingGraph()
        self.scope = SimpleNamespace(
            conversation=SimpleNamespace(system_version_id=self.version_id)
        )

    async def test_build_action_streams_without_context_conversation(self) -> None:
        run_id = uuid4()

        async def execute(*_args, on_progress):
            await on_progress("local_checks_finished", "review_ready")
            return SimpleNamespace(state="awaiting_review_approval")

        with (
            patch(
                "core.v1.services.agents.workflow.code_stream.CodeChangeConfig",
                return_value=SimpleNamespace(AIAE_CODE_CHECKS_ENABLED=True),
            ),
            patch(
                "core.v1.services.agents.workflow.code_stream.CodeChangeService._load",
                new_callable=AsyncMock,
                return_value=SimpleNamespace(state="workspace_ready"),
            ),
            patch(
                "core.v1.services.agents.workflow.code_stream.CodeChangeService._require_operator",
                new_callable=AsyncMock,
            ),
            patch(
                "core.v1.services.agents.workflow.code_stream.CodeBuildWorkflow.run",
                new_callable=AsyncMock,
                side_effect=execute,
            ) as build,
        ):
            prepared = await AgentWorkflowService.prepare_stream(
                session=self.session,
                principal=self.principal,
                system_id=self.system_id,
                payload=BuildCodeAction(action="build_code", run_id=run_id),
                provider=self.provider,
                storage=self.storage,
                graph=cast(object, self.graph),
                correlation_id=self.correlation_id,
            )
            events = [event async for event in prepared.events]
            await prepared.aclose()

        self.assertIsNone(prepared.conversation_id)
        self.assertEqual(prepared.run_id, run_id)
        self.assertEqual(
            [event.name for event in events],
            ["code_run_started", "code_run_progress", "code_run_progress"],
        )
        self.assertEqual(events[-1].data["state"], "awaiting_review_approval")
        build.assert_awaited_once()
