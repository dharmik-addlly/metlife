"""Exercise large Data Flow generation without calling a live model."""

import asyncio
import json
import unittest
from collections import Counter
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    InvalidReviewResponseError,
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import ReviewCoveragePatch
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.data_design.evidence import (
    DataDesignEvidence,
    EvidenceItem,
    compact_flow_sources,
    flow_mapping_evidence,
    flow_prompt_sources,
)
from core.v1.services.data_design.flow_review import (
    FlowRepairBudget,
    ScenarioReviewError,
    _case_signatures,
    _routine_batch,
    _scenario_groups,
    flow_fields,
    flow_patch_prompt,
    flow_repair_context,
    flow_repair_detail,
    review_flow,
    shared_route_focus,
)
from core.v1.services.data_design.flow_views import (
    FlowSelections,
    FlowViewRevision,
    check_route_plan,
    select_views,
)
from core.v1.services.data_design.generation import (
    DataDesignGenerationService,
    _apply_design_revision,
    _refresh_mapping_citations,
    _revise_design,
)
from core.v1.services.data_design.rendering import (
    DataDesignRenderer,
    DataDesignValidationError,
    WorkflowValidationError,
)
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    DataFlowScenarioExclusion,
    FlowViewTarget,
    ScenarioPath,
)
from core.v1.services.data_design.specs import FLOW_SPEC
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.test_data_design_lifecycle import (
    data_sources_result,
    flow_result,
    mapping_result,
)
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ProviderUnavailableError


class FlowViewTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.cases = [f"REQ-001-SC-{i:02}" for i in range(1, 110)]
        baseline = "## REQ-001 · Contact eligibility\n" + "\n".join(
            f"### {case} · Positive · Check {case}\n- **Given:** input {case}\n"
            "- **Then:** Stop when consent is missing."
            for case in self.cases
        )
        sources = (
            AISource(
                UUID(int=1),
                "stories.md",
                "requirement_baseline",
                "text/markdown",
                baseline,
            ),
            AISource(
                uuid4(),
                "catalog.json",
                "data_source_catalog",
                "application/json",
                data_sources_result().output.model_dump_json(),
            ),
            AISource(
                uuid4(),
                "mapping.json",
                "data_mapping_feasibility",
                "application/json",
                mapping_result().output.model_dump_json(),
            ),
        )
        self.request = AIRequest(
            "Flow", (), sources, DataFlowDesign, "fake", "test", "low"
        )
        self.evidence = DataDesignEvidence(
            uuid4(),
            ArtifactClassification.INTERNAL,
            "fingerprint",
            tuple(EvidenceItem(s.artifact_id, uuid4(), "hash", s) for s in sources),
            None,
            (),
            None,
        )
        self.storage = MemoryArtifactStorage()
        self.scope = uuid4()
        self.calls = Counter()
        self.active = self.peak = 0
        self.interrupt = False
        self.bad_case = None
        self.truncate = False
        self.truncate_group = False
        self.gap = None
        self.graph = flow_result().output
        self.graph.workflows = None
        self.graph.required_views = [
            FlowViewTarget(
                label="Contact decision",
                kind="operation",
                required_step_ids=["STEP-001", "STEP-002"],
            )
        ]
        self.graph.scenario_paths = [
            ScenarioPath(
                scenario_id=key,
                trigger_step_id="STEP-001",
                result_step_ids=["STEP-002"],
            )
            for key in self.cases
        ]
        self.events = []
        self.label = "Permission check"

    async def generate(self, req):
        schema = req.response_schema
        self.calls[schema.__name__] += 1
        if schema.__name__ == "FlowGraph":
            if self.truncate and self.calls["FlowGraph"] == 1:
                raise ProviderUnavailableError("provider_output_truncated")
            if self.truncate:
                self.assertTrue(req.recovery)
                self.assertIn("short", req.messages[-1].text.lower())
            return _agent_result(
                schema.model_validate(self.graph.model_dump(exclude={"workflows"})), "g"
            )
        if schema is FlowViewRevision:
            self.assertIn("missing refusal branch", req.messages[-1].text)
            decision = self.graph.steps[0].model_copy(deep=True)
            decision.kind = "decision"
            decision.transitions.append(
                decision.transitions[0].model_copy(
                    update={"condition": "Permission missing", "to_step_id": "STEP-003"}
                )
            )
            blocked = self.graph.steps[1].model_copy(
                update={"name": "Stop contact", "step_id": "STEP-003"}
            )
            return _agent_result(
                schema(
                    steps=[decision, blocked],
                    remove_step_ids=[],
                    scenario_paths=[
                        ScenarioPath(
                            scenario_id=self.gap,
                            trigger_step_id="STEP-001",
                            result_step_ids=["STEP-003"],
                        )
                    ],
                ),
                "p",
            )
        self.assertEqual(schema.__name__, "FlowSelections")
        self.assertEqual(
            [s.category for s in req.sources if s.cacheable], ["flow_graph"]
        )
        self.assertFalse(
            any(s.category == "data_mapping_feasibility" for s in req.sources)
        )
        self.active += 1
        self.peak = max(self.active, self.peak)
        await asyncio.sleep(0)
        self.active -= 1
        text = req.messages[-1].text
        self.assertNotIn("Requested scenarios", text)
        targets = json.loads(
            text.split("Requested workflows\n")[1].split("\nValidation feedback")[0]
        )
        labels = [t["label"] for t in targets]
        self.calls.update(labels)
        if self.interrupt and labels[-1] == self.graph.required_views[-1].label:
            raise ProviderUnavailableError("provider_unavailable")
        if self.truncate_group and len(labels) > 1:
            raise ProviderUnavailableError("provider_output_truncated")
        gap = self.gap and not self.calls["FlowViewRevision"]
        refusal = self.gap and not gap
        return _agent_result(
            schema.model_validate(
                dict(
                    views=[
                        dict(
                            label=label,
                            entry_step_id="STEP-001",
                            branch_ids=[999]
                            if label == self.bad_case and self.calls[label] == 1
                            else [1, 2]
                            if refusal
                            else [1],
                            end_step_ids=["STEP-002", "STEP-003"]
                            if refusal
                            else ["STEP-002"],
                        )
                        for label in labels
                        if not gap
                    ],
                    gaps=[f"{self.gap} missing refusal branch"] if gap else [],
                )
            ),
            "v",
        )

    def named_views(self, count):
        target = self.graph.required_views[0]
        self.graph.required_views = [
            target.model_copy(update={"label": f"Business workflow {i}"})
            for i in range(count)
        ]
        return [t.label for t in self.graph.required_views]

    async def draft(self):
        with patch(
            "core.v1.services.data_design.generation.review_flow",
            new_callable=AsyncMock,
            return_value=_agent_result(self.graph, "r"),
        ) as review:
            result, _ = await DataDesignGenerationService._draft(
                SimpleNamespace(generate=self.generate),
                self.request,
                self.evidence,
                FLOW_SPEC,
                {"REQ-001"},
                (),
                None,
                self.events.append,
                scenario_ids=set(self.cases),
                storage=self.storage,
                correlation_id=self.scope,
            )
            review.assert_awaited_once()
            self.assertFalse(review.await_args.args[1].recovery)
            self.assertEqual(review.await_args.args[2], result.output)
            self.assertEqual(
                review.await_args.args[1].sources,
                compact_flow_sources(self.request.sources),
            )
            self.usage = result
            return result.output

    def test_flow_prompt_shares_citations_without_changing_the_source(self):
        citation = (
            "Evidence from workbook " + str(uuid4()) + " / input column with meaning"
        )
        rows = [
            {"name": f"column_{n}", "source_references": [citation]} for n in range(50)
        ]
        source = replace(self.request.sources[1], content=json.dumps({"fields": rows}))
        packed = compact_flow_sources((source,))
        (result,) = flow_prompt_sources(packed)
        self.assertLess(len(result.content), len(packed[0].content))
        data = json.loads(result.content)
        self.assertEqual(result.content.count(citation), 1)
        table = data["evidence"]["fields"]
        for row, original in zip(table["rows"], rows, strict=True):
            changed = dict(zip(table["columns"], row, strict=True))
            changed["source_references"] = [
                data["citation_key"][r] for r in changed["source_references"]
            ]
            self.assertEqual(changed, original)
        self.assertEqual(json.loads(source.content)["fields"], rows)
        self.assertEqual(flow_prompt_sources((result,)), (result,))

    def test_small_independent_batch_in_large_flow_keeps_high_budget_for_gates(self):
        graph = self.graph
        batch = graph.model_copy(
            update={"scenario_paths": graph.scenario_paths[:3], "required_views": []}
        )
        self.assertTrue(_routine_batch(graph, batch))
        graph.required_views[0].kind = "approvals"
        self.assertFalse(_routine_batch(graph, batch))

    def test_mapping_refresh_preserves_stale_and_unknown_references_for_review(self):
        source = self.request.sources[2]
        graph = self.graph
        row = mapping_result().output.mappings[0]
        cite = graph.steps[0].evidence[0]
        cite.artifact_id = source.artifact_id
        cite.locator = row.mapping_id
        graph.steps[0].evidence.append(cite.model_copy(update={"locator": "MAP-999"}))
        new = replace(source, artifact_id=uuid4())
        patched = _refresh_mapping_citations(graph, source, new)
        self.assertEqual(patched.steps[0].evidence[0].artifact_id, new.artifact_id)
        self.assertEqual(patched.steps[0].evidence[1].artifact_id, source.artifact_id)
        self.assertEqual(cite.artifact_id, source.artifact_id)
        data = json.loads(source.content)
        data["mappings"][0]["transformation"] = "A changed rule."
        new = replace(new, content=json.dumps(data))
        self.assertEqual(_refresh_mapping_citations(graph, source, new), graph)

    def test_citation_only_edits_keep_scenario_signatures_but_recheck_rules(self):
        graph = self.graph
        ids = set(self.cases)
        original = _case_signatures(graph, ids)
        graph.steps[0].evidence[0].locator = "Updated clause location"
        self.assertEqual(_case_signatures(graph, ids), original)
        graph.steps[0].rules.append("Re-evaluate delivery permission")
        self.assertNotEqual(_case_signatures(graph, ids), original)

    async def test_approved_tables_keep_source_details_and_original_documents(self):
        approved = tuple(
            replace(
                source,
                content=json.dumps(
                    {
                        "records": [
                            {
                                "stable_identifier": f"record-{i}",
                                "exact_business_rule": "Hold if input is missing.",
                                "source_references": ["Original BRD"],
                                "extra_details": {"unknown": None, "values": [1, "01"]},
                            }
                            for i in range(40)
                        ],
                        "unresolved_questions": ["Confirm whether approval expires."],
                    }
                ),
            )
            for source in self.request.sources[1:]
        )
        original = AISource(
            uuid4(), "Rules.docx", "source_document", "text/plain", "R1"
        )
        baseline = self.request.sources[0]
        flow = replace(approved[0], category="data_flow_design")
        self.assertIs(compact_flow_sources((flow,))[0], flow)
        model_input = compact_flow_sources((flow,), include_flow=True)[0]
        self.assertLess(len(model_input.content), len(flow.content))
        self.request = replace(self.request, sources=(baseline, *approved, original))
        packed = compact_flow_sources(self.request.sources)
        self.assertIs(packed[0], baseline)
        self.assertIs(packed[-1], original)
        for full, compact in zip(approved, packed[1:-1], strict=True):
            self.assertEqual(replace(compact, content=full.content), full)
            data = json.loads(compact.content)["evidence"]
            table = data["records"]
            data["records"] = [
                dict(zip(table["columns"], row, strict=True)) for row in table["rows"]
            ]
            self.assertEqual(data, json.loads(full.content))
            self.assertLess(len(compact.content), len(full.content))
        with patch.object(self, "generate", wraps=self.generate) as generate:
            await self.draft()
        first, *selectors = (call.args[0] for call in generate.await_args_list)
        self.assertEqual(first.sources, packed)
        self.assertTrue(selectors)
        for selector in selectors:
            self.assertTrue(
                {source.category for source in selector.sources}
                <= {"flow_graph", "requirement_baseline"}
            )

    async def test_109_cases_generate_only_one_named_workflow(self):
        draft = await self.draft()
        self.assertEqual(self.calls["FlowGraph"], 1)
        self.assertEqual(self.calls["FlowSelections"], 1)
        self.assertEqual(self.usage.input_token_count, 3 * 12)
        self.assertEqual(self.usage.output_token_count, 3 * 8)
        self.assertIsNone(self.usage.cached_input_token_count)
        self.assertEqual([v.label for v in draft.workflows], ["Contact decision"])
        self.assertEqual([p.scenario_id for p in draft.scenario_paths], self.cases)
        self.assertFalse(any(v.scenario_ids for v in draft.workflows))
        self.assertNotIn("scenario_ids", json.dumps(DataFlowDesign.model_json_schema()))
        self.assertNotIn("scenario_id", json.dumps(FlowSelections.model_json_schema()))

    async def test_concurrent_workflows_retry_only_invalid_named_selection(self):
        labels = self.named_views(17)
        self.bad_case = labels[0]
        draft = await self.draft()
        self.assertGreater(self.peak, 1)
        self.assertEqual(self.calls[labels[0]], 2)
        self.assertTrue(all(self.calls[k] == 1 for k in labels[1:]))
        self.assertEqual([v.label for v in draft.workflows], labels)

    async def test_interrupted_selection_reuses_only_the_valid_workflows(self):
        good, bad = self.named_views(2)
        self.bad_case = bad

        async def interrupt(req):
            if self.calls["FlowSelections"] == 1:
                raise ProviderUnavailableError("provider_unavailable")
            return await self.generate(req)

        async def select(generate):
            return await select_views(
                SimpleNamespace(generate=generate),
                self.request,
                _agent_result(self.graph, "g"),
                None,
                self.storage,
                str(self.scope),
            )

        with self.assertRaises(ProviderUnavailableError):
            await select(interrupt)
        selected = await select(self.generate)
        self.assertEqual([v.label for v in selected.output.workflows], [good, bad])
        self.assertEqual((self.calls[good], self.calls[bad]), (1, 2))

    async def test_split_workflows_resume_without_replaying_truncated_request(self):
        first, last = self.named_views(2)
        self.truncate_group = True

        async def fail_last_only(req):
            text = req.messages[-1].text
            if last in text and first not in text:
                raise ProviderUnavailableError("provider_unavailable")
            return await self.generate(req)

        with self.assertRaises(ProviderUnavailableError):
            await select_views(
                SimpleNamespace(generate=fail_last_only),
                self.request,
                _agent_result(self.graph, "g"),
                None,
                self.storage,
                str(self.scope),
            )
        await select_views(
            SimpleNamespace(generate=self.generate),
            self.request,
            _agent_result(self.graph, "g"),
            None,
            self.storage,
            str(self.scope),
        )
        self.assertEqual(self.calls["FlowSelections"], 3)
        self.assertEqual([v.label for v in self.graph.workflows], [first, last])

    async def test_long_workflow_title_is_shortened_without_retry(self):
        self.graph.required_views[0] = FlowViewTarget(
            label="Check permissions after a contact preference update " * 4,
            required_step_ids=["STEP-001"],
            kind="operation",
        )
        draft = await self.draft()
        self.assertEqual(self.calls["FlowSelections"], 1)
        self.assertTrue(draft.workflows[0].label.endswith("…"))

    async def test_repeated_schema_failure_reports_field_and_stops_same_request(self):
        attempts = []

        async def fail_group(req):
            if req.response_schema is FlowSelections:
                attempts.append(req.messages[-1].text)
                raise StructuredResponseError(
                    req.response_schema,
                    "schema",
                    "bad field",
                    [{"path": ["views", 0, "branch_ids"], "issue": "int_type"}],
                    raw="private candidate values",
                )
            return await self.generate(req)

        rejected = {}
        for _ in range(2):
            with self.assertRaises(WorkflowValidationError):
                await select_views(
                    SimpleNamespace(generate=fail_group),
                    self.request,
                    _agent_result(self.graph, "g"),
                    self.events.append,
                    None,
                    None,
                    rejected,
                )
        self.assertEqual(len(attempts), 2)
        self.assertEqual(len(set(attempts)), 2)
        self.assertIn("int_type", attempts[1])
        self.assertIn("branch_ids", attempts[1])
        self.assertNotIn("private candidate values", attempts[1])
        self.assertLess(
            self.events[-1]["chunks_completed"], self.events[-1]["chunks_total"]
        )

    async def test_decision_shape_repair_preserves_all_choices(self):
        entry, end = self.graph.steps
        entry.transitions.append(
            entry.transitions[0].model_copy(
                update={"condition": "Permission missing", "to_step_id": "STEP-003"}
            )
        )
        self.graph.steps.append(
            end.model_copy(update={"name": "Stop contact", "step_id": "STEP-003"})
        )
        draft = await self.draft()
        self.assertEqual(draft.steps[0].kind, "decision")
        self.assertEqual(draft.steps[0].transitions, entry.transitions)
        self.assertEqual(self.calls["FlowViewRevision"], 0)

    def test_journey_cannot_hand_off_before_visible_result(self):
        graph = flow_result().output.business_flow()
        (target,) = graph.required_views
        (view,) = graph.workflows
        target.kind = "journey"
        target.required_branches = view.branches.copy()
        entry, _ = graph.steps
        middle = entry.model_copy(deep=True, update={"step_id": "STEP-003"})
        graph.steps.append(middle)
        entry.transitions[0].to_step_id = middle.step_id
        target.required_step_ids = [entry.step_id, middle.step_id]
        graph.scenario_paths = graph.scenario_paths[:1]
        graph.scenario_paths[0].required_step_ids = [middle.step_id]
        view.handoff_step_ids = [middle.step_id]
        with self.assertRaises(WorkflowValidationError) as failure:
            DataDesignRenderer._validate_workflows(graph, {self.cases[0]})
        self.assertIn(self.cases[0], failure.exception.detail)
        self.assertIn("STEP-002", failure.exception.detail)
        view.branches.append(
            view.branches[0].model_copy(update={"from_step_id": middle.step_id})
        )
        view.handoff_step_ids = []
        DataDesignRenderer._validate_workflows(graph, {self.cases[0]})
        # A shared entry alone cannot assign cases to a specific journey.
        graph.required_views.append(target.model_copy(update={"label": "Other"}))
        self.assertFalse(graph.journey_paths())

    def test_handoff_cannot_hide_the_required_result(self):
        graph = flow_result().output
        first, _ = graph.steps
        graph.steps.append(first.model_copy(deep=True, update={"step_id": "STEP-003"}))
        first.transitions[0].to_step_id = "STEP-003"
        for view in graph.workflows:
            view.handoff_step_ids = ["STEP-003"]
        with self.assertRaises(WorkflowValidationError) as error:
            DataDesignRenderer._validate_workflows(graph, set(self.cases[:4]))
        self.assertIn("REQ-001-SC-01 must start at STEP-001", error.exception.detail)
        self.assertIn("STEP-002", error.exception.detail)

    def test_missing_overview_gate_and_journey_choice_are_rejected(self):
        graph = flow_result().output
        choice = graph.workflows[0].branches[0]
        graph.required_views = [
            FlowViewTarget(
                kind="journey",
                label=name,
                required_step_ids=["STEP-001"],
                required_branches=[choice],
            )
            for name in ["First journey", "Second journey"]
        ]
        graph.required_views.append(
            FlowViewTarget(
                kind="approvals",
                label="Permission overview",
                required_step_ids=["STEP-001", "STEP-003"],
            )
        )
        graph.steps.append(graph.steps[-1].model_copy(update={"step_id": "STEP-003"}))
        graph.steps[0].transitions.append(
            graph.steps[0]
            .transitions[0]
            .model_copy(
                update={"condition": "Supervisor required", "to_step_id": "STEP-003"}
            )
        )
        with self.assertRaises(WorkflowValidationError) as error:
            DataDesignRenderer._validate_workflows(graph, set(self.cases[:4]))
        for expected in (
            "distinct journey selection",
            "Missing required overview",
            "omits steps",
            "STEP-003",
        ):
            self.assertIn(expected, error.exception.detail)

    def test_unreachable_result_rejected_before_view_calls(self):
        self.graph.scenario_paths[0].trigger_step_id = "STEP-002"
        self.graph.scenario_paths[0].result_step_ids = ["STEP-001"]
        with self.assertRaises(WorkflowValidationError) as error:
            check_route_plan(self.graph, set(self.cases))
        self.assertIn("cannot reach", error.exception.detail)

    def test_hold_cannot_be_both_an_exit_and_the_only_way_to_release(self):
        first, end = self.graph.steps
        hold = first.model_copy(deep=True, update={"step_id": "STEP-003"})
        self.graph.steps.append(hold)
        first.transitions[0].to_step_id = hold.step_id
        path = self.graph.scenario_paths[0]
        path.result_step_ids = [hold.step_id, end.step_id]
        with self.assertRaises(WorkflowValidationError) as error:
            check_route_plan(self.graph, set(self.cases))
        self.assertIn(self.cases[0], error.exception.detail)
        path.result_step_ids = [end.step_id]
        path.required_step_ids = [hold.step_id]
        check_route_plan(self.graph, set(self.cases))

    def test_rejection_loop_must_be_visible_even_if_approval_is_reachable(self):
        draft = flow_result().output
        first = draft.steps[0]
        rework = first.model_copy(deep=True, update={"step_id": "STEP-003"})
        rework.transitions[0].to_step_id = first.step_id
        draft.steps.append(rework)
        first.kind = "decision"
        first.transitions.append(
            first.transitions[0].model_copy(
                update={"condition": "Reject", "to_step_id": rework.step_id}
            )
        )
        path = draft.scenario_paths[0]
        path.required_step_ids = [rework.step_id]
        check_route_plan(draft, set(self.cases[:4]))
        with self.assertRaises(WorkflowValidationError) as error:
            DataDesignRenderer._validate_workflows(draft, set(self.cases[:4]))
        self.assertIn("STEP-003", error.exception.detail)
        view = draft.workflows[0]
        branch = view.branches[0]
        view.branches.extend(
            [
                branch.model_copy(update={"condition": "Reject"}),
                branch.model_copy(update={"from_step_id": rework.step_id}),
            ]
        )
        DataDesignRenderer._validate_workflows(draft, set(self.cases[:4]))

    def test_validation_message_keeps_ids_without_model_text(self):
        failure = WorkflowValidationError(
            "Private customer record REQ-024-SC-07 needs STEP-090 and STEP-090"
        )
        self.assertIn("REQ-024-SC-07", failure.message)
        self.assertEqual(failure.message.count("STEP-090"), 1)
        self.assertNotIn("Private customer record", failure.message)
        self.assertIn("Private customer record", failure.detail)

    async def test_rename_workflow_preserves_other_views_and_coverage(self):
        labels = self.named_views(2)
        graph = await self.draft()
        renamed = graph.workflows[1].model_copy(update={"label": "Revised title"})
        target = graph.required_views[1].model_copy(update={"label": renamed.label})
        merged = _apply_design_revision(
            graph,
            FlowViewRevision(
                steps=[],
                remove_step_ids=[],
                workflows=[renamed],
                required_views=[target],
                remove_workflow_labels=[labels[1]],
            ),
        )
        self.assertEqual(merged.workflows, [graph.workflows[0], renamed])
        self.assertEqual(merged.scenario_paths, graph.scenario_paths)
        DataDesignRenderer._validate_workflows(merged, set(self.cases))

    async def test_review_correction_cannot_reuse_rejected_selection_from_cache(self):
        key, other = self.named_views(2)
        draft = await self.draft()

        async def choose(corrections):
            merged = draft.model_copy(update={"workflows": draft.workflows[1:]})
            await select_views(
                SimpleNamespace(generate=self.generate),
                self.request,
                _agent_result(merged, "x"),
                None,
                self.storage,
                "review-test",
                corrections=corrections,
            )

        await choose({})
        await choose({})
        self.assertEqual(self.calls[key], 2)
        await choose({key: ["Follow the rework loop."]})
        self.assertEqual(self.calls[key], 3)
        self.assertEqual(self.calls[other], 1)

    def test_identical_paths_flagged_for_comparison_without_rejecting_valid_reuse(self):
        draft = flow_result().output
        draft.workflows[0].label = "Different title"
        draft.workflows[0].branches[0].condition = "Other choice"
        focus = shared_route_focus(draft)
        self.assertNotIn(self.cases[0], focus)
        for key in self.cases[1:4]:
            self.assertIn(key, focus)
        draft.workflows = draft.workflows[:2]
        self.assertEqual(shared_route_focus(draft), "")

    def test_unknown_route_or_unscoped_failure_preserves_full_evidence(self):
        for detail in ["Invalid overview", "Missing REQ-999-SC-01"]:
            graph, sources = flow_repair_context(
                self.graph, self.request.sources, WorkflowValidationError(detail)
            )
            self.assertIs(graph, self.graph)
            self.assertIs(sources, self.request.sources)

    def test_only_a_local_review_failure_can_narrow_the_evidence(self):
        case = self.cases[0]
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence=case,
                    candidate_location="STEP-001",
                    status="missing",
                    explanation="Missing correction",
                )
            ],
            decision_checks=[],
            findings=[
                dict(
                    item_key=case,
                    location="STEP-001",
                    issue="Missing correction",
                    evidence=case,
                    correction="Recheck eligibility",
                    severity="material",
                    confidence="high",
                )
            ],
        )
        excerpt, sources = flow_repair_context(
            self.graph, self.request.sources, ScenarioReviewError(review)
        )
        self.assertEqual([p.scenario_id for p in excerpt.scenario_paths], [case])
        self.assertEqual(len(sources), 1)
        self.assertEqual(len(self.graph.scenario_paths), 109)
        review.findings[0].repair_source_ids = [
            str(self.request.sources[0].artifact_id)
        ]
        narrowed, cited = flow_repair_context(
            self.graph, self.request.sources, ScenarioReviewError(review)
        )
        self.assertEqual(narrowed, excerpt)
        self.assertEqual(cited, sources)
        review.findings[0].repair_source_ids = None
        _, full = flow_repair_context(
            self.graph, self.request.sources, QualityReviewError(review)
        )
        self.assertEqual(full, self.request.sources)
        extra = "REQ-002-SC-01"
        review.findings[0].location = "REQ-001"
        review.coverage[0].candidate_location = "REQ-001"
        extended = self.graph.model_copy(
            update={
                "scenario_paths": [
                    *self.graph.scenario_paths,
                    self.graph.scenario_paths[0].model_copy(
                        update={"scenario_id": extra}
                    ),
                ]
            }
        )
        source, *others = self.request.sources
        source = replace(
            source,
            content=source.content
            + "\n## REQ-002 · Billing\n### "
            + extra
            + " · Check invoice",
        )
        excerpt, evidence = flow_repair_context(
            extended, (source, *others), QualityReviewError(review)
        )
        self.assertNotIn(extra, evidence[0].content)
        self.assertIn("## REQ-002", evidence[0].content)
        self.assertEqual(excerpt.steps, extended.steps)
        self.assertEqual([p.scenario_id for p in excerpt.scenario_paths], self.cases)
        original = replace(source, category="source_document", artifact_id=uuid4())
        inputs = (source, *others, original)
        review.coverage[0].status = "covered"
        review.findings[0].repair_source_ids = []
        _, evidence = flow_repair_context(extended, inputs, QualityReviewError(review))
        self.assertNotIn(original, evidence)
        # Even a correction covering every route can omit a document explicitly
        # ruled out by the reviewer. Preserve the full baseline for this case.
        _, shared = flow_repair_context(
            self.graph, (*self.request.sources, original), QualityReviewError(review)
        )
        self.assertNotIn(original, shared)
        self.assertEqual(shared[0].content, self.request.sources[0].content)
        review.findings[0].repair_source_ids = ["unknown"]
        _, evidence = flow_repair_context(extended, inputs, QualityReviewError(review))
        self.assertIn(original, evidence)
        review.findings[0].location = "/steps/999/description"
        _, evidence = flow_repair_context(extended, inputs, QualityReviewError(review))
        self.assertEqual(evidence, inputs)
        review.findings[0].item_key = None
        _, full = flow_repair_context(
            self.graph, self.request.sources, ScenarioReviewError(review)
        )
        self.assertEqual(full, self.request.sources)

    def test_anchored_decision_and_coverage_do_not_expand_repair(self):
        extra = "REQ-002-SC-01"
        source, *others = self.request.sources
        source = replace(
            source,
            content=source.content
            + "\n## REQ-002 Billing\n### "
            + extra
            + " Verify receipt",
        )
        graph = self.graph.model_copy(deep=True)
        left, right = graph.steps
        unrelated = left.model_copy(
            deep=True, update={"step_id": "STEP-003", "requirement_ids": ["REQ-002"]}
        )
        unrelated.transitions[0].to_step_id = "STEP-004"
        graph.steps.extend(
            [
                unrelated,
                right.model_copy(
                    update={"step_id": "STEP-004", "requirement_ids": ["REQ-002"]}
                ),
            ]
        )
        graph.scenario_paths.append(
            ScenarioPath(
                scenario_id=extra,
                trigger_step_id="STEP-003",
                result_step_ids=["STEP-004"],
            )
        )
        check = dict(
            evidence="REQ-001: channel permission",
            candidate_location="ref",
            status="missing",
            explanation="STEP-001 stops every channel.",
        )
        decision = dict(
            pending_decision="Other channels have independent permission.",
            candidate_assertion="Stop all contact",
            candidate_location="STEP-001/description",
            status="conflict",
            explanation="STEP-001 stops other permitted channels.",
        )
        review = ArtifactQualityReview(
            coverage=[check],
            decision_checks=[decision],
            findings=[
                dict(
                    item_key="REQ-001",
                    location="STEP-001",
                    issue="Terminal branch",
                    evidence="REQ-001",
                    correction="Continue eligible channels",
                    severity="material",
                    confidence="high",
                )
            ],
        )
        coverage = review.coverage[0]
        conflict = review.decision_checks[0]
        for key, row, evidence, fix in [
            ("REQ-001", coverage, coverage.evidence, coverage.coverage_correction),
            (None, conflict, conflict.pending_decision, conflict.decision_correction),
        ]:
            review.findings.append(
                review.findings[0].model_copy(
                    update=dict(
                        item_key=key,
                        location=row.candidate_location,
                        issue=row.explanation,
                        evidence=evidence,
                        correction=fix,
                    )
                )
            )
        error = QualityReviewError(review)
        excerpt, inputs = flow_repair_context(graph, (source, *others), error)
        self.assertNotIn(extra, inputs[0].content)
        self.assertEqual(excerpt.steps, graph.steps)
        self.assertEqual(len(excerpt.scenario_paths), len(self.cases))
        budget = FlowRepairBudget()
        budget.plan(graph, (source, *others), error)
        prompt = json.loads(flow_patch_prompt(excerpt, budget.read_only))
        self.assertEqual(prompt["steps"][0], graph.steps[0].model_dump(mode="json"))
        self.assertEqual(prompt["steps"][2]["step_id"], "STEP-003")
        self.assertNotIn("description", prompt["steps"][2])
        self.assertIn(
            "description", json.loads(flow_patch_prompt(graph, set()))["steps"][2]
        )
        self.assertEqual(inputs[1:], tuple(others))
        detail = json.loads(flow_repair_detail(error))
        self.assertEqual(len(detail["findings"]), 1)
        self.assertEqual(
            detail["decision_checks"][0]["pending_decision"],
            decision["pending_decision"],
        )
        self.assertEqual(len(detail["coverage"]), 1)
        self.assertEqual(len(review.findings), 3)
        conflict.candidate_location = "/steps/0/transitions/0/condition"
        budget = FlowRepairBudget()
        budget.previous_count = 4
        budget.plan(graph, (source, *others), error)
        self.assertTrue(budget.allow_last)
        budget.plan(graph, (source, *others), error)
        self.assertFalse(budget.allow_last)
        for location in [
            "/steps/0/transitions/0/unknown",
            "/steps/0/transitions/999/condition",
            "STEP-999/description",
            "ref",
            "/steps/89/description",
            "STEP-001/unknown",
        ]:
            conflict.candidate_location = location
            budget.previous_count = 4
            budget.plan(graph, (source, *others), QualityReviewError(review))
            self.assertFalse(budget.allow_last)
            self.assertIs(
                flow_repair_context(
                    graph, (source, *others), QualityReviewError(review)
                )[0],
                graph,
            )

    async def test_improving_global_repair_can_finish_in_reserved_slot(self):
        original = self.generate
        reviewed = 0

        async def revise(req):
            if req.response_schema is not FlowViewRevision:
                return await original(req)
            self.calls["FlowViewRevision"] += 1
            step = self.graph.steps[0].model_copy(
                update={"description": f"Review contact rules {reviewed}"}
            )
            return _agent_result(
                FlowViewRevision(steps=[step], remove_step_ids=[]), "revision"
            )

        async def audit(provider, request, graph, **options):
            nonlocal reviewed
            reviewed += 1
            if reviewed == 3:
                return _agent_result(graph, "ok")
            raise QualityReviewError(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence="REQ-001",
                            candidate_location="STEP-001",
                            status="missing",
                            explanation="Check intake",
                        )
                    ],
                    decision_checks=[],
                    findings=[
                        dict(
                            item_key="REQ-001",
                            location="STEP-001",
                            issue=issue,
                            correction="Restore path",
                            evidence="REQ-001",
                            severity="material",
                            confidence="high",
                        )
                        for issue in ["Intake permission", "Delivery permission"][
                            : 3 - reviewed
                        ]
                    ],
                )
            )

        with (
            patch("core.v1.services.data_design.generation._MAX_ATTEMPTS", 2),
            patch(
                "core.v1.services.data_design.generation.review_flow", side_effect=audit
            ),
        ):
            await DataDesignGenerationService._draft(
                SimpleNamespace(generate=revise),
                self.request,
                self.evidence,
                FLOW_SPEC,
                {"REQ-001"},
                (),
                None,
                None,
                scenario_ids=set(self.cases),
                storage=self.storage,
                correlation_id=self.scope,
            )
        self.assertEqual(
            (self.calls["FlowGraph"], self.calls["FlowViewRevision"], reviewed),
            (1, 2, 3),
        )

    async def test_route_repair_keeps_decisions_and_scopes_evidence(self):
        self.gap = self.cases[3]
        decision = AIMessage("user", "Keep the approved rule.")
        self.evidence = replace(self.evidence, decision_messages=(decision,))
        self.request = replace(
            self.request,
            messages=(AIMessage("user", "Create a complete artifact."), decision),
        )
        generate = self.generate

        async def inspect(req):
            if req.response_schema is FlowViewRevision:
                self.assertEqual(req.messages[0], decision)
                self.assertNotIn(self.request.messages[0], req.messages)
                self.assertEqual(
                    [s.category for s in req.sources], ["requirement_baseline"]
                )
                self.assertIn(self.gap, req.sources[0].content)
                self.assertNotIn(self.cases[-1], req.sources[0].content)
                self.assertNotIn(self.cases[-1], req.messages[-2].text)
                self.assertIn("STEP-001", req.messages[-2].text)
            return await generate(req)

        self.generate = inspect
        await self.draft()
        # Graph, rejected selection, patch, corrected selection, final review.
        self.assertEqual(self.usage.input_token_count, 5 * 12)

    async def test_interruption_reuses_validated_graph_and_successful_groups_only(self):
        labels = self.named_views(17)
        self.interrupt = True
        with self.assertRaises(ProviderUnavailableError):
            await self.draft()
        self.interrupt = False
        await self.draft()
        self.assertEqual(self.calls["FlowGraph"], 1)
        self.assertEqual(self.calls[labels[0]], 1)
        self.assertEqual(self.calls[labels[-1]], 2)
        self.request = replace(self.request, prompt_version="changed")
        await self.draft()
        self.assertEqual(self.calls["FlowGraph"], 2)
        self.assertEqual(self.calls[labels[0]], 2)

    async def test_truncation_changes_request_without_dropping_coverage(self):
        self.truncate = True
        draft = await self.draft()
        self.assertEqual(self.calls["FlowGraph"], 2)
        self.assertEqual(len(draft.workflows), 1)
        self.assertEqual(len(draft.scenario_paths), len(self.cases))

    async def test_invalid_workflow_in_revision_reselects_only_that_path(self):
        self.gap = self.cases[3]
        original = self.generate

        async def revise(req):
            result = await original(req)
            if req.response_schema is FlowViewRevision:
                stale = flow_result().output.workflows[-1].model_copy(deep=True)
                stale.label = "Contact decision"
                stale.branches[0].condition = "Removed branch"
                result.output.workflows = [stale]
            return result

        with patch.object(self, "generate", revise):
            draft = await self.draft()
        self.assertEqual(self.calls["FlowViewRevision"], 1)
        self.assertEqual(self.calls["Contact decision"], 2)
        self.assertEqual(draft.workflows[0].branches[1].condition, "Permission missing")
        DataDesignRenderer._validate_workflows(draft, set(self.cases))

    async def test_only_a_targeted_structural_fix_can_use_reserved_attempt(self):
        self.gap = self.cases[3]
        original = self.generate
        target = self.graph.required_views[0]

        async def revise(req):
            if (
                req.response_schema is FlowViewRevision
                and self.calls["FlowViewRevision"]
            ):
                self.calls["FlowViewRevision"] += 1
                self.assertIn("STEP-099", req.messages[-1].text)
                return _agent_result(
                    FlowViewRevision(
                        steps=[], remove_step_ids=[], required_views=[target]
                    ),
                    "p",
                )
            result = await original(req)
            if req.response_schema is FlowViewRevision:
                result.output.required_views = [
                    target.model_copy(update={"required_step_ids": ["STEP-099"]})
                ]
            return result

        with (
            patch("core.v1.services.data_design.generation._MAX_ATTEMPTS", 2),
            patch.object(self, "generate", revise),
        ):
            draft = await self.draft()
        self.assertEqual(self.calls["FlowViewRevision"], 2)
        self.assertEqual(self.calls["FlowGraph"], 1)
        self.assertEqual(draft.required_views, [target])
        DataDesignRenderer._validate_workflows(draft, set(self.cases))

    async def test_reserved_patch_rechecks_only_the_changed_terminal_and_global_rules(
        self,
    ):
        self.gap = self.cases[3]
        requests = []

        async def generate(req):
            if (
                req.response_schema is FlowViewRevision
                and self.calls["FlowViewRevision"]
            ):
                self.calls["FlowViewRevision"] += 1
                draft = json.loads(req.messages[-2].text)
                self.assertEqual(
                    [p["scenario_id"] for p in draft["scenario_paths"]], [self.gap]
                )
                step = next(s for s in draft["steps"] if s["step_id"] == "STEP-003")
                step["description"] = "Record the reason and stop contact."
                return _agent_result(
                    FlowViewRevision(steps=[step], remove_step_ids=[]), "patch"
                )
            if req.response_schema is not ArtifactQualityReview:
                return await self.generate(req)
            keys = json.loads(req.messages[-1].text.split("Required coverage IDs: ")[1])
            requests.append(keys)
            rows = []
            for key in keys:
                failed = key == self.gap and self.calls["FlowViewRevision"] == 1
                rows.append(
                    dict(
                        evidence=key,
                        candidate_location="/steps/0/description",
                        candidate_quote=None
                        if failed
                        else self.graph.steps[0].description,
                        status="missing" if failed else "covered",
                        explanation="Show the stop reason" if failed else "Verified",
                    )
                )
            return _agent_result(
                dict(coverage=rows, findings=[], decision_checks=[]), "r"
            )

        with patch("core.v1.services.data_design.generation._MAX_ATTEMPTS", 2):
            result, _ = await DataDesignGenerationService._draft(
                SimpleNamespace(generate=generate),
                self.request,
                self.evidence,
                FLOW_SPEC,
                {"REQ-001"},
                (),
                None,
                self.events.append,
                scenario_ids=set(self.cases),
                storage=self.storage,
                correlation_id=self.scope,
            )
        self.assertEqual(self.calls["FlowGraph"], 1)
        self.assertEqual(self.calls["FlowViewRevision"], 2)
        self.assertEqual(requests[-2:], [["REQ-001"], [self.gap]])
        self.assertEqual(
            result.output.steps[-1].description, "Record the reason and stop contact."
        )
        DataDesignRenderer._validate_workflows(result.output, set(self.cases))

    async def test_resume_after_graph_repair_reuses_patch_and_rechecks_paths(self):
        self.gap = self.cases[3]
        original = self.generate

        async def interrupt_after_patch(req):
            if (
                self.calls["FlowViewRevision"]
                and req.response_schema.__name__ == "FlowSelections"
            ):
                raise ProviderUnavailableError("provider_unavailable")
            return await original(req)

        with (
            patch.object(self, "generate", interrupt_after_patch),
            self.assertRaises(ProviderUnavailableError),
        ):
            await self.draft()
        draft = await self.draft()
        self.assertEqual(self.calls["FlowViewRevision"], 1)
        self.assertEqual(self.calls["FlowGraph"], 1)
        self.assertEqual(draft.workflows[0].branches[1].condition, "Permission missing")
        self.assertEqual(len(draft.workflows), 1)

    async def test_one_repair_request_includes_graph_and_route_errors(self):
        self.graph.steps.append(
            self.graph.steps[-1].model_copy(update={"step_id": "STEP-003"})
        )
        self.graph.scenario_paths[0].result_step_ids = ["STEP-003"]
        original = self.generate

        async def inspect(req):
            if req.response_schema is FlowViewRevision:
                feedback = req.messages[-1].text
                self.assertIn("reachable from the start", feedback)
                self.assertIn(self.cases[0] + ": STEP-001 cannot reach", feedback)
                raise ProviderUnavailableError("provider_unavailable")
            return await original(req)

        with (
            patch.object(self, "generate", inspect),
            self.assertRaises(ProviderUnavailableError),
        ):
            await self.draft()
        self.assertEqual(self.calls["FlowSelections"], 0)

    async def test_graph_gap_repairs_only_the_missing_route(self):
        self.gap = self.cases[3]
        draft = await self.draft()
        self.assertEqual(self.calls["FlowGraph"], 1)
        self.assertEqual(self.calls["FlowViewRevision"], 1)
        self.assertEqual(self.calls["Contact decision"], 2)
        self.assertEqual(draft.workflows[0].branches[1].condition, "Permission missing")
        self.assertEqual(draft.steps[-1].name, "Stop contact")
        failed = [
            event for event in self.events if "need correction" in event["message"]
        ]
        self.assertTrue(failed)
        self.assertLess(failed[-1]["chunks_completed"], failed[-1]["chunks_total"])

    async def test_split_only_truncated_group_and_omit_external_signoff(self):
        labels = self.named_views(2)
        self.truncate_group = True
        self.graph.non_flow_scenarios = [
            DataFlowScenarioExclusion(scenario_id=key, reason="External sign-off")
            for key in self.cases[-3:]
        ]
        self.graph.scenario_paths = self.graph.scenario_paths[:-3]
        draft = await self.draft()
        self.assertEqual(self.calls["FlowSelections"], 3)
        self.assertEqual(self.peak, 2)
        self.assertEqual([v.label for v in draft.workflows], labels)
        self.assertEqual([p.scenario_id for p in draft.scenario_paths], self.cases[:-3])

    def test_redirect_invalidates_only_cases_using_that_transition(self):
        draft = flow_result().output
        decision = draft.steps[0]
        decision.kind = "decision"
        edge = decision.transitions[0]
        decision.transitions.append(edge.model_copy(update={"condition": "Missing"}))
        draft.workflows[0].branches[0].condition = "Missing"
        changed = decision.model_copy(deep=True)
        changed.transitions[0].to_step_id = "STEP-003"
        blocked = draft.steps[1].model_copy(update={"step_id": "STEP-003"})
        merged = _apply_design_revision(
            draft, FlowViewRevision(steps=[changed, blocked], remove_step_ids=[])
        )
        self.assertEqual(merged.workflows, draft.workflows[:1])
        self.assertEqual(len(draft.workflows), 5)
        self.assertEqual(edge.to_step_id, "STEP-002")

    def test_updated_result_invalidates_only_its_own_selection(self):
        draft = flow_result().output
        path = draft.scenario_paths[0].model_copy(
            update={"result_step_ids": ["STEP-003"]}
        )
        merged = _apply_design_revision(
            draft, FlowViewRevision(steps=[], remove_step_ids=[], scenario_paths=[path])
        )
        self.assertEqual(merged.workflows, draft.workflows[1:])
        self.assertEqual(merged.scenario_paths, [path, *draft.scenario_paths[1:]])

    def test_field_keys_survive_reordering_and_reject_unselected_edges(self):
        graph = flow_result().output
        step = graph.steps[0]
        step.transitions.append(
            step.transitions[0].model_copy(update={"condition": "Unselected"})
        )
        index = flow_fields(graph)
        key = next(k for k in index.references if k.startswith("STEP-001/description@"))
        self.assertNotIn(
            "/steps/0/transitions/1/condition", index.eligible[self.cases[0]]
        )
        graph.steps.reverse()
        self.assertEqual(flow_fields(graph).references[key], "/steps/1/description")
        step.description = "Different action"
        self.assertNotIn(key, flow_fields(graph).references)

    async def test_short_transition_reference_must_match_current_digest_and_route(self):
        graph = flow_result().output
        step = graph.steps[0]
        step.transitions.append(
            step.transitions[0].model_copy(update={"condition": "Other"})
        )
        index = flow_fields(graph)
        refs = {path: ref for ref, path in index.references.items()}
        valid = refs["/steps/0/transitions/0/condition"]
        other = refs["/steps/0/transitions/1/condition"]
        short = valid.replace("/condition@", "@")
        for value in [
            short,
            other.replace("/condition@", "@"),
            short.split("@")[0] + "@0000000000",
        ]:

            async def generate(req, value=value):
                if req.response_schema is ReviewCoveragePatch:
                    self.assertTrue(req.recovery)
                    raise ProviderUnavailableError("provider_unavailable")
                prompt = "\n".join(m.text for m in req.messages)
                self.assertIn(valid, prompt)
                self.assertNotIn(other, prompt)
                return _agent_result(
                    dict(
                        coverage=[
                            dict(
                                evidence=self.cases[0],
                                candidate_location="ref",
                                candidate_reference=value,
                                status="covered",
                                explanation="Permitted",
                            )
                        ],
                        findings=[],
                        decision_checks=[],
                    ),
                    "r",
                )

            async def review():
                return await review_artifact(
                    SimpleNamespace(generate=generate),
                    self.request,
                    graph,
                    require_candidate_quotes=True,
                    repair_review_citations=True,
                    field_index=index,
                    required_coverage_ids={self.cases[0]},
                    enforce_source_inventory=False,
                    retry_invalid_response=False,
                )

            if value == short:
                row = (await review()).output.coverage[0]
                self.assertEqual(row.candidate_reference, valid)
                self.assertEqual(
                    row.candidate_location, "/steps/0/transitions/0/condition"
                )
            else:
                with self.assertRaises(ProviderUnavailableError):
                    await review()

    async def test_nine_wrong_references_repair_only_the_visible_fields(self):
        graph = flow_result().output
        graph.steps.append(
            graph.steps[1].model_copy(
                update={
                    "step_id": "STEP-090",
                    "description": "Private unrelated text",
                }
            )
        )
        fields = flow_fields(graph)
        keys = {path: k for k, path in fields.references.items()}
        good = keys["/steps/0/description"]
        wrong = keys["/steps/2/description"]
        rows = [
            dict(
                evidence=self.cases[0] + f" clause {i}",
                candidate_reference=wrong if i < 9 else good,
                candidate_location="ref",
                status="covered",
                explanation="Valid consent",
            )
            for i in range(10)
        ]
        repaired = []

        async def generate(req):
            if req.response_schema is ArtifactQualityReview:
                return _agent_result(
                    dict(coverage=rows, findings=[], decision_checks=[]), "r"
                )
            self.assertIs(req.response_schema, ReviewCoveragePatch)
            self.assertFalse(req.sources)
            text = req.messages[0].text
            self.assertNotIn("Private unrelated text", text)
            choices = json.loads(
                text.split("Eligible keys by coverage index: ")[1].splitlines()[0]
            )
            changes = []
            for key, allowed in choices.items():
                self.assertIn(good, allowed)
                self.assertNotIn(wrong, allowed)
                i = int(key)
                repaired.append(i)
                changes.append(
                    {**rows[i], "coverage_index": i, "candidate_reference": good}
                )
            return _agent_result(dict(corrections=changes, missing_coverage=[]), "p")

        result = await review_artifact(
            SimpleNamespace(generate=generate),
            self.request,
            graph,
            require_candidate_quotes=True,
            repair_review_citations=True,
            field_index=fields,
            required_coverage_ids={self.cases[0]},
            enforce_source_inventory=False,
        )
        self.assertCountEqual(repaired, range(9))
        self.assertTrue(
            all(
                row.candidate_location == "/steps/0/description"
                for row in result.output.coverage
            )
        )

    async def test_citation_repair_cannot_invent_support_or_change_covered_claim(self):
        graph = flow_result().output
        index = flow_fields(graph)
        original = dict(
            evidence=self.cases[0],
            candidate_reference="stale",
            candidate_location="ref",
            status="covered",
            explanation="Claim",
        )
        for unsupported in (False, True):
            calls = []

            async def generate(req, unsupported=unsupported, calls=calls):
                calls.append(req)
                if len(calls) == 1:
                    return _agent_result(
                        dict(coverage=[original], decision_checks=[], findings=[]), "r"
                    )
                self.assertFalse(req.sources)
                correction = {
                    **original,
                    "coverage_index": 0,
                    "explanation": "Missing guard",
                    "candidate_reference": next(iter(index.references)),
                }
                if unsupported:
                    correction.update(
                        status="missing",
                        candidate_location="STEP-001",
                        candidate_reference=None,
                    )
                return _agent_result(
                    dict(corrections=[correction], missing_coverage=[]), "p"
                )

            with self.assertRaises(
                QualityReviewError if unsupported else InvalidReviewResponseError
            ):
                await review_artifact(
                    SimpleNamespace(generate=generate),
                    self.request,
                    graph,
                    field_index=index,
                    require_candidate_quotes=True,
                    repair_review_citations=True,
                    enforce_source_inventory=False,
                )
            self.assertEqual(len(calls), 2 if unsupported else 3)
            if not unsupported:
                self.assertNotEqual(calls[-2].messages, calls[-1].messages)

    async def test_branch_references_are_lossless_and_local_to_the_prompt(self):
        graph = await self.draft()
        graph.workflows *= 4
        saved = graph.model_dump_json()
        prompt = json.loads(graph.prompt_json())
        self.assertLess(len(graph.prompt_json()), len(saved))
        source = AISource(
            uuid4(), "flow.json", "data_flow_design", "application/json", saved
        )
        packed = compact_flow_sources((source,), include_flow=True)
        self.assertIn("branch_ids", packed[0].content)
        self.assertEqual(compact_flow_sources(packed, include_flow=True), packed)
        self.assertEqual(source.content, saved)
        prompt.pop("branch_key")
        edges = {
            edge.pop("branch_id"): {
                "from_step_id": step["step_id"],
                "condition": edge["condition"],
            }
            for step in prompt["steps"]
            for edge in step["transitions"]
        }
        for view in prompt["workflows"]:
            view["branches"] = [edges[number] for number in view.pop("branch_ids")]
        self.assertEqual(prompt, json.loads(saved))
        self.assertEqual(graph.model_dump_json(), saved)
        graph.workflows[1].branches[0].condition = "Unrecognized branch"
        self.assertEqual(graph.prompt_json(), graph.model_dump_json())

    def test_keep_sibling_scenarios_together_without_extra_reviews(self):
        ids = [
            f"REQ-{owner:03}-SC-{i:02}"
            for owner, count in enumerate([3, 6, 11, 3], 1)
            for i in range(1, count + 1)
        ]
        self.assertEqual(list(_scenario_groups(ids)), [set(ids[:9]), set(ids[9:])])
        for n in range(len(self.cases) + 1):
            groups = list(_scenario_groups(self.cases[:n]))
            self.assertEqual(len(groups), (n + 15) // 16)
            self.assertTrue(all(0 < len(group) <= 16 for group in groups))
            self.assertCountEqual(
                [k for group in groups for k in group], self.cases[:n]
            )

    def test_shared_step_owner_change_keeps_other_cases_and_references(self):
        graph = self.graph
        other = "REQ-002-SC-01"
        graph.scenario_paths = [
            graph.scenario_paths[0],
            graph.scenario_paths[0].model_copy(update={"scenario_id": other}),
        ]
        keys = {other, self.cases[0]}
        before = _case_signatures(graph, keys)
        fields = flow_fields(graph)
        graph.steps[1].requirement_ids.append("REQ-002")
        after = _case_signatures(graph, keys)
        self.assertEqual(before[self.cases[0]], after[self.cases[0]])
        self.assertNotEqual(before[other], after[other])
        self.assertEqual(fields.references, flow_fields(graph).references)
        self.assertNotIn("/steps/1/description", fields.eligible[other])
        self.assertIn("/steps/1/description", flow_fields(graph).eligible[other])
        graph.steps[1].rules.append("Recheck permission.")
        changed = _case_signatures(graph, keys)
        for key in keys:
            self.assertNotEqual(after[key], changed[key])

    async def test_partial_patch_cannot_replace_an_out_of_scope_step(self):
        change = FlowViewRevision(steps=[self.graph.steps[0]], remove_step_ids=[])
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result(change, "patch"))
        )
        with self.assertRaises(DataDesignValidationError):
            await _revise_design(
                provider, self.request, self.graph, True, read_only={"STEP-001"}
            )

    def test_patch_keeps_shared_mappings_and_ignores_unrelated_ones(self):
        mapping = mapping_result().output
        for i in range(2, 12):
            key = f"REQ-{i:03}"
            mid = f"MAP-{i:03}"
            mapping.mappings.append(
                mapping.mappings[0].model_copy(
                    update={
                        "mapping_id": mid,
                        "requirement_ids": [key],
                        "target_entity_id": "ENT-002",
                    }
                )
            )
            mapping.feature_feasibility.append(
                mapping.feature_feasibility[0].model_copy(
                    update={"requirement_id": key, "mapping_ids": [mid]}
                )
            )
        mapping.feature_feasibility[0].mapping_ids.append("MAP-002")
        src = replace(self.request.sources[2], content=mapping.model_dump_json())
        sources = compact_flow_sources((src,))
        (projected,) = flow_mapping_evidence(sources, (src,), {"REQ-001", "MAP-003"})
        self.assertIn("MAP-002", projected.content)
        self.assertIn("MAP-003", projected.content)
        self.assertNotIn("MAP-004", projected.content)
        self.assertIn("MAP-004", sources[0].content)
        self.assertEqual(flow_mapping_evidence(sources, (src,), {"REQ-999"}), sources)

    def test_unrelated_menu_redirect_preserves_route_but_guard_changes_do_not(self):
        graph = self.graph
        graph.scenario_paths = graph.scenario_paths[:2]
        start, end = graph.steps
        start.kind = "router"
        start.transitions.append(
            start.transitions[0].model_copy(
                update={"condition": "Open settings", "to_step_id": "STEP-003"}
            )
        )
        graph.steps.extend(
            end.model_copy(update={"step_id": key}) for key in ["STEP-003", "STEP-004"]
        )
        graph.scenario_paths[1].result_step_ids = ["STEP-003"]
        keys = set(self.cases[:2])
        before = _case_signatures(graph, keys)
        start.transitions[1].to_step_id = "STEP-004"
        after = _case_signatures(graph, keys)
        self.assertEqual(before[self.cases[0]], after[self.cases[0]])
        self.assertNotEqual(before[self.cases[1]], after[self.cases[1]])
        start.transitions[1].condition = "Without permission"
        self.assertNotEqual(
            after[self.cases[0]], _case_signatures(graph, keys)[self.cases[0]]
        )
        start.kind = "decision"
        guarded = _case_signatures(graph, keys)
        start.transitions[1].to_step_id = "STEP-003"
        self.assertNotEqual(
            guarded[self.cases[0]], _case_signatures(graph, keys)[self.cases[0]]
        )

    async def test_named_view_includes_omitted_denial_once(self):
        graph = await self.draft()
        start, end = graph.steps
        start.kind = "decision"
        start.transitions.append(
            start.transitions[0].model_copy(
                update={"condition": "No access", "to_step_id": "STEP-003"}
            )
        )
        graph.steps.append(end.model_copy(update={"step_id": "STEP-003"}))
        for _ in range(2):
            result = await select_views(
                SimpleNamespace(generate=self.generate),
                self.request,
                _agent_result(graph, "x"),
                None,
                self.storage,
                None,
            )
            graph = result.output
            self.assertEqual(
                [b.condition for b in graph.workflows[0].branches].count("No access"), 1
            )
            DataDesignRenderer._validate_workflows(graph, set(self.cases))
        self.assertEqual(self.calls["FlowSelections"], 1)

    def test_external_shortcut_invalidates_only_the_dependent_path(self):
        graph = self.graph
        graph.scenario_paths = graph.scenario_paths[:2]
        start, end = graph.steps
        other = start.model_copy(deep=True, update={"step_id": "STEP-003"})
        other.transitions[0].to_step_id = "STEP-004"
        graph.steps.extend([other, end.model_copy(update={"step_id": "STEP-004"})])
        graph.scenario_paths[1].trigger_step_id = "STEP-003"
        graph.scenario_paths[1].result_step_ids = ["STEP-004"]
        keys = set(self.cases[:2])
        before = _case_signatures(graph, keys)
        shortcut = start.model_copy(deep=True, update={"step_id": "STEP-005"})
        graph.steps.append(shortcut)
        after = _case_signatures(graph, keys)
        self.assertNotEqual(before[self.cases[0]], after[self.cases[0]])
        self.assertEqual(before[self.cases[1]], after[self.cases[1]])

    async def test_local_review_budget_keeps_independent_consistency_check(self):
        graph = self.graph
        graph.scenario_paths = graph.scenario_paths[:12]
        graph.unresolved_questions = ["When should the session expire?"]
        baseline, *rest = self.request.sources
        baseline = replace(
            baseline, content=baseline.content.split("### " + self.cases[12])[0]
        )
        request = replace(self.request, sources=(baseline, *rest))
        calls = []

        async def generate(req):
            keys = json.loads(req.messages[-1].text.split("Required coverage IDs: ")[1])
            calls.append((len(keys), req.thinking_level))
            rows = [
                dict(
                    evidence=k,
                    candidate_location="/steps/0/description",
                    candidate_quote=graph.steps[0].description,
                    status="covered",
                    explanation="Supported",
                )
                for k in keys
            ]
            if self.cases[0] in keys and len(keys) > 1:
                rows.append(
                    dict(
                        evidence=self.cases[0],
                        candidate_location="STEP-001",
                        status="missing",
                        explanation="Check permission before release.",
                    )
                )
            return _agent_result(
                dict(coverage=rows, findings=[], decision_checks=[]), "r"
            )

        async def review():
            return await review_flow(
                SimpleNamespace(generate=generate),
                request,
                graph,
                required_coverage_ids={"REQ-001", *self.cases[:12]},
                focus="Check",
                storage=self.storage,
                require_candidate_quotes=True,
                enforce_source_inventory=False,
                include_generation_contract=False,
            )

        with self.assertRaises(ScenarioReviewError):
            await review()
        self.assertCountEqual(
            calls,
            [
                (1, gemini_config.GEMINI_REVIEW_THINKING_LEVEL),
                (12, gemini_config.GEMINI_THINKING_LEVEL),
            ],
        )
        calls.clear()
        graph.scenario_paths[0].required_step_ids = ["STEP-001"]
        result = await review()
        self.assertEqual(calls, [(1, gemini_config.GEMINI_THINKING_LEVEL)])
        self.assertEqual(len(result.output.coverage), 13)

    async def test_unassigned_finding_rechecks_its_group_at_review_level(self):
        graph = self.graph
        graph.scenario_paths = graph.scenario_paths[:23]
        graph.unresolved_questions = []
        baseline, *rest = self.request.sources
        baseline = replace(
            baseline, content=baseline.content.split("### " + self.cases[23])[0]
        )
        request = replace(self.request, sources=(baseline, *rest))
        requested = []
        fail = True

        async def generate(req):
            keys = json.loads(req.messages[-1].text.split("Required coverage IDs: ")[1])
            requested.extend(keys)
            global_check = keys == ["REQ-001"]
            step = json.loads(req.sources[-1].content)["steps"][0]
            self.assertEqual("evidence" in step, global_check)
            self.assertEqual(step["rules"], graph.steps[0].rules)
            self.assertEqual(
                req.thinking_level,
                gemini_config.GEMINI_REVIEW_THINKING_LEVEL
                if global_check or not fail
                else gemini_config.GEMINI_THINKING_LEVEL,
            )
            findings = []
            if fail and self.cases[0] in keys:
                findings = [
                    dict(
                        item_key=None,
                        location="/steps/0/description",
                        issue="Missing consent check",
                        correction="Check before release",
                        evidence="Consent",
                        severity="material",
                        confidence="high",
                    )
                ]
            if fail and self.cases[22] in keys:
                findings = [
                    dict(
                        item_key=None,
                        location="Overview",
                        issue="Long label",
                        correction="Shorten the label",
                        evidence="Label",
                        severity="minor",
                        confidence="high",
                    )
                ]
            rows = [
                dict(
                    evidence=k,
                    candidate_location="/steps/0/description",
                    candidate_quote=graph.steps[0].description,
                    status="covered",
                    explanation="Verified",
                )
                for k in keys
            ]
            return _agent_result(
                dict(coverage=rows, findings=findings, decision_checks=[]), "r"
            )

        async def review():
            return await review_flow(
                SimpleNamespace(generate=generate),
                request,
                graph,
                required_coverage_ids={"REQ-001", *self.cases[:23]},
                focus="Check",
                storage=self.storage,
                require_candidate_quotes=True,
                enforce_source_inventory=False,
                include_generation_contract=False,
            )

        with self.assertRaises(ScenarioReviewError) as failed:
            await review()
        self.assertCountEqual(requested, ["REQ-001", *self.cases[:23]])
        requested.clear()
        with self.assertRaises(ScenarioReviewError):
            await review()
        self.assertFalse(requested)
        error = failed.exception
        error.review.findings.append(
            error.review.findings[0].model_copy(
                update={"item_key": self.cases[1], "evidence": "Second entry"}
            )
        )
        detail = json.loads(flow_repair_detail(error))
        self.assertEqual(len(detail["findings"]), 1)
        self.assertCountEqual(
            [r["evidence"] for r in detail["findings"][0]["reports"]],
            ["Consent", "Second entry"],
        )
        fail = False
        graph.scenario_paths[0].required_step_ids = ["STEP-001"]
        result = await review()
        self.assertCountEqual(requested, self.cases[:16])
        self.assertEqual(len(result.output.coverage), 24)

    async def test_parallel_reviews_restore_pointers_and_reuse_unchanged_cases(self):
        graph = await self.draft()
        graph.steps.insert(
            0, graph.steps[-1].model_copy(update={"step_id": "STEP-099"})
        )
        requested = []
        self.peak = 0

        async def generate(req):
            keys = json.loads(req.messages[-1].text.split("Required coverage IDs: ")[1])
            requested.extend(keys)
            if keys == ["REQ-001"]:
                await asyncio.sleep(0)
                if len(graph.steps) == 3:
                    self.assertGreater(self.active, 0)
                self.assertIn("## REQ-001", req.sources[0].content)
                self.assertNotIn("### REQ-001-SC-", req.sources[0].content)
                self.assertEqual(req.sources[1:3], self.request.sources[1:3])
                offset = len(graph.steps) - 2
            else:
                self.assertEqual(len(req.sources), 2)
                for key in self.cases:
                    self.assertEqual(
                        f"### {key} ·" in req.sources[0].content, key in keys
                    )
                self.active += 1
                self.peak = max(self.active, self.peak)
                await asyncio.sleep(0.01)
                self.active -= 1
                offset = 0
            return _agent_result(
                dict(
                    coverage=[
                        dict(
                            evidence=k,
                            candidate_location=f"/steps/{offset}/description",
                            candidate_quote=graph.steps[-2].description,
                            status="covered",
                            explanation="Supported",
                        )
                        for k in keys
                    ],
                    findings=[],
                    decision_checks=[],
                ),
                "q",
            )

        async def review():
            return await review_flow(
                SimpleNamespace(generate=generate),
                self.request,
                graph,
                required_coverage_ids={"REQ-001", *self.cases},
                focus="Check all gates",
                storage=self.storage,
                progress=self.events.append,
                require_candidate_quotes=True,
                repair_review_citations=True,
                enforce_source_inventory=False,
                include_generation_contract=False,
            )

        result = await review()
        self.assertCountEqual(requested, [*self.cases, "REQ-001"])
        self.assertEqual(requested[0], "REQ-001")
        self.assertEqual(self.events[-1]["chunks_completed"], 109)
        self.assertGreater(self.peak, 1)
        self.assertEqual(len(result.output.coverage), 110)
        self.assertTrue(
            all(
                row.candidate_location == "/steps/1/description"
                for row in result.output.coverage
            )
        )
        self.assertEqual(result.input_token_count, 8 * 12)
        requested.clear()
        cached = await review()
        self.assertEqual(cached.input_token_count, 0)
        self.assertFalse(requested)
        # Mapping evidence only reaches the global reviewer. Its new revision
        # must not discard 108 independent, unchanged scenario verdicts.
        baseline, mapping, *others = self.request.sources
        self.request = replace(
            self.request,
            sources=(baseline, replace(mapping, artifact_id=uuid4()), *others),
        )
        graph.scenario_paths[0].required_step_ids = ["STEP-001"]
        graph.workflows[0].label = "Check consent before contact"
        changed = await review()
        self.assertEqual(changed.input_token_count, 2 * 12)
        self.assertCountEqual(requested, [self.cases[0], "REQ-001"])
        self.assertEqual(len(changed.output.coverage), 110)
        requested.clear()
        key = next(k for k in self.storage.values if k.startswith("review-cache/flow-"))
        saved = json.loads(self.storage.values[key])
        saved["review"]["coverage"].pop()
        self.storage.values[key] = json.dumps(saved).encode()
        graph.scenario_paths[1].required_step_ids = ["STEP-001"]
        graph.workflows[0].label = "Check contact status"
        await review()
        # A damaged checkpoint falls back to the original validated batch cache.
        self.assertCountEqual(requested, [*self.cases[:16], "REQ-001"])
        requested.clear()
        graph.steps[1].rules.append("Repeat eligibility before release.")
        await review()
        self.assertCountEqual(requested, [*self.cases, "REQ-001"])
        self.assertEqual(requested[0], "REQ-001")
        requested.clear()
        graph.steps.pop(0)
        result = await review()
        self.assertEqual(requested, ["REQ-001"])
        self.assertEqual(len(result.output.coverage), 110)
        self.assertTrue(
            all(
                c.candidate_location == "/steps/0/description"
                for c in result.output.coverage
            )
        )

        requested.clear()
        graph.steps[0].evidence[0].locator = "Updated clause location"
        result = await review()
        self.assertEqual(requested, ["REQ-001"])
        self.assertEqual(len(result.output.coverage), 110)

    async def test_retry_reviews_failed_and_changed_cases_across_batches(self):
        graph = await self.draft()
        requested = []
        gaps = {self.cases[1], self.cases[21], self.cases[22], self.cases[80]}
        changed = self.cases[15]

        async def generate(req):
            ids = json.loads(req.messages[-1].text.split("Required coverage IDs: ")[1])
            requested.extend(ids)
            rows = [
                dict(
                    evidence=key + ": Verify permission.",
                    candidate_location="/steps/0/description",
                    candidate_quote=graph.steps[0].description,
                    status="covered",
                    explanation="Checked",
                )
                for key in ids
            ]
            for key in gaps.intersection(ids):
                rows.append(
                    dict(
                        evidence=key + ": Missing branch.",
                        candidate_location="STEP-001",
                        status="missing",
                        explanation="Show the missing branch.",
                    )
                )
            return _agent_result(
                dict(coverage=rows, findings=[], decision_checks=[]), "r"
            )

        async def review():
            return await review_flow(
                SimpleNamespace(generate=generate),
                self.request,
                graph,
                required_coverage_ids={"REQ-001", *self.cases},
                focus="Check",
                storage=self.storage,
                require_candidate_quotes=True,
                enforce_source_inventory=False,
                include_generation_contract=False,
            )

        with self.assertRaises(ScenarioReviewError) as failed:
            await review()
        excerpt, sources = flow_repair_context(
            graph, self.request.sources, failed.exception
        )
        self.assertCountEqual([p.scenario_id for p in excerpt.scenario_paths], gaps)
        self.assertEqual(len(sources), 1)
        self.assertCountEqual(requested, ["REQ-001", *self.cases])
        requested.clear()
        with self.assertRaises(ScenarioReviewError) as retry:
            await review()
        self.assertEqual(failed.exception.repair_detail, retry.exception.repair_detail)
        self.assertFalse(requested)
        graph.scenario_paths[1].required_step_ids = ["STEP-001"]
        with self.assertRaises(ScenarioReviewError):
            await review()
        self.assertCountEqual(requested, gaps)
        requested.clear()
        graph.scenario_paths[1].required_step_ids = []
        graph.scenario_paths[15].required_step_ids = ["STEP-001"]
        expected = gaps | {changed}  # Same global graph reuses the successful review.
        gaps.clear()
        result = await review()
        self.assertCountEqual(requested, expected)
        self.assertEqual(len(result.output.coverage), 110)
        self.assertTrue(all(c.status == "covered" for c in result.output.coverage))
        requested.clear()
        self.request = replace(
            self.request, messages=(AIMessage("user", "New decision"),)
        )
        await review()
        self.assertCountEqual(requested, ["REQ-001", *self.cases])

    async def test_interrupted_batch_cancels_siblings_and_global_review(self):
        graph = await self.draft()
        entered = asyncio.Event()
        stopped = asyncio.Event()

        async def generate(req):
            if len(req.sources) > 2:
                entered.set()
                try:
                    await asyncio.Event().wait()
                finally:
                    stopped.set()
            if self.cases[0] in req.messages[-1].text:
                await asyncio.wait_for(entered.wait(), 1)
                raise ProviderUnavailableError("provider_timeout")
            await asyncio.Event().wait()

        with self.assertRaises(ProviderUnavailableError):
            await review_flow(
                SimpleNamespace(generate=generate),
                self.request,
                graph,
                required_coverage_ids={"REQ-001", *self.cases},
                focus="Check",
                storage=None,
                require_candidate_quotes=True,
                repair_review_citations=True,
                enforce_source_inventory=False,
            )
        self.assertTrue(stopped.is_set())

    async def test_reviews_share_one_limit_including_the_global_check(self):
        graph = await self.draft()
        for width in (1, 2, 8):
            self.active = self.peak = 0

            async def generate(req):
                self.active += 1
                self.peak = max(self.peak, self.active)
                await asyncio.sleep(0.01)
                self.active -= 1
                ids = json.loads(
                    req.messages[-1].text.split("Required coverage IDs: ")[1]
                )
                return _agent_result(
                    dict(
                        coverage=[
                            dict(
                                evidence=k,
                                candidate_location="/steps/0/description",
                                candidate_quote=graph.steps[0].description,
                                status="covered",
                                explanation="Supported",
                            )
                            for k in ids
                        ],
                        findings=[],
                        decision_checks=[],
                    ),
                    "r",
                )

            with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", width):
                await review_flow(
                    SimpleNamespace(generate=generate),
                    self.request,
                    graph,
                    required_coverage_ids={"REQ-001", *self.cases},
                    focus="Check",
                    storage=None,
                    require_candidate_quotes=True,
                    enforce_source_inventory=False,
                )
            self.assertEqual(self.peak, width)

    async def test_broad_failed_retry_skips_full_audit_until_paths_pass(self):
        graph = await self.draft()
        calls = []
        failing = {self.cases[0], self.cases[17]}

        async def generate(req):
            keys = json.loads(req.messages[-1].text.split("Required coverage IDs: ")[1])
            calls.append((keys, req.thinking_level))
            rows = [
                dict(
                    evidence=key,
                    candidate_location="/steps/0/description",
                    candidate_quote=graph.steps[0].description
                    if key not in failing
                    else None,
                    status="missing" if key in failing else "covered",
                    explanation="Check path",
                )
                for key in keys
            ]
            return _agent_result(
                dict(coverage=rows, findings=[], decision_checks=[]), "review"
            )

        async def review():
            return await review_flow(
                SimpleNamespace(generate=generate),
                self.request,
                graph,
                required_coverage_ids={"REQ-001", *self.cases},
                focus="Check",
                storage=self.storage,
                require_candidate_quotes=True,
                enforce_source_inventory=False,
            )

        with self.assertRaises(ScenarioReviewError):
            await review()
        self.assertEqual(calls[0][0], ["REQ-001"])
        graph.steps[0].description += " Recheck before scheduling."
        calls.clear()
        with self.assertRaises(ScenarioReviewError):
            await review()
        self.assertCountEqual([k for keys, _ in calls for k in keys], self.cases)
        for keys, level in calls:
            self.assertEqual(
                level,
                gemini_config.GEMINI_REVIEW_THINKING_LEVEL
                if failing.intersection(keys)
                else gemini_config.GEMINI_THINKING_LEVEL,
            )
        graph.steps[0].description += " Also recheck before sending."
        calls.clear()
        failing.clear()
        result = await review()
        self.assertEqual(
            calls[-1], (["REQ-001"], gemini_config.GEMINI_REVIEW_THINKING_LEVEL)
        )
        self.assertEqual(len(result.output.coverage), 110)

    async def test_scenario_and_global_blockers_reach_one_repair(self):
        graph = await self.draft()

        async def generate(req):
            ids = json.loads(req.messages[-1].text.split("Required coverage IDs: ")[1])
            rows = [
                dict(
                    evidence=k,
                    candidate_location="/steps/0/description",
                    candidate_quote=graph.steps[0].description,
                    status="covered",
                    explanation="Verified",
                )
                for k in ids
            ]
            if ids[0] in (self.cases[0], "REQ-001"):
                rows[0].update(
                    status="missing", candidate_quote=None, explanation="Gap " + ids[0]
                )
            return _agent_result(
                dict(coverage=rows, findings=[], decision_checks=[]), "r"
            )

        with self.assertRaises(QualityReviewError) as exc:
            await review_flow(
                SimpleNamespace(generate=generate),
                self.request,
                graph,
                required_coverage_ids={"REQ-001", *self.cases},
                focus="Check",
                storage=None,
                require_candidate_quotes=True,
                repair_review_citations=True,
                enforce_source_inventory=False,
            )
        self.assertCountEqual(
            [f.issue for f in exc.exception.review.findings],
            ["Gap REQ-001", "Gap " + self.cases[0]],
        )

    async def test_failed_full_review_keeps_valid_scenarios_and_runs_again(self):
        signoff = self.cases[-1]
        self.graph.non_flow_scenarios = [
            DataFlowScenarioExclusion(
                scenario_id=signoff,
                reason="Business owner confirms scope before launch.",
            )
        ]
        self.graph.scenario_paths.pop()
        graph = await self.draft()
        baseline, *sources = self.request.sources
        content = baseline.content.rsplit(f"### {signoff}", 1)[0]
        self.request = replace(
            self.request,
            sources=(
                replace(
                    baseline,
                    content=content + f"### {signoff} · External confirmation\n"
                    "- **Then:** The business owner confirms scope before launch.",
                ),
                *sources,
            ),
        )
        requested = []
        global_gap = True

        async def generate(req):
            keys = json.loads(req.messages[-1].text.split("Required coverage IDs: ")[1])
            requested.extend(keys)
            candidate = json.loads(req.sources[-1].content)
            rows = [
                dict(
                    evidence=key,
                    candidate_location="/steps/0/description",
                    candidate_quote=graph.steps[0].description,
                    status="covered",
                    explanation="Verified",
                )
                for key in keys
            ]
            if keys == ["REQ-001"]:
                self.assertNotIn(signoff, req.sources[0].content)
                self.assertFalse(candidate["non_flow_scenarios"])
                self.assertNotIn("scenario_paths", candidate)
                self.assertTrue(candidate["workflows"])
                if global_gap:
                    rows[0].update(
                        status="missing",
                        candidate_quote=None,
                        explanation="The overview omits the consent gate.",
                    )
            elif signoff in keys:
                self.assertIn(signoff, req.sources[0].content)
                for row in rows:
                    if row["evidence"] == signoff:
                        row.update(
                            candidate_location="/non_flow_scenarios/0/reason",
                            candidate_quote=candidate["non_flow_scenarios"][0][
                                "reason"
                            ],
                        )
            return _agent_result(
                dict(coverage=rows, findings=[], decision_checks=[]), "q"
            )

        async def review():
            return await review_flow(
                SimpleNamespace(generate=generate),
                self.request,
                graph,
                required_coverage_ids={"REQ-001", *self.cases},
                focus="Check",
                storage=self.storage,
                require_candidate_quotes=True,
                enforce_source_inventory=False,
            )

        with self.assertRaisesRegex(QualityReviewError, "did not pass"):
            await review()
        self.assertCountEqual(requested, ["REQ-001", *self.cases])
        requested.clear()
        with self.assertRaisesRegex(QualityReviewError, "did not pass") as retry:
            await review()
        self.assertIs(type(retry.exception), QualityReviewError)
        self.assertFalse(requested)

        graph.required_views[0].label = "Contact decision with consent"
        graph.workflows[0].label = graph.required_views[0].label
        with self.assertRaisesRegex(QualityReviewError, "did not pass"):
            await review()
        self.assertEqual(requested, ["REQ-001"])
        requested.clear()

        global_gap = False
        graph.workflows[0].label = "Updated overview"
        graph.scenario_paths[0].required_step_ids = ["STEP-001"]
        result = await review()
        self.assertCountEqual(requested, ["REQ-001", self.cases[0]])
        self.assertEqual(len(result.output.coverage), 110)

        requested.clear()
        graph.scenario_paths[0].required_step_ids = []
        result = await review()
        self.assertEqual(requested, [self.cases[0]])
        self.assertEqual(len(result.output.coverage), 110)

    def test_sparse_exclusion_revision_preserves_other_external_confirmations(self):
        draft = self.graph.model_copy(deep=True)
        first, second = self.cases[:2]
        draft.scenario_paths = draft.scenario_paths[2:]
        draft.non_flow_scenarios = [
            DataFlowScenarioExclusion(scenario_id=key, reason="External approval")
            for key in (first, second)
        ]
        patch = FlowViewRevision(
            steps=[],
            remove_step_ids=[],
            non_flow_scenarios=[
                DataFlowScenarioExclusion(
                    scenario_id=first, reason="Business owner approval"
                )
            ],
        )
        result = _apply_design_revision(draft, patch)
        self.assertEqual(
            [e.scenario_id for e in result.non_flow_scenarios], [first, second]
        )
        patch.scenario_paths = [self.graph.scenario_paths[1]]
        result = _apply_design_revision(draft, patch)
        self.assertEqual([e.scenario_id for e in result.non_flow_scenarios], [first])
        self.assertIn(second, [p.scenario_id for p in result.scenario_paths])

    async def test_repeated_defect_stops_before_whole_graph_regeneration(self):
        async def generate(req):
            if req.response_schema is FlowViewRevision:
                self.calls["revision"] += 1
                revised = self.graph.steps[0].model_copy(
                    update={"description": "Read the lead's recorded permission."}
                )
                return _agent_result(
                    FlowViewRevision(steps=[revised], remove_step_ids=[]), "p"
                )
            return await self.generate(req)

        def reject(*args, **kwargs):
            self.calls["review"] += 1
            location = "/steps/0" if self.calls["review"] == 1 else "STEP-001"
            raise QualityReviewError(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence="REQ-001",
                            candidate_location=location,
                            status="missing",
                            explanation="Missing guard",
                        )
                    ],
                    decision_checks=[],
                    findings=[
                        dict(
                            issue="Missing guard",
                            location=location,
                            correction="Check consent",
                            evidence="REQ-001",
                            confidence="high",
                            severity="material",
                        )
                    ],
                )
            )

        with (
            patch(
                "core.v1.services.data_design.generation.review_flow",
                side_effect=reject,
            ),
            self.assertRaises(QualityReviewError),
        ):
            await DataDesignGenerationService._draft(
                SimpleNamespace(generate=generate),
                self.request,
                self.evidence,
                FLOW_SPEC,
                {"REQ-001"},
                (),
                None,
                self.events.append,
                scenario_ids=set(self.cases),
                storage=self.storage,
                correlation_id=self.scope,
            )
        self.assertEqual(self.calls["revision"], 1)
        self.assertEqual(self.calls["FlowGraph"], 1)
