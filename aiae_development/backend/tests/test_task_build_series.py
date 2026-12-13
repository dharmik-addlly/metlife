"""Two-task scheduling resumes saved source and never overtakes a blocked merge."""

import asyncio
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.build_config import BuildConfig
from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.build.schemas import (
    BuildBundle,
    BuildCheck,
    BuildDiagnosis,
    BuildReview,
    ProjectFile,
    TaskBuildExecution,
    VerificationRevision,
)
from core.v1.services.build.task_generation import (
    _can_retry_source_failure,
    _saved_task_failure,
    draft_task_series,
)
from core.v1.services.build.task_scope import TaskBuildScope
from core.v1.services.build.validation import files_hash, input_manifest
from core.v1.services.github.task_delivery import _require_merged_predecessor
from core.v1.services.planning.schemas import PlanningBundle
from model.api.v1.code_change import CodeReviewAssessment, CodeReviewFinding
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.test_build import project, verification
from tests.test_build_resilience import check
from utils.v1.errors import BuildChecksFailedError, ConflictError


class TaskSeriesTests(unittest.IsolatedAsyncioTestCase):
    async def test_saved_siblings_resume_together_and_recheck_after_serial_delivery(
        self,
    ):
        evidence = build_evidence(
            requirements={f"REQ-{n:03}": f"Feature {n}" for n in (1, 2, 3)},
            cases={f"TC-{n:03}": f"REQ-{n:03}: Feature {n}" for n in (1, 2, 3)},
        )
        plan = PlanningBundle.model_validate_json(
            evidence.additional[-1].source.content
        )
        first, left, right = plan.plan.tasks
        for n, task in enumerate(plan.plan.tasks, 1):
            task.test_ids = [f"TC-{n:03}"]
            task.depends_on = [] if task == first else [first.task_id]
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
            scalar=AsyncMock(return_value=bound), refresh=AsyncMock()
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
            save(saved[task.task_id])

        started = []
        rechecked = []
        all_started = asyncio.Event()

        async def build(*args, task_scope):
            name, prior = task_scope.task.task_id, task_scope.previous
            if task_scope.base_sha == head:
                self.assertIs(prior, saved[name])
                self.assertEqual(task_scope.delivered_artifact_id, str(first_artifact))
                self.assertNotEqual(
                    task_scope.previous_artifact_id, str(first_artifact)
                )
                started.append(name)
                if len(started) == 2:
                    all_started.set()
                await asyncio.wait_for(all_started.wait(), 2)
            else:
                rechecked.append(name)
                self.assertEqual(name, right.task_id)
                self.assertEqual(prior.status, "checks_failed")
                self.assertEqual(
                    prior.verification_revisions, saved[name].verification_revisions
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

        async def persist(*args):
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
            bound.base_sha = str(len(delivered)) * 40
            return {"status": "merged", "merge_sha": bound.base_sha}

        path = "core.v1.services.build.task_generation."
        with (
            patch(path + "source_contract", return_value=(plan, ids)),
            patch(
                path + "GitHubConfig",
                return_value=SimpleNamespace(
                    GITHUB_AUTO_DELIVERY=True, GITHUB_HTTP_TIMEOUT_SECONDS=1
                ),
            ),
            patch(
                path + "_load_task_history",
                AsyncMock(return_value=(None, dict(records))),
            ),
            patch(path + "task_prior", side_effect=latest),
            patch(path + "persist_task", side_effect=persist),
            patch(path + "draft_build", side_effect=build),
            patch(path + "delivery_status", side_effect=status),
            patch(path + "deliver_build", side_effect=deliver),
            patch(path + "ExecutionService.start", new_callable=AsyncMock),
            patch(path + "retire_workspace"),
        ):
            result = await draft_task_series(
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
        self.assertCountEqual(started, [left.task_id, right.task_id])
        self.assertEqual(rechecked, [right.task_id])
        self.assertEqual(delivered, [left.task_id, right.task_id])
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
            return _saved_task_failure("TASK-001", uuid4(), bundle, settings)

        first = failure()
        self.assertTrue(first.repair_key)
        review.assessment.findings[0].recommendation = "The same defect, reworded."
        self.assertEqual(failure().repair_key, first.repair_key)
        bundle.project.files[0].content += "\n# Unchecked source\n"
        self.assertIsNone(failure().repair_key)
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
            base_sha="a" * 40, repository_full_name="example/project"
        )
        session = SimpleNamespace(
            scalar=AsyncMock(return_value=bound), refresh=AsyncMock()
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

        async def persist(*args):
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
            return _agent_result(
                BuildBundle(
                    prompt_version="unit",
                    inputs=input_manifest(actual),
                    status="checks_passed",
                    project=source,
                    verification=suite,
                    checks=[check],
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
                merge_sha=merge,
                pull_request_url="https://github.com/example/project/pull/"
                + str(len(receipts) + 1),
            )
            return receipts[artifact]

        async def read(session, principal, system_id, artifact, storage):
            return history[artifact]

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
            patch(path + "deliver_build", side_effect=deliver),
            patch(path + "ExecutionService.start", new_callable=AsyncMock),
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
            original_order = list(order)
            original = result
            feedback = replace(
                evidence,
                prior=SimpleNamespace(
                    source=SimpleNamespace(content=result.output.model_dump_json())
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
                return_value=SimpleNamespace(
                    task_ids=["TASK-001", "TASK-002"],
                    targets=[
                        SimpleNamespace(
                            task_id="TASK-001",
                            kind="application_source",
                            feedback_quote="Correct signup",
                        ),
                        SimpleNamespace(
                            task_id="TASK-002",
                            kind="verification_or_evidence",
                            feedback_quote="preserving signin",
                        ),
                    ],
                    rationale="Correct signup while preserving signin.",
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
                repeated = await draft_task_series(*args[:-2], feedback, settings)
            self.assertEqual(generated.await_count, 5)
            for call in generated.await_args_list[-2:]:
                self.assertEqual(
                    call.kwargs["task_scope"].revision_rationale,
                    "Correct signup while preserving signin.",
                )
            self.assertEqual(revised.output.project, repeated.output.project)
            self.assertEqual(len(revised.output.task_results), 3)
            self.assertEqual(len(receipts), 3)
            self.assertEqual(
                [item[:2] for item in order[len(original_order) :]],
                [
                    ("implement", "TASK-001"),
                    ("deliver", "TASK-001"),
                    ("implement", "TASK-002"),
                ],
            )
            fixed = list(history.values())[-2]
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
