"""End to end coverage for the Data Design review gates."""

import asyncio
import hashlib
import json
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError

from core.v1.api.agents.lifecycle_api import router as lifecycle_router
from core.v1.services.agents.jobs import AgentRunService, AgentRunWorker
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import ReviewCoveragePatch
from core.v1.services.agents.runtime.schemas import (
    GroundedChatOutput,
    RequirementChangeProposalOutput,
    SavedAnswerAssessment,
    StageChangeOutput,
    TestCaseBaselineOutput,
)
from core.v1.services.data_design.catalog_repair import CatalogRevision
from core.v1.services.data_design.display_labels import (
    FlowLabelEdit,
    design_checks,
    flow_for_display,
    rename_flow_label,
)
from core.v1.services.data_design.generation import _apply_design_revision
from core.v1.services.data_design.revisions import MappingRevision
from core.v1.services.data_design.schemas import (
    DataFlowBranchReference,
    DataFlowCitation,
    DataFlowDesign,
    DataFlowRevision,
    DataFlowStep,
    DataFlowTransition,
    DataFlowWorkflow,
    DataModelRevision,
    DataSource,
    DataSourceCatalog,
    Entity,
    EntityField,
    EntityRelationshipDesign,
    FeatureFeasibility,
    FieldMapping,
    FlowViewTarget,
    MappingBlocker,
    MappingFeasibilityDesign,
    ScenarioPath,
    SourceField,
    TargetEntity,
    TargetField,
)
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    ArchitectureRevision,
)
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.services.lifecycle.reopening import reopen_artifact_for_qa
from core.v1.services.lifecycle.review_draft import (
    ER_ANSWERS_REQUIRED,
    FLOW_REVIEW_PENDING,
    MODEL_QUESTIONS_PENDING,
    RECHECK_FLOW,
)
from core.v1.services.lifecycle.summary import (
    load_lifecycle_summary,
    load_review_versions,
)
from core.v1.services.requirements.approved_revision import RequirementAddition
from core.v1.services.system import SystemService
from core.v1.services.workspace import AccessService
from model.api.v1.context import RetryCurrentStepAction
from model.api.v1.data_design import DecideDataDesignAction, StartDataDesignAction
from model.api.v1.requirements import DecideRequirementsAction
from model.api.v1.system import SystemMemberCreateRequest, SystemUpdateRequest
from model.api.v1.workspace import WorkspaceMemberCreateRequest
from model.database.v1 import (
    AgentRun,
    Approval,
    ApprovalInput,
    Artifact,
    ArtifactChangeRequest,
    ArtifactObject,
    AuditEvent,
    Conversation,
    Execution,
    Message,
    SourceCategory,
    WorkItem,
)
from tests.agent_stream_fakes import parse_sse
from tests.agent_stream_results import (
    LifecycleProvider,
    _agent_result,
    requirements_result,
    test_cases_result,
)
from tests.delivery_stage_results import azure_architecture
from tests.requirements_lifecycle_fixture import RequirementsLifecycleCase
from utils.v1.connections import database
from utils.v1.constant import (
    EVENT_DATA_DESIGN_ARTIFACT_CREATED,
    EVENT_DATA_DESIGN_DECISION_RECORDED,
    PROJECT_CONVERSATION_VIEW_KEY,
)
from utils.v1.enum import (
    ArtifactClassification,
    ArtifactExtractionStatus,
    ArtifactScanStatus,
    ArtifactStorageStatus,
    ContextDecision,
    ConversationStatus,
    LifecycleStage,
    RoleKey,
)
from utils.v1.errors import ConflictError, NotFoundError, ProviderUnavailableError


def data_sources_result():
    """Return a grounded candidate source catalog."""
    return _agent_result(
        DataSourceCatalog(
            sources=[
                DataSource(
                    source_id="SRC-001",
                    name="Lead consent source",
                    source_type="database",
                    system_name="Lead platform",
                    object_name="lead",
                    direction="inbound",
                    owner="Data owner",
                    existence="described",
                    access="unknown",
                    sample_data="unknown",
                    fields=[
                        SourceField(
                            name="consent_status",
                            business_meaning="Current permission to contact the lead.",
                            data_type="string",
                            availability="described",
                            source_references=["REQ-001"],
                        )
                    ],
                    gaps=["Confirm access and obtain a representative sample."],
                    source_references=["REQ-001"],
                )
            ],
            unresolved_questions=["Which team grants source access?"],
        ),
        "s",
    )


def mapping_result():
    """Return a complete mapping and one feasibility decision per requirement."""
    return _agent_result(
        MappingFeasibilityDesign(
            design_rationale=(
                "Map the supplied consent field to the contact-permission contract."
            ),
            target_entities=[
                TargetEntity(
                    entity_id="ENT-001",
                    name="Lead",
                    purpose="Store the contact permission used by the journey.",
                    fields=[
                        TargetField(
                            name="consent_status",
                            business_meaning="Current contact permission.",
                            data_type="string",
                            required=True,
                        )
                    ],
                )
            ],
            mappings=[
                FieldMapping(
                    mapping_id="MAP-001",
                    source_id="SRC-001",
                    source_field="consent_status",
                    target_entity_id="ENT-001",
                    target_field="consent_status",
                    transformation="Copy the stated consent value without conversion.",
                    null_handling="Do not allow contact when consent is missing.",
                    status="suggested",
                    requirement_ids=["REQ-001"],
                    source_references=["REQ-001"],
                )
            ],
            feature_feasibility=[
                FeatureFeasibility(
                    requirement_id="REQ-001",
                    feature="Consent based contact",
                    status="partially_feasible",
                    feasible_scope=(
                        "The consent check can be designed from described data."
                    ),
                    limitations=["Source access and values have not been verified."],
                    additional_data_needed=[
                        "Source access and a representative consent value sample."
                    ],
                    mapping_ids=["MAP-001"],
                )
            ],
            unresolved_questions=["Which values mean consent is active?"],
        ),
        "m",
    )


def flow_result(artifact_id: UUID | None = None):
    """Return a connected start to finish flow covering the requirement."""
    evidence = [
        DataFlowCitation(artifact_id=artifact_id or UUID(int=1), locator="REQ-001")
    ]
    return _agent_result(
        DataFlowDesign(
            start_step_id="STEP-001",
            steps=[
                DataFlowStep(
                    step_id="STEP-001",
                    kind="action",
                    actor="System",
                    name="Read consent",
                    description="Read the mapped consent state for the lead.",
                    input_ids=["MAP-001"],
                    output_ids=["ENT-001"],
                    rules=["Treat missing consent as no permission to contact."],
                    failure_handling=["Stop contact and record the failed read."],
                    transitions=[
                        DataFlowTransition(
                            to_step_id="STEP-002",
                            condition="Permission data is available",
                        )
                    ],
                    requirement_ids=["REQ-001"],
                    evidence=evidence,
                ),
                DataFlowStep(
                    step_id="STEP-002",
                    kind="outcome",
                    actor="System",
                    name="Apply contact decision",
                    description="Allow contact only when active consent is available.",
                    input_ids=["ENT-001"],
                    output_ids=[],
                    rules=["Apply the approved consent rule."],
                    failure_handling=["Do not schedule contact when evaluation fails."],
                    transitions=[],
                    requirement_ids=["REQ-001"],
                    evidence=evidence,
                ),
            ],
            required_views=[
                FlowViewTarget(
                    label="Permission overview",
                    kind="operation",
                    required_step_ids=["STEP-001", "STEP-002"],
                )
            ],
            scenario_paths=[
                ScenarioPath(
                    scenario_id=f"REQ-001-SC-{n:02d}",
                    trigger_step_id="STEP-001",
                    result_step_ids=["STEP-002"],
                )
                for n in range(1, 5)
            ],
            workflows=[
                DataFlowWorkflow(
                    label=f"Contact decision {n}",
                    entry_step_id="STEP-001",
                    branches=[
                        DataFlowBranchReference(
                            from_step_id="STEP-001",
                            condition="Permission data is available",
                        ),
                    ],
                    scenario_ids=[f"REQ-001-SC-{n:02d}"],
                )
                for n in range(1, 5)
            ]
            + [
                DataFlowWorkflow(
                    label="Permission overview",
                    entry_step_id="STEP-001",
                    scenario_ids=[],
                    branches=[
                        DataFlowBranchReference(
                            from_step_id="STEP-001",
                            condition="Permission data is available",
                        )
                    ],
                )
            ],
            unresolved_questions=["Confirm the active consent values."],
        ),
        "f",
    )


def model_result():
    """Return the final logical entity relationship model."""
    return _agent_result(
        EntityRelationshipDesign(
            design_rationale=(
                "Preserve the approved contact-permission field and mapping."
            ),
            entities=[
                Entity(
                    entity_id="ENT-001",
                    name="Lead",
                    purpose="Store lead contact permission.",
                    fields=[
                        EntityField(
                            name="consent_status",
                            data_type="string",
                            required=True,
                            primary_key=False,
                            unique=False,
                            mapping_ids=["MAP-001"],
                            data_classification="confidential",
                            evidence_status="approved",
                            rationale="Approved mapping MAP-001 supplies this field.",
                        )
                    ],
                )
            ],
            relationships=[],
            data_controls=["Limit consent access to authorized journey processing."],
            unresolved_questions=[
                "Confirm the lead identifier before physical design."
            ],
        ),
        "e",
    )


