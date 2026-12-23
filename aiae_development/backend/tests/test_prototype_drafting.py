"""Check reviewed draft reuse and prompt-based repair without a live AI provider."""

import hashlib
import json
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
from core.v1.services.prototype.browser_review import verify_rendered_navigation
from core.v1.services.prototype.draft_cache import (
    _current_review_feedback,
    reviewed_draft,
)
from core.v1.services.prototype.drafting import draft_prototype
from core.v1.services.prototype.schemas import (
    PrototypeApplication,
    PrototypeBrowserCheck,
    PrototypePlan,
)
from core.v1.services.prototype.validation import invalid, validate_document
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.prototype_fixture import application_output, prototype_plan
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ConflictError, ProviderUnavailableError


class PrototypeDraftingTests(unittest.IsolatedAsyncioTestCase):
    async def test_browser_receipt_reuses_only_identical_successful_checks(self):
        storage = MemoryArtifactStorage()
        image = "sha256:" + "a" * 64
        options = dict(storage=storage, cache_scope="project", browser_image=image)
        html = "<section>Business preview</section>"
        transitions = [("SCR-001", "SCR-002")]
        with patch(
            "core.v1.services.prototype.browser_review.run_container",
            new_callable=AsyncMock,
        ) as run:
            run.side_effect = [
                (2, False, "Missing action"),
                (0, False, ""),
                (0, False, ""),
                (0, False, ""),
            ]
            with self.assertRaises(ProviderUnavailableError):
                await verify_rendered_navigation(html, transitions, **options)
            await verify_rendered_navigation(html, transitions, **options)
            await verify_rendered_navigation(html, transitions, **options)
            self.assertEqual(run.await_count, 2)
            await verify_rendered_navigation(html, [("SCR-001", "SCR-003")], **options)
            await verify_rendered_navigation(
                html, transitions, **{**options, "browser_image": "sha256:" + "b" * 64}
            )
            self.assertEqual(run.await_count, 4)

    async def test_new_complete_review_replaces_resolved_findings_in_repair_prompt(
        self,
    ):
        candidate = prototype_plan()
        request = AIRequest(
            "Plan the prototype", (), (), PrototypePlan, "fake", "v1", "low"
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(candidate, "d")

        def rejected(issue):
            return QualityReviewError(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence="Approved journey",
                            candidate_location="screens",
                            status="covered",
                            explanation="Journey is present.",
                        )
                    ],
                    decision_checks=[],
                    findings=[
                        dict(
                            location="screens",
                            issue=issue,
                            evidence="Approved journey",
                            correction="Update the named action.",
                            severity="material",
                            confidence="high",
                        )
                    ],
                )
            )

        with patch(
            "core.v1.services.prototype.draft_cache.review_artifact",
            side_effect=[
                rejected("Missing first action"),
                rejected("Missing second action"),
                _agent_result(candidate, "q"),
            ],
        ):
            await reviewed_draft(provider, request, lambda _: None, "Review", [], None)
        messages = provider.generate.call_args.args[0].messages
        self.assertTrue(any("Missing second action" in m.text for m in messages))
        self.assertFalse(any("Missing first action" in m.text for m in messages))

    async def test_business_checks_run_even_without_unverified_links(self):
        identifier = uuid4()
        source = "# REQ-001\nReview permission before contacting a lead."
        original = AISource(
            uuid4(), "brief.md", "general_document", "text/markdown", "Review consent."
        )
        evidence = ApprovedEvidence(
            system_version_id=uuid4(),
            artifact_id=identifier,
            object_id=identifier,
            checksum_sha256=hashlib.sha256(source.encode()).hexdigest(),
            classification=ArtifactClassification.INTERNAL,
            fingerprint="business-checks-fixture",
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
        plan = prototype_plan()
        plan.browser_checks = [
            PrototypeBrowserCheck.model_validate(
                {
                    "title": "Save a decision",
                    "steps": [
                        {"action": "click", "selector": "#save"},
                        {
                            "action": "text",
                            "selector": "#result",
                            "value": "Decision saved",
                        },
                    ],
                }
            )
        ]
        provider = LifecycleProvider(
            [_agent_result(plan, "plan"), _agent_result(application_output(), "html")]
        )
        with (
            patch(
                "core.v1.services.prototype.drafting.prepare_prototype_browser",
                return_value="browser",
            ),
            patch(
                "core.v1.services.prototype.browser_review._run_probe",
                return_value=(0, ""),
            ) as probe,
            patch.object(provider, "generate", wraps=provider.generate) as generate,
        ):
            await draft_prototype(provider, evidence, source_documents=(original,))

        payload = probe.await_args.args[0]
        self.assertEqual(payload["transitions"], [])
        self.assertEqual(payload["checks"], [plan.browser_checks[0].model_dump()])
        for call in generate.await_args_list:
            self.assertIn(original, call.args[0].sources)
        self.assertIn(
            '"business_checks": ["Save a decision"]',
            next(
                s.content
                for s in generate.await_args.args[0].sources
                if s.category == "prototype_browser_evidence"
            ),
        )

    async def test_repeated_rejection_regenerates_from_approved_inputs(self):
        draft = application_output()
        unchanged = PrototypeApplicationRevision(
            html_sha256=hashlib.sha256(draft.html.encode()).hexdigest(),
            edits=[],
        )
        replacement = draft.model_copy(
            update={"html": draft.html.replace("</body>", "<p>Corrected</p></body>")}
        )
        request = AIRequest(
            "Prototype", (), (), PrototypeApplication, "fixture", "v1", "low"
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(draft, "draft"),
            _agent_result(unchanged, "same"),
            _agent_result(replacement, "replacement"),
        ]

        def check(candidate):
            if candidate == draft:
                invalid("The confirmation must remain visible after saving.")

        result = await reviewed_draft(provider, request, check, None, [], None)

        self.assertEqual(result, replacement)
        latest = provider.generate.await_args.args[0]
        self.assertIs(latest.response_schema, PrototypeApplication)
        self.assertEqual([message.role for message in latest.messages], ["user"])
        self.assertIn("confirmation must remain visible", latest.messages[0].text)

    async def test_located_syntax_repair_uses_only_the_saved_html_and_diagnostic(self):
        app = application_output()
        repair = PrototypeApplicationRevision(
            html_sha256=hashlib.sha256(app.html.encode()).hexdigest(),
            edits=[HtmlEdit(old_text="</body>", new_text="<p>Repaired</p></body>")],
        )
        source = AISource(
            uuid4(),
            "approved.md",
            "requirement_baseline",
            "text/plain",
            "Approved flow",
        )
        request = AIRequest(
            "Prototype", (), (source,), PrototypeApplication, "fixture", "v1", "low"
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(app, "draft"),
            _agent_result(repair, "repair"),
        ]
        diagnostic = (
            "The browser could not parse the preview JavaScript. "
            "Check inline script 1, line 1, column 39."
        )

        def check(candidate):
            if candidate == app:
                invalid(diagnostic)

        result = await reviewed_draft(provider, request, check, None, [], None)

        repair_request = provider.generate.call_args.args[0]
        self.assertEqual(result, apply_revision(app, repair))
        self.assertEqual(repair_request.sources, ())
        self.assertIn(diagnostic, repair_request.messages[-2].text)

    async def test_browser_conflict_keeps_the_exact_draft_for_revalidation(self):
        app = application_output()
        request = AIRequest(
            "Prototype", (), (), PrototypeApplication, "fixture", "v1", "low"
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(app, "application")
        storage = MemoryArtifactStorage()
        check = AsyncMock(
            side_effect=[ConflictError("Browser unavailable"), None, None]
        )

        with self.assertRaises(ConflictError):
            await reviewed_draft(provider, request, check, None, [], None, storage)
        result = await reviewed_draft(provider, request, check, None, [], None, storage)

        self.assertEqual(result, app)
        self.assertEqual(provider.generate.await_count, 1)

    async def test_browser_journey_repair_uses_reviewed_plan_and_rechecks_evidence(
        self,
    ):
        app = application_output()
        revision = PrototypeApplicationRevision(
            html_sha256=hashlib.sha256(app.html.encode()).hexdigest(),
            edits=[HtmlEdit(old_text="</body>", new_text="<p>Repaired</p></body>")],
        )
        plan = AISource(
            uuid4(), "plan.json", "prototype_screen_plan", "application/json", "{}"
        )
        baseline = replace(plan, artifact_id=uuid4(), category="requirement_baseline")
        request = AIRequest(
            "Prototype",
            (),
            (baseline, plan),
            PrototypeApplication,
            "fixture",
            "v1",
            "low",
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(app, "draft"),
            _agent_result(revision, "repair"),
        ]

        def check(candidate):
            if candidate == app:
                invalid("The sample sign-in journey did not reach its next screens.")

        with patch("core.v1.services.prototype.draft_cache.review_artifact") as review:
            result = await reviewed_draft(provider, request, check, "Review", [], None)

        self.assertEqual(result, apply_revision(app, revision))
        self.assertEqual(provider.generate.call_args.args[0].sources, (plan,))
        self.assertEqual(review.call_args.args[1].sources, (baseline, plan))

    async def test_scoped_prototype_review_starts_with_an_edit_of_the_prior_html(self):
        app = application_output()
        comment = AIMessage("user", "Make only the mobile layout change in SCR-001.")
        request = AIRequest(
            "Prototype",
            (comment,),
            (),
            PrototypeApplication,
            "fixture",
            "v1",
            "low",
        )
        revision = PrototypeApplicationRevision(
            html_sha256=hashlib.sha256(app.html.encode()).hexdigest(),
            edits=[
                HtmlEdit(old_text="</style>", new_text="form{flex-wrap:wrap}</style>")
            ],
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(revision, "scope-edit")
        storage = MemoryArtifactStorage()

        def check(output):
            validate_document(output.html, require_review_controls=False)

        for _ in range(2):
            result = await reviewed_draft(
                provider,
                request,
                check,
                None,
                [],
                None,
                storage,
                initial_candidate=app,
                review_messages=(comment,),
            )
            self.assertEqual(result, apply_revision(app, revision))
        self.assertIs(
            provider.generate.call_args.args[0].response_schema,
            PrototypeApplicationRevision,
        )
        self.assertEqual(provider.generate.await_count, 1)

    def test_prototype_repair_uses_open_findings_and_the_latest_structural_failure(
        self,
    ):
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Unrelated covered behavior",
                    candidate_location="Saved views",
                    status="covered",
                    explanation="Previous checks passed.",
                )
            ],
            decision_checks=[],
            findings=[
                dict(
                    location="saveReminderPref",
                    issue="The reminder choice is lost.",
                    evidence="The save handler only renders a message.",
                    correction="Save the preference on the active user record.",
                    severity="material",
                    confidence="high",
                )
            ],
        ).model_dump_json()
        prior = ["Resolved sign-in failure", review]
        open_findings = (
            "saveReminderPref: The reminder choice is lost.\n"
            "Save the preference on the active user record."
        )
        self.assertEqual(_current_review_feedback(prior), [open_findings])
        self.assertEqual(
            _current_review_feedback([*prior, "HTML patch requires a unique anchor."]),
            [open_findings, "HTML patch requires a unique anchor."],
        )

    async def test_truncated_application_is_regenerated_not_patched(self):
        app = application_output()
        broken = app.model_copy(
            update={"html": app.html.split("<body", 1)[0] + "<body><header class="}
        )
        request = AIRequest(
            "Prototype", (), (), PrototypeApplication, "fixture", "fixture", "low"
        )

        def check(output):
            validate_document(output.html, require_review_controls=False)

        for resume in (False, True):
            with self.subTest(resume=resume):
                storage = MemoryArtifactStorage()
                provider = AsyncMock()
                if resume:
                    provider.generate.return_value = _agent_result(broken, "draft")
                    with self.assertRaises(ProviderUnavailableError):
                        await reviewed_draft(
                            provider,
                            request,
                            check,
                            None,
                            [],
                            None,
                            storage,
                            max_attempts=1,
                        )
                    provider.reset_mock()
                    provider.generate.side_effect = [_agent_result(app, "replacement")]
                else:
                    provider.generate.side_effect = [
                        _agent_result(broken, "draft"),
                        _agent_result(app, "replacement"),
                    ]
                result = await reviewed_draft(
                    provider, request, check, None, [], None, storage, max_attempts=2
                )
                self.assertEqual(result, app)
                replacement = provider.generate.call_args.args[0]
                self.assertIs(replacement.response_schema, PrototypeApplication)
                self.assertFalse(
                    any(broken.html in message.text for message in replacement.messages)
                )
                self.assertFalse(
                    any(key.endswith(".repair.json") for key in storage.values)
                )

    async def test_invalid_anchor_falls_back_to_document_and_still_validates(self):
        app = application_output()
        request = AIRequest(
            "Prototype", (), (), PrototypeApplication, "fixture", "fixture", "low"
        )
        provider = AsyncMock()
        bad_patch = PrototypeApplicationRevision(
            html_sha256=hashlib.sha256(app.html.encode()).hexdigest(),
            edits=[HtmlEdit(old_text="no such anchor", new_text="replacement")],
        )
        updated = app.model_copy(
            update={"html": app.html.replace("</body>", "<p>Fixed</p></body>")}
        )
        provider.generate.side_effect = [
            _agent_result(bad_patch, "patch"),
            _agent_result(updated, "replacement"),
        ]
        seen = []

        def check(value):
            seen.append(value)
            if value == app:
                invalid("The first screen needs a visible result.")
            validate_document(value.html, require_review_controls=False)

        result = await reviewed_draft(
            provider,
            request,
            check,
            None,
            [],
            None,
            max_attempts=2,
            initial_candidate=app,
        )
        self.assertEqual(result, updated)
        self.assertEqual(seen, [app, updated])
        self.assertEqual(
            [
                call.args[0].response_schema
                for call in provider.generate.await_args_list
            ],
            [PrototypeApplicationRevision, PrototypeApplication],
        )
        self.assertIn(
            "visible result", provider.generate.call_args.args[0].messages[-1].text
        )

    async def test_last_attempt_replacement_still_requires_review_and_can_resume(self):
        app = application_output()
        request = AIRequest(
            "Prototype", (), (), PrototypeApplication, "fixture", "fixture", "low"
        )
        updated = app.model_copy(
            update={"html": app.html.replace("</body>", "<p>Fixed</p></body>")}
        )
        bad_patch = PrototypeApplicationRevision(html_sha256="0" * 64, edits=[])
        storage = MemoryArtifactStorage()
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(bad_patch, "stale"),
            _agent_result(updated, "replacement"),
        ]

        def check(value):
            if value == app:
                invalid("The first screen needs a visible result.")
            validate_document(value.html, require_review_controls=False)

        with (
            patch(
                "core.v1.services.prototype.draft_cache.review_artifact",
                side_effect=ProviderUnavailableError("provider_unavailable"),
            ) as reviewer,
            self.assertRaises(ProviderUnavailableError) as raised,
        ):
            await reviewed_draft(
                provider,
                request,
                check,
                "Review",
                [],
                None,
                storage,
                max_attempts=2,
                initial_candidate=app,
            )
        self.assertEqual(raised.exception.error_code, "provider_unavailable")
        self.assertEqual(reviewer.await_args.args[2], updated)
        self.assertEqual(provider.generate.await_count, 2)
        self.assertTrue(all(k.endswith(".repair.json") for k in storage.values))

        with patch(
            "core.v1.services.prototype.draft_cache.review_artifact",
            return_value=_agent_result(updated, "review"),
        ) as reviewer:
            result = await reviewed_draft(
                provider, request, check, "Review", [], None, storage
            )
        self.assertEqual(result, updated)
        self.assertEqual(reviewer.await_args.args[2], updated)
        self.assertEqual(provider.generate.await_count, 2)

    async def test_static_sign_in_link_still_requires_browser_verification(self):
        identifier = uuid4()
        source = "# REQ-001\nReview permission before contacting a lead."
        evidence = ApprovedEvidence(
            system_version_id=uuid4(),
            artifact_id=identifier,
            object_id=identifier,
            checksum_sha256=hashlib.sha256(source.encode()).hexdigest(),
            classification=ArtifactClassification.INTERNAL,
            fingerprint="entry-fixture",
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
        plan = prototype_plan()
        plan.screens[0].fields[0].name = "password"
        app = application_output()
        blocked = LifecycleProvider([_agent_result(plan, "plan")])
        with (
            patch(
                "core.v1.services.prototype.drafting.prepare_prototype_browser",
                side_effect=ConflictError("The isolated browser is unavailable."),
            ),
            patch.object(blocked, "generate", wraps=blocked.generate) as generate,
            self.assertRaises(ConflictError),
        ):
            await draft_prototype(blocked, evidence)
        self.assertEqual(
            [call.args[0].response_schema for call in generate.await_args_list],
            [PrototypePlan, ArtifactQualityReview],
        )

        provider = LifecycleProvider(
            [_agent_result(plan, "plan"), _agent_result(app, "html")]
        )
        with (
            patch(
                "core.v1.services.prototype.drafting.prepare_prototype_browser",
                return_value="sha256:browser",
            ),
            patch(
                "core.v1.services.prototype.drafting.verify_rendered_navigation",
                new_callable=AsyncMock,
            ) as verify,
            patch.object(provider, "generate", wraps=provider.generate) as generate,
        ):
            await draft_prototype(provider, evidence)
        verify.assert_awaited_once_with(
            app.html,
            [],
            entry_transitions=[("SCR-001", "SCR-002")],
            journeys=[(journey.actor, journey.screen_ids) for journey in plan.journeys],
            browser_image="sha256:browser",
        )
        browser_source = next(
            s
            for s in generate.call_args.args[0].sources
            if s.category == "prototype_browser_evidence"
        )
        report = json.loads(browser_source.content)
        self.assertEqual(
            report["html_sha256"], hashlib.sha256(app.html.encode()).hexdigest()
        )
        self.assertEqual(report["sign_in_journey"], [["SCR-001", "SCR-002"]])

    async def test_recheck_saved_runtime_navigation_before_requesting_a_rewrite(self):
        source_id = uuid4()
        source = "# REQ-001\nReview permission before contacting a lead."
        evidence = ApprovedEvidence(
            system_version_id=uuid4(),
            artifact_id=source_id,
            object_id=source_id,
            checksum_sha256=hashlib.sha256(source.encode()).hexdigest(),
            classification=ArtifactClassification.INTERNAL,
            fingerprint="runtime-control-fixture",
            source=AISource(
                source_id,
                "requirements.md",
                "requirement_baseline",
                "text/markdown",
                source,
            ),
            review_messages=(),
            prior=None,
        )
        rendered = application_output()
        button = '<button data-screen-target="SCR-002">Review</button>'
        rendered.html = rendered.html.replace(button, "").replace(
            "document.querySelectorAll('[data-screen-target]').forEach",
            "document.querySelector('[data-screen-id]').insertAdjacentHTML("
            f"'beforeend', '{button}');"
            "document.querySelectorAll('[data-screen-target]').forEach",
        )
        storage = MemoryArtifactStorage()
        provider = AsyncMock()
        fake = LifecycleProvider(
            [_agent_result(prototype_plan(), "plan"), _agent_result(rendered, "html")]
        )

        async def generate_then_stop(request):
            if request.response_schema is PrototypeApplicationRevision:
                raise ProviderUnavailableError("provider_unavailable")
            return await fake.generate(request)

        provider.generate.side_effect = generate_then_stop
        with (
            patch(
                "core.v1.services.prototype.drafting.verify_rendered_navigation",
                side_effect=lambda *_, **__: invalid(
                    "Put the real button or link for each listed action "
                    "inside its initial HTML."
                ),
            ),
            self.assertRaises(ProviderUnavailableError),
        ):
            await draft_prototype(provider, evidence, storage=storage)
        self.assertTrue(any(key.endswith(".repair.json") for key in storage.values))

        resumed = AsyncMock()
        resumed.generate.side_effect = LifecycleProvider([]).generate
        with patch(
            "core.v1.services.prototype.drafting.verify_rendered_navigation",
            new_callable=AsyncMock,
        ) as verify:
            result = await draft_prototype(resumed, evidence, storage=storage)
        verify.assert_awaited_once_with(
            rendered.html,
            [("SCR-001", "SCR-002")],
            storage=storage,
            cache_scope=str(evidence.artifact_id),
        )
        resumed.generate.assert_awaited_once()
        self.assertIs(
            resumed.generate.call_args.args[0].response_schema, ArtifactQualityReview
        )
        self.assertEqual(result.output.application, rendered)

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
        for changed in (
            "none",
            "qa",
            "requirements",
            "data",
            "whole-prototype",
            "revalidate",
        ):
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
                elif changed == "revalidate":
                    current = replace(current, object_id=uuid4(), revalidate_prior=True)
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
                    self.assertEqual(
                        len(provider.requests), 0 if changed == "revalidate" else 1
                    )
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
            "Generate HTML", (), (), PrototypeApplication, "fixture", "v1", "low"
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
            "Generate HTML", (), (), PrototypeApplication, "fixture", "v1", "low"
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

    async def test_semantic_checkpoint_repairs_only_its_exact_rejected_application(
        self,
    ):
        app = application_output()
        revised = app.model_copy(
            update={"html": app.html.replace("</body>", "<p>Done</p></body>")}
        )
        request = AIRequest(
            "Prototype", (), (), PrototypeApplication, "fixture", "v1", "low"
        )
        provider = LifecycleProvider(
            [_agent_result(app, "a"), _agent_result(revised, "b")]
        )
        storage = MemoryArtifactStorage()
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Submission confirmation",
                    candidate_location="html",
                    status="missing",
                    explanation="Confirmation is absent.",
                )
            ],
            decision_checks=[],
            findings=[
                dict(
                    location="html",
                    issue="Confirmation is absent.",
                    evidence="Confirm submission.",
                    correction="Show a confirmation after submission.",
                    severity="material",
                    confidence="high",
                )
            ],
        )

        async def draft(request=request, store=storage, stage="prototype"):
            return await reviewed_draft(
                provider,
                request,
                lambda _: None,
                "Review HTML",
                [],
                None,
                store,
                max_attempts=1,
                stage=stage,
            )

        with patch(
            "core.v1.services.prototype.draft_cache.review_artifact",
            side_effect=[QualityReviewError(review), _agent_result({}, "r")],
        ) as reviewer:
            with self.assertRaises(QualityReviewError) as first:
                await draft()
            self.assertTrue(first.exception.recoverable_response)
            (saved,) = storage.values.values()
            self.assertEqual(
                json.loads(saved)["candidate"], app.model_dump(mode="json")
            )
            self.assertFalse(json.loads(saved)["pending_review"])
            self.assertEqual(await draft(), revised)
            self.assertEqual(await draft(), revised)
            self.assertEqual(reviewer.await_count, 2)
        self.assertEqual(
            [item.response_schema for item in provider.requests],
            [PrototypeApplication, PrototypeApplicationRevision],
        )
        self.assertIn(
            "Show a confirmation",
            provider.requests[-1].messages[-1].text
            + provider.requests[-1].messages[-2].text,
        )

        for context, store, stage in [
            (replace(request, prompt_version="v2"), storage, "prototype"),
            (request, None, "prototype"),
            (request, MemoryArtifactStorage(), "synthetic_data"),
        ]:
            with self.subTest(
                stage=stage, version=context.prompt_version, stored=store is not None
            ):
                provider.results.append(_agent_result(app, "x"))
                with (
                    patch(
                        "core.v1.services.prototype.draft_cache.review_artifact",
                        side_effect=QualityReviewError(review),
                    ),
                    self.assertRaises(QualityReviewError) as failure,
                ):
                    await draft(context, store, stage)
                self.assertIs(
                    provider.requests[-1].response_schema, PrototypeApplication
                )
                self.assertEqual(
                    failure.exception.recoverable_response,
                    context.prompt_version == "v2",
                )

        for unreadable in [None, {"candidate": {"html": "different"}}]:
            provider.results.append(_agent_result(app, "x"))
            with (
                patch(
                    "core.v1.services.prototype.draft_cache.read_json",
                    return_value=unreadable,
                ),
                patch(
                    "core.v1.services.prototype.draft_cache.review_artifact",
                    side_effect=QualityReviewError(review),
                ),
            ):
                with self.assertRaises(QualityReviewError) as failure:
                    await draft(store=MemoryArtifactStorage())
                self.assertFalse(failure.exception.recoverable_response)

    async def test_review_timeout_resumes_review_of_the_validated_draft(self):
        candidate = application_output()
        request = AIRequest(
            "Generate HTML", (), (), PrototypeApplication, "fixture", "v1", "low"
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
        self.assertEqual(repair_text.count(broken.html), 1)
        self.assertNotIn("corrected complete replacement", repair_text)
        self.assertIn("Submit action has no handler", repair_text)
        self.assertIn("Missing tags: html", repair_text)
        audit_text = "\n".join(m.text for m in reviewer.call_args.args[1].messages)
        self.assertIn("Earlier checks", audit_text)
        self.assertIn("Submit action has no handler", audit_text)
        self.assertIn("Missing tags: html", audit_text)
        self.assertNotIn(broken.html, audit_text)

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

    async def test_exhausted_draft_resumes_with_findings_and_clean_generation(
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
        # The first repair sees the rejected draft; a repeat uses findings alone.
        self.assertEqual([len(r.messages) for r in failing.requests], [0, 2, 1])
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
        self.assertIn(
            "Produce a fresh complete", recovered.requests[0].messages[-1].text
        )
        self.assertEqual(
            [item.role for item in recovered.requests[0].messages], ["user"]
        )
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
                content=(
                    "# REQ-001\nBackground processing only; no UI.\n"
                    "For example, the register records request REQ-1001."
                ),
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
