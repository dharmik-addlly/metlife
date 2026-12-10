"""Check reviewed draft reuse and prompt-based repair without a live AI provider."""

import hashlib
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    InvalidReviewResponseError,
    QualityReviewError,
)
from core.v1.services.lifecycle.evidence_service import (
    ApprovedEvidence,
    PriorEvidence,
)
from core.v1.services.prototype.application_revision import (
    HtmlEdit,
    PrototypeApplicationRevision,
    apply_revision,
)
from core.v1.services.prototype.draft_cache import reviewed_draft
from core.v1.services.prototype.drafting import draft_prototype
from core.v1.services.prototype.schemas import PrototypeApplication
from core.v1.services.prototype.validation import validate_document
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.prototype_fixture import application_output, prototype_plan
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ProviderUnavailableError


class PrototypeDraftingTests(unittest.IsolatedAsyncioTestCase):
    async def test_qa_only_revision_reuses_approved_html_with_current_input_lineage(
        self,
    ):
        identifier = uuid4()
        source = "# REQ-001\nReview permission before contacting a lead."
        evidence = ApprovedEvidence(
            system_version_id=uuid4(),
            artifact_id=identifier,
            object_id=identifier,
            checksum_sha256=hashlib.sha256(source.encode()).hexdigest(),
            classification=ArtifactClassification.INTERNAL,
            fingerprint="fixture",
            source=AISource(
                identifier,
                "requirements.md",
                "requirement_baseline",
                "text/markdown",
                source,
            ),
            review_messages=(),
            prior=None,
        )
        qa_id = uuid4()
        qa = PriorEvidence(
            artifact_id=qa_id,
            object_id=qa_id,
            checksum_sha256="a" * 64,
            classification=ArtifactClassification.INTERNAL,
            source=AISource(
                qa_id,
                "cases.md",
                "test_case_baseline",
                "text/markdown",
                "TC-001 Review",
            ),
        )
        evidence = replace(evidence, additional=(qa,))
        plan = prototype_plan()
        plan.coverage[0].screen_ids = []
        first = await draft_prototype(
            LifecycleProvider(
                [
                    _agent_result(plan, "plan"),
                    _agent_result(application_output(), "html"),
                ]
            ),
            evidence,
        )
        self.assertEqual(
            first.output.plan.coverage[0].screen_ids, ["SCR-001", "SCR-002"]
        )
        prior_id = uuid4()
        prior = PriorEvidence(
            artifact_id=prior_id,
            object_id=prior_id,
            checksum_sha256=first.response_hash,
            classification=ArtifactClassification.INTERNAL,
            source=AISource(
                prior_id,
                "prior.json",
                "prior_html_prototype",
                "application/json",
                first.output.model_dump_json(),
            ),
        )
        for changed in ("none", "qa", "requirements", "data", "whole-prototype"):
            with self.subTest(inputs_changed=changed):
                current = replace(evidence, prior=prior)
                if changed == "requirements":
                    current = replace(current, object_id=uuid4())
                elif changed == "qa":
                    current = replace(
                        current,
                        additional=(
                            replace(qa, object_id=uuid4(), checksum_sha256="b" * 64),
                        ),
                    )
                elif changed == "data":
                    current = replace(
                        current,
                        additional=(
                            *current.additional,
                            replace(
                                qa,
                                source=replace(
                                    qa.source, category="data_mapping_feasibility"
                                ),
                            ),
                        ),
                    )
                elif changed == "whole-prototype":
                    current = replace(
                        current,
                        review_messages=(
                            AIMessage(
                                "user", "Redesign the workspace in both languages."
                            ),
                        ),
                    )
                provider = LifecycleProvider(
                    [
                        _agent_result(prototype_plan(), "plan"),
                        _agent_result(application_output(), "html"),
                    ]
                )
                result = await draft_prototype(provider, current)
                if changed in {"requirements", "data", "whole-prototype"}:
                    application_request = provider.requests[1]
                    self.assertIs(
                        application_request.response_schema, PrototypeApplication
                    )
                    self.assertEqual(application_request.thinking_level, "low")
                    self.assertNotIn(
                        "## Inventory:", application_request.system_instruction
                    )
                    self.assertIn(
                        "prototype_screen_plan",
                        [source.category for source in application_request.sources],
                    )
                    if changed == "whole-prototype":
                        self.assertIn(
                            "previous-screen-plan.json",
                            [
                                source.display_name
                                for source in provider.requests[0].sources
                            ],
                        )
                        self.assertEqual(
                            application_request.messages, current.review_messages
                        )
                else:
                    self.assertEqual(len(provider.requests), 1)
                    self.assertEqual(
                        result.output.application, first.output.application
                    )

                self.assertEqual(
                    next(
                        item.object_id
                        for item in result.output.inputs
                        if item.kind == "test_case_baseline"
                    ),
                    current.additional[0].object_id,
                )

    async def test_invalid_reviewer_response_retries_same_application_candidate(self):
        output = application_output()
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(output, "a"),
            _agent_result(
                {"coverage": [], "decision_checks": [], "findings": []}, "r0"
            ),
            _agent_result(
                ArtifactQualityReview(
                    coverage=[
                        {
                            "evidence": "A contact review screen is planned.",
                            "candidate_location": "SCR-001",
                            "status": "covered",
                            "explanation": "The screen exists.",
                        }
                    ],
                    decision_checks=[],
                    findings=[],
                ),
                "r",
            ),
        ]
        request = AIRequest(
            "Generate HTML", (), (), PrototypeApplication, "fixture", "v1", None, "low"
        )

        result = await reviewed_draft(
            provider,
            request,
            lambda _: None,
            "Review HTML",
            [],
            None,
        )

        draft, first_review, retry = [
            call.args[0] for call in provider.generate.await_args_list
        ]
        self.assertEqual(result, output)
        self.assertIs(draft.response_schema, PrototypeApplication)
        self.assertIs(first_review.response_schema, ArtifactQualityReview)
        self.assertEqual(first_review.sources, retry.sources)
        self.assertEqual(first_review.messages, retry.messages[:-1])
        self.assertIn("coverage: too_short", retry.messages[-1].text)

    async def test_exhausted_review_resumes_candidate_without_redrafting(self):
        candidate = application_output()
        request = AIRequest(
            "Generate HTML", (), (), PrototypeApplication, "fixture", "v1", None, "low"
        )
        storage = MemoryArtifactStorage()
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(candidate, "draft"),
            *[ProviderUnavailableError("provider_invalid_response") for _ in range(3)],
        ]
        with self.assertRaises(InvalidReviewResponseError):
            await reviewed_draft(
                provider, request, lambda _: None, "Review HTML", [], None, storage
            )
        self.assertEqual(provider.generate.await_count, 4)
        resumed = AsyncMock()
        resumed.generate.side_effect = LifecycleProvider([]).generate
        for _ in range(2):
            result = await reviewed_draft(
                resumed, request, lambda _: None, "Review HTML", [], None, storage
            )
            self.assertEqual(result, candidate)
        resumed.generate.assert_awaited_once()
        self.assertIs(
            resumed.generate.call_args.args[0].response_schema, ArtifactQualityReview
        )

    async def test_review_timeout_resumes_review_of_the_validated_draft(self):
        candidate = application_output()
        request = AIRequest(
            "Generate HTML", (), (), PrototypeApplication, "fixture", "v1", None, "low"
        )
        storage = MemoryArtifactStorage()
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(candidate, "draft"),
            ProviderUnavailableError("provider_timeout"),
        ]
        with self.assertRaises(ProviderUnavailableError) as failure:
            await reviewed_draft(
                provider, request, lambda _: None, "Review HTML", [], None, storage
            )
        self.assertEqual(failure.exception.error_code, "provider_timeout")
        resumed = AsyncMock()
        resumed.generate.side_effect = LifecycleProvider([]).generate
        result = await reviewed_draft(
            resumed, request, lambda _: None, "Review HTML", [], None, storage
        )
        self.assertEqual(result, candidate)
        resumed.generate.assert_awaited_once()
        self.assertIs(
            resumed.generate.call_args.args[0].response_schema, ArtifactQualityReview
        )

    async def test_resume_keeps_semantic_findings_after_a_structural_repair_failure(
        self,
    ):
        initial = application_output()
        broken = initial.model_copy(
            update={
                "html": initial.html.replace("<html", "<not-html", 1),
            }
        )
        request = AIRequest(
            "Prototype fixture",
            (),
            (),
            PrototypeApplication,
            "fixture",
            "fixture",
            None,
            "low",
        )
        missing = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Review action submits a decision",
                    candidate_location="html",
                    status="missing",
                    explanation="Submit action has no handler",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        clear = missing.model_copy(deep=True)
        clear.coverage[0].status = "covered"
        reviewer = AsyncMock(
            side_effect=[
                QualityReviewError(missing),
                _agent_result(clear, "review"),
            ]
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(initial, "initial"),
            _agent_result(
                PrototypeApplicationRevision(
                    html_sha256=hashlib.sha256(initial.html.encode()).hexdigest(),
                    edits=[HtmlEdit(old_text="<html", new_text="<not-html")],
                ),
                "broken",
            ),
        ]
        storage = MemoryArtifactStorage()

        def check(value):
            validate_document(value.html, require_review_controls=False)

        with patch("core.v1.services.prototype.draft_cache.review_artifact", reviewer):
            with self.assertRaises(ProviderUnavailableError):
                await reviewed_draft(
                    provider,
                    request,
                    check,
                    "Interactions",
                    [],
                    None,
                    storage,
                    max_attempts=2,
                )
            resumed = AsyncMock()
            resumed.generate.return_value = _agent_result(
                PrototypeApplicationRevision(
                    html_sha256=hashlib.sha256(broken.html.encode()).hexdigest(),
                    edits=[HtmlEdit(old_text="<not-html", new_text="<html")],
                ),
                "fixed",
            )
            result = await reviewed_draft(
                resumed,
                request,
                check,
                "Interactions",
                [],
                None,
                storage,
            )
        self.assertEqual(result, initial)
        repair_text = "\n".join(
            m.text for m in resumed.generate.call_args.args[0].messages
        )
        self.assertEqual(repair_text.count(broken.model_dump_json()), 1)
        self.assertNotIn("corrected complete replacement", repair_text)
        self.assertIn("Submit action has no handler", repair_text)
        self.assertIn("Missing tags: html", repair_text)
        audit_text = "\n".join(m.text for m in reviewer.call_args.args[1].messages)
        self.assertIn("Earlier checks", audit_text)
        self.assertIn("Submit action has no handler", audit_text)
        self.assertIn("Missing tags: html", audit_text)
        self.assertNotIn(broken.model_dump_json(), audit_text)

    def test_unchanged_html_revision_still_requires_the_current_hash(self):
        candidate = application_output()
        revision = PrototypeApplicationRevision(
            html_sha256=hashlib.sha256(candidate.html.encode()).hexdigest(),
            edits=[],
        )
        self.assertEqual(apply_revision(candidate, revision), candidate)
        with self.assertRaises(ProviderUnavailableError):
            apply_revision(
                candidate, revision.model_copy(update={"html_sha256": "0" * 64})
            )

    def test_html_edits_reject_stale_and_ambiguous_anchors_without_partial_changes(
        self,
    ):
        initial = application_output()
        digest = hashlib.sha256(initial.html.encode()).hexdigest()
        changed = apply_revision(
            initial,
            PrototypeApplicationRevision(
                html_sha256=digest,
                edits=[HtmlEdit(old_text="</body>", new_text="<p>Revised</p></body>")],
            ),
        )
        self.assertIn("<p>Revised</p>", changed.html)
        self.assertNotIn("<p>Revised</p>", initial.html)
        for revision in (
            PrototypeApplicationRevision(
                html_sha256="0" * 64,
                edits=[HtmlEdit(old_text="</body>", new_text="changed")],
            ),
            PrototypeApplicationRevision(
                html_sha256=digest,
                edits=[
                    HtmlEdit(old_text="</body>", new_text="<p>First edit</p></body>"),
                    HtmlEdit(old_text="absent anchor", new_text="changed"),
                ],
            ),
            PrototypeApplicationRevision(
                html_sha256=digest, edits=[HtmlEdit(old_text="<", new_text="changed")]
            ),
        ):
            with self.assertRaises(ProviderUnavailableError):
                apply_revision(initial, revision)
        self.assertNotIn("First edit", initial.html)

    async def test_review_budget_can_be_extended_for_complex_obligations(self):
        from core.v1.services.agents.runtime.contracts import AIRequest
        from core.v1.services.prototype.draft_cache import reviewed_draft
        from core.v1.services.prototype.schemas import PrototypePlan
        from core.v1.services.prototype.validation import validate_plan
        from utils.v1.errors import ProviderUnavailableError

        broken = prototype_plan()
        broken.coverage[0].screen_ids = []
        provider = LifecycleProvider([_agent_result(broken, str(i)) for i in range(5)])
        request = AIRequest(
            system_instruction="Prototype fixture",
            messages=(),
            sources=(),
            response_schema=PrototypePlan,
            model="fixture",
            prompt_version="fixture",
            max_output_tokens=None,
            thinking_level="low",
        )
        with self.assertRaises(ProviderUnavailableError):
            await reviewed_draft(
                provider,
                request,
                lambda value: validate_plan(value, {"REQ-001"}),
                "coverage",
                [],
                None,
                max_attempts=5,
            )
        self.assertEqual(len(provider.requests), 5)

    async def test_exhausted_draft_resumes_with_last_rejected_candidate_and_feedback(
        self,
    ):
        from core.v1.services.agents.runtime.contracts import AIRequest
        from core.v1.services.prototype.draft_cache import reviewed_draft
        from core.v1.services.prototype.schemas import PrototypePlan
        from core.v1.services.prototype.validation import validate_plan
        from utils.v1.errors import ProviderUnavailableError

        storage = MemoryArtifactStorage()
        broken = prototype_plan()
        broken.coverage[0].screen_ids = []
        request = AIRequest(
            system_instruction="Prototype fixture",
            messages=(),
            sources=(),
            response_schema=PrototypePlan,
            model="fixture",
            prompt_version="fixture",
            max_output_tokens=None,
            thinking_level="low",
        )
        failing = LifecycleProvider([_agent_result(broken, str(i)) for i in range(3)])
        with self.assertRaises(ProviderUnavailableError):
            await reviewed_draft(
                failing,
                request,
                lambda p: validate_plan(p, {"REQ-001"}),
                "coverage",
                [],
                None,
                storage,
            )
        # Every retry preserves the original instructions and only the latest
        # rejected candidate; earlier failed HTML must not grow the context.
        self.assertEqual([len(r.messages) for r in failing.requests], [0, 2, 2])
        recovered = LifecycleProvider([_agent_result(prototype_plan(), "fixed")])
        await reviewed_draft(
            recovered,
            request,
            lambda p: validate_plan(p, {"REQ-001"}),
            "coverage",
            [],
            None,
            storage,
        )
        self.assertIn("Continue repairing", recovered.requests[0].messages[-1].text)
        self.assertEqual(recovered.requests[0].messages[-2].role, "assistant")
        self.assertFalse(any(key.endswith(".repair.json") for key in storage.values))
        import json

        report = json.loads(
            next(
                value
                for key, value in storage.values.items()
                if key.endswith(".feedback.json")
            )
        )
        self.assertEqual(report["rejected_candidates"], 3)

    async def test_headless_brief_skips_html_generation_and_exports_review_notice(self):
        from core.v1.services.prototype.preview import render_preview

        identifier = uuid4()
        plan = prototype_plan()
        plan.screens = []
        plan.journeys = []
        plan.criterion_coverage = []
        plan.coverage[0].disposition = "no_ui"
        plan.coverage[0].screen_ids = []
        plan.coverage[0].rationale = "Background processing only; no human interface."
        provider = LifecycleProvider([_agent_result(plan, "no-ui")])
        evidence = ApprovedEvidence(
            system_version_id=uuid4(),
            artifact_id=identifier,
            object_id=identifier,
            checksum_sha256="fixture",
            fingerprint="headless",
            classification=ArtifactClassification.INTERNAL,
            source=AISource(
                artifact_id=identifier,
                display_name="headless.md",
                category="requirement_baseline",
                media_type="text/markdown",
                content="# REQ-001\nBackground processing only; no UI.",
            ),
            review_messages=(),
            prior=None,
        )
        result = await draft_prototype(provider, evidence)
        self.assertIsNone(result.output.application)
        self.assertEqual(len(provider.requests), 1)
        html = render_preview(result.output)
        self.assertIn("No user interface required", html)
        self.assertNotIn("<iframe", html)

    async def test_reviewed_screens_are_reused_but_feedback_changes_cache_identity(
        self,
    ):
        identifier = uuid4()
        source = "# REQ-001\nReview permission before contacting a lead."
        evidence = ApprovedEvidence(
            system_version_id=uuid4(),
            artifact_id=identifier,
            object_id=identifier,
            checksum_sha256=hashlib.sha256(source.encode()).hexdigest(),
            classification=ArtifactClassification.INTERNAL,
            fingerprint="fixture",
            source=AISource(
                artifact_id=identifier,
                display_name="requirements.md",
                category="requirement_baseline",
                media_type="text/markdown",
                content=source,
            ),
            review_messages=(),
            prior=None,
        )
        provider = LifecycleProvider(
            [
                _agent_result(prototype_plan(), "a"),
                _agent_result(application_output(), "b"),
            ]
        )
        storage = MemoryArtifactStorage()
        first = await draft_prototype(provider, evidence, storage=storage)
        self.assertIsNotNone(first.output.application)
        self.assertEqual(first.output.screens, [])
        self.assertEqual(len(provider.requests), 2)
        cached_provider = LifecycleProvider([])
        cached = await draft_prototype(cached_provider, evidence, storage=storage)
        self.assertEqual(cached.output, first.output)
        self.assertEqual(cached_provider.requests, [])
        self.assertEqual(cached.input_token_count, 0)
        revised = replace(
            evidence,
            review_messages=(
                AIMessage(role="user", text="Rename this screen to Permission review."),
            ),
        )
        provider = LifecycleProvider(
            [
                _agent_result(prototype_plan("Permission review"), "a"),
                _agent_result(application_output("Permission review"), "b"),
            ]
        )
        result = await draft_prototype(provider, revised, storage=storage)
        self.assertEqual(result.output.plan.title, "Permission review")
        self.assertGreater(len(provider.requests), 0)

    async def test_invalid_inventory_is_repaired_before_html_is_generated(self):
        from core.v1.services.agents.runtime.contracts import AIRequest
        from core.v1.services.prototype.draft_cache import reviewed_draft
        from core.v1.services.prototype.schemas import PrototypePlan
        from core.v1.services.prototype.validation import validate_plan

        invalid = prototype_plan()
        invalid.coverage[0].screen_ids = []
        provider = LifecycleProvider(
            [_agent_result(invalid, "a"), _agent_result(prototype_plan(), "b")]
        )
        request = AIRequest(
            system_instruction="Prototype fixture",
            messages=(),
            sources=(),
            response_schema=PrototypePlan,
            model="fixture",
            prompt_version="fixture",
            max_output_tokens=None,
            thinking_level="low",
        )
        result = await reviewed_draft(
            provider,
            request,
            lambda value: validate_plan(value, {"REQ-001"}),
            "coverage",
            [],
            None,
        )
        self.assertEqual(result, prototype_plan())
        self.assertTrue(
            any(
                "corrected complete replacement" in message.text
                for current in provider.requests
                for message in current.messages
            )
        )
