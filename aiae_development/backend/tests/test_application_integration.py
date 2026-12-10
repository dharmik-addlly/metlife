from uuid import UUID, uuid4

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

import fastapi_application
from model.database.v1 import AuditEvent
from tests.application_integration_fixture import FoundationApplicationCase
from utils.v1.connections import get_db
from utils.v1.errors import (
    AuthenticationError,
    AuthorizationError,
    BadRequestError,
    ConflictError,
    NotFoundError,
)


class ApplicationIntegrationTests(FoundationApplicationCase):
    async def test_every_public_api_has_a_clear_description(self) -> None:
        schema = fastapi_application.application.openapi()
        missing = [
            f"{method.upper()} {path}"
            for path, methods in schema["paths"].items()
            if path.startswith("/api/v1")
            for method, details in methods.items()
            if not details.get("description", "").strip()
        ]

        self.assertEqual(missing, [])

    async def test_domain_errors_use_one_response_contract(self) -> None:
        from core.v1.services.auth import get_current_principal

        error_cases = (
            (BadRequestError("bad request"), 400),
            (AuthenticationError("not authenticated"), 401),
            (AuthorizationError("not authorized"), 403),
            (NotFoundError("not found"), 404),
            (ConflictError("conflict"), 409),
        )
        transport = ASGITransport(app=fastapi_application.application)
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            for error, expected_status in error_cases:

                def raise_error(current_error=error):
                    raise current_error

                fastapi_application.application.dependency_overrides[
                    get_current_principal
                ] = raise_error
                response = await client.get("/api/v1/auth/me")
                self.assertEqual(response.status_code, expected_status)
                self.assertEqual(
                    response.json(),
                    {
                        "success": False,
                        "message": str(error),
                        "data": None,
                        "status_code": expected_status,
                    },
                )

    async def test_request_id_is_used_for_member_audit_event(self) -> None:
        from core.v1.services.auth import get_current_principal

        app = fastapi_application.application
        app.dependency_overrides[get_db] = self.database_override
        app.dependency_overrides[get_current_principal] = lambda: self.principal
        suffix = uuid4().hex
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/api/v1/workspace/members",
                json={
                    "tenant_id": f"tenant-{suffix}",
                    "object_id": f"object-{suffix}",
                    "email": f"member-{suffix}@metlife.com",
                    "password": "Workspace test password!42",
                    "role_key": "reviewer",
                },
            )

        self.assertEqual(response.status_code, 201)
        request_id = UUID(response.headers["X-Request-ID"])
        audit = await self.session.scalar(
            select(AuditEvent).where(
                AuditEvent.event_type == "workspace.member_added",
                AuditEvent.correlation_id == request_id,
            )
        )
        self.assertIsNotNone(audit)
