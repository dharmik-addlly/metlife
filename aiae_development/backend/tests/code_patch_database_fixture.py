"""Real PostgreSQL recovery and approval authority checks."""

from uuid import uuid4

from core.v1.services.auth import AuthService
from core.v1.services.foundation import FoundationSeedService
from core.v1.services.system import SystemService
from model.api.v1.system import SystemCreateRequest
from model.database.v1 import (
    Approval,
    Artifact,
    ArtifactObject,
    CodeRun,
)
from tests.foundation_fakes import FoundationDatabaseTestCase
from tests.repository_fixture import RepositoryFixture
from utils.v1.enum import ApprovalStatus, RoleKey


class CodePatchDatabaseFixture(FoundationDatabaseTestCase, RepositoryFixture):
    package_hash = "a" * 64
    package_size = 2

    async def asyncSetUp(self):
        await RepositoryFixture.asyncSetUp(self)
        await self.open_foundation_database()
        await FoundationSeedService.seed(self.session, self.foundation_config)
        self.principal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)
        created = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"patch-{uuid4().hex[:8]}",
                market_code="IN",
                lifecycle_template_key="aiae-standard",
                owners=[],
            ),
            uuid4(),
        )
        artifact = Artifact(
            id=uuid4(),
            system_id=created.id,
            introduced_in_version_id=created.working_version_id,
            created_by_id=self.principal.user_id,
            kind="context_package",
            ingestion_method="generated",
            scan_status="clean",
            extraction_status="completed",
            artifact_revision=1,
            classification="internal",
        )
        self.session.add(artifact)
        await self.session.flush()
        self.session.add(
            ArtifactObject(
                artifact_id=artifact.id,
                container_name="tests",
                object_key=str(uuid4()),
                blob_version_id="1",
                checksum_sha256=self.package_hash,
                size_bytes=self.package_size,
                content_type="application/json",
                storage_status="available",
            )
        )
        self.code_run = CodeRun(
            id=uuid4(),
            system_id=created.id,
            system_version_id=created.working_version_id,
            context_package_id=artifact.id,
            created_by_id=self.principal.user_id,
            repo_path="repo",
            base_sha=self.sha,
            context_fingerprint=self.package_hash,
            state="workspace_ready",
            intent="Change the approved value",
            plan={"files": ["src/service.ts"]},
            plan_hash="b" * 64,
            allowed_paths=["src/service.ts"],
            check_commands=[],
            event_sequence=0,
        )
        self.session.add(self.code_run)
        await self.session.flush()
        self.plan_approval = None
        for gate, subject, kind in (
            ("context", artifact.id, "context_package"),
            ("code_plan", self.code_run.id, "code_run"),
        ):
            approval = Approval(
                approval_group_id=uuid4(),
                system_id=created.id,
                system_version_id=created.working_version_id,
                gate_key=gate,
                subject_type=kind,
                subject_id=subject,
                required_role_key=RoleKey.TECHNICAL_OWNER,
                requested_by_id=self.principal.user_id,
                status=ApprovalStatus.APPROVED,
                subject_hash=self.code_run.plan_hash if gate == "code_plan" else None,
            )
            self.session.add(approval)
            if gate == "code_plan":
                self.plan_approval = approval
        self.worktree = await self.repository.create_worktree(
            self.code_run.id, self.sha
        )
        self.bind_worktree(self.code_run, self.worktree)
        await self.session.commit()

    async def asyncTearDown(self):
        await self.close_foundation_database()
