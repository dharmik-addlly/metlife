"""Boundary checks for human-entered member and lifecycle text."""

import unittest
from uuid import uuid4

from pydantic import ValidationError

from core.v1.services.planning.editing import PlanTaskEdit
from core.v1.services.requirements.editing import RequirementEdit, ScenarioEdit
from core.v1.services.requirements.test_case_editing import TestCaseEdit
from model.api.v1.context import ClarificationAnswerItem
from model.api.v1.workspace import (
    WorkspaceMemberCreateRequest,
    WorkspaceMemberUpdateRequest,
)


class TextInputValidationTests(unittest.TestCase):
    def test_clarification_answer_limit_and_blank_answers(self):
        ClarificationAnswerItem(question_id=uuid4(), custom_answer="a" * 2000)
        for answer in ["a" * 2001, "   "]:
            with (
                self.subTest(answer_length=len(answer)),
                self.assertRaises(ValidationError),
            ):
                ClarificationAnswerItem(question_id=uuid4(), custom_answer=answer)

    def test_manual_edit_description_and_title_limits(self):
        for model, extra in [
            (PlanTaskEdit, {}),
            (RequirementEdit, {"priority": "must"}),
        ]:
            model(title="a" * 240, description="a" * 2000, **extra)
            for fields in [
                {"title": "a" * 241, "description": "Valid"},
                {"title": "Valid", "description": "a" * 2001},
                {"title": "  ", "description": "Valid"},
                {"title": "Valid", "description": "   "},
            ]:
                with (
                    self.subTest(model=model.__name__),
                    self.assertRaises(ValidationError),
                ):
                    model(**fields, **extra)

    def test_acceptance_scenario_answers_are_bounded(self):
        base = dict(
            scenario_id="REQ-001-SC-01", given="Given", when="When", then="Then"
        )
        for field in ["given", "when", "then"]:
            ScenarioEdit(**{**base, field: "a" * 2000})
            with self.assertRaises(ValidationError):
                ScenarioEdit(**{**base, field: "a" * 2001})

    def test_case_multiline_fields_have_aggregate_limits(self):
        base = dict(
            title="Test case",
            preconditions=[],
            steps=["Open page"],
            expected_result="Page opens",
        )
        TestCaseEdit(**{**base, "steps": ["a" * 999, "b" * 1000]})
        for field in ["preconditions", "steps"]:
            with self.assertRaises(ValidationError):
                TestCaseEdit(**{**base, field: ["a" * 1000, "b" * 1000]})
        for changes in [
            {"title": " "},
            {"steps": [" "]},
            {"expected_result": "a" * 2001},
        ]:
            with self.assertRaises(ValidationError):
                TestCaseEdit(**{**base, **changes})

    def test_member_creation_and_update_reject_invalid_inputs(self):
        base = dict(
            email="person@example.com",
            password="Valid password 42",
            role_key="reviewer",
        )
        for changes in [
            {"email": "invalid"},
            {"email": "person @example.com"},
            {"password": " " * 8},
            {"password": "short"},
            {"password": "a" * 129},
            {"role_key": "unknown"},
        ]:
            with (
                self.subTest(changes=list(changes)),
                self.assertRaises(ValidationError),
            ):
                WorkspaceMemberCreateRequest(**{**base, **changes})
        for patch in [{}, {"role_key": None}, {"status": None}, {"status": "unknown"}]:
            with self.assertRaises(ValidationError):
                WorkspaceMemberUpdateRequest(**patch)
        WorkspaceMemberUpdateRequest(role_key="project_owner", status="active")
