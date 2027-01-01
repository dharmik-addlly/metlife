"""Recover a single flow writer without repeating the shared plan."""

import asyncio
import json
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID, uuid4

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.agents.runtime.model_deadlines import stream_watch
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    parse_response,
)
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
    _compact_flow,
    complete_scenario_owners,
    draft_sections,
)
from core.v1.services.data_design.flow_outline import CompactFlowOutline
from core.v1.services.data_design.flow_part import CompactFlowPart
from core.v1.services.data_design.flow_views import RoutePlanError, check_route_plan
from core.v1.services.data_design.generation import DataDesignGenerationService
from core.v1.services.data_design.model_inventory import MappingInventory
from core.v1.services.data_design.rendering import DataDesignValidationError
from core.v1.services.data_design.schemas import DataFlowBranchReference, DataFlowDesign
from core.v1.services.data_design.specs import FLOW_SPEC
from core.v1.services.requirements.scenario_evidence import authority_index
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
)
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
            if self.cases[-1] in request.messages[-1].text:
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

    def test_compact_eligibility_combines_case_count_and_source_bytes(self):
        keys = [f"REQ-001-SC-{i:02}" for i in range(1, 65)]
        source = self.request.sources[0]
        large = replace(self.request, sources=(replace(source, content="é" * 1024),))
        with patch.object(gemini_config, "GEMINI_EVIDENCE_CHUNK_BYTES", 2048):
            self.assertFalse(_compact_flow(large, set(keys[:32])))
            self.assertTrue(_compact_flow(large, set(keys[:33])))
            self.assertFalse(_compact_flow(self.request, set(keys[:63])))
            self.assertTrue(_compact_flow(self.request, set(keys)))
            cases = set(keys[:43])
            self.assertFalse(_compact_flow(replace(large, recovery=True), cases))
            self.assertFalse(
                _compact_flow(replace(large, revision_binding=("id", "hash")), cases)
            )
            self.assertFalse(_compact_flow(large, cases | {"legacy-case"}))

    async def test_large_outline_preserves_graph_and_reuses_canonical_checkpoint(self):
        extra = [f"REQ-003-SC-{i:02}" for i in range(1, 31)]
        cases = set(self.cases + extra)
        expected = self.outline.model_dump()
        expected["non_flow_scenarios"] = [
            {"scenario_id": key, "reason": "External delivery check."} for key in extra
        ]
        expected = FlowOutline.model_validate(expected)
        wire = {
            "start": 1,
            "steps": [
                {
                    "id": int(step.step_id[5:]),
                    "name": step.name,
                    "kind": step.kind,
                    "owners": step.requirement_ids,
                    "edges": [
                        {"to": int(edge.to_step_id[5:]), "when": edge.condition}
                        for edge in step.transitions
                    ],
                }
                for step in expected.steps
            ],
            "sections": [
                {
                    "steps": [int(step[5:]) for step in section.step_ids],
                    "cases": [
                        key[4:].replace("-SC-", ".") for key in section.scenario_ids
                    ],
                }
                for section in expected.sections
            ],
            "views": [
                {
                    "label": view.label,
                    "kind": view.kind,
                    "steps": [int(key[5:]) for key in view.required_step_ids],
                    "branches": [
                        {"step": int(branch.from_step_id[5:]), "when": branch.condition}
                        for branch in view.required_branches
                    ],
                }
                for view in expected.required_views
            ],
            "excluded": [
                {
                    "case": entry.scenario_id[4:].replace("-SC-", "."),
                    "reason": entry.reason,
                }
                for entry in expected.non_flow_scenarios
            ],
            "non_data_requirements": [],
            "unresolved_questions": expected.unresolved_questions,
        }
        parsed = parse_response(json.dumps(wire), CompactFlowOutline)
        self.assertEqual(FlowOutline.model_validate(parsed.model_dump()), expected)

        async def generate(request):
            if request.response_schema is CompactFlowOutline:
                self.calls.append(request)
                return _agent_result(parsed, "o")
            return await self.generate(request)

        self.provider.generate = generate
        for _ in range(2):
            result = await draft_sections(
                self.provider, self.request, cases, self.storage, "scope"
            )
            self.assertEqual(
                result.output.non_flow_scenarios, expected.non_flow_scenarios
            )
        self.assertEqual(
            [r.response_schema for r in self.calls],
            [CompactFlowOutline, FlowPart, FlowPart],
        )
        self.assertTrue(
            any(
                json.loads(data) == expected.model_dump()
                for data in self.storage.values.values()
            )
        )

        permissions = dict(
            wire,
            guards=[
                {
                    "decision": 1,
                    "allow": "Explicitly approved",
                    "also": ["Supervisor approved"],
                    "write": 2,
                }
            ],
            authority=[{"case": "0001.007", "resolution": "approved_role", "grant": 4}],
            creations=[{"step": 2, "entity": "ENT-002"}],
        )
        full = FlowOutline.model_validate(
            parse_response(json.dumps(permissions), CompactFlowOutline).model_dump()
        )
        self.assertEqual(
            full.write_guards[0].model_dump(),
            dict(
                decision_step_id="STEP-001",
                allowed_condition="Explicitly approved",
                other_allowed_conditions=["Supervisor approved"],
                write_step_id="STEP-002",
            ),
        )
        self.assertEqual(
            full.authority_checks[0].model_dump(),
            dict(scenario_id="REQ-0001-SC-007", resolution="approved_role", grant=4),
        )
        self.assertEqual(
            full.creations[0].model_dump(),
            dict(step_id="STEP-002", entity_id="ENT-002"),
        )
        for invalid in (
            dict(wire, start=True),
            dict(wire, start=1000),
            dict(wire, excluded=[{"case": "3.7", "reason": "External"}]),
        ):
            with self.assertRaises(StructuredResponseError):
                parse_response(json.dumps(invalid), CompactFlowOutline)

    async def test_large_outline_uses_existing_correction_for_invalid_wire(self):
        cases = self.cases + [f"REQ-003-SC-{i:02}" for i in range(1, 31)]
        self.outline = FlowOutline.model_validate(
            dict(
                self.outline.model_dump(),
                non_flow_scenarios=[
                    {"scenario_id": key, "reason": "External check."}
                    for key in cases[34:]
                ],
            )
        )

        self.request = replace(
            self.request,
            system_instruction=load_agent_prompt(AgentPromptName.DATA_FLOW),
            thinking_level="high",
        )
        invalid = StructuredResponseError(
            CompactFlowOutline, "schema", "Invalid references."
        )

        async def generate(request):
            if request.response_schema is CompactFlowOutline:
                self.calls.append(request)
                raise invalid
            return await self.generate(request)

        self.provider.generate = generate
        await draft_sections(
            self.provider, self.request, set(cases), self.storage, "scope"
        )
        self.assertEqual(
            [r.response_schema for r in self.calls],
            [CompactFlowOutline, FlowOutline, FlowPart, FlowPart],
        )
        self.assertEqual(self.calls[0].thinking_level, "high")
        self.assertEqual(
            [call.thinking_level for call in self.calls[2:]], ["high", "high"]
        )
        self.assertEqual(self.calls[1].thinking_level, "high")
        self.assertTrue(self.calls[1].recovery)

        invalid.retry_stopped = True
        self.calls.clear()
        with self.assertRaises(StructuredResponseError):
            await draft_sections(self.provider, self.request, set(cases), None, None)
        self.assertEqual([r.response_schema for r in self.calls], [CompactFlowOutline])

    def large_section(self):
        """The 43-case workflow qualifies for compact responses by source size."""
        source = self.request.sources[0]
        extra = [f"REQ-003-SC-{i:02}" for i in range(1, 10)]
        content = (
            source.content
            + "## REQ-003 · Delivery\n"
            + "".join(f"### {case} · Verify delivery\n" for case in extra)
        )
        self.request = replace(
            self.request,
            sources=(replace(source, content=content + "Evidence. " * 5000),),
        )
        cases = set(self.cases + extra)
        self.outline = FlowOutline.model_validate(
            dict(
                self.outline.model_dump(),
                non_flow_scenarios=[
                    {"scenario_id": key, "reason": "External check."} for key in extra
                ],
            )
        )
        extra_step = self.outline.steps[0].model_copy(deep=True)
        extra_step.step_id = "STEP-003"
        self.outline.steps[0].transitions[0].to_step_id = extra_step.step_id
        self.outline.steps.append(extra_step)
        self.outline.sections[0].step_ids.append(extra_step.step_id)
        detail = (
            self.parts[0].steps[0].model_copy(update={"step_id": extra_step.step_id})
        )
        self.parts[0].steps.append(detail)
        return cases

    async def test_silent_compact_writer_retries_only_its_section_at_medium(self):
        cases = self.large_section()
        self.request = replace(
            self.request,
            system_instruction=load_agent_prompt(AgentPromptName.DATA_FLOW),
            thinking_level="high",
        )
        section_calls = []

        async def generate(request):
            if request.response_schema is CompactFlowOutline:
                return _agent_result(self.outline, "outline")
            if request.response_schema is not CompactFlowPart:
                return await self.generate(request)
            section_calls.append(request)
            if len(section_calls) == 1:
                async with stream_watch():
                    await asyncio.Event().wait()
            output = CompactFlowPart.model_validate(
                dict(
                    steps=[
                        dict(
                            id=key,
                            actor="System",
                            description="Read consent",
                            inputs=[],
                            outputs=[],
                            rules=[],
                            failures=[],
                            evidence=[dict(source=1, at="REQ-001")],
                        )
                        for key in (1, 3)
                    ],
                    paths=[
                        dict(case=case[4:].replace("-SC-", "."), start=1, ends=[2])
                        for case in self.outline.sections[0].scenario_ids
                    ],
                    questions=[],
                )
            )
            return _agent_result(output, "part")

        self.provider.generate = generate
        journal = WorkflowObservations()
        provider = ObservedProvider(self.provider, journal)
        with (
            patch.object(agent_run_config, "AIAE_MODEL_FIRST_RESPONSE_SECONDS", 0.02),
            patch("core.v1.services.agents.runtime.model_work.uniform", return_value=0),
        ):
            for _ in range(2):
                result = await draft_sections(
                    provider, self.request, cases, self.storage, "scope"
                )
                self.assertEqual(
                    result.output.scenario_paths, self.graph.scenario_paths
                )
        first, retry = section_calls
        self.assertEqual(
            (first.thinking_level, retry.thinking_level), ("high", "medium")
        )
        self.assertEqual(first.sources, retry.sources)
        self.assertEqual(first.messages, retry.messages)
        self.assertLess(retry.timeout_seconds, first.timeout_seconds)
        self.assertEqual([r.response_schema for r in self.calls], [FlowPart])
        stalled, resumed = [r for r in journal.rows if r["step"] == "CompactFlowPart"]
        self.assertEqual(stalled["timeout_origin"], "first_frame")
        self.assertEqual(stalled["input_hash"], resumed["input_hash"])
        self.assertFalse(resumed["repeated_input"])
        self.assertEqual(resumed["transport_attempt"], 2)

    async def test_large_section_resumes_old_checkpoints_and_recovers_only_its_writer(
        self,
    ):
        cases = self.large_section()

        async def draft():
            return await draft_sections(
                self.provider, self.request, cases, self.storage, "scope"
            )

        # Seed the exact canonical working copies used before the compact wire format.
        with patch(
            "core.v1.services.data_design.flow_draft._compact_flow", return_value=False
        ):
            original = await draft()
        self.calls.clear()
        self.assertEqual((await draft()).output, original.output)
        self.assertFalse(self.calls)
        owner_key = next(
            k
            for k, data in self.storage.values.items()
            if json.loads(data) == self.parts[0].model_dump(mode="json")
        )
        saved = self.storage.values.pop(owner_key)

        async def invalid_reference(req):
            if req.response_schema is CompactFlowPart:
                self.calls.append(req)
                raw = dict(
                    steps=[
                        dict(
                            id=1,
                            actor=None,
                            description="Read",
                            inputs=[],
                            outputs=[],
                            rules=[],
                            failures=[],
                            evidence=[dict(source=2, at="REQ-001")],
                        )
                    ],
                    paths=[],
                    questions=[],
                )
                return _agent_result(CompactFlowPart.model_validate(raw), "compact")
            return await self.generate(req)

        self.provider.generate = invalid_reference
        self.assertEqual((await draft()).output, original.output)
        self.assertEqual((await draft()).output, original.output)
        self.assertEqual(self.storage.values[owner_key], saved)
        self.assertEqual(
            [r.response_schema for r in self.calls], [CompactFlowPart, FlowPart]
        )
        first, retry = self.calls
        self.assertEqual(retry.sources, first.sources)
        self.assertTrue(retry.recovery)
        self.assertIn(
            "Cite an artifact supplied to this section", retry.messages[-1].text
        )

        del self.storage.values[owner_key]
        self.calls.clear()
        self.replies = [StructuredResponseError(FlowPart, "truncated", "Incomplete")]
        with (
            patch.object(gemini_config, "GEMINI_FLOW_SPLIT_SCENARIOS", 32),
            self.assertRaises(StructuredResponseError) as failed,
        ):
            await draft()
        self.assertTrue(failed.exception.retry_stopped)
        self.assertEqual(
            [r.response_schema for r in self.calls], [CompactFlowPart, FlowPart]
        )
        self.assertNotIn(owner_key, self.storage.values)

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
            baseline = next(
                s for s in req.sources if s.category == "requirement_baseline"
            )
            self.assertEqual(
                '"approved_role"' in req.messages[-1].text,
                self.cases[0] in baseline.content,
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

    async def test_path_preflight_checks_only_suspect_routes_and_reuses_result(self):
        source = self.request.sources[0]
        key = self.cases[0]
        baseline = source.content.replace(
            f"### {key} · Check consent\n",
            f"### {key} · Check consent\n\n"
            "- **Coverage status:** covered\n"
            "- **Coverage rationale:** Explicit permission test.\n"
            "- **Given:** A reviewer and a manager.\n"
            "- **When:** The manager assigns a review and the reviewer attempts it.\n"
            "- **Then:** The reviewer is denied access.\n\n",
        )
        self.request = replace(
            self.request, sources=(replace(source, content=baseline),)
        )
        decision = self.outline.steps[0]
        decision.kind = "decision"
        decision.transitions.append(
            decision.transitions[0].model_copy(
                update={"condition": "Unauthorized", "to_step_id": "STEP-003"}
            )
        )
        self.outline.steps.append(
            self.outline.steps[1].model_copy(
                update={"step_id": "STEP-003", "name": "Access denied"}
            )
        )
        self.outline.sections[1].step_ids.append("STEP-003")
        self.parts[1].steps.append(
            self.parts[1].steps[0].model_copy(update={"step_id": "STEP-003"})
        )
        bad = self.parts[0].model_copy(deep=True)
        bad.scenario_paths[0].result_step_ids = ["STEP-001"]
        # Use a separate entry so the decision is reachable but is not the trigger.
        entry = self.outline.steps[0].model_copy(
            update={
                "step_id": "STEP-004",
                "kind": "action",
                "transitions": [
                    decision.transitions[0].model_copy(
                        update={"to_step_id": "STEP-001"}
                    )
                ],
            }
        )
        self.outline.steps.append(entry)
        self.outline.start_step_id = entry.step_id
        self.outline.sections[1].step_ids.append(entry.step_id)
        self.parts[1].steps.append(
            self.parts[0].steps[0].model_copy(update={"step_id": entry.step_id})
        )
        bad.scenario_paths[0].trigger_step_id = entry.step_id
        fixed = bad.scenario_paths[0].model_copy(
            update={"required_step_ids": ["STEP-001"], "result_step_ids": ["STEP-003"]}
        )
        self.replies = [bad, PathCorrections(scenario_paths=[fixed])]
        result = await self.draft()
        self.assertEqual(result.output.scenario_paths[0], fixed)
        self.assertEqual(
            result.output.scenario_paths[1:], self.graph.scenario_paths[1:]
        )
        (repair,) = [r for r in self.calls if r.response_schema is PathCorrections]
        self.assertIn("Unauthorized", repair.messages[-1].text)
        self.assertIn("Check the assignment operation", repair.messages[-1].text)
        self.assertIn("Check that the denied operation", repair.messages[-1].text)
        self.assertIn("The reviewer is denied access", repair.sources[0].content)
        self.assertNotIn(self.cases[1], repair.messages[-1].text)
        self.calls.clear()
        self.assertEqual((await self.draft()).output, result.output)
        self.assertEqual(self.calls, [])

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

    async def test_second_writer_can_repair_only_the_remaining_invalid_route(self):
        bad = self.parts[0].model_copy(deep=True)
        bad.scenario_paths[0].result_step_ids = ["STEP-990"]
        reply = self.parts[0].model_copy(deep=True)
        reply.scenario_paths[1].trigger_step_id = "STEP-999"
        self.replies = [
            bad,
            PathCorrections(scenario_paths=self.parts[0].scenario_paths[:2]),
            reply,
            PathCorrections(scenario_paths=[self.parts[0].scenario_paths[1]]),
        ]
        result = await self.draft()
        self.assertEqual(result.output.scenario_paths, self.graph.scenario_paths)
        self.assertEqual(result.output.steps, self.graph.steps)
        self.assertEqual(
            sum(r.response_schema is PathCorrections for r in self.calls), 2
        )
        retry = [r for r in self.calls if r.response_schema is PathCorrections][-1]
        self.assertIn(self.cases[1], retry.messages[-1].text)
        self.assertNotIn(self.cases[0], retry.messages[-1].text)
        self.calls.clear()
        self.assertEqual((await self.draft()).output, result.output)
        self.assertEqual(self.calls, [])

    async def test_retry_resumes_only_the_unfinished_path_patch(self):
        bad = self.parts[0].model_copy(deep=True)
        bad.scenario_paths[0].result_step_ids = ["STEP-990"]
        invalid = PathCorrections(scenario_paths=self.parts[0].scenario_paths[:2])
        self.replies = [bad, invalid, bad, invalid]
        with self.assertRaises(DataDesignValidationError):
            await self.draft()
        self.calls.clear()
        self.replies = [
            PathCorrections(scenario_paths=[self.parts[0].scenario_paths[0]])
        ]
        graph = (await self.draft()).output
        self.assertEqual(graph.scenario_paths, self.graph.scenario_paths)
        self.assertEqual([r.response_schema for r in self.calls], [PathCorrections])
        self.calls.clear()
        self.assertEqual((await self.draft()).output, graph)
        self.assertEqual(self.calls, [])

    async def test_repair_with_prerequisite_scenarios_keeps_linked_evidence(self):
        baseline = self.request.sources[0]
        self.request = replace(
            self.request,
            sources=(
                replace(
                    baseline,
                    content=baseline.content.replace(
                        "## REQ-001 · Contact\n",
                        "## REQ-001 · Contact\nDepends on REQ-002.\n",
                    ),
                ),
            ),
        )
        bad = self.parts[0].model_copy(deep=True)
        bad.scenario_paths[0].result_step_ids = ["STEP-990"]
        self.replies = [
            bad,
            PathCorrections(scenario_paths=[self.parts[0].scenario_paths[0]]),
        ]
        result = await self.draft()
        self.assertEqual(result.output.scenario_paths, self.graph.scenario_paths)
        (retry,) = [r for r in self.calls if r.response_schema is PathCorrections]
        self.assertIn("Depends on REQ-002", retry.sources[0].content)
        self.assertIn(self.cases[0], retry.sources[0].content)
        self.assertIn(self.cases[-1], retry.sources[0].content)
        self.assertNotIn(self.cases[1], retry.messages[-1].text)

    def test_approved_scenario_citations_restore_only_the_named_route_owner(self):
        source = self.request.sources[0]
        case = self.cases[0]
        graph = self.graph.model_copy(deep=True)
        step = graph.steps[0]
        step.requirement_ids = ["REQ-002"]
        citation = step.evidence[0]
        citation.locator = f"REQ-001 -> Acceptance scenarios -> {case}"
        original = graph.model_dump_json()
        repaired = complete_scenario_owners(graph, (source,))
        self.assertEqual(repaired.steps[0].requirement_ids, ["REQ-001", "REQ-002"])
        self.assertEqual(graph.model_dump_json(), original)
        self.assertIs(complete_scenario_owners(repaired, (source,)), repaired)
        for locator in (
            "REQ-002 -> Acceptance scenarios -> REQ-001-SC-01",
            "REQ-001 -> Acceptance scenarios -> REQ-001-SC-999",
            "REQ-001 -> Acceptance scenarios -> REQ-001-SC-01 and REQ-001-SC-02",
            "REQ-001",
        ):
            citation.locator = locator
            self.assertIs(complete_scenario_owners(graph, (source,)), graph)
        citation.locator = case
        self.assertIs(complete_scenario_owners(graph, (source, source)), graph)
        citation.artifact_id = uuid4()
        self.assertIs(complete_scenario_owners(graph, (source,)), graph)

    async def test_actor_labels_are_recovered_from_reachable_approved_citations(self):
        for i, step in enumerate(self.outline.steps):
            details = self.parts[i].steps[0]
            step.requirement_ids = [details.actor]
            details.evidence[0].artifact_id = self.request.sources[0].artifact_id
            details.evidence[0].locator = f"## REQ-{i + 1:03} · Contact"
        graph = (await self.draft()).output
        self.assertEqual(graph.steps[0].requirement_ids, ["REQ-001"])
        self.assertEqual(graph.steps[1].requirement_ids, ["REQ-002"])
        self.assertEqual(graph.steps[0].actor, self.parts[0].steps[0].actor)
        check_route_plan(graph, set(self.cases))
        self.calls.clear()
        self.assertEqual((await self.draft()).output, graph)
        self.assertFalse(self.calls)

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

    async def test_larger_section_starts_first_and_keeps_outline_order_on_resume(self):
        case = self.cases.pop(0)
        self.outline.sections[0].scenario_ids.remove(case)
        self.parts[0].scenario_paths.pop(0)
        self.parts[0].unresolved_questions = ["First section question?"]
        self.parts[1].unresolved_questions = ["Second section question?"]
        baseline = self.request.sources[0]
        content = baseline.content.replace(f"### {case} · Check consent\n", "")
        self.request = replace(
            self.request, sources=(replace(baseline, content=content),)
        )
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 1):
            result = await self.draft()
            writers = [req for req in self.calls if req.response_schema is FlowPart]
            self.assertEqual(len(writers), 2)
            self.assertIn(self.cases[-1], writers[0].sources[0].content)
            self.assertNotIn(self.cases[-1], writers[1].sources[0].content)
            self.assertEqual(
                [path.scenario_id for path in result.output.scenario_paths], self.cases
            )
            self.assertEqual(
                result.output.unresolved_questions[-2:],
                ["First section question?", "Second section question?"],
            )
            self.calls.clear()
            resumed = await self.draft()
            self.assertEqual(resumed.output, result.output)
            self.assertEqual(resumed.response_hash, result.response_hash)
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

    async def test_fresh_sectioned_flow_uses_high_effort_from_the_start(self):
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
        self.assertEqual(planner.first_frame_retry.sources, planner.sources)
        for section in (r for r in self.calls if r.response_schema is FlowPart):
            self.assertLess(len(section.system_instruction), len(full_instruction))
            self.assertIn("record_writes", section.system_instruction)
            self.assertIn(
                load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT),
                section.system_instruction,
            )
            self.assertEqual(section.first_frame_retry.thinking_level, "medium")
            self.assertEqual(section.first_frame_retry.sources, section.sources)
        self.assertIsNone(self.calls[-1].first_frame_retry)
        self.assertCountEqual(
            [(r.response_schema, r.thinking_level) for r in self.calls],
            [
                (FlowOutline, "high"),
                (FlowPart, "high"),
                (FlowPart, "high"),
                (ScenarioLinks, gemini_config.GEMINI_REVIEW_THINKING_LEVEL),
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

    async def test_exhausted_silent_writer_identifies_the_section(self):
        error = ProviderUnavailableError("provider_timeout")
        error.first_frame_timeout = error.retry_stopped = True
        self.replies = [error]
        with self.assertRaisesRegex(
            ProviderUnavailableError, "Data Flow section 1 of 2"
        ):
            await self.draft()
        self.assertTrue(error.retry_stopped)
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
        with (
            patch.object(gemini_config, "GEMINI_FLOW_SPLIT_SCENARIOS", 32),
            self.assertRaises(StructuredResponseError) as failed,
        ):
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

    def test_balance_sections_splits_oversized_sections_within_concurrency_limit(self):
        from core.v1.services.data_design.flow_draft import _balance_sections
        from core.v1.services.data_design.flow_outline import FlowSection

        sizes = [(14, 28), (13, 16), (16, 38), (13, 25), (8, 20), (6, 12)]
        step_num = 1
        case_num = 1
        steps = []
        sections = []
        for req_idx, (n_steps, n_cases) in enumerate(sizes, 1):
            sec_steps = []
            for _ in range(n_steps):
                sid = f"STEP-{step_num:03d}"
                step_num += 1
                sec_steps.append(sid)
                steps.append(
                    PlannedStep(
                        step_id=sid,
                        name=f"Step {sid}",
                        kind="outcome",
                        requirement_ids=[f"REQ-{req_idx:03d}"],
                        transitions=[],
                    )
                )
            sec_cases = [
                f"REQ-{req_idx:03d}-SC-{i:02d}"
                for i in range(case_num, case_num + n_cases)
            ]
            case_num += n_cases
            sections.append(FlowSection(step_ids=sec_steps, scenario_ids=sec_cases))
        outline = self.outline.model_copy(
            update={"start_step_id": "STEP-001", "steps": steps, "sections": sections}
        )
        balanced = _balance_sections(outline, max_sections=8)
        self.assertEqual(len(balanced.sections), 8)
        all_steps = [s for sec in balanced.sections for s in sec.step_ids]
        orig_steps = [s for sec in outline.sections for s in sec.step_ids]
        self.assertEqual(len(all_steps), len(orig_steps))
        self.assertEqual(set(all_steps), set(orig_steps))
        all_cases = [c for sec in balanced.sections for c in sec.scenario_ids]
        orig_cases = [c for sec in outline.sections for c in sec.scenario_ids]
        self.assertEqual(len(all_cases), len(orig_cases))
        self.assertEqual(set(all_cases), set(orig_cases))
        self.assertLessEqual(max(len(s.step_ids) for s in balanced.sections), 13)
        self.assertLessEqual(max(len(s.scenario_ids) for s in balanced.sections), 25)
        self.assertIs(_balance_sections(outline, max_sections=6), outline)

    async def test_compact_section_stays_compact_on_domain_validation_retry(self):
        extra = PlannedStep(
            step_id="STEP-003",
            name="Finish",
            kind="outcome",
            requirement_ids=["REQ-002"],
            transitions=[],
        )
        self.outline.steps.append(extra)
        self.outline.steps[1].transitions = []
        self.outline.sections[0].step_ids = ["STEP-001", "STEP-002"]
        self.outline.sections[1].step_ids = ["STEP-003"]
        valid_part = CompactFlowPart(
            steps=[
                {
                    "id": i + 1,
                    "actor": None,
                    "description": f"Step {i + 1}",
                    "inputs": [],
                    "outputs": [],
                    "rules": [],
                    "failures": [],
                    "evidence": [
                        {"source": 1, "at": f"line {i + 1}"}
                    ],
                }
                for i in range(2)
            ],
            paths=[
                {
                    "case": key.replace("REQ-", "").replace("-SC-", "."),
                    "start": 1,
                    "via": [],
                    "ends": [2],
                }
                for key in self.outline.sections[0].scenario_ids
            ],
            questions=[],
        )
        second_part = FlowPart(
            steps=[
                StepDetails(
                    step_id="STEP-003",
                    actor=None,
                    description="Step 3",
                    input_ids=[],
                    output_ids=[],
                    rules=[],
                    failure_handling=[],
                    evidence=[
                        {
                            "artifact_id": self.request.sources[0].artifact_id,
                            "locator": "p1",
                        }
                    ],
                )
            ],
            scenario_paths=[
                self.graph.scenario_paths[i + 17]
                for i in range(len(self.outline.sections[1].scenario_ids))
            ],
            unresolved_questions=[],
        )
        bad_domain = valid_part.model_copy(update={"steps": valid_part.steps[:1]})
        calls_by_schema = []

        async def generate(req):
            calls_by_schema.append(req.response_schema)
            if req.response_schema is CompactFlowPart:
                out = (
                    bad_domain
                    if calls_by_schema.count(CompactFlowPart) == 1
                    else valid_part
                )
                return _agent_result(out, "c")
            if req.response_schema is FlowPart:
                return _agent_result(second_part, "f")
            if req.response_schema is FlowOutline:
                return _agent_result(self.outline, "o")
            if req.response_schema is PathCorrections:
                return _agent_result(
                    PathCorrections(
                        scenario_paths=[
                            p.model_copy(
                                update={
                                    "trigger_step_id": "STEP-001",
                                    "result_step_ids": ["STEP-002"],
                                }
                            )
                            for p in second_part.scenario_paths
                        ]
                    ),
                    "p",
                )
            return _agent_result(ScenarioLinks(scenario_links=[]), "s")

        with (
            patch(
                "core.v1.services.data_design.flow_draft._compact_flow",
                return_value=True,
            ),
            patch(
                "core.v1.services.data_design.flow_draft._check_outline",
                return_value=None,
            ),
            patch(
                "core.v1.services.data_design.flow_draft._repair_topology",
                return_value=self.outline,
            ),
        ):
            await draft_sections(
                SimpleNamespace(generate=generate),
                self.request,
                set(self.cases),
                None,
                None,
            )
        self.assertEqual(
            [s for s in calls_by_schema if s is CompactFlowPart],
            [CompactFlowPart, CompactFlowPart],
        )
        self.assertEqual(calls_by_schema.count(FlowPart), 1)
