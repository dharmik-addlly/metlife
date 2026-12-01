import unittest
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import UUID

from fastapi import APIRouter, FastAPI
from fastapi.responses import Response
from starlette.requests import Request

import fastapi_application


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


class ReadinessTests(unittest.IsolatedAsyncioTestCase):
    async def test_readiness_checks_live_database_and_graph(self) -> None:
        execute = AsyncMock()

        @asynccontextmanager
        async def session():
            yield SimpleNamespace(execute=execute)

        database = SimpleNamespace(is_initialized=True, session=session)
        graph = SimpleNamespace(is_connected=True)
        with (
            patch("fastapi_application.database", database),
            patch("fastapi_application.agent_graph", graph),
        ):
            response = await fastapi_application.ready_check()
            self.assertEqual(response.status_code, 200)
            execute.assert_awaited_once()
            execute.side_effect = RuntimeError("database lost")
            self.assertEqual((await fastapi_application.ready_check()).status_code, 503)
            graph.is_connected = False
            execute.reset_mock()
            self.assertEqual((await fastapi_application.ready_check()).status_code, 503)
            execute.assert_not_awaited()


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

    async def test_failed_request_is_logged_and_reraised(self) -> None:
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

        async def call_next(_request: Request) -> Response:
            raise RuntimeError("request failed")

        with (
            self.assertLogs("fastapi_application", level="ERROR") as logs,
            self.assertRaisesRegex(RuntimeError, "request failed"),
        ):
            await request_logging_middleware(request, call_next)

        self.assertTrue(any("failed_in=" in message for message in logs.output))


class CorsTests(unittest.TestCase):
    def test_missing_cors_origins_defaults_to_no_cross_origin_access(self) -> None:
        from fastapi_application import _get_cors_origins, api_config

        with patch.object(api_config, "BACKEND_CORS_ORIGINS", None):
            self.assertEqual(_get_cors_origins(), [])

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
