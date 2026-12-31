"""Rollback-isolated API tests for architecture, data import, review and metrics."""

import asyncio
import json
from datetime import UTC, datetime
from unittest.mock import patch
from uuid import UUID, uuid4

from sqlalchemy import select

from config.v1.metiq_config import gemini_config
from core.v1.api.agents.delivery_stage_api import router as stage_router
from core.v1.api.agents.lifecycle_api import router as lifecycle_router
from core.v1.api.agents.metrics_api import router as metrics_router
from core.v1.services.agents.jobs.service import AgentRunService
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
)
from core.v1.services.agents.runtime.quality_review_models import ReviewCoveragePatch
from core.v1.services.delivery_stages.fixture_repair import SyntheticDatasetRevision
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    ArchitectureEvidence,
    ArchitectureEvidenceRevision,
    ArchitectureOmission,
    ArchitectureRevision,
    ArchitectureStackItem,
    CaseFixture,
    SyntheticDataset,
)
from core.v1.services.lifecycle.deliverable import PENDING_ARCHITECTURE_DECISIONS
from core.v1.services.lifecycle.evidence_queries import required_roles
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactMetadata,
    GeneratedArtifactService,
)
from core.v1.services.lifecycle.reopening import reopen_artifact_for_qa
from core.v1.services.lifecycle.summary import load_lifecycle_summary
from core.v1.services.prototype.schemas import PrototypeBundle
from model.api.v1.delivery_stage import (
    DecideArchitectureAction,
    StartSyntheticDataAction,
)
from model.database.v1 import (
    AccessAssignment,
    AgentRun,
    AgentRunEvent,
    Approval,
    ApprovalInput,
    Artifact,
    ArtifactChangeRequest,
    Conversation,
    Execution,
    Message,
    SystemVersion,
)
from tests.agent_stream_fakes import parse_sse
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.delivery_stage_results import (
    architecture,
    azure_architecture,
    dataset,
    er_model,
)
from tests.prototype_fixture import (
    PrototypeLifecycleCase,
    application_output,
    prototype_plan,
)
from tests.requirements_lifecycle_fixture import RequirementsLifecycleCase
from tests.test_architecture_review import large_design
from tests.test_stage_job_recovery import isolated_stage_worker
from utils.v1.enum import (
    ArtifactClassification,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
    RoleKey,
)
from utils.v1.errors import ConflictError, ProviderUnavailableError


