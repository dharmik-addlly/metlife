import unittest
from types import SimpleNamespace
from uuid import UUID, uuid4

from pydantic import ValidationError

from config.v1.foundation_config import FoundationConfig
from model.api.v1 import APIResponse, Page
from model.api.v1.system import SystemCreateRequest, SystemUpdateRequest
from model.api.v1.workspace import WorkspaceMemberCreateRequest
from utils.v1.enum import (
    AssignmentStatus,
    LifecycleStage,
    RoleKey,
    SystemStatus,
)
from utils.v1.errors import ConflictError, NotFoundError
from utils.v1.permissions import can_manage_system_members, can_view_system
from utils.v1.request_context import get_request_correlation_id


class FoundationConfigTests(unittest.TestCase):
    def test_development_identity_is_rejected_outside_development(self) -> None:
        with self.assertRaises(ValidationError):
            FoundationConfig(
                AUTH_MODE="development",
                APP_ENVIRONMENT="production",
            )

    def test_fixed_workspace_defaults_are_explicit(self) -> None:
        config = FoundationConfig(_env_file=None)

        self.assertEqual(config.AIAE_WORKSPACE_KEY, "india")
        self.assertEqual(config.AIAE_REGION_CODE, "IN")
        self.assertEqual(config.AIAE_WORKSPACE_ENVIRONMENT, "development")
        self.assertEqual(config.AIAE_WORKSPACE_STATUS, "active")


class APIContractTests(unittest.TestCase):
    def test_project_names_are_trimmed_and_limited_to_3_through_100_characters(self):
        base = dict(
            system_key="project-name",
            market_code="JP",
            lifecycle_template_key="standard",
        )
        for name in [
            "",
            "  ",
            "a",
            "ab",
            "a" * 101,
            " ab ",
            "123 Project",
            " １project",
            "²project",
        ]:
            with self.subTest(name=name), self.assertRaises(ValidationError):
                SystemCreateRequest(**base, display_name=name)
            with self.subTest(update=name), self.assertRaises(ValidationError):
                SystemUpdateRequest(display_name=name)
        for key in ["ab", "a--", "123-project"]:
            with self.subTest(key=key), self.assertRaises(ValidationError):
                SystemCreateRequest(**{**base, "system_key": key})
        with self.assertRaises(ValidationError):
            SystemUpdateRequest(display_name=None)
        for name in ["abc", "a" * 100, "Project 123"]:
            self.assertEqual(
                SystemCreateRequest(**base, display_name=f"  {name}  ").display_name,
                name,
            )
            self.assertEqual(
                SystemUpdateRequest(display_name=f"  {name}  ").display_name, name
            )

    def test_page_serializes_pagination_metadata(self) -> None:
        page = Page[str](items=["one", "two"], total=8, limit=2, offset=4)

        self.assertEqual(
            page.model_dump(),
            {"items": ["one", "two"], "total": 8, "limit": 2, "offset": 4},
        )

    def test_api_response_supports_success_and_error_envelopes(self) -> None:
        success = APIResponse[str](
            success=True,
            message="Found.",
            data="value",
            status_code=200,
        )
        failure = APIResponse[None](
            success=False,
            message="Not found.",
            data=None,
            status_code=404,
        )

        self.assertEqual(
            list(success.model_dump()),
            ["success", "message", "data", "status_code"],
        )
        self.assertEqual(list(failure.model_dump())[-1], "status_code")
        self.assertEqual(failure.model_dump()["status_code"], 404)

    def test_member_creation_requires_a_valid_secret_password(self):
        payload = dict(
            tenant_id="tenant",
            object_id="object",
            email="person@example.com",
            role_key=RoleKey.REVIEWER,
        )
        with self.assertRaises(ValidationError):
            WorkspaceMemberCreateRequest(**payload)
        for password in ("", "short", "x" * 129, " " * 8):
            with self.subTest(length=len(password)), self.assertRaises(ValidationError):
                WorkspaceMemberCreateRequest(**payload, password=password)
        password = "  Admin supplied password!  "
        request = WorkspaceMemberCreateRequest(**payload, password=password)
        self.assertEqual(request.password.get_secret_value(), password)
        self.assertNotIn(password, repr(request))
        self.assertNotIn(password, request.model_dump_json())
        minimal = WorkspaceMemberCreateRequest(
            email=" New.Person@Example.com ",
            password=password,
            role_key=RoleKey.REVIEWER,
        )
        self.assertEqual(minimal.email, "new.person@example.com")
        self.assertIsNone(minimal.tenant_id)
        self.assertIsNone(minimal.object_id)
        self.assertFalse(minimal.is_primary)

    def test_request_models_reject_unknown_fields(self) -> None:
        with self.assertRaises(ValidationError):
            WorkspaceMemberCreateRequest(
                password="Workspace test password!42",
                tenant_id="tenant",
                object_id="object",
                email="person@example.com",
                role_key=RoleKey.BUSINESS_OWNER,
                unexpected=True,
            )

    def test_request_models_reject_unknown_enum_values(self) -> None:
        with self.assertRaises(ValidationError):
            WorkspaceMemberCreateRequest(
                password="Workspace test password!42",
                tenant_id="tenant",
                object_id="object",
                email="person@example.com",
                role_key="super_admin",
            )

        with self.assertRaises(ValidationError):
            SystemUpdateRequest(status="deleted")

    def test_system_create_rejects_duplicate_owner_role_pairs(self) -> None:
        user_id = uuid4()

        with self.assertRaises(ValidationError):
            SystemCreateRequest(
                system_key="claims-assistant",
                market_code="IN",
                lifecycle_template_key="aiae-standard",
                owners=[
                    {"user_id": user_id, "role_key": RoleKey.BUSINESS_OWNER},
                    {"user_id": user_id, "role_key": RoleKey.BUSINESS_OWNER},
                ],
            )


