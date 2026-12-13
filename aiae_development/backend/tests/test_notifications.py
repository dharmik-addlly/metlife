"""Transactional notification routing, read isolation, and workflow resolution."""

import json
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from sqlalchemy import func, select

from core.v1.services.auth import AuthService
from core.v1.services.foundation import FoundationSeedService
from core.v1.services.notifications import service
from core.v1.services.system import SystemService
from core.v1.services.workspace.workspace_service import WorkspaceService
from model.api.v1.system import SystemCreateRequest, SystemOwnerInput
from model.database.v1 import (
    AccessAssignment,
    AgentRun,
    AgentRunEvent,
    Approval,
    Artifact,
    Conversation,
    GitHubConnection,
    GitHubDelivery,
    Message,
    Notification,
    NotificationOutbox,
    System,
    User,
)
from tests.foundation_fakes import FoundationDatabaseTestCase
from utils.v1.enum import RoleKey
from utils.v1.errors import NotFoundError
from utils.v1.section_access import KIND_GATES


class FailureReasonTests(unittest.IsolatedAsyncioTestCase):
    async def test_decode_and_semantic_failures_have_distinct_safe_explanations(self):
        run = AgentRun(
            system_id=uuid4(),
            system_version_id=uuid4(),
            correlation_id=uuid4(),
            current_stage="data_flow",
            error_code="provider_invalid_response",
        )
        for summary, expected in [
            ({"validation": {"category": "json"}}, "invalid JSON"),
            ({"validation": {"category": "schema"}}, "required format"),
            ({"failure_type": "QualityReviewError"}, "Retry this step"),
            (
                {"failure_type": "InvalidReviewResponseError"},
                "substantiate its verdict",
            ),
            ({"validation": {"category": []}}, "reachable outcomes"),
        ]:
            with self.subTest(summary=summary):
                session = AsyncMock()
                session.scalars.return_value = [
                    json.dumps({**summary, "private": "sensitive value"})
                ]
                message = await service.failure_reason(session, run)
                self.assertIn(expected, message)
                self.assertNotIn("sensitive value", message)


