"""Focused safety boundaries shared by Context generation workflows."""

import unittest
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.context.prompt_budget import require_message_budget
from core.v1.services.context.source_references import markdown_reference
from core.v1.services.lifecycle.execution_service import (
    ExecutionHandle,
    ExecutionService,
)
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactService,
)
from utils.v1.errors import ProviderUnavailableError


class ContextSafetyTests(unittest.TestCase):
    def test_source_selection_codec_preserves_none_empty_and_order(self) -> None:
        artifact_ids = [uuid4(), uuid4()]

        self.assertIsNone(
            ExecutionService.decode_source_selection(
                ExecutionService.encode_source_selection(None)
            )
        )
        self.assertEqual(
            ExecutionService.decode_source_selection(
                ExecutionService.encode_source_selection([])
            ),
            [],
        )
        self.assertEqual(
            ExecutionService.decode_source_selection(
                ExecutionService.encode_source_selection(artifact_ids)
            ),
            artifact_ids,
        )

    def test_rejects_messages_beyond_grounding_budget(self) -> None:
        with self.assertRaises(ProviderUnavailableError) as raised:
            require_message_budget(
                [AIMessage(role="user", text="four")],
                max_bytes=3,
            )

        self.assertEqual(raised.exception.error_code, "source_evidence_too_dense")

    def test_evidence_blockers_retain_their_safe_codes_and_next_action(self) -> None:
        for code in (
            "source_evidence_too_dense",
            "source_evidence_incomplete",
            "source_evidence_invalid_quote",
        ):
            with self.subTest(code=code):
                failure = ProviderUnavailableError(code)
                self.assertIn("retry", failure.message.lower())
                self.assertNotIn("temporarily unavailable", failure.message)
                self.assertEqual(ExecutionService.safe_error_code(code), code)
                self.assertEqual(
                    ProviderUnavailableError(
                        code, message="2 sources unavailable"
                    ).message,
                    "2 sources unavailable",
                )

    def test_escapes_untrusted_markdown_reference(self) -> None:
        rendered = markdown_reference("evidence](https://attacker.example)_*.txt")

        self.assertEqual(
            rendered,
            r"[evidence\]\(https://attacker.example\)\_\*.txt]",
        )
        self.assertNotIn("](https://", rendered)


class GeneratedArtifactSafetyTests(unittest.IsolatedAsyncioTestCase):
    async def test_staging_requires_complete_execution_context(self) -> None:
        with self.assertRaisesRegex(ValueError, "session and handle"):
            await GeneratedArtifactService.stage_markdown(
                object(),  # type: ignore[arg-type]
                "content",
                session=object(),  # type: ignore[arg-type]
            )

    async def test_uncertain_storage_write_remains_reconcilable(self) -> None:
        class FailingStorage:
            async def save(self, **kwargs):
                del kwargs
                raise RuntimeError("write outcome unknown")

        class RecordingSession:
            operation = None

            def add(self, operation):
                self.operation = operation

            async def commit(self):
                return None

            async def rollback(self):
                return None

        session = RecordingSession()
        handle = ExecutionHandle(id=uuid4(), system_id=uuid4(), input_hash="hash")

        with self.assertRaisesRegex(RuntimeError, "outcome unknown"):
            await GeneratedArtifactService.stage_markdown(
                FailingStorage(),  # type: ignore[arg-type]
                "content",
                session=session,  # type: ignore[arg-type]
                handle=handle,
            )

        self.assertIsNotNone(session.operation)
        self.assertEqual(session.operation.status, "uncertain")
        self.assertEqual(session.operation.reconciliation_state, "pending")
