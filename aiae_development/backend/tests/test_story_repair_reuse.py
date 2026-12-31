"""Protect cache identities and owner boundaries across repeated story repairs."""

import hashlib
import json
from dataclasses import replace
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIMessage, AISource
from core.v1.services.agents.runtime.quality_review_models import IndexedReview
from core.v1.services.lifecycle.evidence_index import index_source
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence, PriorEvidence
from core.v1.services.lifecycle.review_draft import RECHECK_REQUIREMENTS
from core.v1.services.requirements import generation_service as generation
from core.v1.services.requirements.story_generation import (
    ScenarioRecheck,
    StoryAppendPatch,
    StoryCounterexamples,
    StoryDetailPatch,
    detail_patch_targets,
)
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result, requirements_result
from tests.test_story_detail_patch import FIRST, SECOND, review
from utils.v1.enum import ArtifactClassification


class StoryRepairReuseTests(IsolatedAsyncioTestCase):
    async def test_legacy_held_baseline_gets_one_full_indexed_review(self):
        context = AISource(
            uuid4(), "context.md", "context_package", "text/markdown", "Review consent."
        )
        evidence = ApprovedEvidence(
            uuid4(),
            context.artifact_id,
            uuid4(),
            "context",
            ArtifactClassification.INTERNAL,
            "context",
            context,
            (AIMessage("user", RECHECK_REQUIREMENTS),),
            None,
        )
        previous = requirements_result(context.artifact_id)
        first = previous.output.requirements[0]
        second = first.model_copy(deep=True)
        second.requirement_id = "REQ-002"
        second.title = "Release after consent"
        for row in second.acceptance_scenarios:
            row.scenario_id = row.scenario_id.replace("REQ-001", "REQ-002")
            row.then = ("Compare with the approved permission. " * 120).strip()
        previous.output.requirements.append(second)
        text = generation.RequirementsRenderer.requirements(
            previous.output, evidence
        ).markdown
        artifact = uuid4()
        prior = PriorEvidence(
            artifact,
            uuid4(),
            "old",
            evidence.classification,
            AISource(
                artifact, "req.md", "prior_requirement_baseline", "text/markdown", text
            ),
        )
        session = AsyncMock()
        session.execute.return_value = []
        session.scalar.return_value = json.dumps(
            dict(
                review_status="needs_revision",
                review_incomplete=False,
                review_findings=[
                    dict(item_key="REQ-002", correction="Verify permission.")
                ],
            )
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            IndexedReview(
                matches=[
                    dict(evidence="REQ-001", ref="P0"),
                    dict(evidence="REQ-002", ref="P1"),
                ],
                gaps=[],
                decision_checks=[],
            ),
            "check",
        )
        with patch.object(
            generation, "revise_stories", return_value=previous
        ) as revise:
            _, final, _, _ = await generation.RequirementsGenerationService._compose(
                uuid4(),
                uuid4(),
                provider,
                MemoryArtifactStorage(),
                uuid4(),
                replace(evidence, prior=prior),
                generation.REQUIREMENTS_SPEC,
                session=session,
            )
        revise.assert_awaited_once()
        self.assertIn("Verify permission.", str(revise.await_args.args[3]))
        provider.generate.assert_awaited_once()
        sent = provider.generate.await_args.args[0]
        self.assertIs(sent.response_schema, IndexedReview)
        self.assertEqual(
            [
                s["requirement_id"]
                for s in json.loads(sent.sources[-1].content)["requirements"]
            ],
            ["REQ-001", "REQ-002"],
        )
        self.assertEqual(final.output, previous.output)
        # A historical draft with manual formatting still reaches the full
        # writer intact, then undergoes the same independent evidence review.
        raw = text.replace("## Evidence Source", "## References")
        manual = replace(prior, source=replace(prior.source, content=raw))
        provider.generate.reset_mock()
        provider.generate.side_effect = [previous, provider.generate.return_value]
        edit = AIMessage("user", "Update the consent rule across both stories.")
        with patch.object(generation, "_published_rejection") as saved:
            _, result, _, _ = await generation.RequirementsGenerationService._compose(
                uuid4(),
                uuid4(),
                provider,
                MemoryArtifactStorage(),
                uuid4(),
                replace(
                    evidence,
                    prior=manual,
                    review_messages=(*evidence.review_messages, edit),
                ),
                generation.REQUIREMENTS_SPEC,
                session=session,
            )
        saved.assert_not_awaited()
        writer, checker = (call.args[0] for call in provider.generate.await_args_list)
        self.assertEqual(writer.sources[-1].content, raw)
        self.assertEqual(writer.sources[-1].category, "revision_reference")
        self.assertIn(edit, writer.messages)
        self.assertIn(edit, checker.messages)
        self.assertIs(checker.response_schema, IndexedReview)
        self.assertEqual(result.output, previous.output)

    async def test_recheck_of_preview_after_indexing_only_appends_missing_examples(
        self,
    ):
        storage = MemoryArtifactStorage()
        provider = AsyncMock()
        system, conversation, version, artifact = (uuid4() for _ in range(4))
        source = AISource(
            uuid4(), "context.md", "context_package", "text/markdown", "Review consent."
        )
        checksum = hashlib.sha256(source.content.encode()).hexdigest()
        preview = ApprovedEvidence(
            version,
            source.artifact_id,
            uuid4(),
            checksum,
            ArtifactClassification.INTERNAL,
            checksum,
            source,
            (),
            None,
        )
        before = requirements_result(source.artifact_id).output
        for number in (2, 3):
            story = before.requirements[0].model_copy(deep=True)
            story.requirement_id = f"REQ-{number:03}"
            for row in story.acceptance_scenarios:
                row.scenario_id = row.scenario_id.replace(
                    "REQ-001", story.requirement_id
                )
            before.requirements.append(story)
        # A multiline field cannot be parsed losslessly from the rendered text.
        before.requirements[2].description += "\nPreserve the history."
        text = generation.RequirementsRenderer.requirements(before, preview).markdown
        prior = PriorEvidence(
            artifact,
            uuid4(),
            hashlib.sha256(text.encode()).hexdigest(),
            preview.classification,
            AISource(
                artifact, "req.md", "prior_requirement_baseline", "text/markdown", text
            ),
        )
        gaps = []
        additions = []
        for i, story in enumerate(before.requirements[:2]):
            collection = f"/requirements/{i}/acceptance_scenarios"
            correction = (
                f"Add an acceptance scenario to {collection} for missing consent."
            )
            if i:
                correction = (
                    f"Extend {collection}/0 or add a scenario in {collection}"
                    " for expiry."
                )
            gaps.append(
                dict(
                    item_key=story.requirement_id,
                    location=f"/requirements/{i}/implementation_details/0",
                    correction=correction,
                    issue="Missing scenario proof",
                    evidence=story.title,
                    confidence="high",
                    severity="material",
                    status="missing",
                )
            )
            additions.append(
                dict(
                    requirement_id=story.requirement_id,
                    finding_number=i + 1,
                    title="Consent expired",
                    scenario_type="boundary",
                    coverage_rationale="Check expiry.",
                    given="Consent expires today.",
                    when="The user submits a request.",
                    then="The request is held.",
                )
            )
        rejection = IndexedReview(gaps=gaps, matches=[], decision_checks=[]).expand()
        pending = dict(
            key="preview",
            verified=False,
            feedback=[],
            draft=before.model_dump(mode="json"),
            rejection=rejection.model_dump(mode="json"),
        )
        pending["digest"] = generation._checkpoint_digest(pending)
        identity = generation._held_input_identity(
            preview, provider, system, conversation, ()
        )
        await generation._retain_rejection(
            storage,
            artifact,
            preview.object_id,
            dict(checkpoint=pending, initial_comment_count=0, held_inputs=identity),
            text,
        )
        indexed = await index_source(
            storage, version, source, preview.object_id, checksum
        )
        self.assertIsNotNone(indexed.evidence_index)
        evidence = replace(
            preview,
            prior=prior,
            source=indexed,
            review_messages=(AIMessage("user", RECHECK_REQUIREMENTS),),
        )
        self.assertIsNone(generation.saved_stories(evidence))
        session = AsyncMock()
        session.execute.return_value = []
        session.scalar.return_value = json.dumps(
            dict(
                review_status="needs_revision",
                review_incomplete=False,
                review_findings=gaps,
            )
        )
        provider.generate.side_effect = [
            _agent_result(
                StoryAppendPatch(edits=[], append_scenarios=additions), "patch"
            ),
            _agent_result(
                generation.ArtifactQualityReview(
                    findings=[],
                    decision_checks=[],
                    coverage=[
                        dict(
                            evidence=row.requirement_id,
                            candidate_location=f"/requirements/{i}/description",
                            candidate_quote=row.description,
                            status="covered",
                            explanation="Confirmed.",
                        )
                        for i, row in enumerate(before.requirements)
                    ],
                ),
                "review",
            ),
        ]
        with patch.object(
            generation, "_approved_rule_index", return_value=((1, "Rules", 1),)
        ):
            _, result, _, _ = await generation.RequirementsGenerationService._compose(
                system,
                conversation,
                provider,
                storage,
                uuid4(),
                evidence,
                generation.REQUIREMENTS_SPEC,
                session=session,
            )
        writer, reviewer = (call.args[0] for call in provider.generate.await_args_list)
        self.assertIs(writer.response_schema, StoryAppendPatch)
        self.assertIs(reviewer.response_schema, generation.ArtifactQualityReview)
        self.assertEqual(reviewer.context_rules, ((1, "Rules", 1),))
        self.assertNotIn(before.requirements[2].description, str(writer.messages))
        expected = result.output.model_copy(deep=True)
        for row in expected.requirements[:2]:
            self.assertEqual(row.acceptance_scenarios.pop().title, "Consent expired")
        self.assertEqual(expected, before)

    def test_bound_row_repair_does_not_invalidate_other_field_edits(self):
        baseline = requirements_result(uuid4()).output
        other = baseline.requirements[0].model_copy(deep=True)
        other.requirement_id = "REQ-002"
        for scenario in other.acceptance_scenarios:
            scenario.scenario_id = scenario.scenario_id.replace("REQ-001", "REQ-002")
        baseline.requirements.append(other)
        for path, expected in (
            (SECOND.removesuffix("/detail"), {FIRST: "REQ-001"}),
            ("/requirements/1/acceptance_scenarios/2", {FIRST: "REQ-001"}),
            ("/requirements/1/acceptance_scenarios/222", {}),
            ("/requirements/0/implementation_details/0", {}),
        ):
            with self.subTest(path=path):
                findings = {
                    "REQ-001": review("REQ-001", FIRST, "Correct this rule."),
                    "REQ-002": review("REQ-002", path, "Correct the whole row."),
                }
                self.assertEqual(detail_patch_targets(baseline, findings), expected)

    async def test_worksheet_cache_tracks_only_visible_changes_after_two_repairs(self):
        for case_changed in (False, True):
            with self.subTest(case_changed=case_changed):
                await self._check_worksheet_cache(case_changed)

    async def _check_worksheet_cache(self, case_changed):
        uid, answer = uuid4(), str(uuid4())
        rules = [f"Rule {i}." for i in range(64)]
        rules.append("T09: Action: Withdraw · Expected: Stop.")
        text = (
            "# Context Package\n\n## Rules\n\n"
            + "".join(f"- **Supported:** {row} [source 1]\n" for row in rules)
            + "- **Supported:** Daily. [source 2]\n"
            + f"\n## Source register\n\n- Source: [source 1] [brief | {uid}]\n"
            + f"- Formal answer: [source 2] [Conversation answer | {answer}]"
        )
        note = AIMessage("user", "Keep contact restricted.")
        evidence = SimpleNamespace(
            source=AISource(uid, "ctx", "context_package", "text/markdown", text),
            system_version_id=uuid4(),
            artifact_id=uid,
            fingerprint="approved",
            additional=(),
            prior=None,
            review_messages=(note,),
            generation_messages=(
                AIMessage(
                    "user", "Daily.", decision_records=((answer, "When?", "Daily."),)
                ),
                note,
            ),
        )
        initial = requirements_result(uid)
        first = initial.output.requirements[0]
        for n in (2, 3):
            row = first.model_copy(deep=True)
            row.requirement_id = f"REQ-{n:03}"
            row.title += f" {n}"
            for s in row.acceptance_scenarios:
                s.scenario_id = s.scenario_id.replace("REQ-001", row.requirement_id)
            initial.output.requirements.append(row)
        first.acceptance_scenarios[0].given = "T09 begins."
        target = (
            "/requirements/0/acceptance_scenarios/0/then" if case_changed else FIRST
        )
        initial = replace(
            initial, rule_owners=tuple((i, "REQ-001") for i in range(5, 28))
        )
        provider = AsyncMock()
        worksheets = []
        domains = []
        challenges = []

        async def infer(request):
            if request.response_schema is ScenarioRecheck:
                challenges.append(request)
                return _agent_result(
                    ScenarioRecheck(gaps=[], checked_rows=[target.rpartition("/")[0]]),
                    "recheck",
                )
            if request.response_schema is StoryCounterexamples:
                challenges.append(request)
                return _agent_result(StoryCounterexamples(gaps=[]), "probe")
            if request.response_schema is StoryDetailPatch:
                return _agent_result(
                    StoryDetailPatch(
                        edits=[
                            dict(
                                requirement_id="REQ-001",
                                location=target,
                                text=f"New decision {len(domains)}.",
                            )
                        ]
                    ),
                    "patch",
                )
            self.assertIs(request.response_schema, IndexedReview)
            self.assertIn(note, request.messages)
            msg = request.messages[-1].text
            ids = json.loads(msg[msg.index("[") : msg.rindex("]") + 1])
            gaps = []
            worksheet = "CHECK_65" in ids
            if worksheet:
                worksheets.append(request)
            if "CHECK_1" in ids:
                domains.append(request)
                if len(domains) <= 2:
                    gaps.append(
                        dict(
                            item_key="REQ-001",
                            location=target,
                            status="missing",
                            issue=f"Gap {len(domains)}.",
                            evidence="CHECK_1",
                            correction="Fix the rule.",
                            confidence="high",
                            severity="material",
                        )
                    )
                    ids.remove("CHECK_1")
            matches = [
                dict(
                    evidence=k,
                    ref="T0.0"
                    if worksheet
                    else (
                        f"/requirements/{int(k[4:]) - 1}/description"
                        if k.startswith("REQ-")
                        else FIRST
                    ),
                )
                for k in ids
            ]
            return _agent_result(
                IndexedReview(gaps=gaps, matches=matches, decision_checks=[]), "review"
            )

        provider.generate.side_effect = infer
        with (
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 8),
            patch.object(generation, "generate_stories", return_value=initial),
        ):
            _, result, _, _ = await generation.RequirementsGenerationService._compose(
                uuid4(),
                uuid4(),
                provider,
                MemoryArtifactStorage(),
                uuid4(),
                evidence,
                generation.REQUIREMENTS_SPEC,
            )
        repaired = result.output.requirements[0]
        self.assertEqual(
            repaired.acceptance_scenarios[0].then
            if case_changed
            else repaired.implementation_details[0].detail,
            "New decision 2.",
        )
        retry = ScenarioRecheck if case_changed else StoryCounterexamples
        self.assertEqual(
            [request.response_schema for request in challenges],
            [StoryCounterexamples, retry, retry],
        )
        self.assertEqual(len(domains), 3)
        self.assertIn("Gap 2.", str(domains[-1].messages))
        self.assertNotIn("Gap 1.", str(domains[-1].messages))
        self.assertEqual(len(worksheets), 3 if case_changed else 1)
