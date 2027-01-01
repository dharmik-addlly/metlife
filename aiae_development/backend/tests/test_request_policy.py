"""Check request accounting, scope isolation, no-progress recovery and OCR routing."""

import asyncio
import hashlib
import json
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx

from config.v1.agent_run_config import AgentRunConfig, agent_run_config
from config.v1.metiq_config import GeminiConfig, gemini_config
from core.v1.integrations.gemini.provider import _observe_send
from core.v1.integrations.gemini.schema_compatibility import compact_schema
from core.v1.services.agents.runtime.budget import (
    input_allowance,
    payload_components,
    request_payload_bytes,
)
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIRequest,
    AIResult,
    AISource,
    FirstFrameRetry,
    combine_results,
    reported_total,
    request_digest,
    request_metrics,
    versioned_evidence_request,
)
from core.v1.services.agents.runtime.evidence_scope import (
    bind_evidence_selection,
    source_context_selection,
)
from core.v1.services.agents.runtime.model_work import preparation_scope
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    ReviewCoveragePatch,
)
from core.v1.services.agents.runtime.request_policy import request_profile
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.context.local_ocr import _prose, simple_page
from core.v1.services.context.pdf_evidence import OcrPageOutput, _ocr_page
from core.v1.services.lifecycle.evidence_index import index_source
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
)
from tests.agent_stream_fakes import MemoryArtifactStorage
from utils.v1.errors import ProviderUnavailableError


