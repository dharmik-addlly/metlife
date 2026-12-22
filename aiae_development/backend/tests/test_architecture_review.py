"""Check architecture editing, parallel review, recovery and evidence boundaries."""

import asyncio
import json
import unittest
from dataclasses import replace
from unittest.mock import patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
)
from core.v1.services.delivery_stages.architecture_review import (
    apply_architecture_revision,
    architecture_repair_request,
    architecture_sources_for_prompt,
    review_architecture_claims,
)
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    ArchitectureRevision,
)
from core.v1.services.delivery_stages.service import architecture_review_subjects
from core.v1.services.delivery_stages.validation import validate_architecture
from core.v1.services.prototype.draft_cache import reviewed_draft
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.delivery_stage_results import azure_architecture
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
