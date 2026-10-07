import unittest
from unittest.mock import patch
from uuid import UUID

from fastapi import FastAPI
from fastapi.responses import Response
from starlette.requests import Request

import fastapi_application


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


class ApplicationImportTests(unittest.TestCase):
    def test_application_exports_only_application_instance(self) -> None:
        from fastapi_application import application

        self.assertIsInstance(application, FastAPI)
        self.assertFalse(hasattr(fastapi_application, "app"))


class ApplicationLifespanTests(unittest.IsolatedAsyncioTestCase):
    async def test_lifespan_orders_database_startup_and_shutdown(self) -> None:
        from fastapi_application import application, lifespan

        database = FakeDatabase()
        with patch("fastapi_application.database", database):
            async with lifespan(application):
                database.events.append("serve")

        self.assertEqual(
            database.events,
            ["connect", "check", "serve", "disconnect"],
        )

    async def test_startup_cleanup_preserves_original_error(self) -> None:
        from fastapi_application import application, lifespan

        database = FakeDatabase(
            check_error=StartupFailure("database unavailable"),
            disconnect_error=CleanupFailure("cleanup unavailable"),
        )
        with (
            patch("fastapi_application.database", database),
            self.assertLogs("fastapi_application", level="ERROR"),
            self.assertRaisesRegex(StartupFailure, "database unavailable"),
        ):
            async with lifespan(application):
                pass

        self.assertEqual(database.events, ["connect", "check", "disconnect"])

    async def test_shutdown_cleanup_does_not_mask_serving_error(self) -> None:
        from fastapi_application import application, lifespan

        database = FakeDatabase(disconnect_error=CleanupFailure("cleanup unavailable"))
        with (
            patch("fastapi_application.database", database),
            self.assertLogs("fastapi_application", level="ERROR"),
            self.assertRaisesRegex(ServingFailure, "request serving failed"),
        ):
            async with lifespan(application):
                raise ServingFailure("request serving failed")

        self.assertEqual(database.events, ["connect", "check", "disconnect"])

    async def test_shutdown_cleanup_failure_is_reported(self) -> None:
        from fastapi_application import application, lifespan

        database = FakeDatabase(disconnect_error=CleanupFailure("cleanup unavailable"))
        with (
            patch("fastapi_application.database", database),
            self.assertLogs("fastapi_application", level="ERROR"),
            self.assertRaisesRegex(CleanupFailure, "cleanup unavailable"),
        ):
            async with lifespan(application):
                pass

        self.assertEqual(database.events, ["connect", "check", "disconnect"])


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


if __name__ == "__main__":
    unittest.main()
