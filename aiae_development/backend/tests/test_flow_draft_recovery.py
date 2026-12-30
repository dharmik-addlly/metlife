"""Recover a single flow writer without repeating the shared plan."""

import json
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID, uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.data_design.evidence import DataDesignEvidence, EvidenceItem
from core.v1.services.data_design.flow_draft import (
    AuthorityCheck,
    FlowOutline,
    FlowPart,
    OutlineRepair,
    PathCorrections,
    PlannedCreation,
    PlannedStep,
    ScenarioLinks,
    StepDetails,
    WriteCorrections,
    draft_sections,
)
from core.v1.services.data_design.flow_views import RoutePlanError, check_route_plan
from core.v1.services.data_design.generation import DataDesignGenerationService
from core.v1.services.data_design.model_inventory import MappingInventory
from core.v1.services.data_design.rendering import DataDesignValidationError
from core.v1.services.data_design.schemas import DataFlowBranchReference, DataFlowDesign
from core.v1.services.data_design.specs import FLOW_SPEC
from core.v1.services.requirements.scenario_evidence import authority_index
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.test_data_design_lifecycle import (
    data_sources_result,
    flow_result,
    mapping_result,
)
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ConflictError, ProviderUnavailableError


class FlowDraftRecoveryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.graph = flow_result().output.business_flow()
        self.cases = [f"REQ-{n:03}-SC-{i:02}" for n in (1, 2) for i in range(1, 18)]
        self.graph.steps[1].requirement_ids = ["REQ-002"]
        self.graph.scenario_paths = [
            self.graph.scenario_paths[0].model_copy(update={"scenario_id": key})
            for key in self.cases
        ]
        self.outline = FlowOutline(
            **self.graph.model_dump(exclude={"workflows", "steps", "scenario_paths"}),
            steps=[
                step.model_dump(include=set(PlannedStep.model_fields))
                for step in self.graph.steps
            ],
            sections=[
                dict(
                    step_ids=[step.step_id],
                    scenario_ids=self.cases[i * 17 : (i + 1) * 17],
                )
                for i, step in enumerate(self.graph.steps)
            ],
        )
        self.parts = [
            FlowPart(
                steps=[step.model_dump(include=set(StepDetails.model_fields))],
                scenario_paths=self.graph.scenario_paths[i * 17 : (i + 1) * 17],
                unresolved_questions=[],
            )
            for i, step in enumerate(self.graph.steps)
        ]
        baseline = "".join(
            f"## REQ-{i + 1:03} · Contact\n"
            + "".join(f"### {key} · Check consent\n" for key in section.scenario_ids)
            for i, section in enumerate(self.outline.sections)
        )
        source = AISource(
            UUID(int=1), "stories.md", "requirement_baseline", "text/markdown", baseline
        )
        self.request = AIRequest(
            "Flow", (), (source,), DataFlowDesign, "fake", "v1", "low"
        )
        self.provider = SimpleNamespace(generate=self.generate)
        self.storage = MemoryArtifactStorage()
        self.calls = []
        self.replies = []

    async def generate(self, request):
        self.calls.append(request)
        if request.response_schema is FlowOutline:
            return _agent_result(self.outline, "o")
        if request.response_schema is FlowPart:
            if self.cases[-1] in request.sources[0].content:
                return _agent_result(self.parts[1], "b")
            if not self.replies:
                return _agent_result(self.parts[0], "a")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return _agent_result(reply, "p")

    async def draft(self):
        return await draft_sections(
            self.provider, self.request, set(self.cases), self.storage, "scope"
        )

    async def test_exhausted_outline_timeout_names_the_step_without_publishing(self):
        async def timeout(request):
            self.calls.append(request)
            error = ProviderUnavailableError("provider_timeout")
            error.first_frame_timeout = error.retry_stopped = True
            raise error

        self.provider.generate = timeout
        with self.assertRaisesRegex(
            ProviderUnavailableError, "Retry Data Flow"
        ) as caught:
            await self.draft()
        self.assertEqual([r.response_schema for r in self.calls], [FlowOutline])
        self.assertTrue(caught.exception.retry_stopped)
        self.assertFalse(self.storage.values)

    async def test_missing_planned_write_repairs_only_the_declaration(self):
        inventory = MappingInventory.build(
            data_sources_result().output.model_dump(),
            mapping_result().output.model_dump(),
        )
        step = self.parts[0].steps[0]
        step.description = "Create the consent record with its initial status."
        step.input_ids = []
        step.output_ids = []
        self.outline.creations = [
            PlannedCreation(step_id=step.step_id, entity_id="ENT-001")
        ]

        async def generate(request):
            if request.response_schema is not WriteCorrections:
                return await self.generate(request)
            self.calls.append(request)
            return _agent_result(
                WriteCorrections(
                    edits=[
                        dict(
                            step_id=step.step_id,
                            record_writes=[
                                dict(
                                    operation="create",
                                    entity_id="ENT-001",
                                    fields=["consent_status"],
                                )
                            ],
                        )
                    ]
                ),
                "writes",
            )

        self.provider.generate = generate
        for _ in range(2):
            result = await draft_sections(
                self.provider,
                self.request,
                set(self.cases),
                self.storage,
                "scope",
                inventory=inventory,
            )
            applied = result.output.steps[0]
            self.assertEqual(applied.output_ids, ["ENT-001"])
            self.assertEqual(applied.record_writes[0].fields, ["consent_status"])
            self.assertEqual(applied.description, step.description)
        self.assertEqual(len(self.calls), 4)
        self.assertEqual(
            sum(r.response_schema is WriteCorrections for r in self.calls), 1
        )

    def add_grant_comparison(self, trigger="A Clerk retries a failed job."):
        ref = f"[brief.md | {uuid4()}]"
        context = AISource(
            uuid4(),
            "scope.md",
            "context_package",
            "text/markdown",
            "# Context Package\n\n## Work\n\n"
            f"- **Supported:** Permission · Clerk · view jobs · Assigned jobs {ref}\n"
            f"- **Supported:** Permission · Supervisor · retry jobs · Safe jobs {ref}\n"
            f"\n## Source register\n\n- Source: {ref}",
        )
        case = self.cases[0]
        baseline = self.request.sources[0]
        heading = f"### {case} · Check consent"
        revised = baseline.content.replace(
            heading,
            f"### {case} · Recovery · Retry\n\n"
            "- **Coverage status:** specified\n"
            "- **Coverage rationale:** Test recovery\n"
            "- **Given:** Work was interrupted.\n"
            f"- **When:** {trigger}\n"
            "- **Then:** Only failed work resumes.",
        )
        self.request = replace(
            self.request, sources=(replace(baseline, content=revised), context)
        )

    async def test_conflicting_role_stops_before_section_dispatch(self):
        self.add_grant_comparison()
        index = authority_index(self.request.sources)
        self.assertEqual(index.candidates(set(self.cases)), {self.cases[0]: (2,)})
        self.assertEqual(
            index.cases[self.cases[0]].outcome, "Only failed work resumes."
        )
        self.outline.authority_checks = [
            AuthorityCheck(scenario_id=self.cases[0], resolution="conflict")
        ]
        with self.assertRaises(ConflictError) as failure:
            await self.draft()
        self.assertIn(self.cases[0], failure.exception.message)
        self.assertEqual([r.response_schema for r in self.calls], [FlowOutline])

    async def test_retrieval_hints_are_not_grants_or_automatic_denials(self):
        self.add_grant_comparison("The Clerk checks if a Supervisor can retry jobs.")
        self.assertFalse(
            authority_index(self.request.sources).candidates(set(self.cases))
        )
        result = await self.draft()
        self.assertEqual(result.output.steps, self.graph.steps)

    async def test_comparison_goes_only_to_the_responsible_writer(self):
        self.add_grant_comparison()
        self.outline.authority_checks = [
            AuthorityCheck(
                scenario_id=self.cases[0], resolution="approved_role", grant=2
            )
        ]
        await self.draft()
        parts = [req for req in self.calls if req.response_schema is FlowPart]
        self.assertEqual(len(parts), 2)
        for req in parts:
            self.assertEqual(
                '"approved_role"' in req.messages[-1].text,
                self.cases[0] in req.sources[0].content,
            )

    async def test_unbound_role_comparison_does_not_reach_writers(self):
        self.add_grant_comparison()
        self.outline.authority_checks = [
            AuthorityCheck(
                scenario_id=self.cases[0], resolution="approved_role", grant=1
            )
        ]
        with self.assertRaisesRegex(DataDesignValidationError, "validated"):
            await self.draft()
        self.assertEqual([r.response_schema for r in self.calls], [FlowOutline] * 2)

    async def test_invalid_run_repairs_only_its_writer_before_checkpoint(self):
        bad = self.parts[0].model_copy(deep=True)
        bad.scenario_paths[0].result_step_ids = ["STEP-990"]
        self.replies = [
            bad,
            PathCorrections(scenario_paths=[self.parts[0].scenario_paths[0]]),
        ]
        for _ in range(2):
            result = await self.draft()
            self.assertEqual(result.output.scenario_paths, self.graph.scenario_paths)
        self.assertCountEqual(
            [r.response_schema for r in self.calls],
            [FlowOutline, FlowPart, FlowPart, PathCorrections],
        )
        (retry,) = [r for r in self.calls if r.recovery]
        self.assertIn("STEP-990", retry.messages[-1].text)
        self.assertIn(self.cases[0], retry.sources[0].content)
        self.assertNotIn(self.cases[1], retry.sources[0].content)

    async def test_path_patch_cannot_replace_a_valid_sibling(self):
        bad = self.parts[0].model_copy(deep=True)
        bad.scenario_paths[0].result_step_ids = ["STEP-990"]
        self.replies = [
            bad,
            PathCorrections(scenario_paths=self.parts[0].scenario_paths[:2]),
        ]
        result = await self.draft()
        self.assertEqual(result.output.scenario_paths, self.graph.scenario_paths)
        self.assertEqual([r.response_schema for r in self.calls].count(FlowPart), 3)

    async def test_retries_only_failed_writer_and_caches_validated_result(self):
        for category in ("schema", "truncated"):
            with self.subTest(category=category):
                self.calls.clear()
                self.storage = MemoryArtifactStorage()
                self.replies = [
                    StructuredResponseError(
                        FlowPart, category, "Invalid", raw="private text"
                    )
                ]
                for _ in range(2):
                    self.assertEqual(
                        (await self.draft()).output.steps, self.graph.steps
                    )
                self.assertCountEqual(
                    [r.response_schema for r in self.calls],
                    [FlowOutline, FlowPart, FlowPart, FlowPart],
                )
                (retry,) = [r for r in self.calls if r.recovery]
                self.assertIs(retry.response_schema, FlowPart)
                self.assertEqual(retry.sources, self.calls[1].sources)
                self.assertIn(category, retry.messages[-1].text)
                self.assertNotIn("private text", retry.messages[-1].text)

    async def test_cached_writers_revalidate_without_rewriting_checkpoints(self):
        original = await self.draft()
        self.calls.clear()
        with patch.object(self.storage, "save", wraps=self.storage.save) as save:
            self.assertEqual((await self.draft()).output, original.output)
            save.assert_not_awaited()
        self.assertFalse(self.calls)

    def link_cases(self, writer, cases, step_id):
        self.parts[writer] = FlowPart.model_validate(
            {
                **self.parts[writer].model_dump(),
                "scenario_links": [
                    {"scenario_id": case, "step_id": step_id} for case in cases
                ],
            }
        )

    async def test_writer_can_cite_a_shared_action_for_its_own_cases(self):
        self.outline.steps[1].requirement_ids = ["REQ-001"]
        self.link_cases(1, self.cases[17:], "STEP-001")
        graph = (await self.draft()).output
        check_route_plan(graph, set(self.cases))
        self.assertEqual(graph.steps[0].requirement_ids, ["REQ-001", "REQ-002"])
        self.assertEqual(self.outline.steps[0].requirement_ids, ["REQ-001"])
        self.assertEqual(graph.scenario_paths, self.graph.scenario_paths)
        self.calls.clear()
        self.assertEqual((await self.draft()).output, graph)
        self.assertFalse(self.calls)

    async def test_shared_action_does_not_silently_cover_a_missing_case(self):
        self.outline.steps[1].requirement_ids = ["REQ-001"]
        # The other writer cannot supply the missing case's evidence.
        self.link_cases(1, self.cases[17:-1], "STEP-001")
        self.link_cases(0, [self.cases[-1]], "STEP-001")
        graph = (await self.draft()).output
        with self.assertRaises(RoutePlanError) as failure:
            check_route_plan(graph, set(self.cases))
        self.assertIn(self.cases[-1], failure.exception.path_ids)

    def shared_action_gap(self):
        self.outline.steps[1].requirement_ids = ["REQ-001"]
        baseline = self.request.sources[0]
        self.request = replace(
            self.request,
            sources=(
                replace(
                    baseline,
                    content="# Requirement Story Baseline\n" + baseline.content,
                ),
            ),
        )
        self.link_cases(1, self.cases[17:-1], "STEP-001")

    async def test_only_architecture_uses_high_effort_for_sectioned_flow(self):
        self.shared_action_gap()
        full_instruction = load_agent_prompt(AgentPromptName.DATA_FLOW)
        self.request = replace(
            self.request, thinking_level="high", system_instruction=full_instruction
        )
        self.enterContext(
            patch.object(gemini_config, "GEMINI_DESIGN_THINKING_LEVEL", "medium")
        )
        self.replies = [
            self.parts[0],
            ScenarioLinks(
                scenario_links=[dict(scenario_id=self.cases[-1], step_id="STEP-001")]
            ),
        ]
        await self.draft()
        planner = self.calls[0]
        self.assertLess(len(planner.system_instruction), len(full_instruction))
        self.assertIn(
            load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT),
            planner.system_instruction,
        )
        self.assertEqual(planner.first_frame_retry.thinking_level, "medium")
        for section in (r for r in self.calls if r.response_schema is FlowPart):
            self.assertLess(len(section.system_instruction), len(full_instruction))
            self.assertIn("record_writes", section.system_instruction)
            self.assertIn(
                load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT),
                section.system_instruction,
            )
        self.assertTrue(all(call.first_frame_retry is None for call in self.calls[1:]))
        self.assertCountEqual(
            [(r.response_schema, r.thinking_level) for r in self.calls],
            [
                (FlowOutline, "high"),
                (FlowPart, "medium"),
                (FlowPart, "medium"),
                (ScenarioLinks, "medium"),
            ],
        )

    async def test_omitted_shared_actions_are_repaired_once_without_rewriting_paths(
        self,
    ):
        self.shared_action_gap()
        self.replies = [
            self.parts[0],
            {
                "scenario_links": [
                    {"scenario_id": self.cases[-1], "step_id": "STEP-001"}
                ]
            },
        ]
        for _ in range(2):
            graph = (await self.draft()).output
            check_route_plan(graph, set(self.cases))
            self.assertEqual(graph.scenario_paths, self.graph.scenario_paths)
        self.assertEqual(len(self.calls), 4)
        retry = self.calls[-1]
        self.assertIs(retry.response_schema, ScenarioLinks)
        self.assertTrue(retry.recovery)
        self.assertIn(self.cases[-1], retry.sources[0].content)
        self.assertNotIn(self.cases[0], retry.sources[0].content)

    async def test_link_repair_cannot_add_an_unrelated_authority(self):
        self.shared_action_gap()
        self.replies = [
            self.parts[0],
            {
                "scenario_links": [
                    {"scenario_id": self.cases[-1], "step_id": "STEP-002"}
                ]
            },
        ]
        graph = (await self.draft()).output
        with self.assertRaises(RoutePlanError):
            check_route_plan(graph, set(self.cases))
        self.assertEqual(graph.steps[0].requirement_ids, ["REQ-001"])
        self.assertEqual(graph.steps[1].requirement_ids, ["REQ-001"])

    async def test_partial_link_repair_cannot_cover_an_unreviewed_case(self):
        self.shared_action_gap()
        self.link_cases(1, self.cases[17:-2], "STEP-001")
        self.replies = [
            self.parts[0],
            {
                "scenario_links": [
                    {"scenario_id": self.cases[-1], "step_id": "STEP-001"}
                ]
            },
        ]
        graph = (await self.draft()).output
        with self.assertRaises(RoutePlanError):
            check_route_plan(graph, set(self.cases))
        self.assertEqual(graph.steps[0].requirement_ids, ["REQ-001"])

    async def test_exits_cannot_supply_missing_action_links(self):
        self.outline.steps[1].requirement_ids = ["REQ-001"]
        self.link_cases(1, self.cases[17:], "STEP-002")
        graph = (await self.draft()).output
        with self.assertRaises(RoutePlanError):
            check_route_plan(graph, set(self.cases))

    async def test_redundant_links_do_not_change_a_covered_run(self):
        self.link_cases(1, self.cases[17:], "STEP-001")
        self.assertEqual((await self.draft()).output.steps, self.graph.steps)

    async def test_invalid_cached_citation_redrafts_and_saves_only_owner(self):
        original = await self.draft()
        self.calls.clear()
        bad = self.parts[0].model_copy(deep=True)
        bad.steps[0].evidence[0].artifact_id = uuid4()
        key = next(
            k
            for k, value in self.storage.values.items()
            if json.loads(value) == self.parts[0].model_dump(mode="json")
        )
        self.storage.values[key] = bad.model_dump_json().encode()
        with patch.object(self.storage, "save", wraps=self.storage.save) as save:
            self.assertEqual((await self.draft()).output, original.output)
            self.assertEqual((await self.draft()).output, original.output)
            save.assert_awaited_once()
            self.assertEqual(save.await_args.kwargs["object_key"], key)
        (retry,) = self.calls
        self.assertIs(retry.response_schema, FlowPart)
        self.assertTrue(retry.recovery)
        self.assertIn("STEP-001 cites unavailable evidence", retry.messages[-1].text)

    async def test_timeout_during_route_repair_keeps_the_planner_result(self):
        target = self.outline.required_views[0]
        target.kind = "journey"
        target.required_branches = [
            DataFlowBranchReference(from_step_id="STEP-001", condition="Wrong")
        ]
        edge = self.outline.steps[0].transitions[0]
        self.replies = [
            ProviderUnavailableError("provider_timeout"),
            OutlineRepair(
                edits=[],
                selections=[
                    dict(
                        label=target.label,
                        required_branches=[
                            dict(from_step_id="STEP-001", condition=edge.condition)
                        ],
                    )
                ],
            ),
        ]
        with self.assertRaises(ProviderUnavailableError) as failed:
            await self.draft()
        self.assertEqual(failed.exception.error_code, "provider_timeout")
        self.assertEqual(
            [r.response_schema for r in self.calls], [FlowOutline, OutlineRepair]
        )
        result = (await self.draft()).output
        self.assertEqual(
            result.required_views[0].required_branches[0].condition, edge.condition
        )
        self.assertEqual(result.steps, self.graph.steps)
        self.assertEqual((await self.draft()).output, result)
        self.assertEqual(
            [r.response_schema for r in self.calls],
            [FlowOutline, OutlineRepair, OutlineRepair, FlowPart, FlowPart],
        )
        self.assertEqual(self.calls[1], self.calls[2])

    async def test_bad_citation_is_corrected_in_its_section(self):
        bad = self.parts[0].model_copy(deep=True)
        bad.steps[0].evidence[0].artifact_id = uuid4()
        self.replies = [bad]
        self.assertEqual((await self.draft()).output.steps, self.graph.steps)
        (retry,) = [r for r in self.calls if r.recovery]
        self.assertIn("STEP-001 cites unavailable evidence", retry.messages[-1].text)

    async def test_transport_failure_does_not_trigger_writer_retry(self):
        self.replies = [ProviderUnavailableError("provider_timeout")]
        with self.assertRaises(ProviderUnavailableError) as failed:
            await self.draft()
        self.assertEqual(failed.exception.error_code, "provider_timeout")
        self.assertFalse(any(r.recovery for r in self.calls))

    async def test_exhausted_writer_stops_the_outer_generation_loop(self):
        self.replies = [
            StructuredResponseError(FlowPart, "schema", "Invalid") for _ in range(2)
        ]
        final = self.replies[-1]
        source = self.request.sources[0]
        evidence = DataDesignEvidence(
            uuid4(),
            ArtifactClassification.INTERNAL,
            "fingerprint",
            (EvidenceItem(source.artifact_id, uuid4(), "hash", source),),
            None,
            (),
            None,
        )
        with self.assertRaises(StructuredResponseError) as failed:
            await DataDesignGenerationService._draft(
                self.provider,
                self.request,
                evidence,
                FLOW_SPEC,
                {"REQ-001", "REQ-002"},
                (),
                None,
                None,
                scenario_ids=set(self.cases),
            )
        self.assertIs(failed.exception, final)
        self.assertTrue(final.retry_stopped)
        self.assertEqual(sum(r.response_schema is FlowOutline for r in self.calls), 1)
        self.assertEqual(sum(r.recovery for r in self.calls), 1)

    async def test_invalid_branch_repaired_before_writers_without_rewriting_edges(self):
        target = self.outline.required_views[0]
        target.kind = "journey"
        target.required_branches = [
            DataFlowBranchReference(from_step_id="STEP-001", condition="Wrong")
        ]
        edge = self.outline.steps[0].transitions[0]
        self.replies = [
            OutlineRepair(
                edits=[
                    dict(
                        step_id="STEP-001",
                        kind="action",
                        transitions=[edge.model_copy(update={"condition": "Wrong"})],
                    )
                ],
            ),
            OutlineRepair(
                edits=[],
                selections=[
                    dict(
                        label=target.label,
                        required_branches=[
                            dict(from_step_id="STEP-001", condition=edge.condition)
                        ],
                    )
                ],
            ),
        ]
        result = (await self.draft()).output
        self.assertEqual(
            [r.response_schema for r in self.calls],
            [FlowOutline, OutlineRepair, OutlineRepair, FlowPart, FlowPart],
        )
        self.assertIn("exact branch at STEP-001", self.calls[1].messages[-1].text)
        self.assertIn("Keep existing transitions", self.calls[2].messages[-1].text)
        self.assertEqual(result.steps, self.graph.steps)
        self.assertEqual(
            result.required_views[0].required_branches[0].condition, edge.condition
        )
        self.assertEqual(target.required_branches[0].condition, "Wrong")