class NotificationTests(FoundationDatabaseTestCase, unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await self.open_foundation_database()
        await FoundationSeedService.seed(self.session, self.foundation_config)
        self.admin = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)
        self.project = await SystemService.create(
            self.session,
            self.admin,
            SystemCreateRequest(
                system_key=f"notifications-{uuid4().hex[:8]}",
                market_code="JP",
                lifecycle_template_key="standard",
                owners=[
                    SystemOwnerInput(
                        user_id=self.admin.user_id,
                        role_key=RoleKey.PROJECT_OWNER,
                        is_primary=True,
                    )
                ],
            ),
            uuid4(),
        )

    async def asyncTearDown(self):
        await self.close_foundation_database()

    async def test_projection_notifies_only_on_actual_changes(self):
        with patch.object(
            service, "signal_recipient", new_callable=AsyncMock
        ) as signal:
            args = (
                self.session,
                self.admin.workspace_id,
                self.project.id,
                {self.admin.user_id},
            )
            fields = dict(
                key="live-test", kind="approval_required", title="Review needed"
            )
            await service.put(*args, **fields)
            await service.put(*args, **fields)
            signal.assert_awaited_once_with(
                self.session, self.admin.workspace_id, self.admin.user_id
            )
            await service.put(*args, **{**fields, "title": "Ready for review"})
            self.assertEqual(signal.await_count, 2)

    async def person(self, role="reviewer"):
        user = User(
            tenant_id="test",
            object_id=uuid4().hex,
            email=f"person-{uuid4().hex}@example.com",
            status="active",
        )
        self.session.add(user)
        await self.session.flush()
        self.session.add_all(
            [
                AccessAssignment(
                    user_id=user.id,
                    workspace_id=self.admin.workspace_id,
                    role_key="reviewer",
                    status="active",
                    is_primary=False,
                    assigned_by_id=self.admin.user_id,
                ),
                AccessAssignment(
                    user_id=user.id,
                    system_id=self.project.id,
                    role_key=role,
                    status="active",
                    is_primary=False,
                    assigned_by_id=self.admin.user_id,
                ),
            ]
        )
        await self.session.flush()
        principal = self.admin.model_copy(
            update={
                "user_id": user.id,
                "email": user.email,
                "is_workspace_admin": False,
                "workspace_role": RoleKey.REVIEWER,
            }
        )
        return user, principal

    async def review(self, user, revision=1, kind="requirement_baseline"):
        artifact = Artifact(
            system_id=self.project.id,
            introduced_in_version_id=self.project.working_version_id,
            created_by_id=self.admin.user_id,
            kind=kind,
            ingestion_method="generated",
            scan_status="not_scanned",
            extraction_status="pending",
            artifact_revision=revision,
            classification="internal",
        )
        self.session.add(artifact)
        await self.session.flush()
        approval = Approval(
            approval_group_id=uuid4(),
            system_id=self.project.id,
            system_version_id=self.project.working_version_id,
            gate_key=KIND_GATES[kind],
            subject_type="artifact",
            subject_id=artifact.id,
            required_role_key="business_owner",
            assigned_user_ids=[str(user.id)],
            requested_by_id=self.admin.user_id,
            status="pending",
        )
        self.session.add(approval)
        await self.session.flush()
        return approval

    async def test_named_reviewer_receives_one_persistent_item_not_all_admins(self):
        user, principal = await self.person()
        await self.review(user)
        self.assertGreater(
            await self.session.scalar(
                select(func.count()).select_from(NotificationOutbox)
            ),
            0,
        )
        await service.refresh(self.session, self.admin)
        await service.refresh(self.session, self.admin)
        rows = list(
            await self.session.scalars(
                select(Notification).where(
                    Notification.system_id == self.project.id,
                    Notification.kind == "approval_required",
                )
            )
        )
        self.assertEqual([row.user_id for row in rows], [user.id])
        page = await service.list_notifications(self.session, principal)
        self.assertTrue(
            any(row["kind"] == "approval_required" for row in page["items"])
        )
        self.assertIn("version=1", rows[0].href)

    async def test_read_state_persists_and_cannot_be_changed_by_someone_else(self):
        user, principal = await self.person()
        await self.review(user)
        await service.refresh(self.session, self.admin)
        row = await self.session.scalar(
            select(Notification).where(
                Notification.system_id == self.project.id,
                Notification.kind == "approval_required",
            )
        )
        with self.assertRaises(NotFoundError):
            await service.mark_read(self.session, self.admin, row.id, True)
        await service.mark_read(self.session, principal, row.id, True)
        await service.refresh(self.session, principal)
        self.assertIsNotNone(row.read_at)
        await service.read_all(self.session, principal, self.project.id)
        counts = await service.counts(self.session, principal, self.project.id)
        self.assertEqual(counts["needs_action"], 1)
        self.assertEqual(counts["unread"], 0)

    async def test_reassignment_and_new_revision_supersede_old_action(self):
        user, principal = await self.person()
        await self.review(user)
        await service.refresh(self.session, self.admin)
        old = await self.session.scalar(
            select(Notification).where(
                Notification.system_id == self.project.id,
                Notification.kind == "approval_required",
            )
        )
        await self.review(user, revision=2)
        await service.refresh(self.session, principal)
        self.assertEqual(old.state, "superseded")
        self.assertFalse(old.requires_action)
        self.assertEqual(
            (await service.counts(self.session, principal))["needs_action"], 1
        )

    async def test_archived_project_and_revoked_membership_are_hidden(self):
        user, principal = await self.person()
        await self.review(user)
        await service.refresh(self.session, self.admin)
        from model.database.v1 import System

        project = await self.session.get(System, self.project.id)
        project.status = "archived"
        await self.session.flush()
        await service.refresh(self.session, self.admin)
        self.assertEqual(
            (
                await service.list_notifications(
                    self.session, principal, system_id=self.project.id
                )
            )["total"],
            0,
        )
        self.assertEqual(
            (await service.counts(self.session, principal))["needs_action"], 0
        )

    async def test_outbox_rolls_back_with_failed_business_transaction(self):
        initial = await self.session.scalar(
            select(func.count()).select_from(NotificationOutbox)
        )
        nested = await self.session.begin_nested()
        user, _ = await self.person()
        await self.review(user)
        self.assertGreater(
            await self.session.scalar(
                select(func.count()).select_from(NotificationOutbox)
            ),
            initial,
        )
        await nested.rollback()
        self.assertEqual(
            await self.session.scalar(
                select(func.count()).select_from(NotificationOutbox)
            ),
            initial,
        )

    async def test_clarifications_only_latest_batch_and_saved_answers_resolve(self):
        user, principal = await self.person()
        project = await self.session.get(System, self.project.id)
        project.current_stage = "context"
        conversation = Conversation(
            system_id=project.id,
            system_version_id=project.working_version_id,
            created_by_id=user.id,
            stage_key="context",
            status="open",
        )
        self.session.add(conversation)
        await self.session.flush()
        questions = []
        for sequence in (1, 2):
            question = Message(
                conversation_id=conversation.id,
                sender_type="agent",
                sequence_no=sequence,
                body="What should happen?",
                message_kind="clarification_question",
                is_required=True,
                question_batch_id=uuid4(),
            )
            self.session.add(question)
            await self.session.flush()
            questions.append(question)
        await service.refresh(self.session, principal)
        pending = list(
            await self.session.scalars(
                select(Notification).where(
                    Notification.kind == "human_input_required",
                    Notification.system_id == self.project.id,
                )
            )
        )
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0].subject_id, questions[-1].question_batch_id)
        self.session.add(
            Message(
                conversation_id=conversation.id,
                sender_type="user",
                sender_id=user.id,
                sequence_no=3,
                body="Use the agreed default.",
                message_kind="clarification_answer",
                reply_to_message_id=questions[-1].id,
            )
        )
        await self.session.flush()
        await service.refresh(self.session, principal)
        self.assertEqual(pending[0].state, "resolved")
        self.assertEqual(
            (await service.counts(self.session, principal))["needs_action"], 0
        )

    async def test_project_scope_pagination_and_revocation(self):
        user, principal = await self.person()
        await self.review(user)
        await service.refresh(self.session, principal)
        page = await service.list_notifications(
            self.session,
            principal,
            system_id=self.project.id,
            limit=1,
            offset=0,
        )
        self.assertEqual(len(page["items"]), 1)
        self.assertEqual(page["items"][0]["system_id"], self.project.id)
        self.assertEqual(
            (
                await service.list_notifications(
                    self.session,
                    principal,
                    system_id=uuid4(),
                )
            )["total"],
            0,
        )
        assignment = await self.session.scalar(
            select(AccessAssignment).where(
                AccessAssignment.system_id == self.project.id,
                AccessAssignment.user_id == user.id,
            )
        )
        assignment.status = "revoked"
        await self.session.flush()
        await service.refresh(self.session, self.admin)
        self.assertEqual(
            (
                await service.list_notifications(
                    self.session,
                    principal,
                    system_id=self.project.id,
                )
            )["total"],
            0,
        )
        with self.assertRaises(NotFoundError):
            await service.mark_read(
                self.session, principal, page["items"][0]["id"], True
            )

    async def test_terminal_incident_is_personal_and_recovery_supersedes_it(self):
        owner, principal = await self.person("project_owner")
        run = AgentRun(
            system_id=self.project.id,
            system_version_id=self.project.working_version_id,
            created_by_id=self.admin.user_id,
            action="start_requirements",
            request_payload={"action": "start_requirements"},
            request_hash="a" * 64,
            status="failed",
            current_stage="requirements",
            error_code="provider_safety",
            correlation_id=uuid4(),
        )
        self.session.add(run)
        await self.session.flush()
        await service.refresh(self.session, principal)
        incident = await self.session.scalar(
            select(Notification).where(
                Notification.kind == "workflow_attention",
                Notification.user_id == owner.id,
            )
        )
        self.assertIsNotNone(incident)
        self.assertEqual(incident.subject_id, run.id)
        run.status = "completed"
        run.error_code = None
        await self.session.flush()
        await service.refresh(self.session, principal)
        self.assertEqual(incident.state, "resolved")
        self.assertFalse(incident.requires_action)

    async def test_build_alerts_stay_in_engineering_and_old_notices_stay_in_history(
        self,
    ):
        owner, business = await self.person("project_owner")
        _, technical = await self.person("technical_owner")
        project = await self.session.get(System, self.project.id)
        project.current_stage = "build"
        run = AgentRun(
            system_id=self.project.id,
            system_version_id=self.project.working_version_id,
            created_by_id=owner.id,
            action="start_build",
            request_payload={"action": "start_build"},
            request_hash="a" * 64,
            status="failed",
            current_stage="build",
            error_code="provider_unavailable",
            correlation_id=uuid4(),
        )
        self.session.add(run)
        await self.session.flush()
        await service.project_notifications(self.session, self.project.id)
        await service.refresh(self.session, business)
        self.assertEqual(
            await WorkspaceService.build_alerts(self.session, business), []
        )
        self.assertEqual(
            [
                x.run_id
                for x in await WorkspaceService.build_alerts(self.session, technical)
            ],
            [run.id],
        )
        for person in (self.admin, business, technical):
            self.assertFalse(
                await self.session.scalar(
                    select(Notification.id).where(
                        Notification.system_id == self.project.id,
                        Notification.user_id == person.user_id,
                        Notification.kind == "workflow_attention",
                    )
                )
            )
        # Pre-upgrade deliveries can still be active and unread on a paused project.
        await service.put(
            self.session,
            self.admin.workspace_id,
            self.project.id,
            {owner.id},
            key=f"incident:{run.id}",
            kind="workflow_attention",
            section="Code build",
            title="Workflow requires attention: Code build",
            subject_id=run.id,
        )
        baseline = await service.counts(self.session, business, self.project.id)

        async def incidents(**options):
            page = await service.list_notifications(
                self.session, business, system_id=self.project.id, **options
            )
            return [i for i in page["items"] if i["kind"] == "workflow_attention"]

        self.assertEqual(await incidents(), [])
        self.assertEqual(await incidents(unread_only=True), [])
        (archived,) = await incidents(view="history")
        self.assertFalse(archived["requires_action"])
        self.assertNotIn("requires attention", archived["title"].lower())
        self.assertEqual(archived["state"], "superseded")
        self.assertEqual(baseline["needs_action"], 0)
        row = await self.session.get(Notification, archived["id"])
        await service.read_all(self.session, business, self.project.id)
        await self.session.refresh(row)
        self.assertIsNone(row.read_at)
        await service.mark_read(self.session, business, row.id, True)
        await service.mark_read(self.session, business, row.id, False)
        self.assertEqual(
            await service.counts(self.session, business, self.project.id),
            {"unread": 0, "needs_action": 0},
        )
        detail = await service.notification_detail(self.session, business, row.id)
        self.assertEqual(detail["state"], "superseded")
        self.assertFalse(detail["requires_action"])
        self.assertIsNone(detail["href"])
        self.assertFalse(detail["guidance"])
        self.assertIn("earlier", detail["message"].lower())
        self.assertEqual(run.status, "failed")

    async def test_provider_failure_reaches_engineering_across_stages(self):
        owner, business = await self.person("project_owner")
        _, technical = await self.person("technical_owner")
        project = await self.session.get(System, self.project.id)
        for phase, stage, action, expected_path in [
            (
                "synthetic_data",
                "synthetic_data",
                "start_synthetic_data",
                "synthetic-data/data",
            ),
            (
                "interactive_prototype",
                "prototype",
                "start_prototype",
                "interactive-prototype/prototype",
            ),
        ]:
            with self.subTest(phase=phase):
                project.current_stage = phase
                run = AgentRun(
                    system_id=project.id,
                    system_version_id=project.working_version_id,
                    created_by_id=owner.id,
                    action=action,
                    request_payload={"action": action},
                    request_hash="c" * 64,
                    status="failed",
                    current_stage=stage,
                    error_code="provider_invalid_response",
                    correlation_id=uuid4(),
                )
                self.session.add(run)
                await self.session.flush()
                await service.project_notifications(self.session, project.id)
                inbox = await service.list_notifications(
                    self.session, business, system_id=project.id
                )
                self.assertFalse(
                    any(i["kind"] == "workflow_attention" for i in inbox["items"])
                )
                for actor in (technical, self.admin):
                    (alert,) = await WorkspaceService.workflow_alerts(
                        self.session, actor
                    )
                    self.assertEqual(alert.run_id, run.id)
                    self.assertEqual(alert.path, expected_path)
                self.assertEqual(
                    await WorkspaceService.workflow_alerts(self.session, business), []
                )
                self.assertEqual(
                    await WorkspaceService.build_alerts(self.session, technical), []
                )
                await service.put(
                    self.session,
                    self.admin.workspace_id,
                    project.id,
                    {owner.id},
                    key=f"incident:{run.id}",
                    kind="workflow_attention",
                    section=stage,
                    subject_id=run.id,
                    title="Earlier provider failure",
                )
                inbox = await service.list_notifications(
                    self.session, business, system_id=project.id
                )
                self.assertFalse(
                    any(i["kind"] == "workflow_attention" for i in inbox["items"])
                )
                history = await service.list_notifications(
                    self.session, business, system_id=project.id, view="history"
                )
                self.assertTrue(
                    any(i["kind"] == "workflow_attention" for i in history["items"])
                )
                run.status = "queued"
                await self.session.flush()
                self.assertEqual(
                    await WorkspaceService.workflow_alerts(self.session, technical), []
                )

    async def test_repository_delivery_stays_actionable_for_engineering_until_recovery(
        self,
    ):
        _, business = await self.person("project_owner")
        reviewer, technical = await self.person("technical_owner")
        approval = await self.review(reviewer, kind="build_candidate")
        connection = GitHubConnection(
            workspace_id=self.admin.workspace_id,
            system_id=self.project.id,
            connected_by_id=self.admin.user_id,
            github_user_id=42,
            account_login="test",
            authorized_repository_ids=[123],
            status="connected",
        )
        self.session.add(connection)
        await self.session.flush()
        delivery = GitHubDelivery(
            system_id=self.project.id,
            artifact_id=approval.subject_id,
            connection_id=connection.id,
            repository_id=123,
            source_sha256="a" * 64,
            receipt={"status": "blocked"},
        )
        self.session.add(delivery)
        await self.session.flush()
        await service.project_notifications(self.session, self.project.id)
        self.assertFalse(
            await self.session.scalar(
                select(Notification.id).where(
                    Notification.user_id == business.user_id,
                    Notification.subject_id == delivery.id,
                )
            )
        )
        row = await self.session.scalar(
            select(Notification).where(
                Notification.user_id == technical.user_id,
                Notification.subject_id == delivery.id,
            )
        )
        self.assertTrue(row.requires_action)
        row.read_at = datetime.now(UTC) - timedelta(days=3)
        await self.session.flush()
        page = await service.list_notifications(
            self.session, technical, system_id=self.project.id
        )
        self.assertIn(row.id, [i["id"] for i in page["items"]])
        for assignment in await self.session.scalars(
            select(AccessAssignment).where(
                AccessAssignment.system_id == self.project.id,
                AccessAssignment.role_key == "technical_owner",
            )
        ):
            assignment.status = "revoked"
        await self.session.flush()
        await service.project_notifications(self.session, self.project.id)
        recipients = await self.session.scalars(
            select(Notification.user_id).where(
                Notification.subject_id == delivery.id,
                Notification.state == "active",
            )
        )
        self.assertEqual(set(recipients), {self.admin.user_id})
        delivery.receipt = {"status": "delivered"}
        await self.session.flush()
        await service.project_notifications(self.session, self.project.id)
        history = await service.list_notifications(
            self.session, self.admin, system_id=self.project.id, view="history"
        )
        archived_delivery = await self.session.scalar(
            select(Notification.id).where(
                Notification.subject_id == delivery.id,
                Notification.user_id == self.admin.user_id,
            )
        )
        self.assertIn(archived_delivery, [i["id"] for i in history["items"]])

    async def test_recorded_check_failure_does_not_duplicate_a_current_build_decision(
        self,
    ):
        project = await self.session.get(System, self.project.id)
        project.current_stage = "build"
        run = AgentRun(
            system_id=self.project.id,
            system_version_id=self.project.working_version_id,
            created_by_id=self.admin.user_id,
            correlation_id=uuid4(),
            action="start_build",
            request_payload={"action": "start_build"},
            request_hash="d" * 64,
            status="waiting_human",
            current_stage="build",
            error_code="build_decision_required",
        )
        self.session.add(run)
        await self.session.flush()
        self.session.add(
            AgentRunEvent(
                run_id=run.id,
                sequence=1,
                event_type="build_checks_failed",
                payload={},
                correlation_id=run.correlation_id,
            )
        )
        await self.session.flush()
        await service.project_notifications(self.session, self.project.id)
        page = await service.list_notifications(
            self.session, self.admin, system_id=self.project.id
        )
        self.assertIn("human_input_required", [item["kind"] for item in page["items"]])
        self.assertNotIn("workflow_attention", [item["kind"] for item in page["items"]])
        self.assertEqual(
            await WorkspaceService.build_alerts(self.session, self.admin), []
        )

    async def test_reassignment_resolves_old_recipient_and_routes_new_reviewer(self):
        first, first_principal = await self.person()
        second, second_principal = await self.person()
        approval = await self.review(first)
        await service.refresh(self.session, first_principal)
        old = await self.session.scalar(
            select(Notification).where(
                Notification.kind == "approval_required",
                Notification.user_id == first.id,
            )
        )
        approval.assigned_user_ids = [str(second.id)]
        await self.session.flush()
        await service.refresh(self.session, second_principal)
        self.assertEqual(old.state, "superseded")
        self.assertEqual(
            (await service.counts(self.session, first_principal))["needs_action"], 0
        )
        self.assertEqual(
            (await service.counts(self.session, second_principal))["needs_action"], 1
        )

    async def test_combined_assignments_are_informational_without_section_links(self):
        user, principal = await self.person()
        project = await self.session.get(System, self.project.id)
        project.review_gate_approvers = {
            "requirements": [str(user.id)],
            "architecture": [str(user.id)],
        }
        await self.session.flush()
        page = await service.list_notifications(
            self.session, principal, system_id=project.id
        )
        assignment = next(item for item in page["items"] if item["section_count"] == 2)
        self.assertEqual(assignment["kind"], "assignment_changed")
        self.assertTrue(assignment["opens_details"])
        self.assertIsNone(assignment["href"])
        detail = await service.notification_detail(
            self.session, principal, assignment["id"]
        )
        self.assertEqual(
            {item["label"] for item in detail["sections"]},
            {
                "Business requirements",
                "Architecture",
            },
        )
        self.assertTrue(all(item["href"] is None for item in detail["sections"]))
        self.assertIn("separate notification", detail["guidance"])
        self.assertFalse(detail["requires_action"])
        with self.assertRaises(NotFoundError):
            await service.notification_detail(
                self.session, self.admin, assignment["id"]
            )

    async def test_admin_assignment_cannot_link_into_a_locked_section(self):
        project = await self.session.get(System, self.project.id)
        project.review_gate_approvers = {"architecture": [str(self.admin.user_id)]}
        await self.session.flush()
        page = await service.list_notifications(
            self.session, self.admin, system_id=project.id
        )
        assignment = next(
            item for item in page["items"] if item["section"] == "Architecture"
        )
        detail = await service.notification_detail(
            self.session, self.admin, assignment["id"]
        )
        self.assertIsNone(detail["href"])
        self.assertIsNone(detail["sections"][0]["href"])

    async def test_reviewer_replacement_informs_all_project_members_once(self):
        previous, _ = await self.person()
        previous.username = "jack"
        replacement, _ = await self.person()
        replacement.username = "sam"
        observer, _ = await self.person()
        outsider, _ = await self.person()
        outsider_assignment = await self.session.scalar(
            select(AccessAssignment).where(
                AccessAssignment.system_id == self.project.id,
                AccessAssignment.user_id == outsider.id,
            )
        )
        outsider_assignment.status = "revoked"
        project = await self.session.get(System, self.project.id)
        project.review_gate_approvers = {
            "data_flow": str(previous.id),
            "architecture": str(previous.id),
        }
        await self.session.flush()
        await service.refresh(self.session, self.admin)
        project.review_gate_approvers = {
            "data_flow": str(replacement.id),
            "architecture": str(replacement.id),
        }
        await self.session.flush()
        await service.refresh(self.session, self.admin)
        notices = list(
            await self.session.scalars(
                select(Notification).where(
                    Notification.system_id == project.id,
                    Notification.title == "Project reviewer responsibilities updated",
                )
            )
        )
        self.assertEqual(
            {notice.user_id for notice in notices},
            {self.admin.user_id, previous.id, replacement.id, observer.id},
        )
        for notice in notices:
            self.assertFalse(notice.requires_action)
            self.assertIsNone(notice.href)
            self.assertIn("Sam", notice.details["message"])
            self.assertIn("Jack", notice.details["message"])
            self.assertEqual(len(notice.details["sections"]), 2)
        detail = await service.notification_detail(
            self.session,
            self.admin,
            next(
                notice.id for notice in notices if notice.user_id == self.admin.user_id
            ),
        )
        self.assertTrue(
            all(
                section["previous_reviewers"] == ["Jack"]
                for section in detail["sections"]
            )
        )
        self.assertTrue(
            all(section["reviewers"] == ["Sam"] for section in detail["sections"])
        )
        await service.refresh(self.session, self.admin)
        count = await self.session.scalar(
            select(func.count())
            .select_from(Notification)
            .where(
                Notification.system_id == project.id,
                Notification.title == "Project reviewer responsibilities updated",
            )
        )
        self.assertEqual(count, 4)

    async def test_completed_review_names_approver_and_next_assigned_reviewer(self):
        reviewer, principal = await self.person()
        reviewer.username = "jack"
        next_user, _ = await self.person()
        next_user.username = "sam"
        later_user, _ = await self.person()
        later_user.username = "ana"
        project = await self.session.get(System, self.project.id)
        project.review_gate_approvers = {
            "data_mapping": str(reviewer.id),
            "data_flow": str(next_user.id),
            "data_model": str(later_user.id),
        }
        first = await self.review(reviewer, kind="data_mapping_feasibility")
        page = await service.list_notifications(
            self.session, principal, system_id=self.project.id
        )
        notice = next(
            item for item in page["items"] if item["kind"] == "approval_required"
        )
        first.status = "approved"
        first.approver_id = reviewer.id
        first.decided_at = datetime.now(UTC)
        following = await self.review(next_user, kind="data_flow_design")
        await self.session.flush()
        detail = await service.notification_detail(
            self.session, principal, notice["id"]
        )
        self.assertEqual(detail["title"], "Field mapping approved")
        self.assertIn("Jack", detail["message"])
        self.assertIn("Data flow", detail["guidance"])
        self.assertIn("Sam", detail["guidance"])
        self.assertNotIn("Ana", detail["guidance"])
        self.assertNotIn("If a section link", detail["guidance"])
        self.assertIsNone(detail["href"])
        next_notice = await self.session.scalar(
            select(Notification).where(
                Notification.subject_id == following.id,
                Notification.user_id == next_user.id,
            )
        )
        next_principal = await AuthService.resolve_worker_principal(
            self.session, next_user.id, self.project.id
        )
        next_detail = await service.notification_detail(
            self.session, next_principal, next_notice.id
        )
        self.assertIn("ER diagram", next_detail["guidance"])
        self.assertIn("Ana", next_detail["guidance"])

    async def test_two_approval_roles_for_one_section_produce_one_review_item(self):
        user, principal = await self.person()
        first = await self.review(user, kind="data_flow_design")
        self.session.add(
            Approval(
                approval_group_id=first.approval_group_id,
                system_id=self.project.id,
                system_version_id=self.project.working_version_id,
                gate_key="data_flow",
                subject_type="artifact",
                subject_id=first.subject_id,
                required_role_key="technical_owner",
                assigned_user_ids=[str(user.id)],
                requested_by_id=self.admin.user_id,
                status="pending",
            )
        )
        await self.session.flush()
        page = await service.list_notifications(
            self.session, principal, system_id=self.project.id
        )
        reviews = [
            item for item in page["items"] if item["kind"] == "approval_required"
        ]
        self.assertEqual(len(reviews), 1)
        item = reviews[0]
        self.assertEqual(item["section_count"], 1)
        self.assertEqual(len(item["notification_ids"]), 2)
        self.assertEqual(item["title"], "Review and approval required: Data flow")
        detail = await service.notification_detail(self.session, principal, item["id"])
        self.assertEqual(len(detail["sections"]), 1)
        self.assertEqual(detail["sections"][0]["label"], "Data flow")
        self.assertEqual(
            detail["href"], f"/systems/{self.project.id}/data/flow?version=1"
        )
        self.assertEqual(detail["href"], detail["sections"][0]["href"])
        self.assertFalse(detail["opens_details"])
        self.assertIn("This section", detail["message"])
        counts = await service.counts(self.session, principal, self.project.id)
        self.assertEqual(counts["needs_action"], 1)
        await service.mark_read(
            self.session, principal, item["id"], True, item["notification_ids"]
        )
        rows = await self.session.scalars(
            select(Notification).where(Notification.id.in_(item["notification_ids"]))
        )
        self.assertTrue(all(row.read_at for row in rows))

    async def test_review_stays_one_item_through_partial_approval_and_history(self):
        user, principal = await self.person()
        first = await self.review(user)
        second = Approval(
            approval_group_id=first.approval_group_id,
            system_id=self.project.id,
            system_version_id=self.project.working_version_id,
            gate_key=first.gate_key,
            subject_type="artifact",
            subject_id=first.subject_id,
            required_role_key="technical_owner",
            assigned_user_ids=[str(user.id)],
            requested_by_id=self.admin.user_id,
            status="pending",
        )
        self.session.add(second)
        await self.session.flush()
        await service.refresh(self.session, principal)
        await service.read_all(self.session, principal, self.project.id)
        rows = {
            notice.subject_id: notice
            for notice in await self.session.scalars(
                select(Notification).where(
                    Notification.kind == "approval_required",
                    Notification.user_id == user.id,
                )
            )
        }
        first.status = "approved"
        first.approver_id = user.id
        first.decided_at = datetime.now(UTC)
        old_read = datetime.now(UTC) - timedelta(days=2)
        rows[first.id].read_at = old_read
        rows[second.id].read_at = None
        await self.session.flush()

        async def reviews(**options):
            page = await service.list_notifications(
                self.session, principal, system_id=self.project.id, **options
            )
            return [
                item for item in page["items"] if item["kind"] == "approval_required"
            ]

        inbox = await reviews(unread_only=True)
        self.assertEqual(len(inbox), 1)
        self.assertEqual(
            set(inbox[0]["notification_ids"]), {row.id for row in rows.values()}
        )
        self.assertEqual(inbox[0]["state"], "active")
        self.assertTrue(inbox[0]["requires_action"])
        self.assertEqual(await reviews(view="history"), [])
        detail = await service.notification_detail(
            self.session, principal, rows[first.id].id
        )
        self.assertEqual(detail["state"], "active")
        self.assertEqual(len(detail["sections"]), 1)
        self.assertTrue(detail["sections"][0]["href"].endswith("?version=1"))

        second.status = "approved"
        second.approver_id = user.id
        second.decided_at = datetime.now(UTC)
        await self.session.flush()
        self.assertEqual(
            [(item["state"], item["section_revision"]) for item in await reviews()],
            [("resolved", 1)],
        )
        self.assertEqual(
            await service.counts(self.session, principal, self.project.id),
            {"unread": 1, "needs_action": 0},
        )
        rows[second.id].read_at = old_read
        await self.session.flush()
        self.assertEqual(await reviews(), [])
        self.assertEqual(len(await reviews(view="history")), 1)

        await self.review(user, revision=2)
        page = await reviews()
        self.assertEqual(
            [(item["state"], item["section_revision"]) for item in page],
            [("active", 2)],
        )
        self.assertEqual(len(await reviews(view="history")), 1)

    async def test_actionable_reviews_are_separate_per_section_and_revalidated_on_open(
        self,
    ):
        user, principal = await self.person()
        first = await self.review(user)
        second = await self.review(user, kind="architecture_design")
        page = await service.list_notifications(
            self.session, principal, system_id=self.project.id
        )
        groups = [item for item in page["items"] if item["kind"] == "approval_required"]
        self.assertEqual(len(groups), 2)
        self.assertTrue(all(item["section_count"] == 1 for item in groups))
        self.assertTrue(all(len(item["notification_ids"]) == 1 for item in groups))
        notice = await self.session.scalar(
            select(Notification).where(
                Notification.subject_id == first.id, Notification.user_id == user.id
            )
        )
        group = next(item for item in groups if item["id"] == notice.id)
        self.assertFalse(group["opens_details"])
        detail = await service.notification_detail(self.session, principal, group["id"])
        self.assertTrue(all(item["href"] for item in detail["sections"]))
        await service.mark_read(
            self.session, principal, group["id"], True, group["notification_ids"]
        )
        self.assertTrue(
            all(
                row.read_at
                for row in await self.session.scalars(
                    select(Notification).where(
                        Notification.id.in_(group["notification_ids"]),
                    )
                )
            )
        )
        first.status = "approved"
        first.approver_id = user.id
        first.decided_at = datetime.now(UTC)
        await self.session.flush()
        await service.refresh(self.session, principal)
        page = await service.list_notifications(
            self.session, principal, system_id=self.project.id
        )
        pending = next(
            item
            for item in page["items"]
            if item["kind"] == "approval_required" and item["state"] == "active"
        )
        self.assertEqual(pending["section_count"], 1)
        self.assertFalse(pending["opens_details"])
        detail = await service.notification_detail(
            self.session, principal, pending["id"]
        )
        self.assertIn("design/architecture", detail["href"])
        second.assigned_user_ids = [str(self.admin.user_id)]
        await self.session.flush()
        detail = await service.notification_detail(
            self.session, principal, pending["id"]
        )
        self.assertIsNone(detail["href"])
        self.assertTrue(detail["opens_details"])

    async def test_read_items_move_to_history_after_24_hours_unread_items_remain(self):
        now = datetime.now(UTC)
        for key, occurred, read_at in (
            ("old-read", now - timedelta(days=3), now - timedelta(hours=25)),
            ("old-unread", now - timedelta(days=10), None),
            ("recent-read", now - timedelta(hours=2), now - timedelta(hours=1)),
        ):
            await service.put(
                self.session,
                self.admin.workspace_id,
                self.project.id,
                {self.admin.user_id},
                key=key,
                kind="assignment_changed",
                title=key,
                occurred_at=occurred,
                actionable=False,
            )
            row = await self.session.scalar(
                select(Notification).where(
                    Notification.event_key == service.identity(key)
                )
            )
            row.read_at = read_at
        await self.session.flush()
        inbox = await service.list_notifications(
            self.session, self.admin, system_id=self.project.id
        )
        self.assertEqual(
            [item["title"] for item in inbox["items"]], ["recent-read", "old-unread"]
        )
        history = await service.list_notifications(
            self.session, self.admin, system_id=self.project.id, view="history"
        )
        self.assertEqual([item["title"] for item in history["items"]], ["old-read"])
        old = history["items"][0]
        original_read = old["read_at"]
        await service.mark_read(self.session, self.admin, old["id"], True)
        history = await service.list_notifications(
            self.session, self.admin, system_id=self.project.id, view="history"
        )
        self.assertEqual(history["items"][0]["read_at"], original_read)
        await service.mark_read(self.session, self.admin, old["id"], False)
        history = await service.list_notifications(
            self.session, self.admin, system_id=self.project.id, view="history"
        )
        self.assertEqual(history["total"], 0)
        self.assertEqual(
            (await service.counts(self.session, self.admin, self.project.id))["unread"],
            2,
        )

    async def test_failure_details_explain_recovery_without_leaking_internal_messages(
        self,
    ):
        user, principal = await self.person("project_owner")
        run = AgentRun(
            system_id=self.project.id,
            system_version_id=self.project.working_version_id,
            created_by_id=self.admin.user_id,
            action="start_requirements",
            request_payload={"action": "start_requirements"},
            request_hash="b" * 64,
            status="failed",
            current_stage="requirements",
            error_code="provider_safety",
            current_message="INTERNAL_STACK_SHOULD_NOT_BE_EXPOSED",
            correlation_id=uuid4(),
        )
        self.session.add(run)
        await self.session.flush()
        page = await service.list_notifications(
            self.session, principal, system_id=self.project.id
        )
        item = next(
            item for item in page["items"] if item["kind"] == "workflow_attention"
        )
        self.assertTrue(item["opens_details"])
        detail = await service.notification_detail(self.session, principal, item["id"])
        self.assertIn("saved work", detail["message"])
        self.assertIn("retry", detail["guidance"])
        self.assertIsNone(detail["href"])
        self.assertNotIn("INTERNAL_STACK", str(detail))

    async def test_existing_assignment_notices_are_combined_without_locked_links(self):
        user, principal = await self.person()
        at = datetime.now(UTC)
        for label in ("Architecture", "Field mapping"):
            await service.put(
                self.session,
                self.admin.workspace_id,
                self.project.id,
                {user.id},
                key=f"legacy-{label}",
                kind="assignment_changed",
                title=f"You are now a reviewer for {label}.",
                section=label,
                href=f"/systems/{self.project.id}/design/architecture",
                occurred_at=at,
                actionable=False,
            )
        page = await service.list_notifications(
            self.session, principal, system_id=self.project.id
        )
        combined = next(item for item in page["items"] if item["section_count"] == 2)
        self.assertIsNone(combined["href"])
        detail = await service.notification_detail(
            self.session, principal, combined["id"]
        )
        self.assertEqual(len(detail["sections"]), 2)
        self.assertTrue(all(section["href"] is None for section in detail["sections"]))

    async def test_group_pagination_and_batch_read_are_recipient_scoped(self):
        now = datetime.now(UTC)
        for index in range(25):
            await service.put(
                self.session,
                self.admin.workspace_id,
                self.project.id,
                {self.admin.user_id},
                key=f"notice-{index}",
                kind="assignment_changed",
                title=f"Notice {index}",
                occurred_at=now - timedelta(minutes=index),
                actionable=False,
            )
        first = await service.list_notifications(
            self.session, self.admin, system_id=self.project.id
        )
        second = await service.list_notifications(
            self.session, self.admin, system_id=self.project.id, offset=20
        )
        self.assertEqual(first["total"], 25)
        self.assertEqual(len(first["items"]), 20)
        self.assertEqual(len(second["items"]), 5)
        self.assertEqual(first["items"][0]["title"], "Notice 0")
        self.assertEqual(second["items"][-1]["title"], "Notice 24")
        user, principal = await self.person()
        await service.put(
            self.session,
            self.admin.workspace_id,
            self.project.id,
            {user.id},
            key="personal",
            kind="assignment_changed",
            title="Personal assignment",
            actionable=False,
        )
        personal = await self.session.scalar(
            select(Notification).where(
                Notification.event_key == service.identity("personal")
            )
        )
        with self.assertRaises(NotFoundError):
            await service.mark_read(
                self.session, self.admin, first["items"][0]["id"], True, [personal.id]
            )
        own = await self.session.get(Notification, first["items"][0]["id"])
        self.assertIsNone(own.read_at)
