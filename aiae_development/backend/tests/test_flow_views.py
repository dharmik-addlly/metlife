"""Exercise large Data Flow generation without calling a live model."""

import asyncio
import json
import unittest
from collections import Counter
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.data_design.evidence import DataDesignEvidence, EvidenceItem
from core.v1.services.data_design.flow_views import FlowViewRevision
from core.v1.services.data_design.generation import (
    DataDesignGenerationService,
    _apply_design_revision,
)
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    DataFlowScenarioExclusion,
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
                schema(steps=[decision, blocked], remove_step_ids=[]), "p"
            )
        self.assertEqual(schema.__name__, "FlowSelections")
        self.assertFalse(
            any(s.category == "data_mapping_feasibility" for s in req.sources)
        )
        self.active += 1
        self.peak = max(self.active, self.peak)
        await asyncio.sleep(0)
        self.active -= 1
        cases = json.loads(req.messages[-1].text.split("Requested scenarios\n")[-1])
        if cases:
            self.assertIn("Stop when consent is missing", req.messages[-1].text)
        for key in cases or ["overview"]:
            self.calls[key] += 1
        if self.interrupt and self.cases[-1] in cases:
            raise ProviderUnavailableError("provider_unavailable")
        if (
            self.truncate_group
            and self.cases[0] in cases
            and self.calls[self.cases[0]] == 1
        ):
            raise ProviderUnavailableError("provider_output_truncated")
        gap = self.gap in cases and self.calls[self.gap] == 1
        return _agent_result(
            schema.model_validate(
                dict(
                    views=[
                        dict(
                            label="Contact decision" if not key else "Permission check",
                            scenario_id=key,
                            entry_step_id="STEP-001",
                            branch_ids=[999]
                            if key and self.bad_case == key and self.calls[key] == 1
                            else [2]
                            if key and key == self.gap
                            else [1],
                            end_step_ids=[
                                "STEP-003" if key and key == self.gap else "STEP-002"
                            ],
                        )
                        for key in cases or [None]
                        if not gap or key != self.gap
                    ],
                    gaps=[f"{self.gap} missing refusal branch"] if gap else [],
                )
            ),
            "v",
        )

    async def draft(self):
        with patch(
            "core.v1.services.data_design.generation.review_artifact",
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
                None,
                scenario_ids=set(self.cases),
                storage=self.storage,
                correlation_id=self.scope,
            )
            review.assert_awaited_once()
            self.assertEqual(review.await_args.args[2], result.output)
            self.assertEqual(review.await_args.args[1].sources, self.request.sources)
            return result.output

    async def test_graph_then_concurrent_views_and_only_bad_scenario_repeats(self):
        self.bad_case = self.cases[0]
        draft = await self.draft()
        self.assertGreater(self.peak, 1)
        self.assertEqual(self.calls["FlowGraph"], 1)
        self.assertEqual(self.calls["overview"], 1)
        self.assertEqual(self.calls[self.bad_case], 2)
        self.assertTrue(all(self.calls[k] == 1 for k in self.cases[1:]))
        self.assertEqual(
            [v.scenario_ids for v in draft.workflows], [[], *[[k] for k in self.cases]]
        )
        self.assertEqual(
            draft.workflows[1].branches[0].condition, "Permission data is available"
        )

    async def test_interruption_reuses_validated_graph_and_successful_groups_only(self):
        self.interrupt = True
        with self.assertRaises(ProviderUnavailableError):
            await self.draft()
        self.interrupt = False
        await self.draft()
        self.assertEqual(self.calls["FlowGraph"], 1)
        self.assertEqual(self.calls[self.cases[0]], 1)
        self.assertEqual(self.calls[self.cases[-1]], 2)
        self.request = replace(self.request, prompt_version="changed")
        await self.draft()
        self.assertEqual(self.calls["FlowGraph"], 2)
        self.assertEqual(self.calls[self.cases[0]], 2)

    async def test_truncation_changes_request_without_dropping_coverage(self):
        self.truncate = True
        draft = await self.draft()
        self.assertEqual(self.calls["FlowGraph"], 2)
        self.assertEqual(len(draft.workflows), len(self.cases) + 1)

    async def test_graph_gap_repairs_only_the_missing_route(self):
        self.gap = self.cases[3]
        draft = await self.draft()
        self.assertEqual(self.calls["FlowGraph"], 1)
        self.assertEqual(self.calls["FlowViewRevision"], 1)
        self.assertEqual(self.calls[self.gap], 2)
        self.assertTrue(all(self.calls[k] == 1 for k in self.cases if k != self.gap))
        self.assertEqual(draft.workflows[4].branches[0].condition, "Permission missing")
        self.assertEqual(draft.steps[-1].name, "Stop contact")

    async def test_split_only_truncated_group_and_omit_external_signoff(self):
        self.truncate_group = True
        self.graph.non_flow_scenarios = [
            DataFlowScenarioExclusion(scenario_id=key, reason="External sign-off")
            for key in self.cases[-3:]
        ]
        draft = await self.draft()
        self.assertEqual(self.calls[self.cases[0]], 2)
        self.assertEqual(self.calls[self.cases[-4]], 1)
        self.assertFalse(any(self.calls[k] for k in self.cases[-3:]))
        cases = [key for view in draft.workflows for key in view.scenario_ids]
        self.assertCountEqual(cases, self.cases[:-3])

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
        self.assertEqual(len(draft.workflows), 4)
        self.assertEqual(edge.to_step_id, "STEP-002")