class PermissionTests(unittest.TestCase):
    def test_workspace_admin_can_view_every_system(self) -> None:
        self.assertTrue(
            can_view_system(
                workspace_role=RoleKey.WORKSPACE_ADMIN,
                system_roles=set(),
            )
        )

    def test_workspace_members_need_a_system_assignment(self) -> None:
        self.assertFalse(
            can_view_system(
                workspace_role=RoleKey.BUSINESS_OWNER,
                system_roles=set(),
            )
        )
        self.assertTrue(
            can_view_system(
                workspace_role=RoleKey.BUSINESS_OWNER,
                system_roles={RoleKey.REVIEWER},
            )
        )

    def test_system_membership_management_requires_owner_or_admin(self) -> None:
        self.assertTrue(
            can_manage_system_members(
                workspace_role=RoleKey.WORKSPACE_ADMIN,
                primary_system_roles=set(),
            )
        )
        self.assertTrue(
            can_manage_system_members(
                workspace_role=RoleKey.BUSINESS_OWNER,
                primary_system_roles={RoleKey.TECHNICAL_OWNER},
            )
        )
        self.assertFalse(
            can_manage_system_members(
                workspace_role=RoleKey.BUSINESS_OWNER,
                primary_system_roles={RoleKey.REVIEWER},
            )
        )


class SharedUtilityTests(unittest.TestCase):
    def test_request_correlation_id_reuses_middleware_request_id(self) -> None:
        request_id = uuid4()
        request = SimpleNamespace(state=SimpleNamespace(request_id=str(request_id)))

        self.assertEqual(get_request_correlation_id(request), request_id)

    def test_domain_errors_expose_safe_http_metadata(self) -> None:
        not_found = NotFoundError("System not found.")
        conflict = ConflictError("System key already exists.")

        self.assertEqual(
            (not_found.status_code, not_found.message),
            (404, "System not found."),
        )
        self.assertEqual(
            (conflict.status_code, conflict.message),
            (409, "System key already exists."),
        )

    def test_foundation_enums_are_stable_strings(self) -> None:
        self.assertEqual(AssignmentStatus.ACTIVE, "active")
        self.assertEqual(SystemStatus.ACTIVE, "active")
        self.assertEqual(LifecycleStage.INTAKE, "intake")
        self.assertEqual(UUID(str(uuid4())).version, 4)


if __name__ == "__main__":
    unittest.main()
