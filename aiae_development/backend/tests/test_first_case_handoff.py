"""Exercise the Architecture approval handoff using committed workflow evidence."""

from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID

from sqlalchemy import select

from core.v1.services.agents.runtime.quality_review import ArtifactQualityReview
from core.v1.services.agents.runtime.schemas import TestCaseBaselineOutput
from core.v1.services.lifecycle.evidence_queries import deliverable_inputs
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
)
from model.database.v1 import AccessAssignment, Approval, Artifact, WorkItem
from tests.agent_stream_results import (
    LifecycleProvider,
    _agent_result,
)
from tests.agent_stream_results import (
    test_cases_result as case_result,
)
from tests.delivery_stage_results import azure_architecture
from tests.prototype_fixture import PrototypeLifecycleCase
from tests.requirements_lifecycle_fixture import RequirementsLifecycleCase
from utils.v1.enum import LifecycleStage, RoleKey


class FirstCaseHandoffTests(RequirementsLifecycleCase):
    add_input = PrototypeLifecycleCase.add_input

    async def test_case_writer_runs_during_architecture_review_then_full_review_runs(
        self,
    ):
        existing = set(
            await self.session.scalars(
                select(AccessAssignment.role_key).where(
                    AccessAssignment.system_id == self.system.id,
                    AccessAssignment.user_id == self.principal.user_id,
                )
            )
        )
        roles = (
            RoleKey.BUSINESS_OWNER,
            RoleKey.TECHNICAL_OWNER,
            RoleKey.DATA_OWNER,
            RoleKey.QA_LEAD,
        )
        self.grant_roles(*(role for role in roles if role not in existing))
        self.system.current_stage = self.conversation.stage_key = (
            LifecycleStage.SOLUTION_DESIGN
        )
        await self.session.flush()
        baseline = await self.add_input("requirement_baseline")
        for kind in deliverable_inputs("architecture_design"):
            await self.add_input(kind)
        cases = case_result()
        scenarios = sorted(
            {key for case in cases.output.cases for key in case.scenario_ids}
        )
        self.session.add(
            WorkItem(
                system_version_id=self.system.working_version_id,
                item_revision=baseline.artifact_revision,
                item_type="requirement",
                item_key="REQ-001",
                title="Contact permission",
                description="Check consent before contact.",
                acceptance_criteria="\n".join(
                    f"### {key} · Positive · Check consent" for key in scenarios
                ),
                status="approved",
            )
        )
        await self.session.commit()
        architecture = azure_architecture()
        readiness = (
            "Run offline acceptance now. Verify endpoint access before connected tests."
        )
        architecture.decisions.append(readiness)
        self.provider = LifecycleProvider([_agent_result(architecture, "a")])
        # Run the worker-owned callback after the stream closes: this fixture's
        # rollback transaction has a single connection shared by all its sessions.
        with patch(
            "core.v1.services.lifecycle.review_preparation.offer_review_draft"
        ) as offered:
            generated = await self._stream({"action": "start_architecture"})
        self.assertNotIn("workflow_failed", generated.text, generated.text)
        candidate = self._event_data(generated, "architecture_completed")[
            "architecture_artifact_id"
        ]
        stage, key, compose = offered.call_args.args
        self.assertEqual((stage, key), ("test_cases", candidate))
        pending = set(
            await self.session.scalars(
                select(Approval.status).where(Approval.subject_id == UUID(candidate))
            )
        )
        self.assertEqual(pending, {"pending"})

        @asynccontextmanager
        async def session():
            yield self.session

        self.provider = LifecycleProvider([cases])
        generate = self.enterContext(
            patch.object(self.provider, "generate", wraps=self.provider.generate)
        )
        await compose(
            ObservedProvider(self.provider, WorkflowObservations()),
            SimpleNamespace(session=session),
        )
        self.assertEqual(
            [call.args[0].response_schema for call in generate.await_args_list],
            [TestCaseBaselineOutput],
        )
        self.assertIsNone(
            await self.session.scalar(
                select(Artifact.id).where(
                    Artifact.system_id == self.system.id,
                    Artifact.kind == "test_case_baseline",
                )
            )
        )
        approved = await self._stream(
            {
                "action": "decide_architecture",
                "artifact_id": candidate,
                "decision": "approve",
            }
        )
        self.assertNotIn("workflow_failed", approved.text, approved.text)
        completed = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={"action": "start_test_cases"},
        )
        self.assertIn("waiting_for_test_case_approval", completed.text, completed.text)
        self.assertIn("Reused the prepared draft", completed.text)
        self.assertEqual(
            [call.args[0].response_schema for call in generate.await_args_list],
            [TestCaseBaselineOutput, ArtifactQualityReview],
        )
        for call in generate.await_args_list:
            self.assertTrue(
                any(
                    source.category == "architecture_design"
                    and readiness in source.content
                    for source in call.args[0].sources
                )
            )
