"""Exercise bounded fixture repairs and exact-evidence review reuse."""

import asyncio
import hashlib
import unittest
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from pydantic import BaseModel

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    InvalidReviewResponseError,
    QualityReviewError,
    ReviewFinding,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import ReviewCoveragePatch
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
)
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.build.structured_generation import generate_checked
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    ArchitectureRevision,
    SyntheticDataset,
)
from core.v1.services.lifecycle.recovery import saved_deliverable
from core.v1.services.prototype.draft_cache import reviewed_draft
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result, requirements_result
from tests.delivery_stage_results import azure_architecture, dataset
from utils.v1.errors import ConflictError, ProviderUnavailableError


class GenerationReuseTests(unittest.IsolatedAsyncioTestCase):
    async def test_architecture_repairs_only_the_reviewed_view(self):
        candidate = azure_architecture()
        view = candidate.views[0].model_copy(update={"title": "Updated view"})
        revision = ArchitectureRevision(views=[view])
        request = AIRequest("Draft", (), (), ArchitectureDesign, "fixture", "v1", "low")
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(candidate, "draft"),
            _agent_result(revision, "patch"),
        ]
        verdict = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="View evidence",
                    candidate_location="/views/0/title",
                    status="missing",
                    explanation="Label the affected view.",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        with patch(
            "core.v1.services.prototype.draft_cache.review_artifact",
            side_effect=[QualityReviewError(verdict), _agent_result(verdict, "review")],
        ):
            updated = await reviewed_draft(
                provider,
                request,
                lambda _: None,
                "Review architecture",
                [],
                None,
                stage="architecture",
            )
        self.assertEqual(updated.views, [view, candidate.views[1]])
        self.assertIs(
            provider.generate.call_args.args[0].response_schema, ArchitectureRevision
        )

    async def test_draft_rechecks_when_required_coverage_changes(self):
        candidate = dataset()
        request = AIRequest(
            "Generate", (), (), SyntheticDataset, "fixture", "v1", "low"
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(candidate, "draft")
        storage = MemoryArtifactStorage()
        with patch("core.v1.services.prototype.draft_cache.review_artifact") as review:
            for expected in ({"TC-001"}, {"TC-001"}, {"TC-001", "TC-002"}):
                await reviewed_draft(
                    provider,
                    request,
                    lambda _: None,
                    "Review",
                    [],
                    None,
                    storage,
                    required_coverage_ids=expected,
                )
        self.assertEqual(review.await_count, 2)
        self.assertEqual(
            review.call_args.kwargs["required_coverage_ids"], {"TC-001", "TC-002"}
        )
        provider.generate.assert_awaited_once()

    async def test_changed_cached_candidate_cannot_inherit_a_verdict(self):
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(dataset(), "draft")
        storage = MemoryArtifactStorage()
        request = AIRequest(
            "Generate", (), (), SyntheticDataset, "fixture", "v1", "low"
        )

        def normalize(value):
            value.title = "Revised test records"

        with patch("core.v1.services.prototype.draft_cache.review_artifact") as review:
            for check in (lambda _: None, normalize, normalize):
                await reviewed_draft(
                    provider, request, check, "Review", [], None, storage
                )
            self.assertEqual(review.await_count, 2)
            provider.generate.assert_awaited_once()

    async def test_reviewer_change_reuses_draft_but_never_the_old_verdict(self):
        candidate = dataset()
        provider, check = AsyncMock(), AsyncMock()
        provider.generate.return_value = _agent_result(candidate, "draft")
        storage = MemoryArtifactStorage()
        request = AIRequest(
            "Generate", (), (), SyntheticDataset, "fixture", "v1", "low"
        )
        with patch("core.v1.services.prototype.draft_cache.review_artifact") as review:
            for model in ("first", "second", "second"):
                with patch.object(gemini_config, "GEMINI_REVIEW_MODEL", model):
                    result = await reviewed_draft(
                        provider,
                        request,
                        check,
                        "Review",
                        [],
                        None,
                        storage,
                        stage="synthetic_data",
                    )
                    self.assertEqual(result, candidate)
            self.assertEqual(review.await_count, 2)
            self.assertEqual(check.await_count, 3)
            provider.generate.assert_awaited_once()
            amended = replace(request, messages=(AIMessage("user", "Change scope"),))
            await reviewed_draft(
                provider,
                amended,
                check,
                "Review",
                [],
                None,
                storage,
                stage="synthetic_data",
            )
            self.assertEqual(provider.generate.await_count, 2)

    async def test_parallel_corrections_resume_only_unfinished_rows(self):
        statements = [f"Exact evidence for rule {i}." for i in range(16)]
        candidate = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading="Rules",
                    statements=[
                        ContextPackageStatementOutput(
                            text=text, classification="supported"
                        )
                        for text in statements
                    ],
                )
            ]
        )
        rows = [
            dict(
                evidence=f"Apply rule {i}.",
                candidate_location=f"/sections/0/statements/{i}/text",
                candidate_quote="Paraphrased rule",
                status="covered",
                explanation="Required behavior.",
            )
            for i in range(16)
        ]
        verdict = ArtifactQualityReview(coverage=rows, findings=[], decision_checks=[])
        request = AIRequest("Draft", (), (), type(candidate), "test", "v1", "high")
        storage = MemoryArtifactStorage()
        options = dict(
            storage=storage,
            resume_coverage=True,
            require_candidate_quotes=True,
            enforce_source_inventory=False,
        )
        batches = []
        started = asyncio.Event()

        async def generate(current):
            if current.response_schema is ArtifactQualityReview:
                return _agent_result(verdict, "review")
            self.assertIs(current.response_schema, ReviewCoveragePatch)
            self.assertFalse(current.sources)
            self.assertEqual(
                current.thinking_level, gemini_config.GEMINI_ROUTING_THINKING_LEVEL
            )
            message = current.messages[-1].text
            ids = [i for i, text in enumerate(statements) if text in message]
            batches.append(ids)
            if len(batches) == 2:
                started.set()
            await asyncio.wait_for(started.wait(), timeout=2)
            if 8 in ids and len(batches) == 2:
                raise ProviderUnavailableError("provider_timeout")
            return _agent_result(
                ReviewCoveragePatch(
                    corrections=[
                        dict(rows[i], coverage_index=i, candidate_quote=statements[i])
                        for i in ids
                    ],
                    missing_coverage=[],
                ),
                "patch",
            )

        provider = AsyncMock()
        provider.generate.side_effect = generate
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 2):
            with self.assertRaises(ProviderUnavailableError):
                await review_artifact(provider, request, candidate, **options)
            checked = await review_artifact(provider, request, candidate, **options)
        self.assertEqual(
            batches, [list(range(8)), list(range(8, 16)), list(range(8, 16))]
        )
        self.assertEqual(
            [row.candidate_quote for row in checked.output.coverage], statements
        )
        self.assertEqual(provider.generate.await_count, 4)

    async def test_context_citation_retry_copies_the_exact_saved_statement(self):
        statement = "False allows eligible contact. True suppresses contact."
        candidate = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading="Permission",
                    statements=[
                        ContextPackageStatementOutput(
                            text=statement, classification="supported"
                        )
                    ],
                )
            ]
        )
        path = "/sections/0/statements/0/text"
        coverage = dict(
            evidence="Apply the consent flag.",
            candidate_location=path,
            candidate_quote="False allows the eligible contact.",
            status="covered",
            explanation="The draft defines both consent flag values.",
        )
        verdict = ArtifactQualityReview(
            coverage=[coverage], findings=[], decision_checks=[]
        )
        provider = AsyncMock()
        source = AISource(
            uuid4(),
            "brief.txt",
            "source_document",
            "text/plain",
            "Original consent rules.",
        )
        request = AIRequest(
            "Draft", (), (source,), type(candidate), "test", "v1", "low"
        )
        storage = MemoryArtifactStorage()
        options = dict(
            storage=storage,
            resume_coverage=True,
            require_candidate_quotes=True,
            enforce_source_inventory=False,
        )
        provider.generate.side_effect = [
            _agent_result(verdict, "review"),
            asyncio.CancelledError(),
        ]
        with self.assertRaises(asyncio.CancelledError):
            await review_artifact(provider, request, candidate, **options)

        async def correct(request):
            self.assertIs(request.response_schema, ReviewCoveragePatch)
            self.assertFalse(request.sources)
            self.assertIn(path, request.messages[-1].text)
            self.assertIn(statement, request.messages[-1].text)
            return _agent_result(
                ReviewCoveragePatch(
                    corrections=[
                        dict(coverage, coverage_index=0, candidate_quote=statement)
                    ],
                    missing_coverage=[],
                ),
                "patch",
            )

        provider.generate.side_effect = correct
        checked = await review_artifact(provider, request, candidate, **options)
        self.assertEqual(checked.output.coverage[0].candidate_quote, statement)
        self.assertEqual(provider.generate.await_count, 3)

    async def test_saved_review_with_quoted_pointer_reuses_quote_and_keeps_findings(
        self,
    ):
        class Plan(BaseModel):
            stories: list[dict]

        candidate = Plan(stories=[{"outcome": "Persist approvals"}])
        verdict = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Persist review decisions",
                    candidate_location='"/stories/0/outcome"',
                    candidate_quote="Persist approvals",
                    status="covered",
                    explanation="Saved outcome",
                )
            ],
            findings=[
                dict(
                    severity="material",
                    confidence="high",
                    location="/stories/0",
                    evidence="Audit each change",
                    issue="Missing audit trail",
                    correction="Record the actor and decision",
                )
            ],
            decision_checks=[],
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(verdict, "review"),
            asyncio.CancelledError(),
        ]
        request = AIRequest("Review plan", (), (), Plan, "test", "v1", "low")
        options = dict(
            storage=MemoryArtifactStorage(),
            require_candidate_quotes=True,
            resume_coverage=True,
            repair_quote_at_claimed_field=True,
        )
        with (
            patch(
                "core.v1.services.agents.runtime.quality_review._candidate_pointer",
                side_effect=lambda path: path,
            ),
            self.assertRaises(asyncio.CancelledError),
        ):
            await review_artifact(provider, request, candidate, **options)

        with self.assertRaises(QualityReviewError) as rejection:
            await review_artifact(provider, request, candidate, **options)
        self.assertEqual(
            rejection.exception.review.coverage[0].candidate_location,
            "/stories/0/outcome",
        )
        self.assertEqual(
            rejection.exception.review.findings[0].issue, "Missing audit trail"
        )
        self.assertEqual(provider.generate.await_count, 2)

    async def test_interrupted_review_resumes_only_its_missing_rows(self):
        candidate = dataset()
        quote = candidate.tables[0].entity_id
        first = dict(
            evidence="TC-001",
            candidate_location="/tables/0/entity_id",
            status="covered",
            candidate_quote=quote,
            explanation="Present",
        )
        second = dict(first, evidence="TC-002")
        verdict = ArtifactQualityReview(
            coverage=[first], decision_checks=[], findings=[]
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(verdict, "review"),
            asyncio.CancelledError(),
            _agent_result(
                ReviewCoveragePatch(corrections=[], missing_coverage=[second]), "patch"
            ),
        ]
        request = AIRequest(
            "Full draft", (), (), SyntheticDataset, "fixture", "v1", "low"
        )
        options = dict(
            storage=MemoryArtifactStorage(),
            require_candidate_quotes=True,
            required_coverage_ids={"TC-001", "TC-002"},
            repair_review_citations=True,
        )
        with self.assertRaises(asyncio.CancelledError):
            await review_artifact(provider, request, candidate, **options)
        result = await review_artifact(provider, request, candidate, **options)
        self.assertEqual(
            [row.evidence for row in result.output.coverage], ["TC-001", "TC-002"]
        )
        self.assertIs(
            provider.generate.call_args.args[0].response_schema, ReviewCoveragePatch
        )
        self.assertEqual(provider.generate.await_count, 3)

    async def test_build_resumes_the_candidate_after_unusable_review(self):
        candidate = dataset()
        request = AIRequest("Draft", (), (), SyntheticDataset, "fixture", "v1", "low")
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(candidate, "draft")
        review = AsyncMock(side_effect=[InvalidReviewResponseError(), None])
        with TemporaryDirectory() as directory:
            checkpoint = Path(directory) / "verification.repair.json"
            with self.assertRaises(InvalidReviewResponseError):
                await generate_checked(
                    provider,
                    request,
                    lambda _: None,
                    review=review,
                    repair_checkpoint=checkpoint,
                )
            output = await generate_checked(
                provider,
                request,
                lambda _: None,
                review=review,
                repair_checkpoint=checkpoint,
            )
            self.assertFalse(checkpoint.exists())
        self.assertEqual(output, candidate)
        self.assertEqual(review.await_count, 2)
        provider.generate.assert_awaited_once()

    async def test_rejected_resumed_candidate_is_available_for_targeted_correction(
        self,
    ):
        candidate = dataset()
        request = AIRequest("Draft", (), (), SyntheticDataset, "fixture", "v1", "low")
        provider = AsyncMock()
        corrected = candidate.model_copy(update={"title": "Corrected fixtures"})
        provider.generate.side_effect = [
            _agent_result(candidate, "draft"),
            _agent_result(corrected, "correction"),
        ]
        review = AsyncMock(
            side_effect=[
                InvalidReviewResponseError(),
                ValueError("Correct the fixture title"),
                None,
            ]
        )
        with TemporaryDirectory() as directory:
            checkpoint = Path(directory) / "verification.repair.json"
            with self.assertRaises(InvalidReviewResponseError):
                await generate_checked(
                    provider,
                    request,
                    lambda _: None,
                    review=review,
                    repair_checkpoint=checkpoint,
                )
            result = await generate_checked(
                provider,
                request,
                lambda _: None,
                review=review,
                repair_checkpoint=checkpoint,
            )
            self.assertFalse(checkpoint.exists())
        self.assertEqual(result, corrected)
        self.assertEqual(provider.generate.await_count, 2)
        self.assertEqual(
            provider.generate.call_args.args[0].messages[-2].text,
            candidate.model_dump_json(),
        )

    async def test_repeated_review_with_same_gaps_exhausts_automatic_recovery(self):
        candidate = dataset()
        verdict = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="TC-001",
                    candidate_location="/tables/0/entity_id",
                    status="covered",
                    candidate_quote=candidate.tables[0].entity_id,
                    explanation="Present",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        provider = AsyncMock()
        incomplete = _agent_result(
            ReviewCoveragePatch(corrections=[], missing_coverage=[]), "patch"
        )
        provider.generate.side_effect = [
            _agent_result(verdict, "review"),
            *([incomplete] * 5),
        ]
        request = AIRequest("Review", (), (), SyntheticDataset, "fixture", "v1", "low")
        options = dict(
            storage=MemoryArtifactStorage(),
            require_candidate_quotes=True,
            required_coverage_ids={"TC-001", "TC-002"},
            repair_review_citations=True,
        )
        for retryable in (True, False):
            with self.assertRaises(InvalidReviewResponseError) as caught:
                await review_artifact(provider, request, candidate, **options)
            self.assertEqual(caught.exception.retryable_generation, retryable)
        # The resumed repair stops before sending the same failed correction twice.
        self.assertEqual(provider.generate.await_count, 5)
        calls = [call.args[0] for call in provider.generate.await_args_list]
        self.assertNotEqual(calls[-1], calls[-2])
        self.assertTrue(
            all(r.response_schema is ReviewCoveragePatch for r in calls[1:])
        )

    async def test_json_pointer_finding_keeps_scoped_repair_and_deduplicates(self):
        candidate = requirements_result(uuid4()).output
        location = "/requirements/0/description"
        finding = ReviewFinding(
            location=location,
            issue="Missing action",
            evidence="Business action",
            correction="Add the approved action.",
            severity="material",
            confidence="high",
        )
        verdict = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence=finding.evidence,
                    candidate_location=location,
                    status="missing",
                    explanation=finding.issue,
                )
            ],
            decision_checks=[],
            findings=[finding],
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(verdict, "review")
        request = AIRequest("Draft", (), (), type(candidate), "fixture", "v1", "low")
        with self.assertRaises(QualityReviewError) as error:
            await review_artifact(
                provider, request, candidate, require_candidate_quotes=True
            )
        self.assertEqual(error.exception.review.findings, [finding])
        self.assertIn(
            candidate.requirements[0].requirement_id, error.exception.item_reviews
        )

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
        for replies in ((), ("Previously answered",), ("Previously answered",)):
            await review_artifact(
                provider,
                replace(request, messages=(AIMessage("user", "Decision", replies),)),
                candidate,
                storage=storage,
            )
        self.assertEqual(provider.generate.await_count, 6)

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
