import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

from fastapi import APIRouter, FastAPI
from fastapi.responses import Response
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from starlette.requests import Request

import fastapi_application
from config.v1.database import get_db
from core.v1.services.foundation_seed_service import FoundationSeedService
from model.database.v1 import AuditEvent
from tests.foundation_fakes import FoundationDatabaseTestCase
from utils.v1.errors import (
    AuthenticationError,
    AuthorizationError,
    BadRequestError,
    ConflictError,
    NotFoundError,
)


class StartupFailure(RuntimeError):
    pass


class CleanupFailure(RuntimeError):
    pass


class ServingFailure(RuntimeError):
    pass


class FakeDatabase:
    def __init__(
        self,
        *,
        check_error: Exception | None = None,
        disconnect_error: Exception | None = None,
    ) -> None:
        self.check_error = check_error
        self.disconnect_error = disconnect_error
        self.events: list[str] = []

    async def connect(self) -> None:
        self.events.append("connect")

    async def check_connection(self) -> None:
        self.events.append("check")
        if self.check_error:
            raise self.check_error

    async def disconnect(self) -> None:
        self.events.append("disconnect")
        if self.disconnect_error:
            raise self.disconnect_error


class FakeAgentGraph:
    def __init__(
        self,
        events: list[str],
        *,
        connect_error: Exception | None = None,
        disconnect_error: Exception | None = None,
    ) -> None:
        self.events = events
        self.connect_error = connect_error
        self.disconnect_error = disconnect_error

    async def connect(self) -> None:
        self.events.append("graph_connect")
        if self.connect_error:
            raise self.connect_error

    async def disconnect(self) -> None:
        self.events.append("graph_disconnect")
        if self.disconnect_error:
            raise self.disconnect_error


class ApplicationImportTests(unittest.TestCase):
    def test_fastapi_blueprint_owns_router_composition(self) -> None:
        import core
        import core.v1.api.auth as auth_package
        import core.v1.api.source as source_package
        import core.v1.api.system as system_package
        import core.v1.api.workspace as workspace_package
        from core import fastapi_blueprint

        self.assertFalse(hasattr(auth_package, "router"))
        self.assertFalse(hasattr(source_package, "router"))
        self.assertFalse(hasattr(system_package, "router"))
        self.assertFalse(hasattr(workspace_package, "router"))
        self.assertIsInstance(fastapi_blueprint.connect_router, APIRouter)
        self.assertIs(fastapi_blueprint.connect_router, core.connect_router)

    def test_source_upload_route_is_registered_once(self) -> None:
        from core.v1.api.source.artifact_api import router as artifact_router
        from core.v1.api.source.source_category_api import (
            router as source_category_router,
        )

        artifact_upload_routes = [
            route
            for route in artifact_router.routes
            if getattr(route, "path", None) == "/{system_id}/artifacts"
            and "POST" in (getattr(route, "methods", None) or set())
        ]
        category_upload_routes = [
            route
            for route in source_category_router.routes
            if "POST" in (getattr(route, "methods", None) or set())
        ]

        self.assertEqual(len(artifact_upload_routes), 1)
        self.assertEqual(category_upload_routes, [])

    def test_application_exports_only_application_instance(self) -> None:
        from fastapi_application import application

        self.assertIsInstance(application, FastAPI)
        self.assertFalse(hasattr(fastapi_application, "app"))


