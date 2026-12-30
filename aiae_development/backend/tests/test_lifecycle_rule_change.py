"""Replay an approved field-rule change through the production review cache."""

import hashlib
from dataclasses import replace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    review_artifact,
)
from core.v1.services.lifecycle.evidence_index import index_source
from core.v1.services.requirements.story_generation import _case_sources
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result, test_cases_result
from tests.test_case_scope import designs, sources


class LifecycleRuleChangeTests(IsolatedAsyncioTestCase):
    async def test_material_mapping_change_rechecks_only_the_dependent_case_review(
        self,
    ):
        storage = MemoryArtifactStorage()
        version = uuid4()
        self.enterContext(
            patch.object(
                gemini_config, "GEMINI_DEPENDENCY_REUSE", {version: frozenset({"*"})}
            )
        )
        graph, mapping, model = designs()
        graph_src, mapping_src, model_src = sources(graph, mapping, model)

        async def approved(source, project_version=version):
            return await index_source(
                storage,
                project_version,
                source,
                uuid4(),
                hashlib.sha256(source.content.encode()).hexdigest(),
            )

        graph_src, model_src = await approved(graph_src), await approved(model_src)
        provider = AsyncMock()
        draft = test_cases_result().output
        case = draft.cases[0]
        draft.cases = [case]

        async def run(source, owner):
            key = owner + "-SC-01"
            case.requirement_ids = [owner]
            case.scenario_ids = [key]
            visible = _case_sources(
                (graph_src, source, model_src), {owner}, assigned={key}
            )
            projected = next(s for s in visible if s.category == source.category)
            if project_index := projected.evidence_index:
                edited = replace(projected, content=projected.content + " changed")
                self.assertEqual(edited.dependency_digest(), project_index.content_hash)
            provider.generate.return_value = _agent_result(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence=key,
                            candidate_location="/cases/0/expected_result",
                            candidate_quote=case.expected_result,
                            status="covered",
                            explanation="Verified case.",
                        )
                    ],
                    decision_checks=[],
                    findings=[],
                ),
                "review",
            )
            request = AIRequest(
                "Review assigned case", (), visible, type(draft), "fixture", "v1", "low"
            )
            seen = next(
                s.content for s in visible if s.category == "data_mapping_feasibility"
            )
            await review_artifact(
                provider,
                request,
                draft,
                required_coverage_ids={key},
                require_candidate_quotes=True,
                storage=storage,
            )
            return seen

        mapping.mappings[
            1
        ].transformation = "Require a unique enquiry ID within each market."
        before = await approved(replace(mapping_src, content=mapping.model_dump_json()))
        for owner in ("REQ-001", "REQ-002"):
            await run(before, owner)
        self.assertEqual(provider.generate.await_count, 2)
        mapping.mappings[1].transformation = "Require a globally unique enquiry ID."
        after = await approved(
            replace(mapping_src, artifact_id=uuid4(), content=mapping.model_dump_json())
        )
        self.assertNotIn("globally unique", await run(after, "REQ-001"))
        self.assertEqual(provider.generate.await_count, 2)
        self.assertIn("globally unique", await run(after, "REQ-002"))
        self.assertEqual(provider.generate.await_count, 3)
        await run(after, "REQ-002")
        self.assertEqual(provider.generate.await_count, 3)
        mapping.mappings[1].requirement_ids = []
        shared = await approved(
            replace(mapping_src, artifact_id=uuid4(), content=mapping.model_dump_json())
        )
        self.assertIn("globally unique", await run(shared, "REQ-001"))
        self.assertEqual(provider.generate.await_count, 4)
        foreign = await approved(replace(after, artifact_id=uuid4()), uuid4())
        await run(foreign, "REQ-002")
        self.assertEqual(provider.generate.await_count, 5)
