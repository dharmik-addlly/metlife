import unittest
from unittest.mock import patch

import fastapi_application
from core.v1.services.foundation import FoundationSeedService
from tests.foundation_fakes import FoundationDatabaseTestCase


class FoundationApplicationCase(
    FoundationDatabaseTestCase, unittest.IsolatedAsyncioTestCase
):
    exercise_authentication_middleware = False

    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        await FoundationSeedService.seed(self.session, self.foundation_config)
        from core.v1.services.auth import AuthService

        self.principal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)
        if not self.exercise_authentication_middleware:
            # Domain integration tests already override the principal dependency.
            # Password login and coverage tests exercise the real JWT middleware.
            middleware = patch(
                "utils.v1.auth.middleware.verify_session_token", return_value=None
            )
            middleware.start()
            self.addCleanup(middleware.stop)

    async def asyncTearDown(self) -> None:
        fastapi_application.application.dependency_overrides.clear()
        await self.close_foundation_database()