class RequestPolicyTests(unittest.IsolatedAsyncioTestCase):
    def test_missing_cache_usage_is_never_zeroed_by_aggregation(self):
        self.assertIsNone(reported_total([7, None]))
        self.assertEqual(reported_total([7, 0]), 7)
        merged = combine_results(
            [self.result, replace(self.result, input_token_count=None)],
            self.result.output,
            0.0,
        )
        self.assertIsNone(merged.input_token_count)
        self.assertIsNone(merged.cached_input_token_count)
        self.assertEqual(merged.output_token_count, 2 * self.result.output_token_count)

    async def test_portable_review_rechecks_unchanged_excerpt_after_parent_rule_edit(
        self,
    ):
        version = uuid4()
        self.enterContext(
            patch.object(
                gemini_config, "GEMINI_DEPENDENCY_REUSE", {version: frozenset({"*"})}
            )
        )
        rule = "# Requirement Story Baseline\n## REQ-001 · Editor\nAllow editing.\n"

        async def projection(extra):
            original = replace(
                self.source,
                artifact_id=uuid4(),
                category="requirement_baseline",
                content=rule + extra,
            )
            indexed = await index_source(
                MemoryArtifactStorage(),
                version,
                original,
                uuid4(),
                hashlib.sha256(original.content.encode()).hexdigest(),
            )
            request = replace(self.request, sources=(replace(indexed, content=rule),))
            scoped = bind_evidence_selection(request, (indexed,), targets=("REQ-001",))
            normalized, _ = versioned_evidence_request(scoped)
            return request_digest(normalized, None)

        first = await projection("")
        self.assertEqual(first, await projection(""))
        self.assertNotEqual(
            first, await projection("## Exclusions\nDeny editors on leave.\n")
        )

    def setUp(self):
        self.source = AISource(uuid4(), "秘密", "brief", "text/plain", "alpha")
        self.request = AIRequest(
            "keep",
            (AIMessage("user", "query"),),
            (self.source,),
            OcrPageOutput,
            "fixture",
            "v1",
            "low",
            max_output_tokens=600,
        )
        self.result = AIResult(
            OcrPageOutput(readable=True, complete=True, text="output"),
            "fixture",
            "fixture",
            50,
            5,
            4,
            "a" * 64,
        )

    def test_review_allowance_uses_the_bound_transport_schema(self):
        refs = tuple(f"R0123456789-{i}" for i in range(1, 138))
        for model in (ArtifactQualityReview, ReviewCoveragePatch):
            with self.subTest(model=model):
                request = replace(
                    self.request, response_schema=model, candidate_reference_ids=refs
                )
                wire = compact_schema(model, candidate_reference_ids=refs)
                self.assertEqual(
                    payload_components(request), payload_components(request, wire)
                )

    def test_request_identity_and_measurement_are_separate(self):
        self.assertNotEqual(
            replace(self.request, candidate_reference_ids=("visible",)).work_key(),
            self.request.work_key(),
        )
        traced = replace(
            self.request,
            request_trace=(
                ("build_policy", "targeted_v1"),
                ("build_turn", 4),
                ("build_scope", "private"),
                ("input_tokens", 90),
                ("build_prepare_ms", "private"),
                ("build_target_bytes", -3),
            ),
        )
        summary = request_profile(traced, "build")
        self.assertEqual(summary["request_bytes"], input_allowance(traced))
        self.assertGreater(summary["request_bytes"], summary["schema_bytes"] + 256)
        self.assertEqual(summary["output_reserve_tokens"], 600)
        self.assertEqual(summary["build_turn"], 4)
        self.assertNotIn("private", str(summary))
        self.assertNotIn("input_tokens", summary)
        self.assertNotIn("build_target_bytes", summary)
        self.assertEqual(traced.work_key(), self.request.work_key())
        self.assertEqual(
            request_digest(traced, None), request_digest(self.request, None)
        )
        wider = replace(traced, system_instruction="x" * 100_000)
        self.assertEqual(request_profile(wider, "build")["input_size_band"], "wider")
        self.assertGreater(request_payload_bytes(wider), 100_000)
        binary = replace(self.request, sources=(replace(self.source, content=b"file"),))
        self.assertEqual(
            request_profile(binary, "context")["input_size_band"], "binary"
        )

    async def test_retry_evidence_scope_separates_inflight_requests(self):
        def alternate(cacheable):
            source = replace(self.source, cacheable=cacheable)
            return replace(
                self.request, first_frame_retry=FirstFrameRetry((source,), "low")
            )

        api = AsyncMock()
        api.generate.return_value = self.result
        provider = ObservedProvider(api, WorkflowObservations())
        await asyncio.gather(
            *(provider.generate(alternate(value)) for value in (True, False, True))
        )
        self.assertEqual(api.generate.await_count, 2)

    async def test_linked_authority_change_cannot_share_work_or_cached_prefix(self):
        from core.v1.integrations.gemini.prompt_cache import GeminiPromptCache
        from core.v1.integrations.gemini.provider import GeminiAIProvider
        from core.v1.services.context.source_context_builder import SourceObjectIdentity
        from core.v1.services.lifecycle.source_manifest import project_manifest
        from utils.v1.enum import (
            ArtifactClassification,
            ArtifactScanStatus,
            ArtifactStorageStatus,
        )

        project, version = uuid4(), uuid4()
        item = SourceObjectIdentity(
            self.source.artifact_id, uuid4(), hashlib.sha256(b"alpha").hexdigest()
        )
        row = SimpleNamespace(
            artifact_id=item.artifact_id,
            category=self.source.category,
            object_id=item.object_id,
            checksum_sha256=item.checksum_sha256,
            scan_status=ArtifactScanStatus.CLEAN,
            storage_status=ArtifactStorageStatus.AVAILABLE,
            classification=ArtifactClassification.INTERNAL,
            superseded=False,
        )

        def bind(owner, rows):
            return source_context_selection(
                self.request,
                SimpleNamespace(
                    system_version_id=version,
                    object_identities=(item,),
                    project_source_manifest=project_manifest(owner, version, rows),
                ),
            )

        original = bind(project, [row])
        other = SimpleNamespace(**(vars(row) | {"artifact_id": uuid4()}))
        unrelated = bind(project, [row, other])
        self.assertEqual(original.work_key(), unrelated.work_key())
        self.assertEqual(
            request_digest(original, None), request_digest(unrelated, None)
        )
        foreign = bind(uuid4(), [row])
        row.classification = ArtifactClassification.RESTRICTED
        changed = bind(project, [row])
        for current in (changed, foreign):
            self.assertNotEqual(original.work_key(), current.work_key())
            self.assertNotEqual(
                request_digest(original, None), request_digest(current, None)
            )
        cache = GeminiPromptCache()
        api = SimpleNamespace(
            create=AsyncMock(return_value=SimpleNamespace(name="cache/1"))
        )
        client = SimpleNamespace(aio=SimpleNamespace(caches=api))
        render = GeminiAIProvider._source_content
        self.assertEqual(await cache.get(client, original, render), (None, 1))
        self.assertEqual(await cache.get(client, unrelated, render), ("cache/1", 1))
        self.assertEqual(await cache.get(client, changed, render), (None, 1))

    def test_inline_binary_does_not_match_a_text_request_with_identical_bytes(self):
        binary = replace(
            self.request, sources=(replace(self.source, content=b"alpha"),)
        )
        self.assertNotEqual(
            request_digest(self.request, None), request_digest(binary, None)
        )

    async def test_selection_must_bind_the_actual_request_and_authorized_version(self):
        def bind():
            return bind_evidence_selection(
                self.request, (self.source,), version=uuid4()
            )

        one, two = bind(), bind()
        self.assertNotEqual(one.work_key(), two.work_key())
        self.assertNotEqual(request_digest(one, None), request_digest(two, None))
        update = replace(one, sources=(replace(self.source, content="new"),))
        self.assertTrue(update.evidence_selection.matches(update.sources))
        self.assertNotEqual(
            one.evidence_selection.identity, update.evidence_selection.identity
        )
        api = AsyncMock()
        api.generate.return_value = self.result
        journal = WorkflowObservations()
        provider = ObservedProvider(api, journal)
        await asyncio.gather(*(provider.generate(req) for req in (one, one, two)))
        self.assertEqual(api.generate.await_count, 2)
        self.assertEqual(
            len(
                {
                    r["evidence_selection"]["evidence_selection_sha256"]
                    for r in journal.rows
                }
            ),
            2,
        )
        self.assertNotIn("alpha", str(journal.rows))

    async def test_exact_only_rollback_is_scoped_to_version_and_prompt_family(self):
        version = uuid4()
        source = replace(
            self.source,
            category="requirement_baseline",
            content="# Requirement Story Baseline\n## REQ-001 · Example\n",
        )
        indexed = await index_source(
            MemoryArtifactStorage(),
            version,
            source,
            uuid4(),
            hashlib.sha256(source.content.encode()).hexdigest(),
        )
        request = replace(
            self.request, sources=(indexed,), prompt_version="test-cases-v2"
        )
        self.assertIsNone(versioned_evidence_request(request))
        self.enterContext(
            patch.object(
                gemini_config,
                "GEMINI_DEPENDENCY_REUSE",
                {version: frozenset({"test-cases", "other"})},
            )
        )
        self.assertIsNone(
            versioned_evidence_request(
                replace(request, prompt_version="test-casesx-v2")
            )
        )
        self.assertIsNotNone(versioned_evidence_request(request))

        def normalized(answer):
            bound = bind_evidence_selection(
                request, (indexed,), decisions=(AIMessage("user", answer),)
            )
            scoped, _ = versioned_evidence_request(bound)
            return request_digest(scoped, None)

        self.assertNotEqual(normalized("permit"), normalized("deny"))
        self.assertEqual(normalized("deny"), normalized("deny"))
        with patch.object(
            gemini_config,
            "GEMINI_EXACT_REUSE_ONLY",
            {version: frozenset({"test-cases"})},
        ):
            self.assertIsNone(versioned_evidence_request(request))
            self.assertIsNotNone(
                versioned_evidence_request(replace(request, prompt_version="other-v2"))
            )
        with patch.object(
            gemini_config, "GEMINI_EXACT_REUSE_ONLY", {uuid4(): frozenset({"*"})}
        ):
            self.assertIsNotNone(versioned_evidence_request(request))

    async def test_http_counts_and_unknown_usage_stay_separate(self):
        async def send(req):
            for route in (
                "cachedContents",
                "name:generateContent",
                "name:streamGenerateContent",
            ):
                await _observe_send(
                    httpx.Request(
                        "POST", f"https://local.invalid/{route}", content="abc"
                    )
                )
            return self.result

        api = AsyncMock()
        api.generate.side_effect = send
        journal = WorkflowObservations()
        provider = ObservedProvider(api, journal)
        with preparation_scope.set("prepare_requirements"):
            await provider.generate(self.request)
        row = journal.rows[0]
        self.assertEqual(row["physical_sends"], 2)
        self.assertEqual(row["generation_http_body_bytes"], 6)
        self.assertEqual(row["cache_http_body_bytes"], 3)
        self.assertIsNone(row["uncached_input_tokens"])
        self.assertEqual(row["output_validation"], "accepted")
        journal.discard_preparation()
        self.assertEqual(row["speculation"], "discarded")
        self.assertEqual(journal.tokens, 55)
        self.assertIsNone(request_metrics.get())

    def test_configurable_recovery_limits_keep_new_work_independent(self):
        for field in (
            "AIAE_CONTEXT_ATTEMPTS",
            "AIAE_CORRECTION_ATTEMPTS",
            "AIAE_IDENTICAL_REQUEST_LIMIT",
            "AIAE_IDENTICAL_DEFECT_LIMIT",
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                AgentRunConfig(_env_file=None, **{field: 0})
        journal = WorkflowObservations()
        with patch.object(agent_run_config, "AIAE_IDENTICAL_REQUEST_LIMIT", 1):
            journal.admit_request("one", "work", False)
            with self.assertRaisesRegex(ProviderUnavailableError, "without new input"):
                journal.admit_request("one", "work", False)
            journal.admit_request("two", "work", False)
        with patch.object(agent_run_config, "AIAE_IDENTICAL_DEFECT_LIMIT", 1):
            journal.repeated_defects["one", "work"] = ("invalid", 1)
            with self.assertRaisesRegex(ProviderUnavailableError, "identical defects"):
                journal.admit_request("one", "work", True)
            journal.admit_request("one", "corrected", True)

    async def test_same_schema_defect_with_new_wording_stops_on_unchanged_input(self):
        api = AsyncMock()
        journal = WorkflowObservations()
        provider = ObservedProvider(api, journal)
        for raw in ("private first", "private second"):
            api.generate.side_effect = StructuredResponseError(
                OcrPageOutput,
                "schema",
                "bad",
                [{"path": ["text"], "issue": "string_type", "expected": "string"}],
                raw=raw,
            )
            with self.assertRaises(StructuredResponseError):
                await provider.generate(self.request)
        resumed = ObservedProvider(api, WorkflowObservations(journal.rows))
        self.assertNotIn("private", str(journal.rows))
        with self.assertRaisesRegex(ProviderUnavailableError, "identical defects"):
            await resumed.generate(self.request)
        api.generate.side_effect = None
        api.generate.return_value = self.result
        await resumed.generate(replace(self.request, candidate_reference_ids=("new",)))
        self.assertEqual(api.generate.await_count, 3)

    async def test_identical_invalid_response_does_not_replay_after_restart(self):
        api = AsyncMock()
        error = StructuredResponseError(
            OcrPageOutput, "schema", "bad", raw="private rejected"
        )
        api.generate.side_effect = error
        journal = WorkflowObservations()
        provider = ObservedProvider(api, journal)
        for _ in range(2):
            with self.assertRaises(StructuredResponseError):
                await provider.generate(self.request)
        self.assertEqual(journal.unknown_calls, 2)
        self.assertNotIn("private rejected", str(journal.rows))
        provider = ObservedProvider(api, WorkflowObservations(journal.rows))
        with self.assertRaisesRegex(ProviderUnavailableError, "identical defects"):
            await provider.generate(self.request)
        self.assertEqual(api.generate.await_count, 2)
        api.generate.side_effect = None
        api.generate.return_value = replace(self.result, cached_input_token_count=7)
        await provider.generate(replace(self.request, system_instruction="corrected"))
        self.assertEqual(provider.journal.rows[-1]["uncached_input_tokens"], 43)

    async def test_local_ocr_never_accepts_uncertain_layout_or_a_single_reading(self):
        line = dict(
            text="The project will provide a shared workspace.",
            confidence=1,
            left=0.1,
            bottom=0.8,
            height=0.02,
        )
        self.assertEqual(_prose([line]), line["text"])
        self.assertIsNone(_prose([line, line]))
        for value in (
            dict(confidence=0.9),
            dict(text="A user must always check for consent."),
            dict(text="Account 00003 may have access."),
            dict(text="ID | Quantity"),
        ):
            self.assertIsNone(_prose([{**line, **value}]))
        proc = AsyncMock()
        proc.returncode = 0
        with patch("asyncio.create_subprocess_exec", return_value=proc):
            for second in (
                ["broken"],
                [dict(line, text="The project will provide a workspace.")],
                [],
            ):
                proc.communicate.return_value = (
                    json.dumps([[line], second]).encode(),
                    None,
                )
                self.assertIsNone(await simple_page(Path("/example"), b"pdf"))
            proc.communicate.return_value = json.dumps([[line], [line]]).encode(), None
            self.assertEqual(await simple_page(Path("/example"), b"pdf"), line["text"])

    async def test_incomplete_or_unreadable_page_never_disappears(self):
        config = GeminiConfig(
            _env_file=None,
            GEMINI_LOCAL_OCR=True,
            GEMINI_LOCAL_OCR_HELPER=Path("/missing"),
        )
        api = AsyncMock()
        api.generate.return_value = replace(
            self.result, output=OcrPageOutput(readable=False, complete=True)
        )
        with (
            patch(
                "core.v1.services.context.pdf_evidence.simple_page", return_value=None
            ),
            self.assertRaises(ProviderUnavailableError) as error,
        ):
            await _ocr_page(self.source, 1, b"pdf", api, config)
        self.assertEqual(error.exception.error_code, "source_evidence_incomplete")
        with patch(
            "core.v1.services.context.pdf_evidence.simple_page", return_value="simple"
        ):
            self.assertEqual(
                await _ocr_page(self.source, 1, b"pdf", api, config), "simple"
            )
        api.generate.assert_awaited_once()
