import unittest

import fastapi_application
from core.v1.services.foundation_seed_service import FoundationSeedService
from tests.foundation_fakes import FoundationDatabaseTestCase


class FoundationApplicationCase(
    FoundationDatabaseTestCase, unittest.IsolatedAsyncioTestCase
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        await FoundationSeedService.seed(self.session, self.foundation_config)
        from core.v1.services.auth import AuthService

        self.principal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)

    async def asyncTearDown(self) -> None:
        fastapi_application.application.dependency_overrides.clear()
        await self.close_foundation_database()
