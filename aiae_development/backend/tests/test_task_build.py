"""Task boundaries cannot invent ownership, skip dependencies or edit frozen locks."""

import json
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.build.editing import ProjectRepair, apply_repair
from core.v1.services.build.runtime_seeds import attach_runtime_seeds, prompt_project
from core.v1.services.build.schemas import ProjectFile
from core.v1.services.build.task_revision import (
    TaskRevisionSelection,
    revision_selection,
)
from core.v1.services.build.task_scope import (
    TaskBuildScope,
    coding_contract,
    coding_verification,
)
from core.v1.services.build.validation import source_contract
from core.v1.services.github.delivery_naming import commit_message, delivery_names
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.build_fixture import build_evidence
from tests.test_build import project
from utils.v1.errors import ConflictError


class TaskRevisionSelectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_legacy_or_unquoted_assignments_are_reclassified(self):
        feedback = "Correct the response and record its result."
        evidence = replace(
            build_evidence(), review_messages=(AIMessage(role="user", text=feedback),)
        )
        plan, _ = source_contract(evidence)
        previous = SimpleNamespace(project=project())
        selected = TaskRevisionSelection(
            targets=[
                dict(
                    task_id="TASK-001",
                    kind="application_source",
                    feedback_quote="Correct the response",
                )
            ],
            rationale="The product response must change.",
        )
        invalid = selected.model_copy(deep=True)
        invalid.targets[0].feedback_quote = "invented instruction"
        provider = LifecycleProvider(
            [
                _agent_result(value, "selection")
                for value in (invalid, selected, selected)
            ]
        )
        with TemporaryDirectory() as temp:
            args = (provider, evidence, previous, plan, Path(temp))
            self.assertEqual(await revision_selection(*args), selected)
            self.assertEqual(len(provider.requests), 2)
            self.assertEqual(await revision_selection(*args), selected)
            self.assertEqual(len(provider.requests), 2)
            cache = next((Path(temp) / "task-revisions").glob("*.json"))
            cache.write_text(
                json.dumps(dict(task_ids=["TASK-001"], rationale="Old text"))
            )
            self.assertEqual(await revision_selection(*args), selected)
            self.assertEqual(len(provider.requests), 3)


