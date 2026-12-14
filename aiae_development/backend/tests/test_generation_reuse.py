"""Exercise bounded fixture repairs and exact-evidence review reuse."""

import asyncio
import hashlib
import unittest
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.delivery_stages.schemas import SyntheticDataset
from core.v1.services.lifecycle.recovery import saved_deliverable
from core.v1.services.prototype.draft_cache import reviewed_draft
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.delivery_stage_results import dataset
from utils.v1.errors import ConflictError


class GenerationReuseTests(unittest.IsolatedAsyncioTestCase):
    async def test_invalidated_pending_review_allows_a_new_input_revision(self):
        evidence = SimpleNamespace(
            system_version_id=uuid4(),
            fingerprint="current-inputs",
            prior=SimpleNamespace(artifact_id=uuid4(), checksum_sha256="prior-source"),
        )
        old = SimpleNamespace(
            status="pending",
            invalidated_at=datetime.now(UTC),
            input_fingerprint="old-inputs",
            subject_hash="prior-source",
        )
        session = AsyncMock()
        session.scalars.return_value = [old]
        session.scalar.return_value = None
        system_id, conversation_id = uuid4(), uuid4()
        self.assertIsNone(
            await saved_deliverable(
                session, system_id, conversation_id, evidence, gate_key="synthetic_data"
            )
        )
        session.scalar.assert_not_awaited()

        active = SimpleNamespace(**(vars(old) | {"invalidated_at": None}))
        session.scalars.return_value = [old, active]
        with self.assertRaises(ConflictError):
            await saved_deliverable(
                session, system_id, conversation_id, evidence, gate_key="synthetic_data"
            )

        old.input_fingerprint = evidence.fingerprint
        session.scalars.return_value = [old]
        session.scalar.return_value = Mock(checkpoint_id=str(uuid4()))
        with self.assertRaises(ConflictError):
            await saved_deliverable(
                session, system_id, conversation_id, evidence, gate_key="synthetic_data"
            )
        session.get.assert_not_awaited()

    async def test_truncated_review_retries_the_exact_candidate(self):
        provider = AsyncMock()
        verdict = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="TC-001",
                    candidate_location="/tables",
                    status="covered",
                    explanation="Valid fixture evidence",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        provider.generate.side_effect = [
            StructuredResponseError(
                ArtifactQualityReview, "truncated", "Truncated review"
            ),
            _agent_result(verdict, "review"),
        ]
        request = AIRequest("Review", (), (), SyntheticDataset, "fixture", "v1", "low")
        await review_artifact(provider, request, dataset())
        first, retry = [call.args[0] for call in provider.generate.call_args_list]
        self.assertEqual(first.sources, retry.sources)
        self.assertIn("Include every required subject", retry.messages[-1].text)

    async def test_review_reuse_expires_when_evidence_or_model_settings_change(self):
        candidate = dataset()
        source = AISource(
            uuid4(),
            "cases.md",
            "test_case_baseline",
            "text/markdown",
            "TC-001 original input",
        )
        request = AIRequest(
            "Review", (), (source,), SyntheticDataset, "fixture", "v1", "low"
        )
        verdict = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="TC-001",
                    candidate_location="/tables",
                    status="covered",
                    explanation="Valid",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(verdict, "review")
        storage = MemoryArtifactStorage()
        await review_artifact(provider, request, candidate, storage=storage)
        await review_artifact(provider, request, candidate, storage=storage)
        self.assertEqual(provider.generate.await_count, 1)
        await review_artifact(
            provider,
            replace(
                request, sources=(replace(source, content="TC-001 changed input"),)
            ),
            candidate,
            storage=storage,
        )
        with patch.object(gemini_config, "GEMINI_REVIEW_MODEL", "changed-model"):
            await review_artifact(provider, request, candidate, storage=storage)
        level = (
            "low" if gemini_config.GEMINI_REVIEW_THINKING_LEVEL == "high" else "high"
        )
        with patch.object(gemini_config, "GEMINI_REVIEW_THINKING_LEVEL", level):
            await review_artifact(provider, request, candidate, storage=storage)
        self.assertEqual(provider.generate.await_count, 4)

    async def test_interruption_during_review_resumes_without_regenerating(self):
        candidate = dataset()
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(candidate, "draft")
        storage = MemoryArtifactStorage()
        request = AIRequest(
            "Generate", (), (), SyntheticDataset, "fixture", "v1", "low"
        )
        with (
            patch(
                "core.v1.services.prototype.draft_cache.review_artifact",
                side_effect=asyncio.CancelledError,
            ),
            self.assertRaises(asyncio.CancelledError),
        ):
            await reviewed_draft(
                provider, request, lambda _: None, "Review", [], None, storage
            )
        with patch(
            "core.v1.services.prototype.draft_cache.review_artifact",
            return_value=_agent_result(candidate, "review"),
        ):
            result = await reviewed_draft(
                provider, request, lambda _: None, "Review", [], None, storage
            )
        self.assertEqual(result, candidate)
        provider.generate.assert_awaited_once()

    def test_fixture_edits_are_atomic_and_keep_row_positions(self):
        from core.v1.services.delivery_stages.fixture_repair import (
            FixtureRowEdit,
            SyntheticDatasetRevision,
            apply_fixture_revision,
        )
        from utils.v1.errors import ProviderUnavailableError

        candidate = dataset()
        digest = hashlib.sha256(candidate.model_dump_json().encode()).hexdigest()
        edit = FixtureRowEdit(entity_id="ENT-002", row=1, values=[1, 2, "Updated"])
        revision = SyntheticDatasetRevision(dataset_sha256=digest, row_edits=[edit])
        output = apply_fixture_revision(candidate, revision)
        self.assertEqual(output.tables[1].rows[0], edit.values)
        self.assertEqual(output.tables[1].rows[1:], candidate.tables[1].rows[1:])
        self.assertNotEqual(candidate.tables[1].rows[0], edit.values)
        for invalid in (
            revision.model_copy(update={"dataset_sha256": "0" * 64}),
            revision.model_copy(update={"row_edits": [edit, edit]}),
            revision.model_copy(
                update={"row_edits": [edit, edit.model_copy(update={"row": 100})]}
            ),
        ):
            with self.assertRaises(ProviderUnavailableError):
                apply_fixture_revision(candidate, invalid)
            self.assertNotEqual(candidate.tables[1].rows[0], edit.values)

    async def test_identical_pass_and_rejection_reuse_only_exact_review_inputs(self):
        candidate = dataset()
        request = AIRequest("Review", (), (), SyntheticDataset, "fixture", "v1", "low")
        for status in ("covered", "missing"):
            with self.subTest(status=status):
                storage = MemoryArtifactStorage()
                verdict = ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence="TC-001",
                            candidate_location="/tables",
                            status=status,
                            explanation="Checked the required fixture",
                        )
                    ],
                    decision_checks=[],
                    findings=[],
                )
                provider = AsyncMock()
                provider.generate.return_value = _agent_result(verdict, "review")

                async def review(
                    current, output, provider=provider, storage=storage, status=status
                ):
                    try:
                        return await review_artifact(
                            provider, current, output, storage=storage
                        )
                    except QualityReviewError as error:
                        self.assertEqual(status, "missing")
                        self.assertEqual(len(error.item_reviews), 0)
                        return None

                await review(request, candidate)
                result = await review(request, candidate)
                self.assertEqual(provider.generate.await_count, 1)
                if result is not None:
                    self.assertEqual(result.input_token_count, 0)
                    self.assertEqual(result.output_token_count, 0)
                changed = candidate.model_copy(update={"title": "Changed data"})
                await review(request, changed)
                await review(
                    replace(request, messages=(AIMessage("user", "New evidence"),)),
                    candidate,
                )
                self.assertEqual(provider.generate.await_count, 3)

    async def test_mapping_repair_keeps_every_table_and_unrelated_case(self):
        from core.v1.services.delivery_stages.fixture_repair import (
            SyntheticDatasetRevision,
        )

        candidate = dataset()
        corrected_case = candidate.scenario_coverage[0].model_copy(
            update={"execution_input": "Use the other actor"}
        )
        revision = SyntheticDatasetRevision(
            dataset_sha256=hashlib.sha256(
                candidate.model_dump_json().encode()
            ).hexdigest(),
            scenario_coverage=[corrected_case],
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(revision, "repair")
        request = AIRequest(
            "Generate", (), (), SyntheticDataset, "fixture", "v1", "low"
        )

        def check(value):
            if value.scenario_coverage[0] != corrected_case:
                from core.v1.services.prototype.validation import invalid

                invalid("TC-001 must use the other actor")

        output = await reviewed_draft(
            provider, request, check, None, [], None, initial_candidate=candidate
        )
        self.assertEqual(output.tables, candidate.tables)
        self.assertEqual(output.scenario_coverage, [corrected_case])
        self.assertIs(
            provider.generate.call_args.args[0].response_schema,
            SyntheticDatasetRevision,
        )

    async def test_invalid_reviews_are_never_reused(self):
        from core.v1.services.agents.runtime.quality_review import (
            InvalidReviewResponseError,
        )
        from utils.v1.errors import ProviderUnavailableError

        provider = AsyncMock()
        provider.generate.side_effect = ProviderUnavailableError(
            "provider_invalid_response"
        )
        request = AIRequest("Review", (), (), SyntheticDataset, "fixture", "v1", "low")
        storage = MemoryArtifactStorage()
        for _ in range(2):
            with self.assertRaises(InvalidReviewResponseError):
                await review_artifact(provider, request, dataset(), storage=storage)
        self.assertEqual(provider.generate.await_count, 6)
        self.assertEqual(storage.values, {})
