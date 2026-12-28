"""Assignment checks apply to uploads, edits and commands, including administrators."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
from sqlalchemy import func, select

import fastapi_application
from core.v1.services.auth import get_current_principal
from core.v1.services.system import SystemService
from model.api.v1.context import RetryCurrentStepAction
from model.api.v1.system import SystemCreateRequest, SystemOwnerInput
from model.database.v1 import (
    AccessAssignment,
    AgentRun,
    Approval,
    Artifact,
    Conversation,
    System,
    User,
)
from tests.application_integration_fixture import FoundationApplicationCase
from utils.v1.connections import get_db
from utils.v1.enum import ContextDecision, RoleKey
from utils.v1.errors import AuthorizationError, ConflictError
from utils.v1.section_access import can_edit_section, require_command_editor


class SectionAccessTests(FoundationApplicationCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.project = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"section-{uuid4().hex[:8]}",
                market_code="JP",
                lifecycle_template_key="standard",
                owners=[
                    SystemOwnerInput(
                        user_id=self.principal.user_id,
                        role_key=RoleKey.PROJECT_OWNER,
                        is_primary=True,
                    )
                ],
            ),
            uuid4(),
        )
        self.owner = self.principal
        self.member = User(
            tenant_id="test",
            object_id=uuid4().hex,
            email=f"reviewer-{uuid4().hex}@example.com",
            status="active",
        )
        self.session.add(self.member)
        await self.session.flush()
        self.session.add_all(
            [
                AccessAssignment(
                    user_id=self.member.id,
                    workspace_id=self.owner.workspace_id,
                    role_key="reviewer",
                    assigned_by_id=self.owner.user_id,
                    status="active",
                    is_primary=False,
                ),
                AccessAssignment(
                    user_id=self.member.id,
                    system_id=self.project.id,
                    role_key="reviewer",
                    assigned_by_id=self.owner.user_id,
                    status="active",
                    is_primary=False,
                ),
            ]
        )
        self.project_row = await self.session.get(System, self.project.id)
        self.project_row.review_gate_approvers = {
            "context": [str(self.member.id)],
            "requirements": [str(self.owner.user_id)],
        }
        await self.session.flush()
        self.reader = self.owner.model_copy(
            update={
                "user_id": self.member.id,
                "email": self.member.email,
                "workspace_role": RoleKey.REVIEWER,
                "is_workspace_admin": False,
            }
        )
        fastapi_application.application.dependency_overrides[get_db] = (
            self.database_override
        )
        fastapi_application.application.dependency_overrides[get_current_principal] = (
            lambda: self.owner
        )
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=fastapi_application.application),
            base_url="http://test",
        )

    async def asyncTearDown(self):
        await self.client.aclose()
        await super().asyncTearDown()

    async def test_admin_cannot_queue_an_unassigned_context_operation(self):
        response = await self.client.post(
            f"/api/v1/systems/{self.project.id}/agent-runs",
            json={"action": "start_context"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            await self.session.scalar(
                select(func.count())
                .select_from(AgentRun)
                .where(AgentRun.system_id == self.project.id)
            ),
            0,
        )

    async def test_assigned_context_reviewer_can_submit_but_cannot_edit_other_sections(
        self,
    ):
        fastapi_application.application.dependency_overrides[get_current_principal] = (
            lambda: self.reader
        )
        response = await self.client.post(
            f"/api/v1/systems/{self.project.id}/agent-runs",
            json={"action": "start_context"},
        )
        self.assertEqual(response.status_code, 202, response.text)
        response = await self.client.post(
            f"/api/v1/systems/{self.project.id}/agent-runs",
            json={"action": "start_requirements"},
        )
        self.assertEqual(response.status_code, 403)

    async def test_retry_uses_failed_stage_when_a_new_retry_is_already_queued(self):
        scope = SimpleNamespace(
            version=SimpleNamespace(id=self.project.working_version_id),
            system=SimpleNamespace(
                working_version_id=self.project.working_version_id,
                status="active",
                review_gate_approvers={"context": str(self.reader.user_id)},
            ),
            system_roles={RoleKey.REVIEWER},
        )
        session = SimpleNamespace(
            scalar=AsyncMock(
                return_value=SimpleNamespace(current_stage="context_package")
            )
        )
        with patch(
            "core.v1.services.conversation.scope_service.ConversationScopeService.load_visible",
            AsyncMock(return_value=scope),
        ):
            await require_command_editor(
                session,
                self.reader,
                self.project.id,
                RetryCurrentStepAction(
                    action="retry_current_step", conversation_id=uuid4()
                ),
            )
            with self.assertRaises(AuthorizationError):
                await require_command_editor(
                    session,
                    self.owner,
                    self.project.id,
                    RetryCurrentStepAction(
                        action="retry_current_step", conversation_id=uuid4()
                    ),
                )
            scope.system.working_version_id = uuid4()
            with self.assertRaisesRegex(ConflictError, "working version"):
                await require_command_editor(
                    session,
                    self.reader,
                    self.project.id,
                    RetryCurrentStepAction(
                        action="retry_current_step", conversation_id=uuid4()
                    ),
                )

    async def test_retry_cannot_borrow_another_conversations_reviewer(self):
        def thread(stage):
            return Conversation(
                system_id=self.project.id,
                system_version_id=self.project.working_version_id,
                created_by_id=self.owner.user_id,
                stage_key=stage,
                status="open",
            )

        requirements, context = thread("requirements"), thread("context")
        self.session.add_all([requirements, context])
        await self.session.flush()
        for conversation in (requirements, context):
            self.session.add(
                AgentRun(
                    system_id=self.project.id,
                    system_version_id=self.project.working_version_id,
                    conversation_id=conversation.id,
                    created_by_id=self.owner.user_id,
                    action=f"start_{conversation.stage_key}",
                    current_stage=conversation.stage_key,
                    request_payload={},
                    request_hash="0" * 64,
                    correlation_id=uuid4(),
                    status="failed",
                )
            )
            await self.session.flush()

        async def authorize(principal, conversation):
            await require_command_editor(
                self.session,
                principal,
                self.project.id,
                RetryCurrentStepAction(
                    action="retry_current_step", conversation_id=conversation.id
                ),
            )

        await authorize(self.reader, context)
        with self.assertRaises(AuthorizationError):
            await authorize(self.reader, requirements)
        await authorize(self.owner, requirements)

    async def test_upload_cannot_use_workspace_admin_override(self):
        response = await self.client.post(
            f"/api/v1/systems/{self.project.id}/artifacts",
            files={"file": ("brief.txt", b"Business brief", "text/plain")},
            data={"source_category_key": "business_requirements"},
        )
        self.assertEqual(response.status_code, 403)

    async def test_admin_approval_requires_named_assignment_and_project_role(self):
        from core.v1.services.lifecycle.decision_records import actor_approval

        artifact = Artifact(
            system_id=self.project.id,
            introduced_in_version_id=self.project.working_version_id,
            created_by_id=self.owner.user_id,
            kind="context_package",
            ingestion_method="generated",
            scan_status="not_scanned",
            extraction_status="pending",
            artifact_revision=1,
            classification="internal",
        )
        self.session.add(artifact)
        await self.session.flush()
        approval = Approval(
            approval_group_id=uuid4(),
            system_id=self.project.id,
            system_version_id=self.project.working_version_id,
            gate_key="context",
            subject_type="artifact",
            subject_id=artifact.id,
            required_role_key="data_owner",
            assigned_user_ids=[str(self.member.id)],
            requested_by_id=self.owner.user_id,
            status="pending",
        )
        self.session.add(approval)
        await self.session.flush()
        with self.assertRaises(AuthorizationError):
            await actor_approval(
                self.session,
                self.owner.user_id,
                self.project.id,
                [approval],
                ContextDecision.APPROVE,
            )
        self.assertTrue(
            can_edit_section(
                self.project_row, self.member.id, {RoleKey.REVIEWER}, "context_package"
            )
        )
        self.assertFalse(
            can_edit_section(
                self.project_row,
                self.owner.user_id,
                {RoleKey.PROJECT_OWNER},
                "context_package",
            )
        )

    async def test_role_only_review_remains_role_scoped_without_an_admin_bypass(self):
        project = SimpleNamespace(review_gate_approvers={})
        self.assertFalse(
            can_edit_section(
                project,
                self.owner.user_id,
                {RoleKey.WORKSPACE_ADMIN},
                "context_package",
            )
        )
        self.assertFalse(
            can_edit_section(
                project, self.member.id, {RoleKey.REVIEWER}, "context_package"
            )
        )
        self.assertTrue(
            can_edit_section(
                project, self.member.id, {RoleKey.DATA_OWNER}, "context_package"
            )
        )
