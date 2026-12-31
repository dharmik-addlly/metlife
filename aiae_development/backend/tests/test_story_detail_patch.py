"""Exercise batched, field-scoped corrections using only local fixtures."""

import asyncio
import json
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from pydantic import ValidationError

from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    DecisionCheck,
    IndexedReview,
    ScopedRepairReview,
)
from core.v1.services.agents.runtime.schemas import (
    RequirementOutput,
    RequirementsBaselineOutput,
)
from core.v1.services.requirements import generation_service as generation
from core.v1.services.requirements.story_generation import (
    StoryAppendPatch,
    StoryDetailPatch,
    detail_patch_targets,
    repair_baseline,
)
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result, requirements_result
from utils.v1.errors import ProviderUnavailableError

FIRST = "/requirements/0/implementation_details/0/detail"
SECOND = "/requirements/1/implementation_details/0/detail"
WHEN = "/requirements/1/acceptance_scenarios/2/when"


def review(owner, location, *corrections):
    result = IndexedReview(
        gaps=[
            dict(
                item_key=owner,
                location=location,
                issue="An action needs clarification.",
                evidence="Check the recorded consent.",
                correction=correction,
                confidence="high",
                severity="material",
                status="conflict",
            )
            for correction in corrections
        ],
        matches=[],
        decision_checks=[],
    ).expand()
    return ScopedRepairReview.model_validate(result.model_dump())


class StoryDetailPatchTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        source = AISource(
            uuid4(), "context.md", "context_package", "text/markdown", "All evidence."
        )
        self.request = AIRequest(
            system_instruction="Draft a baseline.",
            messages=(
                AIMessage(
                    "user",
                    "Approved.",
                    decision_records=(("A-001", "When?", "Daily."),),
                ),
            ),
            sources=(source,),
            response_schema=RequirementsBaselineOutput,
            model="fixture",
            prompt_version="test",
            thinking_level="medium",
        )
        self.prior = requirements_result(source.artifact_id)
        self.baseline = self.prior.output
        second = self.baseline.requirements[0].model_copy(deep=True)
        second.requirement_id = "REQ-002"
        for scenario in second.acceptance_scenarios:
            scenario.scenario_id = scenario.scenario_id.replace("REQ-001", "REQ-002")
        self.baseline.requirements.append(second)
        self.findings = {
            "REQ-001": review("REQ-001", FIRST, "Keep the default.", "Add the limit."),
            "REQ-002": review("REQ-002", SECOND, f"Correct {SECOND} and {WHEN}."),
        }
        self.targets = detail_patch_targets(self.baseline, self.findings)
        self.edits = [
            dict(requirement_id="REQ-002", location=WHEN, text="The user retries."),
            dict(requirement_id="REQ-001", location=FIRST, text="Check the limit."),
            dict(requirement_id="REQ-002", location=SECOND, text="Check retries."),
        ]
        self.provider = AsyncMock()

    async def repair(self, **options):
        return await repair_baseline(
            self.provider,
            self.request,
            self.prior,
            self.findings,
            **options,
        )

    async def test_independent_scenario_repairs_overlap_and_merge_both_edits(self):
        first = "/requirements/0/acceptance_scenarios/0/then"
        self.findings = {
            "REQ-001": review("REQ-001", first, "Limit retries."),
            "REQ-002": review("REQ-002", WHEN, "Recheck consent."),
        }
        entered = asyncio.Event()
        calls = []

        async def generate(request):
            calls.append(request)
            if len(calls) == 2:
                entered.set()
            await entered.wait()
            edit = (
                self.edits[0]
                if WHEN in request.messages[-1].text
                else dict(requirement_id="REQ-001", location=first, text="Retry once.")
            )
            return _agent_result(StoryDetailPatch(edits=[edit]), "patch")

        self.provider.generate.side_effect = generate
        async with asyncio.timeout(2):
            result = await self.repair(
                detail_targets={first: "REQ-001", WHEN: "REQ-002"}
            )
        self.assertEqual(
            result.output.requirements[0].acceptance_scenarios[0].then, "Retry once."
        )
        self.assertEqual(
            result.output.requirements[1].acceptance_scenarios[2].when,
            self.edits[0]["text"],
        )

    async def test_one_request_for_repeated_findings_and_related_scenario(self):
        self.assertEqual(
            self.targets, {FIRST: "REQ-001", SECOND: "REQ-002", WHEN: "REQ-002"}
        )
        before = self.baseline.model_copy(deep=True)
        self.provider.generate.return_value = _agent_result(
            StoryDetailPatch(edits=self.edits), "p"
        )
        options = dict(
            detail_targets=self.targets,
            storage=MemoryArtifactStorage(),
            checkpoint_scope="scope",
        )
        result = await self.repair(**options)
        replay = await self.repair(**options)
        self.provider.generate.assert_awaited_once()
        request = self.provider.generate.await_args.args[0]
        self.assertIs(request.response_schema, StoryDetailPatch)
        self.assertEqual(request.sources, self.request.sources)
        self.assertEqual(request.messages[:-1], self.request.messages)
        self.assertIn("Keep the default.", request.messages[-1].text)
        self.assertIn("Add the limit.", request.messages[-1].text)
        self.assertIn("work backwards", request.messages[-1].text)
        self.assertIn("after applying all edits", request.messages[-1].text)
        self.assertNotIn(before.requirements[0].description, request.messages[-1].text)
        self.assertEqual(self.baseline, before)
        before.requirements[0].implementation_details[0].detail = "Check the limit."
        before.requirements[1].implementation_details[0].detail = "Check retries."
        before.requirements[1].acceptance_scenarios[2].when = "The user retries."
        self.assertEqual(result.output, before)
        self.assertEqual(replay.output, before)
        self.assertEqual(result.input_token_count, self.prior.input_token_count + 12)
        self.assertEqual(replay.input_token_count, self.prior.input_token_count)

    async def test_several_edits_send_one_copy_of_their_scenario(self):
        other = WHEN.removesuffix("when") + "given"
        self.findings["REQ-002"] = review(
            "REQ-002", WHEN, f"Check {other} and {SECOND}."
        )
        targets = detail_patch_targets(self.baseline, self.findings)
        self.assertIn(other, targets)
        scenario = self.baseline.requirements[1].acceptance_scenarios[2]
        scenario.then = "Verify the outcome exactly once."
        self.provider.generate.return_value = _agent_result(
            StoryDetailPatch(edits=self.edits), "p"
        )
        await self.repair(detail_targets=targets)
        message = self.provider.generate.await_args.args[0].messages[-1].text
        self.assertEqual(message.count(scenario.then), 1)
        for location in targets:
            self.assertIn(location, message)

    async def test_standard_field_patch_keeps_evidence_and_restores_full_retry(self):
        ref = f"[brief.md | {uuid4()}]"
        source = replace(
            self.request.sources[0],
            content=(
                "# Context Package\n\n## Rules\n\n"
                f"- **Supported:** Keep limits. {ref}\n"
                f"- **Supported:** Allow retries. {ref}\n\n## Source register\n\n"
                f"- Source: {ref}"
            ),
        )
        contract = load_agent_prompt(AgentPromptName.REQUIREMENTS)
        self.request = replace(
            self.request, system_instruction=contract, sources=(source,)
        )
        success = _agent_result(StoryDetailPatch(edits=self.edits), "p")
        self.provider.generate.side_effect = [
            ProviderUnavailableError("provider_invalid_response"),
            success,
            success,
        ]
        original = await self.repair(detail_targets=self.targets)
        first, retry = [call.args[0] for call in self.provider.generate.await_args_list]
        self.assertEqual(
            first.system_instruction,
            load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT),
        )
        self.assertEqual(first.messages[:-1], self.request.messages)
        self.assertIn("Keep limits. [source 1]", first.sources[0].content)
        self.assertIn("Allow retries. [source 1]", first.sources[0].content)
        self.assertEqual(first.sources[0].content.count(ref), 1)
        self.assertEqual(retry.sources, self.request.sources)
        custom = contract + "\nKeep project terminology."
        self.request = replace(self.request, system_instruction=custom)
        self.assertEqual(
            (await self.repair(detail_targets=self.targets)).output, original.output
        )
        sent = self.provider.generate.await_args.args[0]
        self.assertEqual(sent.system_instruction, custom)
        self.assertEqual(sent.sources, (source,))

    def review_fixture(self):
        source = self.request.sources[0]
        evidence = SimpleNamespace(
            source=source,
            artifact_id=source.artifact_id,
            system_version_id=uuid4(),
            fingerprint="approved",
            additional=(),
            prior=None,
            review_messages=(),
            generation_messages=(),
        )
        rejected = ArtifactQualityReview(
            coverage=[c for r in self.findings.values() for c in r.coverage],
            findings=[f for r in self.findings.values() for f in r.findings],
            decision_checks=[],
        )
        return evidence, rejected

    async def test_failed_correction_retains_the_reviewed_stories_and_findings(self):
        evidence, rejected = self.review_fixture()
        self.provider.generate.side_effect = [
            _agent_result(rejected, "rejected"),
            ProviderUnavailableError("provider_timeout"),
        ]
        with patch.object(generation, "generate_stories", return_value=self.prior):
            (
                _,
                draft,
                _,
                checkpoint,
            ) = await generation.RequirementsGenerationService._compose(
                uuid4(),
                uuid4(),
                self.provider,
                MemoryArtifactStorage(),
                uuid4(),
                evidence,
                generation.REQUIREMENTS_SPEC,
            )
        self.assertIsInstance(draft, generation.ReviewDraft)
        self.assertEqual(draft.output, self.baseline)
        self.assertFalse(checkpoint["verified"])
        self.assertEqual({f["item_key"] for f in draft.findings}, set(self.findings))
        self.assertEqual(self.provider.generate.await_count, 2)
        self.assertEqual(draft.input_token_count, self.prior.input_token_count + 12)

    async def test_recheck_after_field_repair_keeps_the_entire_baseline_and_blocks_save(
        self,
    ):
        evidence, rejected = self.review_fixture()
        source = evidence.source
        self.provider.generate.side_effect = [
            _agent_result(rejected, "rejected"),
            _agent_result(StoryDetailPatch(edits=self.edits), "fields"),
            ProviderUnavailableError("provider_timeout"),
        ]

        async def fail(_session, _handle, error):
            raise error

        with (
            patch.object(
                generation.ArtifactEvidenceService, "load", return_value=evidence
            ),
            patch.object(generation.ExecutionService, "start"),
            patch.object(
                generation, "generate_stories", return_value=self.prior
            ) as draft,
            patch.object(generation, "fail_provider", fail),
            patch.object(generation, "review_story_patch") as scoped,
            patch.object(
                generation.GeneratedArtifactService, "stage_markdown"
            ) as stage,
            self.assertRaises(ProviderUnavailableError) as error,
        ):
            await generation.RequirementsGenerationService.generate_requirements(
                AsyncMock(),
                None,
                uuid4(),
                uuid4(),
                self.provider,
                MemoryArtifactStorage(),
                uuid4(),
            )
        self.assertEqual(error.exception.error_code, "provider_timeout")
        draft.assert_awaited_once()
        scoped.assert_not_awaited()
        stage.assert_not_awaited()
        first, edit, last = [
            call.args[0] for call in self.provider.generate.await_args_list
        ]
        self.assertIs(edit.response_schema, StoryDetailPatch)
        self.assertEqual(first.sources[:-1], last.sources[:-1])
        self.assertIn(source, last.sources)
        self.assertIn("Verify all occurrences", last.system_instruction)
        rows = json.loads(last.sources[-1].content)["requirements"]
        self.assertEqual(len(rows), 2)
        self.assertEqual(
            rows[1]["acceptance_scenarios"][2]["when"], "The user retries."
        )

    async def test_success_counts_rejected_review_once_and_uses_elapsed_time(self):
        evidence, rejected = self.review_fixture()
        accepted = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="REQ-001",
                    status="covered",
                    candidate_location=FIRST,
                    candidate_quote="Check the limit.",
                    explanation="Corrected.",
                )
            ],
            findings=[],
            decision_checks=[],
        )
        self.provider.generate.side_effect = [
            _agent_result(rejected, "first"),
            _agent_result(StoryDetailPatch(edits=self.edits), "edit"),
            _agent_result(accepted, "verified"),
        ]
        with (
            patch.object(
                generation.ArtifactEvidenceService, "load", return_value=evidence
            ),
            patch.object(generation.ExecutionService, "start"),
            patch.object(generation, "generate_stories", return_value=self.prior),
            patch.object(generation.GeneratedArtifactService, "stage_markdown"),
            patch.object(generation.ArtifactPersistence, "persist") as persist,
            patch.object(generation, "perf_counter", side_effect=[10.0, 11.5]),
        ):
            await generation.RequirementsGenerationService.generate_requirements(
                AsyncMock(),
                None,
                uuid4(),
                uuid4(),
                self.provider,
                MemoryArtifactStorage(),
                uuid4(),
            )
        result = persist.await_args.kwargs["result"]
        self.assertEqual(result.input_token_count, self.prior.input_token_count + 36)
        self.assertEqual(result.output_token_count, self.prior.output_token_count + 24)
        self.assertEqual(result.latency_ms, 1500)

    async def test_repaired_precondition_can_preserve_an_already_correct_outcome(self):
        then = WHEN.replace("/when", "/then")
        story = self.baseline.requirements[1]
        outcome = story.acceptance_scenarios[2].then
        finding = review("REQ-002", then, f"Restrict the trigger at {WHEN}.")
        self.findings = {"REQ-002": finding}
        targets = detail_patch_targets(self.baseline, self.findings)
        self.assertEqual(set(targets), {WHEN, then})
        self.provider.generate.return_value = _agent_result(
            StoryDetailPatch(
                edits=[self.edits[0], dict(self.edits[0], location=then, text=outcome)]
            ),
            "repair",
        )
        result = await self.repair(detail_targets=targets)
        repaired = result.output.requirements[1].acceptance_scenarios[2]
        self.assertEqual(repaired.then, outcome)
        self.assertEqual(repaired.when, self.edits[0]["text"])
        self.provider.generate.assert_awaited_once()

        self.provider.generate.return_value = _agent_result(
            StoryDetailPatch(edits=[self.edits[0]]), "only changed trigger"
        )
        sparse = await self.repair(detail_targets=targets)
        self.assertEqual(sparse.output, result.output)

        # A distinct defect in Then cannot be cleared by changing When.
        finding.findings.extend(review("REQ-002", then, "Fix the result.").findings)
        with self.assertRaises(ProviderUnavailableError):
            await self.repair(detail_targets=targets)

    async def test_bad_edits_are_atomic_and_rejected(self):
        before = self.baseline.model_copy(deep=True)
        when, first, second = self.edits
        original = before.requirements[0].implementation_details[0].detail
        extra = dict(when, location=WHEN.replace("when", "given"))
        for edits in (
            [first, second],
            [first, second, extra],
            [first, second, when, extra],
            [first, second, first],
            [first, second, dict(when, requirement_id="REQ-001")],
            [first, second, dict(when, location=WHEN.replace("when", "scenario_id"))],
            [dict(first, text=original.replace(" ", "  ")), second, when],
        ):
            with self.subTest(edits=edits):
                self.provider.generate.return_value = _agent_result(
                    StoryDetailPatch(edits=edits), "p"
                )
                with self.assertRaises(ProviderUnavailableError):
                    await self.repair(detail_targets=self.targets)
                self.assertEqual(self.baseline, before)
        for invalid in (dict(first, status="specified"), dict(first, text=" ")):
            with self.assertRaises(ValidationError):
                StoryDetailPatch(edits=[invalid])

    def test_relative_review_paths_keep_exact_ownership(self):
        self.findings["REQ-002"] = review(
            "REQ-002", SECOND[1:], f"Correct {SECOND[1:]} and {WHEN[1:]}."
        )
        self.assertEqual(
            detail_patch_targets(self.baseline, self.findings), self.targets
        )
        self.findings["REQ-002"] = review("REQ-002", SECOND[1:], f"Change {FIRST[1:]}.")
        self.assertFalse(detail_patch_targets(self.baseline, self.findings))

    def test_uncertain_or_unresolved_scope_rejects_whole_batch(self):
        for second in (
            review("REQ-002", FIRST, "Wrong path."),
            review("REQ-001", SECOND, "Wrong ID."),
            review("REQ-002", SECOND, f"Also change {FIRST}."),
            review("REQ-002", SECOND, f"Change {WHEN.replace('when', 'title')}."),
            review("REQ-002", SECOND.replace("/0/", "/012/"), "Invalid index."),
            review("REQ-002", SECOND.replace("/detail", "/status"), "Status."),
            review("REQ-002", SECOND.replace("/0/", "/33/"), "Out of range."),
        ):
            with self.subTest(second=second):
                self.assertFalse(
                    detail_patch_targets(
                        self.baseline, self.findings | {"REQ-002": second}
                    )
                )
        self.baseline.requirements[1].implementation_details[
            0
        ].status = "decision_required"
        self.assertFalse(detail_patch_targets(self.baseline, self.findings))
        self.baseline.requirements[1].implementation_details[0].status = "specified"
        self.findings["REQ-002"].decision_checks.append(
            DecisionCheck(
                pending_decision="Who approves?",
                candidate_assertion="All staff.",
                candidate_location=SECOND,
                status="conflict",
                explanation="Not approved.",
            )
        )
        self.assertFalse(detail_patch_targets(self.baseline, self.findings))

    async def test_later_round_without_targets_keeps_full_story_repair(self):
        self.findings.pop("REQ-002")
        self.provider.generate.return_value = _agent_result(
            self.baseline.requirements[0], "r"
        )
        await self.repair()
        self.assertIs(
            self.provider.generate.await_args.args[0].response_schema, RequirementOutput
        )

    async def test_missing_worksheet_cells_share_one_scenario_per_case(self):
        source = replace(
            self.request.sources[0],
            content=(
                "- **Supported:** JP-002: Action: Draft · Copy: JA "
                "[CHECK_8_1,CHECK_8_2] [CHECK_8]\n"
                "- **Supported:** JP-003: Action: Retry · Copy: EN "
                "[CHECK_9_1,CHECK_9_2] [CHECK_9]\n"
            ),
        )
        owner = "REQ-002"
        missing = review(
            owner,
            owner,
            "Add a scenario for drafting.",
            "Add a scenario for retry.",
            "Add a scenario proving Japanese copy.",
            "Add a scenario for the row.",
        )
        for finding, check, subject in zip(
            missing.findings,
            missing.coverage,
            ("JP-002", "JP-003", "CHECK_8_2", "CHECK_8"),
            strict=True,
        ):
            check.status = "missing"
            check.evidence = finding.evidence = subject + ": Missing proof."
        missing.findings.append(missing.findings[0].model_copy())
        self.findings = {owner: missing}
        targets = detail_patch_targets(self.baseline, self.findings, sources=(source,))
        self.assertEqual(targets, {"/requirements/1/acceptance_scenarios": owner})
        self.assertFalse(detail_patch_targets(self.baseline, self.findings))
        before = self.baseline.model_copy(deep=True)
        additions = [
            dict(
                requirement_id=owner,
                finding_number=i,
                scenario_type="positive",
                title=case,
                given=f"Case {case} is ready.",
                when="A user drafts an email.",
                then=f"The email uses {language}.",
                coverage_rationale="Check the copy.",
            )
            for i, (case, language) in enumerate(
                [("JP-002", "Japanese"), ("JP-003", "English")], start=1
            )
        ]
        self.provider.generate.return_value = _agent_result(
            StoryAppendPatch(edits=[], append_scenarios=additions), "patch"
        )
        result = await self.repair(detail_targets=targets, review_sources=(source,))
        prompt = self.provider.generate.await_args.args[0].messages[-1].text
        self.assertEqual(prompt.count("Add a scenario for drafting."), 1)
        for finding in missing.findings:
            self.assertIn(finding.correction, prompt)
        self.assertEqual(self.baseline, before)
        self.assertEqual(
            [
                row.title
                for row in result.output.requirements[1].acceptance_scenarios[-2:]
            ],
            ["JP-002", "JP-003"],
        )

    def test_unbound_or_conflicting_owner_verdicts_require_broader_repair(self):
        source = replace(
            self.request.sources[0],
            content="- **Supported:** JP-002: Action: Draft · Copy: JA [CHECK_8]",
        )
        for subject, status, correction in (
            ("CHECK_7", "missing", "Add a scenario."),
            ("CHECK_8", "conflict", "Add a scenario."),
            ("JP-002", "missing", "Add an implementation rule."),
        ):
            missing = review("REQ-002", "REQ-002", correction)
            missing.coverage[0].status = status
            missing.coverage[0].evidence = missing.findings[0].evidence = subject
            self.findings["REQ-002"] = missing
            self.assertEqual(
                detail_patch_targets(self.baseline, self.findings, sources=(source,)),
                {FIRST: "REQ-001"},
            )

    async def test_append_missing_scenarios_and_edit_fields_in_one_patch(self):
        collection = "/requirements/1/acceptance_scenarios"
        missing = review("REQ-002", collection, f"Add a case and correct {WHEN}.")
        missing.coverage[0].status = "missing"
        self.findings["REQ-002"] = missing
        targets = detail_patch_targets(self.baseline, self.findings)
        self.assertEqual(
            targets, {FIRST: "REQ-001", collection: "REQ-002", WHEN: "REQ-002"}
        )
        story = self.baseline.requirements[1]
        story.acceptance_scenarios[-1].scenario_id = "REQ-002-SC-29"
        before = self.baseline.model_copy(deep=True)
        addition = dict(
            finding_number=3,
            requirement_id="REQ-002",
            scenario_type="failure",
            title="Unavailable service",
            coverage_rationale="Check the retry limit.",
            given="The service is offline.",
            when="A user submits a request.",
            then="The request remains pending.",
        )
        edits = self.edits[:2]
        for invalid in (
            dict(addition, finding_number=1),
            dict(addition, requirement_id="REQ-001"),
            dict(
                addition,
                **story.acceptance_scenarios[0].model_dump(
                    include={"given", "when", "then"}
                ),
            ),
        ):
            self.provider.generate.return_value = _agent_result(
                StoryAppendPatch(edits=edits, append_scenarios=[invalid]), "p"
            )
            with self.assertRaises(ProviderUnavailableError):
                await self.repair(detail_targets=targets)
            self.assertEqual(self.baseline, before)
        self.provider.generate.reset_mock()
        self.provider.generate.return_value = _agent_result(
            StoryAppendPatch(edits=edits, append_scenarios=[addition]), "p"
        )
        options = dict(
            detail_targets=targets,
            storage=MemoryArtifactStorage(),
            checkpoint_scope="scope",
        )
        result = await self.repair(**options)
        replay = await self.repair(**options)
        self.provider.generate.assert_awaited_once()
        self.assertEqual(result.output, replay.output)
        self.assertEqual(self.baseline, before)
        scenarios = result.output.requirements[1].acceptance_scenarios
        self.assertEqual(scenarios[-1].scenario_id, "REQ-002-SC-30")
        self.assertEqual(scenarios[-1].coverage_status, "specified")
        self.assertEqual(scenarios[2].when, edits[0]["text"])
        self.assertEqual(
            result.output.requirements[0].implementation_details[0].detail,
            edits[1]["text"],
        )
        self.assertEqual(scenarios[:-1][:2], story.acceptance_scenarios[:2])

    def test_structural_issue_keeps_other_owners_eligible_for_field_edits(self):
        for field in ("title", "implementation_details", "acceptance_scenarios"):
            with self.subTest(field=field):
                self.findings["REQ-001"] = review(
                    "REQ-001", f"/requirements/0/{field}", "Correct the item."
                )
                self.assertEqual(
                    detail_patch_targets(self.baseline, self.findings),
                    {SECOND: "REQ-002", WHEN: "REQ-002"},
                )

    def test_related_description_edit_keeps_other_owners_batched(self):
        self.findings["REQ-001"] = review(
            "REQ-001", FIRST, f"Fix {FIRST} and /requirements/0/description."
        )
        self.assertEqual(
            detail_patch_targets(self.baseline, self.findings),
            {SECOND: "REQ-002", WHEN: "REQ-002"},
        )
        self.findings["REQ-001"] = review(
            "REQ-001", FIRST, f"Fix {FIRST} and /requirements/1/description."
        )
        self.assertFalse(detail_patch_targets(self.baseline, self.findings))

    def test_related_collection_edit_keeps_other_owners_batched(self):
        for field in ("implementation_details", "acceptance_scenarios"):
            path = f"/requirements/0/{field}"
            self.findings["REQ-001"] = review(
                "REQ-001", FIRST, f"Fix {FIRST} and append to {path}."
            )
            self.assertEqual(
                detail_patch_targets(self.baseline, self.findings),
                {SECOND: "REQ-002", WHEN: "REQ-002"},
            )
            for other in (
                SECOND,
                "/requirements/1/acceptance_scenarios",
                FIRST + "/bad",
            ):
                self.findings["REQ-001"] = review(
                    "REQ-001", FIRST, f"Fix {path} and {other}."
                )
                self.assertFalse(detail_patch_targets(self.baseline, self.findings))

    async def test_prose_location_falls_back_only_for_its_own_story(self):
        self.findings["REQ-001"] = review(
            "REQ-001", f"See {FIRST} and {SECOND}", "Clarify the default."
        )
        targets = detail_patch_targets(self.baseline, self.findings)
        self.assertEqual(targets, {SECOND: "REQ-002", WHEN: "REQ-002"})
        first = self.baseline.requirements[0].model_copy(deep=True)
        first.description = "Keep the original default until changed."
        prior = self.baseline.model_copy(deep=True)

        async def generate(request):
            if request.response_schema is RequirementOutput:
                self.assertIn("Clarify the default.", request.messages[-1].text)
                return _agent_result(first, "story")
            self.assertIs(request.response_schema, StoryDetailPatch)
            self.assertNotIn("Clarify the default.", request.messages[-1].text)
            return _agent_result(
                StoryDetailPatch(edits=[self.edits[0], self.edits[2]]), "patch"
            )

        self.provider.generate.side_effect = generate
        result = await self.repair(detail_targets=targets)
        self.assertEqual(self.provider.generate.await_count, 2)
        self.assertEqual(self.baseline, prior)
        self.assertEqual(result.input_token_count, self.prior.input_token_count + 24)
        prior.requirements[0] = first
        prior.requirements[1].implementation_details[0].detail = "Check retries."
        prior.requirements[1].acceptance_scenarios[2].when = "The user retries."
        self.assertEqual(result.output, prior)
