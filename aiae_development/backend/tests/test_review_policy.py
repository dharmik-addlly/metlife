"""Optional lifecycle reviews advance without recording a human signature."""

from unittest.mock import patch
from uuid import UUID, uuid4

from sqlalchemy import select

from core.v1.services.agents.runtime.contracts import AIRequest, AIResult
from core.v1.services.lifecycle.artifact_decision_service import ArtifactDecisionService
from core.v1.services.requirements.story_generation import StoryPlan
from core.v1.services.system import SystemService
from model.api.v1.requirements import RequirementsDecisionRequest
from model.api.v1.system import SystemUpdateRequest
from model.api.v1.workspace import WorkspaceMemberCreateRequest
from model.database.v1 import AccessAssignment, Approval, AuditEvent, Message
from tests.agent_lifecycle_fixture import AgentLifecycleCase
from tests.agent_stream_fakes import parse_sse
from tests.agent_stream_results import LifecycleProvider, requirements_result
from tests.requirements_lifecycle_fixture import RequirementsLifecycleCase
from utils.v1.enum import (
    ApprovalStatus,
    AssignmentStatus,
    ContextDecision,
    MessageKind,
    ReviewGate,
    RoleKey,
)
from utils.v1.errors import AuthorizationError, ConflictError, NotFoundError


class ContextPolicyProvider(LifecycleProvider):
    async def generate(self, request: AIRequest) -> AIResult:
        if request.response_schema is StoryPlan and not self.planned_result:
            package = next(
                s for s in request.sources if s.category == "context_package"
            )
            self.results.insert(0, requirements_result(package.artifact_id))
        return await super().generate(request)


class OptionalReviewTests(AgentLifecycleCase):
    async def test_optional_context_and_requirements_advance_without_reviewer(self):
        self.assertTrue(self.system.require_human_reviews)
        response = await SystemService.update(
            self.session,
            self.principal,
            self.system.id,
            SystemUpdateRequest(require_human_reviews=False),
            uuid4(),
        )
        self.assertFalse(response.require_human_reviews)
        self.provider = ContextPolicyProvider(self.provider.results)
        started = await self._stream({"action": "start_context"})
        question = await self.session.scalar(
            select(Message).where(
                Message.conversation_id == self.conversation.id,
                Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
            )
        )
        self.assertIsNotNone(question)
        result = await self._stream(
            {
                "action": "submit_answers",
                "question_batch_id": self._event_data(
                    started, "clarification_completed"
                )["question_batch_id"],
                "answers": [
                    {"question_id": str(question.id), "custom_answer": "India"}
                ],
            }
        )
        events = [name for name, _ in parse_sse(result.text)]
        self.assertIn("context_approval_recorded", events)
        self.assertIn("requirements_approval_recorded", events)
        self.assertEqual(events[-1], "waiting_for_data_sources")
        approvals = list(
            await self.session.scalars(
                select(Approval).where(
                    Approval.system_id == self.system.id,
                    Approval.superseded_by_id.is_(None),
                )
            )
        )
        self.assertEqual(
            {item.gate_key for item in approvals}, {"context", "requirements"}
        )
        for approval in approvals:
            self.assertTrue(approval.review_optional)
            self.assertEqual(approval.status, ApprovalStatus.APPROVED)
            self.assertIsNone(approval.approver_id)
            self.assertIsNone(approval.authority_assignment_id)
        audit = list(
            await self.session.scalars(
                select(AuditEvent).where(
                    AuditEvent.system_id == self.system.id,
                    AuditEvent.event_type == "lifecycle.review_waived",
                )
            )
        )
        self.assertCountEqual(
            [item.subject_id for item in audit], [item.id for item in approvals]
        )
        self.assertTrue(all(item.user_id is None for item in audit))


