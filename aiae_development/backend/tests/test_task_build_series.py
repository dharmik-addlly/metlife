"""Two-task scheduling resumes saved source and never overtakes a blocked merge."""

import asyncio
import unittest
from dataclasses import asdict, replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from config.v1.build_config import BuildConfig
from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.build.correction_review import CorrectionCriteria
from core.v1.services.build.schemas import (
    BuildBundle,
    BuildCheck,
    BuildDiagnosis,
    BuildReview,
    ProjectFile,
    TaskBuildExecution,
    TaskBuildResult,
    VerificationRevision,
)
from core.v1.services.build.task_generation import (
    _active_executions,
    _can_retry_source_failure,
    _first_review_repair,
    _reviewed_revision,
    _TaskArtifactCache,
    draft_task_series,
    saved_build_failure,
    task_prior,
)
from core.v1.services.build.task_revision import (
    retains_reviewed_qa,
    reviewed_head_qa,
    revision_baseline_digest,
    revision_draft_seed,
)
from core.v1.services.build.task_scope import TaskBuildScope
from core.v1.services.build.validation import files_hash, input_manifest
from core.v1.services.github.task_delivery import _require_merged_predecessor
from core.v1.services.planning.schemas import PlanningBundle
from core.v1.storage.bytes_reader import BytesAsyncReader
from model.api.v1.code_change import CodeReviewAssessment, CodeReviewFinding
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.test_build import project, reviewed_outcome, verification
from tests.test_build_resilience import check
from utils.v1.enum import ArtifactClassification, ArtifactStorageStatus
from utils.v1.errors import BuildChecksFailedError, BuildDecisionRequired, ConflictError


