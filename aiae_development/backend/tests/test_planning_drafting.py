"""Verify source-first planning, semantic repair and reuse of fully reviewed drafts."""

import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIMessage, AISource
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.planning.drafting import draft_implementation_plan
from core.v1.services.planning.schemas import (
    PlanningObligations,
    TaskPlan,
    TestPrerequisite,
    TestPrerequisites,
)
from core.v1.services.requirements.evidence_service import (
    ApprovedEvidence,
    PriorEvidence,
)
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.planning_results import task_plan
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ProviderUnavailableError


class PlanningDraftingTests(unittest.IsolatedAsyncioTestCase):
    @patch(
        "core.v1.services.planning.drafting.audit_test_dependencies",
        new_callable=AsyncMock,
    )
    async def test_source_ledger_survives_task_repair_and_is_cached_with_evidence(
        self, audit
    ):
        audit.return_value = TestPrerequisites(
            cases=[
                TestPrerequisite(
                    test_id="TC-001",
                    test_quote="Check permission before contact.",
                    required_task_ids=["TASK-002"],
                    reason="Fixture permission guard",
                )
            ]
        )
        identifier, test_identifier = uuid4(), uuid4()
        evidence = ApprovedEvidence(
            system_version_id=uuid4(),
            artifact_id=identifier,
            object_id=identifier,
            checksum_sha256="fixture",
            fingerprint="fixture",
            classification=ArtifactClassification.INTERNAL,
            prior=None,
            source=AISource(
                identifier,
                "requirements.md",
                "requirement_baseline",
                "text/markdown",
                "# REQ-001\nOnly contact leads with confirmed consent.",
            ),
            additional=(
                PriorEvidence(
                    artifact_id=test_identifier,
                    object_id=test_identifier,
                    checksum_sha256="test-fixture",
                    classification=ArtifactClassification.INTERNAL,
                    source=AISource(
                        test_identifier,
                        "tests.md",
                        "test_case_baseline",
                        "text/markdown",
                        "TC-001: Check permission before contact.",
                    ),
                ),
            ),
            review_messages=(
                AIMessage(role="user", text="Preserve the original scope."),
            ),
        )
        plan = task_plan()
        ledger = PlanningObligations(
            criteria=[source for task in plan.tasks for source in task.source_criteria]
        )
        clear = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Confirmed consent",
                    candidate_location="REQ-001",
                    status="covered",
                    explanation="Required permission outcomes represented",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        defect = clear.model_copy(deep=True)
        defect.coverage[0].status = "missing"
        defect.coverage[0].explanation = "Clarify the affected permission outcome."
        repaired = task_plan("Reviewed permission implementation")
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(ledger, "o"),
            _agent_result(clear, "r"),
            _agent_result(plan, "p"),
            _agent_result(defect, "q"),
            _agent_result(repaired, "s"),
            _agent_result(clear, "t"),
        ]
        storage = MemoryArtifactStorage()
        result = await draft_implementation_plan(provider, evidence, storage=storage)
        self.assertEqual(result.output.obligations, ledger.criteria)
        self.assertEqual(result.output.plan, repaired)
        requests = [call.args[0] for call in provider.generate.call_args_list]
        self.assertIs(requests[0].response_schema, PlanningObligations)
        self.assertEqual([r.response_schema for r in requests].count(TaskPlan), 2)
        task_request = requests[2]
        self.assertEqual(task_request.sources[-1].category, "planning_obligations")
        self.assertEqual(task_request.sources[-1].content, ledger.model_dump_json())
        self.assertIn(
            "Independent implementation planning review", requests[3].system_instruction
        )
        self.assertIn(
            "Clarify the affected permission outcome", requests[4].messages[-1].text
        )
        final_review_context = "\n".join(m.text for m in requests[5].messages)
        self.assertIn("Clarify the affected permission outcome", final_review_context)
        self.assertIn("Preserve the original scope.", final_review_context)
        self.assertEqual(requests[5].sources[-1].content, repaired.model_dump_json())
        self.assertEqual(len(result.output.inputs), 2)
        cached_provider = AsyncMock()
        cached = await draft_implementation_plan(
            cached_provider, evidence, storage=storage
        )
        cached_provider.generate.assert_not_called()
        self.assertEqual(cached.output, result.output)
        audit.side_effect = ProviderUnavailableError("provider_unavailable")
        with self.assertRaises(ProviderUnavailableError):
            await draft_implementation_plan(cached_provider, evidence, storage=storage)
        cached_provider.generate.assert_not_called()
