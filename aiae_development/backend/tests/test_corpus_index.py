"""Exercise the section pilot through normal source preparation with controlled PDFs."""

import asyncio
import hashlib
import tempfile
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from pypdf import PdfReader, PdfWriter

from config.v1.metiq_config import GeminiConfig
from core.v1.services.context.context_records import (
    bind_extraction_contract,
    reuse_complete_documents,
    save_clarification_record,
)
from core.v1.services.context.corpus_index import (
    _projection,
    extraction_contract,
    read_section,
    source_sections,
)
from core.v1.services.context.corpus_sections import (
    limiting_locations,
    pdf_page_offsets,
    read_receipt,
    requested_page,
    sections,
    snapshot_key,
    write_receipt,
)
from core.v1.services.context.large_source_evidence import (
    EvidenceFact,
    LargeSourceEvidence,
)
from core.v1.services.context.source_context_builder import (
    SourceContextBuilder,
    SourceUse,
)
from core.v1.services.context.source_extractors import label_untrusted_text
from scripts.benchmark_corpus_requests import Disk, Oracle, create, inspect, measure
from scripts.corpus_capacity_fixtures import fixture_pdf
from utils.v1.errors import ConflictError, ProviderUnavailableError


class CorpusIndexTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.folder = self.enterContext(tempfile.TemporaryDirectory())
        self.storage = Disk(self.folder)
        self.ctx, self.images, _ = await create(self.storage, 3, 8, "searchable")
        self.config = GeminiConfig(
            GEMINI_SECTION_CORPUS_INDEX=True,
            GEMINI_EVIDENCE_CHUNK_BYTES=8000,
            GEMINI_MAX_PREPARED_SOURCE_BYTES=18000,
        )

    async def prepare(self, ctx, *, model=None, config=None, replacements=None):
        provider = model or Oracle(self.images)
        prepared = await LargeSourceEvidence.prepare(
            ctx,
            provider,
            self.storage,
            config or self.config,
            replacements=replacements,
        )
        return prepared, provider

    async def manifest(self, ctx):
        key = snapshot_key(
            ctx.system_version_id, ctx.state_hash, extraction_contract(self.config)
        )
        return await read_receipt(self.storage, key, 2_000_000)

    async def test_overlapping_requests_extract_each_section_once(self):
        # Force both consumers to reach the same cold cache before extraction.
        original = self.storage.stream

        async def stream(key):
            await asyncio.sleep(0)
            async for chunk in original(key):
                yield chunk

        with patch.object(self.storage, "stream", stream):
            (left, a), (right, b) = await asyncio.gather(
                self.prepare(self.ctx), self.prepare(self.ctx)
            )
        self.assertEqual(left.sources, right.sources)
        files = list(Path(self.folder).glob("evidence/corpus/*/groups/*/*.json"))
        self.assertGreater(len(files), 0)
        self.assertEqual(a.calls["map"] + b.calls["map"], len(files))

    async def test_benchmark_after_edit_verifies_warm_snapshot_against_that_edit(self):
        with patch("builtins.print"):
            rows = await measure(
                self.storage, 10, 8, "searchable", "section", ["cold", "local", "warm"]
            )
        self.assertEqual([r["status"] for r in rows], ["complete"] * 3)
        self.assertFalse(rows[-1]["generation_requests"])
        self.assertEqual(rows[-1]["changed_dependency_bindings"], 1)

    async def test_benchmark_rejects_stale_selection_even_if_all_text_matches(self):
        prepared, _ = await self.prepare(self.ctx)
        first, *others = prepared.sources
        for stale in (
            replace(prepared, system_version_id=uuid4()),
            replace(prepared, state_hash="superseded"),
            replace(prepared, selected_artifact_ids=()),
            replace(prepared, sources=(replace(first, artifact_id=uuid4()), *others)),
        ):
            self.assertGreater(inspect(self.ctx, stale, 3, "")["missing_assertions"], 0)

    async def test_original_sections_roundtrip_only_for_the_current_selection(
        self,
    ):
        prepared, model = await self.prepare(self.ctx)
        self.assertEqual(inspect(self.ctx, prepared, 3, "")["missing_assertions"], 0)
        self.assertTrue(model.calls["map"])
        for item in self.ctx.object_identities:
            rows = await source_sections(
                self.storage, self.ctx, self.config, item.artifact_id
            )
            self.assertEqual(rows["pages"], 8)
            slices = [
                await read_section(
                    self.storage, self.ctx, self.config, item.artifact_id, i
                )
                for i in range(len(rows["sections"]))
            ]
            text = "".join(slices)
            self.assertEqual(
                hashlib.sha256(text.encode()).hexdigest(), rows["text_sha256"]
            )
            for sec in rows["sections"]:
                receipt = await read_receipt(self.storage, sec["receipt"], 500_000)
                for anchor in sec["fact_spans"]:
                    quote = receipt["facts"][anchor["fact"]]["quote"]
                    self.assertTrue(
                        all(text[lo:hi] == quote for lo, hi in anchor["locations"])
                    )
        aid = self.ctx.sources[0].artifact_id
        for inaccessible in (
            replace(self.ctx, sources=()),
            replace(self.ctx, system_version_id=uuid4()),
            replace(self.ctx, state_hash="outdated"),
        ):
            self.assertIsNone(
                await source_sections(self.storage, inaccessible, self.config, aid)
            )

    async def test_late_failure_cannot_mark_a_completed_snapshot_pending(self):
        save = self.storage.save

        async def delayed(**kwargs):
            if kwargs["object_key"].endswith(".progress"):
                await self.prepare(self.ctx)
            return await save(**kwargs)

        with (
            patch.object(self.storage, "save", delayed),
            self.assertRaises(ProviderUnavailableError),
        ):
            await self.prepare(self.ctx, model=Oracle({}, stop=3))
        self.assertEqual((await self.manifest(self.ctx))["status"], "complete")
        self.assertFalse(list(Path(self.folder).rglob("*.progress")))

    async def test_failed_diagnostic_write_preserves_original_error(self):
        save = self.storage.save

        async def unavailable(**kwargs):
            if kwargs["object_key"].endswith(".progress"):
                raise OSError("disk full")
            return await save(**kwargs)

        with (
            patch.object(self.storage, "save", unavailable),
            self.assertLogs("core.v1.services.context.corpus_index", level="WARNING"),
            self.assertRaises(ProviderUnavailableError) as raised,
        ):
            await self.prepare(self.ctx, model=Oracle({}, stop=3))
        self.assertEqual(raised.exception.error_code, "provider_timeout")

    async def test_recovery_replacement_and_changed_shared_rule_bindings(self):
        with self.assertRaises(ProviderUnavailableError):
            await self.prepare(self.ctx, model=Oracle({}, stop=3))
        key = snapshot_key(
            self.ctx.system_version_id,
            self.ctx.state_hash,
            extraction_contract(self.config),
        )
        interrupted = await read_receipt(self.storage, key + ".progress", 2_000_000)
        pending = interrupted["documents"][0]
        self.assertEqual(pending["status"], "pending")
        self.assertIn(2, pending["pending_groups"])
        self.assertGreater(pending["groups_completed"], 0)
        _, fresh = await self.prepare(self.ctx)
        baseline = await self.manifest(self.ctx)
        self.assertLess(
            fresh.calls["map"], sum(r["groups"] for r in baseline["documents"])
        )
        self.assertFalse((Path(self.folder) / (key + ".progress")).exists())
        _, warm = await self.prepare(self.ctx)
        self.assertFalse(warm.calls)
        ctx, _, links = await create(self.storage, 3, 8, "searchable", "shared")
        prepared, recheck = await self.prepare(ctx, replacements=links)
        changed = await self.manifest(ctx)
        self.assertEqual(inspect(ctx, prepared, 3, "shared")["missing_assertions"], 0)
        self.assertTrue(recheck.calls["map"])
        # Parallel indexing persists sibling document receipts before failure, so
        # recovery may map as few groups as a single-paragraph edit (1 call).
        self.assertLessEqual(recheck.calls["map"], fresh.calls["map"])
        self.assertTrue(
            all(
                b["dependency_sha256"] != c["dependency_sha256"]
                for b, c in zip(
                    baseline["documents"], changed["documents"], strict=True
                )
            )
        )
        unaffected_before = baseline["documents"][2]["section_review_inputs"]
        unaffected_after = changed["documents"][2]["section_review_inputs"]
        pairs = list(zip(unaffected_before, unaffected_after, strict=True))
        self.assertTrue(any(left != right for left, right in pairs))
        self.assertTrue(any(left == right for left, right in pairs))
        row = changed["documents"][0]
        self.assertGreater(row["groups_reused"], 0)
        doc = await source_sections(
            self.storage, ctx, self.config, ctx.sources[0].artifact_id
        )
        broken = Path(self.folder) / doc["sections"][0]["receipt"]
        broken.write_bytes(b"bad receipt")
        _, repaired = await self.prepare(ctx, replacements=links)
        self.assertEqual(repaired.calls["map"], 1)

    async def test_literal_page_request_uses_verified_current_passage(self):
        ctx, _, _ = await create(self.storage, 1, 8, "searchable")
        cfg = self.config.model_copy(update={"GEMINI_MAX_PREPARED_SOURCE_BYTES": 4500})
        _, initial = await self.prepare(ctx, config=cfg)
        self.assertTrue(initial.calls)
        provider = Oracle({})
        focused = await LargeSourceEvidence.prepare(
            ctx,
            provider,
            self.storage,
            cfg,
            purpose="context_chat",
            focus="Quote page 8.",
        )
        self.assertFalse(provider.calls)
        self.assertIn("Exclude archived", focused.sources[0].content)
        self.assertNotIn("Use POL-001", focused.sources[0].content)
        self.assertEqual(len(focused.sources[0].passages), 1)
        self.assertIn("Page 8", focused.sources[0].passages[0])
        self.assertIsNone(requested_page("Does page 8 override the approval policy?"))
        self.assertIsNone(requested_page("Show page 7 and page 8"))
        self.assertEqual(pdf_page_offsets("Page 1\ntext\nPage 1\nbody"), [])

    async def test_dense_projection_retains_complete_verified_inventory(self):
        config = self.config.model_copy(
            update={"GEMINI_MAX_PREPARED_SOURCE_BYTES": 300}
        )
        with self.assertRaises(ProviderUnavailableError) as err:
            await self.prepare(self.ctx, config=config)
        self.assertEqual(err.exception.error_code, "source_evidence_too_dense")
        state = await self.manifest(self.ctx)
        self.assertEqual(state["status"], "complete")
        self.assertEqual(sum(d["pages"] for d in state["documents"]), 24)
        _, resumed = await self.prepare(self.ctx)
        self.assertFalse(resumed.calls)

    def test_large_decision_table_is_never_cut_at_a_row(self):
        text = "Section 1\nDecision | Outcome\n" + "approved | permit\n" * 500
        with self.assertRaises(ProviderUnavailableError):
            sections(text, 4096)

    def test_omitted_untagged_last_page_exception_survives_the_projection(self):
        positive = "The register permits read access."
        negative = "Except sealed records, which require reviewer approval."
        text = "Page 1\n" + positive + "\nPage 2\n" + negative + "\n" + negative
        limits = list(limiting_locations(text))
        fact = EvidenceFact(topic="Access", claim=positive, quote=positive)
        selected = _projection(
            replace(self.ctx.sources[0], content=text), [fact], limits
        )
        self.assertIn(negative, selected.content)
        self.assertIn(negative, selected.passages)
        ordinary = "The clerk records a disposition at closing time."
        replaced = replace(self.ctx.sources[0], content=text + "\n" + ordinary)
        selected = _projection(replaced, [fact], limits)
        self.assertIn(ordinary, selected.passages)
        self.assertIn(ordinary, selected.content)
        self.assertEqual([text[a:b] for a, b in limits], [negative, negative])

    async def test_oversized_checkpoint_is_not_published_as_complete(self):
        with self.assertRaises(ProviderUnavailableError):
            await write_receipt(
                self.storage, "evidence/too-large", {"value": "x" * 200}, 64
            )
        self.assertFalse((Path(self.folder) / "evidence/too-large").exists())

    async def test_unavailable_sources_are_pending_even_when_remaining_text_fits(self):
        missing = uuid4()
        ctx = replace(
            self.ctx,
            sources=self.ctx.sources[:1],
            selected_artifact_ids=(self.ctx.sources[0].artifact_id, missing),
            sources_skipped=(
                SourceUse(missing, "pending.pdf", "Awaiting source scan"),
            ),
        )
        with self.assertRaises(ProviderUnavailableError) as fail:
            await self.prepare(
                ctx,
                config=self.config.model_copy(
                    update={"GEMINI_MAX_PREPARED_SOURCE_BYTES": 100_000}
                ),
            )
        self.assertEqual(fail.exception.error_code, "source_evidence_incomplete")
        state = await self.manifest(ctx)
        self.assertEqual(state["status"], "incomplete")
        self.assertEqual(state["unavailable"][str(missing)], "Awaiting source scan")
        self.assertEqual(state["documents"][0]["pages"], 8)
        self.assertIsNone(
            await source_sections(
                self.storage, ctx, self.config, ctx.sources[0].artifact_id
            )
        )

    async def test_changed_authority_snapshot_cannot_publish(self):
        with (
            patch.object(
                SourceContextBuilder,
                "verify_snapshot",
                side_effect=ConflictError("Changed"),
            ) as verify,
            self.assertRaises(ConflictError),
        ):
            await LargeSourceEvidence.prepare(
                self.ctx, Oracle({}), self.storage, self.config, session=AsyncMock()
            )
        verify.assert_awaited_once()
        self.assertIsNone(await self.manifest(self.ctx))
        _, recovered = await self.prepare(self.ctx)
        self.assertFalse(recovered.calls)

    async def test_native_pdf_parser_preserves_unread_pages_for_ocr(self):
        searchable, _ = fixture_pdf(1, 8, False)
        scanned, images = fixture_pdf(1, 8, True)
        writer = PdfWriter()
        writer.add_page(PdfReader(BytesIO(searchable)).pages[0])
        writer.add_page(PdfReader(BytesIO(scanned)).pages[-1])
        stream = BytesIO()
        writer.write(stream)
        payload = stream.getvalue()
        ident = self.ctx.object_identities[0]
        config = self.config.model_copy(
            update={"GEMINI_MAX_PREPARED_SOURCE_BYTES": 300}
        )
        parsed = await SourceContextBuilder._extract_version(
            self.storage,
            "hybrid.pdf",
            payload,
            ident.artifact_id,
            ident.object_id,
            hashlib.sha256(payload).hexdigest(),
            ".pdf",
            config,
        )
        self.assertEqual(parsed, payload)
        provider = Oracle(images)
        result = await LargeSourceEvidence.as_text(
            replace(self.ctx.sources[0], content=parsed),
            hashlib.sha256(payload).hexdigest(),
            provider,
            self.storage,
            config,
        )
        self.assertEqual(provider.calls["ocr"], 1)
        self.assertIn("Page 1", result.content)
        self.assertIn("Page 2", result.content)
        self.assertIn("Exclude archived requests", result.content)

    async def test_clarification_text_and_in_memory_documents_require_same_ocr_contract(
        self,
    ):
        from core.v1.services.context.large_source_evidence import PreparedDocuments

        helper = Path(self.folder) / "reader"
        helper.write_bytes(b"reader one")
        config = self.config.model_copy(
            update={"GEMINI_LOCAL_OCR": True, "GEMINI_LOCAL_OCR_HELPER": helper}
        )
        one = replace(
            self.ctx,
            sources=self.ctx.sources[:1],
            object_identities=self.ctx.object_identities[:1],
            selected_artifact_ids=self.ctx.selected_artifact_ids[:1],
        )
        old = bind_extraction_contract(one, config)
        full = replace(
            old,
            sources=(
                replace(
                    old.sources[0],
                    content=label_untrusted_text("Page 1\nPrior transcription"),
                ),
            ),
        )
        await save_clarification_record(self.storage, full, [])
        self.assertIsNotNone(await reuse_complete_documents(self.storage, old, 18000))
        helper.write_bytes(b"reader two")
        current = bind_extraction_contract(one, config)
        self.assertNotEqual(old.extraction_contract, current.extraction_contract)
        self.assertIsNone(await reuse_complete_documents(self.storage, current, 18000))
        result = await LargeSourceEvidence.prepare(
            current,
            Oracle({}),
            self.storage,
            config,
            documents=PreparedDocuments(old, full, 18000),
        )
        self.assertNotIn("Prior transcription", result.sources[0].content)