class PendingReviewPolicyTests(RequirementsLifecycleCase):
    async def test_requirements_toggle_does_not_skip_context_or_other_stages(self):
        project = await SystemService.update(
            self.session,
            self.principal,
            self.system.id,
            SystemUpdateRequest(review_gates={ReviewGate.REQUIREMENTS: False}),
            uuid4(),
        )
        self.assertTrue(project.review_gates[ReviewGate.CONTEXT])
        self.assertTrue(project.review_gates[ReviewGate.DATA_FLOW])
        self.assertFalse(project.review_gates[ReviewGate.REQUIREMENTS])
        await self.approve_context()
        events = [
            name for name, _ in parse_sse(self.requirements_started_response.text)
        ]
        self.assertIn("requirements_approval_recorded", events)
        self.assertEqual(events[-1], "waiting_for_data_sources")
        approvals = list(
            await self.session.scalars(
                select(Approval).where(
                    Approval.system_id == self.system.id,
                    Approval.superseded_by_id.is_(None),
                )
            )
        )
        self.assertIsNotNone(
            next(item for item in approvals if item.gate_key == "context").approver_id
        )
        self.assertIsNone(
            next(
                item for item in approvals if item.gate_key == "requirements"
            ).approver_id
        )
        updated = await SystemService.update(
            self.session,
            self.principal,
            self.system.id,
            SystemUpdateRequest(review_gates={ReviewGate.DATA_FLOW: False}),
            uuid4(),
        )
        self.assertFalse(updated.review_gates[ReviewGate.DATA_FLOW])
        self.assertFalse(updated.review_gates[ReviewGate.REQUIREMENTS])
        self.assertTrue(updated.review_gates[ReviewGate.DATA_MAPPING])

    async def _add_project_reviewer(self):
        from core.v1.services.workspace import AccessService

        suffix = uuid4().hex
        member = await AccessService.add_workspace_member(
            self.session,
            self.principal,
            WorkspaceMemberCreateRequest(
                password="Workspace test password!42",
                tenant_id="named-reviewer-test",
                object_id=suffix,
                email=f"{suffix}@example.com",
                role_key=RoleKey.REVIEWER,
            ),
            uuid4(),
        )
        self.session.add(
            AccessAssignment(
                system_id=self.system.id,
                user_id=member.user_id,
                role_key=RoleKey.REVIEWER,
                status=AssignmentStatus.ACTIVE,
                is_primary=False,
                assigned_by_id=self.principal.user_id,
            )
        )
        await self.session.commit()
        return self.principal.model_copy(
            update={
                "user_id": member.user_id,
                "workspace_role": RoleKey.REVIEWER,
                "is_workspace_admin": False,
            }
        )

    async def _assign_pending_context(self):
        reviewer = await self._add_project_reviewer()
        package_id = await self.draft_context()
        await SystemService.update(
            self.session,
            self.principal,
            self.system.id,
            SystemUpdateRequest(
                review_gate_approvers={ReviewGate.CONTEXT: reviewer.user_id}
            ),
            uuid4(),
        )
        return reviewer, package_id

    async def test_named_reviewer_can_resume_context_created_by_someone_else(self):
        reviewer, package_id = await self._assign_pending_context()
        self.provider = LifecycleProvider([requirements_result(package_id)])
        with patch.object(self, "principal", reviewer):
            response = await self._stream(
                {
                    "action": "decide_context_package",
                    "package_artifact_id": str(package_id),
                    "decision": "approve",
                }
            )
        self.assertEqual(response.status_code, 200, response.text)
        self._event_data(response, "requirements_completed")
        approval = await self.session.scalar(
            select(Approval).where(Approval.subject_id == package_id)
        )
        self.assertEqual(approval.approver_id, reviewer.user_id)
        self.assertEqual(approval.status, ApprovalStatus.APPROVED)

    async def test_workspace_admin_cannot_approve_for_another_named_reviewer(self):
        reviewer, package_id = await self._assign_pending_context()
        response = await self._stream(
            {
                "action": "decide_context_package",
                "package_artifact_id": str(package_id),
                "decision": "approve",
            }
        )
        self.assertEqual(response.status_code, 403, response.text)
        approval = await self.session.scalar(
            select(Approval).where(Approval.subject_id == package_id)
        )
        self.assertEqual(approval.status, ApprovalStatus.PENDING)
        self.assertEqual(approval.reviewer_ids, [str(reviewer.user_id)])
        self.assertIsNone(approval.approver_id)
        self.assertIsNone(approval.authority_assignment_id)

    async def test_legacy_reviewer_pool_is_frozen_and_only_one_can_approve(self):
        first = await self._add_project_reviewer()
        second = await self._add_project_reviewer()
        unassigned = await self._add_project_reviewer()
        self.system.review_gate_approvers = {
            ReviewGate.REQUIREMENTS: [str(first.user_id), str(second.user_id)]
        }
        await self.session.commit()
        await self.approve_context()
        event = self._event_data(
            self.requirements_started_response, "requirements_completed"
        )
        artifact_id = UUID(event["requirement_baseline_artifact_id"])
        conversation_id = UUID(event["conversation_id"])
        version_reviews = list(
            await self.session.scalars(
                select(Approval).where(Approval.subject_id == artifact_id)
            )
        )
        self.assertTrue(version_reviews)
        self.assertTrue(
            all(
                item.reviewer_ids == [str(first.user_id), str(second.user_id)]
                for item in version_reviews
            )
        )

        system_id = self.system.id
        request = RequirementsDecisionRequest(
            artifact_id=artifact_id, decision=ContextDecision.APPROVE
        )

        async def decide(principal):
            return await ArtifactDecisionService.decide(
                self.session,
                principal,
                system_id,
                conversation_id,
                request,
                uuid4(),
                artifact_kind="requirement_baseline",
                gate_key="requirements",
            )

        with self.assertRaisesRegex(AuthorizationError, "assigned to other reviewers"):
            await decide(unassigned)

        revoked = await self.session.scalar(
            select(AccessAssignment).where(
                AccessAssignment.system_id == system_id,
                AccessAssignment.user_id == first.user_id,
            )
        )
        revoked.status = AssignmentStatus.REVOKED
        await self.session.commit()
        with self.assertRaises((AuthorizationError, NotFoundError)):
            await decide(first)

        approved = await decide(second)
        self.assertEqual(approved.status, ApprovalStatus.APPROVED)
        record = await self.session.get(Approval, approved.approval_id)
        self.assertEqual(record.approver_id, second.user_id)
        authority = await self.session.get(
            AccessAssignment, record.authority_assignment_id
        )
        self.assertEqual(authority.role_key, RoleKey.REVIEWER)
        await SystemService.update(
            self.session,
            self.principal,
            self.system.id,
            SystemUpdateRequest(
                review_gate_approvers={ReviewGate.REQUIREMENTS: self.principal.user_id}
            ),
            uuid4(),
        )
        await self.session.refresh(record)
        self.assertEqual(record.reviewer_ids, [str(first.user_id), str(second.user_id)])
        self.assertEqual(record.approver_id, second.user_id)
        with self.assertRaises(ConflictError):
            await decide(second)

    async def test_reviewer_role_cannot_approve_a_legacy_role_based_gate(self):
        reviewer = await self._add_project_reviewer()
        await self.approve_context()
        event = self._event_data(
            self.requirements_started_response, "requirements_completed"
        )
        with self.assertRaisesRegex(AuthorizationError, "required approval role"):
            await ArtifactDecisionService.decide(
                self.session,
                reviewer,
                self.system.id,
                UUID(event["conversation_id"]),
                RequirementsDecisionRequest(
                    artifact_id=UUID(event["requirement_baseline_artifact_id"]),
                    decision=ContextDecision.APPROVE,
                ),
                uuid4(),
                artifact_kind="requirement_baseline",
                gate_key="requirements",
            )

    async def test_policy_change_does_not_waive_existing_pending_review(self):
        await self.approve_context()
        event = self._event_data(
            self.requirements_started_response, "requirements_completed"
        )
        await SystemService.update(
            self.session,
            self.principal,
            self.system.id,
            SystemUpdateRequest(require_human_reviews=False),
            uuid4(),
        )
        with self.assertRaisesRegex(ConflictError, "needs a human review"):
            await ArtifactDecisionService.decide(
                self.session,
                self.principal,
                self.system.id,
                UUID(event["conversation_id"]),
                RequirementsDecisionRequest(
                    artifact_id=UUID(event["requirement_baseline_artifact_id"]),
                    decision=ContextDecision.APPROVE,
                ),
                uuid4(),
                artifact_kind="requirement_baseline",
                gate_key="requirements",
                by_policy=True,
            )
