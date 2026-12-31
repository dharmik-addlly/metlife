"""Budget and revision checks for explicit open-question form requests."""

from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.context import context_chat_service as chat
from utils.v1.enum import ArtifactScanStatus, ArtifactStorageStatus
from utils.v1.errors import ConflictError, ProviderUnavailableError


class QuestionEvidenceTests(IsolatedAsyncioTestCase):
    async def test_target_gets_space_under_upload_pressure_with_no_extra_reads(self):
        kinds = (
            "context_package",
            "data_source_catalog",
            "data_flow_design",
            "test_case_baseline",
            "implementation_plan",
            "requirement_baseline",
        )
        selected = tuple((kind, uuid4()) for kind in kinds)
        kind, key = selected[-1]
        raw = ("details " * 4000 + "retention requires 6 years").encode()
        target = SimpleNamespace(
            id=key,
            kind=kind,
            artifact_revision=1,
            scan_status=ArtifactScanStatus.CLEAN,
            original_filename="BRD.md",
            file_extension=".md",
        )
        stored = SimpleNamespace(
            storage_status=ArtifactStorageStatus.AVAILABLE, size_bytes=len(raw)
        )
        for used in (145_000, 150_000):
            tail = " retention 規"
            upload = AISource(
                uuid4(),
                "Policies",
                "policy",
                "text/plain",
                "a" * (used - len(tail.encode())) + tail,
            )
            self.assertEqual(chat._chat_source_bytes(upload), used)
            query = "What are the business requirements for retention?"
            with (
                self.subTest(used=used),
                patch.object(
                    chat,
                    "latest_artifact_objects",
                    return_value={kind: (target, stored)},
                ) as lookup,
                patch.object(
                    chat.ArtifactEvidenceService, "read_verified", return_value=raw
                ) as read,
            ):
                saved, _ = await chat._lifecycle_sources(
                    AsyncMock(),
                    object(),
                    uuid4(),
                    uuid4(),
                    selected,
                    query=query,
                    budget=150_000,
                    uploads=(upload,),
                )
                sources = chat._fit_chat_sources((upload,), saved, query, 150_000)
            self.assertEqual(lookup.await_args.args[-1], {kind})
            read.assert_awaited_once()
            self.assertEqual(
                [s.artifact_id for s in sources], [upload.artifact_id, key]
            )
            self.assertIn("retention requires 6 years", sources[-1].content)
            self.assertLessEqual(sum(map(chat._chat_source_bytes, sources)), 150_000)
            if used == 145_000:
                self.assertIs(upload, sources[0])
            else:
                self.assertFalse(sources[0].cacheable)
                self.assertIn("BEGIN SOURCE DATA", sources[0].content)
                self.assertTrue(sources[0].content.endswith("END SOURCE DATA"))

    async def test_ineligible_target_cannot_displace_uploads_or_bypass_revision(self):
        key, kind = uuid4(), "architecture_design"
        uploads = (AISource(uuid4(), "Text", "policy", "text/plain", "x" * 6000),)
        stored = SimpleNamespace(
            storage_status=ArtifactStorageStatus.AVAILABLE, size_bytes=4000
        )
        for actual, scan in ((uuid4(), ArtifactScanStatus.CLEAN), (key, "blocked")):
            record = SimpleNamespace(id=actual, scan_status=scan)
            with (
                patch.object(
                    chat,
                    "latest_artifact_objects",
                    return_value={kind: (record, stored)},
                ),
                patch.object(chat.ArtifactEvidenceService, "read_verified") as read,
            ):
                saved, _ = await chat._lifecycle_sources(
                    AsyncMock(),
                    object(),
                    uuid4(),
                    uuid4(),
                    ((kind, key),),
                    query="Architecture",
                    budget=6000,
                    uploads=uploads,
                )
            read.assert_not_awaited()
            self.assertEqual(saved, ())
            self.assertIs(
                chat._fit_chat_sources(uploads, saved, "Architecture", 6000)[0],
                uploads[0],
            )

    def test_bound_revision_takes_priority_and_binary_is_never_truncated(self):
        a, b = uuid4(), uuid4()
        selected = (("implementation_plan", a), ("data_flow_design", b))
        self.assertEqual(chat._priority_artifact(selected, "Data flow", a, None), a)
        self.assertEqual(chat._priority_artifact(selected, str(b), None, None), b)
        self.assertEqual(
            chat._priority_artifact(selected, "Status?", None, "data_flow_design"), b
        )
        self.assertIsNone(
            chat._priority_artifact(selected, str(uuid4()), uuid4(), None)
        )
        doc = AISource(uuid4(), "Manual", "policy", "application/pdf", b"x" * 5000)
        saved = AISource(a, "Plan", "saved_implementation_plan", "text/plain", "Plan")
        with self.assertRaises(ProviderUnavailableError):
            chat._fit_chat_sources((doc,), (saved,), "Plan", 5000)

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

    async def test_context_suggestion_matches_question_without_source_labels(self):
        key = uuid4()
        question = "Should task creation allow a nullable deadline?"
        raw = (
            f"- **Open item:** {question} [source 3] "
            f"[Conversation answer | {uuid4()}] [source 1] [source 2]\n"
        ).encode()
        artifact = SimpleNamespace(
            id=key, artifact_revision=2, scan_status=ArtifactScanStatus.CLEAN
        )
        stored = SimpleNamespace(storage_status=ArtifactStorageStatus.AVAILABLE)
        args = AsyncMock(), object(), uuid4(), uuid4(), "context_package", key
        reply = (
            f"Question 1 · Context review version 2\n{question}"
            "\n\nResponse:\nSuggest one answer to this question."
        )
        with (
            patch.object(
                chat, "latest_artifact_object", return_value=(artifact, stored)
            ),
            patch.object(
                chat.ArtifactEvidenceService, "read_verified", return_value=raw
            ),
        ):
            evidence = await chat._verified_review_evidence(*args, [reply], "suggest")
            self.assertEqual(evidence.queries, (question,))
            for changed in (
                reply.replace("version 2", "version 1"),
                reply.replace("nullable", "mandatory"),
            ):
                with self.assertRaises(ConflictError):
                    await chat._verified_review_evidence(*args, [changed], "suggest")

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
            patch.object(chat, "latest_artifact_objects", return_value=snapshots),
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

    async def test_parallel_lifecycle_reads_keep_order_and_filter_stale_revisions(self):
        import asyncio

        rows = {}
        for n in range(7):
            key = f"kind{n}"
            rows[key] = (
                SimpleNamespace(
                    id=uuid4(),
                    kind=key,
                    artifact_revision=1,
                    scan_status=ArtifactScanStatus.CLEAN,
                    original_filename=key,
                    file_extension=".md",
                ),
                SimpleNamespace(
                    storage_status=ArtifactStorageStatus.AVAILABLE,
                    size_bytes=5,
                    raw=key.encode(),
                ),
            )
        selected = [(key, row[0].id) for key, row in rows.items()]
        selected[-1] = ("kind6", uuid4())
        active = peak = 0
        session = AsyncMock()

        async def read(_, stored):
            nonlocal active, peak
            session.commit.assert_awaited_once()
            active += 1
            peak = max(active, peak)
            try:
                await asyncio.sleep(0.01 if stored.raw == b"kind0" else 0)
                return stored.raw
            finally:
                active -= 1

        with (
            patch.object(chat, "latest_artifact_objects", return_value=rows) as batch,
            patch.object(
                chat.ArtifactEvidenceService, "read_verified", side_effect=read
            ) as fetch,
        ):
            sources, _ = await chat._lifecycle_sources(
                session,
                object(),
                uuid4(),
                uuid4(),
                tuple(selected),
                query="report",
                budget=30000,
            )
        self.assertEqual(
            [r.content for r in sources], [row[0] for row in selected[:-1]]
        )
        self.assertEqual((peak, fetch.await_count), (4, 6))
        batch.assert_awaited_once()
