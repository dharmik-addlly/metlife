import asyncio
import hashlib
import json
import unittest
from datetime import UTC, datetime
from unittest.mock import patch
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from config.v1.agent_run_config import agent_run_config
from config.v1.database_config import db_config
from config.v1.foundation_config import FoundationConfig
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIRequest, AIResult
from core.v1.services.agents.runtime.preparation import PrivateDrafts, private_drafts
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
)
from core.v1.services.auth import AuthService
from core.v1.services.context.context_approval_service import ContextApprovalService
from core.v1.services.context.context_evidence import ContextEvidence
from core.v1.services.context.context_package_service import ContextPackageService
from core.v1.services.context.input_fingerprint import InputFingerprint
from core.v1.services.context.source_context_builder import SourceContextBuilder
from core.v1.services.foundation import FoundationSeedService
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactService,
)
from core.v1.services.source.source_category_seed_service import (
    SourceCategorySeedService,
)
from core.v1.services.system import SystemService
from core.v1.storage.artifact_storage import StoredArtifactObject
from model.api.v1.context import (
    ContextPackageDecisionRequest,
    ContextPackageGenerateRequest,
)
from model.api.v1.system import SystemCreateRequest, SystemOwnerInput
from model.database.v1 import (
    AccessAssignment,
    Approval,
    Artifact,
    ArtifactObject,
    AuditEvent,
    Conversation,
    Execution,
    ExecutionOperation,
    Message,
    SourceCategory,
    System,
    SystemVersion,
    User,
    Workspace,
)
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.foundation_fakes import (
    FoundationDatabaseTestCase,
    clear_workspace_notifications,
    enable_database_maintenance,
)
from utils.v1.enum import (
    ApprovalStatus,
    ArtifactClassification,
    ArtifactExtractionStatus,
    ArtifactScanStatus,
    ArtifactStorageStatus,
    AssignmentStatus,
    ContextDecision,
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
    QuestionAnswerMode,
    RoleKey,
)
from utils.v1.errors import (
    ConflictError,
    ProviderUnavailableError,
)


class MemoryStorage:
    def __init__(self, session) -> None:
        self.session = session
        self.values: dict[str, bytes] = {}
        self.deleted: list[str] = []

    async def save(self, *, object_key: str, content, content_type: str):
        if self.session.in_transaction():
            raise AssertionError("storage write occurred inside a transaction")
        data = bytearray()
        while chunk := await content.read(1024):
            data.extend(chunk)
        value = bytes(data)
        self.values[object_key] = value
        return StoredArtifactObject(
            container_name="memory",
            object_key=object_key,
            blob_version_id=uuid4().hex,
            checksum_sha256=hashlib.sha256(value).hexdigest(),
            content_type=content_type,
            size_bytes=len(value),
        )

    def stream(self, object_key: str):
        if self.session.in_transaction():
            raise AssertionError("storage read occurred inside a transaction")

        async def chunks():
            yield self.values[object_key]

        return chunks()

    async def delete(self, object_key: str) -> None:
        self.deleted.append(object_key)
        self.values.pop(object_key, None)


class PackageProvider:
    def __init__(self, session, output: ContextPackageOutput) -> None:
        self.session = session
        self.output = output
        self.requests: list[AIRequest] = []

    async def generate(self, request: AIRequest) -> AIResult:
        if self.session.in_transaction():
            raise AssertionError("provider call occurred inside a transaction")
        from core.v1.services.agents.runtime.quality_review import ArtifactQualityReview

        if request.response_schema is ArtifactQualityReview:
            from tests.agent_stream_results import _agent_result

            statement = next(
                item["text"]
                for section in json.loads(request.sources[-1].content)["sections"]
                for item in section["statements"]
            )
            return _agent_result(
                ArtifactQualityReview(
                    decision_checks=[],
                    coverage=[
                        dict(
                            evidence="Fixture evidence",
                            candidate_location="Context package > first review item",
                            status="covered",
                            candidate_quote=statement,
                            explanation="Fixture covers its evidence",
                        )
                    ],
                    findings=[],
                ),
                "q",
            )
        self.requests.append(request)
        return AIResult(
            output=self.output,
            provider="fake-provider",
            model="gemini-test",
            input_token_count=23,
            output_token_count=19,
            latency_ms=8,
            response_hash="d" * 64,
        )

    async def aclose(self) -> None:
        return None


class SequencedPackageProvider(PackageProvider):
    def __init__(self, session, outputs: list[ContextPackageOutput]) -> None:
        super().__init__(session, outputs[0])
        self.outputs = outputs

    async def generate(self, request: AIRequest) -> AIResult:
        self.output = self.outputs[min(len(self.requests), len(self.outputs) - 1)]
        return await super().generate(request)


class ContextPackageTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        await FoundationSeedService.seed(self.session, self.foundation_config)
        await SourceCategorySeedService.seed(self.session)
        self.principal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)
        created = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"package-{uuid4().hex[:8]}",
                market_code="IN",
                lifecycle_template_key="aiae-standard",
                owners=[
                    SystemOwnerInput(
                        user_id=self.principal.user_id,
                        role_key=RoleKey.DATA_OWNER,
                        is_primary=True,
                    )
                ],
            ),
            uuid4(),
        )
        self.system = await self.session.get(System, created.id)
        assert self.system is not None
        self.system_id = self.system.id
        self.system.current_stage = LifecycleStage.CONTEXT
        self.conversation = Conversation(
            id=uuid4(),
            system_id=self.system.id,
            system_version_id=created.working_version_id,
            created_by_id=self.principal.user_id,
            stage_key=LifecycleStage.CONTEXT,
            view_key="clarification",
            status=ConversationStatus.OPEN,
        )
        self.session.add(self.conversation)
        await self.session.commit()
        self.version_id = self.conversation.system_version_id
        self.storage = MemoryStorage(self.session)
        await self._seed_clarification()

    async def asyncTearDown(self) -> None:
        await self.close_foundation_database()

    async def test_revision_requires_a_saved_context_before_calling_the_model(self):
        provider = PackageProvider(self.session, self._package_output())
        with self.assertRaisesRegex(ConflictError, "version to revise"):
            await self._generate_package(provider, revision=True)
        self.assertFalse(provider.requests)

    async def test_reviewed_replacement_prepares_plan_only_for_first_baseline(self):
        pending = await self._generate_package()
        seen = []

        async def plan(package):
            seen.append(package)
            await package.approval.wait()

        async def replace_pending(artifact_id, label):
            output = self._package_output()
            for section in output.sections:
                row = section.statements[0]
                row.classification = "supported"
                row.text = f"{label} {section.heading.lower()}."
            return await ContextPackageService.generate(
                self.session,
                self.principal,
                self.system_id,
                self.conversation.id,
                ContextPackageGenerateRequest(),
                LifecycleProvider([_agent_result(output, "r")]),
                self.storage,
                uuid4(),
                replaces_package_id=artifact_id,
            )

        async with asyncio.TaskGroup() as tasks:
            pool = PrivateDrafts(tasks, plan)
            with (
                private_drafts.set(pool),
                patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 4),
                patch.object(agent_run_config, "AIAE_AGENT_TOKEN_LIMIT", None),
            ):
                revised = await replace_pending(pending.artifact_id, "Revised")
                await asyncio.sleep(0)
                (prepared,) = seen
                try:
                    self.assertTrue(prepared.hold_writers)
                    self.assertFalse(prepared.approval.is_set())
                    self.assertTrue(pool.jobs[prepared.key].committed)
                    self.assertEqual(prepared.evidence.artifact_id, revised.artifact_id)
                    self.assertIn("Revised goal.", prepared.evidence.source.content)
                finally:
                    pool.finish(prepared.key, revised.artifact_id)

                self.session.add(
                    Artifact(
                        id=uuid4(),
                        system_id=self.system_id,
                        introduced_in_version_id=self.version_id,
                        created_by_id=self.principal.user_id,
                        kind="requirement_baseline",
                        ingestion_method="generated",
                        original_filename="requirements.md",
                        media_type="text/markdown",
                        file_extension=".md",
                        scan_status=ArtifactScanStatus.CLEAN,
                        extraction_status=ArtifactExtractionStatus.COMPLETE,
                        artifact_revision=1,
                        classification=ArtifactClassification.INTERNAL,
                    )
                )
                await self.session.commit()
                await replace_pending(revised.artifact_id, "Confirmed")
                await asyncio.sleep(0)
                self.assertEqual(seen, [prepared])
                self.assertFalse(pool.jobs)

    async def test_same_inputs_reuse_draft_in_a_new_run(self):
        provider = PackageProvider(self.session, self._package_output())
        generate = provider.generate
        review_calls = 0

        async def fail_first_review(request):
            nonlocal review_calls
            if request.response_schema.__name__ == "ArtifactQualityReview":
                review_calls += 1
                if review_calls == 1:
                    raise ProviderUnavailableError("provider_timeout")
            return await generate(request)

        with patch.object(provider, "generate", side_effect=fail_first_review):
            with self.assertRaises(ProviderUnavailableError):
                await self._generate_package(provider)
            package = await self._generate_package(provider)
        self.assertEqual(len(provider.requests), 1)
        self.assertEqual(review_calls, 2)
        self.assertEqual(
            (await self.session.get(Approval, package.approval_id)).status, "pending"
        )

    async def test_package_creates_pending_data_owner_approval(self) -> None:
        provider = PackageProvider(self.session, self._package_output())
        response = await self._generate_package(provider)

        approval = await self.session.get(Approval, response.approval_id)
        artifact = await self.session.get(Artifact, response.artifact_id)
        self.assertIsNotNone(approval)
        self.assertIsNotNone(artifact)
        assert approval is not None
        self.assertEqual(approval.status, ApprovalStatus.PENDING)
        self.assertEqual(approval.gate_key, "context")
        self.assertEqual(approval.subject_type, "context_package")
        self.assertEqual(approval.subject_id, response.artifact_id)
        self.assertEqual(approval.required_role_key, RoleKey.DATA_OWNER)
        self.assertEqual(approval.evidence_artifact_id, response.artifact_id)
        self.assertIn("## Source register", response.message.body)
        self.assertIn(str(self.answer.id), response.message.body)
        provider_text = "\n".join(
            message.text for message in provider.requests[0].messages
        )
        self.assertEqual(len(provider.requests), 1)
        self.assertEqual(
            provider.requests[0].system_instruction,
            load_agent_prompt(AgentPromptName.CONTEXT_PACKAGE),
        )
        self.assertEqual(
            provider.requests[0].prompt_version,
            gemini_config.GEMINI_CONTEXT_PACKAGE_PROMPT_VERSION,
        )
        self.assertIn(f"Conversation answer | {self.answer.id}", provider_text)
        self.assertIn("Question: Which journey is in scope?", provider_text)
        self.assertIn(f"Conversation note | {self.initial.id}", provider_text)
        self.assertNotIn("REVIEWED UNDERSTANDING", provider_text)
        execution = await self.session.scalar(
            select(Execution).where(
                Execution.output_artifact_id == response.artifact_id
            )
        )
        assert execution is not None
        self.assertEqual(execution.agent_key, "discovery_agent")

    async def test_package_requires_current_clarification_evidence(self) -> None:
        await self._add_source(b"New evidence.", filename="new.txt")
        provider = PackageProvider(self.session, self._package_output())
        with self.assertRaisesRegex(ConflictError, "clarification batch is stale"):
            await self._generate_package(provider)
        self.assertEqual(provider.requests, [])

    async def test_package_requires_answers_for_required_questions(self) -> None:
        self.session.add(
            Message(
                id=uuid4(),
                conversation_id=self.conversation.id,
                sender_type=MessageSenderType.AGENT,
                sequence_no=4,
                body="Which market is in scope?",
                message_kind=MessageKind.CLARIFICATION_QUESTION,
                generated_by_execution_id=self.clarification.id,
                question_batch_id=self.question.question_batch_id,
                question_topic="market",
                question_reason="Needed for scope.",
                question_answer_mode=QuestionAnswerMode.FREE_TEXT,
                is_required=True,
            )
        )
        await self.session.commit()
        provider = PackageProvider(self.session, self._package_output())
        with self.assertRaisesRegex(ConflictError, "required clarification answers"):
            await self._generate_package(provider)
        self.assertEqual(provider.requests, [])

    async def test_package_retries_malformed_model_output(self) -> None:
        invalid = self._package_output()
        invalid.sections[1].heading = invalid.sections[0].heading.upper()
        provider = SequencedPackageProvider(
            self.session, [invalid, self._package_output()]
        )

        response = await self._generate_package(provider)

        self.assertIn("## Open items", response.message.body)
        self.assertEqual(len(provider.requests), 2)
        self.assertIn(
            "Use distinct, single-line topic headings",
            provider.requests[1].messages[-1].text,
        )

    async def test_package_renders_project_topics_in_order_without_empty_headings(
        self,
    ) -> None:
        output = self._package_output()
        outcome, decisions = output.sections[0], output.sections[-1]
        outcome.heading = "A shared task workspace"
        outcome.statements.extend(decisions.statements)
        outcomes = output.sections[4]
        outcomes.heading = "Task views and filters"
        output.sections = [
            outcome,
            ContextPackageSectionOutput(heading="Unused"),
            outcomes,
        ]

        response = await self._generate_package(PackageProvider(self.session, output))

        self.assertIn("## A shared task workspace", response.message.body)
        self.assertIn("## Task views and filters", response.message.body)
        self.assertIn("**Open item:**", response.message.body)
        self.assertNotIn("## Unused", response.message.body)
        self.assertLess(
            response.message.body.index("## A shared task workspace"),
            response.message.body.index("## Task views and filters"),
        )

    async def test_reserved_source_heading_cannot_be_a_project_topic(self) -> None:
        output = self._package_output()
        output.sections[0].heading = "Source register"
        await self._assert_invalid_provider_output(output)

    async def test_package_canonicalizes_all_supported_evidence_types(self) -> None:
        source, _ = await self._add_source(
            b"Approved campaign rules.", filename="rules.txt"
        )
        await self._refresh_clarification_fingerprint()
        output = self._package_output(
            goal_references=[
                str(source.id),
                str(self.answer.id),
                str(self.initial.id),
            ]
        )

        response = await self._generate_package(PackageProvider(self.session, output))

        self.assertIn(f"[rules.txt | {source.id}]", response.message.body)
        self.assertIn(
            f"[Conversation answer | {self.answer.id}]", response.message.body
        )
        self.assertIn(
            f"[Conversation note | {self.initial.id}]",
            response.message.body,
        )

    async def test_package_rejects_supported_statement_without_evidence(self) -> None:
        output = self._package_output(goal_references=[])

        await self._assert_invalid_provider_output(output)

    async def test_package_rejects_unknown_evidence_id(self) -> None:
        output = self._package_output(goal_references=[str(uuid4())])

        await self._assert_invalid_provider_output(output)

    async def test_package_rejects_malformed_evidence_reference(self) -> None:
        output = self._package_output(goal_references=["not-a-reference"])

        await self._assert_invalid_provider_output(output)

    async def test_package_rejects_uncited_assumption(self) -> None:
        output = self._package_output()
        output.sections[-2].statements[0].source_references = []

        await self._assert_invalid_provider_output(output)

    async def test_package_rejects_ambiguous_duplicate_bare_filename(self) -> None:
        await self._add_source(b"Email is approved.", filename="rules.txt")
        await self._add_source(b"SMS is approved.", filename="rules.txt")
        await self._refresh_clarification_fingerprint()
        output = self._package_output(goal_references=["rules.txt"])

        await self._assert_invalid_provider_output(output)

    async def test_duplicate_filenames_accept_canonical_references(self) -> None:
        first, _ = await self._add_source(b"Email is approved.", filename="rules.txt")
        second, _ = await self._add_source(b"SMS is approved.", filename="rules.txt")
        await self._refresh_clarification_fingerprint()
        output = self._package_output(
            goal_references=[
                f"rules.txt | {first.id}",
                str(second.id),
            ]
        )

        response = await self._generate_package(PackageProvider(self.session, output))

        self.assertIn(f"[rules.txt | {first.id}]", response.message.body)
        self.assertIn(f"[rules.txt | {second.id}]", response.message.body)

    async def test_workspace_admin_without_a_section_role_cannot_approve(self) -> None:
        package = await self._generate_package()
        assignment = await self.session.scalar(
            select(AccessAssignment).where(
                AccessAssignment.system_id == self.system_id,
                AccessAssignment.user_id == self.principal.user_id,
                AccessAssignment.role_key == RoleKey.DATA_OWNER,
            )
        )
        assignment.status = "revoked"
        await self.session.commit()
        from utils.v1.errors import AuthorizationError

        with self.assertRaises(AuthorizationError):
            await self._decide(package.artifact_id, ContextDecision.APPROVE)

    async def test_new_package_is_rejected_while_approval_is_pending(self) -> None:
        first = await self._generate_package()

        with self.assertRaisesRegex(ConflictError, "awaiting review"):
            await self._generate_package()

        packages = int(
            await self.session.scalar(
                select(func.count(Artifact.id)).where(
                    Artifact.system_id == self.system.id,
                    Artifact.kind == "context_package",
                )
            )
            or 0
        )
        self.assertEqual(packages, 1)
        self.assertIsNotNone(await self.session.get(Artifact, first.artifact_id))

    async def test_staging_failure_records_original_context_error(self) -> None:
        with (
            patch.object(
                GeneratedArtifactService,
                "stage_markdown",
                side_effect=OSError("storage offline"),
            ),
            self.assertRaisesRegex(OSError, "storage offline"),
        ):
            await self._generate_package()
        run = await self.session.scalar(
            select(Execution)
            .where(
                Execution.system_id == self.system_id,
                Execution.run_type == "context_package",
            )
            .order_by(Execution.started_at.desc())
        )
        self.assertEqual((run.status, run.error_code), ("failed", "persistence_failed"))
        self.assertEqual(
            run.result_summary, "Context Package artifact could not be staged."
        )

    async def test_database_failure_removes_staged_package_bytes(self) -> None:
        with (
            patch.object(
                GeneratedArtifactService,
                "add_models",
                side_effect=RuntimeError("database write failed"),
            ),
            self.assertRaisesRegex(RuntimeError, "database write failed"),
        ):
            await self._generate_package()

        self.assertEqual(len(self.storage.deleted), 1)
        execution = await self.session.scalar(
            select(Execution)
            .where(
                Execution.system_id == self.system_id,
                Execution.run_type == "context_package",
            )
            .order_by(Execution.started_at.desc())
        )
        assert execution is not None
        self.assertEqual(execution.status, "failed")
        self.assertEqual(execution.error_code, "persistence_failed")

    async def test_approve_advances_stage_atomically(self) -> None:
        package = await self._generate_package()
        await self._grant_data_owner()
        correlation_id = uuid4()

        response = await self._decide(
            package.artifact_id,
            ContextDecision.APPROVE,
            comment="Context is complete.",
            correlation_id=correlation_id,
        )

        await self.session.refresh(self.system)
        await self.session.refresh(self.conversation)
        approval = await self.session.get(Approval, package.approval_id)
        assert approval is not None
        self.assertEqual(response.status, ApprovalStatus.APPROVED)
        self.assertEqual(self.system.current_stage, LifecycleStage.REQUIREMENTS)
        self.assertEqual(self.conversation.stage_key, LifecycleStage.REQUIREMENTS)
        self.assertEqual(self.conversation.status, ConversationStatus.OPEN)
        self.assertEqual(approval.approver_id, self.principal.user_id)
        self.assertIsNotNone(approval.decided_at)
        events = list(
            (
                await self.session.scalars(
                    select(AuditEvent).where(
                        AuditEvent.correlation_id == correlation_id
                    )
                )
            ).all()
        )
        self.assertEqual(
            {event.event_type for event in events},
            {"context.decision_recorded"},
        )
        self.assertEqual({event.correlation_id for event in events}, {correlation_id})

    async def test_lost_worker_rolls_back_context_approval_and_its_audit(self):
        package = await self._generate_package()
        await self._grant_data_owner()
        correlation_id = uuid4()
        self.session.info["agent_run_claim"] = (uuid4(), "former-owner", 1)
        with self.assertRaisesRegex(ConflictError, "no longer owns"):
            await self._decide(
                package.artifact_id,
                ContextDecision.APPROVE,
                correlation_id=correlation_id,
            )
        await self.session.refresh(self.system)
        await self.session.refresh(self.conversation)
        approval = await self.session.get(Approval, package.approval_id)
        self.assertEqual(approval.status, ApprovalStatus.PENDING)
        self.assertEqual(self.system.current_stage, LifecycleStage.CONTEXT)
        self.assertEqual(self.conversation.stage_key, LifecycleStage.CONTEXT)
        self.assertIsNone(
            await self.session.scalar(
                select(AuditEvent.id).where(AuditEvent.correlation_id == correlation_id)
            )
        )

    async def test_request_changes_reopens_context(self) -> None:
        package = await self._generate_package()
        await self._grant_data_owner()
        self.conversation.status = ConversationStatus.RESOLVED
        self.conversation.resolution_summary = "Earlier review"
        self.conversation.resolved_at = datetime.now(UTC)
        await self.session.commit()
        correlation_id = uuid4()

        response = await self._decide(
            package.artifact_id,
            ContextDecision.REQUEST_CHANGES,
            comment="Confirm the campaign tool.",
            correlation_id=correlation_id,
        )

        await self.session.refresh(self.conversation)
        self.assertEqual(response.status, ApprovalStatus.CHANGES_REQUESTED)
        self.assertEqual(response.current_stage, LifecycleStage.CONTEXT)
        self.assertEqual(self.conversation.status, ConversationStatus.OPEN)
        comment = await self.session.scalar(
            select(Message).where(
                Message.conversation_id == self.conversation.id,
                Message.body == "Confirm the campaign tool.",
            )
        )
        self.assertIsNotNone(comment)
        self.assertIsNotNone(await self.session.get(Artifact, package.artifact_id))
        events = list(
            (
                await self.session.scalars(
                    select(AuditEvent).where(
                        AuditEvent.correlation_id == correlation_id
                    )
                )
            ).all()
        )
        self.assertEqual(
            {event.event_type for event in events},
            {"context.decision_recorded", "conversation.reopened"},
        )
        self.assertEqual({event.correlation_id for event in events}, {correlation_id})

    async def test_package_generation_queries_are_bounded_for_large_evidence(
        self,
    ) -> None:
        await self._add_large_evidence_history()
        self.reset_statement_count()

        await self._generate_package()

        self.assertLessEqual(self.executed_statements, 28)

    async def test_package_decision_queries_are_bounded_for_large_history(self) -> None:
        await self._add_large_evidence_history()
        package = await self._generate_package()
        await self._grant_data_owner()
        self.reset_statement_count()

        await self._decide(package.artifact_id, ContextDecision.APPROVE)

        self.assertLessEqual(self.executed_statements, 20)

    async def test_old_or_stale_package_cannot_be_decided(self) -> None:
        package = await self._generate_package()
        await self._grant_data_owner()
        self.session.add(
            Message(
                id=uuid4(),
                conversation_id=self.conversation.id,
                sender_id=self.principal.user_id,
                sender_type=MessageSenderType.USER,
                sequence_no=100,
                body="Use a different campaign rule.",
                message_kind=MessageKind.COMMENT,
            )
        )
        await self.session.commit()

        artifact = await self.session.get(Artifact, package.artifact_id)
        understanding = await ContextApprovalService.require_fresh_evidence(
            self.session,
            self.system.id,
            self.conversation,
            artifact,
            at_generation=True,
        )
        self.assertIsNone(understanding)

        with self.assertRaises(ConflictError):
            await self._decide(package.artifact_id, ContextDecision.APPROVE)

    async def test_older_package_cannot_be_decided(self) -> None:
        package = await self._generate_package()
        await self._grant_data_owner()
        newer = Artifact(
            id=uuid4(),
            system_id=self.system.id,
            introduced_in_version_id=self.version_id,
            created_by_id=self.principal.user_id,
            kind="context_package",
            ingestion_method="generated",
            original_filename="context-package.md",
            media_type="text/markdown",
            file_extension=".md",
            scan_status=ArtifactScanStatus.CLEAN,
            extraction_status=ArtifactExtractionStatus.COMPLETE,
            artifact_revision=2,
            classification=ArtifactClassification.INTERNAL,
        )
        self.session.add(newer)
        await self.session.commit()

        with self.assertRaisesRegex(ConflictError, "newest"):
            await self._decide(package.artifact_id, ContextDecision.APPROVE)

    async def test_repeated_decision_is_rejected(self) -> None:
        package = await self._generate_package()
        await self._grant_data_owner()

        first = await self._decide(package.artifact_id, ContextDecision.APPROVE)
        self.assertEqual(first.status, ApprovalStatus.APPROVED)
        with self.assertRaises(ConflictError):
            await self._decide(package.artifact_id, ContextDecision.APPROVE)
        count = int(
            await self.session.scalar(
                select(func.count(Approval.id)).where(
                    Approval.id == package.approval_id,
                    Approval.status == ApprovalStatus.APPROVED,
                )
            )
            or 0
        )
        self.assertEqual(count, 1)

    async def _generate_package(
        self, provider: PackageProvider | None = None, *, revision: bool = False
    ):
        return await ContextPackageService.generate(
            self.session,
            self.principal,
            self.system.id,
            self.conversation.id,
            ContextPackageGenerateRequest(),
            provider or PackageProvider(self.session, self._package_output()),
            self.storage,
            uuid4(),
            revision=revision,
        )

    async def _decide(
        self,
        artifact_id: UUID,
        decision: ContextDecision,
        comment: str | None = None,
        correlation_id: UUID | None = None,
    ):
        return await ContextApprovalService.decide(
            self.session,
            self.principal,
            self.system.id,
            self.conversation.id,
            ContextPackageDecisionRequest(
                package_artifact_id=artifact_id,
                decision=decision,
                comment=comment,
            ),
            correlation_id or uuid4(),
        )

    def _package_output(
        self,
        *,
        goal_references: list[str] | None = None,
    ) -> ContextPackageOutput:
        supported_reference = str(self.answer.id)
        sections = []
        for heading in (
            "Goal",
            "Scope",
            "Journeys",
            "Sources and fields",
            "Channels",
            "Rules",
            "Handoff",
            "Measures",
        ):
            sections.append(
                ContextPackageSectionOutput(
                    heading=heading,
                    statements=[
                        ContextPackageStatementOutput(
                            text=f"Confirmed {heading.lower()}.",
                            classification="supported",
                            source_references=(
                                goal_references
                                if heading == "Goal" and goal_references is not None
                                else [supported_reference]
                            ),
                        )
                    ],
                )
            )
        sections.extend(
            (
                ContextPackageSectionOutput(
                    heading="Assumptions",
                    statements=[
                        ContextPackageStatementOutput(
                            text="Channel connection remains pending.",
                            classification="assumption",
                            source_references=[supported_reference],
                        )
                    ],
                ),
                ContextPackageSectionOutput(
                    heading="Open items",
                    statements=[
                        ContextPackageStatementOutput(
                            text="Confirm the campaign tool.",
                            classification="open_item",
                            source_references=[supported_reference],
                        )
                    ],
                ),
            )
        )
        return ContextPackageOutput(sections=sections)

    async def _assert_invalid_provider_output(
        self, output: ContextPackageOutput
    ) -> None:
        stored_keys = set(self.storage.values)
        with self.assertRaises(ProviderUnavailableError):
            await self._generate_package(PackageProvider(self.session, output))
        execution = await self.session.scalar(
            select(Execution)
            .where(
                Execution.system_id == self.system_id,
                Execution.run_type == "context_package",
            )
            .order_by(Execution.started_at.desc())
        )
        assert execution is not None
        self.assertEqual(execution.status, "failed")
        self.assertEqual(execution.error_code, "provider_invalid_response")
        self.assertEqual(set(self.storage.values), stored_keys)

    async def _add_source(
        self, content: bytes, *, filename: str
    ) -> tuple[Artifact, ArtifactObject]:
        category = await self.session.scalar(
            select(SourceCategory).where(
                SourceCategory.category_key == "general_document"
            )
        )
        assert category is not None
        artifact = Artifact(
            id=uuid4(),
            system_id=self.system_id,
            introduced_in_version_id=self.version_id,
            source_category_id=category.id,
            created_by_id=self.principal.user_id,
            kind="source_document",
            ingestion_method="upload",
            original_filename=filename,
            media_type="text/plain",
            file_extension=".txt",
            scan_status=ArtifactScanStatus.CLEAN,
            extraction_status=ArtifactExtractionStatus.PENDING,
            artifact_revision=1,
            classification=ArtifactClassification.INTERNAL,
        )
        object_id = uuid4()
        object_key = f"memory/{object_id}/{filename}"
        self.storage.values[object_key] = content
        artifact_object = ArtifactObject(
            id=object_id,
            artifact_id=artifact.id,
            container_name="memory",
            object_key=object_key,
            blob_version_id=str(object_id),
            checksum_sha256=hashlib.sha256(content).hexdigest(),
            content_type="text/plain",
            size_bytes=len(content),
            storage_status=ArtifactStorageStatus.AVAILABLE,
        )
        self.session.add_all([artifact, artifact_object])
        await self.session.commit()
        return artifact, artifact_object

    async def _refresh_clarification_fingerprint(self) -> None:
        sources = await SourceContextBuilder().build(
            self.session,
            self.principal,
            self.system.id,
            self.version_id,
            self.storage,
        )
        history = await ContextEvidence._load_batch_producing_history(
            self.session, self.conversation.id, self.clarification, (self.question.id,)
        )
        self.clarification.input_hash = InputFingerprint.build(sources, history)
        await self.session.commit()

    async def _add_large_evidence_history(self) -> None:
        for index in range(12):
            await self._add_source(
                f"Source evidence {index}".encode(),
                filename=f"source-{index}.txt",
            )
        next_sequence = 5
        for index in range(20):
            question = Message(
                id=uuid4(),
                conversation_id=self.conversation.id,
                sender_type=MessageSenderType.AGENT,
                sequence_no=next_sequence,
                body=f"Question {index}?",
                message_kind=MessageKind.CLARIFICATION_QUESTION,
                question_batch_id=uuid4(),
                question_topic=f"topic-{index}",
                question_reason="Required evidence.",
                question_answer_mode=QuestionAnswerMode.FREE_TEXT,
                is_required=True,
            )
            answer = Message(
                id=uuid4(),
                conversation_id=self.conversation.id,
                sender_id=self.principal.user_id,
                reply_to_message_id=question.id,
                sender_type=MessageSenderType.USER,
                sequence_no=next_sequence + 1,
                body=f"Answer {index}",
                message_kind=MessageKind.CLARIFICATION_ANSWER,
                question_batch_id=question.question_batch_id,
            )
            note = Message(
                id=uuid4(),
                conversation_id=self.conversation.id,
                sender_id=self.principal.user_id,
                sender_type=MessageSenderType.USER,
                sequence_no=next_sequence + 2,
                body=f"History note {index}",
                message_kind=MessageKind.COMMENT,
            )
            self.session.add_all([question, answer, note])
            next_sequence += 3
        await self.session.commit()
        await self._refresh_clarification_fingerprint()

    async def _grant_data_owner(self) -> None:
        existing = await self.session.scalar(
            select(AccessAssignment).where(
                AccessAssignment.system_id == self.system.id,
                AccessAssignment.user_id == self.principal.user_id,
                AccessAssignment.role_key == RoleKey.DATA_OWNER,
                AccessAssignment.status == AssignmentStatus.ACTIVE,
            )
        )
        if existing is not None:
            return
        self.session.add(
            AccessAssignment(
                id=uuid4(),
                user_id=self.principal.user_id,
                workspace_id=None,
                system_id=self.system.id,
                role_key=RoleKey.DATA_OWNER,
                is_primary=True,
                status=AssignmentStatus.ACTIVE,
                assigned_by_id=self.principal.user_id,
            )
        )
        await self.session.commit()

    async def _seed_clarification(self) -> None:
        initial = Message(
            id=uuid4(),
            conversation_id=self.conversation.id,
            sender_id=self.principal.user_id,
            sender_type=MessageSenderType.USER,
            sequence_no=1,
            body="Create an India dormant-lead journey.",
            message_kind=MessageKind.COMMENT,
        )
        self.session.add(initial)
        await self.session.commit()
        sources = await SourceContextBuilder().build(
            self.session,
            self.principal,
            self.system.id,
            self.version_id,
            self.storage,
        )
        clarification = Execution(
            id=uuid4(),
            system_id=self.system.id,
            system_version_id=self.version_id,
            run_type="context_clarification",
            agent_key="clarification_agent",
            step_key="context.clarification",
            status="succeeded",
            input_hash=InputFingerprint.build(sources, [initial]),
            thread_id=str(self.conversation.id),
            checkpoint_id=str(uuid4()),
            provider_key="fake-provider",
            model_name="gemini-test",
            prompt_version="clarification-v1",
            correlation_id=uuid4(),
            completed_at=datetime.now(UTC),
        )
        question = Message(
            id=uuid4(),
            conversation_id=self.conversation.id,
            sender_type=MessageSenderType.AGENT,
            sequence_no=2,
            body="Which journey is in scope?",
            message_kind=MessageKind.CLARIFICATION_QUESTION,
            generated_by_execution_id=clarification.id,
            question_batch_id=UUID(clarification.checkpoint_id),
            question_topic="journey",
            question_reason="Needed for scope.",
            question_answer_mode=QuestionAnswerMode.FREE_TEXT,
            is_required=True,
        )
        answer = Message(
            id=uuid4(),
            conversation_id=self.conversation.id,
            sender_id=self.principal.user_id,
            reply_to_message_id=question.id,
            sender_type=MessageSenderType.USER,
            sequence_no=3,
            body="Dormant revival",
            message_kind=MessageKind.CLARIFICATION_ANSWER,
            question_batch_id=question.question_batch_id,
        )
        self.session.add_all([clarification, question, answer])
        await self.session.commit()
        self.initial = initial
        self.answer = answer
        self.question = question
        self.clarification = clarification


class ContextDecisionConcurrencyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = create_async_engine(db_config.get_database_url())
        suffix = uuid4().hex
        self.config = FoundationConfig(
            _env_file=None,
            AIAE_WORKSPACE_KEY=f"package-lock-{suffix}",
            DEV_IDENTITY_TENANT_ID=f"tenant-{suffix}",
            DEV_IDENTITY_OBJECT_ID=f"object-{suffix}",
            DEV_IDENTITY_EMAIL=f"admin-{suffix}@dev.metlife.com",
        )
        async with AsyncSession(self.engine, expire_on_commit=False) as session:
            seed = await FoundationSeedService.seed(session, self.config)
            await SourceCategorySeedService.seed(session)
            self.principal = await AuthService(self.config).resolve_current_principal(
                session
            )
            created = await SystemService.create(
                session,
                self.principal,
                SystemCreateRequest(
                    system_key=f"package-lock-{suffix[:8]}",
                    market_code="IN",
                    lifecycle_template_key="aiae-standard",
                    owners=[
                        SystemOwnerInput(
                            user_id=self.principal.user_id,
                            role_key=RoleKey.DATA_OWNER,
                            is_primary=True,
                        )
                    ],
                ),
                uuid4(),
            )
            system = await session.get(System, created.id)
            assert system is not None
            system.current_stage = LifecycleStage.CONTEXT
            conversation = Conversation(
                id=uuid4(),
                system_id=system.id,
                system_version_id=created.working_version_id,
                created_by_id=self.principal.user_id,
                stage_key=LifecycleStage.CONTEXT,
                view_key="clarification",
                status=ConversationStatus.OPEN,
            )
            session.add(conversation)
            await session.commit()

            helper = ContextPackageTests()
            helper.session = session
            helper.principal = self.principal
            helper.system = system
            helper.system_id = system.id
            helper.conversation = conversation
            helper.version_id = conversation.system_version_id
            helper.storage = MemoryStorage(session)
            await helper._seed_clarification()
            package = await helper._generate_package()
            await helper._grant_data_owner()

            self.workspace_id = seed.workspace_id
            self.user_id = seed.user_id
            self.system_id = system.id
            self.version_id = conversation.system_version_id
            self.conversation_id = conversation.id
            self.package_id = package.artifact_id
            self.approval_id = package.approval_id

    async def asyncTearDown(self) -> None:
        async with AsyncSession(self.engine) as session:
            await enable_database_maintenance(session)
            await clear_workspace_notifications(session, self.workspace_id)
            await session.execute(
                delete(AuditEvent).where(AuditEvent.workspace_id == self.workspace_id)
            )
            await session.execute(
                delete(Approval).where(Approval.system_id == self.system_id)
            )
            await session.execute(
                delete(Message).where(Message.conversation_id == self.conversation_id)
            )
            await session.execute(
                delete(ExecutionOperation).where(
                    ExecutionOperation.system_id == self.system_id
                )
            )
            await session.execute(
                delete(Execution).where(Execution.system_id == self.system_id)
            )
            await session.execute(
                delete(ArtifactObject).where(
                    ArtifactObject.artifact_id.in_(
                        select(Artifact.id).where(Artifact.system_id == self.system_id)
                    )
                )
            )
            await session.execute(
                delete(Artifact).where(Artifact.system_id == self.system_id)
            )
            await session.execute(
                delete(Conversation).where(Conversation.system_id == self.system_id)
            )
            await session.execute(
                delete(AccessAssignment).where(
                    (AccessAssignment.workspace_id == self.workspace_id)
                    | (AccessAssignment.system_id == self.system_id)
                )
            )
            await session.execute(
                update(System)
                .where(System.id == self.system_id)
                .values(working_version_id=None)
            )
            await session.execute(
                delete(SystemVersion).where(SystemVersion.system_id == self.system_id)
            )
            await session.execute(delete(System).where(System.id == self.system_id))
            await session.execute(
                delete(Workspace).where(Workspace.id == self.workspace_id)
            )
            await session.execute(delete(User).where(User.id == self.user_id))
            await session.commit()
        await self.engine.dispose()

    async def test_concurrent_decisions_allow_exactly_one_success(self) -> None:
        ready = asyncio.Event()

        async def decide():
            await ready.wait()
            async with AsyncSession(self.engine, expire_on_commit=False) as session:
                return await ContextApprovalService.decide(
                    session,
                    self.principal,
                    self.system_id,
                    self.conversation_id,
                    ContextPackageDecisionRequest(
                        package_artifact_id=self.package_id,
                        decision=ContextDecision.APPROVE,
                    ),
                    uuid4(),
                )

        tasks = [asyncio.create_task(decide()), asyncio.create_task(decide())]
        ready.set()
        results = await asyncio.gather(*tasks, return_exceptions=True)

        successes = [item for item in results if not isinstance(item, BaseException)]
        conflicts = [item for item in results if isinstance(item, ConflictError)]
        self.assertEqual(len(successes), 1)
        self.assertEqual(len(conflicts), 1)
        async with AsyncSession(self.engine) as session:
            approval = await session.get(Approval, self.approval_id)
            assert approval is not None
            self.assertEqual(approval.status, ApprovalStatus.APPROVED)


if __name__ == "__main__":
    unittest.main()
