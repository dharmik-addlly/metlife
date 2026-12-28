"""Unverified permissions pause Context once and never become implicit grants."""

from unittest import TestCase
from uuid import UUID, uuid4

from sqlalchemy import select

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
    ContextPermission,
)
from core.v1.services.context.context_evidence import ContextEvidence
from core.v1.services.context.context_package_service import (
    ContextPackageService,
    ContextStatementError,
    PermissionClarificationRequired,
)
from core.v1.services.context.package_revision import saved_package
from core.v1.services.context.source_context_builder import SourceContext
from model.database.v1 import Approval, Execution, Message
from tests.agent_lifecycle_fixture import AgentLifecycleCase
from tests.agent_stream_fakes import parse_sse
from tests.agent_stream_results import _agent_result, _package_result
from utils.v1.enum import MessageKind, QuestionAnswerMode


def _grant(scope, reference="CONTEXT_EVIDENCE"):
    return ContextPackageStatementOutput(
        text="Permission",
        classification="supported",
        source_references=[str(reference)],
        permission=ContextPermission(role="Employee", action="update", scope=scope),
    )


class PermissionScopeRenderTests(TestCase):
    def test_only_unsupported_scope_is_clarified_or_deferred(self):
        source = AISource(
            uuid4(),
            "Roles",
            "source_document",
            "text/plain",
            "Role\tResponsibilities\nEmployee\tUpdate assigned tasks.",
        )
        sources = SourceContext(
            uuid4(), "test", (source.artifact_id,), (source,), (), (), None, ()
        )
        supported = _grant("assigned tasks", source.artifact_id)
        unsupported = _grant("all tasks", source.artifact_id)
        package = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading="Rules", statements=[supported, unsupported]
                )
            ]
        )
        result = _agent_result(package, "policy")
        render = ContextPackageService._render_markdown
        with self.assertRaises(ContextStatementError) as error:
            render(result, sources, ())
        self.assertEqual(set(error.exception.issues), {(0, 1)})

        with self.assertRaises(PermissionClarificationRequired) as gap:
            render(result, sources, (), permission_scope="clarify")
        (question,) = gap.exception.questions
        self.assertIn("Employee", question.question)
        self.assertIn("update", question.question)
        self.assertNotIn("all tasks", question.question)
        self.assertIn(str(source.artifact_id), question.source_references[0])

        unsupported.source_references = [str(uuid4())]
        for mode in ("clarify", "defer"):
            with self.subTest(mode=mode), self.assertRaises(ContextStatementError):
                render(result, sources, (), permission_scope=mode)
        unsupported.source_references = [str(source.artifact_id)]

        markdown = render(result, sources, (), permission_scope="defer")
        granted, deferred = saved_package(markdown).sections[0].statements
        self.assertEqual(granted, supported)
        self.assertIsNone(deferred.permission)
        self.assertEqual(deferred.classification, "open_item")
        self.assertEqual(deferred.source_references, unsupported.source_references)
        self.assertNotIn("all tasks", markdown)

    def test_a_clear_answer_supports_only_the_cited_scope(self):
        answer = Message(
            id=uuid4(), sequence_no=1, body="Employee can update assigned tasks."
        )
        record = ContextEvidence._answer_record(
            answer, "What permission does the 'Employee' role have to 'update'?"
        )
        accepted = _grant("assigned tasks", answer.id)
        broad = _grant("all tasks", answer.id)
        package = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading="Rules", statements=[accepted, broad]
                )
            ]
        )
        markdown = ContextPackageService._render_markdown(
            _agent_result(package, "policy"),
            SourceContext(uuid4(), "test", (), (), (), (), None, ()),
            (answer,),
            (record,),
            permission_scope="defer",
        )
        self.assertIn(accepted.text, markdown)
        self.assertNotIn(broad.text, markdown)


class PermissionScopeStreamTests(AgentLifecycleCase):
    async def _question(self, response):
        batch = self._event_data(response, "clarification_completed")[
            "question_batch_id"
        ]
        return (
            await self.session.scalars(
                select(Message).where(
                    Message.question_batch_id == UUID(str(batch)),
                    Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
                )
            )
        ).one()

    async def _answer(self, question, answer, **kwargs):
        return await self._stream(
            {
                "action": "submit_answers",
                "question_batch_id": str(question.question_batch_id),
                "answers": [{"question_id": str(question.id), "custom_answer": answer}],
                **kwargs,
            }
        )

    async def test_focused_question_preserves_the_draft_being_replaced(self):
        started = await self._stream({"action": "start_context"})
        original = await self._question(started)
        drafted = await self._answer(original, "India only.")
        previous = self._event_data(drafted, "context_package_completed")[
            "context_package_artifact_id"
        ]
        self.provider.results.append(_package_result("after clarification"))
        for package in self.provider.results:
            rules = next(s for s in package.output.sections if s.heading == "Rules")
            rules.statements = [_grant("all tasks")]
        paused = await self._answer(original, "Asia.", replaces_package_id=previous)
        self.assertIn("waiting_for_answers", paused.text)
        resumed = await self._answer(await self._question(paused), "Not sure")
        self.assertIn("waiting_for_approval", resumed.text)
        replacement = self._event_data(resumed, "context_package_completed")
        self.assertNotEqual(replacement["context_package_artifact_id"], previous)
        prior = await self.session.scalar(
            select(Approval).where(Approval.subject_id == UUID(str(previous)))
        )
        self.assertEqual(str(prior.superseded_by_id), replacement["approval_id"])

    async def test_unsupported_scope_asks_once_then_defers_an_unsure_answer(self):
        for package in self.provider.results[1:]:
            rules = next(s for s in package.output.sections if s.heading == "Rules")
            rules.statements.append(_grant("all tasks"))
        started = await self._stream({"action": "start_context"})
        paused = await self._answer(await self._question(started), "India only.")
        events = [name for name, _ in parse_sse(paused.text)]
        self.assertNotIn("context_package_completed", events)
        self.assertIn("clarification_completed", events)
        self.assertIn("waiting_for_answers", events)
        self.assertNotIn("waiting_for_approval", events)
        self.assertEqual(len(self.provider.requests), 2)

        question = await self._question(paused)
        self.assertEqual(question.question_topic, "Permission scope")
        self.assertTrue(question.is_required)
        self.assertEqual(question.question_answer_mode, QuestionAnswerMode.FREE_TEXT)
        execution = await self.session.get(
            Execution, question.generated_by_execution_id
        )
        self.assertEqual(execution.provider_key, "aiae-validation")
        self.assertEqual(
            (execution.input_token_count, execution.output_token_count), (0, 0)
        )
        blocked = await self.session.scalar(
            select(Execution).where(
                Execution.system_id == self.system.id,
                Execution.error_code == "execution_blocked",
            )
        )
        self.assertEqual(blocked.status, "blocked")
        self.assertIsNone(blocked.output_artifact_id)

        resumed = await self._answer(question, "Not sure")
        events = [name for name, _ in parse_sse(resumed.text)]
        self.assertNotIn("waiting_for_answers", events)
        self.assertIn("context_package_completed", events)
        self.assertIn("waiting_for_approval", events)
        markdown = next(
            value.decode()
            for value in self.storage.values.values()
            if b"# Context Package" in value
        )
        self.assertIn(
            "The scope for the 'Employee' role to 'update' is not confirmed.", markdown
        )
        self.assertNotIn("all tasks", markdown)