class TaskScopeTests(unittest.TestCase):
    def test_coder_sees_current_cases_without_mutating_the_frozen_suite(self):
        from tests.native_build_fixture import native_verification

        suite = native_verification("python")
        original = suite.model_dump_json()
        current = coding_verification(suite, {"TC-001"})
        self.assertEqual([case.test_id for case in current.cases], ["TC-001"])
        self.assertEqual(suite.model_dump_json(), original)
        self.assertIs(coding_verification(suite, None), suite)

    def test_coding_contract_names_approved_active_routes_without_test_source(self):
        from tests.native_build_fixture import native_verification

        suite = native_verification("python")
        suite.contract = (
            "GET /api/v1/tasks/{task_id} reads one task. "
            "POST /api/v1/archive archives a task."
        )
        suite.files[0].content = (
            "def test_newer():\n"
            '    response = client.get(f"{base}/api/v1/tasks/{task_id}")\n'
            "    assert response.status_code == 200\n"
            '    client.get(f"{base}/api/v1/fixture-only")\n'
            "def test_invalid_version():\n"
            '    client.post(base + "/api/v1/archive")\n'
        )
        contract = json.loads(coding_contract(suite, {"TC-001"}))
        self.assertEqual(
            contract["active_case_api_operations"],
            {"GET /api/v1/tasks/{parameter}": ["TC-001"]},
        )
        self.assertNotIn("files", contract)
        self.assertNotIn("fixture-only", str(contract))

    def setUp(self):
        self.plan, _ = source_contract(build_evidence())
        self.first = self.plan.plan.tasks[0]
        self.first.title = "Implement sign-up"
        self.first.test_ids = ["TC-001"]
        self.second = self.first.model_copy(
            update={
                "task_id": "TASK-002",
                "title": "Implement sign-in",
                "depends_on": ["TASK-001"],
                "test_ids": ["TC-002"],
            }
        )
        self.plan.plan.tasks.append(self.second)

    def test_dependencies_and_previous_source_are_required_before_next_task(self):
        with self.assertRaises(ConflictError):
            TaskBuildScope(self.second, ()).constrain(self.plan, {"TC-001", "TC-002"})
        partial, meta = TaskBuildScope(self.first, ()).constrain(
            self.plan, {"TC-001", "TC-002"}
        )
        self.assertEqual([t.task_id for t in partial.plan.tasks], ["TASK-001"])
        self.assertEqual(meta.pending_test_ids, ["TC-002"])
        previous = SimpleNamespace(project=project(), task_execution=meta)
        full, meta2 = TaskBuildScope(self.second, ("TASK-001",), previous).constrain(
            self.plan, {"TC-001", "TC-002"}
        )
        self.assertEqual(meta2.active_test_ids, ["TC-001", "TC-002"])
        self.assertEqual(len(full.plan.tasks), 2)
        previous.project.tasks = []
        with self.assertRaises(ConflictError):
            TaskBuildScope(self.second, ("TASK-001",), previous).constrain(
                self.plan, {"TC-001", "TC-002"}
            )

    def test_host_allows_only_the_current_approved_new_task(self):
        original = project()
        next_mapping = original.tasks[0].model_copy(update={"task_id": "TASK-002"})
        with self.assertRaises(ValueError):
            apply_repair(original, ProjectRepair(tasks=[next_mapping]))
        updated = apply_repair(
            original,
            ProjectRepair(tasks=[next_mapping]),
            allowed_tasks={"TASK-001": {"REQ-001"}, "TASK-002": {"REQ-001"}},
        )
        self.assertEqual([t.task_id for t in updated.tasks], ["TASK-001", "TASK-002"])
        with self.assertRaises(ValueError):
            apply_repair(
                original,
                ProjectRepair(
                    tasks=[
                        next_mapping.model_copy(update={"requirement_ids": ["REQ-999"]})
                    ]
                ),
                allowed_tasks={"TASK-002": {"REQ-001"}},
            )

    def test_real_lock_is_preserved_and_cannot_be_edited_or_renamed(self):
        seed = ProjectFile(
            path="frontend/package-lock.json", content='{"lockfileVersion":3}\n'
        )
        original = attach_runtime_seeds(project(), [seed])
        for repair in (
            ProjectRepair(edits=[dict(path=seed.path, old_text="3", new_text="2")]),
            ProjectRepair(delete_files=[seed.path]),
            ProjectRepair(rename_files={seed.path: "frontend/other.json"}),
        ):
            with self.subTest(repair=repair), self.assertRaises(ValueError):
                apply_repair(original, repair, protected_paths=frozenset({seed.path}))
        altered = seed.model_copy(update={"content": "fake lock"})
        with self.assertRaises(ValueError):
            attach_runtime_seeds(
                original.model_copy(update={"files": [altered]}), [seed]
            )
        message = prompt_project(original)
        self.assertNotIn("lockfileVersion", message)
        self.assertIn("sha256", message)
        self.assertEqual(original.files[-1], seed)

    def test_pinned_manifest_is_replaced_with_the_current_image_version(self):
        seed = ProjectFile(path="backend/requirements.txt", content="pytest==9.0.3\n")
        pinned = seed.model_copy(update={"content": "pytest==9.0.1\n"})
        original = project()
        imported = original.model_copy(update={"files": [*original.files, pinned]})
        with self.assertRaises(ValueError):
            attach_runtime_seeds(imported, [seed])
        normalized = attach_runtime_seeds(imported, [seed], repository_files=[pinned])
        self.assertEqual(normalized.files, [*original.files, seed])
        changed = seed.model_copy(update={"content": "pytest==9.0.2\n"})
        tampered = original.model_copy(update={"files": [*original.files, changed]})
        with self.assertRaises(ValueError):
            attach_runtime_seeds(tampered, [seed], repository_files=[pinned])

    def test_branch_and_commit_names_are_human_readable_and_traceable(self):
        _, meta = TaskBuildScope(self.first, ()).constrain(
            self.plan, {"TC-001", "TC-002"}
        )
        artifact = str(uuid4())
        bundle = SimpleNamespace(task_execution=meta, project=project())
        branch, subject, scope = delivery_names(bundle, artifact)
        self.assertEqual(branch, "feature/task-001-implement-sign-up-" + artifact[:8])
        self.assertEqual(subject, "feat(task-001): Implement sign-up")
        message = commit_message(
            subject, artifact, "a" * 64, meta.task_id, meta.requirement_ids
        )
        self.assertIn("AIAE-Task: TASK-001", message)
        self.assertIn("Requirements: REQ-001", message)
        self.assertEqual(scope, "task-001")