class DataDesignLifecycleTests(RequirementsLifecycleCase):
    """Exercise the actual agent graph, persistence and role based decisions."""

    async def test_published_mapping_exposes_its_bound_field_references(self):
        thread = await self._complete_requirements()
        self.provider = LifecycleProvider([data_sources_result(), mapping_result()])
        started = await self._stream(
            {"action": "start_data_design", "conversation_id": str(thread)}
        )
        key = UUID(
            self._event_data(started, "data_mapping_completed")[
                "data_design_artifact_id"
            ]
        )
        args = self.session, self.principal, self.system.id, key, self.storage
        event = await self.session.scalar(
            select(AuditEvent).where(
                AuditEvent.subject_id == key,
                AuditEvent.event_type == EVENT_DATA_DESIGN_ARTIFACT_CREATED,
            )
        )
        recorded = event.details["field_references"]
        self.assertTrue(
            recorded["mappings"]["MAP-001"]["transformation_id"].startswith("TRF-")
        )
        with patch.object(
            ArtifactEvidenceService,
            "read_verified",
            side_effect=AssertionError("unexpected storage read"),
        ):
            self.assertEqual((await design_checks(*args))["field_references"], recorded)
        with self.assertRaises(NotFoundError):
            await design_checks(
                self.session, self.principal, uuid4(), key, self.storage
            )

    async def test_legacy_mapping_resolves_references_from_its_pinned_catalog(self):
        thread = await self._complete_requirements()
        self.provider = LifecycleProvider([data_sources_result(), mapping_result()])
        with patch(
            "core.v1.services.data_design.persistence._reference_details",
            return_value={},
        ):
            started = await self._stream(
                {"action": "start_data_design", "conversation_id": str(thread)}
            )
        key = UUID(
            self._event_data(started, "data_mapping_completed")[
                "data_design_artifact_id"
            ]
        )
        projection = await design_checks(
            self.session, self.principal, self.system.id, key, self.storage
        )
        expected = (
            mapping_result()
            .output.field_references(data_sources_result().output)
            .model_dump()
        )
        self.assertEqual(projection["field_references"], expected)
        self.assertFalse(expected["unresolved_contracts"])

    async def test_flow_caption_uses_same_signed_version_and_zero_jobs(self):
        thread = await self._complete_requirements()
        flow = flow_result(self.requirement_baseline_id)
        self.provider = LifecycleProvider(
            [data_sources_result(), mapping_result(), flow]
        )
        started = await self._stream(
            {"action": "start_data_design", "conversation_id": str(thread)}
        )
        mapping_id = self._event_data(started, "data_mapping_completed")[
            "data_design_artifact_id"
        ]
        checks = await design_checks(
            self.session, self.principal, self.system.id, UUID(mapping_id), self.storage
        )
        self.assertTrue(
            any(g["check"] == "independent_review" for g in checks["groups"])
        )
        reached = await self._decide_data(thread, "mapping", mapping_id)
        flow_id = UUID(
            self._event_data(reached, "data_flow_completed")["data_design_artifact_id"]
        )
        args = self.session, self.principal, self.system.id, flow_id
        baseline = await flow_for_display(*args, self.storage)
        step = baseline["steps"][0]
        edit = FlowLabelEdit(
            key=step["step_id"], expected=step["name"], label="Search results"
        )
        runs = select(AgentRun.id).where(AgentRun.system_id == self.system.id)
        before = set(await self.session.scalars(runs))
        for _ in range(2):
            await rename_flow_label(*args, edit, uuid4(), self.storage)
        stale = edit.model_copy(update={"label": "Stale caption"})
        with self.assertRaisesRegex(ConflictError, "changed"):
            await rename_flow_label(*args, stale, uuid4(), self.storage)
        display = await flow_for_display(*args, self.storage)
        self.assertEqual(
            display.pop("display_labels"), {step["step_id"]: "Search results"}
        )
        self.assertEqual(baseline.pop("display_labels"), {})
        self.assertEqual(display, baseline)
        self.assertEqual(set(await self.session.scalars(runs)), before)
        events = await self.session.scalars(
            select(AuditEvent.id).where(
                AuditEvent.subject_id == flow_id,
                AuditEvent.event_type == "data_flow_label_changed",
            )
        )
        self.assertEqual(len(events.all()), 1)
        self.provider = LifecycleProvider([])
        chat = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "chat",
                "view_key": "project-conversation:data_flow_design",
                "section_kind": "data_flow_design",
                "stage_key": "data_design",
                "message": (
                    'Rename "Search results" to "Consent review" '
                    "without modifying any existing business logic "
                    "or workflow connections."
                ),
            },
        )
        self.assertEqual(chat.status_code, 200, chat.text)
        self.assertEqual(
            self._event_data(chat, "chat_completed")["updated_display_artifact_id"],
            str(flow_id),
        )
        self.assertFalse(self.provider.requests)
        display = await flow_for_display(*args, self.storage)
        self.assertEqual(display["display_labels"][step["step_id"]], "Consent review")
        chat = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "chat",
                "view_key": "project-conversation:data_flow_design",
                "section_kind": "data_flow_design",
                "stage_key": "data_design",
                "message": "Rename Consent review to Check permission",
            },
        )
        self.assertEqual(chat.status_code, 200, chat.text)
        self.assertFalse(self.provider.requests)
        display = await flow_for_display(*args, self.storage)
        self.assertEqual(
            display.pop("display_labels")[step["step_id"]], "Check permission"
        )
        self.assertEqual(display, baseline)
        self.assertEqual(set(await self.session.scalars(runs)), before)

    async def test_unresolved_flow_preserves_latest_draft_and_rechecks_revision(self):
        thread = await self._complete_requirements()
        await SystemService.update(
            self.session,
            self.principal,
            self.system.id,
            SystemUpdateRequest(review_gates={"data_flow": False}),
            uuid4(),
        )
        flow = flow_result(self.requirement_baseline_id)

        def revision(text):
            changed = flow.output.steps[0].model_copy(update={"description": text})
            return _agent_result(
                DataFlowRevision(steps=[changed], remove_step_ids=[]), "p"
            )

        self.provider = LifecycleProvider(
            [
                data_sources_result(),
                mapping_result(),
                flow,
                revision("Read consent and validate it before contact."),
                revision(
                    "Check consent and record who granted permission before contact."
                ),
                model_result(),
            ]
        )
        started = await self._stream(
            {"action": "start_data_design", "conversation_id": str(thread)}
        )
        mapping = self._event_data(started, "data_mapping_completed")[
            "data_design_artifact_id"
        ]
        error = QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="REQ-001",
                        candidate_location="STEP-001",
                        status="missing",
                        explanation="Missing guard",
                    )
                ],
                decision_checks=[],
                findings=[
                    dict(
                        item_key="STEP-001",
                        location="STEP-001",
                        issue="Missing guard",
                        evidence="private review quote",
                        correction="Record who granted permission.",
                        severity="material",
                        confidence="high",
                    )
                ],
            )
        )
        with patch(
            "core.v1.services.data_design.generation.review_artifact", side_effect=error
        ) as review:
            pending = await self._decide_data(thread, "mapping", mapping)
        self.assertEqual(review.await_count, 2)
        self.assertEqual(
            parse_sse(pending.text)[-1][0],
            "waiting_for_data_flow_approval",
            pending.text,
        )
        flow_id = self._event_data(pending, "data_flow_completed")[
            "data_design_artifact_id"
        ]
        approval = await self.session.scalar(
            select(Approval).where(Approval.subject_id == UUID(flow_id))
        )
        self.assertFalse(approval.review_optional)
        self.assertEqual(approval.scope_text, FLOW_REVIEW_PENDING)
        versions = await load_review_versions(
            self.session, self.system.id, approval.system_version_id, "data_flow_design"
        )
        self.assertEqual(versions[0]["review_findings"][0]["issue"], "Missing guard")
        self.assertNotIn("private review quote", str(versions))
        self.assertFalse(versions[0]["review_incomplete"])
        from core.v1.services.data_design import DataDesignDecisionService
        from model.api.v1.data_design import DataDesignDecisionRequest
        from utils.v1.errors import ConflictError

        for by_policy in (True, False):
            with self.assertRaisesRegex(ConflictError, "before approval"):
                await DataDesignDecisionService.decide(
                    self.session,
                    self.principal,
                    self.system.id,
                    thread,
                    DataDesignDecisionRequest(
                        artifact_id=flow_id, step="flow", decision="approve"
                    ),
                    uuid4(),
                    by_policy=by_policy,
                )
            await self.session.refresh(self.system)
        await self.session.refresh(self.conversation)
        await self.session.refresh(approval)
        with patch(
            "core.v1.services.data_design.generation.review_artifact",
            wraps=review_artifact,
        ) as audit:
            corrected = await self._stream(
                {
                    "action": "decide_data_design",
                    "conversation_id": str(thread),
                    "step": "flow",
                    "artifact_id": flow_id,
                    "decision": "request_changes",
                    "comment": RECHECK_FLOW,
                    "revise_after_request": True,
                }
            )
        self.assertEqual(
            parse_sse(corrected.text)[-1][0],
            "waiting_for_data_model_approval",
            corrected.text,
        )
        self.assertTrue(
            any(isinstance(c.args[2], DataFlowDesign) for c in audit.await_args_list)
        )
        patches = [
            r for r in self.provider.requests if r.response_schema is DataFlowRevision
        ]
        self.assertIn("Record who granted permission.", str(patches[-1].messages))
        self.assertNotIn(
            "Record who granted permission.",
            str(audit.await_args_list[0].args[1].messages),
        )
        self.assertIn(
            "Read consent and validate it before contact.", str(patches[-1].messages)
        )
        versions = await load_review_versions(
            self.session, self.system.id, approval.system_version_id, "data_flow_design"
        )
        self.assertNotIn("review_findings", versions[0])
        self.assertIn("review_findings", versions[1])

    async def test_flow_outage_resumes_then_exposes_the_draft_for_review_only(self):
        from tests.test_stage_job_recovery import isolated_stage_worker

        thread = await self._complete_requirements()
        self.provider = LifecycleProvider(
            [
                data_sources_result(),
                mapping_result(),
                flow_result(self.requirement_baseline_id),
            ]
        )
        started = await self._stream(
            {"action": "start_data_design", "conversation_id": str(thread)}
        )
        mapping = self._event_data(started, "data_mapping_completed")[
            "data_design_artifact_id"
        ]
        worker, events = isolated_stage_worker(self)
        submission = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            DecideDataDesignAction(
                action="decide_data_design",
                conversation_id=thread,
                step="mapping",
                artifact_id=mapping,
                decision="approve",
            ),
            uuid4(),
        )
        with patch(
            "core.v1.services.data_design.generation.review_artifact",
            side_effect=ProviderUnavailableError("provider_timeout"),
        ) as audit:
            await worker.run_once()
            run = await self.session.get(
                AgentRun, submission.id, populate_existing=True
            )
            self.assertEqual(run.status, "queued", run.current_message)
            await worker.run_once()
            await self.session.refresh(run)
        self.assertEqual(run.status, "waiting_human", run.current_message)
        self.assertEqual(events.count("data_design_approval_recorded"), 1)
        self.assertEqual(events.count("waiting_for_data_flow_approval"), 1)
        self.assertEqual(audit.await_count, 2)
        self.assertEqual(
            audit.await_args_list[0].args[2], audit.await_args_list[1].args[2]
        )
        versions = await load_review_versions(
            self.session, self.system.id, run.system_version_id, "data_flow_design"
        )
        self.assertTrue(versions[0]["review_incomplete"])
        with patch(
            "core.v1.services.data_design.generation.review_artifact",
            wraps=review_artifact,
        ) as recheck:
            result = await self._stream(
                {
                    "action": "decide_data_design",
                    "conversation_id": str(thread),
                    "step": "flow",
                    "artifact_id": str(versions[0]["artifact_id"]),
                    "decision": "request_changes",
                    "comment": RECHECK_FLOW,
                    "revise_after_request": True,
                }
            )
        self.assertEqual(
            parse_sse(result.text)[-1][0], "waiting_for_data_flow_approval", result.text
        )
        self.assertEqual(recheck.await_count, 1)
        self.assertEqual(recheck.await_args.args[2], audit.await_args_list[0].args[2])
        self.assertEqual(
            sum(
                r.response_schema in {DataFlowRevision, DataFlowDesign}
                for r in self.provider.requests
            ),
            1,
        )
        versions = await load_review_versions(
            self.session, self.system.id, run.system_version_id, "data_flow_design"
        )
        self.assertNotIn("review_findings", versions[0])
        self.assertEqual(len(versions), 2)

    def test_flow_repair_keeps_nullable_fields_and_other_steps(self):
        original = flow_result().output
        changed = original.steps[0].model_copy(
            update={"actor": None, "description": "Read the recorded permission."}
        )
        output = _apply_design_revision(
            original, DataFlowRevision(steps=[changed], remove_step_ids=[])
        )
        self.assertEqual(output.steps, [changed, *original.steps[1:]])

    async def test_incomplete_or_unquoted_reviews_retry_without_redrafting(self):
        thread = await self._complete_requirements()
        source = await self._upload_source_document(
            "approved-flow-rules.md", "Only contact leads with confirmed consent."
        )
        excluded = await self._upload_source_document(
            "excluded-notes.md", "A draft with unapproved changes to the flow."
        )
        self.provider = LifecycleProvider(
            [
                data_sources_result(),
                mapping_result(),
                flow_result(self.requirement_baseline_id),
                model_result(),
                _agent_result(azure_architecture(), "a"),
            ]
        )
        generate_fixture = self.provider.generate
        reviewed = {"mappings": [], "steps": [], "relationships": [], "views": []}
        coverage_patches = {}
        architecture_requests = []

        async def generate(request):
            if request.response_schema is ReviewCoveragePatch:
                if not request.sources:
                    self.assertIn(
                        "Eligible keys by coverage index", request.messages[-1].text
                    )
                    return _agent_result(coverage_patches.pop("steps"), "q")
                candidate = json.loads(request.sources[-1].content)
                section = next(key for key in coverage_patches if key in candidate)
                reviewed[section].append(candidate)
                if section == "views":
                    architecture_requests.append(request)
                return _agent_result(coverage_patches.pop(section), "q")
            result = await generate_fixture(request)
            if request.response_schema is ArchitectureDesign:
                architecture_requests.append(request)
            if request.response_schema is not ArtifactQualityReview:
                return result
            candidate = json.loads(request.sources[-1].content)
            for section, drafts in reviewed.items():
                if section not in candidate:
                    continue
                drafts.append(candidate)
                if section == "views":
                    architecture_requests.append(request)
                if len(drafts) == 1:
                    verdict = next(
                        (
                            entry
                            for entry in result.output.coverage
                            if entry.evidence == "REQ-001"
                        ),
                        None,
                    )
                    if verdict is None:
                        break
                    if section in {"mappings", "relationships"}:
                        coverage_patches[section] = ReviewCoveragePatch(
                            corrections=[], missing_coverage=[verdict.model_copy()]
                        )
                    elif section in {"steps", "views"}:
                        coverage_patches[section] = ReviewCoveragePatch.model_validate(
                            {
                                "corrections": [
                                    {
                                        "coverage_index": result.output.coverage.index(
                                            verdict
                                        ),
                                        **verdict.model_dump(),
                                    }
                                ],
                                "missing_coverage": [],
                            }
                        )
                    if section in {"mappings", "relationships"}:
                        verdict.evidence = "Generic completeness"
                    elif section == "steps":
                        verdict.candidate_location = "/steps/0/transitions/0/condition"
                        verdict.candidate_quote = "A condition missing from the draft"
                    else:
                        verdict.candidate_location = "/views/0/edges/0/label"
                        verdict.candidate_quote = "An edge missing from the diagram"
                break
            return result

        with patch.object(self.provider, "generate", side_effect=generate):
            started = await self._stream(
                {
                    "action": "start_data_design",
                    "conversation_id": str(thread),
                    "source_artifact_ids": [str(source)],
                }
            )
            response = started
            for step in ("mapping", "flow", "model"):
                artifact_id = self._event_data(response, f"data_{step}_completed")[
                    "data_design_artifact_id"
                ]
                response = await self._decide_data(thread, step, artifact_id)

        self.assertEqual(
            parse_sse(response.text)[-1][0], "waiting_for_architecture_approval"
        )
        self.assertFalse(coverage_patches)
        for request in architecture_requests:
            supplied = {item.artifact_id: item.content for item in request.sources}
            self.assertIn("Only contact leads", supplied[source])
            self.assertNotIn(excluded, supplied)
        for section, drafts in reviewed.items():
            with self.subTest(section=section):
                if section == "steps":
                    self.assertEqual(len(drafts), 1)
                    continue
                self.assertEqual(len(drafts), 2)
                self.assertEqual(drafts[0], drafts[1])

    async def test_mapping_and_review_receive_saved_business_answers(self) -> None:
        await self._complete_requirements()
        project_chat = Conversation(
            system_id=self.system.id,
            system_version_id=self.system.working_version_id,
            created_by_id=self.principal.user_id,
            stage_key=LifecycleStage.REQUIREMENTS,
            view_key=f"{PROJECT_CONVERSATION_VIEW_KEY}:requirement_baseline",
            status="open",
        )
        self.session.add(project_chat)
        await self.session.flush()
        self.session.add(
            Message(
                conversation_id=project_chat.id,
                sender_id=self.principal.user_id,
                sender_type="user",
                message_kind="comment",
                sequence_no=1,
                body="Only in-app reminders.",
                review_answer_body=(
                    "Question 1 · Business requirements version 1\n"
                    "Which reminder channels should be supported?\n\nResponse:\n"
                    "Only in-app reminders."
                ),
            )
        )
        await self.session.commit()
        self.provider = LifecycleProvider([data_sources_result(), mapping_result()])

        original_generate = self.provider.generate
        review_requests = []

        async def generate(request):
            if request.response_schema is ArtifactQualityReview:
                review_requests.append(request)
            return await original_generate(request)

        with patch.object(self.provider, "generate", side_effect=generate):
            response = await self.client.post(
                f"/systems/{self.system.id}/agent-stream",
                json={"action": "start_data_design"},
            )

        self.assertEqual(
            parse_sse(response.text)[-1][0], "waiting_for_data_mapping_approval"
        )
        mapping_draft = next(
            request
            for request in self.provider.requests
            if request.response_schema is MappingFeasibilityDesign
        )
        mapping_review = next(
            request
            for request in review_requests
            if "mappings" in json.loads(request.sources[-1].content)
        )
        for request in (mapping_draft, mapping_review):
            messages = "\n".join(message.text for message in request.messages)
            self.assertIn("Which reminder channels should be supported?", messages)
            self.assertIn('"answer": "Only in-app reminders."', messages)
            self.assertIn('"answer": "India"', messages)
            self.assertIn("ask only for the missing or conflicting detail", messages)

    async def test_mapping_repairs_local_defects_before_review_and_reuses_draft(
        self,
    ) -> None:
        await self._complete_requirements()
        invalid = mapping_result()
        invalid.output.mappings[0].source_field = "unknown_field"
        repair = MappingRevision(mappings=mapping_result().output.mappings)
        self.provider = LifecycleProvider(
            [data_sources_result(), invalid, _agent_result(repair, "p")]
        )
        original_generate = self.provider.generate
        reviewed_mappings = []

        async def generate(request):
            if request.response_schema is ArtifactQualityReview:
                candidate = json.loads(request.sources[-1].content)
                if "mappings" in candidate:
                    reviewed_mappings.append(candidate)
                    if len(reviewed_mappings) == 1:
                        raise ProviderUnavailableError("provider_invalid_response")
            return await original_generate(request)

        with patch.object(self.provider, "generate", side_effect=generate):
            response = await self.client.post(
                f"/systems/{self.system.id}/agent-stream",
                json={"action": "start_data_design"},
            )

        self.assertEqual(
            parse_sse(response.text)[-1][0], "waiting_for_data_mapping_approval"
        )
        self.assertEqual(len(reviewed_mappings), 2)
        self.assertEqual(reviewed_mappings[0], reviewed_mappings[1])
        self.assertEqual(
            reviewed_mappings[0]["mappings"][0]["source_field"], "consent_status"
        )
        drafts = [
            request
            for request in self.provider.requests
            if request.response_schema in (MappingFeasibilityDesign, MappingRevision)
        ]
        self.assertEqual(len(drafts), 2)
        self.assertIs(drafts[1].response_schema, MappingRevision)
        self.assertIn("unknown_field", drafts[1].messages[-2].text)
        self.assertIn("unknown source field", drafts[1].messages[-1].text)

    async def _interrupt_requirements_handoff(self, target=DataSourceCatalog):
        await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER, RoleKey.QA_LEAD)
        await self.session.commit()
        await self._upload_source_document(
            "input.md", "Lead source and field evidence."
        )
        requirement = self._event_data(
            self.requirements_started_response, "requirements_completed"
        )
        return await self._interrupt_design_review(
            DecideRequirementsAction(
                action="decide_requirements",
                decision="approve",
                conversation_id=UUID(str(requirement["conversation_id"])),
                artifact_id=UUID(str(requirement["requirement_baseline_artifact_id"])),
            ),
            target,
        )

    async def _interrupt_design_review(self, action, target):
        entered = asyncio.Event()

        async def interrupt_review(provider, request, candidate, **options):
            if isinstance(candidate, target):
                entered.set()
                await asyncio.Future()
            return await review_artifact(provider, request, candidate, **options)

        with patch(
            "core.v1.services.data_design.generation.review_artifact",
            side_effect=interrupt_review,
        ):
            return await self._interrupt_design_run(action, entered)

    async def _interrupt_design_run(self, action, entered, *, results=None):
        from tests.test_stage_job_recovery import isolated_stage_worker

        worker, events = isolated_stage_worker(self)
        self.provider = LifecycleProvider(
            [data_sources_result(), mapping_result()] if results is None else results
        )
        admitted = await AgentRunService.submit(
            self.session, self.principal, self.system.id, action, uuid4()
        )
        claim = asyncio.create_task(worker.run_once())
        try:
            await asyncio.wait_for(entered.wait(), timeout=5)
        finally:
            claim.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await claim
        run = await self.session.get(AgentRun, admitted.id, populate_existing=True)
        self.assertEqual(run.status, "running")
        run.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await self.session.commit()
        return worker, run, events

    async def _reclaim_after_design_commit(self, step):
        from core.v1.services.data_design.persistence import DataDesignPersistence

        thread = await self._complete_requirements()
        entered = asyncio.Event()
        persist = DataDesignPersistence.persist

        async def interrupt_after_commit(*args, **kwargs):
            response = await persist(*args, **kwargs)
            if response.step.value == step:
                entered.set()
                await asyncio.Future()
            return response

        with patch.object(
            DataDesignPersistence, "persist", side_effect=interrupt_after_commit
        ):
            worker, run, events = await self._interrupt_design_run(
                StartDataDesignAction(
                    action="start_data_design", conversation_id=thread
                ),
                entered,
            )
        self.assertTrue(await worker.run_once())
        await self.session.refresh(run)
        self.assertEqual(run.status, "waiting_human", run.current_message)
        self.assertEqual(events.count("data_sources_completed"), 1)
        self.assertEqual(events.count("data_mapping_completed"), 1)
        self.assertEqual(events.count("waiting_for_data_mapping_approval"), 1)

    async def test_reclaim_after_source_commit_before_graph_checkpoint(self):
        await self._reclaim_after_design_commit("sources")

    async def test_reclaim_after_mapping_commit_before_graph_checkpoint(self):
        await self._reclaim_after_design_commit("mapping")

    async def _reclaim_flow_change_request(self, interrupt_at, *, newer_feedback=False):
        from core.v1.services.data_design.decision import DataDesignDecisionService
        from core.v1.services.data_design.persistence import DataDesignPersistence

        thread = await self._complete_requirements()
        original = flow_result(self.requirement_baseline_id)
        self.provider = LifecycleProvider(
            [data_sources_result(), mapping_result(), original]
        )
        started = await self._stream(
            {"action": "start_data_design", "conversation_id": str(thread)}
        )
        mapping_id = self._event_data(started, "data_mapping_completed")[
            "data_design_artifact_id"
        ]
        reached = await self._decide_data(thread, "mapping", mapping_id)
        flow_id = UUID(
            self._event_data(reached, "data_flow_completed")["data_design_artifact_id"]
        )
        comment = "Record an audit entry when the consent read fails."
        action = DecideDataDesignAction(
            action="decide_data_design",
            step="flow",
            artifact_id=flow_id,
            conversation_id=thread,
            decision="request_changes",
            comment=comment,
            revise_after_request=True,
        )
        step = original.output.steps[0].model_copy(
            update={"failure_handling": [comment]}
        )
        revision = _agent_result(
            DataFlowRevision(steps=[step], remove_step_ids=[]), "r"
        )
        entered = asyncio.Event()
        decide = DataDesignDecisionService.decide
        persist = DataDesignPersistence.persist

        async def pause_after_decision(*args, **kwargs):
            await decide(*args, **kwargs)
            entered.set()
            await asyncio.Future()

        async def pause_during_review(provider, request, candidate, **options):
            self.assertEqual(candidate.steps[0].failure_handling, [comment])
            entered.set()
            await asyncio.Future()

        async def pause_after_revision(*args, **kwargs):
            response = await persist(*args, **kwargs)
            self.assertEqual(response.step.value, "flow")
            self.assertNotEqual(response.artifact_id, flow_id)
            entered.set()
            await asyncio.Future()

        interrupt = {
            "review": patch(
                "core.v1.services.data_design.generation.review_artifact",
                pause_during_review,
            ),
            "decision": patch.object(
                DataDesignDecisionService, "decide", pause_after_decision
            ),
            "revision": patch.object(
                DataDesignPersistence, "persist", pause_after_revision
            ),
        }
        with interrupt[interrupt_at]:
            worker, run, events = await self._interrupt_design_run(
                action, entered, results=[revision]
            )
        if newer_feedback:
            from core.v1.services.lifecycle.decision_records import add_feedback

            await add_feedback(
                self.session,
                thread,
                self.principal.user_id,
                "[data_design:flow] Change the approval owner before contact.",
            )
            await self.session.commit()
        self.assertTrue(await worker.run_once())
        await self.session.refresh(run)
        if newer_feedback:
            self.assertEqual(run.status, "failed", run.current_message)
            self.assertNotIn("data_flow_completed", events)
            self.assertNotIn("waiting_for_data_flow_approval", events)
            return
        self.assertEqual(
            (run.status, run.attempt_count), ("waiting_human", 2), run.current_message
        )
        self.assertEqual(events.count("waiting_for_data_flow_approval"), 1)
        self.assertEqual(events.count("data_flow_completed"), 1)
        writers = [
            r for r in self.provider.requests if r.response_schema is DataFlowRevision
        ]
        self.assertEqual(len(writers), 1)
        self.assertIn(comment, "\n".join(m.text for m in writers[0].messages))
        feedback = (
            await self.session.scalars(
                select(Message.id).where(
                    Message.conversation_id == thread,
                    Message.body == f"[data_design:flow] {comment}",
                )
            )
        ).all()
        self.assertEqual(len(feedback), 1)
        audits = (
            await self.session.scalars(
                select(AuditEvent.id).where(
                    AuditEvent.correlation_id == run.correlation_id,
                    AuditEvent.event_type == EVENT_DATA_DESIGN_DECISION_RECORDED,
                )
            )
        ).all()
        self.assertEqual(len(audits), 1)
        versions = (
            await self.session.scalars(
                select(Artifact.artifact_revision).where(
                    Artifact.system_id == self.system.id,
                    Artifact.kind == "data_flow_design",
                )
            )
        ).all()
        self.assertCountEqual(versions, [1, 2])

    async def test_reclaim_flow_change_request_during_revision_review(self):
        await self._reclaim_flow_change_request("review")

    async def test_reclaim_flow_change_request_after_decision_commit(self):
        await self._reclaim_flow_change_request("decision")

    async def test_reclaim_flow_change_request_after_revision_commit(self):
        await self._reclaim_flow_change_request("revision")

    async def test_reclaim_flow_change_request_detects_newer_feedback(self):
        await self._reclaim_flow_change_request("review", newer_feedback=True)

    async def test_reclaimed_design_start_resumes_mapping_review(self):
        await self._complete_requirements()
        selected = await self._upload_source_document("chosen.md", "Lead records.")
        worker, run, events = await self._interrupt_design_review(
            StartDataDesignAction(
                action="start_data_design", source_artifact_ids=[selected]
            ),
            MappingFeasibilityDesign,
        )
        self.assertTrue(await worker.run_once())
        await self.session.refresh(run)
        self.assertEqual(run.status, "waiting_human", run.current_message)
        self.assertEqual(events.count("data_sources_completed"), 1)
        self.assertEqual(events.count("waiting_for_data_mapping_approval"), 1)
        for schema in (DataSourceCatalog, MappingFeasibilityDesign):
            self.assertEqual(
                sum(r.response_schema is schema for r in self.provider.requests), 1
            )

    async def test_reclaimed_design_rejects_changed_selection(self):
        thread = await self._complete_requirements()
        worker, run, events = await self._interrupt_design_review(
            StartDataDesignAction(action="start_data_design", conversation_id=thread),
            MappingFeasibilityDesign,
        )
        run.request_payload = {
            **run.request_payload,
            "source_artifact_ids": [str(uuid4())],
        }
        await self.session.commit()
        self.assertTrue(await worker.run_once())
        await self.session.refresh(run)
        self.assertEqual(run.status, "failed")
        self.assertIn("Field Mapping", run.current_message)
        self.assertNotIn("data_mapping_completed", events)

    async def test_reclaimed_design_rejects_invalidated_requirements(self):
        thread = await self._complete_requirements()
        worker, run, events = await self._interrupt_design_review(
            StartDataDesignAction(action="start_data_design", conversation_id=thread),
            MappingFeasibilityDesign,
        )
        approval = await self.session.scalar(
            select(Approval).where(
                Approval.subject_id == self.requirement_baseline_id,
                Approval.status == "approved",
            )
        )
        approval.invalidated_at = datetime.now(UTC)
        await self.session.commit()
        self.assertTrue(await worker.run_once())
        await self.session.refresh(run)
        self.assertEqual(run.status, "failed")
        self.assertEqual(events.count("data_sources_completed"), 1)
        self.assertNotIn("data_mapping_completed", events)
        self.assertNotIn("waiting_for_data_mapping_approval", events)

    async def test_reclaimed_requirements_approval_resumes_source_review(self):
        worker, run, events = await self._interrupt_requirements_handoff()
        self.assertTrue(await worker.run_once())
        await self.session.refresh(run)
        self.assertEqual(
            (run.status, run.attempt_count), ("waiting_human", 2), run.current_message
        )
        self.assertEqual(events.count("requirements_approval_recorded"), 1)
        self.assertIn("waiting_for_data_mapping_approval", events)
        for schema in (DataSourceCatalog, MappingFeasibilityDesign):
            self.assertEqual(
                sum(r.response_schema is schema for r in self.provider.requests), 1
            )

    async def test_reclaim_during_mapping_does_not_repeat_sources_or_approval(self):
        worker, run, events = await self._interrupt_requirements_handoff(
            MappingFeasibilityDesign
        )
        self.assertTrue(await worker.run_once())
        await self.session.refresh(run)
        self.assertEqual(run.status, "waiting_human", run.current_message)
        self.assertEqual(events.count("requirements_approval_recorded"), 1)
        self.assertEqual(events.count("data_sources_completed"), 1)
        self.assertIn("waiting_for_data_mapping_approval", events)
        self.assertEqual(
            sum(
                r.response_schema is MappingFeasibilityDesign
                for r in self.provider.requests
            ),
            1,
        )

    async def test_reclaim_rejects_unrelated_command(self):
        worker, run, events = await self._interrupt_requirements_handoff()
        run.correlation_id = uuid4()
        await self.session.commit()
        self.assertTrue(await worker.run_once())
        await self.session.refresh(run)
        self.assertEqual(run.status, "failed")
        self.assertIn("handoff has changed", run.current_message)
        self.assertNotIn("data_mapping_completed", events)
        self.assertEqual(len(self.provider.results), 1)

    async def test_reclaim_rejects_invalidated_requirements(self):
        worker, run, events = await self._interrupt_requirements_handoff()
        approval = await self.session.scalar(
            select(Approval).where(
                Approval.subject_id == UUID(run.request_payload["artifact_id"]),
                Approval.status == "approved",
            )
        )
        approval.invalidated_at = datetime.now(UTC)
        await self.session.commit()
        self.assertTrue(await worker.run_once())
        await self.session.refresh(run)
        self.assertEqual(run.status, "failed")
        self.assertNotIn("data_mapping_completed", events)
        self.assertEqual(len(self.provider.results), 1)

    async def test_retry_after_legacy_handoff_failure_resumes_source_review(self):
        worker, run, events = await self._interrupt_requirements_handoff()
        run.status = "failed"
        run.lease_owner = run.lease_expires_at = None
        run.error_code = "workflow_failed"
        run.completed_at = datetime.now(UTC)
        await self.session.commit()
        retry = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            RetryCurrentStepAction(
                action="retry_current_step", conversation_id=run.conversation_id
            ),
            uuid4(),
        )
        self.assertTrue(await worker.run_once())
        restored = await self.session.get(AgentRun, retry.id, populate_existing=True)
        self.assertEqual(restored.status, "waiting_human", restored.current_message)
        self.assertEqual(events.count("requirements_approval_recorded"), 1)
        self.assertIn("waiting_for_data_mapping_approval", events)

    async def test_durable_mapping_review_timeout_does_not_redraft_the_mapping(self):
        from tests.test_stage_job_recovery import isolated_stage_worker

        thread = await self._complete_requirements()
        worker, events = isolated_stage_worker(self)
        self.provider = LifecycleProvider([data_sources_result(), mapping_result()])
        reviewed = []

        async def review(provider, request, candidate, **kwargs):
            if isinstance(candidate, MappingFeasibilityDesign):
                reviewed.append(candidate.model_dump())
                if len(reviewed) == 1:
                    raise ProviderUnavailableError("provider_timeout")
            return await review_artifact(provider, request, candidate, **kwargs)

        admitted = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            StartDataDesignAction(action="start_data_design", conversation_id=thread),
            uuid4(),
        )
        with patch(
            "core.v1.services.data_design.generation.review_artifact",
            side_effect=review,
        ):
            self.assertTrue(await worker.run_once())
            run = await self.session.get(AgentRun, admitted.id, populate_existing=True)
            self.assertEqual(run.status, "queued")
            self.assertTrue(await worker.run_once())
            await self.session.refresh(run)
        self.assertEqual(run.status, "waiting_human", run.error_code)
        self.assertIn("waiting_for_data_mapping_approval", events)
        self.assertEqual(len(reviewed), 2)
        self.assertEqual(reviewed[0], reviewed[1])
        self.assertEqual(
            sum(
                request.response_schema is MappingFeasibilityDesign
                for request in self.provider.requests
            ),
            1,
        )

    async def test_manual_flow_retry_recovers_transport_failure_without_redrafting(
        self,
    ):
        from tests.test_stage_job_recovery import isolated_stage_worker

        thread = await self._complete_requirements()
        self.provider = LifecycleProvider(
            [
                data_sources_result(),
                mapping_result(),
                flow_result(self.requirement_baseline_id),
            ]
        )
        started = await self._stream(
            {"action": "start_data_design", "conversation_id": str(thread)}
        )
        mapping = self._event_data(started, "data_mapping_completed")[
            "data_design_artifact_id"
        ]
        drafts = []

        async def review(provider, request, candidate, **kwargs):
            drafts.append(candidate.model_dump())
            if len(drafts) < 3:
                raise ProviderUnavailableError("provider_unavailable")
            return await review_artifact(provider, request, candidate, **kwargs)

        with patch(
            "core.v1.services.data_design.generation.review_artifact",
            side_effect=review,
        ):
            failed = await self._decide_data(thread, "mapping", mapping)
            self.assertEqual(
                parse_sse(failed.text)[-1][0], "workflow_failed", failed.text
            )
            worker, events = isolated_stage_worker(self)
            retry = await AgentRunService.submit(
                self.session,
                self.principal,
                self.system.id,
                RetryCurrentStepAction(
                    action="retry_current_step", conversation_id=thread
                ),
                uuid4(),
            )
            self.assertTrue(await worker.run_once())
            run = await self.session.get(AgentRun, retry.id, populate_existing=True)
            self.assertEqual(run.status, "queued", run.current_message)
            self.assertTrue(run.request_payload["_recovery_checkpoint_id"])
            self.assertGreater(run.lease_expires_at, datetime.now(UTC))
            run.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
            await self.session.commit()
            self.assertTrue(await worker.run_once())
            await self.session.refresh(run)
        self.assertEqual(run.status, "waiting_human", run.current_message)
        self.assertEqual(events.count("waiting_for_data_flow_approval"), 1)
        self.assertEqual(events.count("data_flow_completed"), 1)
        self.assertNotIn("data_design_approval_recorded", events)
        self.assertEqual(drafts, [drafts[0]] * 3)
        self.assertEqual(
            sum(r.response_schema is DataFlowDesign for r in self.provider.requests), 1
        )

    async def test_late_mapping_cannot_replace_a_newer_draft(self):
        from core.v1.services.data_design.evidence import DataDesignEvidenceService
        from core.v1.services.data_design.generation import DataDesignGenerationService
        from model.api.v1.data_design import DataDesignStep
        from utils.v1.errors import ConflictError

        thread = await self._complete_requirements()
        self.provider = LifecycleProvider(
            [data_sources_result(), mapping_result(), mapping_result()]
        )
        load = DataDesignEvidenceService.load
        snapshot = None

        async def remember(*args, **kwargs):
            nonlocal snapshot
            evidence = await load(*args, **kwargs)
            if kwargs["step"] == DataDesignStep.MAPPING:
                snapshot = evidence
            return evidence

        with patch.object(DataDesignEvidenceService, "load", side_effect=remember):
            started = await self.client.post(
                f"/systems/{self.system.id}/agent-stream",
                json={"action": "start_data_design", "conversation_id": str(thread)},
            )
        self._event_data(started, "data_mapping_completed")
        self.assertIsNotNone(snapshot)
        self.assertIsNone(snapshot.prior)
        with (
            patch.object(DataDesignEvidenceService, "load", return_value=snapshot),
            self.assertRaisesRegex(ConflictError, "newer artifact"),
        ):
            await DataDesignGenerationService.generate(
                self.session,
                self.principal,
                self.system.id,
                UUID(str(thread)),
                self.provider,
                self.storage,
                uuid4(),
                DataDesignStep.MAPPING,
            )

    async def test_lost_mapping_commit_ack_does_not_repeat_generation_or_approval(self):
        from core.v1.services.lifecycle.execution_service import ExecutionService
        from tests.test_stage_job_recovery import isolated_stage_worker

        thread = await self._complete_requirements()
        worker, events = isolated_stage_worker(self)
        self.provider = LifecycleProvider([data_sources_result(), mapping_result()])
        admitted = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            StartDataDesignAction(action="start_data_design", conversation_id=thread),
            uuid4(),
        )
        commit_result = ExecutionService.commit_result
        attempts = 0

        async def lose_ack(session, *args):
            nonlocal attempts
            attempts += 1
            commit = session.commit

            async def acknowledge_late():
                await commit()
                raise DBAPIError(
                    None, None, ConnectionError(), connection_invalidated=True
                )

            with patch.object(session, "commit", side_effect=acknowledge_late):
                await commit_result(session, *args)

        with patch.object(ExecutionService, "commit_result", side_effect=lose_ack):
            self.assertTrue(await worker.run_once())
        run = await self.session.get(AgentRun, admitted.id, populate_existing=True)
        self.assertEqual(run.status, "waiting_human", run.error_code)
        self.assertEqual(attempts, 2)
        self.assertEqual(events.count("waiting_for_data_mapping_approval"), 1)
        self.assertEqual(
            sum(
                req.response_schema is MappingFeasibilityDesign
                for req in self.provider.requests
            ),
            1,
        )

    async def test_mapping_save_retry_reuses_the_reviewed_draft(self):
        from core.v1.services.lifecycle.generated_artifact_service import (
            GeneratedArtifactService,
        )
        from tests.test_stage_job_recovery import isolated_stage_worker

        thread = await self._complete_requirements()
        worker, events = isolated_stage_worker(self)
        self.provider = LifecycleProvider([data_sources_result(), mapping_result()])
        admitted = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            StartDataDesignAction(action="start_data_design", conversation_id=thread),
            uuid4(),
        )
        add_models = GeneratedArtifactService.add_models
        saves = 0

        class SerializationFailure(Exception):
            sqlstate = "40001"

        async def add_with_transient_failure(session, staged, metadata):
            nonlocal saves
            if metadata.kind == "data_mapping_feasibility":
                saves += 1
                if saves == 1:
                    raise DBAPIError(None, None, SerializationFailure())
            return await add_models(session, staged, metadata)

        with patch.object(
            GeneratedArtifactService,
            "add_models",
            side_effect=add_with_transient_failure,
        ):
            self.assertTrue(await worker.run_once())
            run = await self.session.get(AgentRun, admitted.id, populate_existing=True)
            self.assertEqual(run.status, "queued", run.error_code)
            self.assertTrue(await worker.run_once())
            await self.session.refresh(run)
        self.assertEqual(run.status, "waiting_human", run.error_code)
        self.assertEqual(saves, 2)
        self.assertEqual(events.count("waiting_for_data_mapping_approval"), 1)
        self.assertEqual(
            sum(
                request.response_schema is MappingFeasibilityDesign
                for request in self.provider.requests
            ),
            1,
        )

    async def test_mapping_stops_if_same_draft_never_gets_a_usable_review(self) -> None:
        await self._complete_requirements()
        self.provider = LifecycleProvider([data_sources_result(), mapping_result()])
        original_generate = self.provider.generate
        review_attempts = 0

        async def generate(request):
            nonlocal review_attempts
            if request.response_schema is ArtifactQualityReview and (
                "mappings" in json.loads(request.sources[-1].content)
            ):
                review_attempts += 1
                raise ProviderUnavailableError("provider_invalid_response")
            return await original_generate(request)

        with patch.object(self.provider, "generate", side_effect=generate):
            response = await self.client.post(
                f"/systems/{self.system.id}/agent-stream",
                json={"action": "start_data_design"},
            )

        events = parse_sse(response.text)
        self.assertEqual(events[-1][0], "workflow_failed")
        self.assertNotIn("data_mapping_completed", [name for name, _ in events])
        self.assertEqual(review_attempts, 3)
        self.assertEqual(
            sum(
                r.response_schema is MappingFeasibilityDesign
                for r in self.provider.requests
            ),
            1,
        )
        self.assertIsNone(
            await self.session.scalar(
                select(Approval.id).where(
                    Approval.system_id == self.system.id,
                    Approval.gate_key == "data_mapping",
                )
            )
        )

    async def test_model_stops_if_same_draft_never_gets_a_usable_review(self) -> None:
        conversation_id = await self._complete_requirements()
        self.provider = LifecycleProvider(
            [
                data_sources_result(),
                mapping_result(),
                flow_result(self.requirement_baseline_id),
                model_result(),
            ]
        )
        started = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "start_data_design",
                "conversation_id": str(conversation_id),
            },
        )
        mapping = self._event_data(started, "data_mapping_completed")
        flowed = await self._decide_data(
            conversation_id, "mapping", mapping["data_design_artifact_id"]
        )
        flow = self._event_data(flowed, "data_flow_completed")
        original_generate = self.provider.generate

        async def generate_without_verdict(request):
            if request.response_schema is ArtifactQualityReview:
                raise ProviderUnavailableError("provider_invalid_response")
            return await original_generate(request)

        with patch.object(
            self.provider, "generate", side_effect=generate_without_verdict
        ) as generate:
            response = await self._decide_data(
                conversation_id, "flow", flow["data_design_artifact_id"]
            )

        sent = [call.args[0] for call in generate.call_args_list]
        self.assertEqual(
            [request.response_schema for request in sent],
            [EntityRelationshipDesign, *([ArtifactQualityReview] * 3)],
        )
        self.assertEqual(len({request.sources[-1].content for request in sent[1:]}), 1)
        self.assertEqual(parse_sse(response.text)[-1][0], "workflow_failed")
        self.assertIsNone(
            await self.session.scalar(
                select(Approval.id).where(
                    Approval.system_id == self.system.id,
                    Approval.gate_key == "data_model",
                )
            )
        )

    async def test_verified_mapping_blocker_stops_er_generation(self) -> None:
        conversation_id = await self._complete_requirements()
        flow = flow_result(self.requirement_baseline_id)
        flow.output.steps[1].rules.append("Keep a history of all contact decisions.")
        model = model_result()
        reason = "Add a separate record for each contact decision."
        model.output.mapping_blockers = [
            MappingBlocker(flow_step_id="STEP-002", reason=reason)
        ]
        invalid = model_result()
        invalid.output.mapping_blockers = [
            MappingBlocker(flow_step_id="STEP-999", reason=reason)
        ]
        self.provider = LifecycleProvider(
            [
                data_sources_result(),
                mapping_result(),
                flow,
                invalid,
                _agent_result(
                    DataModelRevision(
                        entities=[],
                        relationships=[],
                        remove_ids=[],
                        mapping_blockers=model.output.mapping_blockers,
                    ),
                    "r",
                ),
            ]
        )
        started = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "start_data_design",
                "conversation_id": str(conversation_id),
            },
        )
        mapping = self._event_data(started, "data_mapping_completed")
        flowed = await self._decide_data(
            conversation_id, "mapping", mapping["data_design_artifact_id"]
        )
        flow_event = self._event_data(flowed, "data_flow_completed")
        with patch.object(
            self.provider, "generate", wraps=self.provider.generate
        ) as generate:
            blocked = await self._decide_data(
                conversation_id, "flow", flow_event["data_design_artifact_id"]
            )

        sent = [call.args[0] for call in generate.call_args_list]
        self.assertEqual(
            [request.response_schema for request in sent],
            [EntityRelationshipDesign, DataModelRevision, ArtifactQualityReview],
        )
        self.assertIn("Check STEP-999", sent[1].messages[-1].text)
        failure, data = parse_sse(blocked.text)[-1]
        self.assertEqual(failure, "workflow_failed")
        self.assertIn("Update and approve Field Mapping", data["message"])
        self.assertIn(f"STEP-002: {reason}", data["message"])
        self.assertIsNone(
            await self.session.scalar(
                select(Artifact.id).where(
                    Artifact.system_id == self.system.id,
                    Artifact.kind == "entity_relationship_design",
                )
            )
        )
        self.assertIsNone(
            await self.session.scalar(
                select(Approval.id).where(
                    Approval.system_id == self.system.id,
                    Approval.gate_key == "data_model",
                )
            )
        )

        self.provider = LifecycleProvider(
            [_agent_result(MappingRevision(design_rationale=reason), "m")]
        )
        repaired = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "revise_data_design",
                "step": "mapping",
                "conversation_id": str(conversation_id),
            },
        )
        self.assertEqual(repaired.status_code, 200, repaired.text)
        self._event_data(repaired, "data_mapping_completed")
        self.assertTrue(
            any(
                reason in message.text
                for request in self.provider.requests
                for message in request.messages
            )
        )
        self.assertEqual(
            parse_sse(repaired.text)[-1][0], "waiting_for_data_mapping_approval"
        )

    async def test_repair_receives_integrity_and_quality_findings_together(self):
        await self._complete_requirements()
        invalid = data_sources_result()
        invalid.output.sources[0].source_references = [str(uuid4())]
        repair = CatalogRevision(sources=data_sources_result().output.sources)
        self.provider = LifecycleProvider(
            [invalid, _agent_result(repair, "p"), mapping_result()]
        )
        rejected = False

        async def review(provider, request, output, **kwargs):
            nonlocal rejected
            if isinstance(output, DataSourceCatalog) and not rejected:
                rejected = True
                raise QualityReviewError(
                    ArtifactQualityReview(
                        coverage=[
                            dict(
                                evidence="Owner not confirmed",
                                candidate_location="SRC-001",
                                status="unsupported",
                                explanation="Ownership is unverified",
                            )
                        ],
                        decision_checks=[],
                        findings=[],
                    )
                )
            return await review_artifact(provider, request, output, **kwargs)

        with patch(
            "core.v1.services.data_design.generation.review_artifact",
            side_effect=review,
        ):
            response = await self.client.post(
                f"/systems/{self.system.id}/agent-stream",
                json={"action": "start_data_design"},
            )
        self.assertEqual(
            parse_sse(response.text)[-1][0], "waiting_for_data_mapping_approval"
        )
        repairs = [
            r
            for r in self.provider.requests
            if r.response_schema is CatalogRevision
            and "Integrity:" in r.messages[-1].text
        ]
        self.assertEqual(len(repairs), 1)
        feedback = repairs[0].messages[-1].text
        self.assertIn("Integrity:", feedback)
        self.assertIn("Quality:", feedback)
        self.assertIn("Owner not confirmed", feedback)

    async def test_focused_mapping_review_blocks_and_repairs_missing_history(self):
        await self._complete_requirements()
        entity = mapping_result().output.target_entities[0]
        entity.fields.append(
            TargetField(
                name="review_history",
                business_meaning="History of review decisions.",
                data_type="json",
                required=False,
            )
        )
        repair = MappingRevision(target_entities=[entity])
        self.provider = LifecycleProvider(
            [data_sources_result(), mapping_result(), _agent_result(repair, "p")]
        )
        blocked = False
        mapping_focus = render_prompt(
            "data_design/generation_messages", "data_mapping_review_focus"
        )

        async def review(provider, request, output, **kwargs):
            nonlocal blocked
            focused = kwargs.get("focus") == mapping_focus
            if isinstance(output, MappingFeasibilityDesign) and focused and not blocked:
                blocked = True
                raise QualityReviewError(
                    ArtifactQualityReview(
                        coverage=[
                            dict(
                                evidence="Persist review history",
                                candidate_location="target_entities",
                                status="missing",
                                explanation="Review decision history is absent",
                            )
                        ],
                        decision_checks=[],
                        findings=[],
                    )
                )
            return await review_artifact(provider, request, output, **kwargs)

        with patch(
            "core.v1.services.data_design.generation.review_artifact",
            side_effect=review,
        ):
            response = await self.client.post(
                f"/systems/{self.system.id}/agent-stream",
                json={"action": "start_data_design"},
            )
        self.assertEqual(
            parse_sse(response.text)[-1][0], "waiting_for_data_mapping_approval"
        )
        repairs = [
            r
            for r in self.provider.requests
            if r.response_schema is MappingRevision
            and "Review decision history is absent" in r.messages[-1].text
        ]
        self.assertEqual(len(repairs), 1)
        self.assertIn("Review decision history is absent", repairs[0].messages[-1].text)

    async def _complete_requirements(self, *, source_ready: bool = False) -> UUID:
        await self.approve_context(lambda package_id: [requirements_result(package_id)])
        self.grant_roles(RoleKey.BUSINESS_OWNER, RoleKey.QA_LEAD)
        await self.session.commit()
        started = self.requirements_started_response
        requirement = self._event_data(started, "requirements_completed")
        conversation_id = UUID(str(requirement["conversation_id"]))
        requirement_id = UUID(str(requirement["requirement_baseline_artifact_id"]))
        self.requirement_baseline_id = requirement_id
        if source_ready:
            await self._upload_source_document("excluded.md", "Leave out this source.")
        completed = await self.decide(
            conversation_id, "decide_requirements", requirement_id
        )
        self.assertEqual(completed.status_code, 200, completed.text)
        self.assertEqual(
            parse_sse(completed.text)[-1][0],
            "waiting_for_data_sources",
        )
        await self._upload_source_document(
            "data-readiness.md",
            "Lead and application source fields are available for assessment.",
        )
        return conversation_id

    async def test_new_design_conversation_keeps_explicit_source_selection(self):
        await self._complete_requirements()
        selected = await self._upload_source_document("chosen.md", "Lead records.")
        self.provider = LifecycleProvider([data_sources_result(), mapping_result()])
        started = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "start_data_design",
                "source_artifact_ids": [str(selected)],
            },
        )
        self._event_data(started, "data_mapping_completed")
        for request in self.provider.requests:
            names = {source.display_name for source in request.sources}
            self.assertIn("chosen.md", names)
            self.assertNotIn("data-readiness.md", names)

    async def test_selected_files_start_mapping_on_the_same_lifecycle(self) -> None:
        conversation_id = await self._complete_requirements(source_ready=True)
        selected_id = await self._upload_source_document(
            "selected.md", "Use this file to identify Lead fields."
        )
        self.provider = LifecycleProvider(
            [
                data_sources_result(),
                mapping_result(),
                flow_result(self.requirement_baseline_id),
            ]
        )

        resumed = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "start_data_design",
                "conversation_id": str(conversation_id),
                "source_artifact_ids": [str(selected_id)],
            },
        )

        self.assertEqual(resumed.status_code, 200, resumed.text)
        source = self._event_data(resumed, "data_sources_completed")
        mapping = self._event_data(resumed, "data_mapping_completed")
        self.assertEqual(source["conversation_id"], str(conversation_id))
        self.assertEqual(mapping["conversation_id"], str(conversation_id))
        self.assertEqual(
            parse_sse(resumed.text)[-1][0],
            "waiting_for_data_mapping_approval",
        )
        self.app.include_router(lifecycle_router, prefix="/systems")
        lifecycle = await self.client.get(f"/systems/{self.system.id}/lifecycle")
        self.assertEqual(lifecycle.status_code, 200, lifecycle.text)
        self.assertEqual(
            lifecycle.json()["artifacts"]["data_source_catalog"]["source_artifact_ids"],
            [str(selected_id)],
        )
        self.assertTrue(
            any(
                name == "workflow_progress" and event.get("stage") == "data_mapping"
                for name, event in parse_sse(resumed.text)
            )
        )
        await self._upload_source_document("unselected.md", "No effect on this review.")
        approved = await self._decide_data(
            conversation_id, "mapping", mapping["data_design_artifact_id"]
        )
        self._event_data(approved, "data_flow_completed")
        for request in self.provider.requests:
            names = {item.display_name for item in request.sources}
            self.assertIn("selected.md", names)
            self.assertTrue(
                names.isdisjoint({"excluded.md", "data-readiness.md", "unselected.md"})
            )

    async def _upload_source_document(self, filename: str, content: str) -> UUID:
        category = await self.session.scalar(
            select(SourceCategory).where(
                SourceCategory.category_key == "general_document"
            )
        )
        assert category is not None
        artifact = Artifact(
            system_id=self.system.id,
            introduced_in_version_id=self.system.working_version_id,
            source_category_id=category.id,
            created_by_id=self.principal.user_id,
            kind="source_document",
            ingestion_method="upload",
            original_filename=filename,
            media_type="text/markdown",
            file_extension=".md",
            scan_status=ArtifactScanStatus.CLEAN,
            extraction_status=ArtifactExtractionStatus.PENDING,
            artifact_revision=1,
            classification=ArtifactClassification.INTERNAL,
            uploaded_at=datetime.now(UTC),
        )
        self.session.add(artifact)
        await self.session.flush()
        data = content.encode()
        object_id = uuid4()
        object_key = f"memory/{object_id}"
        self.storage.values[object_key] = data
        self.session.add(
            ArtifactObject(
                id=object_id,
                artifact_id=artifact.id,
                container_name="memory",
                object_key=object_key,
                blob_version_id=uuid4().hex,
                checksum_sha256=hashlib.sha256(data).hexdigest(),
                content_type="text/markdown",
                size_bytes=len(data),
                storage_status=ArtifactStorageStatus.AVAILABLE,
                created_at=datetime.now(UTC),
            )
        )
        await self.session.commit()
        return artifact.id

    async def test_requirement_revision_preserves_review_history_and_restarts_mapping(
        self,
    ):
        thread = await self._complete_requirements()
        selected = await self._upload_source_document(
            "approved.md", "Selected lead fields."
        )
        self.provider = LifecycleProvider(
            [
                data_sources_result(),
                mapping_result(),
                flow_result(self.requirement_baseline_id),
            ]
        )
        project = f"/systems/{self.system.id}"
        stream = f"{project}/agent-stream"
        generated = await self.client.post(
            stream,
            json={
                "action": "start_data_design",
                "conversation_id": str(thread),
                "source_artifact_ids": [str(selected)],
            },
        )
        mapping = UUID(
            self._event_data(generated, "data_mapping_completed")[
                "data_design_artifact_id"
            ]
        )
        await self._decide_data(thread, "mapping", mapping)
        self.app.include_router(lifecycle_router, prefix="/systems")
        draft = f"{project}/requirements/{self.requirement_baseline_id}/working-draft"
        patch = await self.client.put(
            f"{draft}/items/REQ-001",
            json={
                "title": "Record advisor decisions",
                "priority": "must",
                "description": (
                    "As an advisor, I want to record my decision, "
                    "so that the team can act on it."
                ),
            },
        )
        self.assertEqual(patch.status_code, 200, patch.text)
        submitted = await self.client.post(
            f"{draft}/submit", json={"change_ids": [patch.json()["change_id"]]}
        )
        self.assertEqual(submitted.status_code, 202, submitted.text)
        review_thread = submitted.json()["conversation_id"]
        result = await self.client.post(
            stream,
            json={"action": "start_requirements", "conversation_id": review_thread},
        )
        revised = UUID(
            self._event_data(result, "requirements_completed")[
                "requirement_baseline_artifact_id"
            ]
        )
        self.provider = LifecycleProvider([data_sources_result(), mapping_result()])
        resumed = await self.decide(review_thread, "decide_requirements", revised)
        self.assertEqual(
            parse_sse(resumed.text)[-1][0],
            "waiting_for_data_mapping_approval",
            resumed.text,
        )
        new_mapping = self._event_data(resumed, "data_mapping_completed")[
            "data_design_artifact_id"
        ]
        self.assertNotEqual(new_mapping, str(mapping))
        saved = await self.session.scalar(
            select(Approval).where(
                Approval.subject_id == mapping,
                Approval.superseded_by_id.is_(None),
            )
        )
        self.assertEqual(saved.status, "approved")
        self.assertIsNotNone(saved.invalidated_at)
        lifecycle = (await self.client.get(f"{project}/lifecycle")).json()
        self.assertEqual(
            lifecycle["artifacts"]["data_source_catalog"]["source_artifact_ids"],
            [str(selected)],
        )

    async def test_chat_rename_keeps_approved_mapping_and_signed_evidence(self):
        thread = await self._complete_requirements()
        endpoint = f"/systems/{self.system.id}/agent-stream"
        self.provider = LifecycleProvider(
            [
                data_sources_result(),
                mapping_result(),
                flow_result(self.requirement_baseline_id),
            ]
        )
        started = await self.client.post(
            endpoint,
            json={"action": "start_data_design", "conversation_id": str(thread)},
        )
        mapping = self._event_data(started, "data_mapping_completed")[
            "data_design_artifact_id"
        ]
        reached = await self._decide_data(thread, "mapping", mapping)
        self._event_data(reached, "data_flow_completed")
        version = self.system.working_version_id
        before = await load_lifecycle_summary(
            self.session, self.system.id, version, "data_design"
        )
        self.provider = LifecycleProvider([])
        response = await self.client.post(
            endpoint,
            json={
                "action": "chat",
                "view_key": "project-conversation:data_mapping_feasibility",
                "section_kind": "data_mapping_feasibility",
                "stage_key": "data_design",
                "message": (
                    "Consent-based lead contact.  rename this to "
                    "Lead contact with consent"
                ),
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        event = self._event_data(response, "chat_completed")
        reply = await self.session.get(Message, UUID(event["chat_message_id"]))
        self.assertEqual(
            reply.body,
            "Renamed REQ-001 to “Lead contact with consent”. "
            "No downstream updates needed.",
        )
        self.assertIsNone(reply.change_run_id)
        self.assertIsNone(reply.requirement_change)
        self.assertFalse(self.provider.requests)
        after = await load_lifecycle_summary(
            self.session, self.system.id, version, "data_design"
        )
        before["artifacts"]["requirement_baseline"]["requirement_titles"]["REQ-001"] = (
            "Lead contact with consent"
        )
        self.assertEqual(after["artifacts"], before["artifacts"])
        self.assertEqual(self.system.current_stage, "data_design")
        signed = await self.session.scalar(
            select(ArtifactObject).where(
                ArtifactObject.artifact_id == self.requirement_baseline_id
            )
        )
        raw = await ArtifactEvidenceService.read_verified(self.storage, signed)
        self.assertIn("## REQ-001 · Consent-based lead contact", raw.decode())

    async def test_chat_adds_requirement_then_refreshes_mapping_and_pauses_for_reviewer(
        self,
    ):
        thread = await self._complete_requirements()
        original = self.requirement_baseline_id
        stream = f"/systems/{self.system.id}/agent-stream"
        self.provider = LifecycleProvider(
            [
                data_sources_result(),
                mapping_result(),
                flow_result(original),
                model_result(),
            ]
        )
        mapping = await self.client.post(
            stream, json={"action": "start_data_design", "conversation_id": str(thread)}
        )
        old_mapping = UUID(
            self._event_data(mapping, "data_mapping_completed")[
                "data_design_artifact_id"
            ]
        )
        flowed = await self._decide_data(thread, "mapping", old_mapping)
        old_flow = UUID(
            self._event_data(flowed, "data_flow_completed")["data_design_artifact_id"]
        )
        modeled = await self._decide_data(thread, "flow", old_flow)
        self._event_data(modeled, "data_model_completed")

        # Existing projects retain their policy. Opt out of mapping review and
        # name a project Reviewer (without owner privileges) for Data flow.
        admin = self.principal
        identity = uuid4().hex
        reviewer = await AccessService.add_workspace_member(
            self.session,
            admin,
            WorkspaceMemberCreateRequest(
                password="Workspace test password!42",
                tenant_id="requirement-addition-test",
                object_id=identity,
                email=f"reviewer-{identity}@example.com",
                role_key=RoleKey.REVIEWER,
            ),
            uuid4(),
        )
        await AccessService.add_system_member(
            self.session,
            admin,
            self.system.id,
            SystemMemberCreateRequest(
                user_id=reviewer.user_id, role_key=RoleKey.REVIEWER
            ),
            uuid4(),
        )
        await SystemService.update(
            self.session,
            admin,
            self.system.id,
            SystemUpdateRequest(
                review_gates={"data_mapping": False},
                review_gate_approvers={"data_flow": reviewer.user_id},
            ),
            uuid4(),
        )

        rule = "Show advisors why a contact was blocked."
        proposal = GroundedChatOutput(
            answer="I’ll add a rule for showing the reason for blocked contact.",
            evidence_basis="conversation",
            change_intent="apply",
            requirement_change=RequirementChangeProposalOutput(
                requirement_id="NEW", change=rule
            ),
        )
        self.provider = LifecycleProvider([_agent_result(proposal, "c")])
        chat = await self.client.post(
            stream,
            json={
                "action": "chat",
                "stage_key": "data_design",
                "view_key": PROJECT_CONVERSATION_VIEW_KEY,
                "message": f"Add a new requirement. {rule}",
            },
        )
        reply = await self.session.get(
            Message, UUID(self._event_data(chat, "chat_completed")["chat_message_id"])
        )
        self.assertEqual(reply.body, "I’ll add this requirement.")
        self.assertIsNotNone(reply.change_run_id)
        self.assertIn(
            "data_mapping_feasibility", reply.requirement_change["affected_kinds"]
        )
        self.assertNotIn("context_package", reply.requirement_change["affected_kinds"])
        run = await self.session.get(AgentRun, reply.change_run_id)
        context_id = await self.session.scalar(
            select(Artifact.id).where(
                Artifact.system_id == self.system.id, Artifact.kind == "context_package"
            )
        )
        generated = requirements_result(context_id).output.requirements[0]
        new_story = generated.model_copy(
            update={
                "requirement_id": "REQ-002",
                "title": "Explain blocked contact",
                "description": (
                    "As an advisor, I want to see the reason for a blocked contact, "
                    "so that I know why it was blocked."
                ),
                "acceptance_scenarios": [
                    case.model_copy(
                        update={
                            "scenario_id": case.scenario_id.replace(
                                "REQ-001", "REQ-002"
                            )
                        }
                    )
                    for case in generated.acceptance_scenarios
                ],
            }
        )
        addition = RequirementAddition(requirement=new_story, covered_by=[])
        self.provider = LifecycleProvider([_agent_result(addition, "n")])
        self.assertEqual(run.status, "queued")
        worker = AgentRunWorker(
            database,
            self.graph,
            lambda: None,
            self.storage,
            worker_id="test-add-requirement",
            lease_seconds=120,
            poll_seconds=1,
        )
        with (
            patch.object(worker, "_record_event", new_callable=AsyncMock) as emit,
            patch.object(worker, "_complete", new_callable=AsyncMock) as complete,
        ):
            await worker.execute_claimed(self.session, run, admin, self.provider)
        events = {call.args[1]: call.args[2] for call in emit.await_args_list}
        self.assertNotIn("workflow_failed", events, events)
        self.assertIn("waiting_for_requirements_approval", events)
        complete.assert_awaited_once_with(run.id, waiting=True)
        self.assertEqual(len(self.provider.requests), 1)
        self.assertIn("REQ-002", self.provider.requests[0].messages[-1].text)
        revised = UUID(
            events["requirements_completed"]["requirement_baseline_artifact_id"]
        )

        async def saved_text(artifact_id):
            obj = await self.session.scalar(
                select(ArtifactObject).where(ArtifactObject.artifact_id == artifact_id)
            )
            return (
                await ArtifactEvidenceService.read_verified(self.storage, obj)
            ).decode()

        before, after = await saved_text(original), await saved_text(revised)
        start, finish = after.index("## REQ-002 ·"), after.index("## Assumptions")
        self.assertEqual(after[:start] + after[finish:], before)
        self.assertIn("Conversation change request |", after[start:finish])
        original_mapping = await self.session.scalar(
            select(Approval).where(
                Approval.subject_id == old_mapping, Approval.superseded_by_id.is_(None)
            )
        )
        self.assertIsNone(original_mapping.invalidated_at)
        self.assertEqual(original_mapping.status, "approved")

        new_mapping = mapping_result()
        new_mapping.output.mappings[0].requirement_ids.append("REQ-002")
        new_mapping.output.feature_feasibility.append(
            new_mapping.output.feature_feasibility[0].model_copy(
                update={
                    "requirement_id": "REQ-002",
                    "feature": "Explain blocked contact",
                }
            )
        )
        new_flow = flow_result(revised)
        new_flow.output.steps[-1].requirement_ids.append("REQ-002")
        new_flow.output.scenario_paths.extend(
            ScenarioPath(
                scenario_id=case.scenario_id,
                trigger_step_id="STEP-001",
                result_step_ids=["STEP-002"],
            )
            for case in new_story.acceptance_scenarios
        )
        new_flow.output.workflows.extend(
            new_flow.output.workflows[0].model_copy(
                update={"label": case.scenario_id, "scenario_ids": [case.scenario_id]}
            )
            for case in new_story.acceptance_scenarios
        )
        self.provider = LifecycleProvider(
            [
                _agent_result(
                    MappingRevision(
                        mappings=new_mapping.output.mappings,
                        feature_feasibility=[
                            new_mapping.output.feature_feasibility[-1]
                        ],
                    ),
                    "m",
                ),
                _agent_result(
                    DataFlowRevision(
                        steps=new_flow.output.steps,
                        remove_step_ids=[],
                        scenario_paths=new_flow.output.scenario_paths,
                        workflows=new_flow.output.workflows,
                    ),
                    "f",
                ),
            ]
        )
        resumed = await self.decide(run.conversation_id, "decide_requirements", revised)
        self.assertEqual(
            parse_sse(resumed.text)[-1][0],
            "waiting_for_data_flow_approval",
            resumed.text,
        )
        self.assertNotIn(
            "waiting_for_data_mapping_approval", dict(parse_sse(resumed.text))
        )
        fresh_mapping = UUID(
            self._event_data(resumed, "data_mapping_completed")[
                "data_design_artifact_id"
            ]
        )
        fresh_flow = UUID(
            self._event_data(resumed, "data_flow_completed")["data_design_artifact_id"]
        )
        self.assertNotEqual(fresh_mapping, old_mapping)
        self.assertNotEqual(fresh_flow, old_flow)
        await self.session.refresh(original_mapping)
        self.assertIsNotNone(original_mapping.invalidated_at)
        approved_by_policy = await self.session.scalar(
            select(Approval).where(
                Approval.subject_id == fresh_mapping,
                Approval.superseded_by_id.is_(None),
            )
        )
        self.assertEqual(approved_by_policy.status, "approved")
        self.assertTrue(approved_by_policy.review_optional)
        self.assertIsNone(approved_by_policy.approver_id)
        context = await self.session.scalar(
            select(Artifact.id).where(
                Artifact.system_id == self.system.id, Artifact.kind == "context_package"
            )
        )
        context_review = await self.session.scalar(
            select(Approval).where(Approval.subject_id == context)
        )
        self.assertIsNone(context_review.invalidated_at)

        review_thread = run.conversation_id
        other_reviewer = await AccessService.add_workspace_member(
            self.session,
            admin,
            WorkspaceMemberCreateRequest(
                tenant_id="requirement-addition-test",
                object_id=uuid4().hex,
                email=f"other-{identity}@example.com",
                password="Workspace test password!42",
                role_key=RoleKey.REVIEWER,
            ),
            uuid4(),
        )
        await AccessService.add_system_member(
            self.session,
            admin,
            self.system.id,
            SystemMemberCreateRequest(
                user_id=other_reviewer.user_id, role_key=RoleKey.REVIEWER
            ),
            uuid4(),
        )
        self.principal = admin.model_copy(
            update={
                "user_id": other_reviewer.user_id,
                "workspace_role": RoleKey.REVIEWER,
                "is_workspace_admin": False,
            }
        )
        rejected = await self._decide_data(review_thread, "flow", fresh_flow)
        self.assertEqual(rejected.status_code, 403, rejected.text)
        self.principal = admin.model_copy(
            update={
                "user_id": reviewer.user_id,
                "workspace_role": RoleKey.REVIEWER,
                "is_workspace_admin": False,
            }
        )
        await self.session.refresh(self.system)
        accepted = await self._decide_data(review_thread, "flow", fresh_flow)
        self.assertEqual(
            parse_sse(accepted.text)[-1][0],
            "waiting_for_data_model_approval",
            accepted.text,
        )
        decision = await self.session.scalar(
            select(Approval).where(
                Approval.subject_id == fresh_flow, Approval.superseded_by_id.is_(None)
            )
        )
        self.assertEqual(decision.approver_id, reviewer.user_id)

    async def _decide_data(self, conversation_id, step, artifact_id):
        return await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "decide_data_design",
                "conversation_id": str(conversation_id),
                "step": step,
                "artifact_id": str(artifact_id),
                "decision": "approve",
            },
        )

    async def test_only_the_data_flow_gate_can_be_turned_off(self):
        thread = await self._complete_requirements()
        await SystemService.update(
            self.session,
            self.principal,
            self.system.id,
            SystemUpdateRequest(review_gates={"data_flow": False}),
            uuid4(),
        )
        self.provider = LifecycleProvider(
            [
                data_sources_result(),
                mapping_result(),
                flow_result(self.requirement_baseline_id),
                model_result(),
            ]
        )
        started = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "start_data_design",
                "conversation_id": str(thread),
            },
        )
        self.assertEqual(
            parse_sse(started.text)[-1][0], "waiting_for_data_mapping_approval"
        )
        mapping = self._event_data(started, "data_mapping_completed")[
            "data_design_artifact_id"
        ]
        result = await self._decide_data(thread, "mapping", mapping)
        self.assertEqual(
            parse_sse(result.text)[-1][0],
            "waiting_for_data_model_approval",
            result.text,
        )
        flow = self._event_data(result, "data_flow_completed")[
            "data_design_artifact_id"
        ]
        approval = await self.session.scalar(
            select(Approval).where(
                Approval.subject_id == UUID(flow),
                Approval.superseded_by_id.is_(None),
            )
        )
        self.assertTrue(approval.review_optional)
        self.assertEqual(approval.status, "approved")
        self.assertIsNone(approval.approver_id)

    async def test_er_question_draft_exposes_gate_before_queuing_approval(self):
        thread = await self._complete_requirements()
        model = model_result()
        model.output.unresolved_questions.append(
            "How long should the workspace retain consent history?"
        )
        self.provider = LifecycleProvider(
            [
                data_sources_result(),
                mapping_result(),
                flow_result(self.requirement_baseline_id),
                model,
            ]
        )
        started = await self._stream(
            {"action": "start_data_design", "conversation_id": str(thread)}
        )
        mapping = self._event_data(started, "data_mapping_completed")[
            "data_design_artifact_id"
        ]
        waiting = await self._decide_data(thread, "mapping", mapping)
        flow = self._event_data(waiting, "data_flow_completed")[
            "data_design_artifact_id"
        ]
        waiting = await self._decide_data(thread, "flow", flow)
        model_id = self._event_data(waiting, "data_model_completed")[
            "data_design_artifact_id"
        ]
        self.assertIn(MODEL_QUESTIONS_PENDING, waiting.text)
        approval = await self.session.scalar(
            select(Approval).where(Approval.subject_id == UUID(model_id))
        )
        self.assertEqual(approval.scope_text, MODEL_QUESTIONS_PENDING)
        versions = await load_review_versions(
            self.session,
            self.system.id,
            approval.system_version_id,
            "entity_relationship_design",
        )
        self.assertTrue(versions[0]["requires_er_answers"])
        command = DecideDataDesignAction(
            action="decide_data_design",
            conversation_id=thread,
            step="model",
            artifact_id=UUID(model_id),
            decision="approve",
        )
        with self.assertRaisesRegex(ConflictError, ER_ANSWERS_REQUIRED):
            await AgentRunService.submit(
                self.session, self.principal, self.system.id, command, uuid4()
            )
        runs = select(AgentRun).where(AgentRun.conversation_id == thread)
        self.assertIsNone(await self.session.scalar(runs))
        queued = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            command.model_copy(
                update={
                    "decision": ContextDecision.REQUEST_CHANGES,
                    "comment": "Apply the saved answers.",
                    "revise_after_request": True,
                }
            ),
            uuid4(),
        )
        self.assertEqual(queued.status, "queued")

    async def test_flow_answer_queues_revision_and_flags_linked_approved_mapping(self):
        thread = await self._complete_requirements()
        endpoint = f"/systems/{self.system.id}/agent-stream"
        flow = flow_result(self.requirement_baseline_id)
        question = "When should the contact permission expire?"
        flow.output.unresolved_questions = [question]
        self.provider = LifecycleProvider(
            [data_sources_result(), mapping_result(), flow]
        )
        started = await self.client.post(
            endpoint,
            json={"action": "start_data_design", "conversation_id": str(thread)},
        )
        mapping = self._event_data(started, "data_mapping_completed")[
            "data_design_artifact_id"
        ]
        reached = await self._decide_data(thread, "mapping", mapping)
        artifact = self._event_data(reached, "data_flow_completed")[
            "data_design_artifact_id"
        ]
        change = StageChangeOutput(
            kind="data_mapping_feasibility",
            change="Check the permission expiry when reading the consent field.",
        )
        self.provider = LifecycleProvider(
            [
                _agent_result(
                    SavedAnswerAssessment(
                        answer="The decision changes the expiry check.",
                        evidence_basis="conversation",
                        effect="update",
                        related_changes=[change, change],
                    ),
                    "c",
                )
            ]
        )
        reply = await self.client.post(
            endpoint,
            json={
                "action": "chat",
                "view_key": "project-conversation:data_flow_design",
                "section_kind": "data_flow_design",
                "stage_key": "data_design",
                "review_intent": "answer",
                "review_artifact_id": artifact,
                "message": (
                    f"Question 1 · Data flow version 1\n{question}"
                    "\n\nDiscussion:\nAfter 30 minutes."
                ),
            },
        )
        event = self._event_data(reply, "chat_completed")
        message = await self.session.get(Message, UUID(event["chat_message_id"]))
        self.assertIsNotNone(message.change_run_id, message.body)
        run = await self.session.get(AgentRun, message.change_run_id)
        self.assertEqual(run.request_payload["artifact_id"], artifact)
        self.assertIn("30 minutes", run.request_payload["comment"])
        self.assertIn("Change requested for Field mapping", message.body)
        requests = await self.session.scalars(
            select(ArtifactChangeRequest.comment).where(
                ArtifactChangeRequest.artifact_id == UUID(mapping)
            )
        )
        self.assertEqual(list(requests), [change.change])

    async def test_requirements_chat_checks_the_target_diagrams_approval(self):
        thread = await self._complete_requirements()
        endpoint = f"/systems/{self.system.id}/agent-stream"
        self.provider = LifecycleProvider(
            [
                data_sources_result(),
                mapping_result(),
                flow_result(self.requirement_baseline_id),
                model_result(),
            ]
        )
        started = await self.client.post(
            endpoint,
            json={"action": "start_data_design", "conversation_id": str(thread)},
        )
        mapping = self._event_data(started, "data_mapping_completed")[
            "data_design_artifact_id"
        ]
        reached = await self._decide_data(thread, "mapping", mapping)
        flow = self._event_data(reached, "data_flow_completed")[
            "data_design_artifact_id"
        ]
        approved = await self._decide_data(thread, "flow", flow)
        self._event_data(approved, "data_model_completed")
        reply = await self._rename_flow_from_requirements()
        self.assertEqual(
            reply.body,
            "Data flow Version 1 is already approved. I left the diagram unchanged.",
        )
        self.assertIsNone(reply.change_run_id)
        self.assertIsNone(reply.stage_change)
        self.assertIsNone(
            await self.session.scalar(
                select(ArtifactChangeRequest).where(
                    ArtifactChangeRequest.artifact_id == UUID(flow)
                )
            )
        )

    async def test_er_chat_reopens_and_revises_approved_er_diagram(self):
        thread = await self._complete_requirements()
        endpoint = f"/systems/{self.system.id}/agent-stream"
        self.provider = LifecycleProvider(
            [
                data_sources_result(),
                mapping_result(),
                flow_result(self.requirement_baseline_id),
                model_result(),
            ]
        )
        started = await self.client.post(
            endpoint,
            json={"action": "start_data_design", "conversation_id": str(thread)},
        )
        mapping = self._event_data(started, "data_mapping_completed")[
            "data_design_artifact_id"
        ]
        reached = await self._decide_data(thread, "mapping", mapping)
        flow = self._event_data(reached, "data_flow_completed")[
            "data_design_artifact_id"
        ]
        model_stream = await self._decide_data(thread, "flow", flow)
        model = self._event_data(model_stream, "data_model_completed")[
            "data_design_artifact_id"
        ]
        await self._decide_data(thread, "model", model)
        change = 'use "id" as the term for primary key in each table'
        self.provider = LifecycleProvider(
            [
                _agent_result(
                    GroundedChatOutput(
                        answer="I can update the primary key naming.",
                        evidence_basis="conversation",
                        change_intent="apply",
                        stage_change=StageChangeOutput(
                            kind="entity_relationship_design", change=change
                        ),
                    ),
                    "er-change",
                )
            ]
        )
        response = await self.client.post(
            endpoint,
            json={
                "action": "chat",
                "view_key": "project-conversation:entity_relationship_design",
                "section_kind": "entity_relationship_design",
                "stage_key": "data_design",
                "message": change,
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        event = self._event_data(response, "chat_completed")
        reply = await self.session.get(Message, UUID(event["chat_message_id"]))
        self.assertEqual(
            reply.body,
            "I reopened ER diagram Version 1 and started preparing "
            "a revised ER diagram for your review.",
        )
        self.assertIsNotNone(reply.change_run_id)
        queued = await self.session.get(AgentRun, reply.change_run_id)
        self.assertIsNotNone(queued)
        self.assertEqual(queued.action, "revise_data_design")
        self.assertEqual(queued.request_payload["step"], "model")

    async def _rename_flow_from_requirements(self):
        rename = (
            'Rename "Display Candidate Lead Results List" to '
            '"Display Candidate Search Results" without modifying any existing '
            "business logic or workflow connections."
        )
        self.provider = LifecycleProvider(
            [
                _agent_result(
                    GroundedChatOutput(
                        answer="I can rename the step.",
                        evidence_basis="conversation",
                        change_intent="apply",
                        stage_change=StageChangeOutput(
                            kind="data_flow_design", change=rename
                        ),
                    ),
                    "c",
                )
            ]
        )
        response = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "chat",
                "view_key": "project-conversation:requirement_baseline",
                "section_kind": "requirement_baseline",
                "stage_key": "requirements",
                "message": rename,
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        event = self._event_data(response, "chat_completed")
        return await self.session.get(Message, UUID(event["chat_message_id"]))

    async def test_chat_revises_pending_data_flow_with_one_send(self):
        thread = await self._complete_requirements()
        endpoint = f"/systems/{self.system.id}/agent-stream"
        self.provider = LifecycleProvider(
            [
                data_sources_result(),
                mapping_result(),
                flow_result(self.requirement_baseline_id),
            ]
        )
        started = await self.client.post(
            endpoint,
            json={
                "action": "start_data_design",
                "conversation_id": str(thread),
            },
        )
        mapping = self._event_data(started, "data_mapping_completed")[
            "data_design_artifact_id"
        ]
        reached = await self._decide_data(thread, "mapping", mapping)
        flow = self._event_data(reached, "data_flow_completed")[
            "data_design_artifact_id"
        ]
        self.provider = LifecycleProvider(
            [
                _agent_result(
                    GroundedChatOutput(
                        answer="I can revise Data Flow.",
                        evidence_basis="conversation",
                        change_intent="apply",
                        stage_change=StageChangeOutput(
                            kind="data_flow_design",
                            change="Record an audit entry when a consent read fails.",
                        ),
                    ),
                    "c",
                )
            ]
        )
        instructions = (
            "Hey, regenerate the Data Flow as a new version using all approved "
            "business requirements, original documents, technical design, "
            "data sources and field mappings.\n\n"
            "Do not change the approved requirements.\n"
            "Record an audit entry when a consent read fails.\n"
            + "".join(f"Show the hold outcome for case {n}.\n" for n in range(320))
            + "Show who can resume the final review."
        )
        reply = await self.client.post(
            endpoint,
            json={
                "action": "chat",
                "view_key": "project-conversation:data_flow_design",
                "section_kind": "data_flow_design",
                "stage_key": "data_design",
                "message": instructions,
            },
        )
        self.assertEqual(reply.status_code, 200, reply.text)
        event = self._event_data(reply, "chat_completed")
        message = await self.session.get(Message, UUID(event["chat_message_id"]))
        self.assertIsNotNone(message.change_run_id, message.body)
        run = await self.session.get(AgentRun, message.change_run_id)
        self.assertEqual(run.request_payload["artifact_id"], flow)
        self.assertEqual(run.request_payload["step"], "flow")
        self.assertEqual(run.request_payload["decision"], "request_changes")
        draft_result = flow_result(self.requirement_baseline_id)
        workflows = draft_result.output.workflows
        assert workflows
        workflows[0] = workflows[0].model_copy(
            update={"label": "Review lead eligibility", "scenario_ids": []}
        )
        draft_result.output.workflows = []
        self.provider = LifecycleProvider(
            [
                _agent_result(
                    DataFlowRevision(steps=[], remove_step_ids=[], workflows=[]), "f"
                ),
                _agent_result(DataFlowRevision(steps=[], remove_step_ids=[]), "n"),
                _agent_result(
                    DataFlowRevision(steps=[], remove_step_ids=[], workflows=workflows),
                    "r",
                ),
            ]
        )
        with patch(
            "core.v1.services.data_design.generation.review_artifact",
            wraps=review_artifact,
        ) as review:
            revised = await self.client.post(endpoint, json=run.request_payload)
        self.assertEqual(
            parse_sse(revised.text)[-1][0],
            "waiting_for_data_flow_approval",
            revised.text,
        )
        newer = self._event_data(revised, "data_flow_completed")[
            "data_design_artifact_id"
        ]
        self.assertNotEqual(newer, flow)
        draft, repair, retry = [
            request
            for request in self.provider.requests
            if request.response_schema is DataFlowRevision
        ]
        self.assertIn("Return selectable workflows", repair.messages[-1].text)
        self.assertEqual(retry.messages[:-1], repair.messages)
        self.assertIn("Revise the affected design", retry.messages[-1].text)
        obj = await self.session.scalar(
            select(ArtifactObject).where(ArtifactObject.artifact_id == UUID(newer))
        )
        saved = DataFlowDesign.model_validate_json(
            await ArtifactEvidenceService.read_verified(self.storage, obj)
        )
        self.assertEqual(saved.steps, draft_result.output.steps)
        self.assertEqual(saved.workflows, [workflows[0], workflows[-1]])
        self.assertTrue(all(not v.scenario_ids for v in saved.workflows))
        self.assertEqual(
            review.await_args.kwargs["required_coverage_ids"],
            {"REQ-001", *(f"REQ-001-SC-{n:02d}" for n in range(1, 5))},
        )
        self.assertFalse(
            any(r.response_schema is DataFlowDesign for r in self.provider.requests)
        )
        self.assertIn(
            instructions,
            "\n".join(item.text for item in draft.messages),
        )
        rename = await self._rename_flow_from_requirements()
        self.assertIsNotNone(rename.change_run_id, rename.body)
        revision = await self.session.get(AgentRun, rename.change_run_id)
        self.assertEqual(revision.request_payload["artifact_id"], newer)
        self.assertEqual(revision.request_payload["step"], "flow")

    async def test_chat_renames_approved_er_field_through_linked_reviews(self):
        thread = await self._complete_requirements()
        endpoint = f"/systems/{self.system.id}/agent-stream"
        self.provider = LifecycleProvider(
            [
                data_sources_result(),
                mapping_result(),
                flow_result(self.requirement_baseline_id),
                model_result(),
                _agent_result(azure_architecture(), "a"),
            ]
        )
        response = await self.client.post(
            endpoint,
            json={"action": "start_data_design", "conversation_id": str(thread)},
        )
        for step in ("mapping", "flow", "model"):
            artifact_id = self._event_data(response, f"data_{step}_completed")[
                "data_design_artifact_id"
            ]
            response = await self._decide_data(thread, step, artifact_id)
        self.assertEqual(
            parse_sse(response.text)[-1][0], "waiting_for_architecture_approval"
        )
        self.provider = LifecycleProvider([])
        self.session.autoflush = False
        reply = await self.client.post(
            endpoint,
            json={
                "action": "chat",
                "view_key": "project-conversation",
                "section_kind": "entity_relationship_design",
                "stage_key": "data_design",
                "message": "in er diagram rename  consent_status to consent_id",
            },
        )
        event = self._event_data(reply, "chat_completed")
        message = await self.session.get(Message, UUID(event["chat_message_id"]))
        self.assertIsNotNone(message.change_run_id, message.body)
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, "data_design")
        run = await self.session.get(AgentRun, message.change_run_id)
        worker = AgentRunWorker(
            database,
            self.graph,
            lambda: None,
            self.storage,
            worker_id="test-rename",
            lease_seconds=120,
            poll_seconds=1,
        )
        with (
            patch.object(worker, "_record_event", new_callable=AsyncMock) as emit,
            patch.object(worker, "_complete", new_callable=AsyncMock),
        ):
            await worker.execute_claimed(
                self.session, run, self.principal, self.provider
            )
        events = {call.args[1]: call.args[2] for call in emit.await_args_list}
        self.assertIn("waiting_for_data_mapping_approval", events, events)
        mapping_id = events["data_mapping_completed"]["data_design_artifact_id"]
        flow = await self._decide_data(thread, "mapping", mapping_id)
        flow_id = self._event_data(flow, "data_flow_completed")[
            "data_design_artifact_id"
        ]
        model = await self._decide_data(thread, "flow", flow_id)
        new_id = self._event_data(model, "data_model_completed")[
            "data_design_artifact_id"
        ]
        self.assertNotEqual(new_id, artifact_id)
        for saved_id, schema in (
            (mapping_id, MappingFeasibilityDesign),
            (artifact_id, EntityRelationshipDesign),
            (new_id, EntityRelationshipDesign),
        ):
            obj = await self.session.scalar(
                select(ArtifactObject).where(
                    ArtifactObject.artifact_id == UUID(saved_id)
                )
            )
            saved = schema.model_validate_json(
                await ArtifactEvidenceService.read_verified(self.storage, obj)
            )
            if saved_id == mapping_id:
                self.assertEqual(saved.mappings[0].source_field, "consent_status")
                self.assertEqual(saved.mappings[0].target_field, "consent_id")
            else:
                name = "consent_status" if saved_id == artifact_id else "consent_id"
                self.assertEqual(saved.entities[0].fields[0].name, name)
        self.assertFalse(self.provider.requests)

    async def test_reopened_er_keeps_thread_and_patches_architecture(self):
        thread = await self._complete_requirements()
        self.provider = LifecycleProvider(
            [
                data_sources_result(),
                mapping_result(),
                flow_result(self.requirement_baseline_id),
                model_result(),
                _agent_result(azure_architecture(), "a"),
            ]
        )
        response = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={"action": "start_data_design", "conversation_id": str(thread)},
        )
        for step in ("mapping", "flow", "model"):
            artifact_id = self._event_data(response, f"data_{step}_completed")[
                "data_design_artifact_id"
            ]
            response = await self._decide_data(thread, step, artifact_id)
        self.assertEqual(
            parse_sse(response.text)[-1][0], "waiting_for_architecture_approval"
        )
        comment = "One thread must belong to a single business instance."
        opened = await reopen_artifact_for_qa(
            self.session,
            self.principal,
            self.system.id,
            UUID(str(artifact_id)),
            comment,
            uuid4(),
            artifact_kind="entity_relationship_design",
        )
        self.assertEqual(opened["conversation_id"], str(thread))
        self.provider = LifecycleProvider(
            [
                _agent_result(
                    DataModelRevision(
                        entities=[],
                        relationships=[],
                        remove_ids=[],
                        design_rationale="Bind each thread to one business instance.",
                    ),
                    "e",
                )
            ]
        )
        revision = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "revise_data_design",
                "conversation_id": str(thread),
                "step": "model",
            },
        )
        self.assertEqual(
            parse_sse(revision.text)[-1][0],
            "waiting_for_data_model_approval",
            revision.text,
        )
        self.assertTrue(
            any(comment in m.text for r in self.provider.requests for m in r.messages)
        )

        update = ArchitectureRevision(decisions=[comment])
        self.provider = LifecycleProvider([_agent_result(update, "a")])
        new_er = self._event_data(revision, "data_model_completed")[
            "data_design_artifact_id"
        ]
        regenerated = await self._decide_data(thread, "model", new_er)
        self.assertIs(self.provider.requests[0].response_schema, ArchitectureRevision)
        self.assertEqual(
            parse_sse(regenerated.text)[-1][0],
            "waiting_for_architecture_approval",
            regenerated.text,
        )

    async def _approve_er_and_architecture(self):
        thread = await self._complete_requirements()
        self.provider = LifecycleProvider(
            [
                data_sources_result(),
                mapping_result(),
                flow_result(self.requirement_baseline_id),
                model_result(),
                _agent_result(azure_architecture(), "a"),
            ]
        )
        response = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={"action": "start_data_design", "conversation_id": str(thread)},
        )
        for step in ("mapping", "flow", "model"):
            artifact_id = self._event_data(response, f"data_{step}_completed")[
                "data_design_artifact_id"
            ]
            response = await self._decide_data(thread, step, artifact_id)
        architecture_id = self._event_data(response, "architecture_completed")[
            "architecture_artifact_id"
        ]
        await self.decide(thread, "decide_architecture", architecture_id)
        next_run = await self.session.scalar(
            select(AgentRun).where(
                AgentRun.system_id == self.system.id,
                AgentRun.status == "queued",
                AgentRun.action == "start_test_cases",
            )
        )
        self.assertIsNotNone(next_run)
        return thread, artifact_id, architecture_id, next_run

    async def test_er_chat_after_architecture_revises_the_original_thread(self):
        thread, model, _, next_run = await self._approve_er_and_architecture()
        await AgentRunService.cancel(
            self.session, self.principal, self.system.id, next_run.id
        )
        change = "use id as the primary key in each table"
        self.provider = LifecycleProvider(
            [
                _agent_result(
                    GroundedChatOutput(
                        answer="I can revise the diagram.",
                        evidence_basis="conversation",
                        change_intent="apply",
                        stage_change=StageChangeOutput(
                            kind="entity_relationship_design", change=change
                        ),
                    ),
                    "er-change",
                )
            ]
        )
        response = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "chat",
                "view_key": "project-conversation",
                "section_kind": "entity_relationship_design",
                "stage_key": "data_design",
                "message": "Request changes to ER diagram: " + change,
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        event = self._event_data(response, "chat_completed")
        reply = await self.session.get(Message, UUID(event["chat_message_id"]))
        self.assertIsNotNone(reply.change_run_id, reply.body)
        run = await self.session.get(AgentRun, reply.change_run_id)
        self.assertEqual(run.conversation_id, thread)
        self.assertEqual(run.action, "revise_data_design")
        self.assertEqual(run.request_payload["step"], "model")
        entity = model_result().output.entities[0]
        entity.fields.append(
            EntityField(
                name="id",
                data_type="integer",
                required=True,
                primary_key=True,
                unique=True,
                mapping_ids=[],
                data_classification="internal",
                evidence_status="proposed",
                rationale="Requested surrogate key.",
            )
        )
        self.provider = LifecycleProvider(
            [
                _agent_result(
                    DataModelRevision(
                        entities=[entity], relationships=[], remove_ids=[]
                    ),
                    "revised-er",
                )
            ]
        )
        revision = await self._stream(run.request_payload)
        self.assertEqual(
            parse_sse(revision.text)[-1][0],
            "waiting_for_data_model_approval",
            revision.text,
        )
        self.assertTrue(
            any(change in m.text for r in self.provider.requests for m in r.messages)
        )
        new_id = self._event_data(revision, "data_model_completed")[
            "data_design_artifact_id"
        ]
        self.assertNotEqual(new_id, model)
        for key, expected in ((model, []), (new_id, ["id"])):
            obj = await self.session.scalar(
                select(ArtifactObject).where(ArtifactObject.artifact_id == UUID(key))
            )
            saved = EntityRelationshipDesign.model_validate_json(
                await ArtifactEvidenceService.read_verified(self.storage, obj)
            )
            self.assertEqual(
                [f.name for f in saved.entities[0].fields if f.primary_key], expected
            )

    async def test_er_reopen_guards_active_work_and_stops_before_uat(self):
        thread, model, _, next_run = await self._approve_er_and_architecture()
        system_id = self.system.id

        async def reopen():
            return await reopen_artifact_for_qa(
                self.session,
                self.principal,
                system_id,
                UUID(model),
                "Use id as the primary key in each table.",
                uuid4(),
                artifact_kind="entity_relationship_design",
                commit=False,
            )

        with self.assertRaisesRegex(ConflictError, "active run"):
            await reopen()
        await AgentRunService.cancel(
            self.session, self.principal, system_id, next_run.id
        )
        for stage, run_type in (
            (LifecycleStage.INTERACTIVE_PROTOTYPE, "html_prototype"),
            (LifecycleStage.PLANNING, "implementation_plan"),
            (LifecycleStage.BUILD, "task_build_candidate"),
            (LifecycleStage.TEST, "final_test_report"),
        ):
            with self.subTest(stage=stage):
                await self.session.refresh(self.system)
                self.system.current_stage = stage
                # A direct stream may be executing without a queued agent run.
                async with self.session.begin_nested() as active:
                    self.session.add(
                        Execution(
                            system_id=system_id,
                            system_version_id=self.system.working_version_id,
                            run_type=run_type,
                            status="running",
                        )
                    )
                    await self.session.flush()
                    with self.assertRaisesRegex(ConflictError, "active"):
                        await reopen()
                    await active.rollback()
                async with self.session.begin_nested() as idle:
                    opened = await reopen()
                    self.assertEqual(opened["conversation_id"], str(thread))
                    self.assertEqual(opened["current_stage"], "data_design")
                    await idle.rollback()
        await self.session.refresh(self.system)
        self.system.current_stage = LifecycleStage.UAT
        await self.session.flush()
        with self.assertRaisesRegex(ConflictError, "current stage"):
            await reopen()

    async def test_reopen_er_after_prototype_preserves_signed_decisions(self):
        (
            thread,
            artifact_id,
            architecture_id,
            next_run,
        ) = await self._approve_er_and_architecture()
        await AgentRunService.cancel(
            self.session, self.principal, self.system.id, next_run.id
        )
        signed = list(
            await self.session.scalars(
                select(Approval).where(
                    Approval.subject_id == UUID(str(architecture_id)),
                    Approval.status == "approved",
                    Approval.invalidated_at.is_(None),
                    Approval.superseded_by_id.is_(None),
                )
            )
        )
        self.assertTrue(signed)
        original = {a.id: (a.approver_id, a.decided_at, a.comment) for a in signed}
        # The architecture decision resolved the graph's original ER thread.
        self.system.current_stage = LifecycleStage.SYNTHETIC_DATA
        await self.session.commit()
        await reopen_artifact_for_qa(
            self.session,
            self.principal,
            self.system.id,
            UUID(str(artifact_id)),
            "Allow a lead to be imported before first enrollment.",
            uuid4(),
            artifact_kind="entity_relationship_design",
        )
        for approval in signed:
            await self.session.refresh(approval)
            self.assertIsNotNone(approval.invalidated_at)
            self.assertEqual(approval.status, "approved")
            self.assertEqual(
                (approval.approver_id, approval.decided_at, approval.comment),
                original[approval.id],
            )
        self.provider = LifecycleProvider(
            [
                _agent_result(
                    DataModelRevision(
                        entities=[],
                        relationships=[],
                        remove_ids=[],
                        design_rationale="Permit import before enrollment.",
                    ),
                    "e",
                )
            ]
        )
        revision = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "revise_data_design",
                "conversation_id": str(thread),
                "step": "model",
            },
        )
        self.assertEqual(
            parse_sse(revision.text)[-1][0],
            "waiting_for_data_model_approval",
            revision.text,
        )

    async def test_source_inventory_advances_to_three_review_gates(self) -> None:
        original_requirements = requirements_result

        def requirements_with_scenario_reference(package_id):
            result = original_requirements(package_id)
            result.output.assumptions.append(
                "An earlier draft mentioned REQ-001-SC-99."
            )
            return result

        with patch(
            "tests.test_data_design_lifecycle.requirements_result",
            side_effect=requirements_with_scenario_reference,
        ):
            await self._complete_requirements()
        test_source = await self._upload_source_document(
            "approved-test-rules.md", "Contact requires confirmed consent."
        )
        self.session.add(
            WorkItem(
                system_version_id=self.system.working_version_id,
                item_revision=0,
                item_type="requirement",
                item_key="REQ-099",
                title="Removed story",
                description="Earlier approved requirement omitted from this revision.",
                acceptance_criteria="### REQ-099-SC-01 · Earlier outcome",
                status="approved",
            )
        )
        await self.session.commit()
        invalid_model = model_result()
        invalid_model.output.entities[0].entity_id = "ENT-999"
        draft_cases = test_cases_result()
        draft_cases.output.cases[0].business_uat = None
        corrected_case = test_cases_result().output.cases[0]
        self.provider = LifecycleProvider(
            [
                data_sources_result(),
                mapping_result(),
                flow_result(self.requirement_baseline_id),
                invalid_model,
                _agent_result(
                    DataModelRevision(
                        entities=model_result().output.entities,
                        relationships=[],
                        remove_ids=["ENT-999"],
                    ),
                    "r",
                ),
                _agent_result(azure_architecture(), "a"),
                draft_cases,
                _agent_result(TestCaseBaselineOutput(cases=[corrected_case]), "r"),
            ]
        )
        started = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={"action": "start_data_design"},
        )
        self.assertEqual(started.status_code, 200, started.text)
        source_event = self._event_data(started, "data_sources_completed")
        conversation_id = UUID(str(source_event["conversation_id"]))
        source_id = UUID(str(source_event["data_design_artifact_id"]))
        mapping_id = UUID(
            str(
                self._event_data(started, "data_mapping_completed")[
                    "data_design_artifact_id"
                ]
            )
        )
        self.assertEqual(
            parse_sse(started.text)[-1][0], "waiting_for_data_mapping_approval"
        )
        self.assertNotIn(
            "data_design_approval_recorded",
            [name for name, _ in parse_sse(started.text)],
        )
        self.assertEqual(source_event["approval_ids"], [])
        rejected = await self._decide_data(conversation_id, "sources", source_id)
        self.assertEqual(rejected.status_code, 409, rejected.text)
        original_generate = self.provider.generate
        invalid_review = True

        async def generate_with_review_retry(request):
            nonlocal invalid_review
            if request.response_schema is ArtifactQualityReview and invalid_review:
                invalid_review = False
                raise ProviderUnavailableError("provider_invalid_response")
            return await original_generate(request)

        with patch.object(
            self.provider, "generate", side_effect=generate_with_review_retry
        ) as generate:
            flowed = await self._decide_data(conversation_id, "mapping", mapping_id)
        sent = [call.args[0] for call in generate.call_args_list]
        self.assertEqual(
            [request.response_schema for request in sent],
            [DataFlowDesign, ArtifactQualityReview, ArtifactQualityReview],
        )
        draft, first_review, review = sent
        self.assertEqual(first_review.sources[-1].content, review.sources[-1].content)
        review_messages = "\n".join(m.text for m in review.messages)
        self.assertIn("Finish reviewing the entire candidate", review_messages)
        self.assertIn("report the root defect once", review_messages)
        self.assertIn("before the effect", draft.system_instruction)
        self.assertIn("each independent arrival", review_messages)
        self.assertIn("cannot establish a guard on a bypass path", review_messages)
        self.assertFalse(
            any(draft.system_instruction in message.text for message in review.messages)
        )
        self.assertTrue(
            any("Create the governed" in message.text for message in draft.messages)
        )
        self.assertFalse(
            any("Create the governed" in message.text for message in review.messages)
        )
        flow_id = UUID(
            str(
                self._event_data(flowed, "data_flow_completed")[
                    "data_design_artifact_id"
                ]
            )
        )
        invalid_review = True
        with patch.object(
            self.provider, "generate", side_effect=generate_with_review_retry
        ) as generate:
            modeled = await self._decide_data(conversation_id, "flow", flow_id)
        sent = [call.args[0] for call in generate.call_args_list]
        self.assertEqual(
            [request.response_schema for request in sent],
            [
                EntityRelationshipDesign,
                DataModelRevision,
                ArtifactQualityReview,
                ArtifactQualityReview,
            ],
        )
        draft, repaired, first_review, review = sent
        self.assertEqual(first_review.sources[-1].content, review.sources[-1].content)
        self.assertIn("ENT-999", repaired.messages[-2].text)
        self.assertIn(
            "preserve every approved canonical entity", repaired.messages[-1].text
        )
        self.assertIn(
            "endpoint minimum independently",
            "\n".join(m.text for m in review.messages),
        )
        self.assertTrue(
            {"requirement_baseline", "data_flow_design", "data_mapping_feasibility"}
            <= {source.category for source in review.sources}
        )
        self.assertFalse(
            any(
                draft.system_instruction in message.text
                or "Create the governed" in message.text
                for message in review.messages
            )
        )
        self.assertNotIn("ENT-999", review.sources[-1].content)
        model_id = UUID(
            str(
                self._event_data(modeled, "data_model_completed")[
                    "data_design_artifact_id"
                ]
            )
        )
        cases = await self._decide_data(conversation_id, "model", model_id)
        architecture_id = self._event_data(cases, "architecture_completed")[
            "architecture_artifact_id"
        ]
        response = await self.decide(
            conversation_id, "decide_architecture", architecture_id
        )
        self.assertNotIn("workflow_failed", response.text, response.text)
        invalid_review = True
        with (
            patch.object(
                self.provider, "generate", side_effect=generate_with_review_retry
            ) as generate,
            self.assertNoLogs(
                "core.v1.services.requirements.generation_service", level="WARNING"
            ),
        ):
            cases = await self.client.post(
                f"/systems/{self.system.id}/agent-stream",
                json={"action": "start_test_cases"},
            )
        # Repair incomplete instructions before the first baseline review.
        draft, correction, first_review, second_review = (
            call.args[0] for call in generate.call_args_list
        )
        self.assertIs(draft.response_schema, TestCaseBaselineOutput)
        self.assertIn("Supply a business_uat view", correction.messages[-1].text)
        self.assertIn("TC-001", correction.messages[-1].text)
        self.assertNotIn("TC-002", correction.messages[-1].text)
        self.assertEqual(
            [source.category for source in correction.sources], ["requirement_baseline"]
        )
        self.assertIn("TC-002", first_review.sources[-1].content)
        self.assertIs(first_review.response_schema, ArtifactQualityReview)
        self.assertIn("standalone mandatory cases", draft.system_instruction)
        self.assertIn("all are distinct", draft.system_instruction)
        review_instruction = " ".join(
            " ".join(m.text for m in first_review.messages).split()
        )
        self.assertIn("establishing a usable session", review_instruction)
        self.assertIn("multiple successful creates", review_instruction)
        self.assertEqual(first_review, second_review)
        for request in (draft, first_review):
            matching = [
                item.content
                for item in request.sources
                if item.artifact_id == test_source
            ]
            self.assertEqual(len(matching), 1)
            self.assertIn("Contact requires confirmed consent.", matching[0])
        case_event = self._event_data(cases, "test_cases_completed")
        test_id = UUID(str(case_event["test_case_baseline_artifact_id"]))
        conversation_id = UUID(str(case_event["conversation_id"]))
        test_inputs = set(
            await self.session.scalars(
                select(ApprovalInput.input_role)
                .join(Approval, Approval.id == ApprovalInput.approval_id)
                .where(Approval.subject_id == test_id)
            )
        )
        self.assertEqual(
            test_inputs,
            {
                "requirement_baseline",
                "data_mapping_feasibility",
                "data_flow_design",
                "entity_relationship_design",
                "architecture_design",
            },
        )
        self.assertEqual(parse_sse(cases.text)[-1][0], "waiting_for_test_case_approval")
        completed = await self.decide(conversation_id, "decide_test_cases", test_id)
        self.assertEqual(parse_sse(completed.text)[-1][0], "workflow_completed")
        for request in self.provider.requests[1:4]:
            categories = {source.category for source in request.sources}
            self.assertIn("data_source_catalog", categories)
            self.assertIn("context_package", categories)
            self.assertIn("requirement_baseline", categories)
        test_categories = {source.category for source in draft.sources}
        self.assertEqual(
            {source.category for source in second_review.sources},
            test_categories | {"candidate_contract", "candidate_for_review"},
        )
        self.assertEqual(
            test_categories,
            {
                "requirement_baseline",
                "data_mapping_feasibility",
                "data_flow_design",
                "entity_relationship_design",
                "architecture_design",
                "general_document",
            },
        )

        await self.session.refresh(self.system)
        conversation = await self.session.get(Conversation, conversation_id)
        assert conversation is not None
        self.assertEqual(
            self.system.current_stage, LifecycleStage.INTERACTIVE_PROTOTYPE
        )
        self.assertEqual(conversation.status, ConversationStatus.RESOLVED)
        artifacts = list(
            await self.session.scalars(
                select(Artifact).where(
                    Artifact.id.in_((source_id, mapping_id, flow_id, model_id))
                )
            )
        )
        self.assertEqual({item.media_type for item in artifacts}, {"application/json"})
        objects = list(
            await self.session.scalars(
                select(ArtifactObject).where(
                    ArtifactObject.artifact_id.in_(
                        (source_id, mapping_id, flow_id, model_id)
                    )
                )
            )
        )
        for item in objects:
            json.loads(self.storage.values[item.object_key])
        messages = list(
            await self.session.scalars(
                select(Message).where(
                    Message.conversation_id
                    == UUID(str(source_event["conversation_id"]))
                )
            )
        )
        self.assertTrue(
            any(item.body == "Data flow is ready for review." for item in messages)
        )
        self.assertFalse(
            any(
                "flowchart TD" in item.body or "erDiagram" in item.body
                for item in messages
            )
        )

        from core.v1.services.conversation.message_service import MessageService

        page = await MessageService.list_visible(
            self.session,
            self.principal,
            self.system.id,
            UUID(str(source_event["conversation_id"])),
            limit=50,
            offset=0,
        )
        outputs = {item.output.kind: item.output for item in page.items if item.output}
        self.assertEqual(outputs["data_flow_design"].artifact_id, flow_id)
        self.assertEqual(outputs["entity_relationship_design"].artifact_id, model_id)
        self.assertEqual(outputs["entity_relationship_design"].revision, 1)

        self.app.include_router(lifecycle_router, prefix="/systems")
        project = f"/systems/{self.system.id}"
        feedback = await self.client.post(
            f"{project}/artifacts/{test_id}/change-requests",
            json={
                "id": str(uuid4()),
                "comment": "TC-006 · Clarify the rejection message.",
            },
        )
        self.assertEqual(feedback.status_code, 201, feedback.text)
        for run in await self.session.scalars(
            select(AgentRun).where(
                AgentRun.system_id == self.system.id,
                AgentRun.status == "queued",
            )
        ):
            run.status = "cancelled"
        await self.session.commit()
        edited = await self.client.put(
            f"{project}/test-cases/{test_id}/items/TC-006",
            json={
                "title": "Confirm that missing consent blocks outreach",
                "preconditions": ["The lead has withdrawn consent."],
                "steps": ["Schedule lead outreach."],
                "expected_result": "No outreach is scheduled and the reason is shown.",
            },
        )
        self.assertEqual(edited.status_code, 201, edited.text)
        edit_id = edited.json()["artifact_id"]
        stale = await self.client.delete(f"{project}/test-cases/{test_id}/items/TC-007")
        self.assertEqual(stale.status_code, 409, stale.text)
        blocked = await self.client.delete(
            f"{project}/test-cases/{edit_id}/items/TC-001"
        )
        self.assertEqual(blocked.status_code, 409, blocked.text)
        self.assertIn("REQ-001-SC-01", blocked.text)
        deleted = await self.client.delete(
            f"{project}/test-cases/{edit_id}/items/TC-007"
        )
        self.assertEqual(deleted.status_code, 200, deleted.text)
        revised = UUID(deleted.json()["artifact_id"])
        revision = (await self.session.get(Artifact, revised)).artifact_revision
        rows = list(
            await self.session.scalars(
                select(WorkItem).where(
                    WorkItem.system_version_id == self.system.working_version_id,
                    WorkItem.item_type == "test_scenario",
                    WorkItem.item_revision == revision,
                )
            )
        )
        self.assertEqual(len(rows), 7)
        self.assertIn(
            "Confirm that missing consent blocks outreach", {row.title for row in rows}
        )
        self.assertNotIn("TC-007", {row.item_key for row in rows})
        older_approvals = await self.session.scalars(
            select(Approval.status).where(
                Approval.subject_id == test_id,
                Approval.superseded_by_id.is_(None),
            )
        )
        self.assertEqual(list(older_approvals), ["approved"])
        response = await self.decide(conversation_id, "decide_test_cases", revised)
        self.assertNotIn("workflow_failed", response.text, response.text)
        await self.session.refresh(self.system)
        self.assertEqual(
            self.system.current_stage, LifecycleStage.INTERACTIVE_PROTOTYPE
        )

    async def test_original_uploads_reach_mapping_and_stale_review_is_rejected(
        self,
    ) -> None:
        await self._complete_requirements()
        source_id = await self._upload_source_document(
            "field-notes.md", "Application number joins APPLICATION_NO to LEAD_ID."
        )
        self.provider = LifecycleProvider([data_sources_result(), mapping_result()])
        started = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={"action": "start_data_design"},
        )
        self.assertEqual(started.status_code, 200, started.text)
        mapped = self._event_data(started, "data_mapping_completed")
        conversation_id = UUID(str(mapped["conversation_id"]))
        mapping_id = UUID(str(mapped["data_design_artifact_id"]))
        self.assertTrue(
            all(
                any(item.artifact_id == source_id for item in request.sources)
                for request in self.provider.requests
            )
        )
        await self._upload_source_document(
            "later-notes.md", "A new source arrived after the mapping draft."
        )
        stale = await self._decide_data(conversation_id, "mapping", mapping_id)
        self.assertEqual(parse_sse(stale.text)[-1][0], "workflow_failed")
        self.assertNotIn(
            "data_design_approval_recorded",
            [name for name, _ in parse_sse(stale.text)],
        )
        approvals = list(
            await self.session.scalars(
                select(Approval).where(Approval.subject_id == mapping_id)
            )
        )
        for approval in approvals:
            await self.session.refresh(approval)
        self.assertEqual({item.status for item in approvals}, {"pending"})

    async def test_requested_mapping_changes_create_a_new_bound_revision(self) -> None:
        await self._complete_requirements()
        mapping = mapping_result()
        revised_row = mapping.output.mappings[0].model_copy(
            update={
                "transformation": "Copy the lead's confirmed permission before contact."
            }
        )
        self.provider = LifecycleProvider(
            [
                data_sources_result(),
                mapping,
                _agent_result(MappingRevision(mappings=[revised_row]), "m"),
            ]
        )
        started = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={"action": "start_data_design"},
        )
        mapping_event = self._event_data(started, "data_mapping_completed")
        conversation_id = UUID(str(mapping_event["conversation_id"]))
        mapping_id = UUID(str(mapping_event["data_design_artifact_id"]))
        changes = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "decide_data_design",
                "conversation_id": str(conversation_id),
                "step": "mapping",
                "artifact_id": str(mapping_id),
                "decision": "request_changes",
                "target_id": "MAP-001",
                "comment": "Explain the lead to application mapping.",
            },
        )
        self.assertEqual(changes.status_code, 200, changes.text)
        self.assertIsNotNone(
            self._event_data(changes, "data_design_revision_requested")
        )
        revised = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "revise_data_design",
                "conversation_id": str(conversation_id),
                "step": "mapping",
            },
        )
        self.assertEqual(revised.status_code, 200, revised.text)
        revised_id = UUID(
            str(
                self._event_data(revised, "data_mapping_completed")[
                    "data_design_artifact_id"
                ]
            )
        )
        self.assertNotEqual(mapping_id, revised_id)
        old_approval = await self.session.scalar(
            select(Approval).where(
                Approval.subject_id == mapping_id,
                Approval.superseded_by_id.is_(None),
            )
        )
        revised_artifact = await self.session.get(Artifact, revised_id)
        assert old_approval is not None and revised_artifact is not None
        self.assertEqual(old_approval.status, "changes_requested")
        self.assertEqual(revised_artifact.artifact_revision, 2)
        patch_request = self.provider.requests[-1]
        self.assertIs(patch_request.response_schema, MappingRevision)
        self.assertEqual(patch_request.revision_binding, ("mapping", "MAP-001"))
        self.assertIn(
            "Explain the lead to application mapping.",
            " ".join(m.text for m in patch_request.messages),
        )
        self.assertNotIn(mapping_id, {s.artifact_id for s in patch_request.sources})

    async def test_sources_cannot_be_revised_during_mapping_review(self) -> None:
        await self._complete_requirements()
        self.provider = LifecycleProvider([data_sources_result(), mapping_result()])
        started = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={"action": "start_data_design"},
        )
        source_event = self._event_data(started, "data_sources_completed")
        conversation_id = UUID(str(source_event["conversation_id"]))
        mapping_id = UUID(
            str(
                self._event_data(started, "data_mapping_completed")[
                    "data_design_artifact_id"
                ]
            )
        )
        revised = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "revise_data_design",
                "conversation_id": str(conversation_id),
                "step": "sources",
            },
        )
        self.assertEqual(revised.status_code, 409, revised.text)
        mapping_approvals = list(
            await self.session.scalars(
                select(Approval).where(Approval.subject_id == mapping_id)
            )
        )
        self.assertEqual({item.status for item in mapping_approvals}, {"pending"})
