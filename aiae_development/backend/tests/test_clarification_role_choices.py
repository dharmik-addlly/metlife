"""Exercise grounded role selection and its free-text fallback."""

import unittest

from core.v1.services.agents.runtime.schemas import ClarificationQuestionOutput
from core.v1.services.context.role_choices import with_role_choices
from utils.v1.enum import QuestionAnswerMode


class ClarificationRoleChoiceTests(unittest.TestCase):
    def setUp(self):
        self.question = ClarificationQuestionOutput(
            topic="Release",
            question="Who may release a message?",
            reason="The message workflow refers to a manual release.",
            required=True,
            answer_mode=QuestionAnswerMode.MULTIPLE_CHOICE,
            role_column="Role",
        )

    def test_table_and_plain_text_renderings_preserve_source_labels(self):
        for table in (
            "| Rights | Role |\n| --- | --- |\n| Read | Clerk |\n| Edit | Owner |",
            "Role  /  Permissions\n\n • Clerk — Read.\n\n • Owner — Edit.",
            "Role\tRights\nClerk\tRead\nOwner\tEdit",
            'Role,Rights\nClerk,"Read, search"\nOwner,Edit',
            "Worksheet: Roles\nRow 1\tRole\tRights\n"
            "Row 2\tClerk\tRead\nRow 3\tOwner\tEdit",
        ):
            with self.subTest(table=table):
                result = with_role_choices(self.question, [table])
                self.assertEqual(result.suggested_answers, ["Clerk", "Owner"])
                self.assertEqual(result.answer_mode, QuestionAnswerMode.MULTIPLE_CHOICE)
                self.assertIsNone(result.recommended_answer)

    def test_ambiguous_oversized_or_unverified_choices_leave_question_open(self):
        roster = "Role\tActions\nClerk\tStart\nOwner\tReview"
        for sources, suggestions in (
            ([], []),
            ([roster, roster.replace("Owner", "Manager")], []),
            ([roster], ["Clerk", "Invented"]),
            (["Role\tActions\n" + "\n".join(f"R{i}\tRead" for i in range(8))], []),
        ):
            with self.subTest(sources=sources, suggestions=suggestions):
                result = with_role_choices(
                    self.question.model_copy(update={"suggested_answers": suggestions}),
                    sources,
                )
                self.assertEqual(result.answer_mode, QuestionAnswerMode.FREE_TEXT)
                self.assertEqual(result.suggested_answers, [])

    def test_applicable_subset_keeps_the_source_order(self):
        result = with_role_choices(
            self.question.model_copy(
                update={"suggested_answers": ["Manager", "Clerk"]}
            ),
            ["Role\tRights\nClerk\tStart\nViewer\tRead\nManager\tAssign"],
        )
        self.assertEqual(result.suggested_answers, ["Clerk", "Manager"])