class ApplicationLifespanTests(unittest.IsolatedAsyncioTestCase):
    async def test_lifespan_orders_database_startup_and_shutdown(self) -> None:
        from fastapi_application import application, lifespan

        database = FakeDatabase()
        graph = FakeAgentGraph(database.events)
        with (
            patch("fastapi_application.database", database),
            patch("fastapi_application.agent_graph", graph, create=True),
        ):
            async with lifespan(application):
                database.events.append("serve")

        self.assertEqual(
            database.events,
            [
                "connect",
                "check",
                "graph_connect",
                "serve",
                "graph_disconnect",
                "disconnect",
            ],
        )

    async def test_graph_startup_failure_cleans_graph_and_database(self) -> None:
        from fastapi_application import application, lifespan

        database = FakeDatabase()
        graph = FakeAgentGraph(
            database.events,
            connect_error=StartupFailure("checkpoint unavailable"),
        )
        with (
            patch("fastapi_application.database", database),
            patch("fastapi_application.agent_graph", graph, create=True),
            self.assertLogs("fastapi_application", level="ERROR"),
            self.assertRaisesRegex(StartupFailure, "checkpoint unavailable"),
        ):
            async with lifespan(application):
                pass

        self.assertEqual(
            database.events,
            [
                "connect",
                "check",
                "graph_connect",
                "graph_disconnect",
                "disconnect",
            ],
        )

    async def test_startup_cleanup_preserves_original_error(self) -> None:
        from fastapi_application import application, lifespan

        database = FakeDatabase(
            check_error=StartupFailure("database unavailable"),
            disconnect_error=CleanupFailure("cleanup unavailable"),
        )
        graph = FakeAgentGraph(database.events)
        with (
            patch("fastapi_application.database", database),
            patch("fastapi_application.agent_graph", graph, create=True),
            self.assertLogs("fastapi_application", level="ERROR"),
            self.assertRaisesRegex(StartupFailure, "database unavailable"),
        ):
            async with lifespan(application):
                pass

        self.assertEqual(database.events, ["connect", "check", "disconnect"])

    async def test_shutdown_cleanup_does_not_mask_serving_error(self) -> None:
        from fastapi_application import application, lifespan

        database = FakeDatabase(disconnect_error=CleanupFailure("cleanup unavailable"))
        graph = FakeAgentGraph(database.events)
        with (
            patch("fastapi_application.database", database),
            patch("fastapi_application.agent_graph", graph, create=True),
            self.assertLogs("fastapi_application", level="ERROR"),
            self.assertRaisesRegex(ServingFailure, "request serving failed"),
        ):
            async with lifespan(application):
                raise ServingFailure("request serving failed")

        self.assertEqual(
            database.events,
            [
                "connect",
                "check",
                "graph_connect",
                "graph_disconnect",
                "disconnect",
            ],
        )

    async def test_shutdown_cleanup_failure_is_reported(self) -> None:
        from fastapi_application import application, lifespan

        database = FakeDatabase(disconnect_error=CleanupFailure("cleanup unavailable"))
        graph = FakeAgentGraph(database.events)
        with (
            patch("fastapi_application.database", database),
            patch("fastapi_application.agent_graph", graph, create=True),
            self.assertLogs("fastapi_application", level="ERROR"),
            self.assertRaisesRegex(CleanupFailure, "cleanup unavailable"),
        ):
            async with lifespan(application):
                pass

        self.assertEqual(
            database.events,
            [
                "connect",
                "check",
                "graph_connect",
                "graph_disconnect",
                "disconnect",
            ],
        )


class RequestMiddlewareTests(unittest.IsolatedAsyncioTestCase):
    async def test_request_id_is_available_to_handlers_and_clients(self) -> None:
        from fastapi_application import request_logging_middleware

        request = Request(
            {
                "type": "http",
                "http_version": "1.1",
                "method": "GET",
                "scheme": "http",
                "path": "/test",
                "raw_path": b"/test",
                "query_string": b"",
                "headers": [],
                "client": ("127.0.0.1", 12345),
                "server": ("127.0.0.1", 8000),
                "root_path": "",
            }
        )
        handler_request_id = None

        async def call_next(current_request: Request) -> Response:
            nonlocal handler_request_id
            handler_request_id = current_request.state.request_id
            return Response(status_code=204)

        response = await request_logging_middleware(request, call_next)
        response_request_id = response.headers["X-Request-ID"]

        self.assertEqual(handler_request_id, response_request_id)
        self.assertEqual(str(UUID(response_request_id)), response_request_id)


class CorsTests(unittest.TestCase):
    def test_cors_origins_are_trimmed_and_empty_values_removed(self) -> None:
        from fastapi_application import _get_cors_origins, api_config

        with patch.object(
            api_config,
            "BACKEND_CORS_ORIGINS",
            " https://one.example, ,https://two.example  ",
        ):
            origins = _get_cors_origins()

        self.assertEqual(
            origins,
            ["https://one.example", "https://two.example"],
        )


class FoundationApplicationIntegrationTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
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

    async def test_openapi_contains_exact_unique_foundation_routes(self) -> None:
        schema = fastapi_application.application.openapi()
        operations = [
            (path, method.upper(), details["operationId"])
            for path, methods in schema["paths"].items()
            if path.startswith("/api/v1")
            for method, details in methods.items()
        ]
        expected = {
            ("/api/v1/auth/me", "GET"),
            ("/api/v1/workspace", "GET"),
            ("/api/v1/workspace/members", "GET"),
            ("/api/v1/workspace/members", "POST"),
            ("/api/v1/workspace/members/{assignment_id}", "PATCH"),
            ("/api/v1/workspace/members/{assignment_id}/revoke", "POST"),
            ("/api/v1/systems", "GET"),
            ("/api/v1/systems", "POST"),
            ("/api/v1/systems/{system_id}/artifacts", "POST"),
            ("/api/v1/systems/{system_id}/artifacts", "GET"),
            ("/api/v1/systems/{system_id}/artifacts/{artifact_id}", "GET"),
            (
                "/api/v1/systems/{system_id}/artifacts/{artifact_id}/content",
                "GET",
            ),
            ("/api/v1/systems/{system_id}", "GET"),
            ("/api/v1/systems/{system_id}", "PATCH"),
            ("/api/v1/systems/{system_id}/members", "GET"),
            ("/api/v1/systems/{system_id}/members", "POST"),
            ("/api/v1/systems/{system_id}/versions", "GET"),
            ("/api/v1/systems/{system_id}/versions", "POST"),
            ("/api/v1/source-categories", "GET"),
            (
                "/api/v1/systems/{system_id}/versions/{version_id}/activate",
                "POST",
            ),
            (
                "/api/v1/systems/{system_id}/versions/"
                "{version_id}/conversations",
                "POST",
            ),
            (
                "/api/v1/systems/{system_id}/versions/"
                "{version_id}/conversations",
                "GET",
            ),
            (
                "/api/v1/systems/{system_id}/conversations/{conversation_id}",
                "GET",
            ),
            (
                "/api/v1/systems/{system_id}/conversations/"
                "{conversation_id}/messages",
                "POST",
            ),
            (
                "/api/v1/systems/{system_id}/conversations/"
                "{conversation_id}/messages",
                "GET",
            ),
            (
                "/api/v1/systems/{system_id}/conversations/"
                "{conversation_id}/agent-chat",
                "POST",
            ),
            (
                "/api/v1/systems/{system_id}/conversations/"
                "{conversation_id}/agent-stream",
                "POST",
            ),
        }

        self.assertEqual({(path, method) for path, method, _ in operations}, expected)
        operation_ids = [operation_id for _, _, operation_id in operations]
        self.assertEqual(len(operation_ids), len(set(operation_ids)))
        forbidden = {"login", "register", "password", "token", "logout"}
        self.assertFalse(
            any(word in path.lower() for path, _, _ in operations for word in forbidden)
        )
        self.assertNotIn(("/api/v1/workspace", "POST"), expected)

    async def test_openapi_groups_conversation_routes_by_purpose(self) -> None:
        schema = fastapi_application.application.openapi()
        paths = schema["paths"]

        self.assertEqual(
            paths[
                "/api/v1/systems/{system_id}/versions/"
                "{version_id}/conversations"
            ]["post"]["tags"],
            ["Conversations"],
        )
        self.assertEqual(
            paths[
                "/api/v1/systems/{system_id}/conversations/"
                "{conversation_id}/messages"
            ]["post"]["tags"],
            ["Messages"],
        )
        self.assertEqual(
            paths[
                "/api/v1/systems/{system_id}/conversations/"
                "{conversation_id}/agent-chat"
            ]["post"]["tags"],
            ["AIAE Agents"],
        )
        self.assertEqual(
            paths[
                "/api/v1/systems/{system_id}/conversations/"
                "{conversation_id}/agent-stream"
            ]["post"]["tags"],
            ["AIAE Agents"],
        )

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

    async def test_api_route_modules_remain_under_two_hundred_lines(self) -> None:
        api_root = Path(__file__).parents[1] / "core" / "v1" / "api"
        route_files = list(api_root.rglob("*_api.py"))
        self.assertGreaterEqual(len(route_files), 5)
        for route_file in route_files:
            with self.subTest(route_file=route_file.name):
                self.assertLess(
                    len(route_file.read_text().splitlines()),
                    200,
                )


if __name__ == "__main__":
    unittest.main()
