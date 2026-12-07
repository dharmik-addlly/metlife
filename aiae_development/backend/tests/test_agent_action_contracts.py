import unittest
from uuid import uuid4

from pydantic import TypeAdapter, ValidationError

from model.api.v1.context import (
    AgentStreamRequest,
    BuildCodeAction,
    DecideContextPackageAction,
    DecideRequirementsAction,
    DecideTestCasesAction,
    RetryCurrentStepAction,
    ReviseContextPackageAction,
    ReviseRequirementsAction,
    ReviseTestCasesAction,
    StartContextAction,
    StartRequirementsAction,
    SubmitAnswersAction,
)
from model.api.v1.data_design import (
    DecideDataDesignAction,
    ReviseDataDesignAction,
    StartDataDesignAction,
)


class AgentActionContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.adapter = TypeAdapter(AgentStreamRequest)

    def test_understanding_actions_are_retired(self) -> None:
        for action in ("decide_understanding", "revise_understanding"):
            with (
                self.subTest(action=action),
                self.assertRaises(ValidationError) as failure,
            ):
                self.adapter.validate_python(
                    {
                        "action": action,
                        "conversation_id": uuid4(),
                        "artifact_id": uuid4(),
                        "decision": "approve",
                    }
                )
            self.assertEqual(failure.exception.errors()[0]["type"], "union_tag_invalid")

    def test_action_discriminator_builds_each_command(self) -> None:
        question_id = uuid4()
        package_id = uuid4()
        cases = (
            ({"action": "start_context"}, StartContextAction),
            ({"action": "start_requirements"}, StartRequirementsAction),
            ({"action": "start_data_design"}, StartDataDesignAction),
            ({"action": "build_code", "run_id": str(uuid4())}, BuildCodeAction),
            (
                {
                    "action": "submit_answers",
                    "conversation_id": str(uuid4()),
                    "question_batch_id": str(uuid4()),
                    "answers": [
                        {
                            "question_id": str(question_id),
                            "custom_answer": "Email",
                        }
                    ],
                },
                SubmitAnswersAction,
            ),
            (
                {
                    "action": "decide_context_package",
                    "conversation_id": str(uuid4()),
                    "package_artifact_id": str(package_id),
                    "decision": "approve",
                },
                DecideContextPackageAction,
            ),
            (
                {
                    "action": "revise_context_package",
                    "conversation_id": str(uuid4()),
                },
                ReviseContextPackageAction,
            ),
            (
                {
                    "action": "decide_requirements",
                    "conversation_id": str(uuid4()),
                    "artifact_id": str(uuid4()),
                    "decision": "approve",
                },
                DecideRequirementsAction,
            ),
            (
                {
                    "action": "decide_test_cases",
                    "conversation_id": str(uuid4()),
                    "artifact_id": str(uuid4()),
                    "decision": "approve",
                },
                DecideTestCasesAction,
            ),
            (
                {
                    "action": "revise_requirements",
                    "conversation_id": str(uuid4()),
                },
                ReviseRequirementsAction,
            ),
            (
                {
                    "action": "revise_test_cases",
                    "conversation_id": str(uuid4()),
                },
                ReviseTestCasesAction,
            ),
            (
                {
                    "action": "decide_data_design",
                    "conversation_id": str(uuid4()),
                    "step": "sources",
                    "artifact_id": str(uuid4()),
                    "decision": "approve",
                },
                DecideDataDesignAction,
            ),
            (
                {
                    "action": "revise_data_design",
                    "conversation_id": str(uuid4()),
                    "step": "mapping",
                },
                ReviseDataDesignAction,
            ),
            (
                {
                    "action": "retry_current_step",
                    "conversation_id": str(uuid4()),
                },
                RetryCurrentStepAction,
            ),
        )
        for payload, expected_type in cases:
            with self.subTest(action=payload["action"]):
                self.assertIsInstance(
                    self.adapter.validate_python(payload),
                    expected_type,
                )

    def test_unknown_and_cross_action_fields_are_rejected(self) -> None:
        invalid_payloads = (
            {"action": "unknown"},
            {"action": "start_context", "question_batch_id": str(uuid4())},
            {"action": "submit_answers", "artifact_ids": []},
            {
                "action": "decide_context_package",
                "package_artifact_id": str(uuid4()),
                "decision": "approve",
                "artifact_ids": [],
            },
            {"action": "retry_current_step", "node": "context_package_agent"},
            {
                "action": "build_code",
                "run_id": str(uuid4()),
                "conversation_id": str(uuid4()),
            },
        )
        for payload in invalid_payloads:
            with self.subTest(payload=payload), self.assertRaises(ValidationError):
                self.adapter.validate_python(payload)

    def test_request_changes_requires_a_comment(self) -> None:
        for action, artifact_field in (
            ("decide_context_package", "package_artifact_id"),
            ("decide_requirements", "artifact_id"),
            ("decide_test_cases", "artifact_id"),
            ("decide_data_design", "artifact_id"),
        ):
            with self.subTest(action=action), self.assertRaises(ValidationError):
                self.adapter.validate_python(
                    {
                        "action": action,
                        "conversation_id": str(uuid4()),
                        artifact_field: str(uuid4()),
                        "decision": "request_changes",
                        **(
                            {"step": "sources"}
                            if action == "decide_data_design"
                            else {}
                        ),
                    }
                )

    def test_chat_action_can_start_or_continue_one_conversation(self) -> None:
        started = self.adapter.validate_python(
            {
                "action": "chat",
                "message": "What information is still missing?",
            }
        )
        conversation_id = uuid4()
        continued = self.adapter.validate_python(
            {
                "action": "chat",
                "conversation_id": str(conversation_id),
                "message": "Use the uploaded BRD as well.",
            }
        )

        self.assertIsNone(started.conversation_id)
        self.assertEqual(started.message, "What information is still missing?")
        self.assertEqual(continued.conversation_id, conversation_id)

    def test_continuation_actions_require_a_conversation(self) -> None:
        for payload in (
            {
                "action": "submit_answers",
                "question_batch_id": str(uuid4()),
                "answers": [],
            },
            {
                "action": "decide_context_package",
                "package_artifact_id": str(uuid4()),
                "decision": "approve",
            },
            {"action": "revise_context_package"},
            {"action": "retry_current_step"},
        ):
            with (
                self.subTest(action=payload["action"]),
                self.assertRaises(ValidationError),
            ):
                self.adapter.validate_python(payload)

    def test_only_start_and_revision_accept_artifact_selection(self) -> None:
        artifact_id = uuid4()

        start = self.adapter.validate_python(
            {"action": "start_context", "artifact_ids": [str(artifact_id)]}
        )
        revision = self.adapter.validate_python(
            {
                "action": "revise_context_package",
                "conversation_id": str(uuid4()),
                "artifact_ids": [str(artifact_id)],
            }
        )

        self.assertEqual(start.artifact_ids, [artifact_id])
        self.assertEqual(revision.artifact_ids, [artifact_id])
