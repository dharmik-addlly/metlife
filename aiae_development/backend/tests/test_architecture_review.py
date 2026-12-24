"""Check architecture editing, parallel review, recovery and evidence boundaries."""

import asyncio
import json
import unittest
from dataclasses import replace
from unittest.mock import patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
)
from core.v1.services.delivery_stages.architecture_review import (
    _passed_locations,
    align_proposed_protocols,
    apply_architecture_revision,
    apply_evidence_revision,
    architecture_draft_request,
    architecture_repair_request,
    architecture_sources_for_prompt,
    review_architecture_claims,
)
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    ArchitectureEvidenceRevision,
    ArchitectureRevision,
)
from core.v1.services.delivery_stages.service import architecture_review_subjects
from core.v1.services.delivery_stages.validation import validate_architecture
from core.v1.services.prototype.draft_cache import reviewed_draft
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.delivery_stage_results import azure_architecture
from tests.test_data_design_lifecycle import flow_result, mapping_result, model_result
from utils.v1.errors import ProviderUnavailableError


def source(category):
    return AISource(uuid4(), category, category, "text/plain", "Approved input")


def request(*sources):
    return AIRequest(
        "Draft", (), tuple(sources), ArchitectureDesign, "fixture", "v1", "low"
    )


def large_design():
    draft = azure_architecture()
    view = draft.views[1]
    for i in range(12):
        node = view.nodes[0].model_copy(update={"node_id": f"agent-{i}"})
        view.edges.append(
            draft.views[0]
            .edges[0]
            .model_copy(
                update={"source": view.nodes[-1].node_id, "target": node.node_id}
            )
        )
        view.nodes.append(node)
    return draft


def finding(source_ids):
    return ArtifactQualityReview(
        coverage=[
            dict(
                evidence="REQ-001",
                candidate_location="ai",
                status="missing",
                explanation="Missing denial.",
            )
        ],
        decision_checks=[],
        findings=[
            dict(
                item_key="REQ-001",
                location="ai",
                issue="Missing denial.",
                evidence="Access check",
                correction="Show denial.",
                severity="material",
                confidence="high",
                repair_source_ids=source_ids,
            )
        ],
    )


