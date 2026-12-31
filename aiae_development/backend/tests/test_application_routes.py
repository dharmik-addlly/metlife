import unittest
from pathlib import Path

import fastapi_application


class ApplicationRouteTests(unittest.TestCase):
    def test_openapi_contains_exact_unique_foundation_routes(self) -> None:
        schema = fastapi_application.application.openapi()
        operations = [
            (path, method.upper(), details["operationId"])
            for path, methods in schema["paths"].items()
            if path.startswith("/api/v1")
            for method, details in methods.items()
        ]
        expected = {
            ("/api/v1/notifications", "GET"),
            ("/api/v1/notifications/events", "GET"),
            ("/api/v1/notifications/{notification_id}", "GET"),
            ("/api/v1/notifications/unread-count", "GET"),
            ("/api/v1/notifications/{notification_id}/read", "PATCH"),
            ("/api/v1/notifications/read-all", "POST"),
            ("/api/v1/systems/reference/azure-setup.html", "GET"),
            ("/api/v1/systems/{system_id}/architectures", "GET"),
            ("/api/v1/systems/{system_id}/architectures/{artifact_id}", "GET"),
            ("/api/v1/systems/{system_id}/architectures/{artifact_id}/reopen", "POST"),
            (
                "/api/v1/systems/{system_id}/entity-relationship-designs/{artifact_id}/reopen",
                "POST",
            ),
            ("/api/v1/systems/{system_id}/synthetic-data", "GET"),
            ("/api/v1/systems/{system_id}/synthetic-data/{artifact_id}", "GET"),
            ("/api/v1/systems/{system_id}/synthetic-data/import", "POST"),
            ("/api/v1/systems/{system_id}/workflow-metrics", "GET"),
            ("/api/v1/systems/{system_id}/activity", "GET"),
            (
                "/api/v1/systems/{system_id}/activity/conversations/{conversation_id}",
                "GET",
            ),
            ("/api/v1/systems/{system_id}/model-usage", "GET"),
            ("/api/v1/systems/{system_id}/final-tests", "GET"),
            ("/api/v1/systems/{system_id}/final-tests/{artifact_id}", "GET"),
            (
                "/api/v1/systems/{system_id}/builds/{artifact_id}/handover-preview",
                "GET",
            ),
            (
                "/api/v1/systems/{system_id}/builds/{artifact_id}/handover/prepare-uat",
                "POST",
            ),
            ("/api/v1/systems/{system_id}/build-tasks", "GET"),
            ("/api/v1/systems/{system_id}/build-tasks/{artifact_id}", "GET"),
            ("/api/v1/systems/{system_id}/build-tasks/{artifact_id}/delivery", "POST"),
            ("/api/v1/systems/{system_id}/builds/{artifact_id}/delivery", "GET"),
            ("/api/v1/systems/{system_id}/builds/{artifact_id}/delivery", "POST"),
            ("/api/v1/systems/{system_id}/builds/{artifact_id}/handover.zip", "GET"),
            ("/api/v1/systems/{system_id}/builds/{artifact_id}/reopen", "POST"),
            ("/api/v1/systems/{system_id}/prototypes/{artifact_id}/reopen", "POST"),
            ("/api/v1/systems/{system_id}/build/decisions", "GET"),
            ("/api/v1/systems/{system_id}/build/decisions", "POST"),
            ("/api/v1/systems/{system_id}/build/decisions/reply", "POST"),
            ("/api/v1/systems/{system_id}/build/task-activity", "GET"),
            ("/api/v1/systems/{system_id}/builds", "GET"),
            ("/api/v1/systems/{system_id}/builds/{artifact_id}", "GET"),
            ("/api/v1/systems/{system_id}/builds/{artifact_id}/source.zip", "GET"),
            ("/api/v1/systems/{system_id}/builds/{artifact_id}/qa.zip", "GET"),
            ("/api/v1/systems/{system_id}/github", "GET"),
            ("/api/v1/systems/{system_id}/github", "DELETE"),
            ("/api/v1/systems/{system_id}/github/connect", "POST"),
            ("/api/v1/systems/{system_id}/github/pat", "POST"),
            ("/api/v1/systems/{system_id}/github/complete", "POST"),
            ("/api/v1/systems/{system_id}/github/flows/{flow_id}", "GET"),
            ("/api/v1/systems/{system_id}/github/repositories", "GET"),
            ("/api/v1/systems/{system_id}/github/branches", "GET"),
            ("/api/v1/systems/{system_id}/github/branch-source", "GET"),
            ("/api/v1/systems/{system_id}/github/commits", "GET"),
            ("/api/v1/systems/{system_id}/github/compare", "GET"),
            ("/api/v1/systems/{system_id}/github/repository", "PUT"),
            ("/api/v1/integrations/github/setup", "GET"),
            ("/api/v1/integrations/github/callback", "GET"),
            ("/api/v1/integrations/github/webhook", "POST"),
            ("/api/v1/auth/me", "GET"),
            ("/api/v1/auth/login", "POST"),
            ("/api/v1/auth/refresh", "POST"),
            ("/api/v1/auth/logout", "POST"),
            ("/api/v1/workspace", "GET"),
            ("/api/v1/workspace/role-access/{role}", "PUT"),
            ("/api/v1/workspace/approvals", "GET"),
            ("/api/v1/workspace/build-alerts", "GET"),
            ("/api/v1/workspace/workflow-alerts", "GET"),
            ("/api/v1/workspace/members", "GET"),
            ("/api/v1/workspace/members", "POST"),
            ("/api/v1/workspace/members/{assignment_id}", "PATCH"),
            ("/api/v1/workspace/members/{assignment_id}/revoke", "POST"),
            ("/api/v1/systems", "GET"),
            ("/api/v1/systems", "POST"),
            ("/api/v1/systems/{system_id}/artifacts/{artifact_id}/preview", "GET"),
            (
                "/api/v1/systems/{system_id}/artifacts/{artifact_id}/review-answers",
                "GET",
            ),
            ("/api/v1/systems/{system_id}/review-questions", "GET"),
            ("/api/v1/systems/{system_id}/data-flows/{artifact_id}/review", "GET"),
            ("/api/v1/systems/{system_id}/data-flows/{artifact_id}/label", "PUT"),
            (
                "/api/v1/systems/{system_id}/artifacts/{artifact_id}/design-checks",
                "GET",
            ),
            (
                "/api/v1/systems/{system_id}/artifacts/{artifact_id}/change-requests",
                "GET",
            ),
            (
                "/api/v1/systems/{system_id}/artifacts/{artifact_id}/change-requests",
                "POST",
            ),
            (
                "/api/v1/systems/{system_id}/artifacts/{artifact_id}/change-requests/{request_id}/draft",
                "POST",
            ),
            ("/api/v1/systems/{system_id}/artifacts", "POST"),
            ("/api/v1/systems/{system_id}/artifacts", "GET"),
            ("/api/v1/systems/{system_id}/artifacts/{artifact_id}", "GET"),
            ("/api/v1/systems/{system_id}/artifacts/{artifact_id}", "DELETE"),
            (
                "/api/v1/systems/{system_id}/artifacts/{artifact_id}/content",
                "GET",
            ),
            ("/api/v1/systems/{system_id}/change-requests", "GET"),
            ("/api/v1/systems/{system_id}/lifecycle", "GET"),
            ("/api/v1/systems/{system_id}/lifecycle/{kind}/versions", "GET"),
            ("/api/v1/systems/{system_id}/lifecycle/impact/{artifact_id}", "GET"),
            (
                "/api/v1/systems/{system_id}/requirements/{artifact_id}/items/{requirement_id}/revisions",
                "POST",
            ),
            (
                "/api/v1/systems/{system_id}/requirements/{artifact_id}/working-draft",
                "GET",
            ),
            (
                "/api/v1/systems/{system_id}/requirements/{artifact_id}/working-draft/changes/{request_id}",
                "POST",
            ),
            (
                "/api/v1/systems/{system_id}/requirements/{artifact_id}/working-draft/items/{requirement_id}",
                "PUT",
            ),
            (
                "/api/v1/systems/{system_id}/requirements/{artifact_id}/working-draft/submit",
                "POST",
            ),
            (
                "/api/v1/systems/{system_id}/test-cases/{artifact_id}/items/{case_id}",
                "PUT",
            ),
            (
                "/api/v1/systems/{system_id}/test-cases/{artifact_id}/items/{case_id}",
                "DELETE",
            ),
            ("/api/v1/systems/{system_id}", "DELETE"),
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
            ("/api/v1/systems/{system_id}/conversations", "GET"),
            (
                "/api/v1/systems/{system_id}/conversations/{conversation_id}",
                "GET",
            ),
            ("/api/v1/systems/{system_id}/agent-stream", "POST"),
            ("/api/v1/systems/{system_id}/agent-runs", "POST"),
            ("/api/v1/systems/{system_id}/agent-runs/{run_id}", "GET"),
            ("/api/v1/systems/{system_id}/agent-runs/{run_id}/cancel", "POST"),
            (
                "/api/v1/systems/{system_id}/agent-runs/{run_id}/events",
                "GET",
            ),
            (
                "/api/v1/systems/{system_id}/agent-runs/{run_id}/events/stream",
                "GET",
            ),
            ("/api/v1/systems/{system_id}/code-runs/{run_id}", "GET"),
            ("/api/v1/systems/{system_id}/code-runs/{run_id}/events/stream", "GET"),
            ("/api/v1/systems/{system_id}/code-runs/{run_id}/review", "GET"),
            ("/api/v1/systems/{system_id}/prototypes", "GET"),
            (
                "/api/v1/systems/{system_id}/implementation-plans/{artifact_id}/tasks/{task_id}",
                "PUT",
            ),
            ("/api/v1/systems/{system_id}/implementation-plans", "GET"),
            ("/api/v1/systems/{system_id}/implementation-plans/{artifact_id}", "GET"),
            ("/api/v1/systems/{system_id}/prototypes/{artifact_id}", "GET"),
            ("/api/v1/systems/{system_id}/prototypes/{artifact_id}/preview", "GET"),
            ("/api/v1/systems/{system_id}/prototypes/{artifact_id}/review", "GET"),
            ("/api/v1/systems/{system_id}/prototypes/{artifact_id}/download", "GET"),
        }

        self.assertEqual({(path, method) for path, method, _ in operations}, expected)
        operation_ids = [operation_id for _, _, operation_id in operations]
        self.assertEqual(len(operation_ids), len(set(operation_ids)))
        forbidden = {"register", "password", "token", "otp"}
        self.assertFalse(
            any(word in path.lower() for path, _, _ in operations for word in forbidden)
        )
        self.assertNotIn(("/api/v1/workspace", "POST"), expected)

    def test_openapi_exposes_one_clean_conversation_group(self) -> None:
        schema = fastapi_application.application.openapi()
        paths = schema["paths"]
        conversation_paths = {
            "/api/v1/systems/{system_id}/conversations": "get",
            "/api/v1/systems/{system_id}/conversations/{conversation_id}": "get",
        }

        for path, method in conversation_paths.items():
            with self.subTest(path=path):
                self.assertEqual(paths[path][method]["tags"], ["Conversations"])
        self.assertEqual(
            paths["/api/v1/systems/{system_id}/agent-stream"]["post"]["tags"],
            ["Agent Workflows"],
        )

    def test_api_route_modules_remain_under_two_hundred_lines(self) -> None:
        api_root = Path(__file__).parents[1] / "core" / "v1" / "api"
        route_files = list(api_root.rglob("*_api.py"))
        self.assertGreaterEqual(len(route_files), 5)
        for route_file in route_files:
            with self.subTest(route_file=route_file.name):
                self.assertLess(
                    len(route_file.read_text().splitlines()),
                    200,
                )