class TaskSeriesTests(unittest.IsolatedAsyncioTestCase):
    async def test_unassigned_revision_never_starts_a_task_or_integrated_build(self):
        evidence = replace(
            build_evidence(),
            review_messages=(AIMessage("user", "Already resolved."),),
        )
        session = AsyncMock()
        session.scalar.return_value = None
        prefix = "core.v1.services.build.task_generation."
        prior = SimpleNamespace(task_results=["TASK-001"], status="checks_failed")
        with (
            patch(prefix + "_load_task_history", return_value=(None, {}, [])),
            patch(prefix + "previous_build", return_value=prior),
            patch(prefix + "revision_selection", return_value=None),
            patch(prefix + "ExecutionService.start_tasks") as start,
            patch(prefix + "draft_build") as draft,
            patch(prefix + "GitHubClient") as client,
        ):
            result = await draft_task_series(
                session,
                Mock(),
                uuid4(),
                uuid4(),
                Mock(),
                MemoryArtifactStorage(),
                uuid4(),
                evidence,
                BuildConfig(_env_file=None, AIAE_BUILD_TASK_DELIVERY_REQUIRED=False),
            )
        self.assertIsNone(result)
        self.assertEqual(prior.status, "checks_failed")
        start.assert_not_awaited()
        draft.assert_not_awaited()
        client.assert_not_called()

    async def test_no_revision_stays_open_without_check_or_approval_events(self):
        from core.v1.services.agents.nodes.build import build_agent
        from core.v1.services.agents.workflow.events import AgentEventFormatter
        from core.v1.services.build import generation

        evidence = build_evidence()
        sid, cid = uuid4(), uuid4()
        events = []
        session = AsyncMock()
        runtime = SimpleNamespace(
            context=Mock(
                session=session,
                principal=SimpleNamespace(
                    is_workspace_admin=True, workspace_id=uuid4()
                ),
                approved_plan_id=None,
                storage=MemoryArtifactStorage(),
            ),
            stream_writer=events.append,
        )
        with (
            patch.object(
                generation,
                "BuildConfig",
                return_value=SimpleNamespace(
                    AIAE_BUILD_ENABLED=True,
                    AIAE_BUILD_TASK_EXECUTION_ENABLED=True,
                ),
            ),
            patch.object(
                generation.ArtifactEvidenceService, "load", return_value=evidence
            ),
            patch.object(generation, "build_decision_answers", return_value=()),
            patch.object(generation, "prior_owner_replies", return_value=()),
            patch.object(
                generation.ExecutionService,
                "start",
                return_value=SimpleNamespace(id=uuid4()),
            ),
            patch.object(generation, "prepare_build", return_value=evidence),
            patch.object(generation, "draft_task_series", return_value=None),
            patch.object(generation.GeneratedArtifactService, "stage_json") as stage,
            patch.object(generation.ArtifactPersistence, "persist") as persist,
        ):
            result = await build_agent(
                {"system_id": str(sid), "conversation_id": str(cid)}, runtime
            )
        self.assertEqual(result, {"phase": "build_revision", "approval_ids": []})
        self.assertEqual(events[-1]["step"], "no_applicable_revision")
        self.assertIn("review remains open", events[-1]["message"])
        self.assertEqual(
            session.execute.await_args.args[0].compile().params["status"], "blocked"
        )
        self.assertEqual(
            AgentEventFormatter._events_for_update(
                "revise_build", {"build_agent": result}, sid, cid
            ),
            [],
        )
        result["build_artifact_id"] = str(uuid4())
        self.assertEqual(
            [
                e.name
                for e in AgentEventFormatter._events_for_update(
                    "revise_build", {"build_agent": result}, sid, cid
                )
            ],
            ["build_completed", "build_checks_failed"],
        )
        stage.assert_not_awaited()
        persist.assert_not_awaited()

    async def test_stop_closes_only_unintegrated_execution_handles(self):
        session = object()
        pending, finished = object(), object()
        with (
            patch(
                "core.v1.services.build.task_generation.ExecutionService.fail",
                new_callable=AsyncMock,
            ) as fail,
            self.assertRaises(asyncio.CancelledError),
        ):
            async with _active_executions(session) as handles:
                handles["TASK-001"] = finished
                handles["TASK-002"] = pending
                handles.pop("TASK-001")
                raise asyncio.CancelledError()
        fail.assert_awaited_once()
        self.assertEqual(fail.await_args.args, (session, pending))
        self.assertEqual(fail.await_args.kwargs["error_code"], "execution_blocked")

    async def test_task_prior_reuses_verified_bytes_for_current_storage_identity(self):
        evidence = build_evidence()
        system_id = uuid4()
        bundle = BuildBundle(
            prompt_version="unit",
            inputs=input_manifest(evidence),
            status="checks_passed",
            project=project(),
            verification=verification(),
            checks=[check(passed=True)],
            model_calls=0,
            latency_ms=0,
            workspace_key="cache-test",
        )
        content = bundle.model_dump_json()
        storage = MemoryArtifactStorage()
        stored = await storage.save(
            object_key="task-build.json",
            content=BytesAsyncReader(content.encode()),
            content_type="application/json",
        )
        artifact = SimpleNamespace(
            id=uuid4(),
            classification=ArtifactClassification.INTERNAL,
            original_filename="task-build.json",
        )
        obj = SimpleNamespace(
            id=uuid4(), storage_status=ArtifactStorageStatus.AVAILABLE, **asdict(stored)
        )
        cache = _TaskArtifactCache()
        with (
            patch(
                "core.v1.services.build.task_generation.latest_artifact_object",
                new=AsyncMock(return_value=(artifact, obj)),
            ) as latest,
            patch.object(storage, "stream", wraps=storage.stream) as stream,
        ):
            cache.remember_saved(artifact.id, stored, content, bundle)
            prior, resumed = await task_prior(None, system_id, evidence, storage, cache)
            self.assertEqual(prior.object_id, obj.id)
            self.assertIs(resumed, bundle)
            stream.assert_not_called()

            obj.blob_version_id = "2"
            _, resumed = await task_prior(None, system_id, evidence, storage, cache)
            self.assertEqual(resumed, bundle)
            _, cached = await task_prior(None, system_id, evidence, storage, cache)
            self.assertIs(cached, resumed)
            stream.assert_called_once_with(stored.object_key)

            obj.checksum_sha256 = "0" * 64
            with self.assertRaisesRegex(ConflictError, "does not match its record"):
                await task_prior(None, system_id, evidence, storage, cache)
            obj.checksum_sha256 = stored.checksum_sha256
            obj.storage_status = ArtifactStorageStatus.DELETED
            await storage.delete(stored.object_key)
            with self.assertRaises(KeyError):
                await task_prior(None, system_id, evidence, storage, cache)
            self.assertEqual(stream.call_count, 3)
            self.assertEqual(latest.await_count, 5)

    async def test_saved_siblings_resume_together_and_recheck_after_serial_delivery(
        self,
    ):
        await self._run_siblings(saved_retries=True)

    async def test_fresh_siblings_publish_first_finished_and_recheck_slower_source(
        self,
    ):
        async with asyncio.timeout(3):
            await self._run_siblings(saved_retries=False)

    async def test_business_decision_holds_dependants_while_sibling_is_delivered(self):
        async with asyncio.timeout(3):
            await self._run_siblings(saved_retries=False, decision_hold=True)

    async def _run_siblings(self, *, saved_retries, decision_hold=False):
        task_numbers = range(1, 6 if decision_hold else 4)
        evidence = build_evidence(
            requirements={f"REQ-{n:03}": f"Feature {n}" for n in task_numbers},
            cases={f"TC-{n:03}": f"REQ-{n:03}: Feature {n}" for n in task_numbers},
        )
        plan = PlanningBundle.model_validate_json(
            evidence.additional[-1].source.content
        )
        first, left, right, *dependants = plan.plan.tasks
        for n, task in enumerate(plan.plan.tasks, 1):
            task.test_ids = [f"TC-{n:03}"]
            task.depends_on = [] if task == first else [first.task_id]
        dependency = right
        for child in dependants:
            child.depends_on = [dependency.task_id]
            dependency = child
        ids = {t.test_ids[0] for t in plan.plan.tasks}
        assigned = verification()
        assigned.cases = [
            assigned.cases[0].model_copy(
                update={"test_id": t.test_ids[0], "test_name": f"test_{n}"}
            )
            for n, t in enumerate(plan.plan.tasks)
        ]
        head = "a" * 40
        bound = SimpleNamespace(base_sha=head, repository_full_name="example/project")
        session = SimpleNamespace(
            info={},
            scalar=AsyncMock(return_value=bound),
            refresh=AsyncMock(),
            add_all=Mock(),
            commit=AsyncMock(),
            rollback=AsyncMock(),
        )
        records = {}
        artifacts = {}

        def save(value):
            artifact = uuid4()
            records[value.task_execution.task_id] = (artifact, value)
            artifacts[artifact] = value
            return artifact

        def candidate(scope, source, qa, *, passed, revisions=()):
            _, metadata = scope.constrain(plan, ids)
            measured = check(passed=passed).model_copy(
                update={
                    "project_sha256": files_hash(source.files),
                    "verification_sha256": files_hash(qa.files),
                    "executed_test_ids": metadata.active_test_ids,
                }
            )
            return BuildBundle(
                prompt_version="unit",
                inputs=input_manifest(evidence),
                status="checks_passed" if passed else "checks_failed",
                project=source,
                verification=qa,
                verification_revisions=list(revisions),
                checks=[measured],
                model_calls=1,
                latency_ms=1,
                workspace_key=uuid4().hex,
                task_execution=metadata,
            )

        common = candidate(TaskBuildScope(first, ()), project(), assigned, passed=True)
        first_artifact = save(common)
        saved = {}
        for task in (left, right):
            source = common.project.model_copy(deep=True)
            source.files.append(
                ProjectFile(path=f"{task.task_id}.txt", content="saved private edit")
            )
            source.tasks.append(
                source.tasks[0].model_copy(
                    update={
                        "task_id": task.task_id,
                        "requirement_ids": task.requirement_ids,
                        "paths": [source.files[-1].path],
                    }
                )
            )
            qa = assigned.model_copy(deep=True)
            revisions = []
            if task == right:
                qa.files[0].content += "\n# Independently corrected fixture"
                revisions = [
                    VerificationRevision(
                        previous_sha256=files_hash(assigned.files),
                        revised_sha256=files_hash(qa.files),
                        changed_paths=[qa.files[0].path],
                        explanation="Reviewed evidence",
                        task_id=task.task_id,
                    )
                ]
            saved[task.task_id] = candidate(
                TaskBuildScope(
                    task, (first.task_id,), common, str(first_artifact), head
                ),
                source,
                qa,
                passed=False,
                revisions=revisions,
            )
            if saved_retries:
                save(saved[task.task_id])

        leader, follower = (left, right) if saved_retries else (right, left)
        published = asyncio.Event()
        decision_recorded = asyncio.Event()
        started = []
        rechecked = []
        all_started = asyncio.Event()

        async def build(*args, task_scope):
            name, prior = task_scope.task.task_id, task_scope.previous
            if task_scope.base_sha == head:
                self.assertIs(prior, saved[name] if saved_retries else common)
                self.assertEqual(task_scope.delivered_artifact_id, str(first_artifact))
                if saved_retries:
                    self.assertNotEqual(
                        task_scope.previous_artifact_id, str(first_artifact)
                    )
                started.append(name)
                if len(started) == 2:
                    all_started.set()
                await asyncio.wait_for(all_started.wait(), 2)
                if decision_hold and name == leader.task_id:
                    raise BuildDecisionRequired("Choose a workflow", "scope", ["DEC-1"])
                if decision_hold:
                    await decision_recorded.wait()
                elif not saved_retries and name == follower.task_id:
                    await published.wait()
                prior = saved[name]
            else:
                rechecked.append(name)
                self.assertEqual(name, follower.task_id)
                self.assertEqual(prior.status, "checks_failed")
                self.assertEqual(
                    prior.verification_revisions,
                    saved[right.task_id].verification_revisions,
                )
                self.assertTrue(
                    {f"{t.task_id}.txt" for t in (left, right)}
                    <= {f.path for f in prior.project.files}
                )
            return _agent_result(
                candidate(
                    task_scope,
                    prior.project,
                    prior.verification,
                    passed=True,
                    revisions=prior.verification_revisions,
                ),
                "r",
            )

        async def latest(*args):
            key = next(reversed(artifacts))
            return SimpleNamespace(artifact_id=key), artifacts[key]

        async def persist(*args, **kwargs):
            return SimpleNamespace(artifact_id=save(args[-2].output))

        delivered = []

        async def status(*args):
            return (
                {"status": "merged", "merge_sha": head}
                if args[-1] == first_artifact
                else {}
            )

        async def deliver(session, principal, system_id, artifact, *args, **kwargs):
            bundle = artifacts[artifact]
            self.assertEqual(bundle.task_execution.base_sha, bound.base_sha)
            self.assertTrue(bundle.checks[-1].passed)
            delivered.append(bundle.task_execution.task_id)
            published.set()
            bound.base_sha = str(len(delivered)) * 40
            return {"status": "merged", "merge_sha": bound.base_sha}

        async def record_failure(session, handle, error):
            decision_recorded.set()
            return error

        path = "core.v1.services.build.task_generation."
        with (
            patch(
                path + "record_provider_failure", side_effect=record_failure
            ) as record,
            patch(path + "source_contract", return_value=(plan, ids)),
            patch(
                path + "GitHubConfig",
                return_value=SimpleNamespace(
                    GITHUB_AUTO_DELIVERY=True, GITHUB_HTTP_TIMEOUT_SECONDS=1
                ),
            ),
            patch(
                path + "_load_task_history",
                AsyncMock(return_value=(None, dict(records), [])),
            ),
            patch(path + "task_prior", side_effect=latest),
            patch(path + "persist_task", side_effect=persist),
            patch(path + "draft_build", side_effect=build),
            patch(path + "delivery_status", side_effect=status),
            patch(path + "deliver_build", side_effect=deliver),
            patch(path + "retire_workspace"),
        ):
            pending = draft_task_series(
                session,
                None,
                uuid4(),
                uuid4(),
                None,
                None,
                uuid4(),
                evidence,
                BuildConfig(_env_file=None),
            )
            if decision_hold:
                with self.assertRaises(BuildDecisionRequired) as raised:
                    await pending
                self.assertEqual(raised.exception.decision_ids, ["DEC-1"])
                gap = raised.exception.build_gaps
                self.assertEqual(
                    gap["checked_tasks"], [first.task_id, follower.task_id]
                )
                self.assertEqual(gap["blocked_tasks"], [t.task_id for t in dependants])
                self.assertEqual(gap["failed_tasks"], [leader.task_id])
                self.assertEqual(delivered, [follower.task_id])
                self.assertCountEqual(started, [left.task_id, right.task_id])
                record.assert_awaited_once()
                return
            result = await pending
        self.assertCountEqual(started, [left.task_id, right.task_id])
        self.assertEqual(rechecked, [follower.task_id])
        self.assertEqual(delivered, [leader.task_id, follower.task_id])
        self.assertEqual(result.output.verification, saved[right.task_id].verification)
        self.assertEqual(len(common.project.tasks), 1)

    async def test_delivery_walks_past_a_failed_independent_attempt(self):
        merged_id, failed_id, candidate_id = (uuid4() for _ in range(3))
        head = "a" * 40
        source = project()
        task = TaskBuildExecution(
            task_id="TASK-003",
            title="Independent change",
            requirement_ids=["REQ-001"],
            completed_task_ids=["TASK-001"],
            active_test_ids=["TC-001"],
            pending_test_ids=[],
            previous_artifact_id=str(failed_id),
            base_sha=head,
        )
        failed = SimpleNamespace(
            status="checks_failed",
            project=source,
            checks=[check(passed=False)],
            task_execution=task.model_copy(
                update={
                    "task_id": "TASK-002",
                    "previous_artifact_id": str(merged_id),
                }
            ),
        )
        merged = SimpleNamespace(
            project=source,
            task_execution=task.model_copy(
                update={
                    "task_id": "TASK-001",
                    "completed_task_ids": [],
                }
            ),
        )
        receipt = SimpleNamespace(
            source_sha256=files_hash(source.files),
            receipt={"status": "merged", "merge_sha": head},
        )

        async def require():
            with patch(
                "core.v1.services.github.task_delivery.task_bundle_under_lock",
                AsyncMock(side_effect=[failed, merged]),
            ):
                session = SimpleNamespace(scalar=AsyncMock(side_effect=[None, receipt]))
                await _require_merged_predecessor(
                    session,
                    uuid4(),
                    uuid4(),
                    candidate_id,
                    None,
                    task,
                    set(task.completed_task_ids),
                )

        await require()
        failed.status = "checks_passed"
        with self.assertRaises(ConflictError):
            await require()
        failed.status = "checks_failed"
        task.completed_task_ids.append("TASK-002")
        with self.assertRaises(ConflictError):
            await require()
        task.completed_task_ids.pop()
        receipt.receipt["merge_sha"] = "b" * 40
        with self.assertRaises(ConflictError):
            await require()

        receipt.receipt["merge_sha"] = head
        receipt.receipt["source_sha256"] = "conflicting-source"
        with self.assertRaises(ConflictError):
            await require()
        del receipt.receipt["source_sha256"]
        task.base_sha = failed.task_execution.base_sha = None
        receipt.receipt.pop("merge_sha")
        with self.assertRaises(ConflictError):
            await require()

    async def test_delivery_follows_a_different_task_review_of_the_merged_source(self):
        system_id, version_id, current_id, reviewed_id, merged_id = (
            uuid4() for _ in range(5)
        )
        completed = ["TASK-001", "TASK-002"]
        head = "a" * 40
        source = project()
        source_sha = files_hash(source.files)
        task = TaskBuildExecution(
            task_id="TASK-001",
            title="Update signup",
            requirement_ids=["REQ-001"],
            mode="revision",
            completed_task_ids=completed,
            active_test_ids=["TC-001"],
            pending_test_ids=[],
            previous_artifact_id=str(reviewed_id),
            base_sha=head,
        )
        merged = SimpleNamespace(task_execution=task, project=source)
        receipt = SimpleNamespace(
            source_sha256=source_sha, receipt={"status": "merged", "merge_sha": head}
        )
        reviewed = SimpleNamespace(
            task_execution=task.model_copy(
                update={"task_id": "TASK-002", "previous_artifact_id": str(merged_id)}
            ),
            project=source,
            status="checks_passed",
            checks=[check().model_copy(update={"project_sha256": source_sha})],
        )

        async def require():
            session = SimpleNamespace(scalar=AsyncMock(side_effect=[None, receipt]))
            with patch(
                "core.v1.services.github.task_delivery.task_bundle_under_lock",
                AsyncMock(side_effect=[reviewed, merged]),
            ):
                await _require_merged_predecessor(
                    session,
                    system_id,
                    version_id,
                    current_id,
                    None,
                    task,
                    set(completed),
                )

        await require()

        reviewed.project = source.model_copy(deep=True)
        reviewed.project.files[0].content += "\n# Unmerged change\n"
        reviewed.checks[-1].project_sha256 = files_hash(reviewed.project.files)
        with self.assertRaisesRegex(ConflictError, "Preceding tasks must merge"):
            await require()

        reviewed.project = source
        reviewed.checks[-1].project_sha256 = source_sha
        reviewed.status = "checks_failed"
        with self.assertRaisesRegex(ConflictError, "The preceding task has not merged"):
            await require()
        reviewed.verification = verification()
        reviewed.task_execution.revision_baseline_sha256 = "recorded-origin"
        reviewed.checks[-1].verification_sha256 = files_hash(
            reviewed.verification.files
        )
        reviewed.checks[-1].executed_test_ids = [
            c.test_id for c in reviewed.verification.cases
        ]
        receipt.receipt.update(
            base_branch="development",
            tests_gate_passed=True,
            tests_gate_source_sha256=source_sha,
        )
        await require()
        reviewed.project = project(500)
        reviewed.checks[-1].project_sha256 = files_hash(reviewed.project.files)
        with self.assertRaises(ConflictError):
            await require()

        # An audit attempt can point to an aggregate. A new revision separately
        # records its actual merged source authority and still validates the receipt.
        task.delivery_base_artifact_id = str(merged_id)
        merged.inputs = []
        merged.status = "checks_passed"
        merged.verification = verification()
        merged.checks = [
            reviewed.checks[-1].model_copy(update={"project_sha256": source_sha})
        ]

        async def require_anchor(record):
            session = SimpleNamespace(scalar=AsyncMock(return_value=record))
            with patch(
                "core.v1.services.github.task_delivery.task_bundle_under_lock",
                AsyncMock(return_value=merged),
            ) as read:
                await _require_merged_predecessor(
                    session,
                    system_id,
                    version_id,
                    current_id,
                    None,
                    task,
                    set(completed),
                    candidate=SimpleNamespace(inputs=[]),
                )
            self.assertEqual(read.await_args.args[3], merged_id)

        await require_anchor(receipt)
        self.assertEqual(task.previous_artifact_id, str(reviewed_id))
        with self.assertRaises(ConflictError):
            await require_anchor(None)
        merged.checks[-1].project_sha256 = "different"
        with self.assertRaises(ConflictError):
            await require_anchor(receipt)

    async def test_changed_review_reuses_only_measured_drafts_on_the_same_base(
        self,
    ):
        evidence = build_evidence()
        evidence = replace(evidence, prior=evidence.additional[0])
        plan = PlanningBundle.model_validate_json(
            evidence.additional[-1].source.content
        )
        task = plan.plan.tasks[0]
        key = task.task_id
        source, suite = project(), verification()
        native = check().model_copy(
            update={
                "project_sha256": files_hash(source.files),
                "verification_sha256": files_hash(suite.files),
            }
        )
        head = BuildBundle(
            prompt_version="test",
            inputs=input_manifest(evidence),
            status="checks_passed",
            project=source,
            verification=suite,
            checks=[native],
            model_calls=0,
            latency_ms=0,
            workspace_key=uuid4().hex,
        )
        destination = SimpleNamespace(
            id=uuid4(),
            repository_id=15,
            repository_full_name="example/project",
            base_branch="development",
            base_sha="a" * 40,
        )
        ancestor = str(evidence.prior.artifact_id)
        digest = revision_baseline_digest(evidence, head, ancestor, destination, key)
        self.assertTrue(digest)
        new_note = replace(
            evidence,
            fingerprint="second",
            review_messages=(
                AIMessage(role="user", text="Correct the QA precondition."),
            ),
        )
        self.assertEqual(
            revision_baseline_digest(new_note, head, ancestor, destination, key), digest
        )
        for args in (
            (
                replace(evidence, system_version_id=uuid4()),
                head,
                ancestor,
                destination,
                key,
            ),
            (
                replace(evidence, prior=evidence.additional[1]),
                head,
                ancestor,
                destination,
                key,
            ),
            (
                replace(evidence, build_decision_answers=(("DEC-1", "changed"),)),
                head,
                ancestor,
                destination,
                key,
            ),
            (
                evidence,
                head.model_copy(update={"project": project(500)}),
                ancestor,
                destination,
                key,
            ),
            (evidence, head, str(uuid4()), destination, key),
            (evidence, head, ancestor, None, key),
            (evidence, head, ancestor, destination, "TASK-099"),
        ):
            self.assertNotEqual(revision_baseline_digest(*args), digest)
        for field, value in (
            ("repository_id", 12),
            ("base_branch", "release"),
            ("base_sha", "b" * 40),
            ("id", uuid4()),
        ):
            other = SimpleNamespace(**{**vars(destination), field: value})
            self.assertNotEqual(
                revision_baseline_digest(evidence, head, ancestor, other, key), digest
            )
        scope = TaskBuildScope(
            task,
            (key,),
            previous=head,
            revision_fingerprint="first",
            revision_baseline_sha256=digest,
        )
        _, metadata = scope.constrain(plan, {case.test_id for case in suite.cases})
        owned = replace(scope, agent_run_id=uuid4())
        source_context = {
            "inputs": head.inputs,
            "previous_source": native.project_sha256,
        }
        checkpoint_scope = owned.revision_checkpoint_scope(source_context, metadata)
        legacy_metadata = metadata.model_copy(update={"revision_baseline_sha256": None})
        self.assertEqual(
            owned.revision_checkpoint_scope(source_context, legacy_metadata),
            checkpoint_scope,
        )
        for different in (
            replace(owned, agent_run_id=uuid4()),
            replace(owned, revision_baseline_sha256="another-head"),
            replace(owned, revision_fingerprint="different-feedback"),
        ):
            self.assertNotEqual(
                different.revision_checkpoint_scope(source_context, metadata),
                checkpoint_scope,
            )
        revised = suite.model_copy(deep=True)
        revised.files[0].content += "\n# Correct the fixture precondition.\n"
        revised_sha = files_hash(revised.files)
        entry = VerificationRevision(
            previous_sha256=native.verification_sha256,
            revised_sha256=revised_sha,
            changed_paths=[revised.files[0].path],
            explanation="Fixture setup corrected.",
        )
        candidate = head.model_copy(
            update={
                "status": "checks_failed",
                "task_execution": metadata,
                "verification": revised,
                "verification_revisions": [entry],
                "checks": [
                    native.model_copy(update={"verification_sha256": revised_sha})
                ],
            }
        )
        artifact_id = uuid4()

        # A technical review may fail after every native case passed on the
        # already merged source. Its improved fixture remains usable independently.
        qualified = candidate.model_copy(deep=True)
        qualified.task_execution.base_sha = destination.base_sha
        qualified.task_execution.previous_artifact_id = ancestor
        qualified.checks[-1].executed_test_ids = [c.test_id for c in suite.cases]
        qualified.verification_policy_sha256 = "old-policy"
        later = qualified.model_copy(deep=True)
        later.task_execution.previous_artifact_id = str(artifact_id)
        later.task_execution.revision_baseline_sha256 = revision_baseline_digest(
            evidence, qualified, str(artifact_id), destination, key
        )
        history = [(uuid4(), later), (artifact_id, qualified)]
        recovered = reviewed_head_qa(new_note, destination, head, ancestor, history)
        self.assertIsNotNone(recovered)
        origin, inherited = recovered
        self.assertEqual(origin, str(artifact_id))
        self.assertEqual(inherited.verification, revised)
        self.assertEqual(inherited.verification_revisions, [entry])
        self.assertTrue(retains_reviewed_qa(inherited, head))
        self.assertTrue(retains_reviewed_qa(later, inherited))
        self.assertFalse(retains_reviewed_qa(head, inherited))
        self.assertIsNone(inherited.verification_policy_sha256)
        self.assertEqual(qualified.verification_policy_sha256, "old-policy")
        for invalid in (
            qualified.model_copy(update={"project": project(500)}),
            qualified.model_copy(update={"inputs": []}),
            qualified.model_copy(update={"verification_revisions": []}),
            qualified.model_copy(update={"checks": [native]}),
            qualified.model_copy(
                update={
                    "checks": [
                        qualified.checks[-1].model_copy(
                            update={"executed_test_ids": []}
                        )
                    ]
                }
            ),
            qualified.model_copy(
                update={
                    "task_execution": qualified.task_execution.model_copy(
                        update={"previous_artifact_id": str(uuid4())}
                    )
                }
            ),
        ):
            self.assertIsNone(
                reviewed_head_qa(
                    new_note, destination, head, ancestor, [(artifact_id, invalid)]
                )
            )
        for changed in (
            replace(new_note, system_version_id=uuid4()),
            replace(new_note, build_decision_answers=(("DEC-1", "changed"),)),
        ):
            self.assertIsNone(
                reviewed_head_qa(changed, destination, head, ancestor, history)
            )
        self.assertIsNone(
            reviewed_head_qa(
                new_note,
                SimpleNamespace(**{**vars(destination), "repository_id": 1234}),
                head,
                ancestor,
                history,
            )
        )

        def lookup(value):
            return revision_draft_seed(
                (artifact_id, value), digest, "second", key, head
            )

        self.assertEqual(lookup(candidate), (str(artifact_id), candidate))
        unpublished = qualified.model_copy(deep=True)
        unpublished.status = "checks_passed"
        unpublished.project = project(500)
        unpublished.checks[-1].project_sha256 = files_hash(unpublished.project.files)
        self.assertIsNone(lookup(unpublished))
        self.assertEqual(
            revision_draft_seed(
                (artifact_id, unpublished),
                digest,
                "second",
                key,
                head,
                unpublished=True,
            ),
            (str(artifact_id), unpublished),
        )
        unpublished.checks[-1].executed_test_ids = []
        self.assertIsNone(
            revision_draft_seed(
                (artifact_id, unpublished),
                digest,
                "second",
                key,
                head,
                unpublished=True,
            )
        )
        for invalid in (
            candidate.model_copy(update={"status": "checks_passed"}),
            candidate.model_copy(update={"checks": [native]}),
            candidate.model_copy(update={"verification_revisions": []}),
            candidate.model_copy(update={"inputs": []}),
            candidate.model_copy(
                update={
                    "task_execution": metadata.model_copy(
                        update={"revision_baseline_sha256": None}
                    )
                }
            ),
            candidate.model_copy(
                update={
                    "task_execution": metadata.model_copy(
                        update={"revision_fingerprint": "second"}
                    )
                }
            ),
        ):
            self.assertIsNone(lookup(invalid))
        self.assertNotIn(
            "revision_baseline_sha256",
            metadata.model_copy(update={"revision_baseline_sha256": None}).model_dump(),
        )

        head.task_results = [
            TaskBuildResult(
                task_id=key,
                title=task.title,
                requirement_ids=task.requirement_ids,
                test_ids=task.test_ids,
                artifact_id=ancestor,
                source_sha256=native.project_sha256,
                status="merged",
                merge_sha=destination.base_sha,
            )
        ]
        new_note = replace(
            new_note,
            prior=replace(
                evidence.prior,
                source=replace(evidence.prior.source, content=head.model_dump_json()),
            ),
        )
        target = SimpleNamespace(
            correction_ids=[],
            task_id=key,
            kind="verification_or_evidence",
            feedback_quote=new_note.review_messages[0].text,
        )
        session = SimpleNamespace(
            info={},
            scalar=AsyncMock(return_value=destination),
            refresh=AsyncMock(),
            add_all=Mock(),
            commit=AsyncMock(),
            rollback=AsyncMock(),
        )
        prefix = "core.v1.services.build.task_generation."
        with (
            patch(
                prefix + "GitHubConfig",
                return_value=SimpleNamespace(
                    GITHUB_AUTO_DELIVERY=True, GITHUB_HTTP_TIMEOUT_SECONDS=1
                ),
            ),
            patch(
                prefix + "_load_task_history",
                AsyncMock(
                    return_value=(None, {key: (artifact_id, candidate)}, history)
                ),
            ),
            patch(
                prefix + "require_development_head", new_callable=AsyncMock
            ) as require_head,
            patch(prefix + "task_prior", AsyncMock(return_value=(None, None))),
            patch(
                prefix + "revision_selection",
                AsyncMock(
                    return_value=(
                        SimpleNamespace(
                            task_ids=[key],
                            integrated_correction_ids=[],
                            targets=[target],
                            rationale=target.feedback_quote,
                        ),
                        CorrectionCriteria(criteria=[]),
                    )
                ),
            ),
            patch(
                prefix + "draft_build",
                AsyncMock(return_value=_agent_result(candidate, "draft")),
            ) as draft,
            patch(
                prefix + "persist_task",
                AsyncMock(return_value=SimpleNamespace(artifact_id=uuid4())),
            ),
            patch(prefix + "retire_workspace"),
            patch(prefix + "retire_task_handoff"),
            self.assertRaises(BuildChecksFailedError),
        ):
            await draft_task_series(
                session,
                None,
                uuid4(),
                uuid4(),
                None,
                None,
                uuid4(),
                new_note,
                BuildConfig(_env_file=None),
            )
        submitted = draft.await_args.kwargs["task_scope"]
        require_head.assert_awaited_once()
        self.assertEqual(submitted.revision_seed, (str(artifact_id), candidate))
        self.assertEqual(submitted.verification_seed.verification, revised)
        self.assertIsNone(submitted.verification_seed.verification_policy_sha256)
        self.assertEqual(submitted.verification_seed_artifact_id, str(artifact_id))
        self.assertEqual(submitted.delivery_base_artifact_id, ancestor)
        self.assertTrue(submitted.requalify_integrated_source)
        self.assertEqual(submitted.previous, head)
        self.assertEqual(submitted.revision_baseline_sha256, digest)

    def test_auto_retry_requires_changed_source_and_a_diagnosed_failed_check(self):
        old = check(passed=False)
        updated = old.model_copy(update={"project_sha256": "updated"})
        candidate = SimpleNamespace(
            checks=[old, updated],
            verification_revisions=[],
            diagnoses=[
                BuildDiagnosis(
                    category="application",
                    explanation="Repair the failing code.",
                    evidence="Executed application check.",
                    affected_paths=["app.py"],
                )
            ],
        )
        self.assertTrue(_can_retry_source_failure(candidate))
        candidate.checks[-1] = old
        self.assertFalse(_can_retry_source_failure(candidate))
        candidate.checks[-1] = old.model_copy(
            update={"verification_sha256": "reviewed"}
        )
        self.assertFalse(_can_retry_source_failure(candidate))
        candidate.verification_revisions = [
            SimpleNamespace(
                previous_sha256=old.verification_sha256, revised_sha256="reviewed"
            )
        ]
        self.assertTrue(_can_retry_source_failure(candidate))
        candidate.checks[-1] = check()
        self.assertFalse(_can_retry_source_failure(candidate))

    def test_saved_review_or_diagnosis_can_resume_only_the_bound_candidate(self):
        source, suite = project(), verification()
        measured = check().model_copy(
            update={
                "project_sha256": files_hash(source.files),
                "verification_sha256": files_hash(suite.files),
                "acceptance_boundary": "isolated_http",
            }
        )
        review = BuildReview(
            attempt=measured.attempt,
            project_sha256=measured.project_sha256,
            assessment=CodeReviewAssessment(
                verdict="needs_attention",
                summary="Fix the result.",
                findings=[
                    CodeReviewFinding(
                        path=source.files[0].path,
                        severity="medium",
                        evidence="Observed result",
                        recommendation="Fix the result.",
                    )
                ],
            ),
        )
        bundle = BuildBundle(
            status="checks_failed",
            inputs=[],
            prompt_version="test",
            model_calls=1,
            latency_ms=1,
            workspace_key=uuid4().hex,
            project=source,
            verification=suite,
            checks=[measured],
            reviews=[review],
        )
        settings = BuildConfig(_env_file=None, AIAE_BUILD_REPAIRS=2)

        def failure():
            return saved_build_failure("TASK-001", uuid4(), bundle, settings)

        first = failure()
        self.assertTrue(first.repair_key)
        self.assertFalse(_first_review_repair(bundle, first))
        bundle.checks.insert(0, check(passed=False))
        self.assertTrue(_first_review_repair(bundle, first))
        bundle.reviews.append(review)
        self.assertFalse(_first_review_repair(bundle, failure()))
        bundle.reviews.pop()
        review.attempt += 1
        self.assertFalse(_first_review_repair(bundle, failure()))
        review.attempt -= 1
        settings.AIAE_BUILD_REPAIRS = 0
        self.assertFalse(_first_review_repair(bundle, failure()))
        settings.AIAE_BUILD_REPAIRS = 2
        bundle.checks.pop(0)
        self.assertEqual(first.task_id, "TASK-001")
        self.assertTrue(first.artifact_id)
        self.assertNotIn(first.artifact_id, first.message)
        self.assertNotIn("/build-tasks/", first.message)
        review.assessment.findings[0].recommendation = "The same defect, reworded."
        self.assertEqual(failure().repair_key, first.repair_key)
        bundle.project.files[0].content += "\n# Unchecked source\n"
        self.assertIsNone(failure().repair_key)
        self.assertFalse(_first_review_repair(bundle, failure()))
        measured.project_sha256 = files_hash(bundle.project.files)
        self.assertIsNone(failure().repair_key)
        measured.exit_code = 1
        measured.failed_test_names = ["test_result"]
        bundle.diagnoses = [
            BuildDiagnosis(
                category="application",
                explanation="Incorrect result.",
                evidence="test_result failed",
                affected_paths=[source.files[0].path],
            )
        ]
        repaired = failure()
        self.assertTrue(repaired.repair_key)
        self.assertNotEqual(repaired.candidate_key, first.candidate_key)
        bundle.diagnoses[0].category = "environment"
        self.assertIsNone(failure().repair_key)
        bundle.diagnoses[0].category = "transient"
        measured.timed_out = True
        self.assertTrue(failure().repair_key)
        measured.timed_out = False
        bundle.diagnoses[0].category = "verification"
        self.assertIsNone(
            failure().repair_key
        )  # Application file is outside the QA tree.
        target = suite.files[0].path
        bundle.diagnoses[0].affected_paths = ["verification/" + target]
        previous = VerificationRevision(
            task_id="TASK-001",
            changed_paths=[target],
            previous_sha256="before",
            revised_sha256="after",
            explanation="Prior independently reviewed fixture edit",
        )
        bundle.verification_revisions = [previous] * (
            settings.AIAE_BUILD_QA_REPAIR_LIMIT + 1
        )
        self.assertTrue(failure().repair_key)
        measured.timed_out = True
        self.assertIsNone(failure().repair_key)
        measured.timed_out = False
        measured.verification_sha256 = "different bytes"
        self.assertIsNone(failure().repair_key)

    async def test_blocked_merge_stops_next_task_and_resume_keeps_completed_evidence(
        self,
    ):
        evidence = build_evidence(
            requirements={"REQ-001": "Signup", "REQ-002": "Signin"},
            cases={"TC-001": "REQ-001: Signup", "TC-002": "REQ-002: Signin"},
        )
        planrow = next(
            r for r in evidence.additional if r.source.category == "implementation_plan"
        )
        plan = PlanningBundle.model_validate_json(planrow.source.content)
        for index, task in enumerate(plan.plan.tasks, 1):
            task.test_ids = [f"TC-{index:03d}"]
            task.depends_on = ["TASK-001"] if index == 2 else []
            task.readiness = "proposed"
        planrow = replace(
            planrow, source=replace(planrow.source, content=plan.model_dump_json())
        )
        evidence = replace(
            evidence,
            additional=tuple(
                planrow if r.source.category == "implementation_plan" else r
                for r in evidence.additional
            ),
        )
        bound = SimpleNamespace(
            id=uuid4(),
            repository_id=15,
            authorized_repository_ids=[15],
            base_branch="development",
            base_sha="a" * 40,
            repository_full_name="example/project",
        )
        session = SimpleNamespace(
            info={},
            scalar=AsyncMock(return_value=bound),
            refresh=AsyncMock(),
            add_all=Mock(),
            commit=AsyncMock(),
            rollback=AsyncMock(),
        )
        settings = BuildConfig(_env_file=None, AIAE_BUILD_TASK_DELIVERY_REQUIRED=True)
        history = {}
        receipts = {}
        order = []
        blocked = True
        change_requested_source = True
        suite = verification()
        suite.cases.append(
            suite.cases[0].model_copy(
                update={
                    "test_id": "TC-002",
                    "test_name": "test_signin",
                    "requirement_ids": ["REQ-002"],
                }
            )
        )

        async def prior(*args):
            if not history:
                return None, None
            artifact, bundle = list(history.items())[-1]
            return SimpleNamespace(artifact_id=artifact), bundle

        async def persist(*args, **kwargs):
            bundle = args[-2].output
            artifact = uuid4()
            history[artifact] = bundle
            return SimpleNamespace(artifact_id=artifact)

        async def draft(provider, actual, config, progress, *, task_scope):
            order.append(("implement", task_scope.task.task_id, task_scope.base_sha))
            scoped, meta = task_scope.constrain(plan, {"TC-001", "TC-002"})
            source = (
                task_scope.previous.project.model_copy(deep=True)
                if task_scope.previous
                else project()
            )
            if meta.mode != "revision" or (
                meta.task_id == "TASK-001" and change_requested_source
            ):
                source.files[2].content += "\n" + meta.task_id
            source.tasks = [
                source.tasks[0].model_copy(
                    update={"task_id": t.task_id, "requirement_ids": t.requirement_ids}
                )
                for t in scoped.plan.tasks
            ]
            check = BuildCheck(
                attempt=0,
                runtime_id=source.runtime_id,
                project_sha256=files_hash(source.files),
                verification_sha256=files_hash(suite.files),
                image_id="sha256:fixture",
                exit_code=0,
                timed_out=False,
                tests_run=len(meta.active_test_ids),
                failures=0,
                errors=0,
                skipped=0,
                log="unit fixture, not application acceptance",
                latency_ms=1,
                executed_test_ids=meta.active_test_ids,
            )
            reviews = []
            if allocation := meta.revision_review:
                reviews.append(
                    BuildReview(
                        attempt=check.attempt,
                        project_sha256=check.project_sha256,
                        revision_contract_sha256=allocation.receipt_identity(
                            check.verification_sha256
                        ),
                        assessment=CodeReviewAssessment(
                            summary="Receipt fixture",
                            verdict="ready",
                            outcome_checks=[reviewed_outcome()],
                        ),
                        correction_checks=[
                            {
                                "criterion_id": key,
                                "owner_task_id": owner,
                                "status": "pending"
                                if owner in allocation.pending_task_ids
                                else "resolved",
                            }
                            for key, owner in allocation.owners.items()
                        ],
                    )
                )
            return _agent_result(
                BuildBundle(
                    prompt_version="unit",
                    inputs=input_manifest(actual),
                    status="checks_passed",
                    project=source,
                    verification=suite,
                    checks=[check],
                    reviews=reviews,
                    model_calls=1,
                    latency_ms=1,
                    workspace_key=uuid4().hex,
                    task_execution=meta,
                ),
                "u",
            )

        async def status(session, principal, system_id, artifact):
            return receipts.get(artifact, {"status": "not_started"})

        async def deliver(session, principal, system_id, artifact, *args, **kwargs):
            nonlocal blocked
            bundle = history[artifact]
            task = bundle.task_execution.task_id
            order.append(("deliver", task, bundle.task_execution.base_sha))
            if blocked:
                return {"status": "blocked", "message": "Required check pending"}
            merge = chr(ord("b") + len(receipts)) * 40
            bound.base_sha = merge
            receipts[artifact] = dict(
                status="merged",
                base_branch="development",
                base_sha=bundle.task_execution.base_sha,
                source_sha256=files_hash(bundle.project.files),
                tests_gate_source_sha256=files_hash(bundle.project.files),
                tests_gate_passed=True,
                merge_sha=merge,
                pull_request_url="https://github.com/example/project/pull/"
                + str(len(receipts) + 1),
            )
            return receipts[artifact]

        async def read(session, principal, system_id, artifact, storage):
            return history[artifact]

        async def receipt_rows(query):
            values = query.compile().params.values()
            rows = [
                SimpleNamespace(
                    artifact_id=key, source_sha256=row["source_sha256"], receipt=row
                )
                for key, row in receipts.items()
                if row["merge_sha"] in values
            ]
            return SimpleNamespace(all=lambda: rows)

        session.scalars = receipt_rows
        path = "core.v1.services.build.task_generation."
        with (
            patch(
                path + "GitHubConfig",
                return_value=SimpleNamespace(
                    GITHUB_AUTO_DELIVERY=True, GITHUB_HTTP_TIMEOUT_SECONDS=10
                ),
            ),
            patch(path + "task_prior", side_effect=prior),
            patch(path + "bound_source", new_callable=AsyncMock, return_value=[]),
            patch(path + "persist_task", side_effect=persist),
            patch(path + "draft_build", side_effect=draft) as generated,
            patch(path + "delivery_status", side_effect=status),
            patch(
                path + "require_development_head", new_callable=AsyncMock
            ) as confirm_head,
            patch(
                "core.v1.services.github.task_delivery.task_bundle_under_lock",
                side_effect=read,
            ),
            patch(path + "deliver_build", side_effect=deliver),
            patch(
                "core.v1.services.github.task_delivery.TaskBuildReader.bundle",
                side_effect=read,
            ),
        ):
            args = (
                session,
                None,
                uuid4(),
                uuid4(),
                None,
                None,
                uuid4(),
                evidence,
                settings,
            )
            with self.assertRaises(ConflictError):
                await draft_task_series(*args)
            self.assertEqual([x[1] for x in order if x[0] == "implement"], ["TASK-001"])
            blocked = False
            result = await draft_task_series(*args)
            self.assertEqual(generated.await_count, 2)
            next_scope = generated.await_args.kwargs["task_scope"]
            prepared = next_scope.prepared_contract
            self.assertIsNotNone(prepared)
            self.assertTrue(prepared.matches(suite, {"TC-001", "TC-002"}))
            self.assertFalse(prepared.matches(suite, {"TC-001"}))
            changed = suite.model_copy(update={"contract": "Updated contract"})
            self.assertFalse(prepared.matches(changed, {"TC-001", "TC-002"}))
            original_order = list(order)
            original = result
            feedback = replace(
                evidence,
                prior=replace(
                    evidence.additional[0],
                    source=replace(
                        evidence.additional[0].source,
                        content=result.output.model_dump_json(),
                    ),
                ),
                review_messages=(
                    AIMessage(
                        role="user", text="Correct signup while preserving signin"
                    ),
                ),
                fingerprint="new-review-feedback",
            )
            with patch(
                path + "revision_selection",
                new_callable=AsyncMock,
                return_value=(
                    SimpleNamespace(
                        task_ids=["TASK-001", "TASK-002"],
                        integrated_correction_ids=[],
                        targets=[
                            SimpleNamespace(
                                task_id="TASK-001",
                                kind="application_source",
                                correction_ids=["COR-001"],
                                feedback_quote="Correct signup",
                            ),
                            SimpleNamespace(
                                task_id="TASK-002",
                                kind="verification_or_evidence",
                                correction_ids=["COR-002"],
                                feedback_quote="preserving signin",
                            ),
                        ],
                        rationale="Correct signup while preserving signin.",
                    ),
                    CorrectionCriteria(
                        criteria=[
                            dict(
                                criterion_id="COR-001",
                                feedback_quote="Correct signup",
                                obligation="Repair the signup response.",
                            ),
                            dict(
                                criterion_id="COR-002",
                                feedback_quote="preserving signin",
                                obligation="Verify the signin fixture.",
                            ),
                        ]
                    ),
                ),
            ):
                # A pre-upgrade task could publish a green fixture-only repair
                # against exactly the product the reviewer had rejected.
                last_id, last = list(history.items())[-1]
                saved = last.model_copy(deep=True)
                saved.task_execution = last.task_execution.model_copy(
                    update=dict(
                        task_id="TASK-001",
                        previous_artifact_id=str(last_id),
                        revision_fingerprint=feedback.fingerprint,
                        completed_task_ids=["TASK-001", "TASK-002"],
                        mode="revision",
                    )
                )
                saved.verification.files[0].content += "\n# repaired fixture\n"
                history[uuid4()] = saved
                before_receipts, before_history = len(receipts), len(history)
                change_requested_source = False
                with (
                    patch(
                        "core.v1.services.lifecycle.generation_failures.record_provider_failure",
                        side_effect=lambda session, handle, error: error,
                    ),
                    self.assertRaisesRegex(BuildChecksFailedError, "unchanged"),
                ):
                    await draft_task_series(*args[:-2], feedback, settings)
                self.assertEqual(len(receipts), before_receipts)
                self.assertEqual(len(history), before_history)
                self.assertEqual(
                    generated.await_args.kwargs["task_scope"].verification_seed, saved
                )
                order.pop()
                change_requested_source = True
                progress = []
                revised = await draft_task_series(
                    *args[:-2], feedback, settings, progress.append
                )
                self.assertEqual(
                    [
                        e["revision_task_ids"]
                        for e in progress
                        if "revision_task_ids" in e
                    ],
                    [["TASK-001", "TASK-002"]],
                )
                # The final task only revised QA on the first task's new merge.
                # Verify Git still serves that commit before claiming it as delivered.
                confirm_head.assert_awaited_once()
                self.assertEqual(
                    confirm_head.await_args.args[1:], (bound, bound.base_sha)
                )
                repeated = await draft_task_series(*args[:-2], feedback, settings)
                # An old task review can expire while its real merge remains valid.
                self.assertEqual(generated.await_count, 5)
                merged_id = next(reversed(receipts))
                head_bundle = history[merged_id]
                # Independent review can only grant reuse of the exact native run.
                scope = head_bundle.task_execution.revision_review
                for allocation in (scope, scope.model_copy(update={"owners": {}})):
                    self.assertTrue(_reviewed_revision(head_bundle, allocation))
                    for field in ("project_sha256", "verification_sha256"):
                        stale_check = head_bundle.checks[-1].model_copy(
                            update={field: "other"}
                        )
                        stale = head_bundle.model_copy(update={"checks": [stale_check]})
                        self.assertFalse(_reviewed_revision(stale, allocation), field)
                self.assertNotEqual(
                    head_bundle.project.files, original.output.project.files
                )
                history[merged_id] = head_bundle.model_copy(update={"reviews": []})
                change_requested_source = False
                requalified = await draft_task_series(*args[:-2], feedback, settings)
                recovered_scope = generated.await_args.kwargs["task_scope"]
                self.assertTrue(recovered_scope.requalify_integrated_source)
                self.assertEqual(
                    recovered_scope.previous.project.files, head_bundle.project.files
                )
                self.assertEqual(
                    requalified.output.project.files, head_bundle.project.files
                )
                self.assertEqual(
                    requalified.output.task_results, revised.output.task_results
                )
                self.assertEqual(len(receipts), 3)
                # Refuse to seed or code from an unrelated head or mismatched receipt.
                with (
                    patch.object(bound, "base_sha", "e" * 40),
                    self.assertRaisesRegex(
                        ConflictError, "verified task delivery receipt"
                    ),
                ):
                    await draft_task_series(*args[:-2], feedback, settings)
                with (
                    patch.dict(receipts[merged_id], tests_gate_source_sha256="wrong"),
                    self.assertRaisesRegex(ConflictError, "approved source and checks"),
                ):
                    await draft_task_series(*args[:-2], feedback, settings)
            self.assertEqual(generated.await_count, 6)
            for call in generated.await_args_list[-3:-1]:
                scope = call.kwargs["task_scope"]
                self.assertIn(
                    "Correct signup while preserving signin.", scope.revision_rationale
                )
                expected = (
                    "Repair the signup response."
                    if scope.task.task_id == "TASK-001"
                    else "Verify the signin fixture."
                )
                self.assertIn(expected, scope.revision_rationale)
            self.assertEqual(revised.output.project, repeated.output.project)
            self.assertEqual(
                {
                    c["criterion_id"]: (c["status"], c["owner_task_id"])
                    for c in revised.output.reviews[-1].correction_checks
                },
                {
                    "COR-001": ("resolved", "TASK-001"),
                    "COR-002": ("resolved", "TASK-002"),
                },
            )
            self.assertEqual(len(revised.output.task_results), 3)
            self.assertEqual(len(receipts), 3)
            self.assertEqual(
                [item[:2] for item in order[len(original_order) :]],
                [
                    ("implement", "TASK-001"),
                    ("deliver", "TASK-001"),
                    ("implement", "TASK-002"),
                    ("implement", "TASK-001"),
                ],
            )
            fixed = head_bundle
            self.assertEqual(fixed.task_execution.mode, "revision")
            self.assertEqual(fixed.task_execution.commit_type, "fix")
            self.assertEqual(
                fixed.task_execution.completed_task_ids, ["TASK-001", "TASK-002"]
            )
            self.assertEqual(fixed.task_execution.active_test_ids, ["TC-001", "TC-002"])
            self.assertEqual(fixed.task_execution.base_sha, "c" * 40)
            order = original_order
            result = original
        self.assertEqual(
            [x[:2] for x in order],
            [
                ("implement", "TASK-001"),
                ("deliver", "TASK-001"),
                ("deliver", "TASK-001"),
                ("implement", "TASK-002"),
                ("deliver", "TASK-002"),
            ],
        )
        self.assertEqual(
            next(x[2] for x in order if x[:2] == ("implement", "TASK-002")), "b" * 40
        )
        self.assertEqual(
            result.output.checks[-1].executed_test_ids, ["TC-001", "TC-002"]
        )
        self.assertEqual(
            [t.task_id for t in result.output.task_results], ["TASK-001", "TASK-002"]
        )
        self.assertIn("TASK-001", result.output.project.files[2].content)
        self.assertIn("TASK-002", result.output.project.files[2].content)
