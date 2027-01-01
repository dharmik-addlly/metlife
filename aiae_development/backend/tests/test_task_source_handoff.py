"""Recover only a completed, unpublished sibling under its verified origin."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.build_config import BuildConfig
from core.v1.services.build.checkpoint import BuildCheckpoint
from core.v1.services.build.drafting import draft_build
from core.v1.services.build.schemas import (
    BuildBundle,
    TaskBuildExecution,
    VerificationRevision,
)
from core.v1.services.build.task_handoff import TaskSourceHandoff, retire_task_handoff
from core.v1.services.build.task_scope import TaskBuildScope
from core.v1.services.build.validation import files_hash
from core.v1.services.planning.schemas import PlanningBundle, TestPrerequisite
from tests.build_fixture import build_evidence
from tests.build_runtime_fixture import (
    ProfiledBuildProvider,
    build_test_profile,
    profiled_project,
)
from tests.test_build import project, verification
from tests.test_build_resilience import check


class TaskSourceHandoffTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.qa = verification()
        self.task = TaskBuildExecution(
            task_id="TASK-003",
            title="Sibling",
            requirement_ids=["REQ-001"],
            completed_task_ids=["TASK-001"],
            active_test_ids=["TC-001"],
            pending_test_ids=[],
            previous_artifact_id="first",
            base_sha="pinned",
        )
        self.scope = dict(
            source_scope={
                "inputs": ["approved artifact and digest"],
                "previous_source": "source",
                "runtime": "runtime",
                "model": "model",
            },
            task=self.task,
            ancestor_receipt="delivered",
            evidence_fingerprint="evidence",
            verification_policy="approved QA and its current reviewer",
            executor="executor",
            revisions=[],
            readiness=None,
        )
        self.bundle = BuildBundle(
            prompt_version="unit",
            inputs=[],
            project=project(),
            verification=self.qa,
            status="checks_failed",
            checks=[check(passed=False)],
            model_calls=0,
            latency_ms=1,
            workspace_key=uuid4().hex,
            task_execution=self.task,
        )

    def open(self, **changes):
        return TaskSourceHandoff.open(self.root, **{**self.scope, **changes})

    def test_completion_without_sql_receipt_recovers_on_sibling_audit_change(self):
        old = self.open()
        original_replace = Path.replace

        # BaseException simulates termination before the terminal filename and SQL
        # receipt exist. The final bytes have already been made durable.
        def terminate(source, target):
            if Path(target).name == "build.json":
                raise KeyboardInterrupt
            return original_replace(source, target)

        with (
            patch.object(Path, "replace", terminate),
            self.assertRaises(KeyboardInterrupt),
        ):
            old.publish(self.root, self.bundle)
        self.assertFalse(
            (self.root / self.bundle.workspace_key / "build.json").exists()
        )
        sibling = self.task.model_copy(
            update={"previous_artifact_id": "failed sibling"}
        )
        new = self.open(task=sibling)
        self.assertEqual(new.path, old.path)
        restored = new.recover(self.qa, [])
        self.assertEqual(restored.project, self.bundle.project)
        self.assertNotEqual(restored.workspace_key, self.bundle.workspace_key)
        self.assertEqual((restored.phase, restored.attempt), ("checks", 0))
        self.assertFalse(restored.checks or restored.reviews or restored.diagnoses)
        self.assertTrue(restored.requires_fresh_check)
        self.assertIsNone(restored.verification_policy_sha256)
        self.assertIsNone(restored.verification)
        for changes in (
            {"task": sibling.model_copy(update={"base_sha": "new head"})},
            {"task": sibling.model_copy(update={"active_test_ids": ["TC-002"]})},
            {"ancestor_receipt": "different receipt on same head"},
            {"verification_policy": "new QA or reviewer"},
            {"evidence_fingerprint": "changed governed evidence"},
            {"executor": "changed executor"},
            *(
                {"source_scope": {**self.scope["source_scope"], k: "changed"}}
                for k in self.scope["source_scope"]
            ),
        ):
            with self.subTest(changes=changes):
                self.assertIsNone(self.open(**changes).recover(self.qa, []))

    async def test_draft_build_rechecks_unpublished_completion_on_new_audit_receipt(
        self,
    ):
        evidence = build_evidence(
            requirements={"REQ-001": "Serve home.", "REQ-002": "Show status."}
        )
        plan_row = evidence.additional[-1]
        plan = PlanningBundle.model_validate_json(plan_row.source.content)
        first, second = plan.plan.tasks
        second.depends_on = [first.task_id]
        plan.test_dependencies = [
            TestPrerequisite(
                test_id="TC-001",
                test_quote="GET / succeeds",
                required_task_ids=[first.task_id],
                reason="The base endpoint must exist.",
            )
        ]
        evidence = replace(
            evidence,
            additional=(
                *evidence.additional[:-1],
                replace(
                    plan_row,
                    source=replace(plan_row.source, content=plan.model_dump_json()),
                ),
            ),
        )
        previous = self.bundle.model_copy(
            update={
                "status": "checks_passed",
                "checks": [check()],
                "runtime": build_test_profile(),
                "project": profiled_project(),
                "task_execution": None,
            }
        )
        scope = TaskBuildScope(
            second,
            (first.task_id,),
            previous=previous,
            base_sha="pinned",
            previous_artifact_id="starting receipt",
            delivered_artifact_id="verified receipt",
        )
        completed = previous.project.model_copy(deep=True)
        completed.tasks.append(
            completed.tasks[0].model_copy(
                update={
                    "task_id": second.task_id,
                    "requirement_ids": second.requirement_ids,
                }
            )
        )
        settings = BuildConfig(
            _env_file=None,
            AIAE_BUILD_ROOT=self.root,
            AIAE_BUILD_PROFILES=[previous.runtime],
            AIAE_BUILD_AGENT_ENABLED=False,
            AIAE_BUILD_VERIFICATION_PROBES=0,
        )
        provider = ProfiledBuildProvider([])
        progress = []
        module = "core.v1.services.build.drafting."
        with (
            patch(module + "image_identity", AsyncMock(return_value="sha256:test")),
            patch(
                module + "_prepare_verification", AsyncMock(return_value=(self.qa, []))
            ),
            patch(
                module + "DockerBuildRunner.check", AsyncMock(return_value=check())
            ) as native,
            patch(
                module + "_review_build_attempt", AsyncMock(return_value=True)
            ) as review,
        ):
            # Seed the first command with an in-flight draft. It reaches the real
            # completion handoff, then the command stops before SQL publication.
            with patch.object(
                TaskSourceHandoff,
                "recover",
                return_value=BuildCheckpoint(
                    workspace_key=uuid4().hex, phase="checks", project=completed
                ),
            ):
                old = await draft_build(provider, evidence, settings, task_scope=scope)
            retry = replace(scope, previous_artifact_id="new failed sibling receipt")
            new = await draft_build(
                provider, evidence, settings, progress.append, task_scope=retry
            )
        self.assertIn(
            "Resuming the saved build at automated checks",
            [p["message"] for p in progress],
        )
        self.assertEqual(native.await_count, 2)
        self.assertEqual(review.await_count, 2)
        self.assertEqual(old.output.project, new.output.project)
        self.assertNotEqual(old.output.workspace_key, new.output.workspace_key)
        self.assertEqual(
            new.output.task_execution.previous_artifact_id, retry.previous_artifact_id
        )

    def test_revised_protected_qa_requires_an_exact_unbroken_chain(self):
        revised = self.qa.model_copy(deep=True)
        revised.files[0].content += "\n# Independent fixture correction\n"
        revision = VerificationRevision(
            previous_sha256=files_hash(self.qa.files),
            revised_sha256=files_hash(revised.files),
            changed_paths=[revised.files[0].path],
            explanation="Independently reviewed correction",
        )
        self.bundle.verification = revised
        self.bundle.verification_revisions = [revision]
        self.open().publish(self.root, self.bundle)
        state = self.open().recover(self.qa, [])
        self.assertEqual(state.verification, revised)
        self.assertEqual(state.verification_revisions, [revision])
        self.assertIsNone(state.verification_policy_sha256)
        self.assertIsNone(self.open().recover(verification("different test suite"), []))
        self.bundle.verification_revisions = []
        self.open().publish(self.root, self.bundle)
        self.assertIsNone(self.open().recover(self.qa, []))

    def test_corrupt_terminal_and_optional_disk_failure_do_not_grant_credit(self):
        handle = self.open()
        handle.publish(self.root, self.bundle)
        target = self.root / self.bundle.workspace_key / "build.json"
        self.assertLess(handle.path.stat().st_size, 300)
        archive = next(handle.path.parent.glob("*.bundle"))
        self.assertTrue(archive.samefile(target))
        self.assertFalse(list(target.parent.glob(".handoff-*.json")))
        target.write_bytes(b'{"changed":true}')
        self.assertIsNone(self.open().recover(self.qa, []))
        with patch.object(
            TaskSourceHandoff, "_replace", side_effect=OSError("read-only index")
        ):
            another = self.bundle.model_copy(update={"workspace_key": uuid4().hex})
            with self.assertLogs(
                "core.v1.services.build.task_handoff", level="WARNING"
            ):
                self.open().publish(self.root, another)
            saved = self.root / another.workspace_key / "build.json"
            self.assertEqual(
                BuildBundle.model_validate_json(saved.read_bytes()), another
            )
            retire_task_handoff(self.root, another)

    def test_overlapping_workspace_cleanup_preserves_the_registered_bytes(self):
        winner, late = self.open(), self.open()
        winner.publish(self.root, self.bundle)
        stale = self.bundle.model_copy(update={"project": project(409)})
        late.publish(self.root, stale)
        ordinary = self.root / stale.workspace_key / "build.json"
        self.assertEqual(BuildBundle.model_validate_json(ordinary.read_bytes()), stale)
        retire_task_handoff(self.root, stale)
        ordinary.unlink()
        self.assertEqual(self.open().recover(self.qa, []).project, self.bundle.project)

    def test_concurrent_completion_and_retirement_cannot_replace_newer_work(self):
        waiting = Barrier(2)

        def publish(value):
            handle = self.open()
            waiting.wait(timeout=2)
            handle.publish(self.root, value)

        other = self.bundle.model_copy(
            update={"workspace_key": uuid4().hex, "project": project(404)}
        )
        with ThreadPoolExecutor(2) as threads:
            tuple(threads.map(publish, [self.bundle, other]))
        existing = self.open()
        winner = existing.recover(self.qa, []).project
        old, later = (
            (self.bundle, other)
            if self.bundle.project == winner
            else (other, self.bundle)
        )
        stale = self.open()
        existing.publish(self.root, later)
        retire_task_handoff(self.root, old)
        stale.publish(self.root, old)
        self.assertEqual(self.open().recover(self.qa, []).project, later.project)
        late = self.open()
        retire_task_handoff(self.root, later)
        self.assertIsNone(self.open())
        late.publish(self.root, old)
        self.assertIsNone(self.open())
