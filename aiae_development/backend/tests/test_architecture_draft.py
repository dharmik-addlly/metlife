"""Parallel architecture writing keeps all original acceptance checks."""

import asyncio
import json
from dataclasses import replace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.integrations.gemini.schema_compatibility import compact_schema
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.data_design.evidence import pack_rows
from core.v1.services.delivery_stages.architecture_draft import (
    ArchitectureDraft,
    InfrastructureDraft,
    ProductionBindings,
    ServiceUse,
    ViewDraft,
    _size,
    assemble_views,
    draft_architecture,
    view_requests,
)
from core.v1.services.delivery_stages.azure_deployment import SERVICES
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    ArchitectureEvidence,
    ArchitectureRevision,
)
from core.v1.services.delivery_stages.service import architecture_review_subjects
from core.v1.services.delivery_stages.validation import validate_architecture
from core.v1.services.prototype.draft_cache import _generate_candidate, reviewed_draft
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.delivery_stage_results import architecture, azure_architecture
from utils.v1.errors import ProviderUnavailableError


def source(category, data):
    structured = isinstance(data, dict)
    return AISource(
        uuid4(),
        category,
        category,
        "application/json" if structured else "text/markdown",
        json.dumps({"evidence": data}) if structured else data,
    )


def request():
    graph = {
        "steps": {
            "columns": ["step_id", "actor", "transitions", "requirement_ids", "rules"],
            "rows": [["STEP-001", "Operator", [], ["REQ-001"], ["Verify scope."]]],
        },
        "scenario_paths": {"columns": ["scenario_id"], "rows": [["REQ-001-SC-01"]]},
        "unresolved_questions": ["Who owns the queue?"],
    }
    baseline = (
        "## REQ-001 · Review\nKeep this rule.\n"
        "### REQ-001-SC-01 · Positive\n"
        + ("Approved path. " * 4000)
        + "\n### REQ-001-SC-02 · Edge\nKeep this offline condition.\n"
        "- **Exclusions:** No exports.\n"
    )
    return AIRequest(
        load_agent_prompt(AgentPromptName.ARCHITECTURE),
        (
            AIMessage(
                "user",
                "Check assigned owners.",
                decision_records=(("A1", "Who?", "Owners."),),
            ),
        ),
        (
            source("requirement_baseline", baseline),
            source("context_package", "Bounded application."),
            source("data_flow_design", graph),
            source(
                "data_mapping_feasibility",
                {
                    "mappings": [],
                    "target_entities": [],
                    "unmapped_fields": ["Pending owner"],
                },
            ),
            source(
                "entity_relationship_design",
                {
                    "entities": [{"entity_id": "ENT-001", "fields": []}],
                    "data_controls": ["Mask names."],
                    "relationships": [{"source": "ENT-001"}],
                },
            ),
        ),
        ArchitectureDesign,
        "fixture",
        "test",
        "high",
    )


def parts():
    design = azure_architecture()
    first, second = design.views
    base = dict(
        packages=[
            dict(name="shared", purpose="Checks user access.", component_ids=["api"])
        ],
        decisions=["Use approved roles."],
        unresolved_inputs=["Who owns the queue?"],
    )
    infra = InfrastructureDraft(
        title=design.title,
        view=first,
        design_notes=[],
        deployment_override=None,
        services=[
            dict(
                node_id=i.component_ids[0], layer=i.layer, consumers=i.component_ids[1:]
            )
            for i in design.technology_stack
        ],
        **base,
    )
    flow = ViewDraft(view=second, services=[], **base)
    flow.packages[0].component_ids = [second.nodes[0].node_id]
    return {InfrastructureDraft: infra, ViewDraft: flow}


class ArchitectureDraftTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 2)
        )
        self.request = request()
        self.parts = parts()
        self.storage = MemoryArtifactStorage()
        self.required = {"REQ-001"}

    def test_smaller_scopes_share_approved_ids_and_keep_exceptions(self):
        requests = view_requests(self.request, self.required)
        self.assertEqual(len(requests), 2)
        self.assertLess(sum(map(_size, requests)), _size(self.request))
        for r in requests:
            self.assertTrue(compact_schema(r.response_schema))
            self.assertEqual(r.messages, self.request.messages)
            self.assertEqual(
                [s.artifact_id for s in r.sources],
                [s.artifact_id for s in self.request.sources],
            )
            joined = "".join(s.content for s in r.sources)
            for term in (
                "Keep this rule.",
                "Keep this offline condition.",
                "No exports.",
                "Who owns the queue?",
                "Pending owner",
                "STEP-001",
                "ENT-001",
                "Mask names.",
            ):
                self.assertIn(term, joined)
            self.assertIn("Approved path.", joined)
        self.assertIn("Verify scope.", requests[1].sources[2].content)
        self.assertIn("relationships", requests[0].sources[4].content)
        self.assertIn("relationships", requests[1].sources[4].content)

    def test_ambiguous_or_costlier_splits_keep_the_original_draft(self):
        req = self.request
        for candidate in (
            replace(req, recovery=True),
            replace(req, thinking_level="low"),
            replace(req, sources=req.sources[:-1]),
            replace(
                req,
                sources=(*req.sources, source("prior_architecture_design", "Prior")),
            ),
            replace(
                req, sources=(*req.sources, source("original", "evidence " * 18000))
            ),
            replace(
                req,
                sources=(
                    source("requirement_baseline", "Missing paths"),
                    *req.sources[1:],
                ),
            ),
        ):
            self.assertEqual(view_requests(candidate, self.required), [])
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 1):
            self.assertEqual(view_requests(req, self.required), [])

    async def test_single_writer_keeps_original_documents_and_all_unmapped_cases(self):
        baseline, context, flow, *rest = self.request.sources
        graph = json.loads(flow.content)
        paths = graph["evidence"]["scenario_paths"]
        paths["columns"].append("result_step_ids")
        paths["rows"][0].append(["STEP-001"])
        graph["evidence"]["non_flow_scenarios"] = {
            "columns": ["reason", "scenario_id"],
            "rows": [["Handled offline.", "REQ-001-SC-02"]],
        }
        flow = replace(flow, content=json.dumps(graph))
        doc = source("source_document", "Retain the approval record.")
        original = replace(
            self.request,
            sources=(baseline, context, flow, *rest, doc),
            thinking_level="low",
        )
        provider = AsyncMock(return_value=_agent_result(azure_architecture(), "draft"))
        await draft_architecture(provider, None, self.required, original)
        sent = provider.generate.await_args.args[0]
        self.assertEqual(sent.sources[1:], original.sources[1:])
        self.assertIn("Approved path.", sent.sources[0].content)
        self.assertIn("Keep this offline condition.", sent.sources[0].content)
        self.assertIn("No exports.", sent.sources[0].content)
        self.assertIn("Approved path.", original.sources[0].content)
        linked = replace(
            baseline,
            content=baseline.content.replace(
                "Keep this rule.", "Apply REQ-001-SC-01 before this rule."
            ),
        )
        await draft_architecture(
            provider,
            None,
            self.required,
            replace(original, sources=(linked, *original.sources[1:])),
        )
        self.assertIn(
            "Approved path.", provider.generate.await_args.args[0].sources[0].content
        )
        paths["rows"][0][-1] = ["UNKNOWN"]
        invalid = replace(
            original,
            sources=(
                baseline,
                context,
                replace(flow, content=json.dumps(graph)),
                *rest,
                doc,
            ),
        )
        for fallback in (invalid, replace(original, recovery=True)):
            await draft_architecture(provider, None, self.required, fallback)
            self.assertEqual(provider.generate.await_args.args[0], fallback)

    async def test_single_writer_round_trips_shared_primary_and_alternate_routes(self):
        baseline, context, flow, *rest = self.request.sources
        graph = json.loads(flow.content)["evidence"]
        steps = graph["steps"]["rows"]
        steps.extend([[key, *steps[0][1:]] for key in ("STEP-012", "STEP-009")])
        first = {
            "trigger_step_id": "STEP-012",
            "required_step_ids": ["STEP-001", "STEP-009"],
            "result_step_ids": ["STEP-009", "STEP-012"],
        }
        second = {"trigger_step_id": "STEP-001", "result_step_ids": ["STEP-012"]}
        cases = [
            {
                "scenario_id": f"REQ-001-SC-{index:02d}",
                **first,
                "additional_runs": (
                    [second, second]
                    if index % 2
                    else [{**second, "required_step_ids": []}]
                ),
            }
            for index in range(1, 13)
        ]
        graph["scenario_paths"] = pack_rows(cases)
        graph["non_flow_scenarios"] = [
            {"scenario_id": "REQ-001-SC-13", "reason": "Reviewed at handover."}
        ]
        flow = replace(
            flow, content=json.dumps({"evidence": graph}, separators=(",", ":"))
        )
        baseline = replace(
            baseline,
            content="## REQ-001 · Review\n"
            + "\n".join(
                "### " + c["scenario_id"] + " · Positive\nApproved path." for c in cases
            ),
        )
        req = replace(
            self.request, sources=(baseline, context, flow, *rest), thinking_level="low"
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(azure_architecture(), "design")
        await _generate_candidate(
            provider,
            req,
            None,
            [],
            [],
            None,
            self.required | {"ARCH-QUESTION-001"},
            recovery=False,
        )
        sent = provider.generate.await_args.args[0]
        graph_copy = json.loads(sent.sources[2].content)["evidence"]
        table = graph_copy.pop("scenario_paths")
        self.assertEqual(
            graph_copy, {k: v for k, v in graph.items() if k != "scenario_paths"}
        )
        self.assertEqual(len(table["routes"]), 3)
        self.assertEqual(sent.sources[2].artifact_id, flow.artifact_id)

        def expand(index):
            trigger, required, results = table["routes"][index]
            row = {
                "trigger_step_id": f"STEP-{trigger:03d}",
                "result_step_ids": [f"STEP-{n:03d}" for n in results],
            }
            if required is not None:
                row["required_step_ids"] = [f"STEP-{n:03d}" for n in required]
            return row

        self.assertEqual(
            [
                {
                    "scenario_id": key,
                    **expand(primary),
                    "additional_runs": [expand(i) for i in more],
                }
                for key, primary, more in table["scenarios"]
            ],
            cases,
        )
        self.assertLess(
            len(sent.sources[2].content.encode()), len(flow.content.encode())
        )
        self.assertIn(
            "columns", json.loads(req.sources[2].content)["evidence"]["scenario_paths"]
        )
        revision_request = replace(req, response_schema=ArchitectureRevision)
        base = azure_architecture()
        decisions = [*base.decisions, "Keep connected tests gated on endpoint access."]
        provider.generate.return_value = _agent_result(
            ArchitectureRevision(decisions=decisions), "revision"
        )
        revised, _ = await _generate_candidate(
            provider,
            revision_request,
            base,
            [],
            [],
            None,
            self.required,
            recovery=False,
        )
        revision_call = provider.generate.await_args.args[0]
        self.assertEqual(revision_call.sources[2], sent.sources[2])
        self.assertEqual(revision_call.messages, req.messages)
        self.assertIs(revision_request.sources[2], flow)
        self.assertEqual(revised.decisions, decisions)
        for table in (
            pack_rows([{"scenario_id": c["scenario_id"], **second} for c in cases[:2]]),
            {**graph["scenario_paths"], "extra_policy": "Keep all evidence."},
        ):
            with self.subTest(table=table.keys()):
                graph["scenario_paths"] = table
                original = replace(flow, content=json.dumps({"evidence": graph}))
                fallback = replace(req, sources=(baseline, context, original, *rest))
                await draft_architecture(provider, None, self.required, fallback)
                self.assertIs(provider.generate.await_args.args[0].sources[2], original)

    async def test_ambiguous_or_malformed_packed_exclusions_keep_full_input(self):
        provider = AsyncMock()
        baseline, context, flow, *rest = self.request.sources
        graph = json.loads(flow.content)
        paths = graph["evidence"]["scenario_paths"]
        paths["columns"].append("result_step_ids")
        paths["rows"][0].append(["STEP-001"])
        for exclusions in (
            {"columns": ["scenario_id"], "rows": [["REQ-001-SC-01"]]},
            {"columns": ["scenario_id", "reason"], "rows": [["REQ-001-SC-02"]]},
            {"columns": ["scenario_id"], "rows": [[None]]},
            {
                "columns": ["scenario_id", "scenario_id"],
                "rows": [["REQ-001-SC-01", "REQ-001-SC-02"]],
            },
        ):
            with self.subTest(exclusions=exclusions):
                graph["evidence"]["non_flow_scenarios"] = exclusions
                candidate = replace(
                    self.request,
                    sources=(
                        baseline,
                        context,
                        replace(flow, content=json.dumps(graph)),
                        *rest,
                    ),
                )
                await draft_architecture(provider, None, self.required, candidate)
                provider.generate.assert_awaited_once_with(candidate)
                provider.generate.reset_mock()

    async def test_writers_overlap_and_assembled_result_gets_reviewed_once(self):
        gate = asyncio.Barrier(2)
        usage = []

        async def generate(req):
            await asyncio.wait_for(gate.wait(), timeout=2)
            return _agent_result(self.parts[req.response_schema], "view")

        provider = AsyncMock()
        provider.generate.side_effect = generate

        def validate(candidate):
            validate_architecture(candidate, self.required, require_deployment=True)

        async def run():
            return await reviewed_draft(
                provider,
                self.request,
                validate,
                "Independent review",
                usage,
                None,
                self.storage,
                stage="architecture",
                coverage_subjects=architecture_review_subjects,
                required_coverage_ids=self.required,
            )

        reviewer = AsyncMock(return_value=_agent_result(azure_architecture(), "review"))
        with patch("core.v1.services.prototype.draft_cache.review_artifact", reviewer):
            result = await run()
            self.assertEqual(result, await run())
        reviewer.assert_awaited_once()
        self.assertEqual(reviewer.call_args.args[2], result)
        self.assertEqual(reviewer.call_args.args[1].sources, self.request.sources)
        self.assertEqual(provider.generate.await_count, 2)
        self.assertEqual(usage[0].input_token_count, 24)
        self.assertEqual(usage[0].output_token_count, 16)
        self.assertEqual(len(result.coverage), 1)
        self.assertIn("api", result.coverage[0].node_ids)
        self.assertEqual(result.unresolved_inputs, ["Who owns the queue?"])
        package = next(i for i in result.technology_stack if i.layer == "backend")
        self.assertEqual(package.component_ids, ["api", "no-ai"])

    async def test_compact_production_bindings_keep_exact_citations_and_consumers(self):
        design = architecture()
        evidence = ArchitectureEvidence(
            reference_id="brief", quote="Authorize requests"
        )
        design.views[0].nodes[0].evidence.append(evidence)
        design = ArchitectureDraft(
            **design.model_dump(),
            production={"workloads": ["api"], "ingress": [], "telemetry": ["api"]},
        )
        baseline, context, flow, *rest = self.request.sources
        graph = json.loads(flow.content)
        paths = graph["evidence"]["scenario_paths"]
        paths["columns"].append("result_step_ids")
        paths["rows"][0].append(["STEP-001"])
        request = replace(
            self.request,
            thinking_level="low",
            sources=(
                baseline,
                context,
                replace(flow, content=json.dumps(graph)),
                *rest,
            ),
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(design, "draft")
        result = await draft_architecture(provider, None, self.required, request)
        provider.generate.assert_awaited_once()
        self.assertIs(
            provider.generate.await_args.args[0].response_schema, ArchitectureDraft
        )

        output = result.output
        self.assertNotIn("production", output.model_dump())
        validate_architecture(
            output,
            self.required,
            {"brief": "Authorize requests"},
            require_deployment=True,
        )
        self.assertEqual(len(design.views[0].nodes), 2)
        self.assertEqual(output.coverage, design.coverage)
        self.assertEqual(output.views[1], design.views[1])
        nodes = output.views[0].nodes[2:]
        edges = output.views[0].edges[1:]
        self.assertEqual({n.label for n in nodes}, set(SERVICES.values()))
        self.assertTrue(
            all(
                n.status == "proposed" and evidence in n.evidence
                for n in [*nodes, *edges]
            )
        )
        self.assertEqual(
            {(e.source, e.target) for e in edges},
            {
                ("azure-aks", "api"),
                ("azure-acr", "azure-aks"),
                ("azure-vnet", "azure-aks"),
                ("api", "azure-monitor"),
            },
        )
        design.production.ingress = ["api"]
        shared = design.assemble()
        validate_architecture(
            shared,
            self.required,
            {"brief": "Authorize requests"},
            require_deployment=True,
        )
        links = {(e.source, e.target): e for e in shared.views[0].edges}
        self.assertEqual(links["azure-aks", "api"].protocol, "Kubernetes")
        self.assertEqual(links["api", "azure-vnet"].label, "Route HTTPS traffic")
        self.assertEqual(
            links["api", "azure-monitor"].label,
            "Collect workload health, logs and metrics.",
        )
        for invalid in ("unknown", "no-ai"):
            design.production.workloads[:] = [invalid]
            design.production.telemetry[:] = [invalid]
            provider.generate.reset_mock()
            provider.generate.side_effect = [
                _agent_result(design, "partial"),
                _agent_result(
                    ProductionBindings(
                        workloads=["api"], ingress=["api"], telemetry=["api"]
                    ),
                    "bindings",
                ),
            ]
            result = await draft_architecture(provider, None, self.required, request)
            self.assertEqual(provider.generate.await_count, 2)
            repair = provider.generate.await_args.args[0]
            self.assertIs(repair.response_schema, ProductionBindings)
            self.assertEqual(repair.sources, ())
            self.assertEqual(result.output_token_count, 16)
            self.assertEqual(result.output, shared)
        provider.generate.reset_mock()
        provider.generate.side_effect = [
            _agent_result(design, "partial"),
            _agent_result(design.production, "invalid"),
            _agent_result(azure_architecture(), "complete"),
        ]
        result = await draft_architecture(provider, None, self.required, request)
        self.assertEqual(provider.generate.await_count, 3)
        self.assertEqual(provider.generate.await_args.args[0], request)
        self.assertEqual(result.output_token_count, 24)
        self.assertEqual(result.output, azure_architecture())

    def test_split_writer_rejects_mixed_overrides_and_unbound_telemetry(self):
        infra = self.parts[InfrastructureDraft]
        infra.view = architecture().views[0]
        infra.services = [
            ServiceUse(node_id=key, layer="azure", consumers=consumers)
            for key, consumers in (
                ("azure-aks", ["api"]),
                ("azure-vnet", []),
                ("azure-monitor", ["api"]),
            )
        ]
        ai = self.parts[ViewDraft]
        design = assemble_views(infra, ai, self.required)
        validate_architecture(design, self.required, require_deployment=True)
        infra.services[-1].consumers = ["db"]
        with self.assertRaises(ValueError):
            assemble_views(infra, ai, self.required)
        infra.services[-1].consumers = ["api"]
        infra.deployment_override = ArchitectureEvidence(
            reference_id="brief", quote="Restrict hosting"
        )
        with self.assertRaises(ValueError):
            assemble_views(infra, ai, self.required)

    async def test_ambiguous_components_fall_back_once_and_count_all_usage(self):
        self.parts[ViewDraft].view.nodes[0].node_id = "api"
        self.parts[ArchitectureDesign] = azure_architecture()
        provider = AsyncMock()
        provider.generate.side_effect = lambda r: _agent_result(
            self.parts[r.response_schema], "draft"
        )
        result = await draft_architecture(
            provider, self.storage, self.required, self.request
        )
        self.assertEqual(result.output, self.parts[ArchitectureDesign])
        self.assertEqual(provider.generate.await_count, 3)
        self.assertEqual(provider.generate.call_args.args[0], self.request)
        self.assertEqual(result.input_token_count, 36)

    def test_missing_coverage_and_non_neighbor_services_cannot_be_invented(self):
        drafts = list(self.parts.values())
        with self.assertRaises(ValueError):
            assemble_views(*drafts, {"REQ-001", "REQ-002"})
        drafts[0].services[0].consumers = ["db"]
        with self.assertRaises(ValueError):
            assemble_views(*drafts, self.required)

    async def test_outage_resumes_only_the_interrupted_view(self):
        seen = []

        async def generate(req):
            seen.append(req.response_schema)
            if req.response_schema is ViewDraft and seen.count(ViewDraft) == 1:
                await asyncio.sleep(0)
                raise ProviderUnavailableError("provider_unavailable")
            return _agent_result(self.parts[req.response_schema], "view")

        provider = AsyncMock()
        provider.generate.side_effect = generate
        with self.assertRaises(ProviderUnavailableError):
            await draft_architecture(
                provider, self.storage, self.required, self.request
            )
        self.assertNotIn(ArchitectureDesign, seen)
        result = await draft_architecture(
            provider, self.storage, self.required, self.request
        )
        self.assertEqual(seen.count(InfrastructureDraft), 1)
        self.assertEqual(seen.count(ViewDraft), 2)
        self.assertEqual(result.input_token_count, 12)

    async def test_selects_compact_single_writer_and_reuses_it_after_ambiguous_views(
        self,
    ):
        baseline, context, flow, mapping, er = self.request.sources
        graph = json.loads(flow.content)
        paths = graph["evidence"]["scenario_paths"]
        paths["columns"].append("result_step_ids")
        paths["rows"][0].append(["STEP-001"])
        flow = replace(flow, content=json.dumps(graph))
        self.parts[ViewDraft].view.nodes[0].node_id = "api"
        self.parts[ArchitectureDesign] = architecture()
        self.parts[ArchitectureDesign].deployment_override = ArchitectureEvidence(
            reference_id=str(context.artifact_id), quote=context.content
        )
        self.parts[ArchitectureDraft] = ArchitectureDraft(
            **self.parts[ArchitectureDesign].model_dump(), production=None
        )

        for mapping_detail, expected_calls in (("", 1), ("field mapping " * 6000, 1)):
            with self.subTest(expected_calls=expected_calls):
                data = json.loads(mapping.content)
                data["evidence"]["mappings"] = [mapping_detail]
                request = replace(
                    self.request,
                    sources=(
                        baseline,
                        context,
                        flow,
                        replace(mapping, content=json.dumps(data)),
                        er,
                    ),
                )
                provider = AsyncMock()
                provider.generate.side_effect = lambda req: _agent_result(
                    self.parts[req.response_schema], "draft"
                )
                result = await draft_architecture(
                    provider, None, self.required, request
                )
                self.assertEqual(result.output, self.parts[ArchitectureDesign])
                self.assertEqual(provider.generate.await_count, expected_calls)
                sent = provider.generate.await_args.args[0]
                self.assertIs(sent.response_schema, ArchitectureDraft)
                self.assertIn("Approved path.", sent.sources[0].content)
                self.assertIn("Keep this offline condition.", sent.sources[0].content)
                self.assertEqual(sent.sources[1:], request.sources[1:])
