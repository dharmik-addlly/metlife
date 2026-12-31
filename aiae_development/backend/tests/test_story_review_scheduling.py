"""Review every decision and dependency while sharing the final baseline check."""

import asyncio
import json
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.evidence_scope import compact_context_citations
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    InvalidReviewResponseError,
    QualityReviewError,
    ReviewFinding,
)
from core.v1.services.agents.runtime.schemas import (
    RequirementOutput,
    RequirementsBaselineOutput,
)
from core.v1.services.requirements import generation_service as generation
from core.v1.services.requirements.story_generation import (
    StoryCounterexamples,
    StoryPlan,
    StoryPlanPatch,
    generate_stories,
)
from core.v1.services.requirements.story_scope import package_decisions
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import (
    LifecycleProvider,
    _agent_result,
    requirements_result,
)
from utils.v1.errors import ProviderUnavailableError


class StoryReviewSchedulingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 2)
        )
        ref = f"[brief.md | {uuid4()}]"
        source = AISource(
            uuid4(),
            "context.md",
            "context_package",
            "text/markdown",
            f"# Context Package\n\n## Overview\n\n- **Supported:** Show totals. {ref}"
            f"\n\n## Details\n\n- **Supported:** Show details. {ref}"
            f"\n\n## Source register\n\n- Source: {ref}",
        )
        self.request = AIRequest(
            system_instruction="Prepare the stories.",
            sources=(source,),
            messages=(
                AIMessage("user", "Generate the baseline."),
                AIMessage(
                    "user",
                    "Daily.",
                    decision_records=(("A-001", "How often?", "Daily."),),
                ),
            ),
            model="fixture",
            prompt_version="test",
            thinking_level="medium",
            response_schema=RequirementsBaselineOutput,
        )
        self.draft = requirements_result(source.artifact_id)
        self.first = self.draft.output.requirements[0]
        self.first.requirement_type = "functional"
        self.second = self.first.model_copy(deep=True)
        self.second.requirement_id = "REQ-002"
        self.second.requirement_type = "functional"
        self.second.title = "View details"
        self.second.description = "As a user, I want details, so that I can read them."
        self.second.implementation_details[0].detail = "Show the selected item."
        for scenario in self.second.acceptance_scenarios:
            scenario.scenario_id = scenario.scenario_id.replace("REQ-001", "REQ-002")
            scenario.title = "View item"
            scenario.given = "An item exists."
            scenario.when = "I open the item."
            scenario.then = "The details appear."
            scenario.coverage_rationale = "The approved details rule covers it."
        self.draft.output.requirements.append(self.second)
        self.reviews = []
        self.writers = []
        self.writers_ready = asyncio.Event()

    async def run_plan(self, *, request=None, configure=None, **options):
        provider = LifecycleProvider([self.draft])
        generate = provider.generate
        self.reviews.clear()
        self.review_candidates = []
        self.writers.clear()
        self.writers_ready.clear()

        async def track(sent):
            result = await generate(sent)
            if sent.response_schema is StoryPlan:
                result.output.stories[1].answer_ids = []
                if configure:
                    configure(result.output)
            if sent.response_schema is RequirementOutput:
                self.writers.append(result.output.requirement_id)
                if len(self.writers) == len(self.draft.output.requirements):
                    self.writers_ready.set()
            if sent.response_schema is ArtifactQualityReview:
                candidate = json.loads(sent.sources[-1].content)
                if "requirements" in candidate:
                    self.review_candidates.append(candidate)
                    self.reviews.append(candidate["requirements"][0]["requirement_id"])
            return result

        provider.generate = track
        async with asyncio.timeout(3):
            return await generate_stories(provider, request or self.request, **options)

    async def test_only_explicit_full_baseline_review_can_replace_an_independent_check(
        self,
    ):
        original = await self.run_plan()
        self.assertCountEqual(self.reviews, ["REQ-001", "REQ-002"])
        for parallel in (False, True):
            with self.subTest(parallel=parallel):
                result = await self.run_plan(
                    baseline_review=True, allow_speculation=parallel
                )
                self.assertEqual(self.reviews, ["REQ-001"])
                self.assertCountEqual(self.writers, ["REQ-001", "REQ-002"])
                self.assertEqual(original.output, result.output)
                self.assertEqual(
                    original.input_token_count - result.input_token_count, 12
                )

    async def test_single_story_checks_include_the_plans_open_decisions(self):
        question = "Should task creation allow a nullable deadline?"
        assumption = "Deadlines use the project time zone."
        source = self.request.sources[0]
        content = source.content.replace(
            "## Source register",
            f"- **Open item:** {question}\n- **Assumption:** {assumption}\n\n"
            "## Source register",
        )
        request = replace(self.request, sources=(replace(source, content=content),))
        # Keep the fixture on the small-story review schema.
        for story in self.draft.output.requirements:
            story.acceptance_scenarios = story.acceptance_scenarios[:1]

        def configure(plan):
            plan.open_questions = [question]
            plan.assumptions = [assumption]
            plan.stories[0].unresolved_decisions = [question]

        for parallel in (False, True):
            with self.subTest(parallel=parallel):
                result = await self.run_plan(
                    request=request, configure=configure, allow_speculation=parallel
                )
                self.assertEqual(result.output.open_questions, [question])
                self.assertEqual(len(self.review_candidates), 2)
                for candidate in self.review_candidates:
                    self.assertEqual(candidate["open_questions"], [question])
                    self.assertEqual(candidate["assumptions"], [assumption])

    async def test_only_standard_writer_uses_focused_story_instructions(self):
        contract = load_agent_prompt(AgentPromptName.REQUIREMENTS)
        shared = load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT)
        custom = contract + "\nPreserve the project's terminology."
        for instruction in (contract, custom):
            with self.subTest(custom=instruction == custom):
                provider = LifecycleProvider([self.draft])
                request = replace(self.request, system_instruction=instruction)
                await generate_stories(provider, request, baseline_review=True)
                writers = [
                    r
                    for r in provider.requests
                    if r.response_schema is RequirementOutput
                ]
                self.assertEqual(len(writers), 2)
                for writer in writers:
                    text = writer.system_instruction
                    self.assertEqual(text.count(shared), 1)
                    self.assertIn('["CTX"]', text)
                    if instruction == custom:
                        self.assertIn(custom, text)
                    else:
                        self.assertLess(len(text.encode()), len(contract.encode()) // 2)
                        for rule in (
                            "RequirementOutput",
                            "coverage_rationale",
                            "decision_required",
                            "-SC-01",
                            "higher-priority matches",
                        ):
                            self.assertIn(rule, text)

    async def test_paired_writers_reuse_valid_siblings_and_repair_only_missing_story(
        self,
    ):
        self.add_story()
        self.add_story()
        provider = LifecycleProvider([self.draft])
        generate = provider.generate
        calls = []

        async def track(sent):
            if sent.response_schema is RequirementsBaselineOutput:
                calls.append("pair")
                self.assertEqual(len(sent.sources), 1)
                self.assertEqual(sent.sources[0].content.count("Show totals."), 1)
                guidance = sent.messages[-3].text
                for check in (
                    "backwards from Then",
                    "current session and assignment",
                    "advance the clock",
                    "immediate cancellation",
                    "same transaction",
                    "outgoing payload",
                ):
                    self.assertIn(check, guidance)
                ids = [
                    json.loads(m.text.splitlines()[1])["requirement_id"]
                    for m in sent.messages[-2:]
                ]
                rows = [
                    row
                    for row in self.draft.output.requirements
                    if row.requirement_id in ids
                ]
                if "REQ-001" in ids:
                    rows = rows[:1]
                return _agent_result(
                    RequirementsBaselineOutput(requirements=rows), "pair"
                )
            result = await generate(sent)
            if sent.response_schema is StoryPlan:
                for story in result.output.stories:
                    story.related_story_ids = []
            if sent.response_schema is RequirementOutput:
                calls.append(result.output.requirement_id)
            return result

        provider.generate = track
        result = await generate_stories(
            provider,
            self.request,
            baseline_review=True,
            dual_review=True,
            storage=MemoryArtifactStorage(),
            checkpoint_scope="pair",
        )
        self.assertCountEqual(calls, ["pair", "pair", "REQ-002"])
        expected = self.draft.output.model_copy(deep=True)
        for item in expected.requirements:
            item.priority_recommendation = "Enables the main workflow."
        self.assertEqual(result.output, expected)

    async def test_early_review_receives_only_confirmed_story_snapshots(self):
        for _ in range(6):
            self.add_story()
        source = self.request.sources[0]
        line = next(
            line for line in source.content.splitlines() if "Show totals." in line
        )
        content = source.content.replace(
            line, line + "\n" + line.replace("totals", "daily totals")
        )
        request = replace(self.request, sources=(replace(source, content=content),))
        provider = LifecycleProvider([self.draft])
        generate = provider.generate
        reviewed = asyncio.Event()
        initial_written = asyncio.Event()
        release_last = asyncio.Event()
        snapshots = []
        plan = None

        async def track(sent):
            nonlocal plan
            if sent.response_schema is StoryPlanPatch:
                row = plan.stories[0].model_copy(update={"outcome": "Daily."})
                return _agent_result(StoryPlanPatch(stories=[row]), "patch")
            result = await generate(sent)
            if sent.response_schema is StoryPlan:
                plan = result.output
                for story in plan.stories:
                    story.context_sections = ["Overview"]
                    story.related_story_ids = None
            elif sent.response_schema is RequirementOutput:
                key = result.output.requirement_id
                if key == "REQ-001":
                    title = (
                        "Revised"
                        if '"outcome":"Daily."' in sent.messages[-1].text
                        else "Old"
                    )
                    result = replace(
                        result, output=result.output.model_copy(update={"title": title})
                    )
                    initial_written.set()
                elif key == "REQ-008":
                    await release_last.wait()
            elif (
                sent.response_schema is ArtifactQualityReview
                and "stories" in json.loads(sent.sources[-1].content)
            ):
                if not initial_written.is_set():
                    await initial_written.wait()
                if plan.stories[0].outcome != "Daily." and not reviewed.is_set():
                    result.output.findings.append(
                        ReviewFinding(
                            location="/stories/0/outcome",
                            item_key="REQ-001",
                            issue="Missing cadence.",
                            evidence="Daily.",
                            correction="Include the cadence.",
                            severity="material",
                            confidence="high",
                        )
                    )
                    reviewed.set()
            return result

        def review(ids, owners, ready):
            self.assertTrue(reviewed.is_set())
            self.assertNotIn("REQ-008", ready)
            self.assertTrue(owners)
            snapshots.append((ids, owners, ready))
            if "REQ-001" in ready:
                self.assertEqual(ready["REQ-001"].title, "Revised")
                release_last.set()

        provider.generate = track
        async with asyncio.timeout(3):
            result = await generate_stories(
                provider,
                request,
                baseline_review=True,
                dual_review=True,
                early_review=review,
            )
        final = {row.requirement_id: row for row in result.output.requirements}
        self.assertTrue(snapshots)
        for ids, owners, ready in snapshots:
            self.assertEqual(ids, tuple(final))
            self.assertEqual(owners, result.rule_owners)
            self.assertEqual(ready, {key: final[key] for key in ready})

    async def test_pending_repair_skips_queued_owner_and_starts_stable_writer(self):
        self.add_story()
        provider = LifecycleProvider([self.draft])
        generate = provider.generate
        first_started = asyncio.Event()
        release_first = asyncio.Event()
        stable_started = asyncio.Event()
        written = []
        original = None
        patched = False

        async def track(sent):
            nonlocal original, patched
            if sent.response_schema is StoryPlanPatch:
                release_first.set()
                await stable_started.wait()
                self.assertEqual(written, ["REQ-001", "REQ-003"])
                patched = True
                row = original.stories[1]
                return _agent_result(
                    StoryPlanPatch(
                        stories=[row.model_copy(update={"outcome": "Daily."})]
                    ),
                    "patch",
                )
            result = await generate(sent)
            if sent.response_schema is StoryPlan:
                original = result.output
            elif sent.response_schema is RequirementOutput:
                key = result.output.requirement_id
                written.append(key)
                if key == "REQ-001":
                    first_started.set()
                    await release_first.wait()
                elif key == "REQ-003":
                    stable_started.set()
            elif sent.response_schema is ArtifactQualityReview and not patched:
                await first_started.wait()
                result.output.findings.append(
                    ReviewFinding(
                        location="/stories/1/outcome",
                        item_key="REQ-002",
                        issue="Missing cadence.",
                        evidence="Daily.",
                        correction="Include the cadence.",
                        severity="material",
                        confidence="high",
                    )
                )
            return result

        provider.generate = track
        async with asyncio.timeout(3):
            result = await generate_stories(
                provider, self.request, baseline_review=True
            )
        self.assertEqual(written, ["REQ-001", "REQ-003", "REQ-002"])
        self.assertEqual(
            [row.requirement_id for row in result.output.requirements],
            ["REQ-001", "REQ-002", "REQ-003"],
        )

    async def test_revised_plan_keeps_a_pair_only_while_a_writer_needs_it(self):
        self.add_story()
        self.add_story()
        for changed_count in (1, 2):
            with self.subTest(changed_count=changed_count):
                await self.assert_pair_lifetime(changed_count)

    async def assert_pair_lifetime(self, changed_count):
        provider = LifecycleProvider([self.draft])
        generate = provider.generate
        first_pair = []
        started = asyncio.Event()
        release = asyncio.Event()
        cancelled = asyncio.Event()
        changed = set()
        plan = None
        patched = False
        written = []

        async def track(sent):
            nonlocal plan, patched
            if sent.response_schema is RequirementsBaselineOutput:
                ids = [
                    json.loads(message.text.splitlines()[1])["requirement_id"]
                    for message in sent.messages[-2:]
                ]
                written.extend(ids)
                if not first_pair:
                    first_pair.extend(ids)
                    started.set()
                    try:
                        await release.wait()
                    except asyncio.CancelledError:
                        cancelled.set()
                        raise
                rows = [
                    row
                    for row in self.draft.output.requirements
                    if row.requirement_id in ids
                ]
                return _agent_result(
                    RequirementsBaselineOutput(requirements=rows), "pair"
                )
            if sent.response_schema is StoryPlanPatch:
                patched = True
                return _agent_result(
                    StoryPlanPatch(
                        stories=[
                            row.model_copy(update={"outcome": row.outcome + " Daily."})
                            for row in plan.stories
                            if row.requirement_id in changed
                        ]
                    ),
                    "patch",
                )
            result = await generate(sent)
            if sent.response_schema is StoryPlan:
                plan = result.output
                for story in plan.stories:
                    story.related_story_ids = []
            elif sent.response_schema is RequirementOutput:
                written.append(result.output.requirement_id)
            elif sent.response_schema is ArtifactQualityReview:
                if patched:
                    self.assertEqual(cancelled.is_set(), changed_count == 2)
                    release.set()
                elif not changed:
                    await started.wait()
                    changed.update(first_pair[:changed_count])
                    for i, story in enumerate(plan.stories):
                        if story.requirement_id in changed:
                            result.output.findings.append(
                                ReviewFinding(
                                    location=f"/stories/{i}/outcome",
                                    item_key=story.requirement_id,
                                    issue="The cadence is missing.",
                                    evidence="Daily.",
                                    correction="Include the approved cadence.",
                                    severity="material",
                                    confidence="high",
                                )
                            )
            return result

        provider.generate = track
        async with asyncio.timeout(3):
            result = await generate_stories(
                provider,
                self.request,
                baseline_review=True,
                dual_review=True,
            )
        self.assertEqual(len(result.output.requirements), 4)
        self.assertTrue(patched)
        self.assertEqual(cancelled.is_set(), changed_count == 2)
        self.assertCountEqual(
            written, [r.requirement_id for r in plan.stories] + list(changed)
        )

    async def test_dual_assembled_review_keeps_uncertain_stories_local(self):
        self.add_story()
        self.first.dependencies = ["REQ-002"]
        self.second.requirement_type = "control"

        def route(plan):
            for story in plan.stories:
                story.related_story_ids = []
            plan.stories[0].related_story_ids = ["REQ-002"]
            plan.stories[2].related_story_ids = None

        await self.run_plan(configure=route, baseline_review=True, dual_review=True)
        self.assertEqual(self.reviews, ["REQ-003"])
        self.assertCountEqual(self.writers, ["REQ-001", "REQ-002", "REQ-003"])
        await self.run_plan(configure=route, baseline_review=True, dual_review=False)
        self.assertIn("REQ-001", self.reviews)
        self.assertIn("REQ-002", self.reviews)

    async def test_initial_review_notes_reach_both_gates_without_repeat_story_checks(
        self,
    ):
        self.add_story()
        key = str(uuid4())
        reply = replace(
            self.request.messages[1],
            decision_records=((key, "How often?", "Daily."),),
        )
        note = AIMessage("user", "Keep the approved daily reporting window.")
        messages = (self.request.messages[0], reply, note)
        self.assertTrue(generation._initial_story_inputs(messages, (note,)))
        self.assertFalse(generation._fixed_story_inputs(messages))
        source = self.request.sources[0]
        detail = next(
            row for row in source.content.splitlines() if "Show details." in row
        )
        request = replace(
            self.request,
            messages=messages,
            sources=(
                replace(
                    source,
                    content=source.content.replace(
                        detail,
                        detail
                        + "\n"
                        + detail.replace("Show details.", "Show filters."),
                    ),
                ),
            ),
        )

        def route(plan):
            for story in plan.stories:
                story.related_story_ids = []
                story.context_sections = ["Details"]
            plan.stories[0].answer_ids = [key]

        draft = await self.run_plan(
            request=request,
            configure=route,
            baseline_review=True,
            dual_review=True,
            review_notes=(note,),
        )
        self.assertEqual(self.reviews, [])
        self.assertTrue(draft.rule_owners)
        self.assertTrue(
            generation._parallel_challenge(
                draft.output, messages, True, 1, True, (note,)
            )
        )
        counter = AsyncMock()
        counter.generate.return_value = _agent_result(
            StoryCounterexamples(gaps=[]), "c"
        )
        review = AsyncMock(return_value=draft)
        await generation.review_story_consistency(
            counter, request, draft.output, review, None, None, review_notes=(note,)
        )
        self.assertIn(note, counter.generate.await_args.args[0].messages)
        self.assertIn(reply, counter.generate.await_args.args[0].messages)

    async def test_typed_risk_incoming_and_outgoing_edges_keep_local_review(self):
        for obj, field, value in (
            (self.first, "dependencies", ["REQ-002"]),
            (self.second, "dependencies", ["REQ-001"]),
            (self.second, "requirement_type", "control"),
            (self.second, "priority", "decision_required"),
            (self.second.implementation_details[0], "area", "identity_security"),
            (self.second.acceptance_scenarios[0], "scenario_type", "consent"),
            (self.second.acceptance_scenarios[0], "scenario_type", "permission"),
            (self.second.acceptance_scenarios[0], "scenario_type", "recovery"),
            (self.second.acceptance_scenarios[0], "then", "Apply answer A-001."),
        ):
            with (
                self.subTest(field=field, value=value),
                patch.object(obj, field, value),
            ):
                await self.run_plan(baseline_review=True)
                self.assertCountEqual(self.reviews, ["REQ-001", "REQ-002"])

    async def test_local_review_keeps_assignment_without_full_draft_instructions(self):
        provider = LifecycleProvider([self.draft])
        provider.generate = AsyncMock(wraps=provider.generate)
        await generate_stories(provider, self.request)
        writers = {
            sent.messages[-1].text: sent
            for sent in provider.requests
            if sent.response_schema is RequirementOutput
        }
        self.assertEqual(len(writers), 2)
        for call in provider.generate.await_args_list:
            sent = call.args[0]
            if sent.response_schema is not ArtifactQualityReview:
                continue
            if "requirements" not in json.loads(sent.sources[-1].content):
                continue
            assignments = [
                m.text
                for m in sent.messages
                if m.text.startswith("Assigned capability")
            ]
            self.assertEqual(len(assignments), 1)
            writer = writers.pop(assignments[0])
            self.assertIn(
                "Expand only the assigned capability", writer.messages[-2].text
            )
            self.assertNotIn(writer.messages[-2], sent.messages)
            self.assertEqual(
                [m for m in sent.messages if m.decision_records],
                [m for m in writer.messages if m.decision_records],
            )
        self.assertFalse(writers)

    async def test_incomplete_or_uncertain_context_keeps_local_review(self):
        source = self.request.sources[0]
        for text in (
            "Unsupported legacy format",
            source.content.replace("Supported", "Assumption", 1),
            source.content.replace("Supported", "Open item", 1),
        ):
            with self.subTest(text=text):
                request = replace(
                    self.request, sources=(replace(source, content=text),)
                )
                await self.run_plan(request=request, baseline_review=True)
                self.assertCountEqual(self.reviews, ["REQ-001", "REQ-002"])

        def assign_sections(plan):
            plan.stories[0].context_sections = ["Overview"]
            plan.stories[1].context_sections = ["Details"]

        await self.run_plan(configure=assign_sections, baseline_review=True)
        self.assertCountEqual(self.reviews, ["REQ-001", "REQ-002"])

        def shared_evidence(plan):
            for story in plan.stories:
                story.context_sections = ["Details"]

        await self.run_plan(configure=shared_evidence, baseline_review=True)
        self.assertCountEqual(self.reviews, ["REQ-001", "REQ-002"])

        for request in (
            replace(self.request, recovery=True),
            replace(
                self.request,
                messages=(*self.request.messages, AIMessage("user", "Not sure.")),
            ),
        ):
            await self.run_plan(request=request, baseline_review=True)
            self.assertCountEqual(self.reviews, ["REQ-001", "REQ-002"])

    async def test_full_baseline_review_still_blocks_publication(self):
        provider = LifecycleProvider([self.draft])
        generate = provider.generate
        source = self.request.sources[0]
        answer = uuid4()
        source = replace(
            source,
            content=source.content.replace(
                "Show totals.", f"Show totals daily. [Conversation answer | {answer}]"
            )
            + f"\n- Formal answer: [Conversation answer | {answer}]",
        )
        evidence = SimpleNamespace(
            system_version_id=uuid4(),
            artifact_id=source.artifact_id,
            fingerprint="approved",
            source=source,
            additional=(),
            prior=None,
            review_messages=(),
            generation_messages=self.request.messages[1:],
        )

        async def track(sent):
            if sent.response_schema is ArtifactQualityReview:
                rows = json.loads(sent.sources[-1].content).get("requirements")
                if rows:
                    self.reviews.append([row["requirement_id"] for row in rows])
                if rows and len(rows) == 2:
                    self.assertIn(compact_context_citations(source), sent.sources)
                    self.assertIn(package_decisions(source)[0], sent.messages)
                    self.assertNotIn(self.request.messages[1], sent.messages)
                    raise ProviderUnavailableError("provider_timeout")
            result = await generate(sent)
            if sent.response_schema is StoryPlan:
                result.output.stories[0].answer_ids = [str(answer)]
                result.output.stories[1].answer_ids = []
            return result

        async def fail(_session, _handle, error):
            raise error

        provider.generate = track
        with (
            patch.object(
                generation.ArtifactEvidenceService, "load", return_value=evidence
            ),
            patch.object(generation.ExecutionService, "start"),
            patch.object(generation, "fail_provider", fail),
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
                provider,
                MemoryArtifactStorage(),
                uuid4(),
            )
        self.assertEqual(error.exception.error_code, "provider_timeout")
        self.assertEqual(self.reviews, [["REQ-001"], ["REQ-001", "REQ-002"]])
        stage.assert_not_awaited()

    async def test_recoverable_proof_error_preserves_other_admitted_review(self):
        storage = MemoryArtifactStorage()
        started = asyncio.Event()
        interrupted = asyncio.Event()
        completed = []
        error = InvalidReviewResponseError()

        async def review(_provider, _writing, story, calls, *_args, **_kwargs):
            if story.requirement_id == "REQ-001":
                await started.wait()
                interrupted.set()
                raise error
            started.set()
            await interrupted.wait()
            await asyncio.sleep(0)
            completed.append(story.requirement_id)
            return calls[0]

        for parallel in (True, False):
            started.clear()
            interrupted.clear()
            completed.clear()
            with patch(
                "core.v1.services.requirements.story_generation._review_story", review
            ):
                with self.assertRaises(InvalidReviewResponseError) as raised:
                    await self.run_plan(
                        storage=storage,
                        checkpoint_scope=f"batch-{parallel}",
                        allow_speculation=parallel,
                        baseline_review=parallel,
                        configure=lambda plan: plan.stories[1].answer_ids.append(
                            "A-001"
                        ),
                    )
                self.assertIs(raised.exception, error)
                self.assertEqual(completed, ["REQ-002"])

    async def test_unresumable_review_failures_cancel_siblings_immediately(self):
        started = asyncio.Event()
        cancelled = asyncio.Event()
        stopped = InvalidReviewResponseError()
        stopped.retry_stopped = True

        async def review(_provider, _writing, story, _calls, *_args, **_kwargs):
            if story.requirement_id == "REQ-001":
                await started.wait()
                raise failure
            started.set()
            try:
                await asyncio.Future()
            finally:
                cancelled.set()

        with patch(
            "core.v1.services.requirements.story_generation._review_story", review
        ):
            for failure, storage in (
                (ProviderUnavailableError("provider_timeout"), MemoryArtifactStorage()),
                (stopped, MemoryArtifactStorage()),
                (InvalidReviewResponseError(), None),
            ):
                started.clear()
                cancelled.clear()
                with self.subTest(error=failure.error_code, durable=bool(storage)):
                    with self.assertRaises(ProviderUnavailableError) as raised:
                        await self.run_plan(storage=storage, checkpoint_scope="failure")
                    self.assertIs(raised.exception, failure)
                    self.assertTrue(cancelled.is_set())

    async def test_writers_wait_for_claim_assignment_then_overlap_full_recheck(self):
        source = self.request.sources[0]
        source = replace(
            source, content=source.content.replace("Show totals.", "BR-11 Show totals.")
        )
        provider = LifecycleProvider([self.draft])
        generate = provider.generate
        writer = asyncio.Event()
        actions = []
        original = None

        async def track(sent):
            nonlocal original
            if sent.response_schema is StoryPlanPatch:
                self.assertIn("BR-11", sent.messages[-1].text)
                self.assertFalse(writer.is_set())
                actions.append("repair")
                row = original.model_copy(update={"outcome": "BR-11 Show totals."})
                return _agent_result(StoryPlanPatch(stories=[row]), "patch")
            if sent.response_schema is RequirementOutput:
                self.assertIn("repair", actions)
                writer.set()
            result = await generate(sent)
            if sent.response_schema is StoryPlan:
                original = result.output.stories[0]
                original.outcome = "Show totals."
            if sent.response_schema is ArtifactQualityReview:
                rows = json.loads(sent.sources[-1].content).get("stories")
                if rows:
                    self.assertEqual(rows[0]["outcome"], "BR-11 Show totals.")
                    await writer.wait()
                    actions.append("review")
                    check = result.output.coverage[0]
                    check.evidence = "BR-11 Show totals."
                    check.candidate_location = "/stories/0/outcome"
                    check.candidate_quote = rows[0]["outcome"]
            return result

        provider.generate = track
        async with asyncio.timeout(3):
            result = await generate_stories(
                provider, replace(self.request, sources=(source,)), baseline_review=True
            )
        self.assertEqual(actions, ["repair", "review"])
        self.assertEqual(len(result.output.requirements), 2)

    async def test_newly_exposed_routing_gap_gets_one_bounded_verified_repair(self):
        self.add_story()
        await self.assert_routing_recovery(unresolved=False)
        await self.assert_routing_recovery(unresolved=True)

    async def assert_routing_recovery(self, *, unresolved):
        provider = LifecycleProvider([self.draft])
        generate = provider.generate
        edits, checks = [], []

        async def track(sent):
            if sent.response_schema is StoryPlanPatch:
                row = checks[-1][len(edits)]
                edits.append(row["requirement_id"])
                row = {**row, "context_sections": ["Overview", "Details"]}
                return _agent_result(StoryPlanPatch(stories=[row]), "patch")
            result = await generate(sent)
            if sent.response_schema is ArtifactQualityReview:
                rows = json.loads(sent.sources[-1].content).get("stories")
                if rows:
                    checks.append(rows)
                    if len(edits) < 3 or unresolved:
                        index = len(edits) % 3
                        result.output.findings.append(
                            ReviewFinding(
                                location=f"/stories/{index}/context_sections",
                                item_key=rows[index]["requirement_id"],
                                issue="A required heading is missing.",
                                evidence="Show totals.",
                                correction="Include the shared Overview heading.",
                                severity="material",
                                confidence="high",
                            )
                        )
            if sent.response_schema is RequirementOutput:
                self.assertFalse(unresolved)
                self.assertEqual(len(checks), 4)
            return result

        provider.generate = track
        job = generate_stories(
            provider,
            self.request,
            storage=MemoryArtifactStorage(),
            checkpoint_scope="current",
            allow_speculation=False,
        )
        if unresolved:
            with self.assertRaises(QualityReviewError):
                await job
        else:
            self.assertEqual(len((await job).output.requirements), 3)
        self.assertEqual(edits, ["REQ-001", "REQ-002", "REQ-003"])
        self.assertEqual(len(checks), 4)

    async def test_explicit_retry_repairs_last_rejected_plan_without_replanning(self):
        provider = LifecycleProvider([self.draft])
        generate = provider.generate
        storage = MemoryArtifactStorage()
        patches, reviews = [], []

        async def track(sent):
            if sent.response_schema is StoryPlan:
                self.assertFalse(reviews, "Retry must resume the saved plan")
            if sent.response_schema is StoryPlanPatch:
                self.assertIn(reviews[-1]["outcome"], sent.messages[-1].text)
                patches.append(f"Revised outcome {len(patches) + 1}")
                row = {**reviews[-1], "outcome": patches[-1]}
                return _agent_result(StoryPlanPatch(stories=[row]), "patch")
            result = await generate(sent)
            if sent.response_schema is ArtifactQualityReview:
                stories = json.loads(sent.sources[-1].content).get("stories")
                if stories:
                    reviews.append(stories[0])
                    if len(patches) < 5:
                        result.output.findings.append(
                            ReviewFinding(
                                location="/stories/0/outcome",
                                issue="Incomplete capability",
                                evidence="Show totals.",
                                correction="Describe how the user sees the totals.",
                                severity="material",
                                confidence="high",
                            )
                        )
            if sent.response_schema is RequirementOutput:
                self.assertEqual(reviews[-1]["outcome"], "Revised outcome 5")
            return result

        provider.generate = track

        async def run():
            return await generate_stories(
                provider,
                self.request,
                storage=storage,
                checkpoint_scope="same-approved-context",
                allow_speculation=False,
            )

        for expected in (2, 4):
            with self.assertRaises(QualityReviewError):
                await run()
            self.assertEqual(len(patches), expected)
            self.assertEqual(len(reviews), expected + 1)
        result = await run()
        self.assertEqual(len(patches), 5)
        self.assertEqual([r["outcome"] for r in reviews[1:]], patches)
        self.assertEqual(len(result.output.requirements), 2)

    async def test_failed_speculation_pays_for_writers_but_never_reviews_them(self):
        provider = LifecycleProvider([self.draft])
        generate = provider.generate
        written = asyncio.Event()

        async def track(sent):
            if sent.response_schema is ArtifactQualityReview:
                self.assertIn("stories", json.loads(sent.sources[-1].content))
                await written.wait()
                raise ProviderUnavailableError("provider_timeout")
            result = await generate(sent)
            if sent.response_schema is RequirementOutput:
                self.writers.append(result.output.requirement_id)
                if len(self.writers) == 2:
                    written.set()
            return result

        provider.generate = track
        async with asyncio.timeout(3):
            with self.assertRaises(ProviderUnavailableError):
                await generate_stories(provider, self.request, baseline_review=True)
        self.assertCountEqual(self.writers, ["REQ-001", "REQ-002"])

    async def test_two_slots_keep_scoped_writers_behind_initial_review(self):
        for route, opt_in, early in (
            ("sections", True, []),
            ("rows", True, []),
            ("mixed", True, ["REQ-001"]),
            ("sections", False, ["REQ-001", "REQ-002"]),
            ("corrected", True, []),
            ("shared", True, ["REQ-001"]),
        ):
            with self.subTest(route=route, opt_in=opt_in):
                async with asyncio.timeout(3):
                    await self.assert_schedule(route, opt_in, early)

    async def test_scoped_writers_wait_for_settled_inputs_and_recheck_changed_scope(
        self,
    ):
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3):
            for route, early in (
                ("sections", ["REQ-001", "REQ-002"]),
                ("mixed", ["REQ-001", "REQ-002"]),
                ("rows", ["REQ-001", "REQ-002"]),
                ("corrected", ["REQ-001", "REQ-002"]),
                ("notes", []),
                ("recovery", []),
                ("no_overlap", []),
            ):
                with self.subTest(route=route):
                    async with asyncio.timeout(3):
                        await self.assert_schedule(route, True, early)

    def add_story(self):
        next_item = self.second.model_copy(deep=True)
        next_item.requirement_id = f"REQ-{len(self.draft.output.requirements) + 1:03d}"
        for scenario in next_item.acceptance_scenarios:
            scenario.scenario_id = scenario.scenario_id.replace(
                "REQ-002", next_item.requirement_id
            )
        self.draft.output.requirements.append(next_item)

    async def test_plan_and_longer_slices_share_one_wave_within_the_limit(self):
        self.add_story()
        source = self.request.sources[0]
        content = source.content.replace(
            "Show details.", "Show details and an itemized breakdown of the totals."
        )
        base = replace(self.request, sources=(replace(source, content=content),))
        for count in (3, 4):
            if count == 4:
                self.add_story()
            for request in (base, replace(base, messages=base.messages[:1])):
                with self.subTest(answers=len(request.messages) > 1, count=count):
                    await self.assert_one_wave(request)

    async def test_settled_slices_fill_vacant_slots_before_plan_passes(self):
        self.add_story()
        self.add_story()
        for mixed in (False, True):
            with self.subTest(mixed=mixed):
                await self.assert_one_wave(self.request, refill=True, mixed=mixed)

    async def assert_one_wave(self, request, *, refill=False, mixed=False):
        provider = LifecycleProvider([self.draft])
        generate = provider.generate
        started = asyncio.Event()
        checked = asyncio.Event()
        active = peak = 0
        written = []

        async def track(sent):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            try:
                result = await generate(sent)
                if sent.response_schema is StoryPlan:
                    for i, story in enumerate(result.output.stories):
                        story.context_sections = ["Overview" if i == 1 else "Details"]
                        if mixed and i < 2:
                            story.context_sections = ["Overview", "Details"]
                elif sent.response_schema is RequirementOutput:
                    written.append(result.output.requirement_id)
                    if len(written) == 2:
                        started.set()
                    if not refill or len(written) > 2:
                        await checked.wait()
                elif sent.response_schema is ArtifactQualityReview:
                    if "stories" in json.loads(sent.sources[-1].content):
                        await started.wait()
                        if refill:
                            self.assertEqual(len(written), 4)
                        else:
                            self.assertCountEqual(written, ["REQ-001", "REQ-003"])
                        checked.set()
                    else:
                        self.assertTrue(checked.is_set())
                return result
            finally:
                active -= 1

        provider.generate = track
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3):
            async with asyncio.timeout(3):
                result = await generate_stories(
                    provider, request, baseline_review=True, dual_review=refill
                )
        ids = [r.requirement_id for r in self.draft.output.requirements]
        self.assertEqual(peak, 3)
        self.assertCountEqual(written, ids)
        self.assertEqual([s.requirement_id for s in result.output.requirements], ids)

    async def test_one_overflow_writer_can_overlap_but_never_publish_unreviewed(self):
        self.add_story()
        request = replace(self.request, messages=self.request.messages[:1])
        provider = LifecycleProvider([self.draft])
        generate = provider.generate
        started = asyncio.Event()
        calls = []

        async def track(sent):
            result = await generate(sent)
            if sent.response_schema is StoryPlan:
                for i, story in enumerate(result.output.stories):
                    story.context_sections = ["Overview" if i == 0 else "Details"]
            elif sent.response_schema is RequirementOutput:
                calls.append(result.output.requirement_id)
                started.set()
            elif sent.response_schema is ArtifactQualityReview:
                await started.wait()
                self.assertEqual(calls, ["REQ-003"])
            return result

        provider.generate = track
        async with asyncio.timeout(2):
            result = await generate_stories(provider, request, baseline_review=True)
        ids = ["REQ-001", "REQ-002", "REQ-003"]
        self.assertCountEqual(calls, ids)
        self.assertEqual([s.requirement_id for s in result.output.requirements], ids)

    async def test_recoverable_linked_failure_saves_admitted_peer_before_retry(self):
        self.add_story()
        started = asyncio.Event()
        interrupted = asyncio.Event()
        completed = []
        error = InvalidReviewResponseError()

        def configure(plan):
            for row in plan.stories[1:]:
                row.answer_ids = []

        async def review(provider, request, story, calls, *_args, **_kwargs):
            if story.requirement_id == "REQ-001":
                await self.writers_ready.wait()
                item = calls[0].output.model_copy(
                    update={"dependencies": ["REQ-002", "REQ-003"]}
                )
                return replace(calls[0], output=item)
            if story.requirement_id == "REQ-002":
                await started.wait()
                interrupted.set()
                raise error
            started.set()
            await interrupted.wait()
            completed.append(story.requirement_id)
            # No new follow-up call is admitted after the first error.
            await provider.generate(request)
            self.fail("A paused batch dispatched another request.")

        with (
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 4),
            patch(
                "core.v1.services.requirements.story_generation._review_story", review
            ),
            self.assertRaises(InvalidReviewResponseError) as failure,
        ):
            await self.run_plan(
                storage=MemoryArtifactStorage(),
                checkpoint_scope="linked",
                baseline_review=True,
                configure=configure,
            )
        self.assertIs(failure.exception, error)
        self.assertEqual(completed, ["REQ-003"])
        self.assertEqual(len(self.writers), 3)

    async def test_linked_review_overlaps_an_unrelated_unfinished_review(self):
        self.add_story()
        self.first.dependencies = ["REQ-002"]
        provider = LifecycleProvider([self.draft])
        generate = provider.generate
        linked = asyncio.Event()
        reviews = []

        async def track(sent):
            result = await generate(sent)
            if sent.response_schema is StoryPlan:
                result.output.stories[1].answer_ids = []
            if sent.response_schema is ArtifactQualityReview:
                rows = json.loads(sent.sources[-1].content).get("requirements")
                if rows:
                    key = rows[0]["requirement_id"]
                    reviews.append(key)
                    if key == "REQ-002":
                        linked.set()
                    if key == "REQ-003":
                        await linked.wait()
            return result

        provider.generate = track
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 4):
            async with asyncio.timeout(2):
                result = await generate_stories(
                    provider, self.request, baseline_review=True
                )
        expected = ["REQ-001", "REQ-002", "REQ-003"]
        self.assertCountEqual(reviews, expected)
        self.assertEqual(
            [s.requirement_id for s in result.output.requirements], expected
        )

    async def test_repaired_links_schedule_each_target_once_and_merge_in_plan_order(
        self,
    ):
        self.add_story()
        self.add_story()
        self.first.dependencies = ["REQ-002"]
        self.draft.output.requirements[3].dependencies = ["REQ-002"]
        seen = []
        provider = LifecycleProvider([self.draft])
        generate = provider.generate

        async def track(sent):
            result = await generate(sent)
            if sent.response_schema is StoryPlan:
                for row in result.output.stories[1:3]:
                    row.answer_ids = []
            return result

        async def review(provider, request, story, calls, *args, **kwargs):
            seen.append(story.requirement_id)
            await asyncio.sleep(0)
            if story.requirement_id == "REQ-002":
                item = calls[0].output.model_copy(update={"dependencies": ["REQ-003"]})
                return replace(calls[0], output=item)
            return calls[0]

        provider.generate = track
        with (
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 5),
            patch(
                "core.v1.services.requirements.story_generation._review_story", review
            ),
        ):
            result = await generate_stories(
                provider, self.request, baseline_review=True
            )
        expected = ["REQ-001", "REQ-002", "REQ-003", "REQ-004"]
        self.assertCountEqual(seen, expected)
        self.assertEqual(
            [s.requirement_id for s in result.output.requirements], expected
        )
        self.assertEqual(result.output.requirements[1].dependencies, ["REQ-003"])

    async def test_ready_reviewers_do_not_queue_behind_later_drafts(self):
        self.add_story()
        self.add_story()
        provider = LifecycleProvider([self.draft])
        generate = provider.generate
        first_wave = asyncio.Event()
        timeline = []

        async def track(sent):
            result = await generate(sent)
            if sent.response_schema is StoryPlan:
                for index, row in enumerate(result.output.stories):
                    row.context_sections = ["Details" if index % 2 else "Overview"]
            elif sent.response_schema is RequirementOutput:
                timeline.append("write")
                if len(timeline) == 2:
                    first_wave.set()
            elif sent.response_schema is ArtifactQualityReview:
                if "stories" in json.loads(sent.sources[-1].content):
                    await first_wave.wait()
                    timeline.append("approved")
                else:
                    timeline.append("review")
            return result

        provider.generate = track
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3):
            async with asyncio.timeout(3):
                await generate_stories(provider, self.request, baseline_review=True)
        self.assertEqual(timeline[:4], ["write", "write", "approved", "review"])
        self.assertEqual(timeline.count("write"), 4)
        self.assertEqual(timeline.count("review"), 4)

    async def test_sliced_writer_gets_bounded_handoffs_without_unassigned_answers(self):
        for decisions, size, linked, expected in (
            (False, 500, False, True),
            (True, 500, False, False),
            (True, 500, True, True),
            (True, 5000, True, False),
            (False, 5000, False, False),
        ):
            with self.subTest(decisions=decisions, size=size):
                provider = LifecycleProvider([self.draft])
                original = provider.generate
                outcome = "Retain the current record on replay. " + ("x" * size)
                source = self.request.sources[0]
                content = source.content.replace(
                    "Show details.", "Hidden rule. " + "y" * 6000
                )
                request = replace(
                    self.request,
                    sources=(replace(source, content=content),),
                    messages=self.request.messages
                    if decisions
                    else self.request.messages[:1],
                )

                async def generate(
                    sent, original=original, outcome=outcome, linked=linked
                ):
                    result = await original(sent)
                    if sent.response_schema is StoryPlan:
                        first, second = result.output.stories
                        first.context_sections = ["Overview"]
                        second.context_sections = ["Details"]
                        first.answer_ids = []
                        if linked:
                            first.related_story_ids = ["REQ-002"]
                            second.related_story_ids = ["REQ-001"]
                        second.outcome = outcome
                    return result

                provider.generate = generate
                await generate_stories(provider, request, baseline_review=True)
                writer = next(
                    r
                    for r in provider.requests
                    if r.response_schema is RequirementOutput
                    and '"requirement_id":"REQ-001"' in r.messages[-1].text
                )
                self.assertNotIn("Hidden rule.", writer.sources[0].content)
                self.assertFalse(any(m.decision_records for m in writer.messages))
                self.assertEqual(outcome in writer.messages[-1].text, expected)

    async def assert_schedule(self, route, opt_in, early):
        request = self.request
        if route == "shared":
            request = replace(request, messages=request.messages[:1])
        if route == "notes":
            request = replace(
                request, messages=(*request.messages, AIMessage("user", "Uncertain."))
            )
        if route == "recovery":
            request = replace(request, recovery=True)
        if route == "rows":
            source = request.sources[0]
            text = source.content.replace("\n\n## Details\n\n", "\n")
            request = replace(request, sources=(replace(source, content=text),))
        provider = LifecycleProvider([self.draft])
        generate = provider.generate
        started = asyncio.Event()
        written, scopes, progress = [], [], []
        reviewed = []

        async def track(sent):
            if sent.response_schema is StoryPlanPatch:
                if route == "shared":
                    updated = {**scopes[0][0], "exclusive_context_sections": []}
                else:
                    updated = {
                        **scopes[0][1],
                        "context_sections": ["Overview", "Details"],
                    }
                return _agent_result(StoryPlanPatch(stories=[updated]), "patch")
            result = await generate(sent)
            if sent.response_schema is StoryPlan:
                first, second = result.output.stories
                first.context_sections = ["Overview"]
                second.context_sections = ["Details"]
                if route == "shared":
                    first.context_sections = second.context_sections = []
                    first.exclusive_context_sections = ["Details"]
                elif route == "mixed":
                    first.context_sections.append("Details")
                elif route == "rows":
                    second.context_sections = ["Overview"]
                    from core.v1.services.requirements.story_scope import (
                        statement_headings,
                    )

                    labels = {
                        line: uid
                        for uid, (_, line) in statement_headings(
                            request.sources
                        ).items()
                    }
                    first.context_statement_ids = [labels[5]]
                    second.context_statement_ids = [labels[6]]
            elif sent.response_schema is RequirementOutput:
                written.append(result.output.requirement_id)
                if route == "corrected" and result.output.requirement_id == "REQ-002":
                    title = (
                        "Corrected"
                        if "Show totals." in sent.sources[0].content
                        else "Superseded"
                    )
                    result = replace(
                        result, output=result.output.model_copy(update={"title": title})
                    )
                if len(written) in (len(early), len(expected)):
                    started.set()
            elif sent.response_schema is ArtifactQualityReview:
                candidate = json.loads(sent.sources[-1].content)
                scope = candidate.get("stories")
                if "requirements" in candidate:
                    reviewed.append(candidate["requirements"][0]["title"])
                if scope:
                    scopes.append(scope)
                    if len(scopes) > 1 or early:
                        await started.wait()
                    else:
                        await asyncio.sleep(0)
                    if opt_in:
                        self.assertFalse(reviewed)
                    if len(scopes) == 1:
                        self.assertCountEqual(written, early)
                        if route in {"corrected", "shared"}:
                            started.clear()
                            result.output.findings.append(
                                ReviewFinding(
                                    location="/stories/0/exclusive_context_sections"
                                    if route == "shared"
                                    else "/stories/1/context_sections",
                                    issue="Missing source",
                                    evidence="Overview",
                                    correction="Include the overview.",
                                    severity="material",
                                    confidence="high",
                                )
                            )
                    else:
                        self.assertCountEqual(written, expected)
            return result

        provider.generate = track
        expected = ["REQ-001", "REQ-002"]
        if route == "corrected" and early:
            expected.append("REQ-002")
        result = await generate_stories(
            provider,
            request,
            progress.append,
            baseline_review=opt_in,
            allow_speculation=route != "no_overlap",
        )
        self.assertEqual(len(scopes), 2 if route in {"corrected", "shared"} else 1)
        messages = [p["message"] for p in progress if p["step"] == "reviewing_scope"]
        self.assertIn("alongside" if early else "before", messages[0])
        self.assertCountEqual(written, expected)
        if route == "corrected":
            self.assertNotIn("Superseded", reviewed)
            self.assertEqual(reviewed.count("Corrected"), 1)
            self.assertEqual(result.output.requirements[1].title, "Corrected")
        self.assertEqual(
            [row.requirement_id for row in result.output.requirements],
            ["REQ-001", "REQ-002"],
        )
