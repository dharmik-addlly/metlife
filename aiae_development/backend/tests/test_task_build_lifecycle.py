"""Run real persisted task gates and resume handling without a live provider."""

from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from sqlalchemy import select

from core.v1.services.agents.runtime.quality_review import InvalidReviewResponseError
from core.v1.services.build.correction_review import CorrectionCriteria
from core.v1.services.build.schemas import BuildReview, ProjectFile
from core.v1.services.build.task_scope import TaskBuildScope
from core.v1.services.build.validation import (
    deferred_acceptance_cases,
    files_hash,
    open_build_decisions,
    source_contract,
)
from core.v1.services.github.task_delivery import qualified_task_build
from model.database.v1 import Artifact, ArtifactObject
from tests.agent_stream_fakes import parse_sse
from tests.agent_stream_results import _agent_result
from tests.test_github_build_delivery import GitHubDeliveryCase
from utils.v1.errors import ConflictError


class TaskBuildLifecycleTests(GitHubDeliveryCase):
    build_cases = {
        "TC-001": "REQ-001: GET / succeeds with status 200.",
        "TC-002": (
            "REQ-001: Measure monthly availability.\n"
            "- **Mandatory:** No\n"
            "- **Preconditions:**\n"
            "- Post-deployment: Collect a full month of real monitoring logs.\n"
            "- **Steps:**\n"
            "1. Measure unplanned availability from the logs.\n"
            "- **Expected result:** Availability meets the approved target."
        ),
    }

    async def test_detail_accepts_new_runtime_metadata_only_for_display(self):
        from pydantic import ValidationError

        from core.v1.services.build.schemas import BuildBundle, BuildDetails
        from tests.build_runtime_fixture import build_test_profile

        record = self.output.model_dump(mode="json")
        runtime = build_test_profile().model_dump(mode="json")
        record["runtime"] = {**runtime, "future_worker_capabilities": ["example"]}
        view = BuildDetails.model_validate(record)
        self.assertEqual(view.runtime.model_dump(mode="json"), runtime)
        with self.assertRaises(ValidationError):
            BuildBundle.model_validate(record)
        record["runtime"]["commands"] = "invalid"
        with self.assertRaises(ValidationError):
            BuildDetails.model_validate(record)

    async def test_failed_task_retry_preserves_user_feedback_before_generation(self):
        from sqlalchemy import select

        from model.database.v1 import Message

        self.output.status = "checks_failed"
        self.output.checks[-1].exit_code = 1
        feedback = "Improve the approved architecture and visible product states."
        result = await self._stream({"action": "start_build", "comment": feedback})
        self.assertIn("workflow_failed", result.text)
        comment = await self.session.scalar(
            select(Message).where(Message.body == feedback)
        )
        self.assertIsNotNone(comment)

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.settings.AIAE_BUILD_TASK_EXECUTION_ENABLED = True
        self.generated = []
        self.settings_git.GITHUB_AUTO_DELIVERY = True
        self.sid = self.system.id

        async def draft(
            provider,
            evidence,
            settings,
            progress,
            *,
            task_scope: TaskBuildScope | None = None,
            replacement_base_sha: str | None = None,
            replacement_seed=None,
        ):
            plan, cases = source_contract(evidence, open_build_decisions(evidence))
            baseline = next(
                row.source.content
                for row in evidence.additional
                if row.source.category == "test_case_baseline"
            )
            metadata = task_scope.constrain(plan, cases)[1] if task_scope else None
            result = self.output.model_copy(deep=True)
            result.task_execution = metadata
            result.deferred_cases = deferred_acceptance_cases(
                baseline, self.build_cases.keys() - cases
            )
            if replacement_base_sha:
                result.repository_baseline = {
                    "base_sha": replacement_base_sha,
                    "mode": "approved_replacement",
                }
            if metadata and metadata.mode == "revision":
                result.project.files[2].content += "\nCorrected setup instructions.\n"
            result.workspace_key = uuid4().hex
            result.checks[-1].executed_test_ids = ["TC-001"]
            result.checks[-1].project_sha256 = files_hash(result.project.files)
            result.checks[-1].verification_sha256 = files_hash(
                result.verification.files
            )
            result.reviews = [
                BuildReview(
                    attempt=0,
                    project_sha256=files_hash(result.project.files),
                    assessment=dict(summary="Reviewed task", verdict="ready"),
                )
            ]
            self.output = result
            self.generated.append(metadata)
            return _agent_result(result, "t")

        self.task_draft = AsyncMock(side_effect=draft)
        self.patches = [
            patch(
                "core.v1.services.build.task_generation.bound_source",
                new_callable=AsyncMock,
                return_value=[],
            ),
            patch(
                "core.v1.services.build.task_generation.GitHubConfig",
                return_value=self.settings_git,
            ),
            patch(
                "core.v1.services.build.task_generation.draft_build", self.task_draft
            ),
        ]
        for item in self.patches:
            item.start()
        self.addAsyncCleanup(self.stop_patches)

    async def stop_patches(self):
        for item in reversed(self.patches):
            item.stop()

    async def test_failed_task_preserves_independent_delivery_and_retry_order(self):
        await self._verify_independent_recovery(review_failure=False)

    async def test_invalid_review_recovers_after_independent_work_in_same_run(self):
        await self._verify_independent_recovery(review_failure=True)

    async def _verify_independent_recovery(self, *, review_failure):
        self.settings_git.GITHUB_AUTO_DELIVERY = False
        self.settings.AIAE_BUILD_TASK_DELIVERY_REQUIRED = False
        self.settings.AIAE_BUILD_PARALLEL_TASKS = 1
        original = self.task_draft.side_effect
        fixture = self.output.model_copy(deep=True)
        calls = []
        reject_first = True

        original_contract = source_contract

        def independent_plan(*args, active_task_ids=None):
            plan, cases = original_contract(*args, active_task_ids=active_task_ids)
            task = plan.plan.tasks[0]
            sibling = task.model_copy(update={"task_id": "TASK-002", "depends_on": []})
            dependent = task.model_copy(
                update={"task_id": "TASK-003", "depends_on": ["TASK-001"]}
            )
            plan.plan.tasks.extend([sibling, dependent])
            return plan, cases

        async def draft(*args, task_scope, **kwargs):
            self.output = fixture.model_copy(deep=True)
            result = await original(*args, task_scope=task_scope, **kwargs)
            task_id = task_scope.task.task_id
            template = fixture.project.tasks[0]
            result.output.project.tasks = [
                template.model_copy(update={"task_id": key})
                for key in (*task_scope.completed_task_ids, task_id)
            ]
            calls.append((task_id, task_scope.completed_task_ids))
            if review_failure and len(calls) == 1:
                raise ExceptionGroup(
                    "verification parts", [InvalidReviewResponseError()]
                )
            if not review_failure and reject_first and task_id == "TASK-001":
                result.output.status = "checks_failed"
                result.output.checks[-1].exit_code = 1
            return result

        self.task_draft.side_effect = draft
        with (
            patch(
                "core.v1.services.build.task_generation.source_contract",
                independent_plan,
            ),
            patch(__name__ + ".source_contract", independent_plan),
            patch.object(self.storage, "stream", wraps=self.storage.stream) as stream,
        ):
            first = await self._stream({"action": "start_build"})
            saved_keys = set(
                await self.session.scalars(
                    select(ArtifactObject.object_key)
                    .join(Artifact)
                    .where(
                        Artifact.system_id == self.sid,
                        Artifact.kind == "task_build_candidate",
                    )
                )
            )
            self.assertTrue(saved_keys)
            self.assertFalse(
                saved_keys & {call.args[0] for call in stream.call_args_list}
            )
            self.assertIn("task_needs_repair", first.text)
            if review_failure:
                self.assertIn("waiting_for_build_approval", first.text)
                self.assertEqual(
                    calls,
                    [
                        ("TASK-001", ()),
                        ("TASK-002", ()),
                        ("TASK-001", ("TASK-002",)),
                        ("TASK-003", ("TASK-002", "TASK-001")),
                    ],
                )
                return
            self.assertIn("workflow_failed", first.text)
            self.assertEqual(
                calls,
                [
                    ("TASK-001", ()),
                    ("TASK-002", ()),
                    ("TASK-001", ("TASK-002",)),
                ],
            )
            reject_first = False
            conversation_id = dict(parse_sse(first.text))["build_started"][
                "conversation_id"
            ]
            retry = await self._stream(
                {"action": "retry_current_step", "conversation_id": conversation_id}
            )
            self.assertIn("waiting_for_build_approval", retry.text)
            self.assertEqual(
                calls[3:],
                [
                    ("TASK-001", ("TASK-002",)),
                    ("TASK-003", ("TASK-002", "TASK-001")),
                ],
            )

    async def test_failed_task_is_saved_and_blocks_git_and_final_build(self):
        self.output.status = "checks_failed"
        self.output.checks[-1].exit_code = 1
        with patch(
            "core.v1.services.build.task_generation.deliver_build",
            new_callable=AsyncMock,
        ) as publish:
            response = await self._stream({"action": "start_build"})
            self.assertIn("workflow_failed", response.text)
            publish.assert_not_awaited()
        tasks = await self.client.get(f"/systems/{self.sid}/build-tasks")
        self.assertEqual(tasks.status_code, 200, tasks.text)
        rows = tasks.json()
        self.assertEqual(len(rows), 1, rows)
        task_id = rows[0]["artifact_id"]
        partial = await self.client.get(f"/systems/{self.sid}/build-tasks/{task_id}")
        self.assertEqual(partial.json()["status"], "checks_failed")
        wrong = await self.client.get(f"/systems/{self.sid}/builds/{task_id}")
        self.assertEqual(wrong.status_code, 404)
        with self.assertRaises(ConflictError):
            await qualified_task_build(
                self.session,
                self.principal,
                self.system.id,
                UUID(task_id),
                self.storage,
            )

    async def test_task_merges_before_final_approval_and_retry_reuses_exact_source(
        self,
    ):
        self.settings_git.GITHUB_AUTO_DELIVERY = True

        async def publish(project, *args, **kwargs):
            self.assertIn("feat(task-001):", kwargs["commit_text"])
            self.expected_branch = args[1]
            return dict(
                base_sha="b" * 40,
                head_sha="c" * 40,
                source_sha256=files_hash(project.files),
                source_policy_passed=True,
                other_refs_unchanged=True,
            )

        with (
            patch(
                "core.v1.services.build.task_generation.GitHubClient",
                return_value=self.git_client,
            ),
            patch(
                "core.v1.services.github.delivery.publish_snapshot",
                new_callable=AsyncMock,
                side_effect=publish,
            ) as pushed,
        ):
            response = await self._stream({"action": "start_build"})
            self.assertNotIn("workflow_failed", response.text, response.text)
            final_id = self._event_data(response, "build_completed")[
                "build_artifact_id"
            ]
            self.assertEqual(self.task_draft.await_count, 1)
            self.assertEqual(pushed.await_count, 1)
            bundle = await self.client.get(f"/systems/{self.sid}/builds/{final_id}")
            final = bundle.json()
            self.assertIsNone(final["task_execution"])
            self.assertEqual(final["task_results"][0]["status"], "merged")
            self.assertEqual(final["task_results"][0]["test_ids"], ["TC-001"])
            self.assertEqual(
                [case["test_id"] for case in final["deferred_cases"]], ["TC-002"]
            )
            task_id = final["task_results"][0]["artifact_id"]
            self.assertNotEqual(final_id, task_id)
            repeated = await self._stream({"action": "start_build"})
            self.assertNotIn("workflow_failed", repeated.text)
            self.assertEqual(self.task_draft.await_count, 1)
            self.assertEqual(pushed.await_count, 1)
        await self.add_build_input("implementation_plan", "A changed approved plan")
        await self.session.commit()
        with self.assertRaises(ConflictError):
            await qualified_task_build(
                self.session,
                self.principal,
                self.system.id,
                UUID(task_id),
                self.storage,
            )

    async def test_missing_git_connection_policy_fails_before_generation(self):
        self.settings_git.GITHUB_AUTO_DELIVERY = False
        self.settings.AIAE_BUILD_TASK_DELIVERY_REQUIRED = True
        response = await self._stream({"action": "start_build"})
        self.assertIn("workflow_failed", response.text)
        self.task_draft.assert_not_awaited()

    async def test_local_build_cannot_publish_to_a_connected_repository(self):
        self.settings.AIAE_BUILD_TASK_DELIVERY_REQUIRED = True
        self.settings.AIAE_BUILD_LOCAL_SYSTEM_IDS = frozenset({self.system.id})
        self.assertTrue(self.settings.requires_delivery(uuid4()))
        self.assertFalse(self.settings.requires_delivery(self.system.id))
        response = await self._stream({"action": "start_build"})
        self.assertIn("workflow_failed", response.text)
        self.task_draft.assert_not_awaited()

    async def test_repository_replacement_delivers_only_the_approved_whole_build(self):
        base = self.development
        self.settings_git.GITHUB_REPLACE_DEVELOPMENT_BASES = {
            f"{self.sid}/example/project": base
        }

        async def publish(project, *args, **kwargs):
            self.assertEqual(args[3], base)
            self.assertIs(kwargs["replace_base"], True)
            self.expected_branch = args[1]
            return {
                "base_sha": base,
                "head_sha": self.pull_head,
                "source_sha256": files_hash(project.files),
                "other_refs_unchanged": True,
                "source_policy_passed": True,
            }

        with (
            patch(
                "core.v1.services.agents.graph.build.GitHubConfig",
                return_value=self.settings_git.model_copy(
                    update={"GITHUB_AUTO_DELIVERY": False}
                ),
            ),
            patch(
                "core.v1.services.github.delivery.publish_snapshot",
                new_callable=AsyncMock,
                side_effect=publish,
            ) as pushed,
        ):
            await self.candidate(approve=True)
            pushed.assert_not_awaited()
            self.assertEqual(
                self.task_draft.await_args.kwargs["replacement_base_sha"], base
            )
            self.assertNotIn("task_scope", self.task_draft.await_args.kwargs)
            result = await self.deliver()
        self.assertEqual(result["status"], "merged")
        pushed.assert_awaited_once()

    async def test_review_feedback_creates_fix_pr_and_handover_retains_task_evidence(
        self,
    ):
        from io import BytesIO
        from types import SimpleNamespace
        from zipfile import ZipFile

        from core.v1.services.build.handover import handover_zip
        from core.v1.services.github.delivery import deliver_build

        # Both the original immutable task artifact and the revised cumulative
        # candidate must remain available to API clients and handover packaging.
        files = self.output.project.files
        files.extend(
            ProjectFile(path=f"docs/page-{i}.md", content=f"Page {i}\n")
            for i in range(81 - len(files))
        )
        expected_paths = {f.path for f in files}
        count = 0

        async def publish(project, *args, **kwargs):
            nonlocal count
            count += 1
            self.expected_branch = args[1]
            self.pull_head = ("c" if count == 1 else "f") * 40
            self.next_merge_sha = ("d" if count == 1 else "e") * 40
            if count == 2:
                self.assertTrue(kwargs["commit_text"].startswith("fix(task-001):"))
            return dict(
                base_sha=args[3],
                head_sha=self.pull_head,
                source_sha256=files_hash(project.files),
                source_policy_passed=True,
                other_refs_unchanged=True,
            )

        with (
            patch(
                "core.v1.services.build.task_generation.GitHubClient",
                return_value=self.git_client,
            ),
            patch(
                "core.v1.services.github.delivery.publish_snapshot",
                new_callable=AsyncMock,
                side_effect=publish,
            ) as pushed,
            patch(
                "core.v1.services.build.task_generation.revision_selection",
                new_callable=AsyncMock,
                return_value=(
                    SimpleNamespace(
                        task_ids=["TASK-001"],
                        integrated_correction_ids=[],
                        targets=[
                            SimpleNamespace(
                                task_id="TASK-001",
                                kind="application_source",
                                correction_ids=[],
                                feedback_quote="Correct setup instructions",
                            )
                        ],
                        rationale="Correct setup instructions.",
                    ),
                    CorrectionCriteria(criteria=[]),
                ),
            ),
        ):
            _, original_id = await self.start_build()
            rejected = await self._stream(
                dict(
                    action="decide_build",
                    artifact_id=original_id,
                    decision="request_changes",
                    comment="Correct setup instructions while preserving behavior.",
                )
            )
            self.assertNotIn("workflow_failed", rejected.text, rejected.text)
            revised = await self._stream(dict(action="revise_build"))
            self.assertNotIn("workflow_failed", revised.text, revised.text)
            revised_id = self._event_data(revised, "build_completed")[
                "build_artifact_id"
            ]
            result = await self.client.get(f"/systems/{self.sid}/builds/{revised_id}")
            results = result.json()["task_results"]
            self.assertEqual(len(results), 2)
            self.assertEqual(
                {f["path"] for f in result.json()["project"]["files"]}, expected_paths
            )
            original_task = await self.client.get(
                f"/systems/{self.sid}/build-tasks/{results[0]['artifact_id']}"
            )
            self.assertEqual(original_task.status_code, 200, original_task.text)
            self.assertEqual(
                {f["path"] for f in original_task.json()["project"]["files"]},
                expected_paths,
            )
            self.assertNotEqual(
                results[0]["source_sha256"], results[1]["source_sha256"]
            )
            self.assertEqual(pushed.await_count, 2)
            approved = await self._stream(
                dict(
                    action="decide_build",
                    artifact_id=revised_id,
                    decision="approve",
                )
            )
            self.assertNotIn("workflow_failed", approved.text, approved.text)
            receipt = await deliver_build(
                self.session,
                self.principal,
                self.sid,
                UUID(revised_id),
                self.storage,
                self.git_client,
                uuid4(),
            )
            self.assertEqual(receipt["delivery_mode"], "taskwise")
            self.assertEqual(len(receipt["task_receipts"]), 2)
            self.assertEqual(pushed.await_count, 2)
            with (
                patch(
                    "core.v1.services.build.final_testing.bound_source",
                    AsyncMock(return_value=self.output.project.files),
                ) as snapshot,
                patch(
                    "core.v1.services.build.final_testing.require_development_head",
                    new_callable=AsyncMock,
                ) as head,
            ):
                tested = await self._stream({"action": "start_final_tests"})
            snapshot.assert_awaited_once()
            head.assert_awaited_once()
            self.assertNotIn("workflow_failed", tested.text, tested.text)
            final_id = self._event_data(tested, "final_tests_completed")[
                "final_tests_artifact_id"
            ]
            final_conversation = self._event_data(tested, "final_tests_completed")[
                "conversation_id"
            ]
            accepted = await self.decide(
                final_conversation, "decide_final_tests", final_id
            )
            self.assertNotIn("workflow_failed", accepted.text, accepted.text)
            raw = await handover_zip(
                self.session, self.principal, self.sid, UUID(revised_id), self.storage
            )
            with ZipFile(BytesIO(raw)) as pack:
                self.assertEqual(
                    {
                        name.removeprefix("project/")
                        for name in pack.namelist()
                        if name.startswith("project/")
                    },
                    expected_paths,
                )
                self.assertIn(
                    "qa/tasks/TASK-001/"
                    + results[0]["artifact_id"]
                    + "/build-evidence.json",
                    pack.namelist(),
                )
                self.assertIn("uat-sheet.csv", pack.namelist())
            with (
                patch(
                    "core.v1.services.build.handover.delivery_status",
                    return_value={**receipt, "merge_sha": "0" * 40},
                ),
                self.assertRaisesRegex(ConflictError, "differs from the tested commit"),
            ):
                await handover_zip(
                    self.session,
                    self.principal,
                    self.sid,
                    UUID(revised_id),
                    self.storage,
                )
