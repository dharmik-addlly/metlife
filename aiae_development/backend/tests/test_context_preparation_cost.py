"""Guard evidence fidelity when removing repeated reads and condensation."""

import hashlib
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.schemas import ContextPackageOutput
from core.v1.services.context.clarification_service import ClarificationService
from core.v1.services.context.context_evidence import ContextEvidence
from core.v1.services.context.context_package_service import ContextPackageService
from core.v1.services.context.large_source_evidence import (
    EvidenceFact,
    EvidenceFacts,
    LargeSourceEvidence,
)
from model.database.v1 import Execution, Message
from tests import test_large_source_evidence as evidence_fixture
from tests.agent_stream_results import _agent_result
from utils.v1.enum import MessageKind, MessageSenderType
from utils.v1.errors import ConflictError, ProviderUnavailableError


class ContextPreparationTests(unittest.IsolatedAsyncioTestCase):
    async def test_exact_claim_does_not_force_a_second_lossy_compression(self):
        fixture = evidence_fixture.LargeSourceEvidenceTests()
        fixture.setUp()
        clauses = [
            f"Cabinet {n} must remain locked except when the assigned operator "
            "presents an active badge and records the access reason."
            for n in range(6)
        ]
        text = "\n".join(clauses * 2)
        context = replace(
            fixture.context,
            sources=(replace(fixture.context.sources[0], content=text),),
            object_identities=(
                replace(
                    fixture.context.object_identities[0],
                    checksum_sha256=hashlib.sha256(text.encode()).hexdigest(),
                ),
            ),
        )
        facts = [EvidenceFact(topic="Locks", claim=c, quote=c) for c in clauses]
        facts.append(
            EvidenceFact(
                topic="Exception",
                claim="An active badge is required.",
                quote=clauses[0],
            )
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(EvidenceFacts(facts=facts, complete=True), "facts")
        ]
        config = fixture.config.model_copy(
            update={"GEMINI_MAX_PREPARED_SOURCE_BYTES": 1250}
        )
        for purpose in ("clarification", "context_package"):
            prepared = await LargeSourceEvidence.prepare(
                context, provider, fixture.storage, config, purpose=purpose
            )
            source = prepared.sources[0]
            self.assertEqual(source.passages, tuple(clauses + [clauses[0]]))
            self.assertIn(facts[-1].claim, source.content)
            self.assertTrue(all(clause in source.content for clause in clauses))
            self.assertLessEqual(len(source.content.encode()), 1250)
        provider.generate.assert_awaited_once()

    async def test_bounded_history_and_required_answer_gates_keep_their_scope(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        Execution.__table__.create(engine)
        Message.__table__.create(engine)
        db = self.enterContext(Session(engine))
        session = AsyncMock()
        session.scalar.side_effect = db.scalar
        session.scalars.side_effect = db.scalars
        session.execute.side_effect = db.execute
        conv = SimpleNamespace(id=uuid4(), system_id=uuid4(), system_version_id=uuid4())
        execution = uuid4()
        db.add(
            Execution(
                id=execution,
                system_id=conv.system_id,
                system_version_id=conv.system_version_id,
                thread_id=str(conv.id),
                run_type="context_clarification",
                status="succeeded",
                checkpoint_id="ok",
            )
        )

        def add(number, kind, **kwargs):
            message = Message(
                id=uuid4(),
                conversation_id=conv.id,
                sender_type=MessageSenderType.USER,
                sequence_no=number,
                body="Evidence",
                message_kind=kind,
                **kwargs,
            )
            db.add(message)
            return message

        add(1, MessageKind.UNDERSTANDING)
        summary = add(2, MessageKind.UNDERSTANDING)
        add(3, MessageKind.COMMENT)
        question = add(
            4, MessageKind.CLARIFICATION_QUESTION, generated_by_execution_id=execution
        )
        optional = add(
            5,
            MessageKind.CLARIFICATION_QUESTION,
            generated_by_execution_id=execution,
            is_required=False,
        )
        add(6, MessageKind.UNDERSTANDING)
        add(7, MessageKind.COMMENT, reply_to_message_id=question.id)
        with patch.object(gemini_config, "GEMINI_HISTORY_MESSAGE_LIMIT", 2):
            history = await ClarificationService.load_condensed_history(
                session, conv.id, Message.sequence_no < 6
            )
        self.assertEqual(history, [summary, question, optional])
        session.scalar.assert_not_awaited()
        session.scalars.assert_awaited_once()
        with self.assertRaises(ConflictError):
            await ContextEvidence.load_current_clarification(session, conv)
        self.assertIsNone(
            await ContextEvidence.load_current_clarification(
                session, conv, required=False
            )
        )
        add(8, MessageKind.CLARIFICATION_ANSWER, reply_to_message_id=question.id)
        add(9, MessageKind.CLARIFICATION_ANSWER, reply_to_message_id=question.id)
        session.reset_mock()
        state = await ContextEvidence.load_current_clarification(session, conv)
        self.assertEqual(state.question_ids, (question.id, optional.id))
        session.scalar.assert_awaited_once()
        session.execute.assert_awaited_once()
        self.assertNotIn("messages.body", str(session.execute.await_args.args[0]))

    async def test_reviewed_draft_reuses_only_unchanged_validated_markdown(self):
        fixture = evidence_fixture.LargeSourceEvidenceTests()
        fixture.setUp()
        source = replace(fixture.context.sources[0], content="Preserve the history.")
        sources = replace(fixture.context, sources=(source,))
        draft = ContextPackageOutput(
            sections=[
                dict(
                    heading="Rules",
                    statements=[
                        dict(
                            text=source.content,
                            classification="supported",
                            source_references=[str(source.artifact_id)],
                        )
                    ],
                )
            ]
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(draft, "draft")
        with (
            patch.object(
                ContextPackageService,
                "_render_markdown",
                wraps=ContextPackageService._render_markdown,
            ) as render,
            patch(
                "core.v1.services.context.context_package_service.review_artifact"
            ) as review,
        ):
            _, markdown = await ContextPackageService._generate_markdown(
                provider, sources, sources, ()
            )
            review.assert_awaited_once()
            render.assert_called_once()
            self.assertIn(source.content, markdown)
            self.assertIn(str(source.artifact_id), markdown)

            def mutate(_provider, _request, output, **kwargs):
                output.sections[0].statements[0].source_references = []

            review.side_effect = mutate
            with self.assertRaises(ProviderUnavailableError):
                await ContextPackageService._generate_markdown(
                    provider, sources, sources, ()
                )
