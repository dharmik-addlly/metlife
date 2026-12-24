"""Budget and revision checks for explicit open-question form requests."""

from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.context import context_chat_service as chat
from utils.v1.enum import ArtifactScanStatus, ArtifactStorageStatus
from utils.v1.errors import ConflictError


class QuestionEvidenceTests(IsolatedAsyncioTestCase):
    def test_batch_keeps_late_evidence_for_both_questions_and_original_ids(self):
        evidence = chat._ReviewEvidence(uuid4(), b"", ("archival limit", "expiry date"))
        raw = (
            "Header "
            + "padding " * 4000
            + "archival limit 9 months "
            + "other " * 5000
            + "expiry date 25 May"
        )
        source = AISource(uuid4(), "Policy", "policy", "text/plain", raw)
        focused = evidence.focus(source)
        self.assertLessEqual(len(focused.content.encode()), 24_000)
        self.assertIn("archival limit 9 months", focused.content)
        self.assertIn("expiry date 25 May", focused.content)
        self.assertEqual(focused.artifact_id, source.artifact_id)
        self.assertFalse(focused.cacheable)
        binary = AISource(uuid4(), "Manual", "policy", "application/pdf", b"pdf")
        self.assertIs(evidence.focus(binary), binary)
        small = AISource(uuid4(), "Rules", "policy", "text/plain", "Read this")
        self.assertIs(evidence.focus(small), small)

    async def test_verified_revision_read_once_and_related_evidence_retained(self):
        kind = "entity_relationship_design"
        primary, related = uuid4(), uuid4()
        data = b'{"unresolved_questions":["When does consent expire?"]}'
        mapping = b"padding " * 4000 + b"consent expire after 3 days"
        session = AsyncMock()

        def snapshot(key, name, raw):
            return (
                SimpleNamespace(
                    id=key,
                    kind=name,
                    artifact_revision=1,
                    scan_status=ArtifactScanStatus.CLEAN,
                    original_filename=name,
                    file_extension=".json",
                ),
                SimpleNamespace(
                    storage_status=ArtifactStorageStatus.AVAILABLE,
                    size_bytes=len(raw),
                    raw=raw,
                ),
            )

        snapshots = {
            kind: snapshot(primary, kind, data),
            "data_mapping_feasibility": snapshot(
                related, "data_mapping_feasibility", mapping
            ),
        }
        args = session, object(), uuid4(), uuid4()
        reply = (
            "Question 1 · ER diagram version 1\nWhen does consent expire?"
            "\n\nResponse:\nSuggest one answer."
        )
        with (
            patch.object(
                chat,
                "latest_artifact_object",
                side_effect=lambda *args: snapshots[args[-1]],
            ),
            patch.object(
                chat.ArtifactEvidenceService,
                "read_verified",
                side_effect=lambda _, stored: stored.raw,
            ) as read,
        ):
            with self.assertRaises(ConflictError):
                await chat._verified_review_evidence(
                    *args, kind, uuid4(), [reply], "suggest"
                )
            evidence = await chat._verified_review_evidence(
                *args, kind, primary, [reply], "suggest"
            )
            self.assertEqual(evidence.queries, ("When does consent expire?",))
            sources, _ = await chat._lifecycle_sources(
                *args,
                ((kind, primary), ("data_mapping_feasibility", related)),
                query=reply,
                budget=100_000,
                review_evidence=evidence,
            )
        self.assertEqual(read.await_count, 2)
        self.assertEqual(sources[0].content, data.decode())
        self.assertIn("consent expire after 3 days", sources[1].content)
        self.assertLessEqual(len(sources[1].content.encode()), 6000)
