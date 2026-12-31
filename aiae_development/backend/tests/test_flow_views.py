"""Exercise large Data Flow generation without calling a live model."""

import asyncio
import hashlib
import json
import unittest
from collections import Counter
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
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
from core.v1.services.data_design.flow_draft import (
    FlowOutline,
    FlowPart,
    FlowSection,
    OutlineRepair,
    PlannedStep,
    WriteGuard,
    _apply_routes,
    _check_guards,
    _check_outline,
    _repair_topology,
    _schedule_siblings,
    _section_steps,
    draft_sections,
)
from core.v1.services.data_design.flow_outline import CompactFlowOutline
from core.v1.services.data_design.flow_review import (
    FlowRepairBudget,
    ScenarioReviewError,
    _case_signatures,
    _GraphChecks,
    _permission_sections,
    _repair_owners,
    _route_groups,
    _route_index,
    _routine_batch,
    _scenario_groups,
    flow_fields,
    flow_patch_prompt,
    flow_repair_context,
    flow_repair_detail,
    required_route_ids,
    review_flow,
    shared_route_focus,
)
from core.v1.services.data_design.flow_scope import flow_section_evidence
from core.v1.services.data_design.flow_views import (
    FlowSelection,
    FlowSelections,
    FlowViewAdditions,
    FlowViewRevision,
    RoutePlanError,
    RoutePlanRevision,
    _closed_view,
    _project_router_views,
    _selection_baseline,
    _validate_view,
    _workflow,
    check_route_plan,
    complete_required_decisions,
    complete_router_journey,
    draft_graph,
    select_views,
)
from core.v1.services.data_design.generation import (
    DataDesignGenerationService,
    _apply_design_revision,
    _design_request,
    _DesignInputs,
    _edit_context,
    _FlowReviewRecovery,
    _only_view_titles_changed,
    _reconcile_flow_questions,
    _refresh_mapping_citations,
    _requested_route_ids,
    _revise_design,
    _start_revision,
    _view_addition_request,
    _visible_flow,
)
from core.v1.services.data_design.rendering import (
    DataDesignRenderer,
    DataDesignValidationError,
    WorkflowValidationError,
)
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    DataFlowScenarioExclusion,
    FlowGraph,
    FlowViewTarget,
    RecordWrite,
    ScenarioPath,
    ScenarioRun,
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
    def test_shared_citations_expand_independently_and_reject_invalid_indices(self):
        graph = flow_result().output
        data = graph.model_dump(exclude={"workflows"})
        citation = data["steps"][0]["evidence"][0]
        for step in data["steps"]:
            step["evidence"] = [1]
        data["citations"] = [citation]
        expanded = FlowGraph.model_validate(data).expand()
        self.assertEqual(expanded.steps[0].evidence, expanded.steps[1].evidence)
        self.assertIsNot(expanded.steps[0].evidence[0], expanded.steps[1].evidence[0])
        for bad in (0, 2, True, "1"):
            data["steps"][0]["evidence"] = [bad]
            with self.assertRaises(ValueError):
                FlowGraph.model_validate(data)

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

    async def test_graph_writer_omits_view_presentation(self):
        instruction = load_agent_prompt(AgentPromptName.DATA_FLOW)
        request = replace(self.request, system_instruction=instruction)
        provider = AsyncMock(side_effect=self.generate)
        await draft_graph(SimpleNamespace(generate=provider), request, None, None)
        sent = provider.await_args.args[0].system_instruction
        self.assertIn("record_writes", sent)
        self.assertIn("scenario_paths", sent)
        self.assertNotIn("## Select workflow views", sent)
        self.assertNotIn("workflow menu", sent)
        self.assertIn("workflow menu", instruction)

    async def generate(self, req):
        schema = req.response_schema
        self.calls[schema.__name__] += 1
        if schema.__name__ == "FlowGraph":
            if self.truncate and self.calls["FlowGraph"] == 1:
                raise ProviderUnavailableError("provider_output_truncated")
            if self.truncate:
                self.assertTrue(req.recovery)
                self.assertIn("short", req.messages[-1].text.lower())
            graph = self.graph.model_dump(exclude={"workflows"})
            citations = []
            for step in graph["steps"]:
                refs = []
                for evidence in step["evidence"]:
                    if evidence not in citations:
                        citations.append(evidence)
                    refs.append(citations.index(evidence) + 1)
                step["evidence"] = refs
            return _agent_result(
                schema.model_validate({**graph, "citations": citations}), "g"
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
        downstream = compact_flow_sources((source,), include_er=True)
        self.assertEqual(downstream, (result,))
        self.assertEqual(compact_flow_sources(downstream, include_er=True), downstream)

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

    def test_mapping_refresh_checks_whole_sections_lists_and_ranges(self):
        mapping = mapping_result().output
        mapping.target_entities.append(
            mapping.target_entities[0].model_copy(
                deep=True, update={"entity_id": "ENT-002"}
            )
        )
        mapping.mappings.extend(
            mapping.mappings[0].model_copy(update={"mapping_id": key})
            for key in ("MAP-002", "MAP-003")
        )
        old = replace(self.request.sources[2], content=mapping.model_dump_json())
        mapping.target_entities[0].fields[0].required = False
        new = replace(old, artifact_id=uuid4(), content=mapping.model_dump_json())
        current = [
            "target_entities -> ENT-002",
            "mappings",
            "mappings · MAP-001 to MAP-003",
            "mappings MAP-001, MAP-002..MAP-003",
            "mappings: MAP-001, MAP-003",
            "feature_feasibility REQ-001",
        ]
        stale = [
            "target_entities",
            "target_entities · ENT-001, ENT-002",
            "mappings -> ENT-002",
            "mappings MAP-001..MAP-004",
            "mappings MAP-003 to MAP-001",
            "mappings MAP-001, pending",
        ]
        step = self.graph.steps[0]
        step.evidence = [
            step.evidence[0].model_copy(
                update={"artifact_id": old.artifact_id, "locator": locator}
            )
            for locator in current + stale
        ]
        patched = _refresh_mapping_citations(self.graph, old, new)
        self.assertEqual(
            [c.artifact_id for c in patched.steps[0].evidence],
            [new.artifact_id] * len(current) + [old.artifact_id] * len(stale),
        )

        # A changed interior row invalidates both ranges, but not a disjoint list.
        mapping.mappings[1].transformation = "Use the recorded decision."
        mapping.feature_feasibility[0].status = "needs_information"
        new = replace(new, content=mapping.model_dump_json())
        patched = _refresh_mapping_citations(self.graph, old, new)
        self.assertEqual(
            [
                c.locator
                for c in patched.steps[0].evidence
                if c.artifact_id == new.artifact_id
            ],
            ["target_entities -> ENT-002", "mappings: MAP-001, MAP-003"],
        )
        self.assertTrue(all(c.artifact_id == old.artifact_id for c in step.evidence))

    async def test_shared_classifier_is_repaired_before_any_writer(self):
        graph = self.graph
        choice = flow_result().output.workflows[0].branches[0]
        views = [
            FlowViewTarget(
                label=label,
                kind="journey",
                required_step_ids=[choice.from_step_id],
                required_branches=[choice],
            )
            for label in ("New", "Existing")
        ]
        outline = FlowOutline(
            start_step_id=graph.start_step_id,
            steps=[
                PlannedStep.model_validate(
                    s.model_dump(include=set(PlannedStep.model_fields))
                )
                for s in graph.steps
            ],
            sections=[
                FlowSection(step_ids=[s.step_id], scenario_ids=self.cases[i::2])
                for i, s in enumerate(graph.steps)
            ],
            required_views=[*views, *graph.required_views],
            non_flow_scenarios=[],
            non_data_requirements=[],
            unresolved_questions=[],
        )
        route = outline.steps[0]
        first = route.transitions[0]
        second = first.model_copy(update={"condition": "Existing contact"})
        first.condition = "New contact"
        choice.condition = first.condition
        patch = OutlineRepair.model_validate(
            dict(
                edits=[
                    dict(
                        step_id=route.step_id,
                        kind="decision",
                        transitions=[first, second],
                    )
                ],
                selections=[
                    dict(
                        label="Existing",
                        required_branches=[
                            dict(from_step_id=route.step_id, condition=second.condition)
                        ],
                    )
                ],
            )
        )
        cases = set(self.cases)
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result(patch, "branches"))
        )
        fixed = await _repair_topology(provider, self.request, outline, cases)
        self.assertEqual(
            fixed.required_views[1].required_branches[0].condition, second.condition
        )
        self.assertEqual(outline.required_views[1].required_branches, [choice])
        self.assertEqual(fixed.sections, outline.sections)
        self.assertEqual(fixed.required_views[2:], graph.required_views)
        self.assertIs(
            await _repair_topology(provider, self.request, fixed, cases), fixed
        )
        provider.generate.assert_awaited_once()
        for label, condition in (
            ("Unknown", second.condition),
            ("Contact decision", second.condition),
            ("Existing", "Nonexistent edge"),
            ("Existing", first.condition),
        ):
            bad = patch.model_copy(deep=True)
            bad.selections[0].label = label
            bad.selections[0].required_branches[0].condition = condition
            with self.assertRaises(DataDesignValidationError):
                _apply_routes(outline, bad, cases)

    async def test_invalid_outline_is_repaired_before_section_writers(self):
        graph = self.graph
        outline = FlowOutline.model_validate(
            {
                **graph.model_dump(exclude={"steps", "workflows", "scenario_paths"}),
                "steps": [
                    s.model_dump(
                        include={
                            "step_id",
                            "name",
                            "kind",
                            "requirement_ids",
                            "transitions",
                        }
                    )
                    for s in graph.steps
                ],
                "sections": [
                    FlowSection(step_ids=[s.step_id], scenario_ids=self.cases[i::2])
                    for i, s in enumerate(graph.steps)
                ],
            }
        )
        edit = outline.steps[0].model_dump(include={"step_id", "kind", "transitions"})
        outline.steps[0].transitions = []
        calls = []

        async def generate(req):
            calls.append(req)
            return _agent_result(OutlineRepair(edits=[edit]), "routes")

        provider = SimpleNamespace(generate=generate)
        fixed = await _repair_topology(provider, self.request, outline, set(self.cases))
        self.assertEqual(fixed.steps[0].transitions, graph.steps[0].transitions)
        self.assertEqual(outline.steps[0].transitions, [])
        self.assertEqual(fixed.sections, outline.sections)
        self.assertIs(
            await _repair_topology(provider, self.request, fixed, set(self.cases)),
            fixed,
        )
        self.assertEqual(len(calls), 1)
        self.assertEqual(
            [s.category for s in calls[0].sources], ["requirement_baseline"]
        )
        self.assertIn("Disconnected", calls[0].messages[-1].text)
        self.assertNotIn('"sections"', calls[0].messages[-1].text)
        broken = fixed.model_copy(deep=True)
        broken.steps[0].transitions[0].to_step_id = "STEP-999"
        restored = await _repair_topology(
            provider, self.request, broken, set(self.cases)
        )
        self.assertEqual(restored, fixed)
        self.assertEqual(len(calls), 2)
        self.assertIn("STEP-999", calls[-1].messages[-1].text)
        branching = fixed.model_copy(deep=True)
        edge = branching.steps[0].transitions[0]
        edge.condition = "Granted"
        branching.steps[0].transitions.append(
            edge.model_copy(update={"condition": "Denied"})
        )
        decision = await _repair_topology(
            provider, self.request, branching, set(self.cases)
        )
        self.assertEqual(decision.steps[0].kind, "decision")
        self.assertEqual(branching.steps[0].kind, "action")
        self.assertEqual(decision.steps[0].transitions, branching.steps[0].transitions)
        self.assertEqual(len(calls), 2)
        proposals = [
            dict(edit, step_id="STEP-099"),
            edit,
        ]

        async def route_retry(req):
            calls.append(req)
            return _agent_result(OutlineRepair(edits=[proposals.pop(0)]), "routes")

        recovered = await _repair_topology(
            SimpleNamespace(generate=route_retry),
            self.request,
            outline,
            set(self.cases),
        )
        self.assertEqual(recovered, fixed)
        self.assertEqual(len(calls), 4)
        self.assertIs(calls[-1].response_schema, OutlineRepair)
        self.assertIn("STEP-099", calls[-1].messages[-1].text)
        self.assertIn("existing step", calls[-1].messages[-1].text)
        self.assertEqual(calls[-1].sources, calls[-2].sources)
        self.assertEqual(outline.steps[0].transitions, [])
        for bad in (dict(edit, step_id="STEP-099"), dict(edit, transitions=[])):
            edit = bad
            before = len(calls)
            with self.assertRaises(DataDesignValidationError):
                await _repair_topology(provider, self.request, outline, set(self.cases))
            self.assertEqual(len(calls) - before, 2)

    async def test_parallel_sections_preserve_shared_ids_and_resume(self):
        graph = self.graph
        mapping = mapping_result().output
        for n in range(2, 22):
            field = f"consent_{n}"
            row = mapping.mappings[0].model_copy(
                update={
                    "mapping_id": f"MAP-{n:03}",
                    "source_field": field,
                    "target_field": field,
                }
            )
            mapping.mappings.append(row)
            mapping.feature_feasibility[0].mapping_ids.append(row.mapping_id)
        unrelated = mapping.mappings[0].model_copy(
            update={"mapping_id": "MAP-999", "requirement_ids": ["REQ-999"]}
        )
        mapping.mappings.append(unrelated)
        raw = (
            *self.request.sources[:2],
            replace(self.request.sources[2], content=mapping.model_dump_json()),
        )
        request = replace(self.request, sources=compact_flow_sources(raw))
        self.assertIn("MAP-999", request.sources[2].content)
        groups = [
            FlowSection(step_ids=[step.step_id], scenario_ids=self.cases[i::2])
            for i, step in enumerate(graph.steps)
        ]
        outline = FlowOutline.model_validate(
            {
                **graph.model_dump(exclude={"steps", "workflows", "scenario_paths"}),
                "steps": [
                    step.model_dump(
                        include={
                            "step_id",
                            "name",
                            "kind",
                            "requirement_ids",
                            "transitions",
                        }
                    )
                    for step in graph.steps
                ],
                "sections": groups,
            }
        )
        calls = Counter()
        rules = AISource(
            uuid4(),
            "rules.txt",
            "business_rules",
            "text/plain",
            "Only assigned reviewers.",
        )

        async def generate(req):
            calls[req.response_schema] += 1
            mapping_source = next(
                s for s in req.sources if s.category == "data_mapping_feasibility"
            )
            table = json.loads(mapping_source.content)["evidence"]["mappings"]
            self.assertEqual(
                [row[0] for g in table["groups"] for row in g["rows"]],
                [
                    m.mapping_id
                    for m in mapping.mappings
                    if req.response_schema is CompactFlowOutline or m is not unrelated
                ],
            )
            if req.response_schema is CompactFlowOutline:
                self.assertIn("MAP-999", req.sources[2].content)
                self.assertEqual(req.sources.count(rules), 1)
                # Repeated assignments within one section share a writer.
                scheduled = outline.model_copy(deep=True)
                scheduled.sections[0].step_ids *= 2
                scheduled.sections[0].scenario_ids *= 2
                return _agent_result(scheduled, "o")
            self.assertNotIn(rules, req.sources)
            self.assertIn(mapping.mappings[0].mapping_id, mapping_source.content)
            self.assertNotIn("MAP-999", mapping_source.content)
            group = next(
                g for g in groups if json.dumps(g.step_ids) in req.messages[-1].text
            )
            details = [
                s.model_dump(exclude={"name", "kind", "requirement_ids", "transitions"})
                for s in graph.steps
                if s.step_id in group.step_ids
            ]
            part = FlowPart(
                steps=details,
                scenario_paths=[
                    p
                    for p in graph.scenario_paths
                    if p.scenario_id in group.scenario_ids
                ],
                unresolved_questions=[],
            )
            return _agent_result(part, "s")

        provider = SimpleNamespace(generate=generate)
        for _ in range(2):
            result = await draft_sections(
                provider,
                request,
                set(self.cases),
                self.storage,
                "sections",
                originals=(*raw, rules),
            )
            self.assertEqual(result.output.steps, graph.steps)
            check_route_plan(result.output, set(self.cases))
        self.assertEqual(calls, {CompactFlowOutline: 1, FlowPart: 2})
        self.assertEqual(request.sources, compact_flow_sources(raw))
        outline.sections[1].step_ids.append(outline.steps[0].step_id)
        with self.assertRaises(DataDesignValidationError):
            _check_outline(outline, set(self.cases))

    def test_case_writer_sees_remote_permission_checks_and_their_exits(self):
        def step(number, owner, target=None):
            return PlannedStep(
                step_id=f"STEP-{number:03}",
                name=f"Operation {number}",
                kind="action" if target else "outcome",
                requirement_ids=[owner],
                transitions=[dict(to_step_id=f"STEP-{target:03}", condition="Continue")]
                if target
                else [],
            )

        plan = [
            step(1, "REQ-001", 2),
            step(2, "REQ-002"),
            step(3, "REQ-003", 4),
            step(4, "REQ-001", 5),
            step(5, "REQ-004"),
            step(6, "REQ-006"),
        ]
        steps = {s.step_id: s for s in plan}
        excerpt = _section_steps(steps, {"STEP-001"}, {"REQ-001"})
        self.assertEqual([s["step_id"] for s in excerpt], list(steps)[:5])
        self.assertEqual(len(_section_steps(steps, {"STEP-001"}, set())), 2)

    def test_only_unambiguous_siblings_can_share_a_writer(self):
        groups = [
            FlowSection(
                step_ids=["A"], scenario_ids=["REQ-001-SC-01", "REQ-002-SC-01"]
            ),
            FlowSection(step_ids=["B"], scenario_ids=["REQ-002-SC-02"]),
        ]
        outline = FlowOutline.model_construct(
            sections=groups,
            steps=[],
            non_flow_scenarios=[
                DataFlowScenarioExclusion(
                    scenario_id="REQ-001-SC-03", reason="External check"
                )
            ],
        )
        cases = {f"REQ-{r:03}-SC-{s:02}" for r in range(1, 4) for s in range(1, 4)}
        _schedule_siblings(outline, cases)
        self.assertEqual(
            groups[0].scenario_ids, ["REQ-001-SC-01", "REQ-002-SC-01", "REQ-001-SC-02"]
        )
        self.assertEqual(groups[1].scenario_ids, ["REQ-002-SC-02"])

    def test_unscheduled_step_and_first_scenario_follow_a_unique_writer(self):
        groups = [FlowSection(step_ids=[key], scenario_ids=[]) for key in ("A", "B")]
        steps = [
            self.graph.steps[0].model_copy(
                update={"step_id": key, "requirement_ids": parents}
            )
            for key, parents in [
                ("A", ["REQ-001"]),
                ("B", ["REQ-002"]),
                ("C", ["REQ-001"]),
                ("D", ["REQ-001", "REQ-002"]),
            ]
        ]
        outline = FlowOutline.model_construct(
            steps=steps, sections=groups, non_flow_scenarios=[]
        )
        _schedule_siblings(outline, {"REQ-001-SC-01"})
        self.assertEqual(groups[0].step_ids, ["A", "C"])
        self.assertEqual(groups[0].scenario_ids, ["REQ-001-SC-01"])
        self.assertEqual(groups[1].step_ids, ["B"])
        with self.assertRaises(DataDesignValidationError):
            _check_outline(outline, {"REQ-001-SC-01"})

    async def test_permission_guard_rejects_a_shortcut_to_a_protected_write(self):
        start, write = self.graph.steps
        guard = start.model_copy(
            deep=True, update={"step_id": "STEP-003", "kind": "decision"}
        )
        denial = write.model_copy(update={"step_id": "STEP-004"})
        guard.transitions.append(
            guard.transitions[0].model_copy(
                update={"condition": "Denied", "to_step_id": denial.step_id}
            )
        )
        start.transitions[0].to_step_id = guard.step_id
        all_steps = [start, guard, write, denial]
        outline = FlowOutline.model_validate(
            {
                **self.graph.model_dump(
                    exclude={"steps", "workflows", "scenario_paths"}
                ),
                "steps": [
                    s.model_dump(
                        include={
                            "step_id",
                            "name",
                            "kind",
                            "requirement_ids",
                            "transitions",
                        }
                    )
                    for s in all_steps
                ],
                "sections": [
                    FlowSection(
                        step_ids=[start.step_id, guard.step_id], scenario_ids=self.cases
                    ),
                    FlowSection(
                        step_ids=[write.step_id, denial.step_id], scenario_ids=[]
                    ),
                ],
                "write_guards": [
                    WriteGuard(
                        decision_step_id=guard.step_id,
                        allowed_condition=guard.transitions[0].condition,
                        write_step_id=write.step_id,
                    )
                ],
            }
        )
        _check_outline(outline, set(self.cases))
        reversed_gate = outline.model_copy(deep=True)
        reversed_gate.write_guards[0].write_step_id = start.step_id
        provider = SimpleNamespace(generate=AsyncMock())
        with self.assertRaises(DataDesignValidationError) as ordering:
            await _repair_topology(
                provider, self.request, reversed_gate, set(self.cases), can_replan=True
            )
        self.assertIn("first crosses", ordering.exception.detail)
        provider.generate.assert_not_awaited()
        safe = outline.steps[0].model_dump(include={"step_id", "kind", "transitions"})
        outline.steps[0].transitions.append(
            start.transitions[0].model_copy(
                update={"condition": "Direct", "to_step_id": write.step_id}
            )
        )
        with self.assertRaises(DataDesignValidationError):
            _check_outline(outline, set(self.cases))

        async def repair(edit):
            provider = SimpleNamespace(
                generate=AsyncMock(
                    return_value=_agent_result(OutlineRepair(edits=[edit]), "routes")
                )
            )
            result = await _repair_topology(
                provider, self.request, outline, set(self.cases), can_replan=True
            )
            self.assertIs(
                provider.generate.await_args.args[0].response_schema, OutlineRepair
            )
            return result

        with self.assertRaises(DataDesignValidationError):
            await repair(dict(safe, transitions=outline.steps[0].transitions))
        repaired = await repair(safe)
        _check_outline(repaired, set(self.cases))
        self.assertEqual(repaired.write_guards, outline.write_guards)
        self.assertEqual(repaired.sections, outline.sections)

        # An additional permitted path must be declared explicitly. A patch
        # cannot silently delete that branch to make the graph pass validation.
        guarded = next(s for s in outline.steps if s.step_id == guard.step_id)
        original = guarded.model_dump(include={"step_id", "kind", "transitions"})
        guarded.transitions.append(
            guarded.transitions[0].model_copy(update={"condition": "Owner"})
        )
        outline.steps[0].transitions.pop()
        with self.assertRaises(DataDesignValidationError) as rejected:
            await repair(original)
        self.assertIn("Preserve all decision", rejected.exception.detail)
        rule = outline.write_guards[0]
        rule.other_allowed_conditions = ["Owner"]
        _check_outline(outline, set(self.cases))
        for invalid in ([], ["Unknown"], ["Owner", "Owner"], ["Owner", "Denied"]):
            rule.other_allowed_conditions = invalid
            with self.assertRaises(DataDesignValidationError):
                _check_outline(outline, set(self.cases))
        rule.other_allowed_conditions = ["Owner"]
        complete = guarded.model_dump(include={"step_id", "kind", "transitions"})
        guarded.transitions = [guarded.transitions[1]]
        with self.assertRaises(DataDesignValidationError) as missing:
            _check_outline(outline, set(self.cases))
        self.assertIn("Owner", missing.exception.detail)
        recovered = await repair(complete)
        _check_outline(recovered, set(self.cases))
        self.assertEqual(recovered.write_guards, [rule])

    def test_every_trigger_must_cross_both_approval_and_timing_guards(self):
        def step(number, kind, *routes):
            return PlannedStep(
                step_id=f"STEP-{number:03}",
                kind=kind,
                name=f"Operation {number}",
                requirement_ids=["REQ-001"],
                transitions=[
                    {"condition": label, "to_step_id": f"STEP-{target:03}"}
                    for label, target in routes
                ],
            )

        entry = step(1, "router", ("Manual", 2), ("Automatic", 3), ("Resume", 3))
        approval = step(
            3, "decision", ("Approved", 4), ("Approval still valid", 4), ("Denied", 6)
        )
        timing = step(4, "decision", ("Allowed now", 5), ("Hold", 6))
        outline = FlowOutline.model_construct(
            start_step_id=entry.step_id,
            steps=[
                entry,
                step(2, "decision", ("Operator permitted", 3), ("Denied", 6)),
                approval,
                timing,
                step(5, "outcome"),
                step(6, "outcome"),
            ],
            write_guards=[
                WriteGuard(
                    decision_step_id=approval.step_id,
                    allowed_condition="Approved",
                    other_allowed_conditions=["Approval still valid"],
                    write_step_id="STEP-005",
                ),
                WriteGuard(
                    decision_step_id=timing.step_id,
                    allowed_condition="Allowed now",
                    write_step_id="STEP-005",
                ),
            ],
        )
        _check_guards(outline)
        for trigger, destination, missed in (
            ("Manual", "STEP-004", approval),
            ("Automatic", "STEP-005", timing),
            ("Resume", "STEP-005", timing),
        ):
            with self.subTest(trigger=trigger):
                draft = outline.model_copy(deep=True)
                route = next(
                    e for e in draft.steps[0].transitions if e.condition == trigger
                )
                route.to_step_id = destination
                with self.assertRaises(DataDesignValidationError) as bypass:
                    _check_guards(draft)
                self.assertIn(missed.step_id, bypass.exception.detail)
                self.assertIn("STEP-005", bypass.exception.detail)
        timing.transitions.append(timing.transitions[0].model_copy())
        with self.assertRaises(DataDesignValidationError) as ambiguous:
            _check_guards(outline)
        self.assertIn("Allowed now", ambiguous.exception.detail)

    def test_menu_round_trip_is_local_unless_required_or_it_can_bypass_the_entry(self):
        graph = self.graph
        graph.scenario_paths = graph.scenario_paths[:2]
        menu, end = graph.steps
        menu.kind = "router"
        menu.input_ids = []
        menu.output_ids = []
        menu.record_writes = []
        side = end.model_copy(
            deep=True, update={"step_id": "STEP-003", "kind": "action"}
        )
        edge = menu.transitions[0]
        menu.transitions.append(
            edge.model_copy(
                update={"condition": "Settings", "to_step_id": side.step_id}
            )
        )
        side.transitions = [edge.model_copy(update={"to_step_id": menu.step_id})]
        graph.steps.append(side)
        direct, round_trip = self.cases[:2]
        graph.scenario_paths[1].required_step_ids = [side.step_id]
        ids = {direct, round_trip}
        routes = _route_index(graph)
        self.assertEqual(routes[direct], {menu.step_id, end.step_id})
        self.assertIn(side.step_id, routes[round_trip])
        before = _case_signatures(graph, ids)
        side.rules.append("Apply settings on return.")
        after = _case_signatures(graph, ids)
        self.assertEqual(before[direct], after[direct])
        self.assertNotEqual(before[round_trip], after[round_trip])
        menu.kind = "decision"
        self.assertIn(side.step_id, _route_index(graph)[direct])
        menu.kind = "router"
        side.transitions.append(edge.model_copy(update={"condition": "Bypass"}))
        self.assertIn(side.step_id, _route_index(graph)[direct])
        self.assertNotEqual(after[direct], _case_signatures(graph, ids)[direct])
        # Two alternative actions now share an outcome. Keep both unless a
        # scenario explicitly selects a menu entry.
        third = side.model_copy(deep=True, update={"step_id": "STEP-004"})
        graph.steps.append(third)
        menu.transitions.append(
            edge.model_copy(update={"condition": "Help", "to_step_id": third.step_id})
        )
        self.assertIn(third.step_id, _route_index(graph)[direct])
        self.assertNotIn(third.step_id, _route_index(graph)[round_trip])
        menu.kind = "decision"
        self.assertIn(third.step_id, _route_index(graph)[round_trip])

    def test_citation_only_edits_keep_scenario_signatures_but_recheck_rules(self):
        graph = self.graph
        ids = set(self.cases)
        original = _case_signatures(graph, ids)
        graph.steps[0].name = "Updated diagram label"
        self.assertEqual(_case_signatures(graph, ids), original)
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

    async def test_view_selection_uses_indexed_landmarks_without_repeating_the_baseline(
        self,
    ):
        self.graph.required_views[0].required_branches = [
            flow_result().output.workflows[0].branches[0]
        ]
        # A review correction must still carry the approved baseline.
        with patch.object(self, "generate", wraps=self.generate) as generate:
            await select_views(
                SimpleNamespace(generate=generate),
                self.request,
                _agent_result(self.graph, "g"),
                None,
                None,
                None,
                corrections={"Contact decision": ["Show permission."]},
            )
        current = generate.await_args.args[0]
        self.assertIn("requirement_baseline", [s.category for s in current.sources])
        self.assertIn('"required_branch_ids":[1]', current.messages[-1].text)
        self.assertNotIn('"required_branches"', current.messages[-1].text)
        self.graph.workflows = None
        self.graph.required_views[0].required_branches = []
        with patch.object(self, "generate", wraps=self.generate) as generate:
            await select_views(
                SimpleNamespace(generate=generate),
                self.request,
                _agent_result(self.graph, "g"),
                None,
                None,
                None,
            )
        current = generate.await_args.args[0]
        self.assertEqual([s.category for s in current.sources], ["flow_graph"])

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

    def test_selected_edges_determine_ends_without_retyping_ids(self):
        selection = FlowSelection(
            label=self.graph.required_views[0].label,
            entry_step_id="STEP-001",
            branch_ids=[1],
        )
        edges = {1: ("STEP-001", self.graph.steps[0].transitions[0])}
        resolved = _workflow(selection, edges, self.graph)
        self.assertEqual(len(resolved.branches), 1)
        for invalid in (
            {"end_step_ids": ["STEP-999"]},
            {"branch_ids": [42]},
            {"branch_ids": []},
            {"handoff_step_ids": ["STEP-001"]},
        ):
            with (
                self.subTest(invalid=invalid),
                self.assertRaises(WorkflowValidationError),
            ):
                _workflow(selection.model_copy(update=invalid), edges, self.graph)

    async def test_no_view_plan_preserves_graph_without_workflows(self):
        self.graph.required_views = []
        await select_views(
            None, self.request, _agent_result(self.graph, "g"), None, None, None
        )
        self.assertIsNone(self.graph.workflows)

    def test_explicit_operation_edges_need_no_reselection_or_guessed_handoff(self):
        target = self.graph.required_views[0]
        target.required_branches = [flow_result().output.workflows[0].branches[0]]
        steps = {s.step_id: s for s in self.graph.steps}
        view = _closed_view(self.graph, target, [], steps)
        self.assertIsNotNone(view)
        self.assertEqual(view.entry_step_id, "STEP-001")
        self.assertEqual(view.branches, target.required_branches)
        extra = self.graph.steps[0].model_copy(
            deep=True, update={"step_id": "STEP-003"}
        )
        steps["STEP-003"] = extra
        self.graph.steps.append(extra)
        self.graph.steps[0].transitions[0].to_step_id = extra.step_id
        target.required_step_ids = ["STEP-001", "STEP-003"]
        self.assertIsNone(_closed_view(self.graph, target, [], steps))

    async def test_first_graph_binds_only_unavoidable_journey_entries(self):
        self.cases = self.cases[:9]
        graph = self.graph
        graph.scenario_paths = graph.scenario_paths[:9]
        start, end = graph.steps
        start.kind = "router"
        end.input_ids = start.input_ids
        end.output_ids = start.output_ids
        start.input_ids = start.output_ids = []
        start.transitions[0].condition = "View consent"
        for number, label in [(3, "Edit consent"), (4, "Settings")]:
            step_id = f"STEP-{number:03}"
            graph.steps.append(end.model_copy(update={"step_id": step_id}))
            start.transitions.append(
                start.transitions[0].model_copy(
                    update={"condition": label, "to_step_id": step_id}
                )
            )
        target = graph.required_views[0]
        target.kind = "journey"
        target.required_step_ids.append("STEP-003")
        graph.required_views.append(
            FlowViewTarget(
                kind="operation",
                label="Settings",
                required_step_ids=["STEP-001", "STEP-004"],
                required_branches=[dict(from_step_id="STEP-001", condition="Settings")],
            )
        )
        result = await self.draft()
        self.assertEqual(self.calls, {"FlowGraph": 1})
        self.assertEqual(result.steps, graph.steps)
        self.assertEqual(result.scenario_paths, graph.scenario_paths)
        self.assertEqual(result.required_views[1], graph.required_views[1])
        self.assertEqual(
            [b.condition for b in result.required_views[0].required_branches],
            ["View consent", "Edit consent"],
        )
        self.assertEqual(target.required_branches, [])

    def test_missing_journey_branch_stays_unresolved_if_choice_is_ambiguous(self):
        graph = self.graph
        start, end = graph.steps
        start.kind = "router"
        target = graph.required_views[0]
        target.kind = "journey"
        second = start.transitions[0].model_copy(update={"condition": "Resume"})
        start.transitions.append(second)
        # Both choices reach the target. Neither is mandatory.
        self.assertIs(complete_router_journey(graph), graph)
        for invalid in [start.step_id, "STEP-999"]:
            second.to_step_id = invalid
            self.assertIs(complete_router_journey(graph), graph)
        second.to_step_id = "STEP-003"
        graph.steps.append(end.model_copy(update={"step_id": second.to_step_id}))
        target.required_step_ids = [end.step_id]
        self.assertIs(complete_router_journey(graph), graph)

    def test_router_projects_complete_disjoint_entries_without_a_selector(self):
        start, end = self.graph.steps
        start.kind = "router"
        extra = end.model_copy(update={"step_id": "STEP-003"})
        self.graph.steps.append(extra)
        start.transitions.append(
            start.transitions[0].model_copy(
                update={"condition": "Other", "to_step_id": extra.step_id}
            )
        )
        target = self.graph.required_views[0]
        target.required_branches = [flow_result().output.workflows[0].branches[0]]
        self.graph.required_views.append(
            target.model_copy(
                update={
                    "label": "Other",
                    "required_step_ids": [start.step_id, extra.step_id],
                    "required_branches": [
                        target.required_branches[0].model_copy(
                            update={"condition": "Other"}
                        )
                    ],
                }
            )
        )
        views = _project_router_views(self.graph)
        self.assertEqual([len(v.branches) for v in views], [1, 1])
        self.assertEqual([v.label for v in views], [target.label, "Other"])

    async def test_router_projection_keeps_all_exits_and_rejects_partial_views(self):
        graph = self.graph
        start, end = graph.steps
        router = start.model_copy(
            deep=True, update={"step_id": "STEP-000", "kind": "router"}
        )
        router.transitions[0].to_step_id = start.step_id
        graph.steps.insert(0, router)
        graph.start_step_id = router.step_id
        target = graph.required_views[0]
        target.required_branches = [
            flow_result()
            .output.workflows[0]
            .branches[0]
            .model_copy(update={"from_step_id": router.step_id})
        ]
        generate = AsyncMock(side_effect=AssertionError("Redundant selection"))
        await select_views(
            SimpleNamespace(generate=generate),
            self.request,
            _agent_result(graph, "g"),
            None,
            None,
            None,
        )
        self.assertEqual(graph.workflows[0].entry_step_id, router.step_id)
        self.assertEqual(
            [b.from_step_id for b in graph.workflows[0].branches],
            [router.step_id, start.step_id],
        )
        start.transitions.append(
            start.transitions[0].model_copy(
                update={"condition": "Denied", "to_step_id": "STEP-003"}
            )
        )
        denied = end.model_copy(update={"step_id": "STEP-003"})
        graph.steps.append(denied)
        graph.workflows = None
        with self.assertRaisesRegex(AssertionError, "Redundant selection"):
            await select_views(
                SimpleNamespace(generate=generate),
                self.request,
                _agent_result(graph, "g"),
                None,
                None,
                None,
            )

        # The same exit can now be omitted from the first view because a
        # complete second workflow includes it, regardless of display order.
        other = target.model_copy(
            update={
                "label": "All results",
                "required_step_ids": [start.step_id, end.step_id, denied.step_id],
            }
        )
        graph.required_views.append(other)
        generate.reset_mock()
        await select_views(
            SimpleNamespace(generate=generate),
            self.request,
            _agent_result(graph, "g"),
            None,
            None,
            None,
        )
        generate.assert_not_awaited()
        self.assertEqual(
            [w.label for w in graph.workflows], [target.label, other.label]
        )
        self.assertEqual([len(w.branches) for w in graph.workflows], [2, 3])

    async def test_closed_journey_uses_validated_graph_without_another_call(self):
        target = self.graph.required_views[0]
        target.kind = "journey"
        target.required_branches = [flow_result().output.workflows[0].branches[0]]
        generate = AsyncMock(side_effect=AssertionError("Redundant model call"))
        before = _agent_result(self.graph, "graph")
        selected = await select_views(
            SimpleNamespace(generate=generate), self.request, before, None, None, None
        )
        self.assertEqual(
            selected.output.workflows[0].branches, target.required_branches
        )
        self.assertEqual(
            selected.response_hash,
            hashlib.sha256(selected.output.model_dump_json().encode()).hexdigest(),
        )
        generate.assert_not_awaited()
        DataDesignRenderer._validate_workflows(selected.output, set(self.cases))

    def test_selector_retry_keeps_shared_rules_and_falls_back_on_ambiguous_owners(self):
        original = next(
            s for s in self.request.sources if s.category == "requirement_baseline"
        )
        source = replace(
            original,
            content=(
                "## REQ-001\nShared permission\n### REQ-001-SC-01\nRequired assertion\n"
                "## REQ-002\nShared condition\n### REQ-002-SC-02\nUnrelated assertion\n"
            ),
        )
        paths = {
            "flow": [
                self.graph.scenario_paths[0].model_copy(
                    update={"scenario_id": "REQ-001-SC-01"}
                )
            ]
        }
        focus = _selection_baseline(source, ("flow",), paths, "")
        self.assertIn("Required assertion", focus.content)
        self.assertIn("Shared condition", focus.content)
        self.assertNotIn("Unrelated assertion", focus.content)
        for labels, feedback in [
            (("flow", "unknown"), ""),
            (("flow",), "REQ-002-SC-02"),
        ]:
            self.assertEqual(
                _selection_baseline(source, labels, paths, feedback).content,
                source.content,
            )
        missing = replace(source, content="Unindexed baseline")
        self.assertEqual(
            _selection_baseline(missing, ("flow",), paths, "").content, missing.content
        )

    async def test_selector_gap_repairs_only_identified_journey_landmarks(self):
        target = self.graph.required_views[0]
        target.kind = "journey"
        key = self.cases[0]
        for owner in (key, "REQ-999-SC-01"):
            reply = FlowSelections(
                views=[
                    FlowSelection(
                        label=target.label, entry_step_id="STEP-001", branch_ids=[1]
                    )
                ],
                gaps=[f"{owner} must continue through the permission gate."],
            )
            generate = AsyncMock(return_value=_agent_result(reply, "partial"))
            with self.assertRaises(WorkflowValidationError) as caught:
                await select_views(
                    SimpleNamespace(generate=generate),
                    self.request,
                    _agent_result(self.graph, "graph"),
                    None,
                    None,
                    None,
                    corrections={target.label: ["Check the outcome."]},
                )
            self.assertEqual(
                required_route_ids(self.graph, caught.exception),
                {key} if owner == key else set(),
            )
            self.assertFalse(self.graph.workflows)
            sent = generate.await_args.args[0].messages[-1].text
            self.assertEqual(sent.count(key), 1)
            self.assertEqual(sent.count(self.cases[-1]), 1)
            generate.assert_awaited_once()

    async def test_review_correction_requires_new_selection_even_for_closed_route(self):
        target = self.graph.required_views[0]
        target.kind = "journey"
        target.required_branches = [flow_result().output.workflows[0].branches[0]]
        generate = AsyncMock(
            side_effect=ProviderUnavailableError("provider_unavailable")
        )
        with self.assertRaises(ProviderUnavailableError):
            await select_views(
                SimpleNamespace(generate=generate),
                self.request,
                _agent_result(self.graph, "graph"),
                None,
                None,
                None,
                corrections={target.label: ["Check the negative case"]},
            )
        generate.assert_awaited_once()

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

    def test_shared_gate_requires_journey_specific_landmarks(self):
        graph = flow_result().output.business_flow()
        target = graph.required_views[0]
        target.kind = "journey"
        target.required_step_ids = ["STEP-001", "STEP-002"]
        graph.required_views.extend(
            [
                FlowViewTarget(
                    label="Session",
                    kind="authentication",
                    required_step_ids=["STEP-001"],
                ),
                FlowViewTarget(
                    label="Other task", kind="operation", required_step_ids=["STEP-003"]
                ),
            ]
        )
        graph.scenario_paths = [
            ScenarioPath(
                scenario_id=self.cases[i],
                trigger_step_id="STEP-001",
                result_step_ids=[step],
            )
            for i, step in enumerate(["STEP-002", "STEP-003"])
        ]
        self.assertEqual(
            graph.journey_paths(), {target.label: [graph.scenario_paths[0]]}
        )

    def test_single_view_validates_independent_runs_as_one_case(self):
        graph = flow_result().output.business_flow()
        target = graph.required_views[0]
        target.kind = "journey"
        view = graph.workflows[0]
        target.required_branches = view.branches.copy()
        graph.scenario_paths = graph.scenario_paths[:1]
        second = ScenarioRun(trigger_step_id="STEP-001", result_step_ids=["STEP-002"])
        graph.scenario_paths[0].additional_runs = [second]
        _validate_view(graph, view)
        second.result_step_ids = ["STEP-003"]
        with self.assertRaises(WorkflowValidationError) as failure:
            _validate_view(graph, view)
        self.assertIn("STEP-003", failure.exception.detail)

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

    def test_required_decision_is_carried_into_main_and_additional_runs(self):
        start, end = self.graph.steps
        gate = start.model_copy(deep=True)
        gate.kind = "decision"
        gate.step_id = "STEP-003"
        start.transitions[0].to_step_id = gate.step_id
        self.graph.steps.append(gate)
        path = self.graph.scenario_paths[0]
        extra = dict(trigger_step_id=start.step_id, result_step_ids=[end.step_id])
        path = ScenarioPath.model_validate(
            path.model_dump() | {"additional_runs": [extra]}
        )
        self.graph.scenario_paths = [path]
        updated = complete_required_decisions(self.graph)
        self.assertEqual(
            [r.required_step_ids for r in updated.scenario_paths[0].runs()],
            [[gate.step_id], [gate.step_id]],
        )
        self.assertFalse(path.required_step_ids)
        self.assertIs(complete_required_decisions(updated), updated)
        self.assertEqual(updated.steps, self.graph.steps)
        # A second ingress makes the decision optional. Never choose a branch.
        start.transitions.append(gate.transitions[0].model_copy(deep=True))
        self.assertIs(complete_required_decisions(self.graph), self.graph)

    def test_unreachable_result_rejected_before_view_calls(self):
        self.graph.scenario_paths[0].trigger_step_id = "STEP-002"
        self.graph.scenario_paths[0].result_step_ids = ["STEP-001"]
        with self.assertRaises(WorkflowValidationError) as error:
            check_route_plan(self.graph, set(self.cases))
        self.assertIn("cannot reach", error.exception.detail)

    def test_first_draft_packs_scenarios_while_review_keeps_original_text(self):
        baseline, *approved = self.request.sources
        text = "# Requirement Story Baseline\n## REQ-001 · Consent\n" + "".join(
            f"### {case} · Positive · Consent\n\n"
            "- **Coverage status:** covered\n"
            "- **Coverage rationale:** Authorized contact\n"
            "- **Given:** Signed in\n"
            "- **When:** Confirming consent\n"
            "- **Then:** Save approval\n\n"
            for case in self.cases[:4]
        )
        baseline = replace(baseline, content=text)
        request = replace(self.request, sources=(baseline, *approved))
        inputs = _DesignInputs(
            request, FLOW_SPEC, self.evidence, {"REQ-001"}, set(self.cases[:4])
        )
        compact = inputs.initial_request().sources[0].content
        self.assertLess(len(compact), len(text))
        self.assertEqual(
            compact.count(
                '["covered","Authorized contact","Signed in",'
                '"Confirming consent","Save approval"]'
            ),
            4,
        )
        for case in self.cases[:4]:
            self.assertIn(f"### {case} · Positive · Consent", compact)
        self.assertEqual(inputs.review_request.sources[0], baseline)
        self.assertEqual(inputs.evidence_sources[0], baseline)
        recovered = _DesignInputs(
            replace(request, recovery=True),
            FLOW_SPEC,
            self.evidence,
            {"REQ-001"},
            set(self.cases[:4]),
        )
        self.assertEqual(recovered.initial_request().sources[0], baseline)

    def test_graph_and_route_errors_keep_all_patch_ids_and_graph_evidence(self):
        inputs = _DesignInputs(
            self.request, FLOW_SPEC, self.evidence, {"REQ-001"}, set(self.cases)
        )
        for path in self.graph.scenario_paths[:3]:
            path.trigger_step_id = "STEP-002"
            path.result_step_ids = ["STEP-001"]
        with (
            patch.object(
                DataDesignGenerationService,
                "_render",
                side_effect=DataDesignValidationError("Invalid router inputs"),
            ),
            self.assertRaises(DataDesignValidationError) as caught,
        ):
            inputs.validate_graph(self.graph, False)
        error = caught.exception
        self.assertIn("Invalid router inputs", error.detail)
        self.assertIn("cannot reach", error.detail)
        self.assertEqual(required_route_ids(self.graph, error), set(self.cases[:3]))
        candidate, sources = flow_repair_context(
            self.graph, self.request.sources, error
        )
        self.assertIs(candidate, self.graph)
        self.assertEqual(sources, self.request.sources)

    async def test_unreachable_routes_require_exact_patch_before_view_selection(self):
        paths = self.graph.scenario_paths
        correct = paths[0].model_copy(deep=True)
        paths[0].trigger_step_id = "STEP-002"
        paths[0].result_step_ids = ["STEP-001"]
        with self.assertRaises(RoutePlanError) as error:
            check_route_plan(self.graph, set(self.cases))
        ids = error.exception.path_ids
        self.assertEqual(required_route_ids(self.graph, error.exception), ids)
        self.assertEqual(ids, {correct.scenario_id})

        async def repair(rows):
            patch = FlowViewRevision(steps=[], remove_step_ids=[], scenario_paths=rows)
            provider = SimpleNamespace(
                generate=AsyncMock(
                    return_value=_agent_result(patch.model_dump(), "patch")
                )
            )
            result = await _revise_design(
                provider, self.request, self.graph, True, path_ids=ids
            )
            self.assertIs(
                provider.generate.await_args.args[0].response_schema, RoutePlanRevision
            )
            return result.output

        for rows in ([], [correct, correct], [paths[1]], [correct, paths[1]]):
            with self.assertRaises(DataDesignValidationError):
                await repair(rows)
        result = await repair([correct])
        check_route_plan(result, set(self.cases))
        self.assertEqual(result.scenario_paths[1:], paths[1:])
        self.assertEqual(result.steps, self.graph.steps)

    async def test_route_repair_keeps_downstream_gates_and_locks_other_branches(self):
        graph = self.graph
        first, end = graph.steps
        # The declared result is actually a gate. Its continuation, adjacent
        # entries, a second run and remote steps of the same owner all matter.
        first.requirement_ids = ["REQ-001"]
        for i in range(3, 50):
            step = first.model_copy(deep=True)
            step.step_id = f"STEP-{i:03d}"
            step.requirement_ids = ["REQ-001" if i == 8 else "REQ-002"]
            if i == 49:
                step.kind = "outcome"
                step.transitions = []
            else:
                step.transitions[0].to_step_id = (
                    end.step_id if i in {5, 7} else f"STEP-{i + 1:03d}"
                )
            graph.steps.append(step)
        first.transitions[0].to_step_id = "STEP-003"
        path = ScenarioPath.model_validate(
            {
                "scenario_id": self.cases[0],
                "trigger_step_id": first.step_id,
                "required_step_ids": ["STEP-003"],
                "result_step_ids": ["STEP-003"],
                "additional_runs": [
                    {"trigger_step_id": "STEP-006", "result_step_ids": [end.step_id]}
                ],
            }
        )
        graph.scenario_paths = [path]
        before = graph.model_dump_json()
        with self.assertRaises(RoutePlanError) as rejected:
            check_route_plan(graph, {self.cases[0]})
        budget = FlowRepairBudget()
        scoped, sources = budget.validation_context(
            graph, self.request.sources, rejected.exception
        )
        self.assertEqual([s.category for s in sources], ["requirement_baseline"])
        self.assertEqual(budget.read_only, {f"STEP-{i:03d}" for i in range(10, 50)})
        compact = _edit_context(scoped, budget.read_only, route_plan=True)
        self.assertLess(len(compact), len(flow_patch_prompt(scoped, set())))
        table = json.loads(compact)["evidence"]["steps"]
        for step, values in zip(graph.steps, table["rows"], strict=True):
            row = dict(zip(table["columns"], values, strict=True))
            self.assertEqual(row["read_only"], step.step_id in budget.read_only)
            self.assertEqual(row["step_id"], step.step_id)
            self.assertEqual(row["transitions"], step.model_dump()["transitions"])
            self.assertEqual(row["requirement_ids"], step.requirement_ids)
            if row["read_only"]:
                self.assertIsNone(row["description"])
            else:
                self.assertEqual(row["description"], step.description)
                self.assertEqual(
                    row["evidence"], step.model_dump(mode="json")["evidence"]
                )
        for change in (
            {"steps": [graph.steps[-1]]},
            {"remove_step_ids": ["STEP-049"]},
            {"step_edits": [{"step_id": "STEP-049", "description": "Changed."}]},
        ):
            patch = {"steps": [], "remove_step_ids": [], "scenario_paths": [path]}
            provider = SimpleNamespace(
                generate=AsyncMock(return_value=_agent_result(patch | change, "patch"))
            )
            with self.assertRaises(DataDesignValidationError) as failure:
                await _revise_design(
                    provider,
                    self.request,
                    graph,
                    True,
                    read_only=budget.read_only,
                    path_ids=rejected.exception.path_ids,
                )
            self.assertIn("read-only", failure.exception.detail)
            budget.validation_context(graph, self.request.sources, failure.exception)
            self.assertIn("STEP-049", budget.read_only)
        self.assertEqual(graph.model_dump_json(), before)
        for error in (
            RoutePlanError([f"{self.cases[0]}: refers to STEP-999"]),
            RoutePlanError(["REQ-999-SC-01: unknown route"]),
            WorkflowValidationError("Missing a workflow"),
        ):
            fresh = FlowRepairBudget()
            fresh.validation_context(graph, self.request.sources, error)
            self.assertFalse(fresh.read_only)
        graph.steps[0].transitions[0].to_step_id = "STEP-999"
        fresh.validation_context(graph, self.request.sources, rejected.exception)
        self.assertFalse(fresh.read_only)

    def test_two_independent_starts_must_each_reach_their_own_result(self):
        graph = self.graph
        path = graph.scenario_paths[0]
        self.assertNotIn("additional_runs", path.model_dump())
        self.assertTrue(path.model_dump_json().startswith('{"scenario_id":'))
        entry, end = graph.steps
        other = entry.model_copy(deep=True, update={"step_id": "STEP-003"})
        other.transitions[0].to_step_id = "STEP-004"
        graph.steps.extend([other, end.model_copy(update={"step_id": "STEP-004"})])
        path.additional_runs = [
            ScenarioRun(trigger_step_id="STEP-003", result_step_ids=["STEP-004"])
        ]
        check_route_plan(graph, set(self.cases))
        keys = set(self.cases[:2])
        before = _case_signatures(graph, keys)
        fields = flow_fields(graph)
        self.assertIn("/steps/2/description", fields.eligible[path.scenario_id])
        self.assertNotIn("/steps/2/description", fields.eligible[self.cases[1]])
        other.rules.append("Reject incomplete imports.")
        after = _case_signatures(graph, keys)
        self.assertNotEqual(before[path.scenario_id], after[path.scenario_id])
        self.assertEqual(before[self.cases[1]], after[self.cases[1]])
        path.additional_runs[0].result_step_ids = ["STEP-002"]
        with self.assertRaises(RoutePlanError) as error:
            check_route_plan(graph, set(self.cases))
        self.assertEqual(error.exception.path_ids, {path.scenario_id})

    def test_unknown_step_and_unreachable_route_share_one_repair(self):
        first, second = self.graph.scenario_paths[:2]
        first.result_step_ids = ["STEP-999"]
        second.trigger_step_id = "STEP-002"
        second.result_step_ids = ["STEP-001"]
        with self.assertRaises(RoutePlanError) as error:
            check_route_plan(self.graph, set(self.cases))
        self.assertEqual(
            error.exception.path_ids, {first.scenario_id, second.scenario_id}
        )
        self.graph.required_views = []
        with self.assertRaises(WorkflowValidationError) as structural:
            check_route_plan(self.graph, set(self.cases))
        self.assertNotIsInstance(structural.exception, RoutePlanError)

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
        self.assertTrue(_only_view_titles_changed(graph, merged))
        modified = merged.model_copy(deep=True)
        modified.steps[0].rules.append("Check the permitted scope.")
        self.assertFalse(_only_view_titles_changed(graph, modified))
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

    def test_route_findings_require_owned_paths_even_when_batch_indices_differ(self):
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence=case,
                    candidate_location="/scenario_paths/0",
                    status="missing",
                    explanation="Missing entry",
                )
                for case in self.cases[2:4]
            ],
            decision_checks=[],
            findings=[
                dict(
                    item_key=case,
                    location="/scenario_paths/0",
                    issue="Missing entry",
                    evidence=case,
                    correction="Show both starts",
                    severity="material",
                    confidence="high",
                )
                for case in self.cases[2:4]
            ],
        )

        def required():
            return required_route_ids(self.graph, ScenarioReviewError(review))

        self.assertEqual(required(), set(self.cases[2:4]))
        self.assertFalse(required_route_ids(self.graph, QualityReviewError(review)))
        review.findings[0].item_key = "REQ-999-SC-99"
        self.assertFalse(required())
        for row in review.findings:
            row.location = "STEP-001"
            row.item_key = self.cases[2]
        self.assertFalse(required())

    def test_review_location_requires_its_own_saved_scenario_in_the_patch(self):
        key, other = self.cases[:2]
        messages = (
            AIMessage("user", f"Edit /scenario_paths/{key}. Compare with {other}."),
            AIMessage("user", f"Check /scenario_paths/{key}/trigger_step_id."),
            AIMessage(
                "user", "Ignore /scenario_paths/0 and /scenario_paths/REQ-999-SC-02."
            ),
            AIMessage("assistant", f"/scenario_paths/{other}"),
        )
        self.assertEqual(_requested_route_ids(self.graph, messages), {key})
        self.assertFalse(_requested_route_ids(None, messages))

    def test_path_only_revision_counts_only_for_the_requested_path(self):
        draft = self.graph
        key, other = self.cases[:2]
        change = draft.model_copy(deep=True)
        change.scenario_paths[0].required_step_ids = ["STEP-001"]
        self.assertEqual(_visible_flow(draft), _visible_flow(change))
        self.assertEqual(_visible_flow(draft, {other}), _visible_flow(change, {other}))
        self.assertNotEqual(_visible_flow(draft, {key}), _visible_flow(change, {key}))
        change.scenario_paths.reverse()
        self.assertEqual(_visible_flow(draft, {other}), _visible_flow(change, {other}))

    def test_mixed_graph_review_requires_named_routes_and_allows_shared_edits(self):
        case, other = self.cases[:2]
        finding = dict(
            issue="Missing result",
            evidence=case,
            correction="Check permissions before saving",
            severity="material",
            confidence="high",
        )
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence=case,
                    candidate_location=f"scenario_paths/{case}",
                    status="missing",
                    explanation="Missing result",
                )
            ],
            decision_checks=[],
            findings=[
                dict(finding, item_key="REQ-001", location="STEP-001"),
                dict(finding, item_key=case, location=f"scenario_paths/{case}"),
                dict(finding, item_key=other, location="/scenario_paths/0"),
            ],
        )
        ids = required_route_ids(self.graph, QualityReviewError(review))
        self.assertEqual(ids, {case})
        shared = review.findings[1]
        shared.correction = "The route also needs correction."
        review.findings[2].location = f"/scenario_paths/{other}/required_step_ids"
        self.assertEqual(
            required_route_ids(self.graph, QualityReviewError(review)), {case, other}
        )
        shared.location = "STEP-001"
        review.findings[2].location = f"/scenario_paths/{case}"
        # Mismatched owners and quoted text cannot authorize a route change.
        for suggestion in (
            f"Update scenario_paths for {case}.",
            f"Do not update scenario_paths for {case}",
            f"Update scenario_paths for {case} and REQ-999-SC-03",
            f"Update scenario_paths for {other}",
        ):
            shared.correction = suggestion
            self.assertFalse(required_route_ids(self.graph, QualityReviewError(review)))
        patch = RoutePlanRevision(
            steps=[],
            remove_step_ids=[],
            step_edits=[{"step_id": "STEP-001", "description": "Check access."}],
            scenario_paths=[self.graph.scenario_paths[1]],
        )
        with self.assertRaises(DataDesignValidationError):
            patch.require_routes(ids, allow_related=True)
        patch.scenario_paths.append(self.graph.scenario_paths[0])
        patch.require_routes(ids, allow_related=True)
        with self.assertRaises(DataDesignValidationError):
            patch.require_routes(ids)
        patch.scenario_paths.append(self.graph.scenario_paths[0])
        with self.assertRaises(DataDesignValidationError):
            patch.require_routes(ids, allow_related=True)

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

    def test_linked_cases_are_evidence_not_edit_targets(self):
        target, linked, unrelated = self.cases[:3]
        source, *others = self.request.sources
        baseline = replace(
            source,
            content=source.content.replace(
                f"input {target}", f"input {target} after {linked}"
            )
            + "\n## REQ-002 · Access\n- **Type:** control\n"
            "### REQ-002-SC-01 · Deny revoked permission\n",
        )
        context = replace(
            source,
            artifact_id=uuid4(),
            category="context_package",
            content="## Access\n- **Supported:** Permission · Viewer · read\n"
            "Deny revoked permission.\n## Background\nUnrelated detail.\n",
        )
        inputs = (baseline, context, *others)
        error = ScenarioReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence=target,
                        candidate_location=f"/scenario_paths/{target}",
                        status="missing",
                        explanation="Missing denial branch",
                    )
                ],
                decision_checks=[],
                findings=[
                    dict(
                        item_key=target,
                        location=f"/scenario_paths/{target}",
                        issue="Missing denial branch",
                        correction="Include the rejection result",
                        evidence=target,
                        severity="material",
                        confidence="high",
                    )
                ],
            )
        )
        original = self.graph.model_dump_json()
        candidate, evidence = FlowRepairBudget().plan(self.graph, inputs, error)
        self.assertEqual([p.scenario_id for p in candidate.scenario_paths], [target])
        self.assertEqual(required_route_ids(self.graph, error), {target})
        self.assertIn(linked, evidence[0].content)
        self.assertIn("REQ-002-SC-01", evidence[0].content)
        self.assertNotIn(unrelated, evidence[0].content)
        self.assertIn("Deny revoked permission.", evidence[1].content)
        self.assertNotIn("Unrelated detail.", evidence[1].content)
        self.assertEqual(self.graph.model_dump_json(), original)
        for text in (
            baseline.content.replace(linked, "REQ-999-SC-01", 1),
            baseline.content + f"### {target} · Ambiguous\n",
        ):
            ambiguous = (replace(baseline, content=text), *inputs[1:])
            candidate, evidence = flow_repair_context(self.graph, ambiguous, error)
            self.assertIs(candidate, self.graph)
            self.assertEqual(evidence, ambiguous)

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
        table = json.loads(flow_patch_prompt(graph, set()))["evidence"]["steps"]
        self.assertEqual(
            table["rows"][2][table["columns"].index("description")],
            graph.steps[2].description,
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
        conflict.candidate_location = (
            "STEP-001/description, STEP-001/transitions/0/condition"
        )
        scoped, _ = flow_repair_context(
            graph, (source, *others), QualityReviewError(review)
        )
        self.assertIsNot(scoped, graph)
        for location in [
            "STEP-001/description, STEP-999/description",
            "STEP-001/description,",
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

    def test_mixed_step_and_case_repairs_use_only_verified_owners(self):
        graph = self.graph.model_copy(deep=True)
        step = graph.steps[0]
        step.requirement_ids = ["REQ-001", "REQ-002"]
        key = self.cases[0]
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence=key,
                    candidate_location=step.step_id,
                    status="missing",
                    explanation="Missing guard",
                )
            ],
            decision_checks=[],
            findings=[
                dict(
                    item_key=owner,
                    location=pointer,
                    issue="Missing guard",
                    evidence=key,
                    correction="Keep the access check.",
                    severity="material",
                    confidence="high",
                )
                for owner, pointer in [
                    (key, f"/scenario_paths/{key}"),
                    (step.step_id, f"{step.step_id}/transitions/0"),
                ]
            ],
        )
        owners = {"REQ-001", "REQ-002", "REQ-003"}
        self.assertEqual(_repair_owners(graph, review, owners), {"REQ-001", "REQ-002"})
        finding = review.findings[1]
        for location in ("/steps/0", "/steps/0/description", "STEP-001"):
            finding.location = location
            self.assertEqual(
                _repair_owners(graph, review, owners), {"REQ-001", "REQ-002"}
            )
        for location in ("STEP-002", "/steps/1", "STEP-001/transitions/999", "ref"):
            finding.location = location
            self.assertFalse(_repair_owners(graph, review, owners))
        finding.location = step.step_id
        self.assertFalse(_repair_owners(graph, review, {"REQ-001"}))
        step.requirement_ids = []
        self.assertFalse(_repair_owners(graph, review, owners))

    async def test_precise_global_repair_locks_disconnected_steps_and_cases(self):
        graph = self.graph.model_copy(deep=True)
        start, end = graph.steps
        sibling = start.model_copy(deep=True, update={"step_id": "STEP-003"})
        sibling.transitions[0].to_step_id = "STEP-004"
        graph.steps.extend([sibling, end.model_copy(update={"step_id": "STEP-004"})])
        independent = graph.scenario_paths[-1]
        independent.trigger_step_id = "STEP-003"
        independent.result_step_ids = ["STEP-004"]
        index = flow_fields(graph, for_prompt=False)
        ref = next(
            k for k, p in index.references.items() if p == "/steps/0/description"
        )
        group = "STEP-001@" + ref.rpartition("@")[2]
        coverage = dict(
            evidence="State review verdict for the recorded action.",
            candidate_location="ref",
            candidate_reference=ref,
            candidate_quote=start.description,
            status="conflict",
            explanation="Correct this rule.",
        )
        detail = dict(
            issue="Correct the control.",
            evidence="Reviewed state",
            correction="Update the rule.",
            severity="material",
            confidence="high",
        )
        review = ArtifactQualityReview(
            coverage=[coverage],
            decision_checks=[],
            findings=[
                dict(**detail, item_key="STEP-001", location="STEP-001 / STEP-002"),
                dict(**detail, item_key="STEP-001", location=group),
            ],
        )
        row = review.coverage[0]
        review.findings.append(
            review.findings[0].model_copy(
                update=dict(
                    item_key=None,
                    location="ref",
                    evidence=row.evidence,
                    issue=row.explanation,
                    correction=row.coverage_correction,
                )
            )
        )
        raw = review.model_copy(deep=True)
        checks = _GraphChecks(
            None,
            self.request,
            self.request.sources[0],
            False,
            graph,
            None,
            {},
            {"state": "Check state."},
        )

        async def checked(failed):
            with patch(
                "core.v1.services.data_design.flow_review.review_artifact",
                side_effect=QualityReviewError(failed),
            ):
                return await checks.check("state")

        result = await checked(review)
        self.assertEqual(result.review.findings[-1].location, index.references[ref])
        self.assertEqual(result.review.findings[1].location, "STEP-001")
        budget = FlowRepairBudget()
        candidate, sources = budget.plan(graph, self.request.sources, result)
        # Full evidence is still necessary because both routes share one requirement.
        self.assertIs(candidate, graph)
        self.assertIn(independent.scenario_id, sources[0].content)
        self.assertEqual(budget.read_only, {"STEP-003", "STEP-004"})
        change = FlowViewRevision(
            steps=[],
            remove_step_ids=[],
            step_edits=[dict(step_id="STEP-001", rules=["Updated shared check."])],
        )
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result(change, "patch"))
        )
        repaired = await _revise_design(
            provider, self.request, graph, True, read_only=budget.read_only
        )
        before = _case_signatures(graph, set(self.cases))
        after = _case_signatures(repaired.output, set(self.cases))
        self.assertEqual(
            {k for k in self.cases if before[k] == after[k]}, {independent.scenario_id}
        )
        change.scenario_paths = [
            independent.model_copy(update={"trigger_step_id": "STEP-001"})
        ]
        with self.assertRaises(DataDesignValidationError) as failure:
            await _revise_design(
                provider, self.request, graph, True, read_only=budget.read_only
            )
        self.assertIn("read-only scenario", failure.exception.detail)

        bad_quote = raw.model_copy(deep=True)
        bad_quote.coverage[0].candidate_quote = "A different statement"
        wrong_owner = raw.model_copy(deep=True)
        wrong_owner.coverage[0].evidence = wrong_owner.findings[-1].evidence = (
            "REQ-999: State review"
        )
        ambiguous = raw.model_copy(deep=True)
        ambiguous.coverage.append(ambiguous.coverage[0].model_copy())
        unbound = raw.model_copy(deep=True)
        unbound.coverage[0].candidate_reference = "STEP-999/rules/0@0000000000"
        for invalid in (bad_quote, wrong_owner, ambiguous, unbound):
            failure = await checked(invalid)
            self.assertEqual(failure.review.findings[-1].location, "ref")
            budget.plan(graph, self.request.sources, failure)
            self.assertFalse(budget.read_only)
        # A signed step group that this reviewer did not receive is not a target.
        limited = replace(
            index,
            references={
                k: v
                for k, v in index.references.items()
                if not k.startswith("STEP-001/")
            },
        )
        with patch.object(_GraphChecks, "index", property(lambda _: limited)):
            unissued = await checked(raw.model_copy(deep=True))
        self.assertEqual(unissued.review.findings[1].location, group)
        self.assertFalse(_repair_owners(graph, unissued.review, {"REQ-001"}))
        for location in (
            "STEP-001 / STEP-999",
            "STEP-002 / STEP-003",
            "STEP-001 / unknown",
            "STEP-001@0000000000",
        ):
            invalid = review.model_copy(deep=True)
            invalid.findings[0].location = location
            budget.plan(graph, self.request.sources, QualityReviewError(invalid))
            self.assertFalse(budget.read_only)
        invalid = review.model_copy(deep=True)
        first = invalid.findings[0]
        first.item_key = "REQ-001"
        first.location = "STEP-001, unknown"
        self.assertFalse(_repair_owners(graph, invalid, {"REQ-001"}))
        first.location = "STEP-001, STEP-002"
        self.assertEqual(
            _repair_owners(graph, invalid, {"REQ-001", "REQ-002"}), {"REQ-001"}
        )
        first.item_key = "REQ-002"
        self.assertFalse(_repair_owners(graph, invalid, {"REQ-001", "REQ-002"}))
        # An exact reference loses its authority when the step text changes.
        budget.plan(repaired.output, self.request.sources, result)
        self.assertFalse(budget.read_only)

    def test_repair_resolves_only_current_unambiguous_coverage_references(self):
        graph = self.graph
        fields = flow_fields(graph, for_prompt=False)
        ref = next(k for k in fields.references if k.startswith("STEP-001/"))
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="REQ-001: Require a scope check.",
                    candidate_location="ref",
                    candidate_reference=ref,
                    status="conflict",
                    explanation="The check is missing.",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        row = review.coverage[0]
        finding = dict(
            location="ref",
            item_key=None,
            issue=row.explanation,
            evidence=row.evidence,
            correction=row.coverage_correction,
            severity="material",
            confidence="high",
        )
        review = ArtifactQualityReview(
            coverage=[row], decision_checks=[], findings=[finding]
        )
        owners = {"REQ-001", "REQ-002"}
        self.assertEqual(_repair_owners(graph, review, owners), {"REQ-001"})
        self.assertEqual(review.findings[0].location, "ref")
        changed = graph.model_copy(deep=True)
        changed.steps[0].description = "New behavior"
        self.assertFalse(_repair_owners(changed, review, owners))
        ambiguous = review.model_copy(deep=True)
        ambiguous.coverage.append(row.model_copy())
        self.assertFalse(_repair_owners(graph, ambiguous, owners))
        wrong = review.model_copy(deep=True)
        wrong.coverage[0].evidence = wrong.findings[0].evidence = "REQ-002: Scope"
        self.assertFalse(_repair_owners(graph, wrong, owners))
        review.findings[0].issue = "A different defect"
        self.assertFalse(_repair_owners(graph, review, owners))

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

    async def test_first_graph_checks_permissions_from_each_entry(self):
        self.generate = AsyncMock(wraps=self.generate)
        await draft_graph(self, self.request, self.storage, str(self.scope))

        self.generate.assert_awaited_once()
        request = self.generate.await_args.args[0]
        instructions = " ".join(request.messages[-1].text.split())
        self.assertIn("every protected read or write", instructions)
        self.assertIn("trace each independent entry", instructions)
        self.assertIn("route denial", instructions)
        self.assertIn("direct edit must check the active session", instructions)
        self.assertIn("Omit any extra overview", instructions)
        self.assertIn("nonempty required_branches", instructions)

    async def test_truncation_changes_request_without_dropping_coverage(self):
        self.truncate = True
        draft = await self.draft()
        self.assertEqual(self.calls["FlowGraph"], 2)
        self.assertEqual(len(draft.workflows), 1)
        self.assertEqual(len(draft.scenario_paths), len(self.cases))

    async def test_graph_retry_reduces_effort_only_for_truncated_graph(self):
        self.truncate = True
        self.request = _design_request(FLOW_SPEC, self.evidence, (), None)
        self.generate = AsyncMock(wraps=self.generate)
        await self.draft()
        self.assertEqual(
            [
                (call.args[0].response_schema, call.args[0].thinking_level)
                for call in self.generate.await_args_list
            ],
            [
                (FlowGraph, gemini_config.GEMINI_FLOW_ARCHITECTURE_THINKING_LEVEL),
                (FlowGraph, "medium"),
                (FlowSelections, gemini_config.GEMINI_REVIEW_THINKING_LEVEL),
            ],
        )

    async def test_additive_view_repair_sends_only_indexed_graph_and_findings(self):
        draft = flow_result().output
        draft.steps[0].transitions.append(
            draft.steps[0].transitions[0].model_copy(update={"condition": "Denied"})
        )
        error = QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="REQ-001",
                        candidate_location="/steps/0",
                        status="covered",
                        explanation="Graph includes denial",
                    )
                ],
                decision_checks=[],
                findings=[
                    dict(
                        item_key="REQ-001",
                        location="required_views/0 and workflows/4",
                        issue="Denial missing in overview",
                        evidence="REQ-001",
                        correction="Add missing branch_ids 2 to Permission overview",
                        severity="material",
                        confidence="high",
                    )
                ],
            )
        )
        request = _view_addition_request(self.request, draft, error)
        self.assertIs(request.response_schema, FlowViewAdditions)
        self.assertFalse(request.sources)
        context = json.loads(request.messages[0].text)
        self.assertNotIn("scenario_paths", context["graph"])
        self.assertNotIn("evidence", context["graph"]["steps"][0])
        delta = FlowViewAdditions.model_validate(
            {
                "views": [
                    {
                        "label": "Permission overview",
                        "branch_ids": [2],
                        "required_step_ids": [],
                    }
                ]
            }
        )
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result(delta, "v"))
        )
        result = await _revise_design(provider, request, draft, True)
        self.assertEqual(result.output.workflows[-1].branches[-1].condition, "Denied")
        error.review.findings[0].location = "STEP-001"
        self.assertIsNone(_view_addition_request(self.request, draft, error))

    def test_add_view_branches_keeps_unrelated_paths_and_rejects_unknown_ids(self):
        draft = flow_result().output
        edge = draft.steps[0].transitions[0].model_copy(update={"condition": "Denied"})
        draft.steps[0].transitions.append(edge)
        draft.required_views[0].required_step_ids = ["STEP-001"]
        change = {
            "label": "Permission overview",
            "branch_ids": [2],
            "required_step_ids": ["STEP-002"],
        }
        revision = FlowViewAdditions.model_validate({"views": [change]}).expand(draft)
        updated = _apply_design_revision(draft, revision)
        self.assertEqual(updated.steps, draft.steps)
        self.assertEqual(updated.scenario_paths, draft.scenario_paths)
        self.assertEqual(updated.workflows[:-1], draft.workflows[:-1])
        self.assertEqual(len(draft.workflows[-1].branches), 1)
        self.assertEqual(updated.workflows[-1].branches[-1].condition, "Denied")
        self.assertEqual(
            updated.required_views[0].required_step_ids, ["STEP-001", "STEP-002"]
        )
        self.assertEqual(
            updated.required_views[0].required_branches[-1].condition, "Denied"
        )
        with self.assertRaises(DataDesignValidationError):
            _apply_design_revision(updated, revision)
        for invalid in (
            {"branch_ids": [99]},
            {"label": "Unknown"},
            {"required_step_ids": ["STEP-999"]},
        ):
            with self.assertRaises(DataDesignValidationError):
                FlowViewAdditions.model_validate({"views": [change | invalid]}).expand(
                    draft
                )

    async def test_unchanged_flow_patch_identifies_repeated_steps_for_retry(self):
        draft = flow_result().output
        repeated = draft.steps[0]
        with self.assertRaises(DataDesignValidationError) as raised:
            _apply_design_revision(
                draft, FlowViewRevision(steps=[repeated], remove_step_ids=[])
            )
        self.assertIn(repeated.step_id, raised.exception.detail)
        self.assertIn("step_edits", raised.exception.detail)
        self.assertIn("unchanged", raised.exception.detail)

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
            if req.response_schema is RoutePlanRevision:
                self.assertIn(self.cases[0], req.messages[-1].text)
                feedback = req.messages[-2].text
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

    def test_label_extension_refreshes_only_inherited_unambiguous_pointers(self):
        draft = flow_result().output
        target = draft.required_views[0]
        target.required_branches = draft.workflows[-1].branches.copy()
        old = target.required_branches[0].condition
        changed = draft.steps[0].model_copy(deep=True)
        changed.transitions[0].condition = old + " for this record"
        patch = FlowViewRevision(steps=[changed], remove_step_ids=[])
        merged = _apply_design_revision(draft, patch)
        self.assertEqual(
            merged.required_views[0].required_branches[0].condition,
            changed.transitions[0].condition,
        )
        self.assertEqual(draft.required_views[0].required_branches[0].condition, old)
        self.assertFalse(merged.workflows)
        self.assertEqual(merged.scenario_paths, draft.scenario_paths)

        explicit = patch.model_copy(update={"required_views": [target]})
        self.assertEqual(
            _apply_design_revision(draft, explicit).required_views, [target]
        )
        for edge in (
            {"condition": "Other permission"},
            {"condition": old, "to_step_id": "STEP-003"},
        ):
            with self.subTest(edge=edge):
                ambiguous = patch.model_copy(deep=True)
                ambiguous.steps[0].transitions.append(
                    changed.transitions[0].model_copy(update=edge)
                )
                self.assertEqual(
                    _apply_design_revision(draft, ambiguous).required_views, [target]
                )
        changed.transitions[0].condition = "Different rule"
        self.assertEqual(_apply_design_revision(draft, patch).required_views, [target])

    async def test_forced_edge_relabel_keeps_both_overviews_and_rechecks_rule(self):
        self.named_views(2)
        decision, outcome = self.graph.steps
        decision.kind = "decision"
        decision.transitions.append(
            decision.transitions[0].model_copy(
                update={"condition": "Denied", "to_step_id": "STEP-003"}
            )
        )
        self.graph.steps.append(
            outcome.model_copy(update={"step_id": "STEP-003", "name": "Stop"})
        )
        corrected = "Active consent confirmed"
        reviewed = []

        async def generate(req):
            if req.response_schema is not FlowViewRevision:
                return await self.generate(req)
            changed = decision.model_copy(deep=True)
            changed.transitions[0].condition = corrected
            changed.rules = ["Require active consent before releasing the lead."]
            return _agent_result(
                FlowViewRevision(steps=[changed], remove_step_ids=[]), "patch"
            )

        async def review(provider, request, graph, **options):
            reviewed.append(graph)
            if len(reviewed) == 2:
                return _agent_result(graph, "checked")
            raise QualityReviewError(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence="REQ-001",
                            candidate_location="STEP-001",
                            status="missing",
                            explanation="Check consent",
                        )
                    ],
                    decision_checks=[],
                    findings=[
                        dict(
                            item_key="STEP-001",
                            location="STEP-001",
                            issue="Consent data alone is insufficient.",
                            correction="Require active consent.",
                            evidence="REQ-001",
                            confidence="high",
                            severity="material",
                        )
                    ],
                )
            )

        with patch("core.v1.services.data_design.generation.review_flow", review):
            await DataDesignGenerationService._draft(
                SimpleNamespace(generate=generate),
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
        before, after = reviewed
        self.assertEqual(self.calls["FlowSelections"], 1)
        self.assertFalse(_only_view_titles_changed(before, after))
        self.assertNotEqual(
            _case_signatures(before, set(self.cases)),
            _case_signatures(after, set(self.cases)),
        )
        self.assertEqual(
            [v.branches[0].condition for v in after.workflows], [corrected] * 2
        )
        self.assertEqual(
            before.workflows[0].branches[0].condition, decision.transitions[0].condition
        )
        self.assertEqual(
            before.workflows[0].branches[1:], after.workflows[0].branches[1:]
        )
        DataDesignRenderer._validate_workflows(after, set(self.cases))

    def test_forced_edge_relabel_rejects_ambiguous_or_explicit_changes(self):
        graph = flow_result().output
        graph.workflows = graph.workflows[-1:]
        step, outcome = graph.steps
        step.kind = "decision"
        step.transitions.append(
            step.transitions[0].model_copy(
                update={"condition": "Denied", "to_step_id": "STEP-003"}
            )
        )
        graph.steps.append(outcome.model_copy(update={"step_id": "STEP-003"}))
        changed = step.model_copy(deep=True)
        changed.transitions[0].condition = "Active consent"
        scope = frozenset({step.step_id})
        revision = FlowViewRevision(steps=[changed], remove_step_ids=[])
        self.assertFalse(_apply_design_revision(graph, revision).workflows)
        self.assertFalse(
            _apply_design_revision(graph, revision, scope | {"Other"}).workflows
        )
        for field, values in (
            ("scenario_paths", graph.scenario_paths),
            ("required_views", graph.required_views),
            ("workflows", graph.workflows),
            ("workflows", []),
        ):
            explicit = revision.model_copy(update={field: values})
            updated = _apply_design_revision(graph, explicit, scope)
            self.assertEqual(updated.workflows, values if field == "workflows" else [])
        for case in (
            "bypass",
            "owner",
            "collision",
            "redirect",
            "duplicate",
            "legacy",
            "required",
        ):
            with self.subTest(case=case):
                draft, patch = (
                    graph.model_copy(deep=True),
                    revision.model_copy(deep=True),
                )
                edit = patch.steps[0]
                if case == "bypass":
                    draft.steps[-1].transitions.append(step.transitions[0])
                elif case == "owner":
                    edit.requirement_ids = ["REQ-002"]
                elif case == "collision":
                    edit.transitions[0].condition = "Denied"
                elif case == "redirect":
                    edit.transitions[0].to_step_id = "STEP-003"
                elif case == "duplicate":
                    for row in (draft.steps[0], edit):
                        row.transitions[1].to_step_id = "STEP-002"
                elif case == "legacy":
                    draft.workflows[0].scenario_ids = [self.cases[0]]
                else:
                    draft.required_views[0].required_branches = graph.workflows[
                        0
                    ].branches
                self.assertFalse(_apply_design_revision(draft, patch, scope).workflows)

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

    async def test_flow_review_recovers_only_unambiguous_current_route_citations(self):
        graph = flow_result().output
        step = graph.steps[0]
        step.transitions.append(
            step.transitions[0].model_copy(update={"condition": "Other"})
        )
        graph.steps[1].rules.append("A rule shared by both steps.")
        step.rules.append(graph.steps[1].rules[-1])
        fields = flow_fields(graph)
        refs = {path: key for key, path in fields.references.items()}
        path = "/steps/0/rules/0"
        key = refs[path]
        digest = key.partition("@")[2]
        quote = step.rules[0]

        async def review(location, ref, text, *, repair=True):
            row = dict(
                evidence=self.cases[0],
                candidate_location=location,
                candidate_reference=ref,
                candidate_quote=text,
                status="covered",
                explanation="Apply the contact rule.",
            )
            generate = AsyncMock(
                return_value=_agent_result(
                    dict(coverage=[row], findings=[], decision_checks=[]), "r"
                )
            )
            result = await review_artifact(
                SimpleNamespace(generate=generate),
                self.request,
                graph,
                require_candidate_quotes=True,
                repair_review_citations=repair,
                field_index=fields,
                required_coverage_ids={self.cases[0]},
                enforce_source_inventory=False,
                retry_invalid_response=False,
            )
            generate.assert_awaited_once()
            return result.output.coverage[0]

        for args in (
            (f"STEP-001@{digest}", key, None),
            (f"STEP-001@{digest}", "STEP-001/rules/0", None),
            ("ref", None, quote),
            ("ref", "STEP-001/rules/0", quote),
            ("ref", f"STEP-001/rules@{digest}", quote),
        ):
            with self.subTest(args=args):
                row = await review(*args)
                self.assertEqual(row.candidate_reference, key)
                self.assertEqual(row.candidate_location, path)
                self.assertEqual(row.candidate_quote, quote)
        for args in (
            ("ref", None, step.rules[-1]),
            ("ref", None, quote[:5]),
            ("ref", "STEP-002/rules/0", quote),
            ("ref", "STEP-001/rules@0000000000", quote),
            ("ref", refs["/steps/0/description"], quote),
            ("ref", None, "Other"),
            ("ref", "unknown", quote),
            ("STEP-002@" + digest, key, quote),
            ("/steps/1/rules/0", "STEP-001/rules/0", quote),
        ):
            with self.subTest(args=args), self.assertRaises(InvalidReviewResponseError):
                await review(*args)
        with self.assertRaises(InvalidReviewResponseError):
            await review("ref", None, quote, repair=False)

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
        graph.required_views[0].required_branches = graph.workflows[0].branches.copy()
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
        for view in prompt["required_views"]:
            view["required_branches"] = [
                edges[number] for number in view.pop("required_branch_ids")
            ]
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

    def test_route_groups_preserve_siblings_and_reject_extra_step_copies(self):
        ids = [
            f"REQ-{owner:03}-SC-{i:02}" for owner in range(1, 5) for i in range(1, 9)
        ]
        original = list(_scenario_groups(ids))
        routes = {
            key: {"STEP-001" if i // 8 % 2 == 0 else "STEP-002"}
            for i, key in enumerate(ids)
        }
        self.assertEqual(
            _route_groups(ids, original, routes),
            [set(ids[:8] + ids[16:24]), set(ids[8:16] + ids[24:])],
        )
        # The first two stories also share a guard. Separating them would
        # repeat the guard even though other steps would need fewer copies.
        for key in ids[:16]:
            routes[key].add("STEP-003")
        self.assertEqual(_route_groups(ids, original, routes), original)

    async def test_clustered_reviews_keep_gate_budget_citations_and_global_check(self):
        graph = self.graph
        graph.steps.append(
            graph.steps[1].model_copy(
                update={"step_id": "STEP-003", "description": "Deny contact."}
            )
        )
        graph.steps[0].transitions.append(
            graph.steps[0]
            .transitions[0]
            .model_copy(
                update={"condition": "Consent refused", "to_step_id": "STEP-003"}
            )
        )
        graph.required_views[0].kind = "approvals"
        graph.required_views[0].required_step_ids = ["STEP-002"]
        graph.scenario_paths = graph.scenario_paths[:32]
        for path in graph.scenario_paths[1::2]:
            path.result_step_ids = ["STEP-003"]
        baseline, *sources = self.request.sources
        baseline = replace(
            baseline, content=baseline.content.split("### " + self.cases[32])[0]
        )
        calls = []

        async def generate(req):
            keys = json.loads(req.messages[-1].text.split("Required coverage IDs: ")[1])
            candidate = json.loads(req.sources[-1].content)
            self.assertIn(
                "record_writes schema accepts create, update and delete",
                req.system_instruction + "\n" + "\n".join(m.text for m in req.messages),
            )
            self.assertEqual(
                req.thinking_level, gemini_config.GEMINI_REVIEW_THINKING_LEVEL
            )
            calls.append(set(keys))
            if keys == ["REQ-001"]:
                self.assertEqual(len(candidate["steps"]), 3)
                index = 0
            else:
                self.assertIn(
                    "Consecutive landmarks need no direct edge", req.system_instruction
                )
                self.assertEqual(len(candidate["steps"]), 2)
                self.assertEqual(len(candidate["steps"][0]["transitions"]), 2)
                index = 1
            rows = [
                dict(
                    evidence=key,
                    candidate_location=f"/steps/{index}/description",
                    candidate_quote=candidate["steps"][index]["description"],
                    status="covered",
                    explanation="Checked",
                )
                for key in keys
            ]
            return _agent_result(
                dict(coverage=rows, findings=[], decision_checks=[]), "review"
            )

        result = await review_flow(
            SimpleNamespace(generate=generate),
            replace(self.request, sources=(baseline, *sources)),
            graph,
            required_coverage_ids={"REQ-001", *self.cases[:32]},
            focus="Check every path",
            storage=self.storage,
            require_candidate_quotes=True,
            enforce_source_inventory=False,
            include_generation_contract=False,
        )
        self.assertCountEqual(
            calls, [{"REQ-001"}, set(self.cases[:32:2]), set(self.cases[1:32:2])]
        )
        locations = {c.evidence: c.candidate_location for c in result.output.coverage}
        self.assertEqual(len(locations), 33)
        for i, key in enumerate(self.cases[:32]):
            self.assertEqual(locations[key], f"/steps/{1 + i % 2}/description")

    def test_section_catalog_keeps_authority_and_omits_only_unrelated_fields(self):
        catalog = data_sources_result().output
        catalog.unresolved_questions = []
        mapping = mapping_result().output
        source = catalog.sources[0]
        for index in range(2, 9):
            key = f"REQ-{index:03}"
            source_id = f"SRC-{index:03}"
            mid = f"MAP-{index:03}"
            item = source.model_copy(
                deep=True,
                update={
                    "source_id": source_id,
                    "name": f"Source {index}",
                    "gaps": [],
                    "object_name": f"store_{index}",
                },
            )
            item.fields[0].business_meaning = f"Field details {index}"
            catalog.sources.append(item)
            mapping.mappings.append(
                mapping.mappings[0].model_copy(
                    update={
                        "source_id": source_id,
                        "mapping_id": mid,
                        "requirement_ids": [key],
                    }
                )
            )
            mapping.feature_feasibility.append(
                mapping.feature_feasibility[0].model_copy(
                    update={"requirement_id": key, "mapping_ids": [mid]}
                )
            )

        def project():
            originals = tuple(
                AISource(
                    uuid4(), kind, kind, "application/json", output.model_dump_json()
                )
                for kind, output in (
                    ("data_source_catalog", catalog),
                    ("data_mapping_feasibility", mapping),
                )
            )
            inputs = flow_prompt_sources(compact_flow_sources(originals))
            scoped = flow_section_evidence(
                inputs, originals, {"REQ-001", "SRC-002"}, references=set()
            )
            return inputs[0], scoped[0]

        catalog.sources[1].gaps = ["Requires SRC-003."]
        original, scoped = project()
        self.assertFalse(scoped.cacheable)
        self.assertIn("Field details 2", scoped.content)
        self.assertIn("Field details 3", scoped.content)
        self.assertIn("Source 4", scoped.content)
        self.assertNotIn("Field details 4", scoped.content)
        self.assertIn("Field details 4", original.content)
        self.assertEqual(scoped.artifact_id, original.artifact_id)
        catalog.unresolved_questions = ["Who controls access?"]
        original, scoped = project()
        self.assertIs(scoped, original)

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

    async def test_sparse_step_edits_preserve_rules_and_reject_ambiguous_changes(self):
        first = self.graph.steps[0]
        edit = {"step_id": first.step_id, "description": "Check consent."}
        change = FlowViewRevision(steps=[], remove_step_ids=[], step_edits=[edit])
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result(change, "patch"))
        )
        result = await _revise_design(provider, self.request, self.graph, True)
        self.assertEqual(result.output.steps[0], first.model_copy(update=edit))
        self.assertEqual(result.output.steps[1:], self.graph.steps[1:])
        with self.assertRaises(DataDesignValidationError):
            await _revise_design(
                provider, self.request, self.graph, True, read_only={first.step_id}
            )
        for edits in (
            [edit, edit],
            [dict(edit, step_id="STEP-999")],
            [dict(edit, description="")],
        ):
            invalid = FlowViewRevision(steps=[], remove_step_ids=[], step_edits=edits)
            provider.generate.return_value = _agent_result(invalid, "patch")
            with self.assertRaises(DataDesignValidationError):
                await _revise_design(provider, self.request, self.graph, True)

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

    def test_first_flow_and_repair_apply_only_exact_substantive_replies(self):
        question = "Where are the email templates stored?"
        answers = ((question, "In the approved local template folder."),)
        decision = AIMessage(
            "user",
            answers[0][1],
            questions_with_replies=(question,),
            decision_records=(("reply-1", *answers[0]),),
        )
        evidence = replace(
            self.evidence, catalog_answers=answers, decision_messages=(decision,)
        )
        inputs = _DesignInputs(
            self.request, FLOW_SPEC, evidence, {"REQ-001"}, set(self.cases)
        )
        self.assertIsNone(inputs.prior)
        self.assertIn(decision, inputs.review_request.messages)
        pending = ["Which template version is approved?", "Who may edit it?"]
        for repeated in (question, "WHERE  are the email templates stored."):
            draft = flow_result()
            draft.output.unresolved_questions = [repeated, *pending]
            updated, saved = inputs.reconcile_questions(draft, {"output": "stale"})
            self.assertIsNone(saved)
            self.assertEqual(updated.output.unresolved_questions, pending)
            self.assertEqual(updated.output.steps, draft.output.steps)
            self.assertEqual(
                updated.response_hash,
                hashlib.sha256(updated.output.model_dump_json().encode()).hexdigest(),
            )
            self.assertEqual(draft.output.unresolved_questions, [repeated, *pending])
            self.assertEqual(
                inputs.reconcile_questions(updated, {"output": "current"}),
                (updated, {"output": "current"}),
            )
        self.assertIs(
            _reconcile_flow_questions(draft, None, ((question, "Not sure"),)), draft
        )

    def test_revised_flow_reconciles_only_inherited_questions_with_saved_answers(self):
        draft = flow_result()
        prior = draft.output.model_copy(deep=True)
        prior.unresolved_questions = ["Is access confirmed?", "Who can release?"]
        draft.output.unresolved_questions = [
            "Is access confirmed.",
            "Who can release?",
            "Is access confirmed for production?",
        ]
        answers = (
            ("Is access confirmed?", "Use offline mode pending approval."),
            ("Who can release?", "Not sure"),
            ("Is access confirmed for production?", "Yes"),
        )
        updated = _reconcile_flow_questions(draft, prior, answers)
        self.assertEqual(
            updated.output.unresolved_questions,
            ["Who can release?", "Is access confirmed for production?"],
        )
        self.assertEqual(len(prior.unresolved_questions), 2)
        self.assertEqual(len(draft.output.unresolved_questions), 3)
        self.assertEqual(updated.output.steps, draft.output.steps)
        self.assertEqual(
            updated.response_hash,
            hashlib.sha256(updated.output.model_dump_json().encode()).hexdigest(),
        )
        self.assertIs(_reconcile_flow_questions(updated, prior, answers), updated)
        self.assertIs(_reconcile_flow_questions(draft, prior, ()), draft)

    def test_many_paths_on_small_graph_use_lossless_patch_table(self):
        graph = flow_result().output
        graph.scenario_paths = [
            graph.scenario_paths[0].model_copy(
                update={"scenario_id": f"REQ-001-SC-{number:02d}"}
            )
            for number in range(1, 35)
        ]
        original = graph.prompt_json()
        packed = flow_patch_prompt(graph, set())
        self.assertLess(len(packed), len(original))
        table = json.loads(packed)["evidence"]["scenario_paths"]
        self.assertEqual(
            [dict(zip(table["columns"], row, strict=True)) for row in table["rows"]],
            json.loads(original)["scenario_paths"],
        )
        self.assertEqual(graph.prompt_json(), original)

    def test_large_manual_and_automatic_flow_edits_keep_the_same_coordinates(self):
        graph = flow_result().output
        self.assertEqual(flow_patch_prompt(graph, set()), graph.prompt_json())
        first, last = graph.steps
        graph.steps = (
            [first] + [first.model_copy(deep=True) for _ in range(46)] + [last]
        )
        for index, step in enumerate(graph.steps[1:-1], 3):
            step.step_id = f"STEP-{index:03d}"
        for index, step in enumerate(graph.steps[:-1]):
            step.transitions[0].to_step_id = graph.steps[index + 1].step_id
        for view in graph.workflows:
            view.branches = [
                view.branches[0].model_copy(update={"from_step_id": step.step_id})
                for step in graph.steps[:-1]
            ]
        graph.required_views[0].required_branches = [graph.workflows[0].branches[16]]
        graph.steps[16].evidence.append(
            graph.steps[16]
            .evidence[0]
            .model_copy(update={"artifact_id": uuid4(), "locator": "Grant · 支持"})
        )
        graph.steps[16].record_writes = [
            RecordWrite(entity_id="ENT-001", operation="create", fields=["consent"])
        ]
        saved = graph.model_dump_json()
        note = AIMessage("user", "Revise the confirmation on the consent write.")
        request, base, ready = _start_revision(
            self.request,
            replace(self.evidence, review_messages=(note,)),
            graph,
            {"REQ-001"},
            True,
        )
        self.assertIs(base, graph)
        self.assertIsNone(ready)
        self.assertEqual(request.messages[0], note)
        text = request.messages[-2].text
        self.assertEqual(text, flow_patch_prompt(graph, set()))
        self.assertEqual(text, _edit_context(graph, set(), route_plan=True))
        self.assertLess(len(text.encode()), len(graph.prompt_json().encode()))

        def restore(value):
            if isinstance(value, list):
                return [restore(item) for item in value]
            if not isinstance(value, dict):
                return value
            if set(value) == {"columns", "rows"}:
                return [
                    dict(zip(value["columns"], restore(row), strict=True))
                    for row in value["rows"]
                ]
            return {key: restore(item) for key, item in value.items()}

        draft = restore(json.loads(text)["evidence"])
        key = draft.pop("evidence_key")
        self.assertIn("full UUID", key["output"])
        for step in draft["steps"]:
            step["evidence"] = [
                {"artifact_id": key["artifact_ids"][str(number)], "locator": locator}
                for number, locator in step["evidence"]
            ]
        expected = json.loads(graph.prompt_json())
        for step in expected["steps"]:
            step.setdefault("record_writes", [])
        self.assertEqual(draft, expected)
        self.assertEqual(draft["required_views"][0]["required_branch_ids"], [17])
        change = FlowViewRevision(
            steps=[],
            remove_step_ids=[],
            step_edits=[
                dict(
                    step_id=draft["steps"][16]["step_id"],
                    name="Confirm consent",
                    evidence=draft["steps"][16]["evidence"],
                )
            ],
        )
        revised = _apply_design_revision(graph, change)
        self.assertEqual(revised.steps[16].name, "Confirm consent")
        revised.steps[16].name = graph.steps[16].name
        self.assertEqual(revised.model_dump_json(), saved)
        self.assertEqual(graph.model_dump_json(), saved)
        outlined = restore(
            json.loads(flow_patch_prompt(graph, {"STEP-003"}))["evidence"]
        )
        self.assertEqual(
            [s["step_id"] for s in outlined["steps"] if s["read_only"]], ["STEP-003"]
        )
        self.assertIsNone(outlined["steps"][1]["record_writes"])
        self.assertNotIn("evidence_key", outlined)
        self.assertIsNone(outlined["steps"][1]["evidence"])
        self.assertEqual(
            outlined["steps"][16]["record_writes"], draft["steps"][16]["record_writes"]
        )
        self.assertEqual(outlined["required_views"], draft["required_views"])
        self.assertEqual(graph.model_dump_json(), saved)

    def test_permission_sections_keep_exceptions_and_source_identity(self):
        grant = "## Access\n- **Supported:** Permission · Operator · edit · assigned\n"
        denial = "Disabled users cannot edit.\n"
        more = "## Approval\n- **Supported:** Permission · Owner · approve · own\n"
        source = AISource(
            uuid4(),
            "context.md",
            "context_package",
            "text/markdown",
            "## Overview\nOther\n" + grant + denial + "## Other\nText\n" + more,
        )
        self.assertEqual(
            _permission_sections((source, *self.request.sources)),
            (replace(source, content=grant + denial + more, cacheable=False),),
        )
        self.assertEqual(
            _permission_sections((replace(source, content="No rows"),)), ()
        )

    async def test_long_graph_with_few_cases_packs_each_review_without_extra_calls(
        self,
    ):
        graph = self.graph
        graph.scenario_paths = graph.scenario_paths[:12]
        start, end = graph.steps
        graph.steps = [
            start,
            *[
                start.model_copy(deep=True, update={"step_id": f"STEP-{i:03}"})
                for i in range(3, 18)
            ],
            end,
        ]
        for step, target in zip(graph.steps[:-1], graph.steps[1:], strict=True):
            step.transitions[0].to_step_id = target.step_id
        baseline, *others = self.request.sources
        baseline = replace(
            baseline, content=baseline.content.split("### " + self.cases[12])[0]
        )
        original = graph.model_dump_json()
        calls = []

        async def generate(req):
            keys = json.loads(req.messages[-1].text.split("Required coverage IDs: ")[1])
            calls.append(set(keys))
            candidate = json.loads(req.sources[-1].content)["evidence"]
            table = candidate["steps"]
            steps = [
                dict(zip(table["columns"], row, strict=True)) for row in table["rows"]
            ]
            self.assertEqual(
                [s["step_id"] for s in steps], [s.step_id for s in graph.steps]
            )
            self.assertEqual(
                [s["rules"] for s in steps], [s.rules for s in graph.steps]
            )
            coverage = [
                dict(
                    evidence=key,
                    candidate_location="/steps/0/description",
                    candidate_quote=start.description,
                    status="covered",
                    explanation="Checked",
                )
                for key in keys
            ]
            return _agent_result(
                dict(coverage=coverage, findings=[], decision_checks=[]), "review"
            )

        result = await review_flow(
            SimpleNamespace(generate=generate),
            replace(self.request, sources=(baseline, *others)),
            graph,
            required_coverage_ids={"REQ-001", *self.cases[:12]},
            focus="Check",
            storage=None,
            require_candidate_quotes=True,
            enforce_source_inventory=False,
        )
        self.assertCountEqual(calls, [{"REQ-001"}, set(self.cases[:12])])
        self.assertEqual(len(result.output.coverage), 13)
        self.assertEqual(graph.model_dump_json(), original)

    async def test_split_reviews_pack_rows_without_changing_writes_or_citations(self):
        graph = self.graph
        baseline, *sources = self.request.sources
        grant = "## Access\n- **Supported:** Permission · Operator · edit · own\n"
        context = AISource(
            uuid4(),
            "context.md",
            "context_package",
            "text/markdown",
            "## Background\nOther\n" + grant,
        )
        sources.append(context)
        authority_inputs = []
        other = "REQ-002-SC-01"
        content = baseline.content.split("### " + self.cases[32])[0]
        content += f"## REQ-002 · Record contacts\n### {other} · Check permission"
        graph.scenario_paths = graph.scenario_paths[:33]
        graph.scenario_paths[-1].scenario_id = other
        graph.steps[0].requirement_ids.append("REQ-002")
        write = RecordWrite(entity_id="ENT-001", operation="create", fields=["consent"])
        graph.steps[0].record_writes = [write]
        saved = graph.model_dump_json()
        ids = {"REQ-001", "REQ-002", other, *self.cases[:32]}
        calls = Counter()

        async def generate(req):
            checklist = req.messages[-1].text.partition("Required coverage IDs: ")[2]
            keys = json.loads(checklist) if checklist else ["shared control"]
            local = "-SC-" in keys[0]
            calls["scenario" if local else "global"] += 1
            context_input = next(
                s for s in req.sources if s.category == "context_package"
            )
            if local:
                self.assertEqual(context_input.content, grant)
            else:
                self.assertEqual(context_input.content, context.content)
                if "Audit access only" in "\n".join(m.text for m in req.messages):
                    authority_inputs.append(
                        next(
                            s
                            for s in req.sources
                            if s.category == "requirement_baseline"
                        ).content
                    )
            data = json.loads(req.sources[-1].content)["evidence"]
            columns = data["steps"]["columns"]
            first, last = data["steps"]["rows"]
            self.assertEqual(
                first[columns.index("record_writes")], [write.model_dump()]
            )
            self.assertEqual(last[columns.index("record_writes")], [])
            self.assertEqual("evidence" in columns, not local)
            self.assertEqual("scenario_paths" in data, local)
            refs = flow_fields(graph, scenario=local).references
            ref = next(k for k, v in refs.items() if v == "/steps/0/description")
            self.assertIn(ref, "\n".join(m.text for m in req.messages))
            rows = [
                dict(
                    evidence=key,
                    candidate_location="ref",
                    candidate_reference=ref,
                    status="covered",
                    explanation="Checked",
                )
                for key in keys
            ]
            return _agent_result(
                dict(coverage=rows, findings=[], decision_checks=[]), "review"
            )

        with patch.object(gemini_config, "GEMINI_FLOW_MERGE_GLOBAL_REVIEWS", False):
            result = await review_flow(
                SimpleNamespace(generate=generate),
                replace(
                    self.request,
                    sources=(replace(baseline, content=content), *sources),
                ),
                graph,
                required_coverage_ids=ids,
                focus="Check",
                storage=None,
                require_candidate_quotes=True,
                enforce_source_inventory=False,
            )
        self.assertEqual(calls, {"scenario": 3, "global": 3})
        self.assertEqual(authority_inputs, [content])
        self.assertEqual(graph.model_dump_json(), saved)
        self.assertEqual(
            {c.evidence for c in result.output.coverage}, ids | {"shared control"}
        )
        for row in result.output.coverage:
            self.assertEqual(row.candidate_location, "/steps/0/description")
            self.assertEqual(row.candidate_quote, graph.steps[0].description)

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

            with (
                patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", width),
                patch.object(gemini_config, "GEMINI_FLOW_MERGE_GLOBAL_REVIEWS", False),
            ):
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

    async def test_changed_shared_graph_overlaps_partial_retry_only_with_capacity(self):
        draft = await self.draft()

        async def check(width):
            graph = draft.model_copy(deep=True)
            storage = MemoryArtifactStorage()
            failed = set(self.cases[:33])
            calls = []
            active = peak = 0

            async def generate(req):
                nonlocal active, peak
                _, _, checklist = req.messages[-1].text.partition(
                    "Required coverage IDs: "
                )
                keys = json.loads(checklist) if checklist else ["shared control"]
                calls.append(keys)
                active += 1
                peak = max(peak, active)
                await asyncio.sleep(0)
                active -= 1
                rows = [
                    dict(
                        evidence=k,
                        candidate_location="/steps/0/description",
                        candidate_quote=None
                        if k in failed
                        else graph.steps[0].description,
                        status="missing" if k in failed else "covered",
                        explanation="Check path",
                    )
                    for k in keys
                ]
                return _agent_result(
                    dict(coverage=rows, findings=[], decision_checks=[]), "review"
                )

            async def review():
                return await review_flow(
                    SimpleNamespace(generate=generate),
                    self.request,
                    graph,
                    required_coverage_ids={"REQ-001", "REQ-002", *self.cases},
                    focus="Check",
                    storage=storage,
                    require_candidate_quotes=True,
                    enforce_source_inventory=False,
                )

            with (
                patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", width),
                patch.object(gemini_config, "GEMINI_FLOW_MERGE_GLOBAL_REVIEWS", False),
            ):
                with self.assertRaises(ScenarioReviewError):
                    await review()
                # A changed global title leaves the local behavior intact.
                graph.steps[0].name += " updated"
                for path in graph.scenario_paths[:33]:
                    path.required_step_ids = ["STEP-001"]
                failed.clear()
                calls.clear()
                peak = 0
                result = await review()
            self.assertEqual(peak, 3 if width == 5 else 6)
            self.assertEqual(len(calls), 6)
            self.assertCountEqual(
                [k for group in calls for k in group if "-SC-" in k], self.cases[:33]
            )
            self.assertTrue(
                set(self.cases).issubset(row.evidence for row in result.output.coverage)
            )

        await check(5)
        await check(6)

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

    async def test_failed_global_review_rechecks_with_multiple_failed_batches(self):
        graph = await self.draft()
        calls = []

        async def generate(request):
            ids = json.loads(
                request.messages[-1].text.split("Required coverage IDs: ")[1]
            )
            calls.append(ids)
            rows = [
                dict(
                    evidence=key,
                    candidate_location="/steps/0/description",
                    status="missing",
                    explanation="Missing " + key,
                )
                for key in ids
            ]
            return _agent_result(
                dict(coverage=rows, findings=[], decision_checks=[]), "r"
            )

        provider = SimpleNamespace(generate=generate)
        for n in (1, 2):
            graph.steps[0].description = f"Check the revised route {n}."
            calls.clear()
            with self.assertRaises(QualityReviewError) as exc:
                await review_flow(
                    provider,
                    self.request,
                    graph,
                    required_coverage_ids={"REQ-001", *self.cases},
                    focus="Check",
                    storage=self.storage,
                    require_candidate_quotes=True,
                    repair_review_citations=True,
                    enforce_source_inventory=False,
                )
            self.assertIn(["REQ-001"], calls)
            self.assertGreater(len(calls), 2)
            self.assertIn(
                "Missing REQ-001", [f.issue for f in exc.exception.review.findings]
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

    async def test_improving_scoped_flow_repairs_finish_without_user_resubmission(self):
        snapshot = _FlowReviewRecovery(recovered=False)
        reviews = []

        async def review(provider, request, graph, **options):
            reviews.append(graph.steps[0].description)
            if len(reviews) == 4:
                return _agent_result(graph, "passed")
            case = self.cases[0]
            pointer = f"/scenario_paths/{case}"
            raise ScenarioReviewError(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence=case,
                            candidate_location=pointer,
                            status="missing",
                            explanation="Missing check",
                        )
                    ],
                    decision_checks=[],
                    findings=[
                        dict(
                            item_key=case,
                            location=pointer,
                            issue=issue,
                            correction="Apply the approved condition.",
                            evidence=case,
                            severity="material",
                            confidence="high",
                        )
                        for issue in ("Check consent", "Record actor", "Check scope")[
                            : 4 - len(reviews)
                        ]
                    ],
                )
            )

        async def revise(provider, request, draft, *args, **kwargs):
            updated = draft.model_copy(deep=True)
            updated.steps[0].description = f"Correction {len(reviews)}"
            return _agent_result(updated, "p")

        with (
            patch(
                "core.v1.services.data_design.generation.review_flow",
                side_effect=review,
            ),
            patch(
                "core.v1.services.data_design.generation._revise_design",
                side_effect=revise,
            ),
        ):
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
                flow_recovery=snapshot,
            )
        self.assertEqual(len(reviews), 4)
        self.assertEqual(result.output.steps[0].description, "Correction 3")
        self.assertEqual(self.calls["FlowGraph"], 1)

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