class ArchitectureReviewTests(unittest.IsolatedAsyncioTestCase):
    def test_explicit_proposals_do_not_approve_the_underlying_protocol(self):
        draft = large_design()
        view = draft.views[1]
        engine = view.nodes[0]
        engine.technology = "Proposed embedded LangGraph orchestrator"
        engine.label = "LangGraph engine"
        engine.status = "approved"
        for edge in view.edges[:4]:
            edge.status = "approved"
            edge.protocol = "LangGraph interrupt"
            edge.evidence = [
                view.edges[0].evidence[0].model_copy(update={"reference_id": "REQ-001"})
            ]
        view.edges[1].status = "unresolved"
        view.edges[2].protocol = "Human decision"
        view.edges[3].evidence[0].reference_id = str(uuid4())
        align_proposed_protocols(draft)
        self.assertEqual(engine.status, "proposed")
        self.assertEqual(
            [e.status for e in view.edges[:4]],
            ["proposed", "unresolved", "approved", "approved"],
        )

    def test_status_findings_override_covered_labels_without_rechecking_siblings(self):
        rejected = finding([])
        a, b, c = "ai.edges[0].label", "ai.edges[1].label", "ai.nodes[0].responsibility"
        rejected.coverage = [
            rejected.coverage[0].model_copy(
                update={"status": "covered", "candidate_location": loc}
            )
            for loc in [a, b, c]
        ]
        assigned = {a, b, c, "ai.nodes[1].responsibility"}
        for location, expected in [
            ("ai.edges[0].status", {b, c}),
            ("ai.edges", {c}),
            ("ai.nodes[0].evidence", {a, b}),
            ("ai.edges[15]", set()),
            ("unscoped", set()),
        ]:
            rejected.findings[0].location = location
            self.assertEqual(_passed_locations(rejected, assigned), expected)

    def test_scoped_correction_retains_explicit_documents_and_decision_messages(self):
        baseline, flow, doc = map(
            source, ["requirement_baseline", "data_flow_design", "doc"]
        )
        req = replace(
            request(baseline, flow, doc),
            messages=(AIMessage("user", "Use the approved roles."),),
        )
        review = finding([str(doc.artifact_id)])
        review.findings[0].location = review.coverage[0].candidate_location = (
            "ai.nodes[0].responsibility"
        )
        repair = architecture_repair_request(
            req, azure_architecture(), [review.model_dump_json()]
        )
        self.assertEqual(repair.sources, (baseline, doc))
        self.assertEqual(repair.messages[0], req.messages[0])
        self.assertEqual(repair.thinking_level, gemini_config.GEMINI_THINKING_LEVEL)

    async def test_patch_with_bad_citation_keeps_edits_and_only_repairs_the_row(self):
        draft = azure_architecture()
        node = draft.views[0].nodes[0]
        changed = node.model_copy(
            update={
                "responsibility": "Check permission before forwarding requests.",
                "evidence": ["REQ-404"],
            }
        )
        patch_result = ArchitectureRevision(
            patches=[dict(kind="infrastructure", nodes=[changed])]
        )
        citation = ArchitectureEvidenceRevision(
            edits=[
                dict(
                    location="infrastructure.nodes[0]",
                    status=node.status,
                    evidence=[dict(reference_id="REQ-001")],
                )
            ]
        )
        provider = LifecycleProvider(
            [
                _agent_result(draft, "draft"),
                _agent_result(patch_result, "edit"),
                _agent_result(citation, "citation"),
            ]
        )
        reject = QualityReviewError(finding([]))
        with patch(
            "core.v1.services.prototype.draft_cache.review_artifact",
            side_effect=[reject, _agent_result(draft, "pass")],
        ) as reviews:
            result = await reviewed_draft(
                provider,
                request(source("requirement_baseline")),
                lambda value: validate_architecture(value, {"REQ-001"}),
                "Check design",
                [],
                None,
                MemoryArtifactStorage(),
                stage="architecture",
                review_messages=(),
                required_coverage_ids={"REQ-001"},
            )
        self.assertEqual(reviews.await_count, 2)
        self.assertEqual(
            result.views[0].nodes[0].responsibility, changed.responsibility
        )
        self.assertEqual(
            [r.response_schema for r in provider.requests],
            [ArchitectureDesign, ArchitectureRevision, ArchitectureEvidenceRevision],
        )
        self.assertNotIn("technology_stack", provider.requests[-1].messages[-1].text)

    async def test_control_edit_rechecks_global_design_only(
        self,
    ):
        draft = large_design()
        req = request(source("requirement_baseline"))
        passed = {}
        calls = []

        async def global_check():
            calls.append("global")
            return _agent_result(draft, "global")

        with patch(
            "core.v1.services.delivery_stages.architecture_review.review_artifact",
            return_value=_agent_result(draft, "local"),
        ) as local:
            for title in ("Old control", "New control"):
                draft.views[0].controls = [title]
                await review_architecture_claims(
                    LifecycleProvider([]),
                    req,
                    draft,
                    architecture_review_subjects(draft),
                    None,
                    [],
                    "Check",
                    passed,
                    cross_review=global_check,
                )
        self.assertEqual(calls, ["global", "global"])
        self.assertEqual(local.await_count, 2)

    def test_reasoning_escalates_on_complex_incomplete_or_revised_designs(self):
        graph = flow_result().output
        mapping = mapping_result().output
        er = model_result().output
        graph.unresolved_questions = []
        mapping.unresolved_questions = []
        mapping.mappings[0].status = "confirmed"
        feature = mapping.feature_feasibility[0]
        feature.status = "fully_feasible"
        feature.limitations = []
        feature.additional_data_needed = []
        er.unresolved_questions = []

        def draft():
            return request(
                *(
                    replace(
                        source(k),
                        media_type="application/json",
                        content=obj.model_dump_json(),
                    )
                    for k, obj in [
                        ("data_flow_design", graph),
                        ("data_mapping_feasibility", mapping),
                        ("entity_relationship_design", er),
                    ]
                )
            )

        def level(req):
            return architecture_draft_request(req, {"REQ-001"}).thinking_level

        with patch.object(gemini_config, "GEMINI_THINKING_LEVEL", "medium"):
            small = draft()
            self.assertEqual(level(small), "medium")
            self.assertEqual(level(replace(small, recovery=True)), "high")
            self.assertEqual(
                level(request(*small.sources, source("prior_architecture_design"))),
                "high",
            )
            self.assertEqual(level(request(*small.sources[:-1])), "high")
            self.assertEqual(
                level(
                    request(*small.sources[:-1], source("entity_relationship_design"))
                ),
                "high",
            )
            for kind in ("agents", "approvals", "recovery"):
                graph.required_views[0].kind = kind
                self.assertEqual(level(draft()), "high")
            graph.required_views[0].kind = "operation"
            er.unresolved_questions = ["Confirm database choice"]
            self.assertEqual(level(draft()), "high")
            er.unresolved_questions = []
            mapping.mappings[0].status = "suggested"
            self.assertEqual(level(draft()), "high")

            mapping.unresolved_questions = ["Confirm contact permission?"]
            graph.unresolved_questions = ["Which source records the reply?"]
            feature.status = "partially_feasible"
            partial = AIMessage(
                "user", "Yes", questions_with_replies=("Confirm contact permission",)
            )
            answered = AIMessage(
                "user",
                "Yes. Use the account.",
                questions_with_replies=(
                    "Confirm contact permission",
                    "Which source records the reply",
                ),
            )
            self.assertEqual(level(replace(draft(), messages=(partial,))), "high")
            self.assertEqual(level(replace(draft(), messages=(answered,))), "medium")
            mapping.mappings[0].status = "conflict"
            self.assertEqual(level(replace(draft(), messages=(answered,))), "high")
            mapping.mappings[0].status = "suggested"
            er.entities[0].fields[0].mapping_ids = []
            self.assertEqual(level(replace(draft(), messages=(answered,))), "high")

    def test_compact_evidence_keeps_original_source_ids_and_exact_locators(self):
        graph = flow_result().output
        original = graph.steps[0].evidence[0]
        second = original.model_copy(
            update={"artifact_id": uuid4(), "locator": "Access rule 4"}
        )
        for step in graph.steps:
            step.evidence = [original, second, original]
        flow = replace(
            source("data_flow_design"),
            media_type="application/json",
            content=graph.model_dump_json(),
        )
        citation = f"[Original BRD | {second.artifact_id}]"
        text = "\n".join(f"Claim {n} {citation}" for n in range(10))
        context = replace(source("context_package"), content=text)
        packed_context, packed = architecture_sources_for_prompt((flow, context))
        self.assertLess(len(packed_context.content), len(text))
        body, legend = packed_context.content.rsplit("\n\n", 1)
        tag, ref = legend.split(" = ")
        self.assertEqual(body.replace(tag, ref), text)
        self.assertEqual(context.content, text)
        self.assertEqual(flow.content, graph.model_dump_json())
        data = json.loads(packed.content)
        data = data.get("evidence", data)
        lookup = data["evidence_key"]["artifact_ids"]
        steps = data["steps"]
        rows = [dict(zip(steps["columns"], r, strict=True)) for r in steps["rows"]]
        for row, step in zip(rows, graph.steps, strict=True):
            self.assertEqual(
                [(lookup[str(n)], loc) for n, loc in row["evidence"]],
                [(str(e.artifact_id), e.locator) for e in step.evidence],
            )
            self.assertEqual(row["rules"], step.rules)
            self.assertEqual(row["failure_handling"], step.failure_handling)
        self.assertEqual(len(data["scenario_paths"]["rows"]), len(graph.scenario_paths))
        self.assertEqual(
            architecture_sources_for_prompt((packed_context, packed)),
            (packed_context, packed),
        )

    def test_patch_keeps_other_nodes_and_uses_original_edge_indexes(self):
        draft = azure_architecture()
        view = draft.views[0]
        edge = view.edges[0].model_copy(update={"label": "Authorized SQL"})
        changed = apply_architecture_revision(
            draft,
            ArchitectureRevision(
                patches=[
                    dict(
                        kind="infrastructure", remove_edge_indices=[0], add_edges=[edge]
                    )
                ],
                coverage_updates=[
                    draft.coverage[0].model_copy(update={"rationale": "Access control"})
                ],
            ),
        )
        self.assertEqual(changed.views[0].edges, [*view.edges[1:], edge])
        self.assertEqual(changed.views[0].nodes, view.nodes)
        self.assertEqual(changed.views[1], draft.views[1])
        self.assertNotEqual(changed.coverage, draft.coverage)
        validate_architecture(changed, {"REQ-001"}, require_deployment=True)
        for update in (
            dict(remove_edge_indices=[999]),
            dict(remove_edge_indices=[0, 0]),
            dict(remove_node_ids=["api"], nodes=[view.nodes[0]]),
            dict(),
        ):
            with (
                self.subTest(update=update),
                self.assertRaises(ProviderUnavailableError),
            ):
                apply_architecture_revision(
                    draft,
                    ArchitectureRevision(
                        patches=[dict(kind="infrastructure", **update)]
                    ),
                )

    async def test_two_citation_errors_get_one_local_patch_and_full_review(self):
        baseline = source("requirement_baseline")
        decision = AIMessage("user", "Approved session policy")
        original = replace(request(baseline, source("other")), messages=(decision,))
        expected = azure_architecture()
        draft = expected.model_copy(deep=True)
        view = draft.views[0]
        view.nodes[0].status = None
        view.edges[0].evidence[0].quote = "Do not quote requirement IDs"
        revision = ArchitectureEvidenceRevision(
            edits=[
                dict(
                    location=f"infrastructure.{section}[0]",
                    status=row.status,
                    evidence=row.evidence,
                )
                for section, row in (
                    ("nodes", expected.views[0].nodes[0]),
                    ("edges", expected.views[0].edges[0]),
                )
            ]
        )
        provider = LifecycleProvider(
            [_agent_result(draft, "initial"), _agent_result(revision, "edit")]
        )
        with (
            patch.object(gemini_config, "GEMINI_THINKING_LEVEL", "medium"),
            patch.object(provider, "generate", wraps=provider.generate) as calls,
        ):
            output = await reviewed_draft(
                provider,
                original,
                lambda value: validate_architecture(
                    value, {"REQ-001"}, require_deployment=True
                ),
                "Check design",
                [],
                None,
                MemoryArtifactStorage(),
                stage="architecture",
                review_messages=(),
                coverage_subjects=architecture_review_subjects,
                required_coverage_ids={"REQ-001"},
            )
        self.assertEqual(output, expected)
        self.assertIsNone(view.nodes[0].status)
        initial, repair, review = [call.args[0] for call in calls.await_args_list]
        self.assertIs(initial.response_schema, ArchitectureDesign)
        self.assertIs(repair.response_schema, ArchitectureEvidenceRevision)
        self.assertEqual(repair.thinking_level, "medium")
        self.assertEqual(repair.sources, (baseline,))
        self.assertEqual(repair.messages[0], decision)
        self.assertNotIn("technology_stack", repair.messages[-1].text)
        self.assertIs(review.response_schema, ArtifactQualityReview)
        self.assertIn("technology_stack", review.sources[-1].content)

    def test_local_patch_rejects_scope_changes_and_falls_back_for_mixed_errors(self):
        draft = azure_architecture()
        view = draft.views[0]
        view.edges[0].evidence = []
        original = request(source("requirement_baseline"), source("other"))
        with self.assertRaises(ProviderUnavailableError) as failure:
            validate_architecture(draft, {"REQ-001"})
        history = [failure.exception.detail]
        repair = architecture_repair_request(original, draft, history)
        self.assertEqual(repair.sources, original.sources)
        edit = dict(
            location="infrastructure.edges[0]",
            status=view.edges[0].status,
            evidence=[dict(reference_id="REQ-001")],
        )
        for edits in (
            [edit, edit],
            [dict(edit, location="infrastructure.nodes[0]")],
            [dict(edit, status="unresolved")],
        ):
            with self.assertRaises(ProviderUnavailableError):
                apply_evidence_revision(
                    draft, ArchitectureEvidenceRevision(edits=edits), history
                )
        self.assertEqual(view.edges[0].evidence, [])
        view.edges[0].target = "missing"
        with self.assertRaises(ProviderUnavailableError) as failure:
            validate_architecture(draft, {"REQ-001"})
        report = json.loads(failure.exception.detail)["architecture_errors"]
        self.assertIn("infrastructure", report)
        self.assertIn("infrastructure.edges[0]", report)
        for feedback in ([failure.exception.detail], [*history, "edit failed"]):
            self.assertIs(
                architecture_repair_request(original, draft, feedback).response_schema,
                ArchitectureRevision,
            )

    def test_repair_narrows_known_sources_only(self):
        baseline, flow, doc, other = map(
            source, ["requirement_baseline", "data_flow_design", "doc", "other"]
        )
        original = request(
            *architecture_sources_for_prompt((other, baseline, doc, flow))
        )
        self.assertEqual(
            [s.cacheable for s in original.sources], [True, True, False, False]
        )
        for ids, expected in (
            ([str(doc.artifact_id)], (baseline, flow, doc)),
            ([], (baseline, flow)),
            (None, original.sources),
            (["unknown"], original.sources),
        ):
            repair = architecture_repair_request(
                original,
                azure_architecture(),
                [finding(ids).model_dump_json(), "Additional validation issue"],
            )
            self.assertEqual(repair.sources, expected)
            self.assertEqual(repair.thinking_level, "high")
            self.assertIn("Additional validation issue", repair.messages[-1].text)
            self.assertIn("Show denial.", repair.messages[-1].text)

    async def test_parallel_checks_patch_only_neighbours_then_recheck_all_requirements(
        self,
    ):
        draft = large_design()
        changed = (
            draft.views[1]
            .nodes[-1]
            .model_copy(update={"responsibility": "Show denial."})
        )
        revision = ArchitectureRevision(patches=[dict(kind="ai", nodes=[changed])])
        provider = LifecycleProvider(
            [_agent_result(draft, "a"), _agent_result(revision, "b")]
        )
        generate = provider.generate
        source_baseline = source("requirement_baseline")
        batches = []
        final = []
        active = peak = 0
        storage = MemoryArtifactStorage()

        async def respond(req):
            nonlocal active, peak
            if req.response_schema is ArtifactQualityReview:
                candidate = json.loads(req.sources[-1].content)
                if "views" in candidate:
                    final.append(candidate)
                    self.assertIn("REQ-001", req.messages[-1].text)
                    if len(final) == 1:
                        return _agent_result(finding([]), "reject")
                else:
                    if len(batches) == 2:
                        self.assertIsNone(candidate["nodes"][0])
                        self.assertTrue(candidate["nodes"][12])
                        self.assertTrue(candidate["edges"][11])
                    active += 1
                    peak = max(peak, active)
                    await asyncio.sleep(0)
                    active -= 1
                    batches.append(
                        next(
                            json.loads(m.text.split("Coverage subjects: ")[1])
                            for m in req.messages
                            if "Coverage subjects: " in m.text
                        )
                    )
            return await generate(req)

        with (
            patch.object(provider, "generate", side_effect=respond),
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 2),
        ):
            for _ in range(2):
                output = await reviewed_draft(
                    provider,
                    request(source_baseline),
                    lambda value: validate_architecture(value, {"REQ-001"}),
                    "Check design",
                    [],
                    None,
                    storage,
                    stage="architecture",
                    review_messages=(),
                    coverage_subjects=architecture_review_subjects,
                    required_coverage_ids={"REQ-001"},
                )
        self.assertEqual(peak, 2)
        self.assertEqual(len(batches), 3)
        self.assertEqual(
            set(batches[-1]),
            {"ARCH-AI-NODE-012", "ARCH-AI-NODE-013", "ARCH-AI-EDGE-012"},
        )
        self.assertEqual(len(final), 2)
        self.assertEqual(output.views[1].nodes[-1], changed)
        self.assertEqual(
            [r.response_schema for r in provider.requests],
            [ArchitectureDesign, ArchitectureRevision],
        )

    async def test_failed_claim_is_rechecked_without_repeating_valid_siblings(self):
        draft = large_design()
        provider = LifecycleProvider([])
        generate = provider.generate
        baseline = source("requirement_baseline")
        storage = MemoryArtifactStorage()
        batches = []

        async def respond(req):
            result = await generate(req)
            if json.loads(req.sources[-1].content)["kind"] == "ai":
                batches.append([row.evidence for row in result.output.coverage])
                if len(batches) == 1:
                    result.output.coverage[-1].status = "unsupported"
                    result.output.coverage[-1].explanation = "Missing evidence."
            return result

        async def check():
            await review_architecture_claims(
                provider,
                request(baseline),
                draft,
                architecture_review_subjects(draft),
                storage,
                [],
                "Check design",
                {},
            )

        with patch.object(provider, "generate", side_effect=respond):
            with self.assertRaises(QualityReviewError):
                await check()
            draft.views[1].edges[-1].label = "Corrected authorization"
            await check()
        self.assertEqual(len(batches), 2)
        self.assertEqual(
            set(batches[-1]),
            {
                "ARCH-AI-NODE-012",
                "ARCH-AI-NODE-013",
                "ARCH-AI-EDGE-012",
            },
        )

    async def test_recovery_reuses_passed_view_and_rechecks_changed_evidence(self):
        draft = large_design()
        provider = LifecycleProvider([])
        storage = MemoryArtifactStorage()
        baseline = source("requirement_baseline")
        subjects = architecture_review_subjects(draft)

        async def check(evidence):
            usage = []
            await review_architecture_claims(
                provider,
                request(evidence),
                draft,
                subjects,
                storage,
                usage,
                "Review design",
                {},
            )
            return len(usage)

        self.assertEqual(await check(baseline), 2)
        self.assertEqual(await check(baseline), 0)
        self.assertEqual(
            await check(replace(baseline, content="Updated requirements")), 2
        )

    async def test_global_and_local_reviews_overlap_and_merge_all_findings(self):
        draft = large_design()
        running = 0
        ready = asyncio.Event()

        async def review(*args, **kwargs):
            nonlocal running
            running += 1
            if running == 3:
                ready.set()
            await asyncio.wait_for(ready.wait(), 2)
            raise QualityReviewError(finding(None))

        with (
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3),
            patch(
                "core.v1.services.delivery_stages.architecture_review.review_artifact",
                side_effect=review,
            ),
            self.assertRaises(QualityReviewError) as failure,
        ):
            await review_architecture_claims(
                LifecycleProvider([]),
                request(),
                draft,
                architecture_review_subjects(draft),
                None,
                [],
                "Check design",
                {},
                cross_review=review,
            )
        self.assertEqual(len(failure.exception.review.findings), 3)

    async def test_failures_from_both_views_block_and_reach_one_repair(self):
        draft = large_design()
        with (
            patch(
                "core.v1.services.delivery_stages.architecture_review.review_artifact",
                side_effect=QualityReviewError(finding(None)),
            ),
            self.assertRaises(QualityReviewError) as failure,
        ):
            await review_architecture_claims(
                LifecycleProvider([]),
                request(),
                draft,
                architecture_review_subjects(draft),
                None,
                [],
                "Check design",
                {},
            )
        self.assertEqual(len(failure.exception.review.findings), 2)
