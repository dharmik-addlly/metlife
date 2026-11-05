import asyncio
import unittest
from unittest.mock import patch

from tests.application_fakes import (
    CleanupFailure,
    FakeAgentGraph,
    FakeDatabase,
    ServingFailure,
    StartupFailure,
)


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

    async def test_startup_cancellation_cleans_database(self) -> None:
        from fastapi_application import application, lifespan

        database = FakeDatabase(check_error=asyncio.CancelledError())
        graph = FakeAgentGraph(database.events)
        with (
            patch("fastapi_application.database", database),
            patch("fastapi_application.agent_graph", graph, create=True),
            self.assertLogs("fastapi_application", level="ERROR"),
            self.assertRaises(asyncio.CancelledError),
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
