"""Exercise the approval inbox against the real lifecycle ledger and ACLs."""

import unittest
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient

from core.v1.api.workspace.workspace_api import router
from core.v1.services.auth import AuthService, get_current_principal
from core.v1.services.foundation import FoundationSeedService
from core.v1.services.system import SystemService
from model.api.v1.system import SystemCreateRequest, SystemOwnerInput
from model.database.v1 import AccessAssignment, Approval, Artifact, System, User
from tests.foundation_fakes import FoundationDatabaseTestCase
from utils.v1.connections import get_db
from utils.v1.enum import RoleKey


class ApprovalInboxTests(FoundationDatabaseTestCase, unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await self.open_foundation_database()
        self.addAsyncCleanup(self.close_foundation_database)
        await FoundationSeedService.seed(self.session, self.foundation_config)
        self.admin = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)
        self.project = await SystemService.create(
            self.session,
            self.admin,
            SystemCreateRequest(
                system_key="test-approvals",
                display_name="Task management",
                market_code="JP",
                lifecycle_template_key="standard",
                owners=[
                    SystemOwnerInput(
                        user_id=self.admin.user_id, role_key=RoleKey.PROJECT_OWNER
                    )
                ],
            ),
            uuid4(),
        )
        self.system = await self.session.get(System, self.project.id)
        self.system.current_stage = "requirements"
        self.app = FastAPI()
        self.app.include_router(router, prefix="/workspace")
        self.app.dependency_overrides[get_db] = self.database_override

    async def member(self):
        user = User(
            tenant_id="inbox-test",
            object_id=uuid4().hex,
            email=f"inbox-{uuid4().hex}@example.com",
            username=f"Reviewer {uuid4().hex[:8]}",
            status="active",
        )
        self.session.add(user)
        await self.session.flush()
        self.session.add(
            AccessAssignment(
                user_id=user.id,
                workspace_id=self.admin.workspace_id,
                role_key="reviewer",
                status="active",
                is_primary=False,
                assigned_by_id=self.admin.user_id,
            )
        )
        await self.session.flush()
        return self.admin.model_copy(
            update={
                "user_id": user.id,
                "workspace_role": RoleKey.REVIEWER,
                "is_workspace_admin": False,
            }
        )

    async def review(self, reviewer, revision, *, optional=False):
        artifact = Artifact(
            system_id=self.system.id,
            introduced_in_version_id=self.system.working_version_id,
            created_by_id=self.admin.user_id,
            kind="requirement_baseline",
            ingestion_method="generated",
            scan_status="not_scanned",
            extraction_status="pending",
            artifact_revision=revision,
            classification="internal",
        )
        self.session.add(artifact)
        await self.session.flush()
        group_id = uuid4()
        approvals = [
            Approval(
                approval_group_id=group_id,
                system_id=artifact.system_id,
                system_version_id=artifact.introduced_in_version_id,
                gate_key="requirements",
                subject_type=artifact.kind,
                subject_id=artifact.id,
                required_role_key=role,
                assigned_user_ids=[str(reviewer.user_id)] if not optional else None,
                requested_by_id=self.admin.user_id,
                status="pending",
                review_optional=optional,
                requested_at=datetime.now(UTC),
            )
            for role in ("business_owner", "technical_owner")
        ]
        self.session.add_all(approvals)
        await self.session.flush()
        return approvals

    async def fetch(self, principal):
        def identity():
            if principal is None:
                raise HTTPException(status_code=401)
            return principal

        self.app.dependency_overrides[get_current_principal] = identity
        async with AsyncClient(
            transport=ASGITransport(app=self.app), base_url="http://test"
        ) as client:
            return await client.get("/workspace/approvals")

    async def test_one_review_per_group_and_only_the_assigned_reviewer_can_act(self):
        reviewer = await self.member()
        outsider = await self.member()
        self.system.review_gate_approvers = {"requirements": [str(reviewer.user_id)]}
        self.session.add(
            AccessAssignment(
                user_id=reviewer.user_id,
                system_id=self.system.id,
                role_key="reviewer",
                status="active",
                is_primary=False,
                assigned_by_id=self.admin.user_id,
            )
        )
        await self.review(reviewer, 1)
        current, alternate = await self.review(reviewer, 2)

        self.assertEqual((await self.fetch(None)).status_code, 401)
        self.assertEqual(
            (await self.fetch(outsider)).json(),
            {
                "for_you": [],
                "waiting": [],
                "completed": [],
            },
        )
        other_workspace = self.admin.model_copy(update={"workspace_id": uuid4()})
        self.assertEqual((await self.fetch(other_workspace)).json()["waiting"], [])
        mine = (await self.fetch(reviewer)).json()
        self.assertEqual(len(mine["for_you"]), 1)
        row = mine["for_you"][0]
        self.assertEqual(row["revision"], 2)
        self.assertEqual(row["project_name"], "Task management")
        self.assertEqual(row["section"], "Business requirements")
        self.assertEqual(
            row["href"], f"/systems/{self.system.id}/requirements/review?version=2"
        )
        self.assertEqual(row["reviewers"][0]["id"], str(reviewer.user_id))
        admin = (await self.fetch(self.admin)).json()
        self.assertEqual(admin["for_you"], [])
        self.assertEqual(admin["waiting"], [row])

        current.status = "changes_requested"
        current.approver_id = reviewer.user_id
        current.decided_at = datetime.now(UTC)
        alternate.superseded_by_id = current.id
        await self.session.flush()
        changed = (await self.fetch(reviewer)).json()
        self.assertEqual(changed["for_you"], [])
        self.assertEqual(changed["completed"][0]["status"], "changes_requested")
        self.assertEqual(changed["completed"][0]["href"], row["href"])

    async def test_role_fallback_archived_project_and_automatic_decision(self):
        required, alternate = await self.review(self.admin, 1)
        required.assigned_user_ids = None
        alternate.assigned_user_ids = None
        await self.session.flush()
        self.assertEqual(len((await self.fetch(self.admin)).json()["for_you"]), 1)

        required.status = "approved"
        required.approver_id = self.admin.user_id
        required.decided_at = datetime.now(UTC)
        alternate.superseded_by_id = required.id
        policy, spare = await self.review(self.admin, 2, optional=True)
        policy.status = "approved"
        policy.decided_at = datetime.now(UTC)
        spare.superseded_by_id = policy.id
        await self.session.flush()

        self.system.status = "archived"
        await self.session.flush()
        archived = (await self.fetch(self.admin)).json()
        self.assertEqual(archived["for_you"], [])
        self.assertEqual(archived["waiting"], [])
        self.assertEqual([item["revision"] for item in archived["completed"]], [1])
