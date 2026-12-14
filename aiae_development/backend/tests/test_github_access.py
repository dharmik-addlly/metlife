"""Keep repository administration consistent with project and workspace roles."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.github.access import access
from utils.v1.enum import RoleKey
from utils.v1.errors import AuthorizationError, NotFoundError


class GitHubAccessTests(unittest.IsolatedAsyncioTestCase):
    async def test_repository_management_role_matrix(self):
        cases = [
            (True, RoleKey.WORKSPACE_ADMIN, [], True),
            (False, RoleKey.REVIEWER, [RoleKey.PROJECT_OWNER], True),
            (False, RoleKey.REVIEWER, [RoleKey.TECHNICAL_OWNER], True),
            (False, RoleKey.TECHNICAL_OWNER, [RoleKey.REVIEWER], True),
            (False, RoleKey.TECHNICAL_OWNER, [], False),
            (False, RoleKey.BUSINESS_OWNER, [RoleKey.REVIEWER], False),
            (False, RoleKey.DATA_OWNER, [RoleKey.REVIEWER], False),
            (False, RoleKey.QA_LEAD, [RoleKey.QA_LEAD], False),
            (False, RoleKey.REVIEWER, [RoleKey.REVIEWER], False),
        ]
        for admin, workspace_role, project_roles, allowed in cases:
            with self.subTest(workspace=workspace_role, project=project_roles):
                principal = SimpleNamespace(
                    is_workspace_admin=admin, workspace_role=workspace_role
                )
                scope = SimpleNamespace(system_roles=frozenset(project_roles))
                with patch(
                    "core.v1.services.github.access.ConversationScopeService.load_visible",
                    new=AsyncMock(return_value=scope),
                ) as visible:
                    project = uuid4()
                    if allowed:
                        self.assertIs(await access(None, principal, project), scope)
                    else:
                        with self.assertRaises(AuthorizationError):
                            await access(None, principal, project)
                    visible.assert_awaited_once_with(
                        None, principal, project, for_update=False
                    )
                    self.assertIs(
                        await access(None, principal, project, write=False), scope
                    )

    async def test_administrator_still_requires_project_visibility(self):
        with (
            patch(
                "core.v1.services.github.access.ConversationScopeService.load_visible",
                new=AsyncMock(side_effect=NotFoundError("Project unavailable.")),
            ),
            self.assertRaises(NotFoundError),
        ):
            await access(None, SimpleNamespace(is_workspace_admin=True), uuid4())
