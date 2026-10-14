import unittest

from sqlalchemy import CheckConstraint, UniqueConstraint

from model.database.v1.access_assignment import AccessAssignment
from model.database.v1.user import User
from model.database.v1.workspace import Workspace


def constraint_columns(table, constraint_name: str) -> tuple[str, ...]:
    constraint = next(
        item for item in table.constraints if item.name == constraint_name
    )
    return tuple(column.name for column in constraint.columns)


class DatabaseModelTests(unittest.TestCase):
    def test_identity_and_access_tables_have_exact_columns(self) -> None:
        expected_columns = {
            "users": {
                "id",
                "tenant_id",
                "object_id",
                "email",
                "status",
                "last_login_at",
            },
            "workspaces": {
                "id",
                "workspace_key",
                "region_code",
                "environment",
                "status",
            },
            "access_assignments": {
                "id",
                "user_id",
                "workspace_id",
                "system_id",
                "role_key",
                "is_primary",
                "status",
                "assigned_by_id",
                "assigned_at",
            },
        }

        tables = (User.__table__, Workspace.__table__, AccessAssignment.__table__)

        self.assertEqual({table.name for table in tables}, set(expected_columns))
        for table in tables:
            self.assertEqual(set(table.columns.keys()), expected_columns[table.name])

    def test_users_enforce_tenant_identity_and_email_uniqueness(self) -> None:
        table = User.__table__

        self.assertEqual(
            constraint_columns(table, "uq_users_tenant_object"),
            ("tenant_id", "object_id"),
        )
        self.assertEqual(
            constraint_columns(table, "uq_users_tenant_email"),
            ("tenant_id", "email"),
        )
        self.assertTrue(
            all(
                isinstance(constraint, UniqueConstraint)
                for constraint in table.constraints
                if constraint.name
                in {"uq_users_tenant_object", "uq_users_tenant_email"}
            )
        )

    def test_workspace_key_is_unique(self) -> None:
        self.assertTrue(Workspace.__table__.c.workspace_key.unique)

    def test_access_assignments_reference_expected_scopes_and_users(self) -> None:
        table = AccessAssignment.__table__
        foreign_keys = {
            foreign_key.parent.name: foreign_key.target_fullname
            for foreign_key in table.foreign_keys
        }

        self.assertEqual(
            foreign_keys,
            {
                "user_id": "users.id",
                "workspace_id": "workspaces.id",
                "system_id": "systems.id",
                "assigned_by_id": "users.id",
            },
        )
        self.assertTrue(
            all(foreign_key.constraint.name for foreign_key in table.foreign_keys)
        )

    def test_access_assignment_requires_exactly_one_scope(self) -> None:
        constraint = next(
            item
            for item in AccessAssignment.__table__.constraints
            if item.name == "ck_access_assignments_exactly_one_scope"
        )

        self.assertIsInstance(constraint, CheckConstraint)
        self.assertEqual(
            str(constraint.sqltext),
            "(workspace_id IS NOT NULL) <> (system_id IS NOT NULL)",
        )


if __name__ == "__main__":
    unittest.main()
