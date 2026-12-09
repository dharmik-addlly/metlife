"""End to end coverage for the Data Design review gates."""

import hashlib
import json
from datetime import UTC, datetime
from unittest.mock import patch
from uuid import UUID, uuid4

from sqlalchemy import select

from config.v1.metiq_config import gemini_config
from core.v1.api.agents.lifecycle_api import router as lifecycle_router
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.schemas import TestCaseBaselineOutput
from core.v1.services.data_design.schemas import (
    DataFlowCitation,
    DataFlowDesign,
    DataFlowStep,
    DataFlowTransition,
    DataSource,
    DataSourceCatalog,
    Entity,
    EntityField,
    EntityRelationshipDesign,
    FeatureFeasibility,
    FieldMapping,
    MappingBlocker,
    MappingFeasibilityDesign,
    SourceField,
    TargetEntity,
    TargetField,
)
from model.database.v1 import (
    AgentRun,
    Approval,
    ApprovalInput,
    Artifact,
    ArtifactObject,
    Conversation,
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
from tests.delivery_stage_results import architecture
from tests.requirements_lifecycle_fixture import RequirementsLifecycleCase
from utils.v1.enum import (
    ArtifactClassification,
    ArtifactExtractionStatus,
    ArtifactScanStatus,
    ArtifactStorageStatus,
    ConversationStatus,
    LifecycleStage,
    RoleKey,
)
from utils.v1.errors import ProviderUnavailableError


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

    async def test_mapping_repairs_local_defects_before_review_and_reuses_draft(
        self,
    ) -> None:
        await self._complete_requirements()
        invalid = mapping_result()
        invalid.output.mappings[0].source_field = "unknown_field"
        self.provider = LifecycleProvider(
            [data_sources_result(), invalid, mapping_result()]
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
            if request.response_schema is MappingFeasibilityDesign
        ]
        self.assertEqual(len(drafts), 2)
        self.assertIn("unknown_field", drafts[1].messages[-2].text)
        self.assertIn("unknown source field", drafts[1].messages[-1].text)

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
            [data_sources_result(), mapping_result(), flow, invalid, model]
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
            [EntityRelationshipDesign, EntityRelationshipDesign, ArtifactQualityReview],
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

    async def test_repair_receives_integrity_and_quality_findings_together(self):
        await self._complete_requirements()
        invalid = data_sources_result()
        invalid.output.sources.append(invalid.output.sources[0].model_copy(deep=True))
        self.provider = LifecycleProvider(
            [invalid, data_sources_result(), mapping_result()]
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
            if r.response_schema is DataSourceCatalog and len(r.messages) > 1
        ]
        self.assertEqual(len(repairs), 1)
        feedback = repairs[0].messages[-1].text
        self.assertIn("Integrity:", feedback)
        self.assertIn("Quality:", feedback)
        self.assertIn("Owner not confirmed", feedback)

    async def test_focused_mapping_review_blocks_and_repairs_missing_history(self):
        await self._complete_requirements()
        self.provider = LifecycleProvider(
            [data_sources_result(), mapping_result(), mapping_result()]
        )
        blocked = False

        async def review(provider, request, output, **kwargs):
            nonlocal blocked
            focused = "For EACH distinct contact decision" in kwargs.get("focus", "")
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
            if r.response_schema is MappingFeasibilityDesign and len(r.messages) > 1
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

    async def test_source_inventory_advances_to_three_review_gates(self) -> None:
        await self._complete_requirements()
        invalid_model = model_result()
        invalid_model.output.entities[0].entity_id = "ENT-999"
        self.provider = LifecycleProvider(
            [
                data_sources_result(),
                mapping_result(),
                flow_result(self.requirement_baseline_id),
                invalid_model,
                model_result(),
                _agent_result(architecture(), "a"),
                test_cases_result(),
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
        self.assertIn(
            "Finish reviewing the entire candidate", review.system_instruction
        )
        self.assertIn("report the root defect once", review.system_instruction)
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
                EntityRelationshipDesign,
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
        self.assertIn("endpoint minimum independently", review.system_instruction)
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
        with patch.object(
            self.provider, "generate", side_effect=generate_with_review_retry
        ) as generate:
            cases = await self.client.post(
                f"/systems/{self.system.id}/agent-stream",
                json={"action": "start_test_cases"},
            )
        draft, first_review, second_review = (
            call.args[0] for call in generate.call_args_list
        )
        self.assertIs(draft.response_schema, TestCaseBaselineOutput)
        self.assertIs(first_review.response_schema, ArtifactQualityReview)
        self.assertEqual(first_review, second_review)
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
        self.assertTrue(
            all(
                request.max_output_tokens
                in {None, 32768, gemini_config.GEMINI_CHUNK_MAX_OUTPUT_TOKENS}
                for request in self.provider.requests
            )
        )
        for request in self.provider.requests[1:4]:
            categories = {source.category for source in request.sources}
            self.assertIn("data_source_catalog", categories)
            self.assertIn("context_package", categories)
            self.assertIn("requirement_baseline", categories)
        test_categories = {
            source.category for source in self.provider.requests[-1].sources
        }
        self.assertEqual(
            test_categories,
            {
                "requirement_baseline",
                "data_mapping_feasibility",
                "data_flow_design",
                "entity_relationship_design",
                "architecture_design",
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
        self.assertTrue(any("flowchart TD" in item.body for item in messages))
        self.assertTrue(any("erDiagram" in item.body for item in messages))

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
        self.provider = LifecycleProvider(
            [data_sources_result(), mapping_result(), mapping_result()]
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
        self.assertIn(
            "Explain the lead to application mapping.",
            self.provider.requests[-1].messages[-1].text,
        )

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
