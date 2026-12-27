"""Public code commands enter through the existing agent-stream route."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.integrations.gemini.dependency import get_agent_stream_provider
from core.v1.services.code_change.service import CodeChangeService
from tests.agent_lifecycle_fixture import AgentLifecycleCase
from utils.v1.enum import LifecycleStage


class CodeCommandApiTests(AgentLifecycleCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.system.current_stage = LifecycleStage.BUILD
        await self.session.commit()

    async def test_start_code_returns_a_run_event_from_agent_stream(self) -> None:
        run_id = uuid4()
        with patch.object(
            CodeChangeService, "create", new_callable=AsyncMock
        ) as create:
            create.return_value = SimpleNamespace(
                id=run_id, state="awaiting_plan_approval", plan_hash="a" * 64
            )
            response = await self.client.post(
                f"/systems/{self.system.id}/agent-stream",
                json={
                    "action": "start_code",
                    "system_version_id": str(self.system.working_version_id),
                    "context_package_id": str(uuid4()),
                    "repository": "pilot",
                    "intent": "Update the approved journey.",
                    "allowed_paths": ["src/journey.py"],
                },
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("event: code_plan_proposed", response.text)
        self.assertIn(str(run_id), response.text)
        create.assert_awaited_once()

    async def test_cancel_code_works_when_model_provider_is_disabled(self) -> None:
        del self.app.dependency_overrides[get_agent_stream_provider]
        run_id = uuid4()
        with (
            patch.object(gemini_config, "GEMINI_ENABLED", False),
            patch.object(CodeChangeService, "cancel", new_callable=AsyncMock) as cancel,
        ):
            cancel.return_value = SimpleNamespace(
                id=run_id, state="cancelled", plan_hash="a" * 64
            )
            response = await self.client.post(
                f"/systems/{self.system.id}/agent-stream",
                json={"action": "cancel_code", "run_id": str(run_id)},
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("event: code_run_cancelled", response.text)
        cancel.assert_awaited_once()
