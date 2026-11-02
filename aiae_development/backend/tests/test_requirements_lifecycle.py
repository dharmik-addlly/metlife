"""End-to-end Requirements lifecycle through the single agent stream."""

import hashlib
from dataclasses import replace
from uuid import UUID, uuid4

from sqlalchemy import func, select

from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    UnderstandingOutput,
    UnderstandingSectionOutput,
    UnderstandingStatementOutput,
)
from core.v1.services.context.large_source_evidence import EvidenceFact, EvidenceFacts
from model.database.v1 import (
    Artifact,
    ArtifactObject,
    Conversation,
    EvidenceLink,
    SourceCategory,
    WorkItem,
    WorkItemDependency,
)
from tests.agent_stream_fakes import parse_sse
from tests.agent_stream_results import (
    LifecycleProvider,
    _agent_result,
    requirements_result,
    test_cases_result,
)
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


class LargeCorpusProvider(LifecycleProvider):
    """Return quote-backed evidence for each bounded source request."""

    def __init__(self, results, source_id) -> None:
        super().__init__(results)
        self.source_id = source_id

    async def generate(self, request):
        if request.response_schema is EvidenceFacts:
            self.requests.append(request)
            content = request.sources[0].content
            assert isinstance(content, str)
            quote = "Customer consent is mandatory."
            assert quote in content
            return _agent_result(
                EvidenceFacts(
                    facts=[
                        EvidenceFact(
                            topic="Rules",
                            claim="Customer consent is mandatory.",
                            quote=quote,
                        )
                    ],
                    complete=True,
                ),
                "e",
            )
        result = await super().generate(request)
        if request.response_schema is UnderstandingOutput:
            assert "Customer consent is mandatory." in request.sources[0].content
            return replace(
                result,
                output=UnderstandingOutput(
                    sections=[
                        UnderstandingSectionOutput(
                            heading="Rules",
                            statements=[
                                UnderstandingStatementOutput(
                                    text="Customer consent is mandatory.",
                                    classification="supported",
                                    source_references=[str(self.source_id)],
                                )
                            ],
                        )
                    ]
                ),
            )
        if request.response_schema is ContextPackageOutput:
            assert "Customer consent is mandatory." in request.sources[0].content
            output = result.output.model_copy(deep=True)
            rules = next(
                section for section in output.sections if section.heading == "Rules"
            )
            rules.statements[0].text = "Customer consent is mandatory."
            rules.statements[0].source_references = [str(self.source_id)]
            return replace(result, output=output)
        return result


