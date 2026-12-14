import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import func, select

from core.v1.services.foundation import FoundationSeedService
from model.api.v1.system import (
    SystemCreateRequest,
    SystemOwnerInput,
    SystemUpdateRequest,
)
from model.api.v1.workspace import WorkspaceMemberCreateRequest
from model.database.v1 import (
    AccessAssignment,
    Approval,
    Artifact,
    AuditEvent,
    System,
    SystemVersion,
)
from tests.foundation_fakes import FoundationDatabaseTestCase
from utils.v1.connections import get_db
from utils.v1.enum import LifecycleStage, ReviewGate, RoleKey, SystemStatus
from utils.v1.errors import (
    AuthorizationError,
    BadRequestError,
    ConflictError,
    NotFoundError,
)


class ForcedCreationFailure(RuntimeError):
    pass


class SystemServiceTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        self.seed = await FoundationSeedService.seed(
            self.session,
            self.foundation_config,
        )
        from core.v1.services.auth import AuthService

        self.principal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)

    async def asyncTearDown(self) -> None:
        await self.close_foundation_database()

    async def test_deleting_project_releases_its_name_without_removing_history(
        self,
    ) -> None:
        from core.v1.services.system import SystemService

        request = self._create_request(key="reusable-project")
        project = await SystemService.create(
            self.session, self.principal, request, uuid4()
        )
        with self.assertRaisesRegex(
            ConflictError, "A project with this name already exists"
        ):
            await SystemService.create(self.session, self.principal, request, uuid4())

        await SystemService.delete(self.session, self.principal, project.id, uuid4())
        recreated = await SystemService.create(
            self.session, self.principal, request, uuid4()
        )
        self.assertNotEqual(recreated.id, project.id)
        self.assertEqual(recreated.system_key, project.system_key)
        self.assertEqual(
            (await self.session.get(System, project.id)).status, SystemStatus.DELETED
        )
        page = await SystemService.list_visible(
            self.session, self.principal, limit=10, offset=0
        )
        self.assertEqual([item.id for item in page.items], [recreated.id])
        with self.assertRaises(NotFoundError):
            await SystemService.get_visible(self.session, self.principal, project.id)
        self.assertEqual(
            await self.session.scalar(
                select(AuditEvent.event_type).where(
                    AuditEvent.system_id == project.id,
                    AuditEvent.event_type == "system.deleted",
                )
            ),
            "system.deleted",
        )

    async def test_create_writes_complete_governed_system(self) -> None:
        from core.v1.services.system import SystemService

        owner = await self._add_workspace_member(RoleKey.BUSINESS_OWNER)
        request = self._create_request(
            owners=[
                SystemOwnerInput(
                    user_id=owner.user_id,
                    role_key=RoleKey.BUSINESS_OWNER,
                    is_primary=True,
                )
            ]
        )

        created = await SystemService.create(
            self.session,
            self.principal,
            request,
            uuid4(),
        )

        system = await self.session.get(System, created.id)
        version = await self.session.get(SystemVersion, system.working_version_id)
        assignments = list(
            (
                await self.session.scalars(
                    select(AccessAssignment).where(
                        AccessAssignment.system_id == system.id
                    )
                )
            ).all()
        )
        events = list(
            (
                await self.session.scalars(
                    select(AuditEvent.event_type).where(
                        AuditEvent.system_id == system.id
                    )
                )
            ).all()
        )

        self.assertEqual(version.version_no, 1)
        self.assertEqual(version.status, "draft")
        self.assertEqual(len(assignments), 2)
        self.assertIn(RoleKey.TECHNICAL_OWNER, {item.role_key for item in assignments})
        self.assertIn(RoleKey.BUSINESS_OWNER, {item.role_key for item in assignments})
        self.assertIn("system.created", events)
        self.assertIn("system.version_created", events)

    async def test_single_approver_can_review_every_gate_without_auto_approval(self):
        from core.v1.services.lifecycle.decision_records import actor_approval
        from core.v1.services.lifecycle.evidence_queries import required_roles
        from core.v1.services.system import SystemService
        from utils.v1.enum import ApprovalStatus, ContextDecision

        owner = await self._add_workspace_member(RoleKey.BUSINESS_OWNER)
        reviewer = await self._add_workspace_member(RoleKey.REVIEWER)
        request = self._create_request(
            owners=[
                SystemOwnerInput(
                    user_id=owner.user_id,
                    role_key=RoleKey.BUSINESS_OWNER,
                    is_primary=True,
                )
            ]
        ).model_copy(update={"single_approver_id": reviewer.user_id})
        created = await SystemService.create(
            self.session, self.principal, request, uuid4()
        )
        roles = {
            item.role_key for item in created.owners if item.user_id == reviewer.user_id
        }
        self.assertEqual(
            roles,
            {
                RoleKey.DATA_OWNER,
                RoleKey.TECHNICAL_OWNER,
                RoleKey.QA_LEAD,
                RoleKey.REVIEWER,
            },
        )
        self.assertTrue(
            all(
                item.is_primary
                for item in created.owners
                if item.user_id == reviewer.user_id
            )
        )
        self.assertTrue(
            any(
                item.user_id == owner.user_id
                and item.role_key == RoleKey.BUSINESS_OWNER
                for item in created.owners
            )
        )
        self.assertTrue(
            any(
                item.user_id == self.principal.user_id
                and item.role_key == RoleKey.TECHNICAL_OWNER
                for item in created.owners
            )
        )
        for kind in (
            "context_package",
            "requirement_baseline",
            "data_mapping_feasibility",
            "data_flow_design",
            "entity_relationship_design",
            "architecture_design",
            "test_case_baseline",
            "html_prototype",
            "synthetic_dataset",
            "implementation_plan",
            "build_candidate",
            "final_test_report",
        ):
            with self.subTest(kind=kind):
                group_id = uuid4()
                records = [
                    Approval(
                        approval_group_id=group_id,
                        required_role_key=role,
                        status=ApprovalStatus.PENDING,
                    )
                    for role in required_roles(kind)
                ]
                _, assignment = await actor_approval(
                    self.session,
                    reviewer.user_id,
                    created.id,
                    records,
                    ContextDecision.APPROVE,
                )
                self.assertEqual(assignment.user_id, reviewer.user_id)
                self.assertTrue(
                    all(item.status == ApprovalStatus.PENDING for item in records)
                )
        self.assertEqual(
            await self.session.scalar(
                select(func.count(Approval.id)).where(Approval.system_id == created.id)
            ),
            0,
        )

    async def test_single_approver_creator_has_no_duplicate_role_assignments(self):
        from core.v1.services.system import SystemService

        request = self._create_request(
            owners=[
                SystemOwnerInput(
                    user_id=self.principal.user_id,
                    role_key=RoleKey.TECHNICAL_OWNER,
                )
            ]
        ).model_copy(update={"single_approver_id": self.principal.user_id})
        created = await SystemService.create(
            self.session, self.principal, request, uuid4()
        )
        self.assertEqual(len(created.owners), 4)
        self.assertEqual(len({item.role_key for item in created.owners}), 4)
        self.assertTrue(all(item.is_primary for item in created.owners))

    async def test_single_approver_must_be_an_active_workspace_member(self):
        from core.v1.services.system import SystemService

        before = await self._related_counts()
        request = self._create_request().model_copy(
            update={"single_approver_id": uuid4()}
        )
        with self.assertRaisesRegex(BadRequestError, "active workspace member"):
            await SystemService.create(self.session, self.principal, request, uuid4())
        self.assertEqual(await self._related_counts(), before)

    async def test_single_approver_rejects_conflicting_individual_roles(self):
        from core.v1.services.system import SystemService

        before = await self._related_counts()
        request = self._create_request(
            owners=[
                SystemOwnerInput(
                    user_id=self.principal.user_id,
                    role_key=RoleKey.DATA_OWNER,
                )
            ]
        ).model_copy(update={"single_approver_id": uuid4()})
        with self.assertRaisesRegex(BadRequestError, "individual role assignments"):
            await SystemService.create(self.session, self.principal, request, uuid4())
        self.assertEqual(await self._related_counts(), before)

    async def test_only_workspace_admin_can_create(self) -> None:
        from core.v1.services.system import SystemService

        non_admin = self.principal.model_copy(
            update={
                "workspace_role": RoleKey.REVIEWER,
                "is_workspace_admin": False,
            }
        )
        with self.assertRaises(AuthorizationError):
            await SystemService.create(
                self.session,
                non_admin,
                self._create_request(),
                uuid4(),
            )

    async def test_primary_owner_cannot_change_admin_only_project_settings(self):
        from core.v1.services.system import SystemService

        project = await SystemService.create(
            self.session, self.principal, self._create_request(), uuid4()
        )
        owner = self.principal.model_copy(
            update={"is_workspace_admin": False, "workspace_role": RoleKey.REVIEWER}
        )
        requests = [
            SystemUpdateRequest(require_human_reviews=False),
            SystemUpdateRequest(review_gates={ReviewGate.CONTEXT: False}),
            SystemUpdateRequest(
                review_gate_approvers={ReviewGate.CONTEXT: self.principal.user_id}
            ),
            SystemUpdateRequest(status=SystemStatus.ARCHIVED),
            SystemUpdateRequest(
                display_name="Must not be saved",
                review_gates={ReviewGate.CONTEXT: False},
            ),
        ]
        for request in requests:
            with (
                self.subTest(fields=request.model_fields_set),
                self.assertRaisesRegex(AuthorizationError, "workspace administrator"),
            ):
                await SystemService.update(
                    self.session, owner, project.id, request, uuid4()
                )
        with self.assertRaisesRegex(AuthorizationError, "workspace administrator"):
            await SystemService.delete(self.session, owner, project.id, uuid4())
        persisted = await SystemService.get_visible(
            self.session, self.principal, project.id
        )
        self.assertEqual(persisted.status, SystemStatus.ACTIVE)
        self.assertEqual(persisted.display_name, project.display_name)
        self.assertEqual(persisted.review_gates, project.review_gates)
        self.assertEqual(persisted.review_gate_approvers, project.review_gate_approvers)
        updated = await SystemService.update(
            self.session,
            owner,
            project.id,
            SystemUpdateRequest(display_name="Owner can edit general details"),
            uuid4(),
        )
        self.assertEqual(updated.display_name, "Owner can edit general details")

    async def test_project_owner_can_archive_and_delete_without_admin_role(self):
        from core.v1.services.system import SystemService

        member = await self._add_workspace_member(RoleKey.REVIEWER)
        owner = self.principal.model_copy(
            update={
                "user_id": member.user_id,
                "email": member.email,
                "is_workspace_admin": False,
                "workspace_role": RoleKey.REVIEWER,
            }
        )
        project = await SystemService.create(
            self.session,
            self.principal,
            self._create_request(
                owners=[
                    SystemOwnerInput(
                        user_id=member.user_id,
                        role_key=RoleKey.PROJECT_OWNER,
                        is_primary=True,
                    )
                ]
            ),
            uuid4(),
        )
        with self.assertRaisesRegex(AuthorizationError, "review policy"):
            await SystemService.update(
                self.session,
                owner,
                project.id,
                SystemUpdateRequest(require_human_reviews=False),
                uuid4(),
            )
        archived = await SystemService.update(
            self.session,
            owner,
            project.id,
            SystemUpdateRequest(status=SystemStatus.ARCHIVED),
            uuid4(),
        )
        self.assertEqual(archived.status, SystemStatus.ARCHIVED)
        await SystemService.delete(self.session, owner, project.id, uuid4())
        self.assertEqual(
            (await self.session.get(System, project.id)).status, SystemStatus.DELETED
        )

    async def test_only_project_owner_and_admin_can_reassign_stage_reviewers(self):
        from core.v1.services.system import SystemService

        for role in (
            RoleKey.PROJECT_OWNER,
            RoleKey.BUSINESS_OWNER,
            RoleKey.TECHNICAL_OWNER,
            RoleKey.DATA_OWNER,
            RoleKey.QA_LEAD,
            RoleKey.REVIEWER,
        ):
            with self.subTest(role=role):
                member = await self._add_workspace_member(RoleKey.REVIEWER)
                actor = self.principal.model_copy(
                    update={
                        "user_id": member.user_id,
                        "email": member.email,
                        "is_workspace_admin": False,
                        "workspace_role": RoleKey.REVIEWER,
                    }
                )
                project = await SystemService.create(
                    self.session,
                    self.principal,
                    self._create_request(
                        owners=[
                            SystemOwnerInput(
                                user_id=member.user_id,
                                role_key=role,
                                is_primary=role != RoleKey.PROJECT_OWNER,
                            )
                        ]
                    ),
                    uuid4(),
                )
                change = SystemUpdateRequest(
                    review_gate_approvers={
                        ReviewGate.CONTEXT: self.principal.user_id,
                        ReviewGate.DATA_FLOW: member.user_id,
                    }
                )
                if role == RoleKey.PROJECT_OWNER:
                    updated = await SystemService.update(
                        self.session, actor, project.id, change, uuid4()
                    )
                    self.assertEqual(
                        updated.review_gate_approvers[ReviewGate.DATA_FLOW],
                        [member.user_id],
                    )
                else:
                    with self.assertRaisesRegex(AuthorizationError, "project owner"):
                        await SystemService.update(
                            self.session, actor, project.id, change, uuid4()
                        )
                    persisted = await SystemService.get_visible(
                        self.session, self.principal, project.id
                    )
                    self.assertEqual(
                        persisted.review_gate_approvers, project.review_gate_approvers
                    )
                # Workspace administrators retain reassignment access for every project.
                updated = await SystemService.update(
                    self.session, self.principal, project.id, change, uuid4()
                )
                self.assertEqual(
                    updated.review_gate_approvers[ReviewGate.DATA_FLOW],
                    [member.user_id],
                )

    async def test_archived_access_and_reactivation_are_limited_to_owner_and_admin(
        self,
    ):
        from core.v1.services.conversation.scope_service import ConversationScopeService
        from core.v1.services.system import SystemService
        from core.v1.services.workspace import AccessService

        owner_member = await self._add_workspace_member(RoleKey.REVIEWER)
        reviewer_member = await self._add_workspace_member(RoleKey.REVIEWER)
        owner = self.principal.model_copy(
            update={
                "user_id": owner_member.user_id,
                "email": owner_member.email,
                "is_workspace_admin": False,
                "workspace_role": RoleKey.REVIEWER,
            }
        )
        reviewer = owner.model_copy(
            update={"user_id": reviewer_member.user_id, "email": reviewer_member.email}
        )
        project = await SystemService.create(
            self.session,
            self.principal,
            self._create_request(
                owners=[
                    SystemOwnerInput(
                        user_id=owner.user_id,
                        role_key=RoleKey.PROJECT_OWNER,
                        is_primary=True,
                    ),
                    SystemOwnerInput(
                        user_id=reviewer.user_id, role_key=RoleKey.REVIEWER
                    ),
                ]
            ),
            uuid4(),
        )
        before = await SystemService.list_visible(
            self.session, reviewer, limit=50, offset=0
        )
        self.assertTrue(
            next(item for item in before.items if item.id == project.id).can_open
        )
        await SystemService.update(
            self.session,
            self.principal,
            project.id,
            SystemUpdateRequest(status=SystemStatus.ARCHIVED),
            uuid4(),
        )
        for principal, can_open in [
            (reviewer, False),
            (owner, True),
            (self.principal, True),
        ]:
            page = await SystemService.list_visible(
                self.session, principal, limit=50, offset=0
            )
            self.assertEqual(
                next(item for item in page.items if item.id == project.id).can_open,
                can_open,
            )
        with self.assertRaises(NotFoundError):
            await SystemService.get_visible(self.session, reviewer, project.id)
        with self.assertRaises(NotFoundError):
            await ConversationScopeService.load_visible(
                self.session, reviewer, project.id
            )
        with self.assertRaises(NotFoundError):
            await AccessService.list_system_members(self.session, reviewer, project.id)
        with self.assertRaises(NotFoundError):
            await SystemService.update(
                self.session,
                reviewer,
                project.id,
                SystemUpdateRequest(status=SystemStatus.ACTIVE),
                uuid4(),
            )
        self.assertEqual(
            (await SystemService.get_visible(self.session, owner, project.id)).status,
            SystemStatus.ARCHIVED,
        )
        restored = await SystemService.update(
            self.session,
            owner,
            project.id,
            SystemUpdateRequest(status=SystemStatus.ACTIVE),
            uuid4(),
        )
        self.assertEqual(restored.status, SystemStatus.ACTIVE)
        self.assertEqual(restored.working_version_id, project.working_version_id)
        self.assertEqual(restored.current_stage, project.current_stage)
        self.assertEqual(
            (
                await SystemService.get_visible(self.session, reviewer, project.id)
            ).status,
            SystemStatus.ACTIVE,
        )

    async def test_non_primary_business_owner_cannot_archive_or_delete(self):
        from core.v1.services.system import SystemService

        project = await SystemService.create(
            self.session,
            self.principal,
            self._create_request(
                owners=[
                    SystemOwnerInput(
                        user_id=self.principal.user_id,
                        role_key=RoleKey.BUSINESS_OWNER,
                        is_primary=False,
                    )
                ]
            ),
            uuid4(),
        )
        non_admin = self.principal.model_copy(
            update={"is_workspace_admin": False, "workspace_role": RoleKey.REVIEWER}
        )
        with self.assertRaisesRegex(AuthorizationError, "project owner"):
            await SystemService.update(
                self.session,
                non_admin,
                project.id,
                SystemUpdateRequest(status=SystemStatus.ARCHIVED),
                uuid4(),
            )
        with self.assertRaisesRegex(AuthorizationError, "project owner"):
            await SystemService.delete(self.session, non_admin, project.id, uuid4())

    async def test_project_status_tracks_current_final_approval_and_archive(self):
        from datetime import UTC, datetime

        from core.v1.services.system import SystemService

        project = await SystemService.create(
            self.session, self.principal, self._create_request(), uuid4()
        )

        async def status():
            page = await SystemService.list_visible(
                self.session, self.principal, limit=50, offset=0
            )
            return next(
                item.project_status for item in page.items if item.id == project.id
            )

        self.assertEqual(await status(), "active")
        report = Artifact(
            system_id=project.id,
            introduced_in_version_id=project.working_version_id,
            created_by_id=self.principal.user_id,
            kind="final_test_report",
            ingestion_method="generated",
            scan_status="not_scanned",
            extraction_status="pending",
            artifact_revision=1,
            classification="internal",
        )
        self.session.add(report)
        await self.session.flush()
        approval = Approval(
            approval_group_id=uuid4(),
            system_id=project.id,
            system_version_id=project.working_version_id,
            gate_key="final_tests",
            subject_type="artifact",
            subject_id=report.id,
            required_role_key=RoleKey.QA_LEAD,
            requested_by_id=self.principal.user_id,
            status="pending",
        )
        self.session.add(approval)
        await self.session.flush()
        self.assertEqual(await status(), "active")
        approval.status = "approved"
        approval.approver_id = self.principal.user_id
        approval.decided_at = datetime.now(UTC)
        await self.session.flush()
        self.assertEqual(await status(), "complete")
        self.assertEqual(
            (
                await SystemService.get_visible(
                    self.session, self.principal, project.id
                )
            ).project_status,
            "complete",
        )
        newer = Artifact(
            system_id=project.id,
            introduced_in_version_id=project.working_version_id,
            created_by_id=self.principal.user_id,
            kind="final_test_report",
            ingestion_method="generated",
            scan_status="not_scanned",
            extraction_status="pending",
            artifact_revision=2,
            classification="internal",
        )
        self.session.add(newer)
        await self.session.flush()
        self.assertEqual(await status(), "active")
        newer_approval = Approval(
            approval_group_id=uuid4(),
            system_id=project.id,
            system_version_id=project.working_version_id,
            gate_key="final_tests",
            subject_type="artifact",
            subject_id=newer.id,
            requested_at=approval.requested_at,
            required_role_key=RoleKey.QA_LEAD,
            requested_by_id=self.principal.user_id,
            status="approved",
            approver_id=self.principal.user_id,
            decided_at=datetime.now(UTC),
        )
        self.session.add(newer_approval)
        await self.session.flush()
        self.assertEqual(await status(), "complete")
        await SystemService.update(
            self.session,
            self.principal,
            project.id,
            SystemUpdateRequest(status=SystemStatus.ARCHIVED),
            uuid4(),
        )
        self.assertEqual(await status(), "inactive")
        await SystemService.update(
            self.session,
            self.principal,
            project.id,
            SystemUpdateRequest(status=SystemStatus.ACTIVE),
            uuid4(),
        )
        self.assertEqual(await status(), "complete")
        newer_approval.invalidated_at = datetime.now(UTC)
        await self.session.flush()
        self.assertEqual(await status(), "active")

    async def test_duplicate_owner_role_is_rejected_by_contract(self) -> None:
        owner = await self._add_workspace_member(RoleKey.BUSINESS_OWNER)
        duplicate = SystemOwnerInput(
            user_id=owner.user_id,
            role_key=RoleKey.BUSINESS_OWNER,
        )

        with self.assertRaises(ValidationError):
            self._create_request(owners=[duplicate, duplicate])

    async def test_owner_must_be_active_workspace_member(self) -> None:
        from core.v1.services.system import SystemService

        request = self._create_request(
            owners=[
                SystemOwnerInput(
                    user_id=uuid4(),
                    role_key=RoleKey.BUSINESS_OWNER,
                )
            ]
        )

        with self.assertRaises(BadRequestError):
            await SystemService.create(
                self.session,
                self.principal,
                request,
                uuid4(),
            )

    async def test_failure_after_system_flush_rolls_back_everything(self) -> None:
        from core.v1.services.system import SystemService

        before = await self._related_counts()
        with (
            patch.object(
                SystemService,
                "_create_initial_version",
                new=AsyncMock(side_effect=ForcedCreationFailure("version failed")),
            ),
            self.assertRaises(ForcedCreationFailure),
        ):
            await SystemService.create(
                self.session,
                self.principal,
                self._create_request(),
                uuid4(),
            )

        self.assertEqual(await self._related_counts(), before)

    async def test_admin_list_uses_two_queries_for_any_result_size(self) -> None:
        from core.v1.services.system import SystemService

        for index in range(4):
            await SystemService.create(
                self.session,
                self.principal,
                self._create_request(key=f"system-{index}-{uuid4().hex[:8]}"),
                uuid4(),
            )

        self.reset_statement_count()
        page = await SystemService.list_visible(
            self.session,
            self.principal,
            limit=3,
            offset=0,
        )

        self.assertEqual(self.executed_statements, 2)
        self.assertEqual(len(page.items), 3)
        self.assertEqual(page.total, 4)

    async def test_non_admin_lists_only_actively_assigned_systems(self) -> None:
        from core.v1.services.system import SystemService

        member = await self._add_workspace_member(RoleKey.REVIEWER)
        first = await SystemService.create(
            self.session,
            self.principal,
            self._create_request(key=f"visible-{uuid4().hex[:8]}"),
            uuid4(),
        )
        await SystemService.create(
            self.session,
            self.principal,
            self._create_request(key=f"hidden-{uuid4().hex[:8]}"),
            uuid4(),
        )
        self.session.add(
            AccessAssignment(
                user_id=member.user_id,
                workspace_id=None,
                system_id=first.id,
                role_key=RoleKey.REVIEWER,
                is_primary=False,
                status="active",
                assigned_by_id=self.principal.user_id,
            )
        )
        await self.session.flush()
        member_principal = self.principal.model_copy(
            update={
                "user_id": member.user_id,
                "email": member.email,
                "workspace_role": RoleKey.REVIEWER,
                "is_workspace_admin": False,
            }
        )

        page = await SystemService.list_visible(
            self.session,
            member_principal,
            limit=50,
            offset=0,
        )

        self.assertEqual(page.total, 1)
        self.assertEqual(page.items[0].id, first.id)

    async def test_hidden_and_missing_systems_return_same_error(self) -> None:
        from core.v1.services.system import SystemService

        member = await self._add_workspace_member(RoleKey.REVIEWER)
        hidden = await SystemService.create(
            self.session,
            self.principal,
            self._create_request(),
            uuid4(),
        )
        member_principal = self.principal.model_copy(
            update={
                "user_id": member.user_id,
                "email": member.email,
                "workspace_role": RoleKey.REVIEWER,
                "is_workspace_admin": False,
            }
        )

        for system_id in (hidden.id, uuid4()):
            with self.assertRaisesRegex(NotFoundError, "System not found"):
                await SystemService.get_visible(
                    self.session,
                    member_principal,
                    system_id,
                )

    async def test_update_enforces_stage_and_status_transitions(self) -> None:
        from core.v1.services.system import SystemService

        created = await SystemService.create(
            self.session,
            self.principal,
            self._create_request(),
            uuid4(),
        )
        updated = await SystemService.update(
            self.session,
            self.principal,
            created.id,
            SystemUpdateRequest(current_stage=LifecycleStage.CONTEXT),
            uuid4(),
        )
        self.assertEqual(updated.current_stage, LifecycleStage.CONTEXT)

        with self.assertRaises(BadRequestError):
            await SystemService.update(
                self.session,
                self.principal,
                created.id,
                SystemUpdateRequest(current_stage=LifecycleStage.RELEASE),
                uuid4(),
            )

        archived = await SystemService.update(
            self.session,
            self.principal,
            created.id,
            SystemUpdateRequest(status=SystemStatus.ARCHIVED),
            uuid4(),
        )
        self.assertEqual(archived.status, SystemStatus.ARCHIVED)
        reactivated = await SystemService.update(
            self.session,
            self.principal,
            created.id,
            SystemUpdateRequest(status=SystemStatus.ACTIVE),
            uuid4(),
        )
        self.assertEqual(reactivated.status, SystemStatus.ACTIVE)

    async def test_pending_reassignment_preserves_review_evidence_and_history(self):
        from datetime import UTC, datetime

        from core.v1.services.lifecycle.decision_records import actor_approval
        from core.v1.services.system import SystemService
        from model.database.v1 import ApprovalInput
        from utils.v1.enum import ContextDecision

        original = self.principal.user_id
        next_reviewer = (await self._add_workspace_member(RoleKey.REVIEWER)).user_id
        project = await SystemService.create(
            self.session, self.principal, self._create_request(), uuid4()
        )
        gate = ReviewGate.REQUIREMENTS
        revision_ids = []
        for revision in (1, 2):
            artifact = Artifact(
                system_id=project.id,
                introduced_in_version_id=project.working_version_id,
                created_by_id=original,
                kind="requirement_baseline",
                ingestion_method="generated",
                scan_status="not_scanned",
                extraction_status="pending",
                classification="internal",
                artifact_revision=revision,
            )
            self.session.add(artifact)
            await self.session.flush()
            revision_ids.append(artifact.id)

        other_version = SystemVersion(
            system_id=project.id, version_no=2, status="draft", created_by_id=original
        )
        self.session.add(other_version)
        await self.session.flush()
        group = uuid4()

        def review(**values):
            row = Approval(
                **{
                    "system_id": project.id,
                    "system_version_id": project.working_version_id,
                    "gate_key": gate,
                    "approval_group_id": group,
                    "subject_id": revision_ids[-1],
                    "subject_type": "requirement_baseline",
                    "required_role_key": RoleKey.TECHNICAL_OWNER,
                    "requested_by_id": original,
                    "status": "pending",
                    "assigned_user_id": original,
                    **values,
                }
            )
            self.session.add(row)
            return row

        now = datetime.now(UTC)
        signed = review(
            status="approved",
            approver_id=original,
            decided_at=now,
            requested_at=now,
            comment="Original recorded decision",
            required_role_key=RoleKey.BUSINESS_OWNER,
            assigned_user_id=None,
        )
        await self.session.flush()
        pending = review(subject_hash="a" * 64)
        stale = review(subject_id=revision_ids[0])
        invalidated = review(invalidated_at=now)
        superseded = review(superseded_by_id=signed.id)
        historical = review(system_version_id=other_version.id)
        await self.session.flush()
        evidence = ApprovalInput(
            system_id=project.id,
            approval_id=pending.id,
            artifact_id=revision_ids[0],
            input_hash="a" * 64,
            input_role="context_package",
        )
        self.session.add(evidence)
        await self.session.commit()

        request = SystemUpdateRequest(review_gate_approvers={gate: next_reviewer})
        correlation = uuid4()
        await SystemService.update(
            self.session, self.principal, project.id, request, correlation
        )
        await SystemService.update(
            self.session, self.principal, project.id, request, uuid4()
        )
        self.assertEqual(pending.reviewer_ids, [str(next_reviewer)])
        self.assertIsNone(pending.assigned_user_id)
        self.assertEqual(pending.status, "pending")
        self.assertEqual(pending.subject_hash, "a" * 64)
        self.assertEqual(evidence.approval_id, pending.id)
        self.assertEqual(
            (signed.approver_id, signed.comment, signed.decided_at),
            (original, "Original recorded decision", now),
        )
        for row in (stale, invalidated, superseded, historical):
            self.assertEqual(row.reviewer_ids, [str(original)])

        transfers = list(
            await self.session.scalars(
                select(AuditEvent).where(
                    AuditEvent.system_id == project.id,
                    AuditEvent.event_type == "approval.reviewer_reassigned",
                )
            )
        )
        self.assertEqual(len(transfers), 1)
        event = transfers[0]
        self.assertEqual(
            (event.subject_id, event.user_id, event.correlation_id),
            (pending.id, original, correlation),
        )
        self.assertEqual(
            event.details,
            {
                "previous_reviewer_ids": [str(original)],
                "reviewer_ids": [str(next_reviewer)],
            },
        )
        with self.assertRaises(AuthorizationError):
            await actor_approval(
                self.session,
                original,
                project.id,
                [signed, pending],
                ContextDecision.APPROVE,
            )
        chosen, assignment = await actor_approval(
            self.session,
            next_reviewer,
            project.id,
            [signed, pending],
            ContextDecision.APPROVE,
        )
        self.assertEqual((chosen.id, assignment.user_id), (pending.id, next_reviewer))

    async def test_named_review_setup_grants_the_role_without_management_access(self):
        from core.v1.services.system import SystemService

        reviewer = await self._add_workspace_member(RoleKey.REVIEWER)
        second = await self._add_workspace_member(RoleKey.REVIEWER)
        gates = {
            gate: gate in {ReviewGate.FINAL_TESTS, ReviewGate.DATA_FLOW}
            for gate in ReviewGate
        }
        request = self._create_request().model_copy(
            update={
                "review_gates": gates,
                "review_gate_approvers": {
                    ReviewGate.FINAL_TESTS: [reviewer.user_id],
                    ReviewGate.DATA_FLOW: [second.user_id],
                },
            }
        )
        project = await SystemService.create(
            self.session, self.principal, request, uuid4()
        )
        self.assertEqual(project.review_gates, gates)
        self.assertEqual(
            project.review_gate_approvers,
            {
                ReviewGate.FINAL_TESTS: [reviewer.user_id],
                ReviewGate.DATA_FLOW: [second.user_id],
            },
        )
        assignments = [
            owner
            for owner in project.owners
            if owner.user_id in {reviewer.user_id, second.user_id}
        ]
        self.assertEqual(len(assignments), 2)
        self.assertTrue(
            all(
                item.role_key == RoleKey.REVIEWER and not item.is_primary
                for item in assignments
            )
        )

        updated = await SystemService.update(
            self.session,
            self.principal,
            project.id,
            SystemUpdateRequest(
                review_gates={ReviewGate.DATA_FLOW: True},
                review_gate_approvers={ReviewGate.DATA_FLOW: reviewer.user_id},
            ),
            uuid4(),
        )
        self.assertEqual(
            updated.review_gate_approvers[ReviewGate.DATA_FLOW],
            [reviewer.user_id],
        )
        await SystemService.update(
            self.session,
            self.principal,
            project.id,
            SystemUpdateRequest(review_gates={ReviewGate.DATA_FLOW: False}),
            uuid4(),
        )
        with self.assertRaises(BadRequestError):
            await SystemService.update(
                self.session,
                self.principal,
                project.id,
                SystemUpdateRequest(
                    review_gates={ReviewGate.CONTEXT: True},
                    review_gate_approvers={ReviewGate.CONTEXT: uuid4()},
                ),
                uuid4(),
            )
        persisted = await SystemService.get_visible(
            self.session, self.principal, project.id
        )
        self.assertFalse(persisted.review_gates[ReviewGate.CONTEXT])
        result = await SystemService.update(
            self.session,
            self.principal,
            project.id,
            SystemUpdateRequest(
                review_gates={ReviewGate.FINAL_TESTS: False},
                review_gate_approvers={ReviewGate.FINAL_TESTS: None},
            ),
            uuid4(),
        )
        self.assertFalse(any(result.review_gates.values()))
        self.assertEqual(result.review_gate_approvers, {})

    async def test_reviewer_update_grants_and_reactivates_only_project_review_access(
        self,
    ):
        from core.v1.services.system import SystemService
        from utils.v1.enum import AssignmentStatus

        person = await self._add_workspace_member(RoleKey.REVIEWER)
        project = await SystemService.create(
            self.session, self.principal, self._create_request(), uuid4()
        )
        request = SystemUpdateRequest(
            review_gates={gate: True for gate in ReviewGate},
            review_gate_approvers={gate: person.user_id for gate in ReviewGate},
        )
        for _ in range(2):
            updated = await SystemService.update(
                self.session, self.principal, project.id, request, uuid4()
            )
            assignments = [
                owner for owner in updated.owners if owner.user_id == person.user_id
            ]
            self.assertEqual(len(assignments), 1)
            self.assertEqual(assignments[0].role_key, RoleKey.REVIEWER)
            self.assertFalse(assignments[0].is_primary)
            self.assertTrue(
                all(
                    ids == [person.user_id]
                    for ids in updated.review_gate_approvers.values()
                )
            )
        assignment = await self.session.scalar(
            select(AccessAssignment).where(
                AccessAssignment.system_id == project.id,
                AccessAssignment.user_id == person.user_id,
                AccessAssignment.role_key == RoleKey.REVIEWER,
            )
        )
        self.assertEqual(
            await self.session.scalar(
                select(func.count(AuditEvent.id)).where(
                    AuditEvent.subject_id == assignment.id,
                    AuditEvent.event_type == "system.member_added",
                )
            ),
            1,
        )
        assignment.status = AssignmentStatus.REVOKED
        await self.session.commit()
        await SystemService.update(
            self.session, self.principal, project.id, request, uuid4()
        )
        await self.session.refresh(assignment)
        self.assertEqual(assignment.status, AssignmentStatus.ACTIVE)
        self.assertEqual(
            await self.session.scalar(
                select(func.count(AuditEvent.id)).where(
                    AuditEvent.subject_id == assignment.id,
                    AuditEvent.event_type == "system.member_reactivated",
                )
            ),
            1,
        )

    async def test_reviewer_update_rejects_revoked_workspace_access_atomically(self):
        from core.v1.services.system import SystemService
        from utils.v1.enum import AssignmentStatus

        person = await self._add_workspace_member(RoleKey.REVIEWER)
        project = await SystemService.create(
            self.session, self.principal, self._create_request(), uuid4()
        )
        before = dict(project.review_gates)
        workspace_assignment = await self.session.scalar(
            select(AccessAssignment).where(
                AccessAssignment.workspace_id == self.principal.workspace_id,
                AccessAssignment.user_id == person.user_id,
            )
        )
        workspace_assignment.status = AssignmentStatus.REVOKED
        await self.session.commit()
        with self.assertRaisesRegex(BadRequestError, "active members"):
            await SystemService.update(
                self.session,
                self.principal,
                project.id,
                SystemUpdateRequest(
                    review_gates={ReviewGate.CONTEXT: not before[ReviewGate.CONTEXT]},
                    review_gate_approvers={ReviewGate.REQUIREMENTS: person.user_id},
                ),
                uuid4(),
            )
        persisted = await SystemService.get_visible(
            self.session, self.principal, project.id
        )
        self.assertEqual(persisted.review_gates, before)
        self.assertFalse(
            any(owner.user_id == person.user_id for owner in persisted.owners)
        )

    async def _add_workspace_member(self, role: RoleKey):
        from core.v1.services.workspace import AccessService

        suffix = uuid4().hex
        return await AccessService.add_workspace_member(
            self.session,
            self.principal,
            WorkspaceMemberCreateRequest(
                password="Workspace test password!42",
                tenant_id=f"tenant-{suffix}",
                object_id=f"object-{suffix}",
                email=f"member-{suffix}@metlife.com",
                role_key=role,
            ),
            uuid4(),
        )

    def _create_request(
        self,
        *,
        key: str | None = None,
        owners: list[SystemOwnerInput] | None = None,
    ) -> SystemCreateRequest:
        return SystemCreateRequest(
            system_key=key or f"system-{uuid4().hex[:8]}",
            market_code="IN",
            lifecycle_template_key="aiae-standard",
            owners=owners or [],
        )

    async def _related_counts(self) -> tuple[int, int, int, int]:
        values = []
        for model in (System, SystemVersion, AccessAssignment, AuditEvent):
            count = await self.session.scalar(select(func.count(model.id)))
            values.append(int(count or 0))
        return tuple(values)


class SystemRouteTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        await FoundationSeedService.seed(self.session, self.foundation_config)
        from core.v1.services.auth import AuthService

        self.principal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)

    async def asyncTearDown(self) -> None:
        await self.close_foundation_database()

    async def test_create_accepts_single_approver_and_returns_saved_roles(self):
        from core.v1.api.system.system_api import router
        from core.v1.services.auth import get_current_principal

        app = FastAPI()
        app.include_router(router, prefix="/api/v1/systems")
        app.dependency_overrides[get_db] = self.database_override
        app.dependency_overrides[get_current_principal] = lambda: self.principal
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.post(
                "/api/v1/systems",
                json={
                    "system_key": "single-approver-project",
                    "market_code": "IN",
                    "lifecycle_template_key": "aiae-standard",
                    "single_approver_id": str(self.principal.user_id),
                    "owners": [
                        {
                            "user_id": str(self.principal.user_id),
                            "role_key": "business_owner",
                            "is_primary": True,
                        }
                    ],
                },
            )
        self.assertEqual(response.status_code, 201, response.text)
        data = response.json()["data"]
        self.assertEqual(
            {owner["role_key"] for owner in data["owners"]},
            {
                "business_owner",
                "data_owner",
                "technical_owner",
                "qa_lead",
                "reviewer",
            },
        )
        self.assertTrue(
            all(
                owner["user_id"] == str(self.principal.user_id)
                for owner in data["owners"]
            )
        )

    async def test_create_project_persists_selected_approval_gates(self) -> None:
        from core.v1.api.system.system_api import router
        from core.v1.services.auth import get_current_principal

        app = FastAPI()
        app.include_router(router, prefix="/api/v1/systems")
        app.dependency_overrides[get_db] = self.database_override
        app.dependency_overrides[get_current_principal] = lambda: self.principal

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            for key, required in (
                ("mixed-gates", {"data_flow"}),
                ("no-required-gates", set()),
            ):
                with self.subTest(project=key):
                    gates = {gate.value: gate.value in required for gate in ReviewGate}
                    reviewers = {gate: str(self.principal.user_id) for gate in required}
                    created = await client.post(
                        "/api/v1/systems",
                        json={
                            "system_key": key,
                            "market_code": "IN",
                            "lifecycle_template_key": "lead-nurturing",
                            "review_gates": gates,
                            "review_gate_approvers": reviewers,
                        },
                    )
                    self.assertEqual(created.status_code, 201, created.text)
                    project_id = created.json()["data"]["id"]
                    reloaded = await client.get(f"/api/v1/systems/{project_id}")
                    self.assertEqual(reloaded.status_code, 200, reloaded.text)
                    project = reloaded.json()["data"]
                    self.assertEqual(project["review_gates"], gates)
                    self.assertEqual(
                        project["review_gate_approvers"],
                        {gate: [user_id] for gate, user_id in reviewers.items()},
                    )

    async def test_prototype_review_can_be_optional_when_all_other_gates_are_off(
        self,
    ) -> None:
        from core.v1.api.system.system_api import router
        from core.v1.services.auth import get_current_principal

        app = FastAPI()
        app.include_router(router, prefix="/api/v1/systems")
        app.dependency_overrides[get_db] = self.database_override
        app.dependency_overrides[get_current_principal] = lambda: self.principal

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            created = await client.post(
                "/api/v1/systems",
                json={
                    "system_key": "prototype-review",
                    "market_code": "IN",
                    "lifecycle_template_key": "aiae-standard",
                },
            )
            self.assertEqual(created.status_code, 201, created.text)
            project = created.json()["data"]
            path = f"/api/v1/systems/{project['id']}"
            self.assertTrue(all(project["review_gates"].values()))

            user_id = str(self.principal.user_id)
            rejected = await client.post(
                "/api/v1/systems",
                json={
                    "system_key": "invalid-reviewers",
                    "market_code": "IN",
                    "lifecycle_template_key": "aiae-standard",
                    "review_gate_approvers": {"prototype": [user_id, str(uuid4())]},
                },
            )
            self.assertEqual(rejected.status_code, 422, rejected.text)
            rejected = await client.patch(
                path,
                json={"review_gate_approvers": {"prototype": [user_id, str(uuid4())]}},
            )
            self.assertEqual(rejected.status_code, 422, rejected.text)

            other_gates = {
                gate: False for gate in project["review_gates"] if gate != "prototype"
            }
            initial_update = await client.patch(
                path, json={"review_gates": other_gates}
            )
            self.assertEqual(initial_update.status_code, 200, initial_update.text)
            self.assertTrue(initial_update.json()["data"]["review_gates"]["prototype"])

            disabled = await client.patch(
                path, json={"review_gates": {"prototype": False}}
            )
            self.assertEqual(disabled.status_code, 200, disabled.text)
            self.assertTrue(
                all(
                    not enabled
                    for enabled in disabled.json()["data"]["review_gates"].values()
                )
            )

            reenabled = await client.patch(
                path,
                json={
                    "review_gates": {"prototype": True},
                    "review_gate_approvers": {"prototype": user_id},
                },
            )
            self.assertEqual(reenabled.status_code, 200, reenabled.text)
            self.assertEqual(
                reenabled.json()["data"]["review_gate_approvers"],
                {"prototype": [user_id]},
            )
            reloaded = await client.get(path)
            self.assertEqual(reloaded.status_code, 200, reloaded.text)
            self.assertEqual(
                reloaded.json()["data"]["review_gates"],
                {**other_gates, "prototype": True},
            )

    async def test_system_router_exposes_project_endpoints(self) -> None:
        from core.v1.api.system.system_api import router
        from core.v1.services.auth import get_current_principal

        app = FastAPI()
        app.include_router(router, prefix="/api/v1/systems")
        app.dependency_overrides[get_db] = self.database_override
        app.dependency_overrides[get_current_principal] = lambda: self.principal

        paths = {
            (path, method.upper())
            for path, operations in app.openapi()["paths"].items()
            for method in operations
        }
        self.assertTrue(
            {
                ("/api/v1/systems", "GET"),
                ("/api/v1/systems", "POST"),
                ("/api/v1/systems/{system_id}", "GET"),
                ("/api/v1/systems/{system_id}", "PATCH"),
                ("/api/v1/systems/{system_id}", "DELETE"),
            }.issubset(paths)
        )

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get("/api/v1/systems")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["total"], 0)


if __name__ == "__main__":
    unittest.main()
