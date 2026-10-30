"""Public code commands enter through the existing agent-stream route."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from config.v1.metiq_config import gemini_config
from core.v1.api.agents.agent_stream_api import router
from core.v1.integrations.gemini.dependency import get_agent_stream_provider
from core.v1.services.agents.graph import get_agent_graph
from core.v1.services.auth import get_current_principal
from core.v1.services.code_change.service import CodeChangeService
from core.v1.storage.dependencies import get_artifact_storage
from utils.v1.connections import get_db


class CodeCommandApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_start_code_returns_a_run_event_from_agent_stream(self) -> None:
        app = FastAPI()
        app.include_router(router, prefix="/systems")
        for dependency in (
            get_db,
            get_agent_stream_provider,
            get_agent_graph,
            get_current_principal,
            get_artifact_storage,
        ):
            app.dependency_overrides[dependency] = lambda: object()
        run_id = uuid4()
        system_id = uuid4()
        with patch.object(
            CodeChangeService, "create", new_callable=AsyncMock
        ) as create:
            create.return_value = SimpleNamespace(
                id=run_id,
                state="awaiting_plan_approval",
                plan_hash="a" * 64,
            )
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    f"/systems/{system_id}/agent-stream",
                    json={
                        "action": "start_code",
                        "system_version_id": str(uuid4()),
                        "context_package_id": str(uuid4()),
                        "repository": "pilot",
                        "intent": "Update the approved lead journey.",
                        "allowed_paths": ["src/journey.py"],
                    },
                )
        self.assertEqual(response.status_code, 200)
        self.assertIn("event: code_plan_proposed", response.text)
        self.assertIn(str(run_id), response.text)
        create.assert_awaited_once()

    async def test_cancel_code_works_when_model_provider_is_disabled(self) -> None:
        app = FastAPI()
        app.include_router(router, prefix="/systems")
        for dependency in (
            get_db,
            get_agent_graph,
            get_current_principal,
            get_artifact_storage,
        ):
            app.dependency_overrides[dependency] = lambda: object()
        run_id = uuid4()
        system_id = uuid4()
        with (
            patch.object(gemini_config, "GEMINI_ENABLED", False),
            patch.object(CodeChangeService, "cancel", new_callable=AsyncMock) as cancel,
        ):
            cancel.return_value = SimpleNamespace(
                id=run_id, state="cancelled", plan_hash="a" * 64
            )
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    f"/systems/{system_id}/agent-stream",
                    json={"action": "cancel_code", "run_id": str(run_id)},
                )
        self.assertEqual(response.status_code, 200)
        self.assertIn("event: code_run_cancelled", response.text)
        cancel.assert_awaited_once()
