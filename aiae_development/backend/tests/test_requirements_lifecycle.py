"""End-to-end Requirements lifecycle through the single agent stream."""

import hashlib
import json
from dataclasses import replace
from unittest.mock import patch
from uuid import UUID, uuid4

from sqlalchemy import func, select, update

from core.v1.services.agents.jobs.service import AgentRunService
from core.v1.services.agents.runtime.contracts import AIRequest, AIResult
from core.v1.services.agents.runtime.quality_review import (
    QualityReviewError,
    _group_item_findings,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    ReviewCoveragePatch,
    ReviewFinding,
)
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    RequirementOutput,
    RequirementsBaselineOutput,
)
from core.v1.services.agents.runtime.structured_response import parse_response
from core.v1.services.context.large_source_evidence import EvidenceFact, EvidenceFacts
from core.v1.services.lifecycle.artifact_decision_service import ArtifactDecisionService
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.services.lifecycle.execution_service import ExecutionHandle
from core.v1.services.lifecycle.generated_artifact_service import (
    StagedGeneratedArtifact,
)
from core.v1.services.lifecycle.persistence_cleanup import cleanup_failed_persistence
from core.v1.services.lifecycle.review_draft import (
    RECHECK_REQUIREMENTS,
    REQUIREMENTS_REVIEW_PENDING,
    require_editable_requirements,
)
from core.v1.services.lifecycle.summary import load_review_versions
from core.v1.services.requirements import generation_service as generation
from core.v1.services.requirements.story_generation import (
    DependencyPatch,
    StoryDetailPatch,
    StoryPlan,
)
from core.v1.services.requirements.story_revision import StoryRevision
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import StoredArtifactObject
from model.api.v1.context import DecideContextPackageAction
from model.api.v1.requirements import RequirementsDecisionRequest
from model.database.v1 import (
    AgentRun,
    Approval,
    Artifact,
    ArtifactObject,
    Conversation,
    EvidenceLink,
    Execution,
    SourceCategory,
    System,
    SystemVersion,
    WorkItem,
    WorkItemDependency,
)
from tests.agent_stream_fakes import parse_sse
from tests.agent_stream_results import (
    LifecycleProvider,
    _agent_result,
    requirements_result,
)
from tests.requirements_lifecycle_fixture import RequirementsLifecycleCase
from tests.test_stage_job_recovery import isolated_stage_worker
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
from utils.v1.errors import ConflictError, ProviderUnavailableError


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
    async def test_late_cleanup_preserves_committed_artifact_and_successful_execution(
        self,
    ):
        package_id = await self.approve_context()
        obj = await self.session.scalar(
            select(ArtifactObject).where(ArtifactObject.artifact_id == package_id)
        )
        run = await self.session.scalar(
            select(Execution).where(Execution.output_artifact_id == package_id)
        )
        self.assertEqual(run.status, "succeeded")
        stored = StoredArtifactObject(
            **{
                name: getattr(obj, name)
                for name in StoredArtifactObject.__dataclass_fields__
            }
        )
        run_id = run.id
        original = await ArtifactEvidenceService.read_verified(self.storage, obj)
        await cleanup_failed_persistence(
            self.session,
            StagedGeneratedArtifact(stored),
            self.storage,
            ExecutionHandle(run_id, run.system_id, run.input_hash),
            "persistence_failed",
        )
        self.assertEqual(
            await self.session.scalar(
                select(Execution.status).where(Execution.id == run_id)
            ),
            "succeeded",
        )
        await self.session.refresh(obj)
        self.assertEqual(
            await ArtifactEvidenceService.read_verified(self.storage, obj), original
        )

    async def test_approval_rechecks_the_version_after_acquiring_the_lock(self):
        await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        event = self._event_data(
            self.requirements_started_response, "requirements_completed"
        )
        system_id = self.system.id
        conversation_id = UUID(event["conversation_id"])
        artifact_id = UUID(event["requirement_baseline_artifact_id"])
        new_version = SystemVersion(
            system_id=system_id,
            version_no=2,
            status="draft",
            created_by_id=self.principal.user_id,
        )
        self.session.add(new_version)
        await self.session.commit()
        lock = SystemVersionLockService.lock_exact

        async def switch_then_lock(session, system, version):
            # Commit the competing switch after the first visibility query,
            # without updating the approval request's retained ORM objects.
            await session.execute(
                update(System)
                .where(System.id == system)
                .values(
                    working_version_id=new_version.id,
                    current_stage=LifecycleStage.CONTEXT,
                )
                .execution_options(synchronize_session=False)
            )
            await session.commit()
            return await lock(session, system, version)

        with (
            patch.object(
                SystemVersionLockService, "lock_exact", side_effect=switch_then_lock
            ),
            self.assertRaises(ConflictError),
        ):
            await ArtifactDecisionService.decide(
                self.session,
                self.principal,
                system_id,
                conversation_id,
                RequirementsDecisionRequest(
                    artifact_id=artifact_id, decision="approve"
                ),
                uuid4(),
                artifact_kind="requirement_baseline",
                gate_key="requirements",
            )
        self.assertEqual(
            await self.session.scalar(
                select(System.current_stage).where(System.id == system_id)
            ),
            LifecycleStage.CONTEXT,
        )
        self.assertEqual(
            set(
                await self.session.scalars(
                    select(Approval.status).where(Approval.subject_id == artifact_id)
                )
            ),
            {"pending"},
        )

    async def test_parallel_story_repair_precedes_the_only_full_review(self):
        original = LifecycleProvider.generate
        full_reviews = []
        rejected = []

        def baseline(source_id):
            result = requirements_result(source_id)
            first = result.output.requirements[0]
            second = first.model_copy(deep=True)
            second.requirement_id = "REQ-002"
            second.title = "Review access"
            for scenario in second.acceptance_scenarios:
                scenario.scenario_id = scenario.scenario_id.replace(
                    "REQ-001", "REQ-002"
                )
            result.output.requirements.append(second)
            return [result]

        async def generate(provider, request):
            result = await original(provider, request)
            if request.response_schema is RequirementOutput and request.recovery:
                return replace(
                    result,
                    output=result.output.model_copy(
                        update={"title": "Verified access"}
                    ),
                )
            if request.response_schema is ArtifactQualityReview:
                rows = json.loads(request.sources[-1].content).get("requirements", [])
                if len(rows) == 2:
                    full_reviews.append(rows)
                elif rows and rows[0]["title"] == "Review access":
                    rejected.append(rows[0]["requirement_id"])
                    result.output.findings.append(
                        ReviewFinding(
                            item_key="REQ-002",
                            location="/requirements/0/title",
                            issue="Clarify the access outcome",
                            evidence="Review access",
                            correction="Use Verified access",
                            severity="material",
                            confidence="high",
                        )
                    )
            return result

        with patch.object(LifecycleProvider, "generate", generate):
            await self.approve_context(baseline)
        self._event_data(self.requirements_started_response, "requirements_completed")
        self.assertEqual(rejected, ["REQ-002"])
        self.assertEqual(len(full_reviews), 1)
        self.assertEqual(full_reviews[0][1]["title"], "Verified access")

    async def test_exhausted_story_repairs_do_not_restart_planning(self):
        original = LifecycleProvider.generate
        calls = []

        async def generate(provider, request):
            if request.response_schema is StoryPlan:
                calls.append(request)
                raise ProviderUnavailableError("provider_invalid_response")
            return await original(provider, request)

        with patch.object(LifecycleProvider, "generate", generate):
            await self.approve_context()

        self.assertEqual(len(calls), 3)
        events = parse_sse(self.requirements_started_response.text)
        self.assertEqual(events[-1][0], "workflow_failed")
        self.assertNotIn("requirements_completed", [name for name, _ in events])

    async def test_new_retry_job_reuses_chunks_but_still_reviews_the_baseline(self):
        original = LifecycleProvider.generate
        drafted = []
        reviews = []

        async def generate(provider, request):
            if request.response_schema in (StoryPlan, RequirementOutput):
                drafted.append(request.response_schema)
            if request.response_schema is ArtifactQualityReview:
                candidate = request.sources[-1].content
                if "requirements" in json.loads(candidate):
                    reviews.append(candidate)
                    if len(reviews) == 1:
                        raise ProviderUnavailableError("provider_unavailable")
            return await original(provider, request)

        with patch.object(LifecycleProvider, "generate", generate):
            await self.approve_context()
            self.assertIn("workflow_failed", self.requirements_started_response.text)
            retry = await self._stream(
                {
                    "action": "retry_current_step",
                    "conversation_id": str(self.conversation.id),
                }
            )
        self._event_data(retry, "requirements_completed")
        self.assertEqual(drafted, [StoryPlan, RequirementOutput])
        self.assertEqual(len(reviews), 2)
        self.assertEqual(reviews[0], reviews[1])

    async def test_invalid_review_retries_the_same_plan_and_draft(self) -> None:
        original_generate = LifecycleProvider.generate
        review_inputs: dict[str, list[str]] = {"stories": [], "requirements": []}
        draft_steps = []

        async def generate(provider, request: AIRequest) -> AIResult:
            if request.response_schema in (
                StoryPlan,
                RequirementOutput,
                RequirementsBaselineOutput,
            ):
                draft_steps.append(request.response_schema)
            if request.response_schema is ArtifactQualityReview:
                candidate = request.sources[-1].content
                assert isinstance(candidate, str)
                output = json.loads(candidate)
                for field, inputs in review_inputs.items():
                    if field in output:
                        inputs.append(candidate)
                        if len(inputs) == 1:
                            raise ProviderUnavailableError("provider_invalid_response")
                        break
            return await original_generate(provider, request)

        with patch.object(LifecycleProvider, "generate", generate):
            await self.approve_context()

        self._event_data(self.requirements_started_response, "requirements_completed")
        self.assertEqual(draft_steps, [StoryPlan, RequirementOutput])
        for inputs in review_inputs.values():
            self.assertEqual(len(inputs), 2)
            self.assertEqual(inputs[0], inputs[1])

    async def test_unusable_final_review_does_not_rewrite_or_publish_draft(
        self,
    ) -> None:
        original_generate = LifecycleProvider.generate
        review_count = 0
        full_rewrites = 0

        async def generate(provider, request: AIRequest) -> AIResult:
            nonlocal review_count, full_rewrites
            if request.response_schema is RequirementsBaselineOutput:
                full_rewrites += 1
            if request.response_schema is ReviewCoveragePatch:
                review_count += 1
                return _agent_result(
                    ReviewCoveragePatch(corrections=[], missing_coverage=[]), "p"
                )
            result = await original_generate(provider, request)
            if request.response_schema is ArtifactQualityReview:
                candidate = request.sources[-1].content
                assert isinstance(candidate, str)
                if "requirements" in json.loads(candidate):
                    review_count += 1
                    review = result.output.model_copy(deep=True)
                    review.coverage[0].candidate_quote = "Absent from the draft."
                    return replace(result, output=review)
            return result

        with patch.object(LifecycleProvider, "generate", generate):
            await self.approve_context()

        events = parse_sse(self.requirements_started_response.text)
        self.assertEqual(events[-1][0], "workflow_failed")
        self.assertNotIn("requirements_completed", [name for name, _ in events])
        self.assertEqual(review_count, 3)
        self.assertEqual(full_rewrites, 0)
        self.assertIsNone(
            await self.session.scalar(
                select(Approval.id).where(
                    Approval.system_id == self.system.id,
                    Approval.gate_key == "requirements",
                )
            )
        )

    async def test_circular_requirements_are_repaired_without_rewriting_other_stories(
        self,
    ):
        original_generate = LifecycleProvider.generate
        repaired_ids = []
        full_rewrites = 0

        def cyclic_baseline(context_id):
            result = requirements_result(context_id)
            original = result.output.requirements[0]
            stories = []
            for key, title, dependencies in (
                ("REQ-001", "Reviewer approval", ["REQ-002"]),
                ("REQ-002", "Mock update", ["REQ-001"]),
                ("REQ-003", "Record lookup", []),
            ):
                scenarios = [
                    scenario.model_copy(
                        update={
                            "scenario_id": scenario.scenario_id.replace("REQ-001", key)
                        }
                    )
                    for scenario in original.acceptance_scenarios
                ]
                stories.append(
                    original.model_copy(
                        update={
                            "requirement_id": key,
                            "title": title,
                            "dependencies": dependencies,
                            "acceptance_scenarios": scenarios,
                        }
                    )
                )
            return [
                replace(
                    result,
                    output=result.output.model_copy(update={"requirements": stories}),
                )
            ]

        async def generate(provider, request: AIRequest) -> AIResult:
            nonlocal full_rewrites
            if request.response_schema is RequirementsBaselineOutput:
                full_rewrites += 1
            if request.response_schema is DependencyPatch:
                edit = DependencyPatch(
                    updates=[{"requirement_id": "REQ-001", "prerequisites": []}]
                )
                repaired_ids.extend(item.requirement_id for item in edit.updates)
                return replace(provider.planned_result, output=edit)
            return await original_generate(provider, request)

        with patch.object(LifecycleProvider, "generate", generate):
            await self.approve_context(cyclic_baseline)

        response = self.requirements_started_response
        self.assertIsNotNone(
            self._event_data(response, "requirements_completed"), response.text
        )
        self.assertEqual(repaired_ids, ["REQ-001"])
        self.assertEqual(full_rewrites, 0)

    async def test_last_review_keeps_readable_stories_and_rechecks_the_named_scenario(
        self,
    ):
        error = QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="Private evidence quote",
                        candidate_location="/requirements/0/acceptance_scenarios/0/given",
                        status="conflict",
                        explanation="Missing precondition",
                    )
                ],
                decision_checks=[],
                findings=[
                    dict(
                        item_key="REQ-001",
                        location="/requirements/0/acceptance_scenarios/0/given",
                        issue="Missing precondition",
                        correction="Specify granted consent.",
                        evidence="Private evidence quote",
                        severity="minor",
                        confidence="high",
                    )
                ],
            )
        )
        error.retry_stopped = True
        review_provider = None

        async def reject(provider, request, candidate, **options):
            nonlocal review_provider
            review_provider = provider
            error.item_reviews = _group_item_findings(error.review, candidate, [])
            raise error

        with patch(
            "core.v1.services.requirements.generation_service.review_artifact",
            side_effect=reject,
        ):
            context_id = await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        events = parse_sse(self.requirements_started_response.text)
        self.assertEqual(events[-1][0], "waiting_for_requirements_approval", events)
        self.assertNotIn("workflow_failed", [name for name, _ in events])
        self.assertIn(
            REQUIREMENTS_REVIEW_PENDING, [data.get("message") for name, data in events]
        )
        version_id = self.system.working_version_id
        thread = self.conversation.id

        async def versions():
            return await load_review_versions(
                self.session, self.system.id, version_id, "requirement_baseline"
            )

        (held,) = await versions()
        artifact_id = held["artifact_id"]
        self.assertFalse(held["review_incomplete"])
        self.assertEqual(held["review_findings"][0]["scenario_id"], "REQ-001-SC-01")
        self.assertNotIn("Private evidence quote", str(held))
        self.assertEqual(
            [k for k in self.storage.values if k.startswith("baseline-review/")],
            [f"baseline-review/held/{artifact_id}.json"],
        )
        snapshot = await ArtifactEvidenceService.load(
            self.session,
            self.principal,
            self.system.id,
            thread,
            self.storage,
            artifact_kind="context_package",
            output_kind="requirement_baseline",
            include_decisions=False,
        )

        async def recover(inputs):
            return await generation._published_rejection(
                self.session,
                self.storage,
                inputs,
                review_provider,
                self.system.id,
                thread,
            )

        self.assertIsNotNone((await recover(snapshot))[0])
        for changed in (
            replace(snapshot, object_id=uuid4()),
            replace(
                snapshot,
                source=replace(snapshot.source, content="A different approved answer."),
            ),
            replace(
                snapshot,
                prior=replace(
                    snapshot.prior,
                    source=replace(snapshot.prior.source, content="Edited draft."),
                ),
            ),
        ):
            self.assertIsNone((await recover(changed))[0])
        with patch.object(generation, "_REQUIREMENTS_REVIEW_CONTRACT", "new-review"):
            self.assertIsNone((await recover(snapshot))[0])
        await self.assert_gate(artifact_id, [context_id], "requirements")
        with self.assertRaisesRegex(ConflictError, "before approval"):
            await require_editable_requirements(self.session, artifact_id)
        for by_policy in (True, False):
            with self.assertRaisesRegex(ConflictError, "before approval"):
                await ArtifactDecisionService.decide(
                    self.session,
                    self.principal,
                    self.system.id,
                    thread,
                    RequirementsDecisionRequest(
                        artifact_id=artifact_id, decision="approve"
                    ),
                    uuid4(),
                    artifact_kind="requirement_baseline",
                    gate_key="requirements",
                    by_policy=by_policy,
                )
            await self.session.refresh(self.system)
        self.provider = LifecycleProvider(
            [
                _agent_result(
                    StoryDetailPatch(
                        edits=[
                            dict(
                                requirement_id="REQ-001",
                                location=error.review.findings[0].location,
                                text="The lead has granted consent.",
                            )
                        ]
                    ),
                    "edit",
                )
            ]
        )
        corrected = await self.decide(
            thread,
            "decide_requirements",
            artifact_id,
            decision="request_changes",
            revise_after_request=True,
            comment=RECHECK_REQUIREMENTS,
        )
        self.assertEqual(
            parse_sse(corrected.text)[-1][0],
            "waiting_for_requirements_approval",
            corrected.text,
        )
        self.assertFalse(
            any(r.response_schema is StoryRevision for r in self.provider.requests)
        )
        revision = next(
            r for r in self.provider.requests if r.response_schema is StoryDetailPatch
        )
        self.assertIn("Specify granted consent.", str(revision.messages))
        self.assertIn("Build an India lead-nurturing journey.", str(revision.messages))
        self.assertNotIn(RECHECK_REQUIREMENTS, str(revision.messages))
        latest, previous = await versions()
        self.assertNotIn("review_findings", latest)
        self.assertEqual(previous["review_findings"], held["review_findings"])
        await require_editable_requirements(self.session, latest["artifact_id"])

    async def test_repeat_review_outage_keeps_draft_and_rechecks_without_rewriting(
        self,
    ):
        context_id = await self.draft_context()
        self.provider = LifecycleProvider([requirements_result(context_id)])
        worker, _ = isolated_stage_worker(self)
        submitted = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            DecideContextPackageAction(
                action="decide_context_package",
                conversation_id=self.conversation.id,
                package_artifact_id=context_id,
                decision=ContextDecision.APPROVE,
            ),
            uuid4(),
        )
        run = await self.session.get(AgentRun, submitted.id)
        with (
            patch(
                "core.v1.services.requirements.generation_service.review_artifact",
                side_effect=ProviderUnavailableError("provider_timeout"),
            ),
            patch.object(
                self.provider, "generate", wraps=self.provider.generate
            ) as model,
        ):
            await worker.run_once()
            await self.session.refresh(run)
            self.assertEqual(run.status, "queued")
            await worker.run_once()
            await self.session.refresh(run)
        calls = [call.args[0].response_schema for call in model.await_args_list]
        self.assertEqual(calls.count(StoryPlan), 1)
        self.assertEqual(calls.count(RequirementOutput), 1)
        self.assertEqual(run.status, "waiting_human", run.current_message)
        (held,) = await load_review_versions(
            self.session,
            self.system.id,
            self.system.working_version_id,
            "requirement_baseline",
        )
        self.assertTrue(held["review_incomplete"])
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        rechecked = await self.decide(
            self.conversation.id,
            "decide_requirements",
            held["artifact_id"],
            decision="request_changes",
            revise_after_request=True,
            comment=RECHECK_REQUIREMENTS,
        )
        self.assertEqual(
            parse_sse(rechecked.text)[-1][0],
            "waiting_for_requirements_approval",
            rechecked.text,
        )
        self.assertFalse(
            any(r.response_schema is StoryRevision for r in self.provider.requests)
        )
        latest, _ = await load_review_versions(
            self.session,
            self.system.id,
            self.system.working_version_id,
            "requirement_baseline",
        )
        self.assertNotIn("review_incomplete", latest)

    async def test_worker_resumes_failed_review_without_redrafting_requirements(self):
        package_id = await self.draft_context()
        self.provider = LifecycleProvider([requirements_result(package_id)] * 2)
        worker, _ = isolated_stage_worker(self)
        submitted = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            DecideContextPackageAction(
                action="decide_context_package",
                conversation_id=self.conversation.id,
                package_artifact_id=package_id,
                decision=ContextDecision.APPROVE,
            ),
            uuid4(),
        )
        run = await self.session.get(AgentRun, submitted.id)
        original = self.provider.generate
        reviews = []
        draft_calls = []
        correction = None
        patches = 0

        async def generate(request):
            nonlocal correction, patches
            if request.response_schema is ReviewCoveragePatch:
                patches += 1
                reviews.append(request.sources[-1].content)
                return _agent_result(
                    correction
                    if patches == 3
                    else ReviewCoveragePatch(corrections=[], missing_coverage=[]),
                    "p",
                )
            if request.response_schema in (StoryPlan, RequirementOutput):
                draft_calls.append(request.response_schema)
            result = await original(request)
            if request.response_schema is ArtifactQualityReview:
                candidate = request.sources[-1].content
                if "requirements" in json.loads(candidate):
                    reviews.append(candidate)
                    correction = ReviewCoveragePatch.model_validate(
                        {
                            "corrections": [
                                {
                                    "coverage_index": 0,
                                    **result.output.coverage[0].model_dump(),
                                }
                            ],
                            "missing_coverage": [],
                        }
                    )
                    output = result.output.model_copy(deep=True)
                    output.coverage[0].candidate_quote = "Absent from the draft."
                    return replace(result, output=output)
            return result

        with patch.object(self.provider, "generate", side_effect=generate):
            await worker.run_once()
            await self.session.refresh(run)
            self.assertEqual(run.status, "queued", run.error_code)
            saved = [
                key for key in self.storage.values if key.startswith("baseline-review/")
            ]
            self.assertEqual(len(saved), 1)
            await worker.run_once()
            await self.session.refresh(run)

        self.assertEqual(run.status, "waiting_human", run.error_code)
        self.assertEqual(draft_calls, [StoryPlan, RequirementOutput])
        self.assertEqual(len(reviews), 4)
        self.assertEqual(patches, 3)
        self.assertEqual(len(set(reviews)), 1)
        self.assertNotIn(saved[0], self.storage.values)

    async def test_requirement_generation_retries_invalid_story_format(self) -> None:
        def results(context_id):
            valid = requirements_result(context_id)
            invalid_output = valid.output.model_copy(deep=True)
            invalid_output.requirements[0].description = "Contact leads with consent."
            edit = StoryRevision(requirements=valid.output.requirements)
            return [replace(valid, output=invalid_output), replace(valid, output=edit)]

        with patch(
            "core.v1.services.requirements.generation_service.review_artifact",
            wraps=review_artifact,
        ) as reviewer:
            await self.approve_context(results)
            started = self.requirements_started_response

        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()

        reviewed_request = reviewer.call_args.args[1]
        self.assertFalse(
            any(
                "previous candidate failed" in message.text
                for message in reviewed_request.messages
            )
        )

        self.assertEqual(started.status_code, 200, started.text)
        self.assertIsNotNone(self._event_data(started, "requirements_completed"))
        self.assertEqual(len(self.provider.requests), 2)

    async def test_long_story_title_is_corrected_before_saving(self) -> None:
        from core.v1.services.requirements.story_generation import StoryTitle

        original_generate = LifecycleProvider.generate
        boundary_title = "Lead consent".ljust(240, "x")
        stories = []

        async def generate(provider, request):
            if request.response_schema not in (RequirementOutput, StoryTitle):
                return await original_generate(provider, request)
            if not stories:
                result = await original_generate(provider, request)
                stories.append(result)
                long_story = result.output.model_dump(mode="json")
                long_story["title"] = boundary_title + "x"
                return replace(
                    result,
                    output=parse_response(json.dumps(long_story), RequirementOutput),
                )

            self.assertIs(request.response_schema, StoryTitle)
            self.assertEqual(request.sources, ())
            self.assertEqual(
                json.loads(request.messages[-1].text), {"title": boundary_title + "x"}
            )
            self.assertIn("240 characters", request.system_instruction)
            result = stories[0]
            stories.append(result)
            return replace(
                result,
                output=StoryTitle(title=boundary_title),
            )

        self.assertEqual(len(boundary_title), 240)
        with patch.object(LifecycleProvider, "generate", new=generate):
            await self.approve_context()

        self._event_data(self.requirements_started_response, "requirements_completed")
        self.assertEqual(len(stories), 2)
        item = await self.session.scalar(
            select(WorkItem).where(
                WorkItem.system_version_id == self.system.working_version_id,
                WorkItem.item_key == stories[0].output.requirement_id,
            )
        )
        self.assertIsNotNone(item)
        self.assertEqual(item.title, boundary_title)
        self.assertIn(stories[0].output.description, item.description)
        self.assertNotIn("Changed by retry", item.description)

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
        context_provider = self.provider

        await self.approve_context()
        evidence_requests = [
            request
            for request in context_provider.requests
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
                    for request in context_provider.requests
                    if request.response_schema is ContextPackageOutput
                ]
            ),
            1,
        )
        self.assertEqual(
            len([key for key in self.storage.values if key.endswith(".ledger.json")]),
            1,
        )

        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        started = self.requirements_started_response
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

    async def test_requirement_gate_advances_to_data_design(self) -> None:
        context_id = await self.approve_context(
            lambda package_id: [requirements_result(package_id)]
        )
        self.grant_roles(RoleKey.BUSINESS_OWNER, RoleKey.QA_LEAD)
        await self.session.commit()
        started = self.requirements_started_response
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
                "Checking capability completeness before drafting stories",
                "Drafting 1 user story",
                "Drafted 1 of 1 user stories",
                "Checking each story for detail and traceability",
                "Saving the completed user stories",
                "The user stories are ready",
            ],
        )
        conversation_id = UUID(str(requirement_event["conversation_id"]))
        requirement_id = UUID(
            str(requirement_event["requirement_baseline_artifact_id"])
        )
        self.assertEqual(
            parse_sse(started.text)[-1][0],
            "waiting_for_requirements_approval",
        )
        await self.assert_gate(requirement_id, [context_id], "requirements")

        approved = await self.decide(
            conversation_id, "decide_requirements", requirement_id
        )
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual(parse_sse(approved.text)[-1][0], "waiting_for_data_sources")

        await self.session.refresh(self.system)
        conversation = await self.session.get(Conversation, conversation_id)
        assert conversation is not None
        self.assertEqual(self.system.current_stage, LifecycleStage.DATA_DESIGN)
        self.assertEqual(conversation.status, ConversationStatus.OPEN)
        self.assertEqual(
            await self.session.scalar(
                select(func.count(WorkItem.id)).where(
                    WorkItem.system_version_id == self.system.working_version_id
                )
            ),
            1,
        )
        self.assertEqual(
            await self.session.scalar(
                select(func.count(EvidenceLink.id)).where(
                    EvidenceLink.system_id == self.system.id
                )
            ),
            1,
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
            0,
        )
        statuses = set(
            await self.session.scalars(
                select(WorkItem.status).where(
                    WorkItem.system_version_id == self.system.working_version_id
                )
            )
        )
        self.assertEqual(statuses, {"approved"})
