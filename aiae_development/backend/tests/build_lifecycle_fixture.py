"""Rollback-isolated Build API setup with real artifact and review persistence."""

import re
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from sqlalchemy import select

from config.v1.build_config import BuildConfig
from core.v1.api.agents.build_api import router
from core.v1.api.agents.final_test_api import router as final_test_router
from core.v1.services.build.schemas import BuildBundle, BuildCheck
from core.v1.services.build.validation import files_hash
from core.v1.services.lifecycle.evidence_queries import required_roles
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactMetadata,
    GeneratedArtifactService,
)
from core.v1.services.planning.schemas import PlanningBundle
from core.v1.services.prototype.schemas import PrototypeBundle
from model.database.v1 import AccessAssignment, Approval, ArtifactObject
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.requirements_lifecycle_fixture import RequirementsLifecycleCase
from tests.test_build import project, verification
from utils.v1.enum import ArtifactClassification, LifecycleStage, RoleKey


class BuildLifecycleCase(RequirementsLifecycleCase):
    open_build_question = None
    additional_build_questions = ()
    build_cases = None

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.directory = TemporaryDirectory()
        try:
            self.app.include_router(router, prefix="/systems")
            self.app.include_router(final_test_router, prefix="/systems")
            self.system.current_stage = LifecycleStage.BUILD
            self.conversation.stage_key = LifecycleStage.BUILD
            roles = set(
                await self.session.scalars(
                    select(AccessAssignment.role_key).where(
                        AccessAssignment.system_id == self.system.id,
                        AccessAssignment.user_id == self.principal.user_id,
                    )
                )
            )
            self.grant_roles(
                *(
                    r
                    for r in (
                        RoleKey.BUSINESS_OWNER,
                        RoleKey.DATA_OWNER,
                        RoleKey.TECHNICAL_OWNER,
                        RoleKey.QA_LEAD,
                    )
                    if r not in roles
                )
            )
            await self.session.flush()
            fixture = build_evidence(cases=self.build_cases)
            identities = {}
            inputs = []
            self.input_artifacts = []
            for evidence in (fixture, *fixture.additional):
                content = evidence.source.content
                kind = evidence.source.category
                if kind == "test_case_baseline":
                    content = (
                        re.sub(
                            r"(?m)^(TC-\d+):\s*(REQ-\d+(?:,\s*REQ-\d+)*):[ \t]*(.*)$",
                            r"## \1 · \3\n\n- **Requirements:** \2"
                            r"\n- **Audience:** technical",
                            content,
                        )
                        + "\n\n"
                    )
                schema = {
                    "implementation_plan": PlanningBundle,
                    "html_prototype": PrototypeBundle,
                }.get(kind)
                if schema:
                    bundle = schema.model_validate_json(content)
                    if kind == "implementation_plan" and self.open_build_question:
                        bundle.plan.tasks[0].readiness = "proposed"
                        bundle.plan.tasks[0].open_decisions = [
                            self.open_build_question,
                            *self.additional_build_questions,
                        ]
                    for item in bundle.inputs:
                        actual = identities[item.artifact_id]
                        item.artifact_id = actual["artifact_id"]
                        item.object_id = actual["object_id"]
                        item.checksum_sha256 = actual["checksum_sha256"]
                    content = bundle.model_dump_json()
                artifact, obj = await self.add_build_input(kind, content)
                actual = dict(
                    artifact_id=artifact.id,
                    object_id=obj.id,
                    kind=kind,
                    checksum_sha256=obj.checksum_sha256,
                )
                identities[evidence.artifact_id] = actual
                inputs.append(actual)
            self.output = BuildBundle(
                prompt_version="fixture",
                inputs=inputs,
                status="checks_passed",
                project=project(),
                verification=verification(),
                checks=[
                    BuildCheck(
                        runtime_id="python-stdlib",
                        attempt=0,
                        project_sha256=files_hash(project().files),
                        verification_sha256=files_hash(verification().files),
                        image_id="sha256:fixture",
                        exit_code=0,
                        timed_out=False,
                        tests_run=1,
                        failures=0,
                        errors=0,
                        skipped=0,
                        log="fixture execution evidence",
                        latency_ms=1,
                    )
                ],
                model_calls=2,
                latency_ms=1,
                workspace_key=uuid4().hex,
            )

            async def native_check(project, verification, *_args, **_kwargs):
                return self.output.checks[-1].model_copy(
                    update={
                        "project_sha256": files_hash(project.files),
                        "verification_sha256": files_hash(verification.files),
                        "test_reports": {
                            "acceptance/report.xml": "<testsuite>"
                            + "".join(
                                '<testcase name="' + case.test_name + '"/>'
                                for case in verification.cases
                            )
                            + "</testsuite>"
                        },
                    }
                )

            self.final_runner = patch(
                "core.v1.services.build.final_testing.DockerBuildRunner.check",
                AsyncMock(side_effect=native_check),
            )
            self.final_runner.start()
            self.addCleanup(self.final_runner.stop)
            self.settings = BuildConfig(
                AIAE_BUILD_TASK_EXECUTION_ENABLED=False,
                AIAE_BUILD_TASK_DELIVERY_REQUIRED=False,
                AIAE_BUILD_ENABLED=True,
                AIAE_BUILD_ROOT=Path(self.directory.name),
            )
            graph_config = patch(
                "core.v1.services.agents.graph.build.BuildConfig",
                return_value=self.settings,
            )
            final_config = patch(
                "core.v1.services.build.final_testing.BuildConfig",
                return_value=self.settings,
            )
            handover_config = patch(
                "core.v1.services.build.handover.BuildConfig",
                return_value=self.settings,
            )
            graph_config.start()
            final_config.start()
            handover_config.start()
            self.addCleanup(graph_config.stop)
            self.addCleanup(final_config.stop)
            self.addCleanup(handover_config.stop)
            self.config_patch = patch(
                "core.v1.services.build.generation.BuildConfig",
                return_value=self.settings,
            )
            self.config_patch.start()
            self.draft_patch = patch(
                "core.v1.services.build.generation.draft_build", new_callable=AsyncMock
            )
            self.draft = self.draft_patch.start()
            self.draft.return_value = _agent_result(self.output, "f")
            await self.session.commit()
        except BaseException:
            self.directory.cleanup()
            await super().asyncTearDown()
            raise

    async def asyncTearDown(self):
        self.draft_patch.stop()
        self.config_patch.stop()
        self.directory.cleanup()
        await super().asyncTearDown()

    async def add_build_input(self, kind, content):
        staged = await GeneratedArtifactService.stage_markdown(self.storage, content)
        artifact = await GeneratedArtifactService.add_models(
            self.session,
            staged,
            GeneratedArtifactMetadata(
                system_id=self.system.id,
                system_version_id=self.system.working_version_id,
                created_by_id=self.principal.user_id,
                kind=kind,
                filename=kind + ".json",
                classification=ArtifactClassification.INTERNAL,
            ),
        )
        await self.session.flush()
        obj = await self.session.scalar(
            select(ArtifactObject).where(ArtifactObject.artifact_id == artifact.id)
        )
        for role in required_roles(kind):
            assignment = await self.session.scalar(
                select(AccessAssignment).where(
                    AccessAssignment.system_id == self.system.id,
                    AccessAssignment.user_id == self.principal.user_id,
                    AccessAssignment.role_key == role,
                )
            )
            self.session.add(
                Approval(
                    id=uuid4(),
                    approval_group_id=uuid4(),
                    system_id=self.system.id,
                    system_version_id=self.system.working_version_id,
                    gate_key=kind,
                    subject_type=kind,
                    subject_id=artifact.id,
                    subject_hash=obj.checksum_sha256
                    if kind == "implementation_plan"
                    else None,
                    required_role_key=role,
                    requested_by_id=self.principal.user_id,
                    status="approved",
                    approver_id=self.principal.user_id,
                    authority_assignment_id=assignment.id,
                )
            )
        await self.session.flush()
        self.input_artifacts.append(artifact)
        return artifact, obj

    async def start_build(self):
        response = await self._stream({"action": "start_build"})
        self.assertEqual(response.status_code, 200, response.text)
        return response, self._event_data(response, "build_completed")[
            "build_artifact_id"
        ]
