"""Final regression jobs do not depend on a configured model provider."""

import unittest
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from core.v1.services.agents.jobs import AgentRunWorker


class NativeFinalWorkerTests(unittest.IsolatedAsyncioTestCase):
    async def test_final_actions_skip_provider_factory_but_resolve_authority(self):
        for action in ("start_final_tests", "decide_final_tests"):
            run = SimpleNamespace(
                id=uuid4(), action=action, created_by_id=uuid4(), system_id=uuid4()
            )
            db_session = SimpleNamespace(scalar=AsyncMock(return_value=run))

            @asynccontextmanager
            async def session(current=db_session):
                yield current

            factory = Mock(side_effect=AssertionError("Model provider is disabled"))
            worker = AgentRunWorker(
                SimpleNamespace(session=session),
                None,
                factory,
                None,
                worker_id="native-worker",
                lease_seconds=120,
                poll_seconds=1,
            )
            worker.execute_claimed = AsyncMock()
            principal = object()
            with patch(
                "core.v1.services.agents.jobs.worker.AuthService.resolve_worker_principal",
                AsyncMock(return_value=principal),
            ) as resolve:
                await worker._execute_owned(run)
            factory.assert_not_called()
            resolve.assert_awaited_once_with(
                db_session, run.created_by_id, run.system_id
            )
            worker.execute_claimed.assert_awaited_once_with(
                db_session, run, principal, None
            )