class RequirementsLifecycleTests(RequirementsLifecycleCase):
    async def test_requirement_generation_retries_invalid_story_format(self) -> None:
        context_id = await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        valid = requirements_result(context_id)
        invalid_output = valid.output.model_copy(deep=True)
        invalid_output.requirements[0].description = "Contact leads with consent."
        self.provider = LifecycleProvider(
            [replace(valid, output=invalid_output), valid]
        )

        started = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={"action": "start_requirements"},
        )

        self.assertEqual(started.status_code, 200, started.text)
        self.assertIsNotNone(self._event_data(started, "requirements_completed"))
        self.assertEqual(len(self.provider.requests), 2)

    async def test_large_source_reaches_requirement_generation(self) -> None:
        category = await self.session.scalar(
            select(SourceCategory).where(
                SourceCategory.category_key == "general_document"
            )
        )
        assert category is not None
        content = ("Customer consent is mandatory.\n" * 11_000).encode()
        source = Artifact(
            system_id=self.system.id,
            introduced_in_version_id=self.system.working_version_id,
            source_category_id=category.id,
            created_by_id=self.principal.user_id,
            kind="source_document",
            ingestion_method="upload",
            original_filename="large-rules.txt",
            media_type="text/plain",
            file_extension=".txt",
            scan_status=ArtifactScanStatus.CLEAN,
            extraction_status=ArtifactExtractionStatus.PENDING,
            artifact_revision=1,
            classification=ArtifactClassification.INTERNAL,
        )
        object_key = f"sources/{uuid4()}.txt"
        self.storage.values[object_key] = content
        self.session.add(source)
        await self.session.flush()
        self.session.add(
            ArtifactObject(
                artifact_id=source.id,
                container_name="memory",
                object_key=object_key,
                blob_version_id=str(uuid4()),
                checksum_sha256=hashlib.sha256(content).hexdigest(),
                content_type="text/plain",
                size_bytes=len(content),
                storage_status=ArtifactStorageStatus.AVAILABLE,
            )
        )
        await self.session.commit()
        self.provider = LargeCorpusProvider(self.provider.results, source.id)

        context_id = await self.approve_context()
        evidence_requests = [
            request
            for request in self.provider.requests
            if request.response_schema is EvidenceFacts
        ]
        self.assertGreater(len(evidence_requests), 1)
        self.assertTrue(
            all(
                len(request.sources[0].content) <= 45_000
                for request in evidence_requests
            )
        )
        self.assertEqual(
            len(
                [
                    request
                    for request in self.provider.requests
                    if request.prompt_version == "context-package-v5"
                ]
            ),
            2,
        )
        self.assertEqual(
            len([key for key in self.storage.values if key.endswith(".ledger.json")]),
            1,
        )

        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        self.provider = LifecycleProvider([requirements_result(context_id)])
        started = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={"action": "start_requirements"},
        )
        self.assertEqual(started.status_code, 200, started.text)
        self.assertIsNotNone(self._event_data(started, "requirements_completed"))
        self.assertIn(
            "Customer consent is mandatory.",
            self.provider.requests[0].sources[0].content,
        )
        self.assertEqual(
            await self.session.scalar(
                select(func.count(WorkItem.id)).where(
                    WorkItem.system_version_id == self.system.working_version_id,
                    WorkItem.item_type == "requirement",
                )
            ),
            1,
        )

    async def test_two_governed_gates_advance_to_data_design(self) -> None:
        context_id = await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER, RoleKey.QA_LEAD)
        await self.session.commit()
        self.provider = LifecycleProvider(
            [requirements_result(context_id), test_cases_result()]
        )

        started = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={"action": "start_requirements"},
        )
        self.assertEqual(started.status_code, 200, started.text)
        requirement_event = self._event_data(started, "requirements_completed")
        requirement_progress = [
            data["message"]
            for name, data in parse_sse(started.text)
            if name == "workflow_progress"
        ]
        self.assertEqual(
            requirement_progress,
            [
                "Preparing the approved business context",
                "Creating detailed user stories and scenarios",
                "Checking each story for detail and traceability",
                "Saving the completed user stories",
                "The user stories are ready",
            ],
        )
        self.assertIsNone(self.provider.requests[0].max_output_tokens)
        conversation_id = UUID(str(requirement_event["conversation_id"]))
        requirement_id = UUID(
            str(requirement_event["requirement_baseline_artifact_id"])
        )
        self.assertEqual(
            parse_sse(started.text)[-1][0],
            "waiting_for_requirements_approval",
        )
        await self.assert_gate(requirement_id, [context_id], "requirements")

        first = await self.decide(
            conversation_id, "decide_requirements", requirement_id
        )
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(
            parse_sse(first.text)[-1][0],
            "waiting_for_requirements_approval",
        )
        second = await self.decide(
            conversation_id, "decide_requirements", requirement_id
        )
        self.assertEqual(second.status_code, 200, second.text)
        case_event = self._event_data(second, "test_cases_completed")
        case_progress = [
            data["message"]
            for name, data in parse_sse(second.text)
            if name == "workflow_progress"
        ]
        self.assertEqual(
            case_progress,
            [
                "Preparing the approved user stories",
                "Creating positive, negative, boundary, and edge test cases",
                "Checking test coverage and traceability",
                "Saving the completed test cases",
                "The test cases are ready",
            ],
        )
        self.assertIsNone(self.provider.requests[1].max_output_tokens)
        test_artifact_id = UUID(str(case_event["test_case_baseline_artifact_id"]))
        await self.assert_gate(test_artifact_id, [requirement_id], "test_cases")

        first_case = await self.decide(
            conversation_id, "decide_test_cases", test_artifact_id
        )
        self.assertEqual(first_case.status_code, 200, first_case.text)
        second_case = await self.decide(
            conversation_id, "decide_test_cases", test_artifact_id
        )
        self.assertEqual(second_case.status_code, 200, second_case.text)
        self.assertEqual(parse_sse(second_case.text)[-1][0], "workflow_completed")

        await self.session.refresh(self.system)
        conversation = await self.session.get(Conversation, conversation_id)
        assert conversation is not None
        self.assertEqual(self.system.current_stage, LifecycleStage.DATA_DESIGN)
        self.assertEqual(conversation.status, ConversationStatus.RESOLVED)
        self.assertEqual(
            await self.session.scalar(
                select(func.count(WorkItem.id)).where(
                    WorkItem.system_version_id == self.system.working_version_id
                )
            ),
            9,
        )
        self.assertEqual(
            await self.session.scalar(
                select(func.count(EvidenceLink.id)).where(
                    EvidenceLink.system_id == self.system.id
                )
            ),
            9,
        )
        self.assertEqual(
            await self.session.scalar(
                select(func.count())
                .select_from(WorkItemDependency)
                .where(
                    WorkItemDependency.system_version_id
                    == self.system.working_version_id
                )
            ),
            8,
        )
        statuses = set(
            await self.session.scalars(
                select(WorkItem.status).where(
                    WorkItem.system_version_id == self.system.working_version_id
                )
            )
        )
        self.assertEqual(statuses, {"approved"})
