"""Check source-isolated concurrency, cancellation and conflict-safe integration."""

import asyncio
import unittest
from dataclasses import replace
from types import SimpleNamespace

from config.v1.build_config import BuildConfig
from core.v1.services.build.drafting import _task_instruction
from core.v1.services.build.parallel_tasks import IndependentTasks, merge_project
from core.v1.services.build.task_scope import TaskBuildScope
from core.v1.services.planning.schemas import PlanningBundle
from tests.build_fixture import build_evidence
from tests.test_build import project, verification
from utils.v1.errors import ConflictError, ProviderUnavailableError


class ParallelTasksTests(unittest.IsolatedAsyncioTestCase):
    def test_second_slot_goes_to_the_longest_unblocked_chain(self):
        plan = PlanningBundle.model_validate_json(
            build_evidence().additional[-1].source.content
        )
        base = project()
        base.tasks = []
        scope = TaskBuildScope(plan.plan.tasks[0], (), SimpleNamespace(project=base))
        tasks = [
            scope.task.model_copy(
                update={"task_id": f"TASK-{i:03d}", "depends_on": deps}
            )
            for i, deps in enumerate([[], [], [], ["TASK-003"], ["TASK-004"]], 1)
        ]
        pool = IndependentTasks(2, plan=tasks)
        self.assertEqual(pool.launchable(tasks[:3], scope), [tasks[0], tasks[2]])
        tasks[0].shared_writes = ["backend"]
        tasks[2].shared_writes = ["backend/app.py"]
        self.assertEqual(pool.launchable(tasks[:3], scope), tasks[:2])

    def test_common_prerequisite_prepares_for_a_real_split_only(self):
        row = next(
            i
            for i in build_evidence().additional
            if i.source.category == "implementation_plan"
        )
        plan = PlanningBundle.model_validate_json(row.source.content)
        root = plan.plan.tasks[0]
        scope = TaskBuildScope(root, ())
        metadata = SimpleNamespace(
            mode="implementation", completed_task_ids=[], task_id=root.task_id
        )
        left = root.model_copy(
            update={"task_id": "TASK-002", "depends_on": [root.task_id]}
        )
        right = left.model_copy(update={"task_id": "TASK-003"})
        plan.plan.tasks = [root, left, right]
        hint = "Multiple tasks can become ready"
        self.assertIn(hint, _task_instruction(scope, metadata, plan))
        right.depends_on.append(left.task_id)
        self.assertNotIn(hint, _task_instruction(scope, metadata, plan))
        right.depends_on = [root.task_id]
        right.blockers = ["Missing input"]
        self.assertNotIn(hint, _task_instruction(scope, metadata, plan))
        right.blockers = []
        metadata.mode = "revision"
        self.assertNotIn(hint, _task_instruction(scope, metadata, plan))

    async def test_independent_candidates_overlap_and_are_cancelled_on_stop(self):
        row = next(
            i
            for i in build_evidence(
                requirements={"REQ-001": "Auth", "REQ-002": "CRUD"}
            ).additional
            if i.source.category == "implementation_plan"
        )
        plan = PlanningBundle.model_validate_json(row.source.content)
        base = project()
        base.tasks = [base.tasks[0].model_copy(update={"task_id": "TASK-000"})]
        scope = TaskBuildScope(
            plan.plan.tasks[0], ("TASK-000",), SimpleNamespace(project=base)
        )
        tasks = [
            plan.plan.tasks[0].model_copy(update={"task_id": f"TASK-{i:03d}"})
            for i in range(1, 13)
        ]
        started, cancelled = set(), set()
        running = asyncio.Event()

        async def build(*args, task_scope):
            identity = task_scope.task.task_id
            started.add(identity)
            if len(started) == len(tasks):
                running.set()
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.add(identity)

        settings = BuildConfig(_env_file=None)
        async with IndependentTasks(
            settings.AIAE_BUILD_PARALLEL_TASKS, builder=build
        ) as pool:
            await pool.launch(tasks[:3], scope, None, None, settings, None)
            first = dict(pool.pending)
            await pool.launch(tasks, scope, None, None, settings, None)
            self.assertTrue(
                all(pool.pending[key] is value for key, value in first.items())
            )
            await asyncio.wait_for(running.wait(), 1)
            self.assertEqual(started, {task.task_id for task in tasks})
            # Dependent tasks are never sent to this eligible wave by the scheduler.
        self.assertEqual(cancelled, started)

    async def test_newly_unblocked_task_cannot_jump_the_concurrency_limit(self):
        plan = PlanningBundle.model_validate_json(
            build_evidence().additional[-1].source.content
        )
        tasks = [
            plan.plan.tasks[0].model_copy(update={"task_id": f"TASK-{i:03}"})
            for i in range(1, 4)
        ]
        base = project()
        base.tasks = []
        scope = TaskBuildScope(tasks[0], (), SimpleNamespace(project=base))

        async def wait(*args, **kwargs):
            await asyncio.Event().wait()

        async with IndependentTasks(2, builder=wait) as pool:
            await pool.launch(tasks[1:], scope, None, None, None, None)
            self.assertEqual(pool.launchable(tasks, scope), [])
            self.assertIs(pool.next_ready(tasks), tasks[1])

    async def test_changed_live_limit_caps_new_waves_and_prevents_direct_bypass(self):
        plan = PlanningBundle.model_validate_json(
            build_evidence().additional[-1].source.content
        )
        tasks = [
            plan.plan.tasks[0].model_copy(update={"task_id": f"TASK-{i:03}"})
            for i in range(1, 5)
        ]
        base = project()
        base.tasks = []
        scope = TaskBuildScope(tasks[0], (), SimpleNamespace(project=base))
        provider = SimpleNamespace(concurrency_limit=2)

        async def wait(*args, **kwargs):
            await asyncio.Event().wait()

        async with IndependentTasks(3, builder=wait) as pool:
            await pool.launch(tasks, scope, provider, None, None, None)
            self.assertEqual(set(pool.pending), {"TASK-001", "TASK-002"})
            provider.concurrency_limit = 1
            self.assertIs(pool.next_ready([*tasks[2:], *tasks[:2]], provider), tasks[0])
            await pool.launch(tasks, scope, provider, None, None, None)
            self.assertEqual(len(pool.pending), 2)
            provider.concurrency_limit = 8
            await pool.launch(tasks, scope, provider, None, None, None)
            self.assertEqual(len(pool.pending), 3)

    async def test_shared_writes_stay_serial_across_waves(self):
        plan = PlanningBundle.model_validate_json(
            build_evidence().additional[-1].source.content
        )
        base = project()
        base.tasks = []
        scope = TaskBuildScope(plan.plan.tasks[0], (), SimpleNamespace(project=base))
        tasks = [
            scope.task.model_copy(
                update={"task_id": f"TASK-{i:03d}", "shared_writes": [key]}
            )
            for i, key in enumerate(["migration", "migration", "screen"], 1)
        ]

        async def wait(*args, **kwargs):
            await asyncio.Event().wait()

        async with IndependentTasks(3, builder=wait) as pool:
            await pool.launch(tasks[:1], scope, None, None, None, None)
            await pool.launch(tasks[1:], scope, None, None, None, None)
            self.assertEqual(set(pool.pending), {"TASK-001", "TASK-003"})
            self.assertIs(pool.next_ready([tasks[1], tasks[0]]), tasks[0])

    async def test_failed_speculation_retries_after_the_baseline_advances(self):
        plan = PlanningBundle.model_validate_json(
            build_evidence().additional[-1].source.content
        )
        base = SimpleNamespace(project=project())
        current = SimpleNamespace(project=project(201))
        scope = TaskBuildScope(plan.plan.tasks[0], (), current)
        calls = []

        async def build(*args, task_scope):
            calls.append(task_scope.previous)
            return current

        failed = asyncio.get_running_loop().create_future()
        failed.set_exception(ProviderUnavailableError("provider_invalid_response"))
        async with IndependentTasks(2, builder=build) as pool:
            pool.pending[scope.task.task_id] = (failed, base)
            self.assertIs(await pool.consume(scope, None, None, None, None), current)
        self.assertEqual(calls, [current])

    async def test_unchanged_files_still_requalify_a_changed_completed_task_chain(self):
        from core.v1.services.build.schemas import (
            BuildBundle,
            TaskBuildExecution,
            TaskKnowledge,
        )
        from tests.agent_stream_results import _agent_result
        from tests.test_build_resilience import check

        evidence = build_evidence(requirements={"REQ-001": "Auth", "REQ-002": "CRUD"})
        plan = PlanningBundle.model_validate_json(
            next(
                i.source.content
                for i in evidence.additional
                if i.source.category == "implementation_plan"
            )
        )
        base = project()
        base.tasks = [base.tasks[0].model_copy(update={"task_id": "TASK-000"})]
        current, branch = base.model_copy(deep=True), base.model_copy(deep=True)
        current.tasks.append(base.tasks[0].model_copy(update={"task_id": "TASK-001"}))
        branch.tasks.append(base.tasks[0].model_copy(update={"task_id": "TASK-002"}))
        metadata = TaskBuildExecution(
            task_id="TASK-002",
            title="CRUD",
            requirement_ids=["REQ-002"],
            completed_task_ids=["TASK-000"],
            active_test_ids=["TC-001"],
            pending_test_ids=[],
            previous_artifact_id="before",
        )
        bundle = BuildBundle(
            prompt_version="unit",
            inputs=[],
            status="checks_passed",
            project=branch,
            verification=verification(),
            checks=[check()],
            model_calls=0,
            latency_ms=0,
            workspace_key="a" * 32,
            task_execution=metadata,
        )
        seen = []

        async def qualify(*args, task_scope):
            seen.append(task_scope)
            return replace(
                _agent_result(
                    task_scope.previous.model_copy(
                        update={
                            "status": "checks_passed",
                            "stage_timings_ms": {"checks": 20},
                        }
                    ),
                    "q",
                ),
                cached_input_token_count=3,
            )

        scope = TaskBuildScope(
            plan.plan.tasks[1],
            ("TASK-000", "TASK-001"),
            bundle.model_copy(
                update={
                    "project": current,
                    "project_memory": [
                        TaskKnowledge(
                            task_id="TASK-001",
                            summary="Registration",
                            paths=["app.py"],
                            source_sha256="head",
                        )
                    ],
                }
            ),
            previous_artifact_id="after",
        )
        future = asyncio.get_running_loop().create_future()
        bundle.stage_timings_ms = {"coding": 30, "checks": 10}
        future.set_result(
            replace(_agent_result(bundle, "b"), cached_input_token_count=4)
        )
        async with IndependentTasks(2, builder=qualify) as pool:
            pool.pending["TASK-002"] = (
                future,
                SimpleNamespace(project=base, verification=bundle.verification),
            )
            result = await pool.consume(scope, None, None, None, None)
        self.assertEqual(len(seen), 1)
        self.assertEqual(result.output.project_memory, scope.previous.project_memory)
        self.assertEqual(result.cached_input_token_count, 7)
        self.assertEqual(result.output.stage_timings_ms, {"coding": 30, "checks": 30})
        self.assertEqual(
            {t.task_id for t in result.output.project.tasks},
            {"TASK-000", "TASK-001", "TASK-002"},
        )
        self.assertEqual(result.output.task_execution.previous_artifact_id, "after")
        self.assertEqual(
            result.output.task_execution.completed_task_ids, ["TASK-000", "TASK-001"]
        )

    async def test_only_a_known_failed_sibling_can_relink_a_same_command_result(self):
        from unittest.mock import AsyncMock

        from core.v1.services.build.schemas import BuildBundle, TaskBuildExecution
        from tests.agent_stream_results import _agent_result
        from tests.test_build_resilience import check

        plan = PlanningBundle.model_validate_json(
            build_evidence().additional[-1].source.content
        )
        task = plan.plan.tasks[0]
        common = BuildBundle(
            prompt_version="unit",
            inputs=[],
            status="checks_passed",
            project=project(),
            verification=verification(),
            checks=[check()],
            model_calls=1,
            latency_ms=1,
            workspace_key="a" * 32,
        )
        scope = TaskBuildScope(
            task, (), common, previous_artifact_id="new-receipt", base_sha="head"
        )
        branch = common.model_copy(
            update={
                "task_execution": TaskBuildExecution(
                    task_id=task.task_id,
                    title=task.title,
                    requirement_ids=task.requirement_ids,
                    completed_task_ids=[],
                    active_test_ids=task.test_ids,
                    pending_test_ids=[],
                    previous_artifact_id="previous-receipt",
                    base_sha="head",
                )
            }
        )
        result = _agent_result(branch, "r")
        for known_failure, same_authority in (
            (True, True),
            (False, True),
            (True, False),
        ):
            with self.subTest(
                known_failure=known_failure, same_authority=same_authority
            ):
                base = (
                    common
                    if same_authority
                    else common.model_copy(update={"prompt_version": "older-policy"})
                )
                builder = AsyncMock(return_value=result)
                future = asyncio.get_running_loop().create_future()
                future.set_result(result)
                async with IndependentTasks(None, builder=builder) as pool:
                    pool.pending[task.task_id] = (future, base)
                    actual = await pool.consume(
                        scope,
                        None,
                        None,
                        None,
                        None,
                        prior_is_failed_sibling=known_failure,
                    )
                if known_failure and same_authority:
                    builder.assert_not_awaited()
                    self.assertEqual(
                        actual.output.task_execution.previous_artifact_id, "new-receipt"
                    )
                    self.assertEqual(actual.output.model_calls, branch.model_calls)
                    self.assertEqual(actual.output.checks, branch.checks)
                    self.assertEqual(
                        branch.task_execution.previous_artifact_id, "previous-receipt"
                    )
                else:
                    builder.assert_awaited_once()
                    self.assertEqual(
                        builder.await_args.kwargs["task_scope"].previous.status,
                        "checks_failed",
                    )

    async def test_source_conflict_reuses_only_qa_from_the_current_suite_lineage(self):
        from core.v1.services.build.schemas import BuildBundle, VerificationRevision
        from core.v1.services.build.validation import files_hash
        from tests.agent_stream_results import _agent_result
        from tests.test_build_resilience import check

        evidence = build_evidence()
        plan = PlanningBundle.model_validate_json(
            evidence.additional[-1].source.content
        )
        suite = verification()
        start = BuildBundle(
            prompt_version="unit",
            inputs=[],
            status="checks_passed",
            project=project(),
            verification=suite,
            checks=[check()],
            model_calls=0,
            latency_ms=0,
            workspace_key="a" * 32,
        )
        branch = start.model_copy(deep=True)
        branch.project.files[0].content += "\n# Branch edit"
        branch.verification.files[0].content += "\n# Verified relative date fixture"
        branch.checks[0].verification_sha256 = files_hash(branch.verification.files)
        branch.verification_revisions.append(
            VerificationRevision(
                previous_sha256=files_hash(suite.files),
                revised_sha256=branch.checks[0].verification_sha256,
                changed_paths=[suite.files[0].path],
                explanation="Use a fixture date relative to the test clock",
                task_id=plan.plan.tasks[0].task_id,
            )
        )
        current = start.model_copy(deep=True)
        current.project.files[0].content += "\n# New head edit"
        seen = []

        async def qualify(*args, task_scope):
            seen.append(task_scope)
            return _agent_result(task_scope.previous, "q")

        for changed_baseline, passed in ((False, True), (False, False), (True, False)):
            with self.subTest(changed_baseline=changed_baseline, passed=passed):
                branch.verification_policy_sha256 = "original-policy"
                branch.checks = [
                    check(passed=passed).model_copy(
                        update={
                            "verification_sha256": files_hash(branch.verification.files)
                        }
                    )
                ]
                if changed_baseline:
                    current.verification.files[0].content += "\n# Head QA changed"
                scope = TaskBuildScope(plan.plan.tasks[0], (), current)
                future = asyncio.get_running_loop().create_future()
                future.set_result(_agent_result(branch, "b"))
                async with IndependentTasks(2, builder=qualify) as pool:
                    pool.pending[scope.task.task_id] = (future, start)
                    await pool.consume(scope, None, None, None, None)
                self.assertIs(seen[-1].previous, current)
                seed = seen[-1].verification_seed
                if changed_baseline:
                    self.assertIsNone(seed)
                elif passed:
                    self.assertIs(seed, branch)
                else:
                    self.assertEqual(seed.verification, branch.verification)
                    self.assertEqual(
                        seed.verification_revisions, branch.verification_revisions
                    )
                    self.assertIsNone(seed.verification_policy_sha256)
                    self.assertFalse(seed.checks[-1].passed)
                    self.assertEqual(
                        branch.verification_policy_sha256, "original-policy"
                    )

    def test_disjoint_source_changes_merge_and_overlap_never_silently_overwrites(self):
        base = project()
        current, branch = base.model_copy(deep=True), base.model_copy(deep=True)
        current.files[0].content += "\n# current"
        branch.files[1].content += "\n# branch"
        branch.tasks[0].task_id = "TASK-002"
        merged = merge_project(base, current, branch, "TASK-002")
        self.assertEqual(merged.files[0], current.files[0])
        self.assertEqual(merged.files[1], branch.files[1])
        branch.files[0].content += "\n# conflicting"
        with self.assertRaises(ConflictError):
            merge_project(base, current, branch, "TASK-002")

    def test_deleted_files_are_removed_only_when_unchanged_in_current_source(self):
        base = project()
        current, branch = base.model_copy(deep=True), base.model_copy(deep=True)
        removed = branch.files.pop(0)
        merged = merge_project(base, current, branch, branch.tasks[0].task_id)
        self.assertNotIn(removed.path, {f.path for f in merged.files})
        current.files[0].content += "\n# current change"
        with self.assertRaises(ConflictError):
            merge_project(base, current, branch, branch.tasks[0].task_id)
