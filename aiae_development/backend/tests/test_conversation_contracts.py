import unittest
from uuid import uuid4

from pydantic import ValidationError

from model.api.v1.context import (
    ChatAction,
    ClarificationAnswerItem,
    ClarificationAnswersRequest,
    ClarificationGenerateRequest,
    ClarificationQuestionResponse,
    ContextPackageDecisionRequest,
    ContextPackageGenerateRequest,
    ContextResponseGenerateRequest,
)
from model.api.v1.conversation import (
    ConversationCreateRequest,
    ConversationStatusUpdateRequest,
    MessageCreateRequest,
)
from utils.v1.enum import (
    ApprovalStatus,
    ContextDecision,
    ConversationStatus,
    MessageKind,
    MessageSenderType,
    QuestionAnswerMode,
)


class ConversationContractTests(unittest.TestCase):
    def test_context_enums_have_exact_values(self) -> None:
        self.assertEqual(
            [status.value for status in ConversationStatus],
            ["open", "resolved"],
        )
        self.assertEqual(
            [sender_type.value for sender_type in MessageSenderType],
            ["user", "agent", "system"],
        )
        self.assertEqual(
            [kind.value for kind in MessageKind],
            [
                "comment",
                "clarification_question",
                "clarification_answer",
                "agent_response",
                "understanding",
            ],
        )
        self.assertEqual(
            [mode.value for mode in QuestionAnswerMode],
            ["single_choice", "multiple_choice", "free_text"],
        )
        self.assertEqual(
            [status.value for status in ApprovalStatus],
            [
                "pending",
                "approved",
                "changes_requested",
                "rejected",
                "invalidated",
            ],
        )
        self.assertEqual(
            [decision.value for decision in ContextDecision],
            ["approve", "request_changes"],
        )

    def test_context_contracts_forbid_unknown_fields(self) -> None:
        request_factories = (
            lambda: ConversationCreateRequest(stage_key="context", unexpected=True),
            lambda: ConversationStatusUpdateRequest(
                status="resolved",
                resolution_summary="Ready",
                unexpected=True,
            ),
            lambda: MessageCreateRequest(body="Hello", unexpected=True),
            lambda: ContextResponseGenerateRequest(unexpected=True),
            lambda: ClarificationGenerateRequest(unexpected=True),
            lambda: ClarificationAnswersRequest(
                question_batch_id=uuid4(),
                answers=[],
                unexpected=True,
            ),
            lambda: ContextPackageGenerateRequest(unexpected=True),
            lambda: ContextPackageDecisionRequest(
                package_artifact_id=uuid4(),
                decision="approve",
                unexpected=True,
            ),
        )

        for factory in request_factories:
            with self.subTest(factory=factory), self.assertRaises(ValidationError):
                factory()

    def test_chat_and_saved_messages_have_no_character_cap(self) -> None:
        text = "x" * 10_001
        for model, field in ((ChatAction, "message"), (MessageCreateRequest, "body")):
            self.assertNotIn(
                "maxLength", model.model_json_schema()["properties"][field]
            )
        command = ChatAction(action="chat", message=text)
        self.assertEqual(MessageCreateRequest(body=command.message).body, text)

    def test_answer_contract_enforces_length_and_choice_limits(self) -> None:
        with self.assertRaises(ValidationError):
            ClarificationAnswerItem(
                question_id=uuid4(),
                custom_answer="x" * 10_001,
            )
        with self.assertRaises(ValidationError):
            ClarificationAnswerItem(
                question_id=uuid4(),
                selected_answers=[str(index) for index in range(8)],
            )
        with self.assertRaises(ValidationError):
            ClarificationQuestionResponse(
                id=uuid4(),
                question="Which channels?",
                topic="channels",
                reason="Contact rules depend on the channel.",
                answer_mode="multiple_choice",
                source_references=[],
                suggested_answers=[str(index) for index in range(8)],
                is_required=True,
            )

    def test_answer_contract_requires_exactly_one_mechanism(self) -> None:
        for condition in ("", "x" * 2001):
            with self.assertRaises(ValidationError):
                ClarificationAnswerItem(
                    question_id=uuid4(),
                    selected_answers=["A"],
                    selection_condition=condition,
                )
        with self.assertRaises(ValidationError):
            ClarificationAnswerItem(
                question_id=uuid4(), custom_answer="A", selection_condition="Scoped"
            )
        with self.assertRaises(ValidationError):
            ClarificationAnswerItem(question_id=uuid4())
        with self.assertRaises(ValidationError):
            ClarificationAnswerItem(
                question_id=uuid4(),
                selected_answers=["Email"],
                not_sure=True,
            )

        answer = ClarificationAnswerItem(
            question_id=uuid4(),
            artifact_ids=[uuid4()],
        )
        self.assertEqual(len(answer.artifact_ids), 1)

    def test_request_changes_requires_comment(self) -> None:
        with self.assertRaises(ValidationError):
            ContextPackageDecisionRequest(
                package_artifact_id=uuid4(),
                decision=ContextDecision.REQUEST_CHANGES,
            )
        with self.assertRaises(ValidationError):
            ContextPackageDecisionRequest(
                package_artifact_id=uuid4(),
                decision=ContextDecision.REQUEST_CHANGES,
                comment="   ",
            )

        approved = ContextPackageDecisionRequest(
            package_artifact_id=uuid4(),
            decision=ContextDecision.APPROVE,
        )
        requested_changes = ContextPackageDecisionRequest(
            package_artifact_id=uuid4(),
            decision=ContextDecision.REQUEST_CHANGES,
            comment="Please resolve the field ownership gap.",
        )

        self.assertIsNone(approved.comment)
        self.assertEqual(
            requested_changes.comment,
            "Please resolve the field ownership gap.",
        )


if __name__ == "__main__":
    unittest.main()
