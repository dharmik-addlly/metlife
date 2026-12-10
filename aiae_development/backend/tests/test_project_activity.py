import importlib.util
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text

from core.v1.services.auth import AuthService, get_current_principal
from core.v1.services.foundation import FoundationSeedService
from core.v1.services.system import SystemService
from core.v1.services.system.project_activity_service import ProjectActivityService
from model.api.v1.system import SystemCreateRequest, SystemOwnerInput
from model.database.v1 import (
    AccessAssignment,
    Approval,
    Artifact,
    ArtifactChangeRequest,
    AuditEvent,
    Conversation,
    Message,
    User,
)
from tests.foundation_fakes import FoundationDatabaseTestCase
from utils.v1.connections import get_db
from utils.v1.enum import RoleKey
from utils.v1.errors import AuthorizationError, NotFoundError


class ProjectActivityTests(
    FoundationDatabaseTestCase, unittest.IsolatedAsyncioTestCase
):
    async def asyncSetUp(self):
        await self.open_foundation_database()
        await FoundationSeedService.seed(self.session, self.foundation_config)
        self.principal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)
        self.project = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"activity-{uuid4().hex[:8]}",
                market_code="JP",
                lifecycle_template_key="aiae-standard",
                owners=[
                    SystemOwnerInput(
                        user_id=self.principal.user_id,
                        role_key=RoleKey.BUSINESS_OWNER,
                        is_primary=True,
                    )
                ],
            ),
            uuid4(),
        )

    async def asyncTearDown(self):
        await self.close_foundation_database()

    async def _conversation(self):
        conversation = Conversation(
            system_id=self.project.id,
            system_version_id=self.project.working_version_id,
            created_by_id=self.principal.user_id,
            stage_key="build",
            view_key="tasks",
            status="open",
        )
        self.session.add(conversation)
        await self.session.flush()
        human_id = uuid4()
        for number, sender in [(1, "user"), (2, "agent")]:
            self.session.add(
                Message(
                    id=human_id if sender == "user" else uuid4(),
                    reply_to_message_id=human_id if sender == "agent" else None,
                    conversation_id=conversation.id,
                    sequence_no=number,
                    sender_type=sender,
                    sender_id=self.principal.user_id if sender == "user" else None,
                    body="Please explain the check"
                    if sender == "user"
                    else "The check validates the saved requirements.",
                    message_kind="comment" if sender == "user" else "agent_response",
                )
            )
        await self.session.flush()
        return conversation

    async def test_other_lists_human_saves_and_excludes_automation(self):
        conversation = await self._conversation()
        artifact = Artifact(
            id=uuid4(),
            system_id=self.project.id,
            introduced_in_version_id=self.project.working_version_id,
            created_by_id=self.principal.user_id,
            kind="source_document",
            ingestion_method="upload",
            scan_status="not_scanned",
            extraction_status="pending",
            artifact_revision=1,
            classification="internal",
            original_filename="lead-requirements.pdf",
        )
        decision = Message(
            id=uuid4(),
            conversation_id=conversation.id,
            sequence_no=3,
            sender_type="user",
            sender_id=self.principal.user_id,
            body="Use the existing endpoint.",
            message_kind="comment",
            question_topic="DEC-0123456789abcdef",
            question_reason="Which endpoint should be used?",
        )
        self.session.add_all([artifact, decision])
        await self.session.flush()
        for event, actor in [
            ("artifact.uploaded", self.principal.user_id),
            ("test_cases.manually_revised", self.principal.user_id),
            ("requirements.working_draft_edited", self.principal.user_id),
            ("artifact.scan_passed", self.principal.user_id),
            ("requirements.baseline_created", self.principal.user_id),
            ("test_cases.manually_revised", None),
        ]:
            self.session.add(
                AuditEvent(
                    workspace_id=self.principal.workspace_id,
                    system_id=self.project.id,
                    user_id=actor,
                    event_type=event,
                    subject_type="artifact",
                    subject_id=artifact.id,
                    correlation_id=uuid4(),
                )
            )
        await self.session.flush()
        page = await ProjectActivityService.list_activity(
            self.session,
            self.principal,
            self.project.id,
            "other",
            limit=10,
            offset=0,
        )
        self.assertEqual(page.total, 4)
        actions = {entry.action: entry for entry in page.items}
        self.assertEqual(actions["artifact.uploaded"].subject, "lead-requirements.pdf")
        self.assertIsNone(actions["artifact.uploaded"].section_revision)
        self.assertEqual(
            actions["decision.answered"].question, "Which endpoint should be used?"
        )
        messages = await ProjectActivityService.messages(
            self.session,
            self.principal,
            self.project.id,
            conversation.id,
            answer_id=decision.id,
            limit=10,
            offset=0,
        )
        self.assertEqual([entry.body for entry in messages.items], [decision.body])

    async def test_owner_and_other_members_cannot_read_admin_activity(self):
        owner = self.principal.model_copy(
            update={"is_workspace_admin": False, "workspace_role": RoleKey.REVIEWER}
        )
        for section in ["approvals", "conversations", "other"]:
            with self.assertRaises(AuthorizationError):
                await ProjectActivityService.list_activity(
                    self.session, owner, self.project.id, section, limit=10, offset=0
                )
        with self.assertRaises(AuthorizationError):
            await ProjectActivityService.messages(
                self.session, owner, self.project.id, uuid4(), limit=10, offset=0
            )

    async def test_migration_preserves_existing_owner_without_duplicate_assignments(
        self,
    ):
        path = (
            Path(__file__).parents[1]
            / "alembic/versions/20261210_01_project_owner_role.py"
        )
        spec = importlib.util.spec_from_file_location("project_owner_migration", path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)

        def upgrade(connection):
            with patch.object(
                migration.op, "execute", lambda sql: connection.execute(text(sql))
            ):
                migration.upgrade()
                migration.upgrade()

        await self.connection.run_sync(upgrade)
        count = await self.session.scalar(
            select(func.count())
            .select_from(AccessAssignment)
            .where(
                AccessAssignment.system_id == self.project.id,
                AccessAssignment.user_id == self.principal.user_id,
                AccessAssignment.role_key == RoleKey.PROJECT_OWNER,
            )
        )
        self.assertEqual(count, 1)
        owner = self.principal.model_copy(update={"is_workspace_admin": False})
        await ProjectActivityService.list_activity(
            self.session,
            owner,
            self.project.id,
            "other",
            limit=10,
            offset=0,
        )

    async def test_project_owner_can_read_only_owned_project_activity(self):
        conversation = await self._conversation()
        owner = self.principal.model_copy(
            update={
                "is_workspace_admin": False,
                "workspace_role": RoleKey.PROJECT_OWNER,
            }
        )
        assignment = AccessAssignment(
            user_id=owner.user_id,
            system_id=self.project.id,
            role_key=RoleKey.PROJECT_OWNER,
            is_primary=True,
            status="active",
            assigned_by_id=self.principal.user_id,
        )
        self.session.add(assignment)
        await self.session.flush()
        for section in ["conversations", "approvals", "other"]:
            await ProjectActivityService.list_activity(
                self.session,
                owner,
                self.project.id,
                section,
                limit=10,
                offset=0,
            )
        messages = await ProjectActivityService.messages(
            self.session,
            owner,
            self.project.id,
            conversation.id,
            limit=10,
            offset=0,
        )
        self.assertEqual(messages.total, 2)
        other = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"other-{uuid4().hex[:8]}",
                market_code="JP",
                lifecycle_template_key="aiae-standard",
            ),
            uuid4(),
        )
        with self.assertRaises(AuthorizationError):
            await ProjectActivityService.list_activity(
                self.session,
                owner,
                other.id,
                "conversations",
                limit=10,
                offset=0,
            )
        assignment.status = "revoked"
        await self.session.flush()
        with self.assertRaises(AuthorizationError):
            await ProjectActivityService.messages(
                self.session,
                owner,
                self.project.id,
                conversation.id,
                limit=10,
                offset=0,
            )

    async def test_workspace_boundary_and_missing_conversation(self):
        outside = self.principal.model_copy(update={"workspace_id": uuid4()})
        with self.assertRaises(NotFoundError):
            await ProjectActivityService.list_activity(
                self.session,
                outside,
                self.project.id,
                "conversations",
                limit=10,
                offset=0,
            )
        with self.assertRaises(NotFoundError):
            await ProjectActivityService.messages(
                self.session,
                self.principal,
                self.project.id,
                uuid4(),
                limit=10,
                offset=0,
            )

    async def test_only_human_chat_is_listed_and_background_ai_is_hidden(self):
        first = await self._conversation()
        second = await self._conversation()
        background = Conversation(
            system_id=self.project.id,
            system_version_id=self.project.working_version_id,
            created_by_id=self.principal.user_id,
            stage_key="build",
            status="open",
        )
        self.session.add(background)
        await self.session.flush()
        for conversation_id, number in [(background.id, 1), (first.id, 3)]:
            self.session.add(
                Message(
                    conversation_id=conversation_id,
                    sender_type="agent",
                    sequence_no=number,
                    body="Background build generation finished.",
                    message_kind="agent_response",
                )
            )
        await self.session.flush()
        page = await ProjectActivityService.list_activity(
            self.session,
            self.principal,
            self.project.id,
            "conversations",
            limit=1,
            offset=0,
        )
        self.assertEqual(page.total, 2)
        self.assertEqual(len(page.items), 1)
        other = await ProjectActivityService.list_activity(
            self.session,
            self.principal,
            self.project.id,
            "conversations",
            limit=1,
            offset=1,
        )
        self.assertEqual({page.items[0].id, other.items[0].id}, {first.id, second.id})
        messages = await ProjectActivityService.messages(
            self.session, self.principal, self.project.id, first.id, limit=10, offset=0
        )
        self.assertEqual(messages.total, 2)
        self.assertFalse(any("Background" in item.body for item in messages.items))
        hidden = await ProjectActivityService.messages(
            self.session,
            self.principal,
            self.project.id,
            background.id,
            limit=10,
            offset=0,
        )
        self.assertEqual(hidden.total, 0)

    async def test_chat_is_attributed_to_last_human_not_conversation_creator(self):
        conversation = await self._conversation()
        person = User(
            tenant_id=self.principal.tenant_id,
            object_id=uuid4().hex,
            email=f"reviewer-{uuid4().hex}@example.com",
            status="active",
        )
        self.session.add(person)
        await self.session.flush()
        self.session.add(
            Message(
                conversation_id=conversation.id,
                sender_type="user",
                sender_id=person.id,
                sequence_no=3,
                body="Please explain this field rule.",
                message_kind="comment",
            )
        )
        await self.session.flush()
        page = await ProjectActivityService.list_activity(
            self.session,
            self.principal,
            self.project.id,
            "conversations",
            limit=10,
            offset=0,
        )
        self.assertEqual(page.items[0].actor_email, person.email)

    async def test_clarification_answer_includes_its_question_and_no_background_output(
        self,
    ):
        conversation = Conversation(
            system_id=self.project.id,
            system_version_id=self.project.working_version_id,
            created_by_id=self.principal.user_id,
            stage_key="data_design",
            status="open",
        )
        self.session.add(conversation)
        await self.session.flush()
        question = Message(
            id=uuid4(),
            conversation_id=conversation.id,
            sender_type="agent",
            sequence_no=1,
            body="Which field contains the customer ID?",
            message_kind="clarification_question",
            question_batch_id=uuid4(),
            question_answer_mode="free_text",
            is_required=True,
        )
        self.session.add(question)
        await self.session.flush()
        answer = Message(
            id=uuid4(),
            conversation_id=conversation.id,
            sender_type="user",
            sender_id=self.principal.user_id,
            sequence_no=2,
            body="Use customer_id from the source table.",
            message_kind="clarification_answer",
            reply_to_message_id=question.id,
        )
        self.session.add(answer)
        self.session.add(
            Message(
                conversation_id=conversation.id,
                sender_type="agent",
                sequence_no=3,
                body="Generated the mapping artifact.",
                message_kind="agent_response",
            )
        )
        await self.session.flush()
        entries = await ProjectActivityService.list_activity(
            self.session,
            self.principal,
            self.project.id,
            "conversations",
            limit=10,
            offset=0,
        )
        self.assertEqual(entries.total, 1)
        self.assertEqual(entries.items[0].conversation_id, conversation.id)
        self.assertEqual(entries.items[0].details, answer.body)
        self.assertEqual(entries.items[0].actor_email, self.principal.email)
        chats = await ProjectActivityService.list_activity(
            self.session,
            self.principal,
            self.project.id,
            "conversations",
            limit=10,
            offset=0,
        )
        self.assertEqual(chats.total, 1)
        messages = await ProjectActivityService.messages(
            self.session,
            self.principal,
            self.project.id,
            conversation.id,
            answer_id=answer.id,
            limit=10,
            offset=0,
        )
        self.assertEqual([item.id for item in messages.items], [question.id, answer.id])
        with self.assertRaises(NotFoundError):
            await ProjectActivityService.messages(
                self.session,
                self.principal,
                self.project.id,
                conversation.id,
                answer_id=question.id,
                limit=10,
                offset=0,
            )

    async def test_section_review_answers_from_chat_feedback_and_decisions_are_included(
        self,
    ):
        conversation = await self._conversation()
        body = (
            "Question 1 · Field mapping version 5\nWhich key should be used?"
            "\n\nResponse:\nUse customer_id."
        )
        note = Message(
            id=uuid4(),
            conversation_id=conversation.id,
            sender_type="user",
            sender_id=self.principal.user_id,
            sequence_no=3,
            body=body,
            message_kind="comment",
        )
        artifact = Artifact(
            id=uuid4(),
            system_id=self.project.id,
            introduced_in_version_id=self.project.working_version_id,
            created_by_id=self.principal.user_id,
            kind="data_mapping_feasibility",
            ingestion_method="generated",
            scan_status="not_scanned",
            extraction_status="pending",
            artifact_revision=5,
            classification="internal",
        )
        self.session.add_all([note, artifact])
        await self.session.flush()
        now = datetime.now(UTC)
        self.session.add_all(
            [
                ArtifactChangeRequest(
                    id=uuid4(),
                    artifact_id=artifact.id,
                    requested_by_id=self.principal.user_id,
                    comment=body,
                ),
                Approval(
                    id=uuid4(),
                    approval_group_id=uuid4(),
                    system_id=self.project.id,
                    system_version_id=self.project.working_version_id,
                    gate_key="data_mapping",
                    subject_type="artifact",
                    subject_id=artifact.id,
                    required_role_key=RoleKey.DATA_OWNER,
                    requested_by_id=self.principal.user_id,
                    approver_id=self.principal.user_id,
                    requested_at=now - timedelta(seconds=1),
                    decided_at=now,
                    status="changes_requested",
                    comment=body,
                ),
            ]
        )
        await self.session.flush()
        entries = await ProjectActivityService.list_activity(
            self.session,
            self.principal,
            self.project.id,
            "conversations",
            limit=10,
            offset=0,
        )
        self.assertEqual(entries.total, 3)
        other = await ProjectActivityService.list_activity(
            self.session,
            self.principal,
            self.project.id,
            "other",
            limit=10,
            offset=0,
        )
        self.assertEqual(other.total, 3)
        for entry in other.items:
            self.assertEqual(entry.question, "Which key should be used?")
            self.assertEqual(entry.details, "Use customer_id.")
            self.assertEqual(entry.section_revision, 5)
        for entry in entries.items:
            self.assertEqual(entry.question, "Which key should be used?")
            self.assertEqual(entry.details, "Use customer_id.")
            self.assertEqual(entry.section_revision, 5)
            self.assertEqual(entry.actor_email, self.principal.email)
        focused = await ProjectActivityService.messages(
            self.session,
            self.principal,
            self.project.id,
            conversation.id,
            answer_id=note.id,
            limit=10,
            offset=0,
        )
        self.assertEqual([message.id for message in focused.items], [note.id])

        other = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"isolated-{uuid4().hex[:8]}",
                market_code="JP",
                lifecycle_template_key="aiae-standard",
            ),
            uuid4(),
        )
        for section in ["conversations", "approvals", "other"]:
            other_activity = await ProjectActivityService.list_activity(
                self.session, self.principal, other.id, section, limit=10, offset=0
            )
            self.assertEqual(other_activity.total, 0)
            self.assertEqual(other_activity.items, [])
        with self.assertRaises(NotFoundError):
            await ProjectActivityService.messages(
                self.session,
                self.principal,
                other.id,
                conversation.id,
                answer_id=note.id,
                limit=10,
                offset=0,
            )

    async def test_approval_shows_reviewer_deliverable_and_comment(self):
        now = datetime.now(UTC)
        artifact = Artifact(
            system_id=self.project.id,
            introduced_in_version_id=self.project.working_version_id,
            created_by_id=self.principal.user_id,
            kind="architecture_design",
            ingestion_method="generated",
            scan_status="not_scanned",
            extraction_status="pending",
            artifact_revision=3,
            classification="internal",
        )
        self.session.add(artifact)
        await self.session.flush()
        approval = Approval(
            id=uuid4(),
            approval_group_id=uuid4(),
            system_id=self.project.id,
            system_version_id=self.project.working_version_id,
            gate_key="architecture",
            subject_type="artifact",
            subject_id=artifact.id,
            required_role_key=RoleKey.TECHNICAL_OWNER,
            requested_by_id=self.principal.user_id,
            status="approved",
            approver_id=self.principal.user_id,
            requested_at=now - timedelta(seconds=1),
            decided_at=now,
            comment="Approved the integration boundaries.",
        )
        self.session.add(approval)
        self.session.add_all(
            [
                Approval(
                    id=uuid4(),
                    approval_group_id=uuid4(),
                    system_id=self.project.id,
                    system_version_id=self.project.working_version_id,
                    gate_key="architecture",
                    subject_type="artifact",
                    subject_id=artifact.id,
                    required_role_key=RoleKey.TECHNICAL_OWNER,
                    requested_by_id=self.principal.user_id,
                    status="pending",
                ),
                Approval(
                    id=uuid4(),
                    approval_group_id=uuid4(),
                    system_id=self.project.id,
                    system_version_id=self.project.working_version_id,
                    gate_key="architecture",
                    subject_type="artifact",
                    subject_id=artifact.id,
                    required_role_key=RoleKey.TECHNICAL_OWNER,
                    requested_by_id=self.principal.user_id,
                    status="approved",
                    review_optional=True,
                    requested_at=now - timedelta(seconds=1),
                    decided_at=now,
                ),
            ]
        )
        await self.session.flush()
        page = await ProjectActivityService.list_activity(
            self.session,
            self.principal,
            self.project.id,
            "approvals",
            limit=10,
            offset=0,
        )
        self.assertEqual(page.total, 1)
        entry = page.items[0]
        self.assertEqual(entry.actor_email, self.principal.email)
        self.assertEqual(entry.subject, "architecture_design")
        self.assertEqual(entry.status, "approved")
        self.assertEqual(entry.details, approval.comment)
        self.assertEqual(entry.section_revision, 3)
        self.assertNotIn("version_no", entry.model_dump())

    async def test_conversation_messages_are_ordered_and_named(self):
        conversation = await self._conversation()
        page = await ProjectActivityService.list_activity(
            self.session,
            self.principal,
            self.project.id,
            "conversations",
            limit=10,
            offset=0,
        )
        entry = next(item for item in page.items if item.id == conversation.id)
        self.assertEqual(entry.message_count, 2)
        self.assertEqual(entry.stage, "build")
        first = await ProjectActivityService.messages(
            self.session,
            self.principal,
            self.project.id,
            conversation.id,
            limit=1,
            offset=0,
        )
        self.assertEqual(first.total, 2)
        self.assertEqual(first.items[0].actor_email, self.principal.email)
        second = await ProjectActivityService.messages(
            self.session,
            self.principal,
            self.project.id,
            conversation.id,
            limit=1,
            offset=1,
        )
        self.assertEqual(second.items[0].sender_type, "agent")
        self.assertIsNone(second.items[0].actor_email)
        self.assertLess(first.items[0].sequence_no, second.items[0].sequence_no)

    async def test_conversation_from_another_project_is_not_exposed(self):
        conversation = await self._conversation()
        other = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"other-{uuid4().hex[:8]}",
                market_code="JP",
                lifecycle_template_key="aiae-standard",
            ),
            uuid4(),
        )
        with self.assertRaises(NotFoundError):
            await ProjectActivityService.messages(
                self.session,
                self.principal,
                other.id,
                conversation.id,
                limit=10,
                offset=0,
            )
        page = await ProjectActivityService.list_activity(
            self.session, self.principal, other.id, "conversations", limit=10, offset=0
        )
        self.assertFalse(any(item.id == conversation.id for item in page.items))

    async def test_non_admin_api_requests_return_forbidden(self):
        from fastapi_application import application

        previous = application.dependency_overrides.copy()
        middleware = patch(
            "utils.v1.auth.middleware.verify_session_token", return_value=None
        )
        middleware.start()
        owner = self.principal.model_copy(
            update={"is_workspace_admin": False, "workspace_role": RoleKey.REVIEWER}
        )
        application.dependency_overrides[get_db] = self.database_override
        application.dependency_overrides[get_current_principal] = lambda: owner
        try:
            async with AsyncClient(
                transport=ASGITransport(app=application), base_url="http://test"
            ) as client:
                paths = [
                    f"/api/v1/systems/{self.project.id}/activity?section={section}"
                    for section in ["approvals", "conversations", "other"]
                ]
                paths.append(
                    f"/api/v1/systems/{self.project.id}/activity/conversations/{uuid4()}"
                )
                for path in paths:
                    response = await client.get(path)
                    self.assertEqual(response.status_code, 403)
        finally:
            middleware.stop()
            application.dependency_overrides.clear()
            application.dependency_overrides.update(previous)

    async def test_api_returns_saved_data_and_validates_pagination(self):
        from core.v1.api.system.system_api import router

        app = FastAPI()
        app.include_router(router, prefix="/systems")
        app.dependency_overrides[get_db] = self.database_override
        app.dependency_overrides[get_current_principal] = lambda: self.principal
        await self._conversation()
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get(
                f"/systems/{self.project.id}/activity?section=conversations&limit=1"
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.json()["data"]["items"]), 1)
            invalid = await client.get(f"/systems/{self.project.id}/activity?limit=0")
            self.assertEqual(invalid.status_code, 422)
            removed = await client.get(
                f"/systems/{self.project.id}/activity?section=events"
            )
            self.assertEqual(removed.status_code, 422)
            separate_tab = await client.get(
                f"/systems/{self.project.id}/activity?section=clarifications"
            )
            self.assertEqual(separate_tab.status_code, 422)
