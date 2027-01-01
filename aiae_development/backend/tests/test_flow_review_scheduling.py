"""Exercise Data Flow review ordering with a local provider."""

import asyncio
import json
import re
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import UUID

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
)
from core.v1.services.agents.runtime.quality_review_models import ReviewCoveragePatch
from core.v1.services.data_design.evidence import DataDesignEvidence, EvidenceItem
from core.v1.services.data_design.flow_review import (
    FlowChecks,
    ScenarioReviewError,
    _global_baseline,
    review_flow,
)
from core.v1.services.data_design.flow_views import FlowSelections, select_views
from core.v1.services.data_design.generation import (
    DataDesignGenerationService,
    _design_request,
    _DesignInputs,
    _FlowReviewRecovery,
)
from core.v1.services.data_design.model_integrity import (
    GeneratedCreationField,
    apply_generated_write,
)
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    DataFlowScenarioExclusion,
    RecordWrite,
    ScenarioRun,
)
from core.v1.services.data_design.specs import FLOW_SPEC
from core.v1.services.requirements.baseline_contract import compact_scenario_rows
from tests import test_flow_views as fixtures
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.test_data_design_lifecycle import flow_result
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ProviderUnavailableError


class FlowReviewSchedulingTests(unittest.IsolatedAsyncioTestCase):
    def test_global_baseline_shares_only_unanimous_status(self):
        text = "# Requirement Story Baseline\n## REQ-001 · Access\n" + "".join(
            f"### {key} · Positive · Check assignment\n\n"
            "- **Coverage status:** specified\n"
            "- **Coverage rationale:** Require a current grant.\n"
            "- **Given:** The reviewer is assigned.\n"
            "- **When:** The reviewer saves.\n"
            "- **Then:** Record the decision once.\n"
            for key in self.cases
        )
        source = AISource(
            UUID(int=1), "stories.md", "requirement_baseline", "text/markdown", text
        )
        compact = _global_baseline(source)
        self.assertIn(
            "All scenario rows have Coverage status specified", compact.content
        )
        expected = compact_scenario_rows(source, keep_headings=True)
        self.assertEqual(_global_baseline(expected), compact)
        rows = [line for line in compact.content.splitlines() if line.startswith("[")]
        restored = [["specified", *json.loads(row)] for row in rows]
        self.assertEqual(
            restored,
            [
                json.loads(row)
                for row in expected.content.splitlines()
                if row.startswith("[")
            ],
        )
        self.assertEqual(len(rows), len(self.cases))
        self.assertTrue(all(key in compact.content for key in self.cases))
        mixed = replace(
            source, content=text.replace("specified", "decision_required", 1)
        )
        self.assertEqual(
            _global_baseline(mixed), compact_scenario_rows(mixed, keep_headings=True)
        )

    def setUp(self):
        self.graph = flow_result().output.business_flow()
        self.graph.steps[0].requirement_ids.append("REQ-002")
        self.cases = [f"REQ-001-SC-{n:02}" for n in range(1, 49)]
        self.graph.scenario_paths = [
            self.graph.scenario_paths[0].model_copy(update={"scenario_id": key})
            for key in self.cases
        ]
        self.calls = []
        self.requests = []
        self.extra_sources = ()
        self.storage = MemoryArtifactStorage()
        self.reject = None

    async def generate(self, request):
        ids = request.messages[-1].text.partition("Required coverage IDs: ")[2]
        keys = json.loads(ids) if ids else ["shared control"]
        self.calls.append(keys)
        self.requests.append(request)
        findings = []
        if self.reject in keys:
            findings.append(
                dict(
                    item_key=None,
                    location="/steps/0/description",
                    issue="Missing permission check",
                    correction="Check before release",
                    evidence="Consent",
                    severity="material",
                    confidence="high",
                )
            )
        rows = [
            dict(
                evidence=key,
                candidate_location="/steps/0/description",
                candidate_quote=self.graph.steps[0].description,
                status="covered",
                explanation="Verified",
            )
            for key in keys
        ]
        for i, exclusion in enumerate(self.graph.non_flow_scenarios):
            for row in rows:
                if row["evidence"] == exclusion.scenario_id:
                    row["candidate_location"] = f"/non_flow_scenarios/{i}/reason"
                    row["candidate_quote"] = exclusion.reason
        return _agent_result(
            dict(coverage=rows, findings=findings, decision_checks=[]), "r"
        )

    def baseline_source(self):
        # The third batch is shorter in characters but larger in UTF-8 bytes.
        baseline = "## REQ-001 · Contact\n" + "".join(
            f"### {key} · {'界' if i >= 32 else 'AB'}\n"
            for i, key in enumerate(self.cases)
        )
        baseline += "## REQ-002 · Record consent\n"
        return AISource(
            UUID(int=1), "stories.md", "requirement_baseline", "text/markdown", baseline
        )

    async def review(self, width, messages=(), **options):
        request = AIRequest(
            "Flow",
            messages,
            (self.baseline_source(), *self.extra_sources),
            DataFlowDesign,
            "fake",
            "v1",
            "low",
        )
        with (
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", width),
            patch.object(gemini_config, "GEMINI_FLOW_MERGE_GLOBAL_REVIEWS", False),
        ):
            return await review_flow(
                SimpleNamespace(generate=self.generate),
                request,
                self.graph,
                required_coverage_ids={"REQ-001", "REQ-002", *self.cases},
                focus="Check consent",
                storage=self.storage,
                include_generation_contract=False,
                require_candidate_quotes=True,
                enforce_source_inventory=False,
                **options,
            )

    async def test_er_preparation_uses_only_spare_slots_after_batch_planning(self):
        self.cases = self.cases[:43]
        self.graph.scenario_paths = self.graph.scenario_paths[:43]
        started = []
        for width in (4, 6, 8):
            self.storage = MemoryArtifactStorage()
            await self.review(
                width, on_spare_slot=lambda width=width: started.append(width)
            )
        self.assertEqual(started, [8])

    async def test_owner_edit_rechecks_selected_path_and_shared_behavior(self):
        await self.review(6, decision_messages=())
        prior = self.graph.model_copy(deep=True)
        target = self.cases[0]
        messages = (AIMessage("user", "Clarify this outcome.", revision_target=target),)
        opts = dict(
            decision_messages=(), reviewed_parent=prior, selected_scenario=target
        )
        self.calls.clear()
        await self.review(6, messages, **opts)
        self.assertEqual(
            self.calls,
            [["REQ-001", "REQ-002"], ["shared control"], ["shared control"], [target]],
        )
        self.calls.clear()
        self.graph.steps[0].rules.append("Log permission before releasing email.")
        await self.review(
            6, (replace(messages[0], text="Fix the shared rule."),), **opts
        )
        self.assertCountEqual(
            [key for batch in self.calls[3:] for key in batch], self.cases
        )

    async def test_owner_route_proof_requires_exact_parent_decisions_and_inputs(self):
        await self.review(6, decision_messages=())
        target = self.cases[0]
        parent = self.graph.model_copy(deep=True)
        other = parent.model_copy(update={"start_step_id": "STEP-002"})
        decision = AIMessage("user", "Answered: use the current permission.")
        for index, (base, decisions) in enumerate(
            [(other, ()), (parent, (decision,)), (parent, ())]
        ):
            self.calls.clear()
            if index == 2:
                self.extra_sources = (
                    AISource(
                        UUID(int=8),
                        "mapping",
                        "data_mapping_feasibility",
                        "application/json",
                        "{}",
                    ),
                )
            messages = (
                *decisions,
                AIMessage("user", f"Apply edit {index}.", revision_target=target),
            )
            await self.review(
                6,
                messages,
                decision_messages=decisions,
                reviewed_parent=base,
                selected_scenario=target,
            )
            self.assertCountEqual(
                [key for batch in self.calls[3:] for key in batch], self.cases
            )

    async def test_owner_branch_edit_rechecks_other_scenarios_using_that_branch(self):
        self.shared_paths()
        await self.review(6, decision_messages=())
        prior = self.graph.model_copy(deep=True)
        self.graph.steps[-1].rules.append("Require a recorded grant.")
        target = self.cases[0]
        self.calls.clear()
        await self.review(
            6,
            (AIMessage("user", "Require the grant.", revision_target=target),),
            decision_messages=(),
            reviewed_parent=prior,
            selected_scenario=target,
        )
        self.assertEqual(
            self.calls[:3],
            [["REQ-001", "REQ-002"], ["shared control"], ["shared control"]],
        )
        self.assertCountEqual(
            [k for batch in self.calls[3:] for k in batch], self.cases[:8]
        )

    async def reviewed_creation(self):
        self.shared_paths()
        writer = self.graph.steps[-1]
        writer.record_writes = [
            RecordWrite(entity_id="ENT-001", operation="create", fields=["consent"])
        ]
        # Four additional paths start on a different step consuming the writer.
        consumer = self.graph.steps[0].model_copy(deep=True)
        consumer.step_id = "STEP-015"
        consumer.input_ids = [writer.step_id]
        consumer.transitions[0].to_step_id = "STEP-001"
        self.graph.steps.append(consumer)
        for path in self.graph.scenario_paths[8:12]:
            path.trigger_step_id = consumer.step_id
        for index, (step_id, inputs, description) in enumerate(
            [
                ("STEP-016", [consumer.step_id], "Check the downstream result."),
                ("STEP-017", ["ENT-001"], "Display the generated ID."),
            ],
            start=12,
        ):
            step = consumer.model_copy(
                update={
                    "step_id": step_id,
                    "input_ids": inputs,
                    "description": description,
                }
            )
            self.graph.steps.append(step)
            self.graph.scenario_paths[index].trigger_step_id = step_id
        source = AISource(
            UUID(int=7), "mapping", "data_mapping_feasibility", "application/json", "{}"
        )
        item = EvidenceItem(source.artifact_id, UUID(int=8), "approved", source)
        evidence = DataDesignEvidence(
            UUID(int=2),
            ArtifactClassification.INTERNAL,
            "initial",
            (item,),
            None,
            (),
            None,
            output_artifact_id=UUID(int=3),
        )
        await self.review(6, decision_messages=(), review_evidence=evidence)
        self.calls.clear()
        prior = self.graph
        change = GeneratedCreationField(
            step_id=writer.step_id,
            entity_id="ENT-001",
            field="generated_id",
            source_id="SRC-001",
        )
        self.graph = apply_generated_write(prior, change)
        return prior, replace(
            evidence,
            generated_write=change,
            prior_reviewed=True,
            prior=replace(item, artifact_id=evidence.output_artifact_id),
            output_artifact_id=UUID(int=4),
        )

    async def test_er_write_reviews_consuming_routes_and_all_global_checks(self):
        prior, evidence = await self.reviewed_creation()
        result = await self.review(
            6,
            (AIMessage("user", "Repair generated write."),),
            decision_messages=(),
            review_evidence=evidence,
            reviewed_parent=prior,
            write_focus="Review the added field.",
        )
        self.assertEqual(
            self.calls[:3], [["REQ-001", "REQ-002"], *[["shared control"]] * 2]
        )
        self.assertCountEqual(
            [key for group in self.calls[3:] for key in group], self.cases[:14]
        )
        self.assertTrue(set(self.cases) <= {c.evidence for c in result.output.coverage})

    async def test_er_write_cannot_inherit_stale_or_missing_parent_verdicts(self):
        prior, evidence = await self.reviewed_creation()
        for label, candidate in (
            (
                "parent",
                replace(
                    evidence, prior=replace(evidence.prior, artifact_id=UUID(int=91))
                ),
            ),
            ("unchecked", replace(evidence, prior_reviewed=False)),
            (
                "objects",
                replace(
                    evidence,
                    inputs=(replace(evidence.inputs[0], object_id=UUID(int=99)),),
                ),
            ),
            (
                "answers",
                replace(evidence, catalog_answers=(("permission", "withdrawn"),)),
            ),
            ("unrelated edit", evidence),
        ):
            with self.subTest(label=label):
                if label == "unrelated edit":
                    self.graph.steps[0].rules.append("Apply a second change.")
                self.calls.clear()
                await self.review(
                    6,
                    (AIMessage("user", f"Repair {label}."),),
                    decision_messages=(),
                    review_evidence=candidate,
                    reviewed_parent=prior,
                )
                self.assertCountEqual(
                    [key for group in self.calls[3:] for key in group], self.cases
                )

    async def test_er_write_rechecks_every_case_after_review_policy_changes(self):
        prior, evidence = await self.reviewed_creation()
        with patch(
            "core.v1.services.data_design.flow_review.ARTIFACT_REVIEW_VERSION",
            "updated",
        ):
            await self.review(
                6,
                (AIMessage("user", "Repair generated write."),),
                decision_messages=(),
                review_evidence=evidence,
                reviewed_parent=prior,
            )
        self.assertCountEqual(
            [key for group in self.calls[3:] for key in group], self.cases
        )

    async def test_queued_batches_keep_global_priority_ties_and_verdict_order(self):
        first, second, third = self.cases[:16], self.cases[16:32], self.cases[32:]
        for width, expected in (
            (5, [third, first, second]),
            (6, [first, second, third]),
        ):
            with self.subTest(width=width):
                self.storage = MemoryArtifactStorage()
                self.calls.clear()
                result = await self.review(width)
                self.assertEqual(self.calls[0], ["REQ-001", "REQ-002"])
                self.assertEqual(self.calls[1:3], [["shared control"]] * 2)
                self.assertEqual(self.calls[3:], expected)
                self.assertEqual(
                    [c.evidence for c in result.output.coverage[:48]], self.cases
                )

    def shared_paths(self):
        """Eight long paths followed by forty-eight sharing the same short route."""
        for index in range(49, 57):
            key = f"REQ-001-SC-{index:02}"
            self.cases.append(key)
            self.graph.scenario_paths.append(
                self.graph.scenario_paths[0].model_copy(update={"scenario_id": key})
            )
        # Retain STEP-001 in every excerpt to test the same citation throughout.
        first = self.graph.steps[0]
        target = "STEP-001"
        for i in range(3, 15):
            step = first.model_copy(deep=True)
            step.step_id = f"STEP-{i:03}"
            step.transitions[0].to_step_id = target
            target = step.step_id
            self.graph.steps.append(step)
        self.graph.start_step_id = target
        for path in self.graph.scenario_paths[:8]:
            path.trigger_step_id = target

    async def test_shared_routes_fit_fewer_checks_without_skipping_a_verdict(self):
        self.shared_paths()
        result = await self.review(6)
        self.assertEqual(
            self.calls[:3], [["REQ-001", "REQ-002"], *[["shared control"]] * 2]
        )
        self.assertEqual(len(self.calls[3:]), 3)
        self.assertLessEqual(max(map(len, self.calls[3:])), 24)
        self.assertCountEqual(
            [key for group in self.calls[3:] for key in group], self.cases
        )
        self.assertEqual([c.evidence for c in result.output.coverage[:56]], self.cases)
        self.calls.clear()
        await self.review(6)
        self.assertFalse(self.calls)
        self.graph.steps[0].rules.append("Check the current permission before release.")
        self.reject = self.cases[-1]
        with self.assertRaises(ScenarioReviewError):
            await self.review(6)
        self.assertCountEqual(
            [key for group in self.calls[3:] for key in group], self.cases
        )

    async def test_large_shared_route_evidence_keeps_original_bound(self):
        self.shared_paths()
        # A small graph can carry a large amount of scenario-specific text.
        render = _global_baseline

        def long_cases(source):
            return render(
                replace(source, content=source.content.replace("界", "界" * 500))
            )

        with patch(
            "core.v1.services.data_design.flow_review._global_baseline", long_cases
        ):
            await self.review(6)
        self.assertEqual(len(self.calls[3:]), 4)
        self.assertLessEqual(max(map(len, self.calls[3:])), 16)

    async def test_combined_path_size_includes_expanded_reference_messages(self):
        self.shared_paths()
        from core.v1.services.agents.runtime import quality_review

        original = quality_review._reference_messages

        def reference_messages(refs, output, **options):
            messages, reference_ids = original(refs, output, **options)
            if len(output.scenario_paths) > 16:
                messages = tuple(
                    replace(m, text=m.text + "x" * 20000) for m in messages
                )
            return messages, reference_ids

        with patch.object(quality_review, "_reference_messages", reference_messages):
            await self.review(6)
        self.assertLessEqual(max(map(len, self.calls[3:])), 16)

    async def test_truncated_batch_splits_once_without_replaying_other_checks(self):
        self.shared_paths()
        generate = self.generate
        truncated = []

        async def truncate(request):
            ids = request.messages[-1].text.partition("Required coverage IDs: ")[2]
            keys = json.loads(ids) if ids else []
            if len(keys) > 16:
                truncated.append(tuple(keys))
                raise ProviderUnavailableError("provider_output_truncated")
            if keys and keys[0] in {k for group in truncated for k in group}:
                self.assertTrue(request.recovery)
            return await generate(request)

        self.generate = truncate
        result = await self.review(6)
        self.assertTrue(truncated)
        self.assertEqual(len(set(truncated)), len(truncated))
        self.assertEqual([c.evidence for c in result.output.coverage[:56]], self.cases)
        self.assertEqual(
            self.calls[:3], [["REQ-001", "REQ-002"], *[["shared control"]] * 2]
        )
        self.assertCountEqual(
            [key for group in self.calls[3:] for key in group], self.cases
        )
        self.calls.clear()
        await self.review(6)
        self.assertFalse(self.calls)

        # A negative verdict in the second half still blocks the whole design.
        self.storage = MemoryArtifactStorage()
        self.reject = truncated[0][-1]
        with self.assertRaises(ScenarioReviewError) as blocked:
            await self.review(6)
        self.assertIn("Missing permission check", blocked.exception.detail)

    async def test_interrupted_shared_route_batch_resumes_with_smaller_groups(self):
        self.shared_paths()
        generate = self.generate

        async def truncate(request):
            ids = next(
                (
                    message.text.partition("Required coverage IDs: ")[2]
                    for message in request.messages
                    if "Required coverage IDs: " in message.text
                ),
                "",
            )
            keys = json.loads(ids) if ids else []
            if len(keys) > 16:
                raise ProviderUnavailableError("provider_timeout")
            if keys and "-SC-" in keys[0]:
                await asyncio.wait_for(asyncio.Event().wait(), timeout=2)
            return await generate(request)

        self.generate = truncate
        with self.assertRaises(ProviderUnavailableError):
            await self.review(6)
        self.generate = generate
        self.calls.clear()
        await self.review(6)
        scenarios = [group for group in self.calls if "-SC-" in group[0]]
        self.assertLessEqual(max(map(len, scenarios)), 16)
        self.assertCountEqual([key for group in scenarios for key in group], self.cases)

    async def test_pending_decisions_checked_against_their_actual_scenarios(self):
        question = f"Who can release {self.cases[0]} and {self.cases[-1]}?"
        self.graph.unresolved_questions = [question]
        before = self.graph.model_dump_json()
        await self.review(6)
        self.assertEqual(before, self.graph.model_dump_json())
        consistency = self.requests[0].sources[0].content
        self.assertIn(self.cases[0], consistency)
        self.assertIn(self.cases[-1], consistency)
        self.assertNotIn(self.cases[1], consistency)
        for request in self.requests[:3]:
            self.assertIn(question, request.sources[-1].content)
        for request in self.requests[3:]:
            self.assertNotIn(question, request.sources[-1].content)

        self.calls.clear()
        self.requests.clear()
        self.graph.unresolved_questions = ["Who signs off before release?"]
        self.graph.scenario_paths[18].required_step_ids = ["STEP-001"]
        result = await self.review(6)
        self.assertEqual(
            self.calls,
            [
                ["REQ-001", "REQ-002"],
                ["shared control"],
                ["shared control"],
                [self.cases[18]],
            ],
        )
        self.assertTrue(
            all(key in self.requests[0].sources[0].content for key in self.cases)
        )
        self.assertCountEqual(
            [row.evidence for row in result.output.coverage if "-SC-" in row.evidence],
            self.cases,
        )

    async def test_pending_decision_change_never_bypasses_global_failure(self):
        await self.review(6)
        self.calls.clear()
        self.graph.unresolved_questions = ["Can the author approve REQ-999-SC-01?"]
        self.reject = "REQ-001"
        with self.assertRaises(QualityReviewError):
            await self.review(6)
        self.assertEqual(
            self.calls, [["REQ-001", "REQ-002"], ["shared control"], ["shared control"]]
        )
        self.assertTrue(
            all(key in self.requests[-3].sources[0].content for key in self.cases)
        )
        self.calls.clear()
        with self.assertRaises(QualityReviewError):
            await self.review(6)
        self.assertEqual(self.calls, [])

    async def test_state_keeps_all_referenced_conditions_and_global_fallback(self):
        self.graph.unresolved_questions = [
            "Who can authorize release?",
            f"Who confirms {self.cases[17]}?",
        ]
        self.graph.steps[0].rules.append(f"Check the hold under {self.cases[8]}.")
        self.graph.steps[0].transitions[0].condition = f"Released per {self.cases[34]}"
        await self.review(6)
        for request in self.requests[:2]:
            req_text = next(
                s for s in request.sources if s.category == "requirement_baseline"
            ).content
            self.assertTrue(all(k in req_text for k in self.cases))
        state = self.requests[2]
        state_msg = "\n".join(m.text for m in state.messages)
        self.assertIn("Trace every", state_msg)
        self.assertIn("Do not infer", state_msg)
        text = next(
            s for s in state.sources if s.category == "requirement_baseline"
        ).content
        self.assertIn("## REQ-002", text)
        for i in (8, 17, 34):
            self.assertIn(self.cases[i], text)
        self.assertNotIn(self.cases[5], text)
        self.graph.steps[0].rules.append("Verify REQ-999-SC-02.")
        self.requests.clear()
        await self.review(6)
        self.assertTrue(
            all(k in self.requests[2].sources[0].content for k in self.cases)
        )

    async def test_excluded_scenario_and_reason_survive_all_global_projections(self):
        excluded = self.graph.scenario_paths.pop().scenario_id
        reason = "An independent reviewer checks delivery outside the application."
        self.graph.unresolved_questions = []
        self.graph.non_flow_scenarios = [
            DataFlowScenarioExclusion(scenario_id=excluded, reason=reason)
        ]
        await self.review(6)
        for request in self.requests[:3]:
            self.assertIn(excluded, request.sources[0].content)
            self.assertIn(reason, request.sources[-1].content)
            self.assertNotIn(self.cases[0], request.sources[0].content)
        self.assertEqual(
            sum(reason in r.sources[-1].content for r in self.requests[3:]), 1
        )

    def exclude_cases(self, *numbers):
        selected = [self.cases[i - 1] for i in numbers]
        self.graph.scenario_paths = [
            p for p in self.graph.scenario_paths if p.scenario_id not in selected
        ]
        self.graph.non_flow_scenarios = [
            DataFlowScenarioExclusion(
                scenario_id=key, reason=f"External audit for {key}"
            )
            for key in selected
        ]
        self.graph.unresolved_questions = []
        return selected

    def exclusion_verdicts(self, request, selected):
        text = request.messages[-1].text
        self.assertIn("Candidate keys and field text: ", text)
        refs = json.loads(text.partition("Candidate keys and field text: ")[2])
        self.assertCountEqual(request.candidate_reference_ids, refs)
        self.assertCountEqual([ref.partition("/")[0] for ref in refs], selected)
        self.assertCountEqual(
            refs.values(), [r.reason for r in self.graph.non_flow_scenarios]
        )
        self.assertEqual(
            [s.category for s in request.sources], ["requirement_baseline"]
        )
        self.assertTrue(all(k in request.sources[0].content for k in selected))
        self.assertNotIn(self.cases[-1], request.sources[0].content)
        return [
            dict(
                evidence=key.partition("/")[0],
                candidate_location="ref",
                candidate_reference=key,
                status="covered",
                explanation="Verified against its own approved case.",
            )
            for key in refs
        ]

    async def test_graph_checks_resume_grouped_exclusions_without_losing_runtime_rows(
        self,
    ):
        selected = self.exclude_cases(1, 3, 4, 5, 6, 8)
        generate = self.generate
        patches = []
        runtime = f"{self.cases[1]}: Verify the runtime guard"
        grouped = "REQ-001-SC-01, SC-03, SC-04, SC-05, SC-06, SC-08: External checks"

        async def review(request):
            if request.response_schema is ReviewCoveragePatch:
                patches.append(request)
                if len(patches) == 1:
                    raise ProviderUnavailableError("provider_timeout")
                self.assertIn(grouped, request.messages[-1].text)
                rows = self.exclusion_verdicts(request, selected)
                return _agent_result(dict(corrections=[], missing_coverage=rows), "r")
            result = await generate(request)
            if "Required coverage IDs: " not in request.messages[-1].text:
                # State and permission checks see the graph without case paths.
                rows = result.output["coverage"]
                rows[0]["evidence"] = runtime
                rows.append(
                    dict(
                        evidence=grouped,
                        candidate_location="/non_flow_scenarios/0/reason",
                        candidate_quote=self.graph.non_flow_scenarios[0].reason,
                        status="covered",
                        explanation="All six are external.",
                    )
                )
            return result

        self.generate = review
        with self.assertRaises(ProviderUnavailableError) as interrupted:
            await self.review(1, repair_review_citations=True)
        self.assertEqual(interrupted.exception.error_code, "provider_timeout")
        with self.assertNoLogs(
            "core.v1.services.agents.runtime.quality_review", level="WARNING"
        ):
            result = await self.review(1, repair_review_citations=True)
        self.assertEqual(len(patches), 3)
        self.assertEqual(patches[0], patches[1])
        self.assertEqual(self.calls.count(["shared control"]), 2)
        evidence = [row.evidence for row in result.output.coverage]
        self.assertNotIn(grouped, evidence)
        self.assertEqual(evidence.count(runtime), 2)
        for key in selected:
            self.assertEqual(evidence.count(key), 3)

    async def test_grouped_exclusions_recheck_each_case_and_preserve_other_verdicts(
        self,
    ):
        selected = self.exclude_cases(3, 4, 5, 6, 8)
        generate = self.generate
        patches = []
        reject = False

        async def grouped(request):
            if request.response_schema is ReviewCoveragePatch:
                patches.append(request)
                rows = self.exclusion_verdicts(request, selected)
                if reject:
                    rows[1].update(
                        status="conflict",
                        candidate_location="/non_flow_scenarios/1/reason",
                        candidate_reference=None,
                        explanation="This case requires an application action.",
                    )
                return _agent_result(dict(corrections=[], missing_coverage=rows), "r")
            result = await generate(request)
            if (
                "Required coverage IDs: " in request.messages[-1].text
                and '"REQ-002"' in request.messages[-1].text
            ):
                self.assertIn(
                    "Never combine IDs", "\n".join(m.text for m in request.messages)
                )
                result.output["coverage"].append(
                    dict(
                        evidence="REQ-001-SC-03, SC-04, SC-05, SC-06, SC-08",
                        candidate_location="/non_flow_scenarios/4/reason",
                        candidate_quote=self.graph.non_flow_scenarios[-1].reason,
                        status="covered",
                        explanation="These are external cases.",
                    )
                )
            return result

        self.generate = grouped
        result = await self.review(6, repair_review_citations=True)
        self.assertEqual(len(patches), 1)
        self.assertEqual(len(self.calls), 6)
        self.assertEqual(len(result.output.coverage), len(self.cases) + 5 + 4)
        for row in result.output.coverage:
            if row.evidence in selected:
                self.assertEqual(
                    row.candidate_quote, "External audit for " + row.evidence
                )
        reject = True
        self.storage = MemoryArtifactStorage()
        with self.assertRaises(QualityReviewError) as exc:
            await self.review(6, repair_review_citations=True)
        self.assertIn("requires an application action", exc.exception.detail)

    async def test_approved_permission_or_state_changes_invalidate_path_verdicts(self):
        self.graph.unresolved_questions = ["Who signs off before release?"]
        for role in ("Reviewer", "Manager"):
            self.extra_sources = (
                AISource(
                    UUID(int=2),
                    "context.md",
                    "context_package",
                    "text/markdown",
                    f"## Roles\n- **Supported:** Permission · {role} · release\n",
                ),
            )
            self.calls.clear()
            await self.review(6)
            self.assertCountEqual(
                [key for group in self.calls for key in group if "-SC-" in key],
                self.cases,
            )
        self.calls.clear()
        self.graph.steps[0].rules.append("Persist the approval before release.")
        await self.review(6)
        self.assertCountEqual(
            [key for group in self.calls for key in group if "-SC-" in key], self.cases
        )

    async def test_scenario_batches_share_one_baseline_split(self):
        with patch(
            "core.v1.services.data_design.evidence.re.split", wraps=re.split
        ) as split:
            await self.review(5)
        scans = [
            call
            for call in split.call_args_list
            if len(call.args) > 1
            and self.cases[0] in call.args[1]
            and self.cases[-1] in call.args[1]
        ]
        self.assertEqual(len(scans), 1)

    async def test_interrupted_review_retains_routes_after_regrouping(self):
        generate = self.generate

        async def interrupt(request):
            if self.cases[16] in request.messages[-1].text:
                raise ProviderUnavailableError("provider_timeout")
            return await generate(request)

        self.generate = interrupt
        with self.assertRaises(ProviderUnavailableError):
            await self.review(1)
        self.assertEqual(self.calls[-1], self.cases[:16])
        self.generate = generate
        self.calls.clear()
        self.graph.scenario_paths[0].additional_runs = [
            ScenarioRun(trigger_step_id="STEP-001", result_step_ids=["STEP-002"])
        ]
        result = await self.review(6)
        checked = [key for group in self.calls for key in group if "-SC-" in key]
        self.assertCountEqual(checked, [self.cases[0], *self.cases[16:32]])
        self.assertCountEqual(
            [row.evidence for row in result.output.coverage if "-SC-" in row.evidence],
            self.cases,
        )

    async def test_saved_draft_recheck_keeps_verified_cases_and_rechecks_controls(self):
        source = self.baseline_source()
        baseline = EvidenceItem(source.artifact_id, UUID(int=2), "baseline", source)
        evidence = DataDesignEvidence(
            UUID(int=3),
            ArtifactClassification.INTERNAL,
            "initial",
            (baseline,),
            None,
            (),
            None,
        )

        def saved(number):
            flow = AISource(
                UUID(int=number),
                FLOW_SPEC.filename,
                FLOW_SPEC.kind,
                "application/json",
                self.graph.model_dump_json(indent=2),
            )
            return EvidenceItem(flow.artifact_id, UUID(int=number + 100), "flow", flow)

        async def audit(current, *, omitted=()):
            inputs = _DesignInputs(
                _design_request(FLOW_SPEC, current, omitted, None),
                FLOW_SPEC,
                current,
                {"REQ-001", "REQ-002"},
                set(self.cases),
            )
            request = inputs.review_request
            if omitted:
                request = replace(request, sources=(source,))
            with (
                patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 1),
                patch.object(gemini_config, "GEMINI_FLOW_MERGE_GLOBAL_REVIEWS", False),
            ):
                return await review_flow(
                    SimpleNamespace(generate=self.generate),
                    request,
                    self.graph,
                    focus="Check consent",
                    storage=self.storage,
                    review_evidence=current,
                    **inputs.review_options,
                )

        generate = self.generate

        async def interrupt(request):
            if self.cases[16] in request.messages[-1].text:
                raise ProviderUnavailableError("provider_timeout")
            return await generate(request)

        self.generate = interrupt
        with self.assertRaises(ProviderUnavailableError):
            await audit(evidence)
        self.assertEqual(self.calls[3:], [self.cases[32:], self.cases[:16]])
        self.generate = generate
        self.calls.clear()
        result = await audit(replace(evidence, prior=saved(10)))
        self.assertEqual(
            self.calls[:3],
            [["REQ-001", "REQ-002"], ["shared control"], ["shared control"]],
        )
        self.assertEqual(self.calls[3:], [self.cases[16:32]])
        self.assertTrue(
            set(self.cases) <= {row.evidence for row in result.output.coverage}
        )

        # A changed path must still be reviewed across another draft identity.
        self.calls.clear()
        prior = saved(11)
        self.graph.scenario_paths[0].additional_runs = [
            ScenarioRun(trigger_step_id="STEP-001", result_step_ids=["STEP-002"])
        ]
        await audit(replace(evidence, prior=prior))
        self.assertEqual(self.calls[3:], [[self.cases[0]]])

        # A different approved object cannot inherit a prior review of identical text.
        self.calls.clear()
        await audit(
            replace(
                evidence,
                prior=saved(12),
                inputs=(replace(baseline, object_id=UUID(int=4)),),
            )
        )
        self.assertCountEqual(
            [key for group in self.calls[3:] for key in group], self.cases
        )

        # No other omitted input may silently disappear with the edit base.
        self.calls.clear()
        supplemental = AISource(
            UUID(int=5), "rule.md", "business_rules", "text/markdown", "New rule"
        )
        await audit(replace(evidence, prior=saved(13)), omitted=(supplemental,))
        self.assertCountEqual(
            [key for group in self.calls[3:] for key in group], self.cases
        )

    async def test_mapping_revision_rechecks_global_controls_and_changed_path(self):
        mapping = AISource(
            UUID(int=2),
            "mapping.json",
            "data_mapping_feasibility",
            "application/json",
            "{}",
        )
        self.extra_sources = (mapping,)
        await self.review(6)
        self.calls.clear()
        self.extra_sources = (replace(mapping, artifact_id=UUID(int=3)),)
        self.graph.scenario_paths[0].additional_runs = [
            ScenarioRun(trigger_step_id="STEP-001", result_step_ids=["STEP-002"])
        ]
        self.reject = "REQ-001"
        with self.assertRaises(QualityReviewError):
            await self.review(6)
        self.assertCountEqual(
            self.calls,
            [
                ["REQ-001", "REQ-002"],
                ["shared control"],
                ["shared control"],
                [self.cases[0]],
            ],
        )

    async def test_queued_large_graph_failure_keeps_other_batches_on_resume(self):
        self.reject = self.cases[16]
        path = self.graph.scenario_paths[16]
        path.additional_runs = [
            ScenarioRun(trigger_step_id="STEP-001", result_step_ids=["STEP-002"])
        ]
        with self.assertRaises(ScenarioReviewError):
            await self.review(4)
        self.assertEqual(self.calls[3], self.cases[16:32])
        self.calls.clear()
        self.reject = None
        path.additional_runs = []
        result = await self.review(4)
        self.assertEqual(self.calls, [self.cases[16:32]])
        self.assertCountEqual(
            [c.evidence for c in result.output.coverage if "-SC-" in c.evidence],
            self.cases,
        )


class SelectionOverlapTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.fixture = fixtures.FlowViewTests()
        self.fixture.setUp()
        self.fixture.graph.steps[0].requirement_ids.append("REQ-002")
        self.ids = {"REQ-001", "REQ-002"}
        self.cases = set(self.fixture.cases)
        self.ready = asyncio.Event()
        self.started = []
        self.scenario_started = asyncio.Event()
        self.scenario_drained = asyncio.Event()
        self.scenario_groups = []
        self.wait_for_scenario = True
        self.expected_early = 1
        self.hold_early_scenario = False
        self.completed = set()
        self.selected = False
        self.fail_selection = False
        self.active = self.peak = 0

    async def generate(self, request):
        self.active += 1
        self.peak = max(self.active, self.peak)
        try:
            if request.response_schema is FlowSelections:
                await asyncio.wait_for(self.ready.wait(), timeout=2)
                if self.wait_for_scenario:
                    await asyncio.wait_for(self.scenario_started.wait(), timeout=2)
                if self.fail_selection:
                    raise ProviderUnavailableError("provider_timeout")
                result = await self.fixture.generate(request)
                self.selected = True
                return result
            ids = request.messages[-1].text.partition("Required coverage IDs: ")[2]
            keys = json.loads(ids) if ids else ["shared control"]
            if not ids:
                self.assertFalse(self.selected)
                identity = (
                    request.system_instruction,
                    "\n".join(m.text for m in request.messages),
                )
                self.started.append(identity)
                if len(self.started) == 2:
                    self.ready.set()
                try:
                    if self.fail_selection:
                        await asyncio.Event().wait()
                finally:
                    self.completed.add(identity)
            elif all("-SC-" in key for key in keys):
                self.scenario_groups.append((tuple(keys), self.selected))
                if not self.selected:
                    if len(self.scenario_groups) == self.expected_early:
                        self.scenario_started.set()
                    try:
                        if self.fail_selection or self.hold_early_scenario:
                            await asyncio.Event().wait()
                    finally:
                        self.scenario_drained.set()
            else:
                # The whole-flow review must see the actual selected workflows.
                self.assertTrue(self.selected)
                candidate = next(
                    s for s in request.sources if s.category == "candidate_for_review"
                )
                body = json.loads(candidate.content)
                workflows = body.get("evidence", body)["workflows"]
                self.assertIn("Contact decision", json.dumps(workflows))
            return _agent_result(
                dict(
                    coverage=[
                        dict(
                            evidence=k,
                            candidate_location="/steps/0/description",
                            candidate_quote=self.fixture.graph.steps[0].description,
                            status="covered",
                            explanation="Checked",
                        )
                        for k in keys
                    ],
                    findings=[],
                    decision_checks=[],
                ),
                "r",
            )
        finally:
            self.active -= 1

    async def draft(self, *, slots=4, provider_limit=None, **options):
        with (
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", slots),
            patch.object(agent_run_config, "AIAE_AGENT_TOKEN_LIMIT", None),
            patch(
                "core.v1.services.data_design.generation.draft_sections",
                return_value=_agent_result(self.fixture.graph, "g"),
            ),
        ):
            return await DataDesignGenerationService._draft(
                SimpleNamespace(
                    generate=self.generate, concurrency_limit=provider_limit or slots
                ),
                self.fixture.request,
                self.fixture.evidence,
                FLOW_SPEC,
                self.ids,
                (),
                None,
                None,
                scenario_ids=self.cases,
                storage=self.fixture.storage,
                correlation_id=self.fixture.scope,
                **options,
            )

    async def test_final_review_saves_current_graph_and_overlaps_global_repairs(self):
        snapshot = _FlowReviewRecovery(recovered=False)
        passes = []
        overlaps = []
        callback = _DesignInputs.selection_callback

        def record(inputs, *args, **kwargs):
            start = callback(inputs, *args, **kwargs)
            overlaps.append(start is not None)
            return start

        async def reject(provider, request, graph, **options):
            passes.append(graph.steps[0].description)
            number = len(passes)
            error = ScenarioReviewError if number == 2 else QualityReviewError
            raise error(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence="REQ-001",
                            candidate_location="STEP-001",
                            status="missing",
                            explanation="Missing check",
                        )
                    ],
                    decision_checks=[],
                    findings=[
                        dict(
                            item_key="STEP-001",
                            location="STEP-001",
                            issue=f"Missing check {number}",
                            evidence="REQ-001",
                            correction="Enforce the approved condition.",
                            severity="material",
                            confidence="high",
                        )
                    ],
                )
            )

        async def revise(provider, request, draft, *args, **kwargs):
            updated = draft.model_copy(deep=True)
            updated.steps[0].description = f"Updated step after pass {len(passes)}"
            return _agent_result(updated, "p")

        self.ready.set()
        self.wait_for_scenario = False
        with (
            patch.object(gemini_config, "GEMINI_FLOW_AUTO_RECHECK_PASSES", 0),
            patch.object(_DesignInputs, "selection_callback", record),
            patch(
                "core.v1.services.data_design.generation.review_flow",
                side_effect=reject,
            ),
            patch(
                "core.v1.services.data_design.generation._revise_design",
                side_effect=revise,
            ),
            patch.object(FlowChecks, "start"),
            self.assertRaises(QualityReviewError) as failure,
        ):
            await self.draft(flow_recovery=snapshot)
        recovered = snapshot.recover(failure.exception)
        self.assertIsNotNone(recovered)
        self.assertEqual(len(passes), 3)
        self.assertEqual(overlaps, [True, True, False])
        result, rendered = recovered
        self.assertEqual(result.findings[0]["issue"], "Missing check 3")
        self.assertIn("Updated step after pass 2", rendered.structured_json)
        self.assertIsNone(snapshot.recover(asyncio.CancelledError()))
        self.assertFalse(
            snapshot.recover(ProviderUnavailableError("provider_authentication"))
        )

    async def test_selection_overlaps_only_independent_reviews_and_charges_once(self):
        result, _ = await self.draft()
        self.assertEqual(len(set(self.started)), 2)
        self.assertEqual(len(self.started), 2)
        self.assertEqual(len(self.completed), 2)
        self.assertTrue(self.selected)
        self.assertLessEqual(self.peak, 4)
        self.assertEqual([seen for _, seen in self.scenario_groups].count(False), 1)
        self.assertCountEqual(
            [key for group, _ in self.scenario_groups for key in group], self.cases
        )
        # One selection, three graph reviews and seven case groups.
        self.assertEqual(result.input_token_count, 11 * 12)
        self.assertEqual(result.output_token_count, 11 * 8)

    async def test_43_scenarios_fill_only_spare_review_slots(self):
        for width, expected in ((4, 1), (5, 2), (8, 3)):
            with self.subTest(width=width):
                self.setUp()
                self.expected_early = expected
                self.cases = set(self.fixture.cases[:43])
                self.fixture.graph.scenario_paths = self.fixture.graph.scenario_paths[
                    :43
                ]
                baseline, *other = self.fixture.request.sources
                baseline = replace(
                    baseline, content=baseline.content.partition("### REQ-001-SC-44")[0]
                )
                self.fixture.request = replace(
                    self.fixture.request, sources=(baseline, *other)
                )
                first, *rest = self.fixture.evidence.inputs
                self.fixture.evidence = replace(
                    self.fixture.evidence,
                    inputs=(replace(first, source=baseline), *rest),
                )
                with patch.object(gemini_config, "GEMINI_FLOW_SPLIT_SCENARIOS", 32):
                    result, _ = await self.draft(slots=8, provider_limit=width)
                self.assertEqual(len(self.scenario_groups), 3)
                self.assertEqual(
                    sum(not selected for _, selected in self.scenario_groups), expected
                )
                self.assertCountEqual(
                    [key for group, _ in self.scenario_groups for key in group],
                    self.cases,
                )
                self.assertLessEqual(self.peak, width)
                self.assertEqual(result.input_token_count, 7 * 12)
                self.assertEqual(result.output_token_count, 7 * 8)

    async def test_changed_case_coordinates_discard_pending_batch(self):
        self.hold_early_scenario = True
        select = self.fixture.generate

        async def reorder(request):
            result = await select(request)
            # Same cases and shared graph, different absolute finding locations.
            self.fixture.graph.scenario_paths.reverse()
            return result

        with patch.object(self.fixture, "generate", reorder):
            await asyncio.wait_for(self.draft(), timeout=4)
        self.assertTrue(self.scenario_drained.is_set())
        self.assertCountEqual(
            [
                key
                for group, selected in self.scenario_groups
                if selected
                for key in group
            ],
            self.cases,
        )

    async def test_saved_scenario_checkpoint_skips_speculation(self):
        await self.draft(slots=8)
        self.selected = False
        self.scenario_groups.clear()
        inputs = _DesignInputs(
            self.fixture.request, FLOW_SPEC, self.fixture.evidence, self.ids, self.cases
        )
        provider = SimpleNamespace(generate=self.generate, concurrency_limit=8)
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 8):
            start = inputs.selection_callback(
                provider, self.fixture.graph, self.fixture.storage, False
            )
            self.assertIsNotNone(start)
            try:
                start(asyncio.Semaphore(5))
                await inputs.early_checks.preparing
                self.assertFalse(inputs.early_checks.scenarios)
                self.assertFalse(self.scenario_groups)
            finally:
                await inputs.early_checks.close()

    async def test_degraded_provider_leaves_capacity_for_selector(self):
        provider = SimpleNamespace(generate=self.fixture.generate, concurrency_limit=3)
        started = Mock()
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 8):
            result = await select_views(
                provider,
                self.fixture.request,
                _agent_result(self.fixture.graph, "g"),
                None,
                self.fixture.storage,
                str(self.fixture.scope),
                on_selection=started,
            )
        self.assertTrue(result.output.workflows)
        started.assert_not_called()

    async def test_selector_timeout_drains_all_started_reviews(self):
        self.fail_selection = True
        with self.assertRaises(ProviderUnavailableError) as failure:
            await self.draft()
        self.assertEqual(failure.exception.error_code, "provider_timeout")
        self.assertEqual(len(self.completed), 2)
        self.assertTrue(self.scenario_drained.is_set())
        self.assertEqual(self.active, 0)

    async def test_first_structural_repair_still_overlaps_independent_checks(self):
        from core.v1.services.data_design.rendering import DataDesignValidationError

        graph = self.fixture.graph
        original = _DesignInputs.validate_graph
        attempts = []

        def validate(inputs, output, revising):
            attempts.append(revising)
            if len(attempts) == 1:
                raise DataDesignValidationError("A branch needs correction.")
            return original(inputs, output, revising)

        with (
            patch.object(_DesignInputs, "validate_graph", validate),
            patch(
                "core.v1.services.data_design.generation._revise_design",
                return_value=_agent_result(graph, "patch"),
            ),
        ):
            result, _ = await self.draft()
        self.assertEqual(attempts, [False, True])
        self.assertEqual(len(self.started), 2)
        self.assertEqual(len(self.completed), 2)
        self.assertTrue(self.selected)
        self.assertLessEqual(self.peak, 4)
        self.assertEqual(result.input_token_count, 11 * 12)

    async def test_resumed_selector_timeout_spends_no_early_review_calls(self):
        self.ready.set()
        self.wait_for_scenario = False
        self.fail_selection = True
        with (
            patch(
                "core.v1.services.data_design.generation._resume_draft",
                return_value=(_agent_result(self.fixture.graph, "g"), False, {}),
            ),
            patch.object(FlowChecks, "start") as start,
            self.assertRaises(ProviderUnavailableError) as failure,
        ):
            await self.draft()
        self.assertEqual(failure.exception.error_code, "provider_timeout")
        start.assert_not_called()

    async def test_early_checks_never_bypass_the_gate_or_reuse_changed_evidence(self):
        case = FlowReviewSchedulingTests()
        case.setUp()
        provider = SimpleNamespace(generate=case.generate)
        graph = case.graph
        checks = FlowChecks()
        ids = self.ids | set(case.cases)
        source = AISource(
            UUID(int=1),
            "stories.md",
            "requirement_baseline",
            "text/markdown",
            "## REQ-001 · Policy\n"
            + "".join(f"### {key} · Consent\n" for key in case.cases),
        )
        request = AIRequest("Flow", (), (source,), DataFlowDesign, "fake", "v1", "low")
        opts = dict(
            required_coverage_ids=ids,
            storage=case.storage,
            include_generation_contract=False,
            require_candidate_quotes=True,
            enforce_source_inventory=False,
        )
        case.reject = "shared control"
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 4):
            try:
                checks.start(provider, request, graph, **opts)
                checks.start(provider, request, graph, **opts)
                await asyncio.gather(*checks.tasks.values())
                with self.assertRaises(QualityReviewError):
                    await review_flow(
                        provider,
                        request,
                        graph,
                        focus="Check consent",
                        early_checks=checks,
                        **opts,
                    )
                self.assertEqual(case.calls.count(["shared control"]), 2)
                case.reject = None
                graph.steps[0].description += " Revised"
                await review_flow(
                    provider,
                    request,
                    graph,
                    focus="Check consent",
                    early_checks=checks,
                    **opts,
                )
                self.assertEqual(case.calls.count(["shared control"]), 4)
                # Even with identical content, a different timeout cannot
                # inherit calls made under the old request's execution policy.
                checks.start(provider, request, graph, **opts)
                await asyncio.gather(*checks.tasks.values())
                await review_flow(
                    provider,
                    replace(request, timeout_seconds=30),
                    graph,
                    focus="Check consent",
                    early_checks=checks,
                    **opts,
                )
                self.assertFalse(checks.tasks)
            finally:
                await checks.close()

    def test_token_and_concurrency_limits_disable_early_checks(self):
        inputs = _DesignInputs(
            self.fixture.request, FLOW_SPEC, self.fixture.evidence, self.ids, self.cases
        )
        for slots, cap, retry in ((3, None, False), (6, 5000, False), (6, None, True)):
            with (
                patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", slots),
                patch.object(agent_run_config, "AIAE_AGENT_TOKEN_LIMIT", cap),
            ):
                self.assertIsNone(
                    inputs.selection_callback(
                        None, self.fixture.graph, self.fixture.storage, retry
                    )
                )