class DeliveryStageLifecycleTests(RequirementsLifecycleCase):
    add_input = PrototypeLifecycleCase.add_input

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.app.include_router(stage_router, prefix="/systems")
        self.app.include_router(lifecycle_router, prefix="/systems")
        self.app.include_router(metrics_router, prefix="/systems")
        roles = set(
            await self.session.scalars(
                select(AccessAssignment.role_key).where(
                    AccessAssignment.user_id == self.principal.user_id,
                    AccessAssignment.system_id == self.system.id,
                )
            )
        )
        for role in (
            RoleKey.DATA_OWNER,
            RoleKey.BUSINESS_OWNER,
            RoleKey.TECHNICAL_OWNER,
            RoleKey.QA_LEAD,
        ):
            if role not in roles:
                self.grant_roles(role)
        await self.session.flush()
        self.input_artifacts = []
        for kind in (
            "requirement_baseline",
            "context_package",
            "data_mapping_feasibility",
            "data_flow_design",
            "test_case_baseline",
        ):
            self.input_artifacts.append(await self.add_input(kind))
        await self.artifact("entity_relationship_design", er_model())

    async def artifact(self, kind, output):
        if isinstance(output, str):
            staged = await GeneratedArtifactService.stage_markdown(self.storage, output)
            extension, media_type = ".md", "text/markdown"
        else:
            staged = await GeneratedArtifactService.stage_json(
                self.storage, output.model_dump_json()
            )
            extension, media_type = ".json", "application/json"
        artifact = await GeneratedArtifactService.add_models(
            self.session,
            staged,
            GeneratedArtifactMetadata(
                system_id=self.system.id,
                system_version_id=self.system.working_version_id,
                created_by_id=self.principal.user_id,
                kind=kind,
                filename=kind + extension,
                classification=ArtifactClassification.INTERNAL,
                media_type=media_type,
                file_extension=extension,
            ),
        )
        await self.session.flush()
        for role in required_roles(kind):
            assignment = await self.session.scalar(
                select(AccessAssignment).where(
                    AccessAssignment.user_id == self.principal.user_id,
                    AccessAssignment.system_id == self.system.id,
                    AccessAssignment.role_key == role,
                    AccessAssignment.status == "active",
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
                    evidence_artifact_id=artifact.id,
                    required_role_key=role,
                    requested_by_id=self.principal.user_id,
                    approver_id=self.principal.user_id,
                    authority_assignment_id=assignment.id,
                    subject_hash=staged.stored_object.checksum_sha256,
                    status="approved",
                    requested_at=datetime.now(UTC),
                    decided_at=datetime.now(UTC),
                )
            )
        await self.session.commit()
        return artifact

    async def stage(self, name):
        self.system.current_stage = name
        self.conversation.stage_key = name
        self.conversation.status = "open"
        await self.session.commit()

    async def test_upload_requires_executable_case_coverage_before_saving(self):
        endpoint = f"/systems/{self.system.id}/synthetic-data/import"
        data = dataset().model_copy(update={"scenario_coverage": []})
        files = {"file": ("rows.json", data.model_dump_json(), "application/json")}
        params = {"conversation_id": str(self.conversation.id)}
        preview = await self.client.post(endpoint, data=params, files=files)
        self.assertEqual(preview.status_code, 200, preview.text)
        report = preview.json()["validation"]
        self.assertFalse(report["ok"])
        self.assertIn("scenario_coverage", str(report["errors"]))
        rejected = await self.client.post(
            endpoint, data={**params, "save": "true"}, files=files
        )
        self.assertEqual(rejected.status_code, 409, rejected.text)
        self.assertFalse(self.provider.requests)

    async def test_upload_preview_uses_the_conversations_approved_schema(self):
        # V1 has the approved ER model from setup. V2 has no schema yet.
        conversation_id = str(self.conversation.id)
        endpoint = f"/systems/{self.system.id}/synthetic-data/import"
        working = SystemVersion(
            system_id=self.system.id,
            version_no=2,
            status="draft",
            created_by_id=self.principal.user_id,
        )
        self.session.add(working)
        await self.session.flush()
        self.system.working_version_id = working.id
        await self.session.commit()
        files = {"file": ("rows.json", dataset().model_dump_json(), "application/json")}
        preview = await self.client.post(
            endpoint, data={"conversation_id": conversation_id}, files=files
        )
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertTrue(preview.json()["validation"]["ok"])
        historical_save = await self.client.post(
            endpoint,
            data={"conversation_id": conversation_id, "save": "true"},
            files=files,
        )
        self.assertEqual(historical_save.status_code, 409, historical_save.text)
        self.assertIsNone(
            await self.session.scalar(
                select(Artifact.id).where(
                    Artifact.system_id == self.system.id,
                    Artifact.kind == "synthetic_dataset",
                )
            )
        )

    async def test_usage_reports_all_versions_and_distinguishes_unknown_cache_from_zero(
        self,
    ):
        endpoint = f"/systems/{self.system.id}/model-usage"
        empty = (await self.client.get(endpoint)).json()
        self.assertEqual(empty["totals"]["requests"], 0)
        self.assertIsNone(empty["totals"]["cached_input_tokens"])
        next_version = SystemVersion(
            system_id=self.system.id,
            version_no=2,
            status="draft",
            created_by_id=self.principal.user_id,
        )
        self.session.add(next_version)
        await self.session.flush()
        for version, stage, counts in (
            (
                self.system.working_version_id,
                "build",
                {"input_tokens": 100, "output_tokens": 10},
            ),
            (
                next_version.id,
                "build",
                {"input_tokens": 20, "cached_input_tokens": 0, "output_tokens": 5},
            ),
            (
                next_version.id,
                "requirements",
                {"input_tokens": 50, "cached_input_tokens": 30, "output_tokens": 4},
            ),
        ):
            identity = uuid4()
            self.session.add(
                Execution(
                    id=identity,
                    system_id=self.system.id,
                    system_version_id=version,
                    run_type="workflow_observation",
                    status="succeeded",
                    result_summary=json.dumps(
                        {
                            "id": str(identity),
                            "kind": "model_request",
                            "stage": stage,
                            "status": "completed",
                            **counts,
                        }
                    ),
                )
            )
        await self.session.flush()
        result = await self.client.get(endpoint)
        self.assertEqual(result.status_code, 200, result.text)
        report = result.json()
        total = report["totals"]
        self.assertEqual(
            (
                total["input_tokens"],
                total["output_tokens"],
                total["cached_input_tokens"],
            ),
            (170, 19, 30),
        )
        self.assertEqual(
            (total["requests"], total["cached_input_tokens_reports"]), (3, 2)
        )
        build = report["stages"]["Build"]
        self.assertEqual(build["input_tokens"], 120)
        self.assertEqual(build["steps"]["build"]["cached_input_tokens"], 0)
        self.assertEqual(
            (await self.client.get(f"/systems/{uuid4()}/model-usage")).status_code, 404
        )

    async def test_approved_requirements_accept_idempotent_follow_up_changes(self):
        artifact = self.input_artifacts[0]
        endpoint = f"/systems/{self.system.id}/artifacts/{artifact.id}/change-requests"
        payload = {
            "id": str(uuid4()),
            "comment": "Clarify the consent evidence in the next revision.",
            "target_id": "REQ-001",
        }
        original_stage = self.system.current_stage
        submitted = await self.client.post(endpoint, json=payload)
        retry = await self.client.post(endpoint, json=payload)
        self.assertEqual(submitted.status_code, 201, submitted.text)
        self.assertEqual(retry.json(), submitted.json())
        self.assertEqual(
            submitted.json()["revision_scope"],
            {"target_id": "REQ-001", "artifact_id": str(artifact.id)},
        )
        self.assertTrue(submitted.json()["comment"].startswith("REQ-001 · "))
        conflict = await self.client.post(
            endpoint, json={**payload, "target_id": "REQ-002"}
        )
        self.assertEqual(conflict.status_code, 409)
        saved = await self.client.get(endpoint)
        self.assertEqual(saved.json(), [submitted.json()])
        self.assertEqual(self.system.current_stage, original_stage)
        approvals = await self.session.scalars(
            select(Approval.status).where(Approval.subject_id == artifact.id)
        )
        self.assertEqual(set(approvals), {"approved"})
        wrong_project = await self.client.get(
            f"/systems/{uuid4()}/artifacts/{artifact.id}/change-requests"
        )
        self.assertEqual(wrong_project.status_code, 404)

    async def test_architecture_with_unresolved_authority_cannot_advance_to_tests(self):
        await self.stage(LifecycleStage.SOLUTION_DESIGN)
        candidate = azure_architecture()
        candidate.unresolved_inputs = ["May managers assign tasks outside their team?"]
        self.provider = LifecycleProvider([_agent_result(candidate, "q")])
        response = await self._stream({"action": "start_architecture"})
        first = self._event_data(response, "architecture_completed")[
            "architecture_artifact_id"
        ]
        command = DecideArchitectureAction(
            action="decide_architecture",
            conversation_id=self.conversation.id,
            artifact_id=UUID(first),
            decision="approve",
        )
        with self.assertRaisesRegex(
            ConflictError, "Resolve the open architecture questions"
        ):
            await AgentRunService.submit(
                self.session, self.principal, self.system.id, command, uuid4()
            )
        self.assertIsNone(
            await self.session.scalar(
                select(AgentRun.id).where(
                    AgentRun.conversation_id == self.conversation.id
                )
            )
        )
        decision = await self._stream(
            {
                "action": "decide_architecture",
                "artifact_id": first,
                "decision": "approve",
            }
        )
        self.assertNotIn("architecture_approved", decision.text)
        self.assertIn("Resolve the open architecture questions", decision.text)

    async def test_architecture_question_hold_is_bound_to_current_revision(self):
        await self.stage(LifecycleStage.SOLUTION_DESIGN)
        candidate = azure_architecture()
        questions = [
            "Who owns the deployment?",
            "Is the endpoint ready for connected tests?",
        ]
        answers = [
            "The platform team owns deployment.",
            "Use offline fixtures. Verify endpoint access before connected tests.",
        ]
        candidate.unresolved_inputs = questions
        self.provider = LifecycleProvider([_agent_result(candidate, "q")])
        response = await self._stream({"action": "start_architecture"})
        first = self._event_data(response, "architecture_completed")[
            "architecture_artifact_id"
        ]
        rejected = AgentRun(
            system_id=self.system.id,
            system_version_id=self.system.working_version_id,
            created_by_id=self.principal.user_id,
            action="decide_architecture",
            request_payload={"decision": "approve", "artifact_id": first},
            request_hash="1" * 64,
            correlation_id=uuid4(),
            status="failed",
            current_message=PENDING_ARCHITECTURE_DECISIONS,
        )
        self.session.add(rejected)
        await self.session.flush()
        summary = await load_lifecycle_summary(
            self.session,
            self.system.id,
            self.system.working_version_id,
            "solution_design",
        )
        artifact = summary["artifacts"]["architecture_design"]
        self.assertTrue(artifact["requires_architecture_answers"])
        failed = next(run for run in summary["runs"] if run["id"] == rejected.id)
        self.assertEqual(failed["requires_architecture_answers_for"], first)
        self.assertNotIn("requires_er_answers", artifact)
        chat = Conversation(
            system_id=self.system.id,
            system_version_id=self.system.working_version_id,
            created_by_id=self.principal.user_id,
            stage_key=LifecycleStage.SOLUTION_DESIGN,
            view_key="project-conversation:architecture_design",
            status="open",
        )
        self.session.add(chat)
        await self.session.flush()
        for index, (question, answer) in enumerate(
            zip(questions, answers, strict=True), 1
        ):
            self.session.add(
                Message(
                    conversation_id=chat.id,
                    sender_id=self.principal.user_id,
                    sender_type=MessageSenderType.USER,
                    message_kind=MessageKind.COMMENT,
                    sequence_no=index,
                    body=answer,
                    review_answer_body=(
                        f"Question {index} · Architecture version 1\n"
                        f"{question}\n\nResponse:\n{answer}"
                    ),
                )
            )
        await self.session.commit()
        revision = ArchitectureRevision(
            decisions=[*candidate.decisions, *answers], unresolved_inputs=[]
        )
        self.provider = LifecycleProvider([_agent_result(revision, "r")])
        with patch.object(
            self.provider, "generate", wraps=self.provider.generate
        ) as generate:
            result = await self._stream(
                {
                    "action": "decide_architecture",
                    "artifact_id": first,
                    "decision": "request_changes",
                    "revise_after_request": True,
                    "comment": (
                        "Apply the saved Architecture answers and submit the revised "
                        "design for independent review."
                    ),
                }
            )
        self.assertIn("architecture_completed", result.text, result.text)
        second = self._event_data(result, "architecture_completed")[
            "architecture_artifact_id"
        ]
        self.assertNotEqual(first, second)
        requests = [call.args[0] for call in generate.await_args_list]
        self.assertEqual(
            sum(r.response_schema is ArchitectureRevision for r in requests), 1
        )
        owner_checks = [
            r
            for r in requests
            if r.response_schema is ArtifactQualityReview
            and all(
                f"ARCH-QUESTION-{n:03d}"
                in r.system_instruction + "\n".join(m.text for m in r.messages)
                for n in (1, 2)
            )
        ]
        self.assertEqual(len(owner_checks), 1)
        for answer in answers:
            self.assertTrue(any(answer in m.text for m in owner_checks[0].messages))
        saved = await self.client.get(
            f"/systems/{self.system.id}/architectures/{second}"
        )
        self.assertEqual(saved.json()["unresolved_inputs"], [])
        self.assertIn(answers[1], saved.json()["decisions"])
        refreshed = await load_lifecycle_summary(
            self.session,
            self.system.id,
            self.system.working_version_id,
            "solution_design",
        )
        self.assertNotIn(
            "requires_architecture_answers",
            refreshed["artifacts"]["architecture_design"],
        )

    async def test_selected_architecture_edit_reuses_unchanged_view_after_publication(
        self,
    ):
        await self.stage(LifecycleStage.SOLUTION_DESIGN)
        draft = large_design()
        self.provider = LifecycleProvider([_agent_result(draft, "original")])
        response = await self._stream({"action": "start_architecture"})
        first = self._event_data(response, "architecture_completed")[
            "architecture_artifact_id"
        ]
        nodes = draft.views[0].nodes
        node = nodes[-1].model_copy(
            update={"responsibility": "Hold API secret references."}
        )
        revision = ArchitectureRevision(
            patches=[{"kind": "infrastructure", "nodes": [node]}]
        )
        self.provider = LifecycleProvider([_agent_result(revision, "revision")])
        with patch.object(
            self.provider, "generate", wraps=self.provider.generate
        ) as generate:
            response = await self._stream(
                {
                    "action": "decide_architecture",
                    "artifact_id": first,
                    "decision": "request_changes",
                    "target_id": "infrastructure",
                    "comment": "Clarify what the vault stores for the application API.",
                    "revise_after_request": True,
                }
            )
        second = self._event_data(response, "architecture_completed")[
            "architecture_artifact_id"
        ]
        self.assertNotEqual(first, second)
        saved = await self.client.get(
            f"/systems/{self.system.id}/architectures/{second}"
        )
        self.assertEqual(saved.status_code, 200)
        self.assertIn(node.responsibility, saved.text)
        calls = [call.args[0] for call in generate.await_args_list]
        claims = {
            key
            for request in calls
            for message in request.messages
            if "Coverage subjects: " in message.text
            for key in json.loads(message.text.split("Coverage subjects: ", 1)[1])
            if key.startswith("ARCH-")
        }
        self.assertIn(f"ARCH-INFRASTRUCTURE-NODE-{len(nodes):03d}", claims)
        self.assertTrue(all(key.startswith("ARCH-INFRASTRUCTURE-") for key in claims))
        self.assertTrue(
            any(
                request.response_schema is ArtifactQualityReview
                and "views" in json.loads(request.sources[-1].content)
                for request in calls
            )
        )

    async def test_architecture_revisions_are_immutable_and_approvals_advance_to_cases(
        self,
    ):
        await self.stage(LifecycleStage.SOLUTION_DESIGN)
        candidate = azure_architecture()
        context = next(a for a in self.input_artifacts if a.kind == "context_package")
        unrelated = next(
            a for a in self.input_artifacts if a.kind == "test_case_baseline"
        )
        approved_quote = "Only contact leads with confirmed consent."
        invalid_draft = candidate.model_copy(deep=True)
        invalid_draft.views[0].edges[0].evidence = [
            ArchitectureEvidence(reference_id=str(unrelated.id), quote=approved_quote)
        ]
        candidate.views[0].edges[0].evidence = [
            ArchitectureEvidence(reference_id=str(context.id), quote=approved_quote)
        ]
        edge = candidate.views[0].edges[0]
        correction = ArchitectureEvidenceRevision(
            edits=[
                dict(
                    location="infrastructure.edges[0]",
                    status=edge.status,
                    evidence=edge.evidence,
                )
            ]
        )
        self.provider = LifecycleProvider(
            [_agent_result(invalid_draft, "x"), _agent_result(correction, "a")]
        )
        response = await self._stream({"action": "start_architecture"})
        self.assertNotIn(
            "workflow_failed",
            [name for name, _ in parse_sse(response.text)],
            response.text,
        )
        self.assertIn(
            f"cites unapproved evidence '{unrelated.id}'",
            self.provider.requests[1].messages[-1].text,
        )
        first = self._event_data(response, "architecture_completed")[
            "architecture_artifact_id"
        ]
        changed = await self._stream(
            {
                "action": "decide_architecture",
                "artifact_id": first,
                "decision": "request_changes",
                "comment": "Clarify the owner isolation boundary.",
            }
        )
        self.assertIn("architecture_revision_requested", changed.text)
        revised = azure_architecture()
        revised.decisions = ["Owner identity is checked on every CRUD request."]
        revised.views[1].nodes = []
        revised.views[1].not_applicable = ArchitectureOmission(
            reason="Authentication and record management do not require AI.",
            evidence=[ArchitectureEvidence(reference_id="REQ-001")],
        )
        revision = ArchitectureRevision(
            views=[revised.views[1]], decisions=revised.decisions
        )
        self.provider = LifecycleProvider([_agent_result(revision, "b")])
        response = await self._stream({"action": "revise_architecture"})
        self.assertIs(self.provider.requests[0].response_schema, ArchitectureRevision)
        self.assertFalse(
            any(
                s.category == "prior_architecture_design"
                for s in self.provider.requests[0].sources
            )
        )
        second = self._event_data(response, "architecture_completed")[
            "architecture_artifact_id"
        ]
        self.assertNotEqual(first, second)
        saved = await self.client.get(
            f"/systems/{self.system.id}/architectures/{second}"
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["views"][1]["nodes"], [])
        self.assertEqual(
            saved.json()["views"][1]["not_applicable"]["reason"],
            revised.views[1].not_applicable.reason,
        )
        # Even when requested explicitly, only the latest architecture may
        # receive the current project's runtime profile.
        with patch(
            "core.v1.api.agents.delivery_stage_api.include_runtime_profile",
            side_effect=lambda review, profiles: review,
        ) as configured:
            for artifact_id in (first, second):
                result = await self.client.get(
                    f"/systems/{self.system.id}/architectures/{artifact_id}",
                    params={"include_configured_stack": "true"},
                )
                self.assertEqual(result.status_code, 200, result.text)
        configured.assert_called_once()
        self.assertEqual(configured.call_args.args[0].views[1].nodes, [])
        self.assertFalse(
            any(key.endswith(".feedback.json") for key in self.storage.values)
        )
        # The live database session disables autoflush during queue admission.
        with self.session.no_autoflush:
            response = await self._stream(
                {
                    "action": "decide_architecture",
                    "artifact_id": second,
                    "decision": "approve",
                }
            )
        self.assertEqual(response.status_code, 200, response.text)
        lifecycle = (
            await self.client.get(f"/systems/{self.system.id}/lifecycle")
        ).json()
        followups = [
            run for run in lifecycle["runs"] if run["action"] == "start_test_cases"
        ]
        self.assertEqual(len(followups), 1)
        self.assertEqual(followups[0]["status"], "queued")
        self.assertEqual(lifecycle["current_stage"], "test_cases")
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.TEST_CASES)
        rows = (
            await self.client.get(f"/systems/{self.system.id}/architectures")
        ).json()
        self.assertEqual(len(rows), 2)
        report = (
            await self.client.get(f"/systems/{self.system.id}/workflow-metrics")
        ).json()
        self.assertTrue(report["observations"])
        self.assertEqual(
            sum(s["request_changes"] for s in report["stages"].values()), 1
        )
        self.assertTrue(all(r["accuracy"] is None for r in report["observations"]))
        endpoint = f"/systems/{self.system.id}/workflow-metrics"
        first = (await self.client.get(endpoint, params={"limit": 1})).json()
        later = (
            await self.client.get(endpoint, params={"limit": 1, "offset": 1})
        ).json()
        self.assertEqual(first["pagination"]["next_offset"], 1)
        self.assertEqual(first["stages"], later["stages"])
        self.assertEqual(len(first["observations"]), 1)
        self.assertNotEqual(first["observations"], later["observations"])

        architecture_id = second
        comment = "Use the provisioned offline password hashing library."
        reopened = await self.client.post(
            f"/systems/{self.system.id}/architectures/{architecture_id}/reopen",
            json={"comment": comment},
        )
        self.assertEqual(reopened.status_code, 200, reopened.text)
        correction = reopened.json()
        self.assertTrue(correction["fresh_approvals_required"])
        self.assertEqual(correction["current_stage"], LifecycleStage.SOLUTION_DESIGN)
        reopened_patch = ArchitectureRevision(decisions=[*revised.decisions, comment])
        self.provider = LifecycleProvider([_agent_result(reopened_patch, "c")])
        response = await self._stream(
            {
                "action": "start_architecture",
                "conversation_id": correction["conversation_id"],
            }
        )
        self.assertEqual(response.status_code, 200, response.text)
        replacement = self._event_data(response, "architecture_completed")
        self.assertNotEqual(replacement["architecture_artifact_id"], architecture_id)
        self.assertEqual(len(replacement["approval_ids"]), 2)
        self.assertTrue(
            any(
                comment in message.text
                for req in self.provider.requests
                for message in req.messages
            )
        )

    async def test_architecture_repairs_a_local_only_map_before_review(self):
        await self.stage(LifecycleStage.SOLUTION_DESIGN)
        local_only = architecture()
        local_only.technology_stack = [
            ArchitectureStackItem(
                layer="deployment",
                name="SQLite",
                purpose="Local data",
                component_ids=["db"],
            )
        ]
        azure = azure_architecture()
        revision = ArchitectureRevision(
            views=[azure.views[0]], technology_stack=azure.technology_stack
        )
        self.provider = LifecycleProvider(
            [_agent_result(local_only, "a"), _agent_result(revision, "b")]
        )
        generate = self.provider.generate
        reviewed_profiles = []

        async def observe_profile(request):
            if request.response_schema is ArtifactQualityReview:
                candidate = json.loads(request.sources[-1].content)
                reviewed_profiles.append(candidate.get("build_profile_id"))
            return await generate(request)

        with patch.object(self.provider, "generate", side_effect=observe_profile):
            response = await self._stream({"action": "start_architecture"})
        event = self._event_data(response, "architecture_completed")
        artifact_id = event["architecture_artifact_id"]
        self.assertEqual(len(self.provider.requests), 2)
        self.assertIs(self.provider.requests[1].response_schema, ArchitectureRevision)
        self.assertIn(
            "Azure Kubernetes Service (AKS)",
            self.provider.requests[1].messages[-1].text,
        )
        saved = await self.client.get(
            f"/systems/{self.system.id}/architectures/{artifact_id}"
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(reviewed_profiles, [saved.json()["build_profile_id"]])
        nodes = {node["label"]: node for node in saved.json()["views"][0]["nodes"]}
        self.assertEqual(nodes["Azure Kubernetes Service (AKS)"]["status"], "proposed")
        self.assertIn("Azure Monitor", nodes)
        self.assertIn("Azure Key Vault", nodes)

    async def test_architecture_retries_unusable_review_without_regenerating(self):
        await self.stage(LifecycleStage.SOLUTION_DESIGN)
        self.provider = LifecycleProvider([_agent_result(azure_architecture(), "a")])
        generate = self.provider.generate
        incomplete = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Unbound verdict",
                    candidate_location="views",
                    status="covered",
                    explanation="Not a verdict on any assigned component.",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        review_attempt = 0

        async def respond(request):
            nonlocal review_attempt
            if request.response_schema is ReviewCoveragePatch:
                return _agent_result(
                    ReviewCoveragePatch(corrections=[], missing_coverage=[]), "p"
                )
            if request.response_schema is not ArtifactQualityReview:
                return await generate(request)
            review_attempt += 1
            if review_attempt == 1:
                raise ProviderUnavailableError("provider_invalid_response")
            return _agent_result(incomplete, "b")

        with patch.object(self.provider, "generate", side_effect=respond) as called:
            response = await self._stream({"action": "start_architecture"})

        draft, *reviews = [call.args[0] for call in called.call_args_list]
        self.assertIs(draft.response_schema, ArchitectureDesign)
        review = reviews[0]
        self.assertEqual(
            review.thinking_level, gemini_config.GEMINI_FLOW_ARCHITECTURE_THINKING_LEVEL
        )
        self.assertEqual(review.sources[:-1], draft.sources)
        self.assertEqual(review.sources[-1].category, "candidate_for_review")
        candidate = ArchitectureDesign.model_validate_json(review.sources[-1].content)
        self.assertEqual({v.kind for v in candidate.views}, {"infrastructure", "ai"})
        self.assertTrue(any("Coverage subjects: " in m.text for m in review.messages))
        self.assertTrue(
            any("Required coverage IDs: " in m.text for m in review.messages)
        )
        self.assertEqual(
            [request.response_schema for request in reviews],
            [ArtifactQualityReview, ArtifactQualityReview, ReviewCoveragePatch],
        )
        for request in (draft, *reviews[:2]):
            for preference in (
                "Azure Key Vault",
                "METIQ adapter → model endpoint",
                "LangSmith is the only proposed addition",
                "each infrastructure workload that runs it",
                "record the actual llm",
                "LangSmith for AI tracing and evaluation",
                "only for the delivered application's runtime model use",
            ):
                text = (
                    request.system_instruction
                    if request is draft
                    else "\n".join(m.text for m in request.messages)
                )
                self.assertIn(preference.casefold(), text.casefold())
        self.assertEqual(len({review.sources[-1].content for review in reviews}), 1)
        self.assertFalse(
            any(
                draft.system_instruction in message.text
                or "Create the complete deliverable" in message.text
                for review in reviews
                for message in review.messages
            )
        )
        self.assertEqual(parse_sse(response.text)[-1][0], "workflow_failed")
        self.assertIsNone(
            await self.session.scalar(
                select(Artifact.id).where(
                    Artifact.system_id == self.system.id,
                    Artifact.kind == "architecture_design",
                )
            )
        )

    async def test_review_answers_read_saved_responses_from_chat_and_changes(self):
        artifact = self.input_artifacts[0]
        answer = (
            "Question 1 · Business requirements version 1\nWhat is the limit?"
            "\n\nResponse:\nThree days."
        )
        change = (
            "Question 2 · Requirements version 1\nWho approves it?"
            "\n\nResponse:\nA manager."
        )
        for sequence, sender, body in (
            (2, MessageSenderType.USER, answer),
            (3, MessageSenderType.USER, "An unrelated question"),
            (4, MessageSenderType.AGENT, answer + " This is not a user response."),
        ):
            self.session.add(
                Message(
                    conversation_id=self.conversation.id,
                    sender_id=self.principal.user_id
                    if sender == MessageSenderType.USER
                    else None,
                    sender_type=sender,
                    message_kind=MessageKind.COMMENT
                    if sender == MessageSenderType.USER
                    else MessageKind.AGENT_RESPONSE,
                    sequence_no=sequence,
                    body=body,
                )
            )
        self.session.add(
            ArtifactChangeRequest(
                id=uuid4(),
                artifact_id=artifact.id,
                requested_by_id=self.principal.user_id,
                comment=change,
            )
        )
        await self.session.commit()
        response = await self.client.get(
            f"/systems/{self.system.id}/artifacts/{artifact.id}/review-answers"
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertCountEqual(
            [item["body"] for item in response.json()], [answer, change]
        )
        linked = next(item for item in response.json() if item["body"] == answer)
        self.assertEqual(linked["conversation_id"], str(self.conversation.id))
        missing = await self.client.get(
            f"/systems/{self.system.id}/artifacts/{uuid4()}/review-answers"
        )
        self.assertEqual(missing.status_code, 404)

    async def test_parallel_draft_waits_for_prototype_approval_and_reuses_review(self):
        from core.v1.services.delivery_stages.service import draft_dataset
        from core.v1.services.prototype.drafting import draft_prototype

        await self.artifact("architecture_design", architecture())
        self.conversation = Conversation(
            system_id=self.system.id,
            system_version_id=self.system.working_version_id,
            created_by_id=self.principal.user_id,
            stage_key=LifecycleStage.INTERACTIVE_PROTOTYPE,
            view_key="prototype",
            status="open",
        )
        self.session.add(self.conversation)
        await self.stage(LifecycleStage.INTERACTIVE_PROTOTYPE)
        self.provider = LifecycleProvider(
            [
                _agent_result(dataset(), "d"),
                _agent_result(prototype_plan(), "a"),
                _agent_result(application_output(), "b"),
            ]
        )
        started, prepared = asyncio.Event(), asyncio.Event()

        async def data(*args):
            await started.wait()
            result = await draft_dataset(*args)
            prepared.set()
            return result

        async def prototype(*args, **kwargs):
            started.set()
            await asyncio.wait_for(prepared.wait(), 3)
            return await draft_prototype(*args, **kwargs)

        with (
            patch("core.v1.services.delivery_stages.service.draft_dataset", data),
            patch("core.v1.services.prototype.generation.draft_prototype", prototype),
        ):
            response = await self._stream({"action": "start_prototype"})
        self.assertTrue(prepared.is_set(), response.text[-1000:])
        prototype_id = self._event_data(response, "prototype_completed")[
            "prototype_artifact_id"
        ]
        self.assertIn("prepare_synthetic_data", response.text)
        dataset_ids = select(Artifact.id).where(
            Artifact.system_id == self.system.id, Artifact.kind == "synthetic_dataset"
        )
        self.assertIsNone(await self.session.scalar(dataset_ids))
        self.assertIsNone(
            await self.session.scalar(
                select(Approval.id).where(
                    Approval.system_id == self.system.id,
                    Approval.gate_key == "synthetic_data",
                )
            )
        )
        self.assertEqual(
            self.system.current_stage, LifecycleStage.INTERACTIVE_PROTOTYPE
        )
        await self._stream(
            {
                "action": "decide_prototype",
                "artifact_id": prototype_id,
                "decision": "approve",
            }
        )
        self.provider = LifecycleProvider([])
        worker, progress = isolated_stage_worker(self)
        with patch.object(
            self.provider, "generate", wraps=self.provider.generate
        ) as generate:
            await worker.run_once()
        self.assertIn("synthetic_data_completed", progress)
        generate.assert_not_awaited()
        self.assertEqual(len((await self.session.scalars(dataset_ids)).all()), 1)
        self.assertIsNotNone(
            await self.session.scalar(
                select(ApprovalInput.id)
                .join(Approval, Approval.id == ApprovalInput.approval_id)
                .where(
                    Approval.subject_id.in_(dataset_ids),
                    Approval.status == "pending",
                    ApprovalInput.artifact_id == UUID(prototype_id),
                )
            )
        )
        self.assertIsNone(
            await self.session.scalar(
                select(AgentRun.id).where(
                    AgentRun.system_id == self.system.id,
                    AgentRun.action == "start_planning",
                )
            )
        )
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.SYNTHETIC_DATA)

    async def prepare_synthetic_stage(self):
        await self.artifact("architecture_design", architecture())
        await self.artifact(
            "html_prototype",
            PrototypeBundle(
                prompt_version="fixture",
                inputs=[],
                plan=prototype_plan(),
                application=application_output(),
                screens=[],
            ),
        )
        await self.stage(LifecycleStage.SYNTHETIC_DATA)

    async def test_reopen_latest_dataset_only_before_planning_approval(self):
        await self.prepare_synthetic_stage()
        fixture = await self.artifact("synthetic_dataset", dataset())
        await self.stage(LifecycleStage.PLANNING)
        system_id, artifact_id = self.system.id, fixture.id

        async def reopen(key):
            return await reopen_artifact_for_qa(
                self.session,
                self.principal,
                system_id,
                key,
                "Repair the inconsistent recovery checkpoint.",
                uuid4(),
                artifact_kind="synthetic_dataset",
            )

        with self.assertRaisesRegex(ConflictError, "newest approved"):
            await reopen(uuid4())
        with (
            patch(
                "core.v1.services.lifecycle.reopening.approved_input",
                return_value=(Artifact(id=uuid4()), None),
            ),
            self.assertRaisesRegex(ConflictError, "no matching approved content"),
        ):
            await reopen(artifact_id)

        # A direct planning stream has an Execution but no queued AgentRun.
        planning = Execution(
            system_id=system_id,
            system_version_id=self.system.working_version_id,
            run_type="implementation_plan",
            status="running",
        )
        self.session.add(planning)
        await self.session.flush()
        with self.assertRaisesRegex(ConflictError, "active planning run"):
            await reopen(artifact_id)

        planning.status = "succeeded"
        planning.state_version += 1

        # The shared artifact fixture normally inserts approved decisions.
        # Set the immutable planning gate and pending state before insertion.
        approvals = []
        approval_model = Approval

        def pending_plan(**fields):
            fields.update(
                gate_key="implementation_planning",
                status="pending",
                approver_id=None,
                decided_at=None,
            )
            approval = approval_model(**fields)
            approvals.append(approval)
            return approval

        with patch(f"{__name__}.Approval", pending_plan):
            await self.artifact("implementation_plan", "Plan for the dataset.")
        with self.assertRaisesRegex(ConflictError, "current plan"):
            await reopen(artifact_id)
        for approval in approvals:
            approval.status = "approved"
            approval.approver_id = self.principal.user_id
            approval.decided_at = datetime.now(UTC)
        with self.assertRaisesRegex(ConflictError, "current plan"):
            await reopen(artifact_id)
        for approval in approvals:
            approval.invalidated_at = datetime.now(UTC)
        opened = await reopen(artifact_id)
        self.assertTrue(opened["fresh_approvals_required"])
        self.assertEqual(opened["source_artifact_id"], str(artifact_id))
        self.assertEqual(opened["current_stage"], LifecycleStage.SYNTHETIC_DATA)
        with self.assertRaisesRegex(ConflictError, "current stage"):
            await reopen(artifact_id)

    async def test_synthetic_data_records_deferred_cases_without_model_work(self):
        deployed = (
            "Post-deployment: Collect a complete month of availability telemetry."
        )
        await self.artifact(
            "test_case_baseline",
            "## TC-001\nUse fixture input.\n\n"
            "## TC-002\n\n- **Mandatory:** No\n- **Preconditions:**\n"
            f"- {deployed}\n- **Steps:**\n1. Calculate monthly availability.\n\n"
            "## TC-003\n\n- **Mandatory:** No\n- **Preconditions:**\n"
            "- Blocked until: Approve the operational load profile.\n"
            "- **Steps:**\n1. Exercise the load spike.\n",
        )
        await self.prepare_synthetic_stage()
        self.provider = LifecycleProvider([_agent_result(dataset(), "dataset")])

        with patch.object(
            self.provider, "generate", wraps=self.provider.generate
        ) as generate:
            response = await self._stream({"action": "start_synthetic_data"})
        artifact_id = self._event_data(response, "synthetic_data_completed")[
            "synthetic_data_artifact_id"
        ]
        sources = [
            source.content
            for request in (call.args[0] for call in generate.await_args_list)
            for source in request.sources
            if source.category == "test_case_baseline"
        ]
        self.assertTrue(sources)
        for source in sources:
            self.assertIn("TC-001", source)
            self.assertNotIn("TC-002", source)
            self.assertNotIn("TC-003", source)
        review_schemas = [
            json.loads(source.content)
            for request in (call.args[0] for call in generate.await_args_list)
            if request.response_schema is ArtifactQualityReview
            for source in request.sources
            if source.category == "fixture_storage_schema"
        ]
        self.assertEqual(len(review_schemas), 1)
        self.assertEqual(
            review_schemas[0]["columns"],
            {
                entity.entity_id: [field.name for field in entity.fields]
                for entity in er_model().entities
            },
        )
        result = await self.client.get(
            f"/systems/{self.system.id}/synthetic-data/{artifact_id}"
        )
        self.assertEqual(result.status_code, 200, result.text)
        coverage = {
            item["test_id"]: item for item in result.json()["scenario_coverage"]
        }
        self.assertEqual(coverage["TC-002"]["reason"], deployed)
        self.assertEqual(
            coverage["TC-003"]["reason"], "Approve the operational load profile."
        )
        for test_id in ("TC-002", "TC-003"):
            self.assertEqual(coverage[test_id]["disposition"], "blocked")
            self.assertEqual(coverage[test_id]["rows"], [])
            self.assertIsNone(coverage[test_id]["execution_input"])

    async def test_repeated_retry_replays_synthetic_approval_without_generation(self):
        await self.artifact("test_case_baseline", "## TC-001\nUse fixture input.")
        await self.prepare_synthetic_stage()
        self.provider = LifecycleProvider([_agent_result(dataset(), "dataset")])
        response = await self._stream({"action": "start_synthetic_data"})
        completed = self._event_data(response, "synthetic_data_completed")
        with patch.object(
            self.provider, "generate", wraps=self.provider.generate
        ) as generate:
            for _ in range(2):
                retry = await self._stream(
                    {
                        "action": "retry_current_step",
                        "conversation_id": completed["conversation_id"],
                    }
                )
                self.assertEqual(retry.status_code, 200, retry.text)
                self.assertNotIn("workflow_failed", retry.text)
                waiting = self._event_data(retry, "waiting_for_synthetic_data_approval")
                self.assertEqual(waiting["stage"], "synthetic_data")
            generate.assert_not_called()
        artifacts = await self.session.scalars(
            select(Artifact.id).where(
                Artifact.system_id == self.system.id,
                Artifact.kind == "synthetic_dataset",
            )
        )
        self.assertEqual(
            [str(key) for key in artifacts], [completed["synthetic_data_artifact_id"]]
        )

    async def test_synthetic_data_repairs_cross_case_counts_in_one_run(self):
        cases = [
            ("TC-001", "Owner 2 has two catalog items.", 2, 2, 1),
            ("TC-002", "Owner 3 has one catalog item.", 3, 1, 3),
        ]
        await self.artifact(
            "test_case_baseline",
            "\n".join(f"## {test_id}\n{rule}" for test_id, rule, *_ in cases),
        )
        await self.prepare_synthetic_stage()
        corrected = dataset()
        items = corrected.tables[1]
        items.rows = [[51, 2, "Valve"], [52, 2, "Seal"], [53, 3, "Relay"]]
        items.record_count_rationale = "Two items for owner 2 and one for owner 3."
        corrected.scenario_coverage = [
            CaseFixture.model_validate(
                {
                    "test_id": test_id,
                    "rows": [{"entity_id": items.entity_id, "row": first_row}],
                    "count_checks": [
                        {
                            "entity_id": items.entity_id,
                            "evidence_quote": rule,
                            "filters": [
                                {"column": "owner_id", "operator": "eq", "value": owner}
                            ],
                            "expected": expected,
                        }
                    ],
                }
            )
            for test_id, rule, owner, expected, first_row in cases
        ]
        incorrect = corrected.model_copy(deep=True)
        incorrect.tables[1].rows[1][1] = 3
        self.provider = LifecycleProvider(
            [_agent_result(incorrect, "a"), _agent_result(corrected, "b")]
        )
        with patch.object(
            self.provider, "generate", wraps=self.provider.generate
        ) as generate:
            response = await self._stream({"action": "start_synthetic_data"})
        self.assertNotIn("workflow_failed", response.text, response.text)
        draft, repair, review = (call.args[0] for call in generate.call_args_list)
        self.assertIs(draft.response_schema, SyntheticDataset)
        self.assertIs(repair.response_schema, SyntheticDatasetRevision)
        self.assertIn("expected 2, found 1", repair.messages[-1].text)
        self.assertIn("expected 1, found 2", repair.messages[-1].text)
        self.assertIs(review.response_schema, ArtifactQualityReview)
        identity = self._event_data(response, "synthetic_data_completed")[
            "synthetic_data_artifact_id"
        ]
        saved = await self.client.get(
            f"/systems/{self.system.id}/synthetic-data/{identity}"
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["tables"][1]["rows"], items.rows)
        saved_ids = await self.session.scalars(
            select(Artifact.id).where(
                Artifact.system_id == self.system.id,
                Artifact.kind == "synthetic_dataset",
            )
        )
        self.assertEqual([str(key) for key in saved_ids], [identity])

    async def test_synthetic_data_restores_explicit_action_inputs_without_model_repair(
        self,
    ):
        step = (
            "Fill customer reference with 'CUST-1001', policy reference with "
            "'POL-2001', and description with 'Update residential address'."
        )
        await self.artifact(
            "test_case_baseline",
            f"## TC-001\n- **Steps:**\n1. {step}\n2. Submit the form.\n"
            "- **Expected result:** A new case exists after submission.\n",
        )
        await self.prepare_synthetic_stage()
        draft = dataset()
        draft.scenario_coverage = [CaseFixture(test_id="TC-001", rows=[])]
        self.provider = LifecycleProvider([_agent_result(draft, "dataset")])

        with patch.object(
            self.provider, "generate", wraps=self.provider.generate
        ) as generate:
            response = await self._stream({"action": "start_synthetic_data"})

        event = self._event_data(response, "synthetic_data_completed")
        schemas = [call.args[0].response_schema for call in generate.await_args_list]
        self.assertEqual(schemas, [SyntheticDataset, ArtifactQualityReview])
        saved = await self.client.get(
            f"/systems/{self.system.id}/synthetic-data/{event['synthetic_data_artifact_id']}"
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["scenario_coverage"][0]["execution_input"], step)

    async def test_synthetic_data_review_receives_cross_record_evidence(self):
        await self.artifact(
            "test_case_baseline", "## TC-001\nUse a product and its owner."
        )
        await self.prepare_synthetic_stage()
        draft = dataset()
        draft.scenario_coverage = [
            CaseFixture.model_validate(
                {
                    "test_id": "TC-001",
                    "rows": [
                        {"entity_id": "ENT-001", "row": 1},
                        {"entity_id": "ENT-002", "row": 1},
                    ],
                }
            )
        ]
        repaired = draft.model_copy(deep=True)
        repaired.scenario_coverage[0].rows[0].row = 2
        self.provider = LifecycleProvider(
            [_agent_result(draft, "dataset"), _agent_result(repaired, "repair")]
        )
        generate = self.provider.generate
        reviewed = []

        async def respond(request):
            result = await generate(request)
            if request.response_schema is ArtifactQualityReview:
                reviewed.append(request)
                if len(reviewed) == 1:
                    verdict = result.output.coverage[0]
                    verdict.status = "conflict"
                    verdict.candidate_location = "/tables/1/rows/0/1"
                    verdict.explanation = "The selected product belongs to owner 2."
            return result

        with patch.object(self.provider, "generate", side_effect=respond):
            response = await self._stream({"action": "start_synthetic_data"})

        self._event_data(response, "synthetic_data_completed")
        self.assertEqual(len(reviewed), 2)
        warnings = next(
            s for s in reviewed[0].sources if s.category == "fixture_link_evidence"
        )
        self.assertIn("TC-001: selected ENT-002 row 1", warnings.content)
        self.assertTrue(
            all(s.category != "fixture_link_evidence" for s in reviewed[1].sources)
        )

    async def test_synthetic_data_recovers_missing_database_population_in_one_run(self):
        quote = (
            "A total of 50 products exist across all users in the application database."
        )
        await self.artifact(
            "test_case_baseline",
            f"## TC-001 · Visible products\n- **Preconditions:**\n- {quote}\n",
        )
        await self.prepare_synthetic_stage()
        corrected = dataset()
        corrected.scenario_coverage = [
            CaseFixture.model_validate(
                {
                    "test_id": "TC-001",
                    "rows": [{"entity_id": "ENT-002", "row": 1}],
                }
            )
        ]
        incorrect = corrected.model_copy(deep=True)
        incorrect.tables[1].rows = incorrect.tables[1].rows[:22]
        self.provider = LifecycleProvider(
            [_agent_result(incorrect, "a"), _agent_result(corrected, "b")]
        )
        with patch.object(
            self.provider, "generate", wraps=self.provider.generate
        ) as generate:
            response = await self._stream({"action": "start_synthetic_data"})
        self.assertNotIn("workflow_failed", response.text, response.text)
        draft, repair, review = (call.args[0] for call in generate.call_args_list)
        self.assertIn(quote, draft.messages[-1].text)
        self.assertIn(
            "expected 50, found 22 in the shared seed", repair.messages[-1].text
        )
        self.assertIs(review.response_schema, ArtifactQualityReview)
        artifact_id = self._event_data(response, "synthetic_data_completed")[
            "synthetic_data_artifact_id"
        ]
        saved = await self.client.get(
            f"/systems/{self.system.id}/synthetic-data/{artifact_id}"
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(len(saved.json()["tables"][1]["rows"]), 50)

    async def test_synthetic_data_keeps_a_repair_for_first_semantic_rejection(self):
        quote = (
            "A total of 50 products exist across all users in the application database."
        )
        await self.artifact(
            "test_case_baseline",
            f"## TC-001 · Review products\n- **Preconditions:**\n- {quote}\n"
            "- One product is named Priority report.\n",
        )
        await self.prepare_synthetic_stage()
        draft = dataset()
        draft.scenario_coverage = [
            CaseFixture.model_validate(
                {
                    "test_id": "TC-001",
                    "rows": [{"entity_id": "ENT-002", "row": 1}],
                }
            )
        ]
        bad_count = draft.model_copy(deep=True)
        bad_count.tables[1].rows = bad_count.tables[1].rows[:22]
        corrected = draft.model_copy(deep=True)
        corrected.tables[1].rows[0][2] = "Priority report"
        rejection = QualityReviewError(
            ArtifactQualityReview.model_validate(
                {
                    "coverage": [
                        {
                            "evidence": "One product is named Priority report.",
                            "candidate_location": "/tables/1/rows/0",
                            "status": "missing",
                            "explanation": "The named product is absent.",
                        }
                    ],
                    "findings": [
                        {
                            "item_key": "TC-001",
                            "location": "/tables/1/rows/0",
                            "issue": "The named product is absent.",
                            "evidence": "Priority report",
                            "correction": "Name the cited product Priority report.",
                            "severity": "material",
                            "confidence": "high",
                        }
                    ],
                    "decision_checks": [],
                }
            )
        )
        self.provider = LifecycleProvider(
            [
                _agent_result(bad_count, "a"),
                _agent_result(bad_count, "b"),
                _agent_result(draft, "c"),
                _agent_result(corrected, "d"),
            ]
        )
        with patch(
            "core.v1.services.prototype.draft_cache.review_artifact",
            side_effect=[rejection, _agent_result({}, "e")],
        ) as review:
            response = await self._stream({"action": "start_synthetic_data"})
        self.assertNotIn("workflow_failed", response.text, response.text)
        self.assertEqual(review.await_count, 2)
        self.assertEqual(len(self.provider.requests), 4)
        repair = self.provider.requests[-1].messages[-1].text
        self.assertIn("Name the cited product Priority report", repair)
        self.assertNotIn('"coverage"', repair)
        identity = self._event_data(response, "synthetic_data_completed")[
            "synthetic_data_artifact_id"
        ]
        saved = await self.client.get(
            f"/systems/{self.system.id}/synthetic-data/{identity}"
        )
        self.assertEqual(saved.json()["tables"][1]["rows"][0][2], "Priority report")

    async def test_rejected_dataset_gets_one_worker_recovery_from_its_reviewed_rows(
        self,
    ):
        await self.prepare_synthetic_stage()
        worker, progress = isolated_stage_worker(self)
        submitted = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            StartSyntheticDataAction(
                action="start_synthetic_data", conversation_id=self.conversation.id
            ),
            uuid4(),
        )
        run = await self.session.get(AgentRun, submitted.id)
        variant = dataset()
        self.provider = LifecycleProvider([])
        requested_drafts = []
        generate = self.provider.generate

        async def still_missing(request):
            if request.response_schema is ArtifactQualityReview:
                return _agent_result(
                    ArtifactQualityReview(
                        coverage=[
                            dict(
                                evidence="TC-001",
                                status="missing",
                                candidate_location="/tables/1/rows/0",
                                explanation="Expected product is absent.",
                            )
                        ],
                        decision_checks=[],
                        findings=[
                            dict(
                                item_key="TC-001",
                                location="/tables/1/rows/0",
                                evidence="Priority report",
                                issue="Missing named product.",
                                correction="Name the product Priority report.",
                                severity="material",
                                confidence="high",
                            )
                        ],
                    ),
                    "r",
                )
            requested_drafts.append(request)
            variant.tables[1].rows[0][2] = f"Proposed name {len(requested_drafts)}"
            self.provider.results.append(
                _agent_result(variant.model_copy(deep=True), "d")
            )
            return await generate(request)

        with patch.object(self.provider, "generate", side_effect=still_missing):
            await worker.run_once()
            await self.session.refresh(run)
            self.assertEqual(
                (run.status, run.current_step), ("queued", "stage_retry_scheduled")
            )
            self.assertTrue(run.request_payload["_recovery_checkpoint_id"])
            self.assertIsNone(run.lease_expires_at)
            first_drafts = len(requested_drafts)
            await worker.run_once()
        await self.session.refresh(run)
        self.assertEqual(
            (run.status, run.error_code, run.attempt_count),
            ("queued", None, 2),
        )
        self.assertEqual(
            sum(req.response_schema is SyntheticDataset for req in requested_drafts), 1
        )
        resumed = requested_drafts[first_drafts]
        self.assertIs(resumed.response_schema, SyntheticDatasetRevision)
        self.assertIn(f"Proposed name {first_drafts}", resumed.messages[-1].text)
        self.assertIn("Name the product Priority report.", resumed.messages[-1].text)
        events = list(
            await self.session.scalars(
                select(AgentRunEvent.event_type).where(AgentRunEvent.run_id == run.id)
            )
        )
        self.assertEqual(events.count("stage_retry_scheduled"), 2)
        self.assertNotIn("synthetic_data_completed", progress)
        self.assertFalse(
            any(
                key.startswith("prototype-cache/") and not key.endswith(".repair.json")
                for key in self.storage.values
            )
        )

    async def test_generated_and_uploaded_auth_crud_data_are_validated_and_approved(
        self,
    ):
        design = await self.artifact("entity_relationship_design", er_model())
        await self.prepare_synthetic_stage()
        self.provider = LifecycleProvider([_agent_result(dataset(), "d")])
        with patch.object(
            self.provider, "generate", wraps=self.provider.generate
        ) as generate:
            response = await self._stream({"action": "start_synthetic_data"})
        self.assertNotIn("workflow_failed", response.text, response.text)
        draft, review = [call.args[0] for call in generate.call_args_list]
        self.assertEqual(
            {source.category for source in draft.sources},
            {
                "requirement_baseline",
                "entity_relationship_design",
                "test_case_baseline",
            },
        )
        self.assertIs(review.response_schema, ArtifactQualityReview)
        self.assertEqual(
            [source.category for source in review.sources],
            ["test_case_baseline", "fixture_storage_schema", "candidate_for_review"],
        )
        self.assertEqual(
            json.loads(review.sources[1].content)["columns"],
            {"ENT-001": ["id", "email"], "ENT-002": ["id", "owner_id", "name"]},
        )
        self.assertIn("Review test-data coverage", review.system_instruction)
        self.assertFalse(
            any(draft.system_instruction in message.text for message in review.messages)
        )
        identity = self._event_data(response, "synthetic_data_completed")[
            "synthetic_data_artifact_id"
        ]
        preview = await self.client.get(
            f"/systems/{self.system.id}/synthetic-data/{identity}"
        )
        self.assertEqual(len(preview.json()["tables"][1]["rows"]), 50)
        # Upload preview performs no model call and retains every original record.
        before = len(self.provider.requests)
        uploaded = await self.client.post(
            f"/systems/{self.system.id}/synthetic-data/import",
            data={"conversation_id": str(self.conversation.id)},
            files={
                "file": (
                    "existing.json",
                    dataset().model_dump_json(),
                    "application/json",
                )
            },
        )
        self.assertEqual(uploaded.status_code, 200, uploaded.text)
        self.assertTrue(uploaded.json()["validation"]["ok"])
        self.assertEqual(len(self.provider.requests), before)
        system_id = self.system.id
        endpoint = f"/systems/{system_id}/synthetic-data/import"
        save_data = {"conversation_id": str(self.conversation.id), "save": "true"}
        files = {
            "file": ("existing.json", dataset().model_dump_json(), "application/json")
        }
        with patch(
            "core.v1.services.agents.jobs.service.AgentRunStore.append",
            side_effect=ConflictError("Injected review enqueue failure."),
        ):
            rejected = await self.client.post(endpoint, data=save_data, files=files)
        self.assertEqual(rejected.status_code, 409, rejected.text)
        artifact_ids = list(
            await self.session.scalars(
                select(Artifact.id).where(
                    Artifact.system_id == system_id,
                    Artifact.kind == "synthetic_dataset",
                )
            )
        )
        self.assertEqual([str(artifact_id) for artifact_id in artifact_ids], [identity])
        self.assertIsNone(
            await self.session.scalar(
                select(AgentRun.id).where(
                    AgentRun.system_id == system_id,
                    AgentRun.action == "start_synthetic_data",
                )
            )
        )
        with patch.object(
            self.provider, "generate", wraps=self.provider.generate
        ) as upload_generate:
            saved = await self.client.post(endpoint, data=save_data, files=files)
        upload_generate.assert_not_called()
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertTrue(saved.json()["run_id"])
        await self.session.refresh(self.system)
        await self.session.refresh(self.conversation)
        identity = saved.json()["artifact_id"]
        # The queued start only adopts the pending uploaded artifact; no model request.
        with patch.object(
            self.provider, "generate", wraps=self.provider.generate
        ) as adopt_generate:
            adopted = await self._stream({"action": "start_synthetic_data"})
        adopt_generate.assert_not_called()
        self.assertNotIn("workflow_failed", adopted.text, adopted.text)
        self.assertEqual(
            self._event_data(adopted, "synthetic_data_completed")[
                "synthetic_data_artifact_id"
            ],
            identity,
        )
        self.assertEqual(len(self.provider.requests), before)
        response = await self._stream(
            {
                "action": "decide_synthetic_data",
                "artifact_id": identity,
                "decision": "approve",
            }
        )
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.PLANNING)
        newer_design = await self.artifact("entity_relationship_design", er_model())
        self.assertNotEqual(design.id, newer_design.id)
        history = await self.client.get(
            f"/systems/{system_id}/lifecycle/synthetic_dataset/versions"
        )
        self.assertEqual(history.status_code, 200, history.text)
        self.assertEqual(
            [item["entity_design_artifact_id"] for item in history.json()],
            [str(design.id), str(design.id)],
        )
