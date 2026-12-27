"""A permission must preserve the role, action and every restriction of a decision."""

import unittest

from core.v1.services.agents.runtime.schemas import ContextPermission
from core.v1.services.context.permission_evidence import _answered, _qualified_scope


class PermissionAnswerTests(unittest.TestCase):
    def test_roles_only_reply_keeps_confirmation_attached_to_its_question(self):
        question = (
            "Which roles are authorised to permit a due date earlier than "
            "the task creation date?"
        )
        answer = "Only Administrators and Managers, after explicit confirmation."
        scope = "a due date earlier than the task creation date"
        for role in ("Administrator", "Manager"):
            self.assert_binding(
                question, answer, role, "permit", scope + " after explicit confirmation"
            )
            self.assert_binding(
                question,
                answer,
                role,
                "permit",
                scope + ", after explicit confirmation",
            )
            self.assert_binding(
                question,
                answer,
                role,
                "permit",
                "due date earlier than task creation date after explicit confirmation",
            )
        for changed in (
            scope,
            scope + " after approval",
            scope + ", before explicit confirmation",
            scope + ", after confirmation",
            scope + " without approval, after explicit confirmation",
            "any date after explicit confirmation",
        ):
            row = ContextPermission(role="Manager", action="permit", scope=changed)
            self.assertFalse(_answered(row, answer, question))
        row = ContextPermission(
            role="Manager",
            action="permit",
            scope=scope + " after explicit confirmation",
        )
        self.assertFalse(
            _answered(
                row, answer, question.replace("are authorised", "are not authorised")
            )
        )
        self.assertFalse(_answered(row, answer + " Except on holidays.", question))

    def test_leading_scope_binds_to_its_own_actions_only(self):
        q = "Which roles are permitted to delete, archive, or reassign tasks?"
        a = (
            "Managers may delete all tasks. Employees may view their own tasks. "
            "On tasks assigned to them by another user, Employees may "
            "update task status and add comments only."
        )

        def supported(action, scope, role="Employee"):
            row = ContextPermission(role=role, action=action, scope=scope)
            return _answered(row, a, q)

        limit = "on tasks assigned to them by another user"
        self.assertTrue(supported("update", "task status " + limit))
        self.assertTrue(supported("add", "comments " + limit))
        self.assertTrue(supported("update task status", limit))
        for scope in ("comments only " + limit, "comments " + limit + " only"):
            self.assertFalse(supported("add", scope))
            row = ContextPermission(role="Employee", action="add", scope=scope)
            aligned = _qualified_scope(row, a)
            self.assertEqual(
                aligned.scope,
                "comments "
                + limit
                + " (Employees may update task status and add comments only)",
            )
            self.assertTrue(_answered(aligned, a, q))
            self.assertIsNone(_qualified_scope(aligned, a))
            self.assertIsNone(
                _qualified_scope(row.model_copy(update={"role": "Manager"}), a)
            )
        self.assertFalse(supported("update", "task status"))
        self.assertFalse(supported("add", "comments on tasks"))
        self.assertFalse(supported("update", "comments " + limit))
        self.assertFalse(supported("delete", "all tasks"))
        self.assertFalse(supported("archive", "their own tasks"))
        self.assertFalse(supported("add", "comments " + limit, "Manager"))

    def assert_binding(self, question, answer, role, action, scope):
        row = ContextPermission(role=role, action=action, scope=scope)
        self.assertTrue(_answered(row, answer, question), row)
        for bad in (
            dict(role="Observer"),
            dict(action="publish"),
            dict(scope="all records"),
        ):
            self.assertFalse(_answered(row.model_copy(update=bad), answer, question))
        self.assertFalse(_answered(row, "No, " + answer, question))
        self.assertFalse(_answered(row, answer, "May Observers publish all records?"))

    def test_restore_requires_full_confirmation(self):
        question = (
            "Can Administrators and Managers restore an archived task "
            "back to the active task list?"
        )
        for role in ("Administrator", "Manager"):
            self.assert_binding(
                question,
                "Yes, archived tasks can be restored to active",
                role,
                "restore",
                "archived tasks back to active",
            )
        row = ContextPermission(
            role="Manager", action="restore", scope="archived tasks back to active"
        )
        for answer in (
            "No",
            "Yes, only Administrators",
            "Yes, archived tasks can be restored to active after approval",
        ):
            self.assertFalse(_answered(row, answer, question))

    def test_override_preserves_condition_and_confirmation(self):
        question = (
            "How should the system handle a task due date set earlier "
            "than the creation date?"
        )
        answer = "Allow Administrators and Managers to override with confirmation"
        for role in ("Administrator", "Manager"):
            self.assert_binding(
                question,
                answer,
                role,
                "override",
                "task due date earlier than creation date with confirmation",
            )
        for scope in (
            "task due date earlier than creation date",
            "task due date later than creation date with confirmation",
        ):
            self.assertFalse(
                _answered(
                    ContextPermission(role="Manager", action="override", scope=scope),
                    answer,
                    question,
                )
            )

    def test_selected_scope_keeps_surfaces(self):
        self.assert_binding(
            "Which records should Supervisors be permitted to view and manage?",
            "All records across the application",
            "Supervisor",
            "view and manage",
            "all records across the application",
        )
        q = (
            "Which tasks should an Employee be permitted to view "
            "in task views, search, and dashboard summaries?"
        )
        a = "Only tasks they created or are assigned to"
        self.assert_binding(
            q,
            a,
            "Employee",
            "view",
            a + " in task views, search, and dashboard summaries",
        )
        self.assertFalse(
            _answered(ContextPermission(role="Employee", action="view", scope=a), a, q)
        )

    def test_answer_supplies_changes_only_on_the_question_scope(self):
        self.assert_binding(
            "Which updates can an Employee make to a task assigned to them "
            "by another user?",
            "Update task status and add comments only",
            "Employee",
            "update task status and add comments",
            "only on tasks assigned to them by another user",
        )

    def test_roles_with_alternative_actions(self):
        q = "Which roles are permitted to delete, archive, or reassign tasks?"
        self.assert_binding(
            q, "Administrators only", "Administrator", "delete", "tasks"
        )
        self.assert_binding(
            "Which roles are authorised to permit a due date earlier than "
            "the task creation date?",
            "Administrators only",
            "Administrator",
            "permit",
            "a due date earlier than the task creation date",
        )
