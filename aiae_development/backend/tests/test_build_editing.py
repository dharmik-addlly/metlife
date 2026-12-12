"""Ensure AI-authored repairs cannot overwrite stale or protected source."""

import unittest
from dataclasses import replace
from unittest.mock import AsyncMock

from core.v1.services.build.editing import (
    FileEdit,
    ProjectRepair,
    apply_repair,
    repair_project,
)
from core.v1.services.build.runtime_selection import initial_request
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.test_build import project


class RepairBudgetTests(unittest.IsolatedAsyncioTestCase):
    async def test_structured_repair_reserves_budget_for_edits(self):
        candidate = project()
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            ProjectRepair(
                edits=[FileEdit(path="app.py", old_text="b'ok'", new_text="b'yes'")]
            ),
            "repair",
        )
        revised = await repair_project(
            provider,
            replace(initial_request(build_evidence()), thinking_level="high"),
            candidate,
            lambda value: None,
        )
        self.assertIn("b'yes'", revised.files[0].content)
        self.assertEqual(provider.generate.call_args.args[0].thinking_level, "low")


class AnchoredRepairTests(unittest.TestCase):
    def test_independent_stale_anchors_are_reported_together_atomically(self):
        original = project()
        paths = [file.path for file in original.files[:3]]
        edits = [
            FileEdit(path=path, old_text="obsolete source", new_text="replacement")
            for path in paths[:2]
        ]
        edits.append(FileEdit(path=paths[0], old_text="unvalidated", new_text="later"))
        edits.append(
            FileEdit(
                path=paths[2],
                old_text=original.files[2].content,
                new_text="valid independent change",
            )
        )
        with self.assertRaises(ValueError) as raised:
            apply_repair(original, ProjectRepair(edits=edits))
        message = str(raised.exception)
        self.assertIn("no changes committed", message)
        for path in paths[:2]:
            self.assertIn(path, message[:1000])
        self.assertNotIn(paths[2], message)
        self.assertEqual(original, project())

    def test_repeated_edits_require_the_exact_declared_match_count(self):
        original = project()
        original.files[0].content = "alpha = 1\nbeta = 1\n"
        path = original.files[0].path
        edit = FileEdit(
            path=path, old_text="= 1", new_text="= 2", expected_occurrences=2
        )
        repaired = apply_repair(original, ProjectRepair(edits=[edit]))
        self.assertEqual(repaired.files[0].content, "alpha = 2\nbeta = 2\n")
        self.assertEqual(original.files[0].content, "alpha = 1\nbeta = 1\n")
        for count in (1, 3):
            with self.assertRaisesRegex(ValueError, "expected"):
                apply_repair(
                    original,
                    ProjectRepair(
                        edits=[edit.model_copy(update={"expected_occurrences": count})]
                    ),
                )
        with self.assertRaises(ValueError):
            apply_repair(
                original, ProjectRepair(edits=[edit]), protected_paths=frozenset({path})
            )

    def test_unchanged_anchor_preserves_other_effective_edits(self):
        original = project(500)
        result = apply_repair(
            original,
            ProjectRepair(
                edits=[
                    FileEdit(path="app.py", old_text="500 OK", new_text="500 OK"),
                    FileEdit(path="app.py", old_text="500 OK", new_text="200 OK"),
                ]
            ),
        )
        self.assertIn("200 OK", result.files[0].content)
        self.assertIn("500 OK", original.files[0].content)

    def test_all_independent_path_errors_are_returned_in_one_correction(self):
        original = project()
        replacements = [
            original.files[0].model_copy(update={"path": path})
            for path in ("missing_one.py", "missing_two.py")
        ]
        task = original.tasks[0].model_copy(update={"paths": ["missing_three.py"]})
        with self.assertRaises(ValueError) as error:
            apply_repair(
                original, ProjectRepair(replace_files=replacements, tasks=[task])
            )
        for path in ("missing_one.py", "missing_two.py", "missing_three.py"):
            self.assertIn(path, str(error.exception))

    def test_structural_replacement_preserves_other_files_and_protected_bytes(self):
        original = project()
        replacement = original.files[0].model_copy(update={"content": "refactored"})
        repair = ProjectRepair(replace_files=[replacement])
        changed = apply_repair(original, repair)
        self.assertEqual(changed.files[0], replacement)
        self.assertEqual(changed.files[1:], original.files[1:])
        for invalid in (
            ProjectRepair(replace_files=[replacement, replacement]),
            ProjectRepair(
                replace_files=[replacement.model_copy(update={"path": "new"})]
            ),
        ):
            with self.assertRaises(ValueError):
                apply_repair(original, invalid)
        with self.assertRaises(ValueError):
            apply_repair(
                original, repair, protected_paths=frozenset({replacement.path})
            )

    def test_file_mode_repairs_are_explicit_and_cannot_change_managed_files(self):
        original = project()
        path = original.files[0].path
        mode = not original.files[0].executable
        repair = ProjectRepair(file_modes={path: mode})
        updated = apply_repair(original, repair)
        self.assertEqual(updated.files[0].content, original.files[0].content)
        self.assertEqual(updated.files[0].executable, mode)
        with self.assertRaises(ValueError):
            apply_repair(original, repair, protected_paths=frozenset({path}))
        with self.assertRaises(ValueError):
            apply_repair(original, ProjectRepair(file_modes={"missing.py": False}))

    def test_incremental_task_paths_preserve_existing_feature_traceability(self):
        original = project()
        added = original.files[0].model_copy(update={"path": "new_module.py"})
        updated = original.tasks[0].model_copy(
            update={"paths": [added.path], "explanation": "Add a feature helper"}
        )
        repaired = apply_repair(
            original, ProjectRepair(new_files=[added], tasks=[updated])
        )
        self.assertEqual(
            repaired.tasks[0].paths,
            list(dict.fromkeys([*original.tasks[0].paths, added.path])),
        )
        removed = original.tasks[0].paths[0]
        remaining = apply_repair(repaired, ProjectRepair(delete_files=[removed]))
        self.assertNotIn(removed, remaining.tasks[0].paths)
        self.assertIn(added.path, remaining.tasks[0].paths)

    def test_partial_task_updates_keep_unmentioned_tasks_and_ownership(self):
        original = project()
        original.tasks.append(
            original.tasks[0].model_copy(update={"task_id": "TASK-002"})
        )
        updated = original.tasks[0].model_copy(
            update={"explanation": "Updated binding"}
        )
        result = apply_repair(original, ProjectRepair(tasks=[updated]))
        self.assertEqual(result.tasks, [updated, original.tasks[1]])
        self.assertNotEqual(original.tasks[0].explanation, updated.explanation)
        for invalid in (
            updated.model_copy(update={"task_id": "TASK-999"}),
            updated.model_copy(update={"requirement_ids": ["REQ-999"]}),
        ):
            with self.assertRaisesRegex(ValueError, "ownership"):
                apply_repair(original, ProjectRepair(tasks=[invalid]))
        with self.assertRaisesRegex(ValueError, "ownership"):
            apply_repair(original, ProjectRepair(tasks=[updated, updated]))
        with self.assertRaisesRegex(ValueError, "no-op"):
            apply_repair(original, ProjectRepair(tasks=[]))

    def test_stale_anchor_feedback_includes_current_source_without_changing_it(self):
        before = project()
        with self.assertRaisesRegex(ValueError, "Current source region") as raised:
            apply_repair(
                before,
                ProjectRepair(
                    edits=[
                        dict(
                            path="app.py",
                            old_text="def obsolete():\n    pass",
                            new_text="fixed",
                        )
                    ]
                ),
            )
        self.assertIn("200 OK", str(raised.exception))
        self.assertEqual(before, project())

    def test_stale_decorator_anchor_reports_the_matching_function(self):
        before = project()
        unrelated = "\n".join(
            f'@router.post("/other-{i}")\ndef unrelated_{i}():\n    return {i}\n'
            for i in range(12)
        )
        current = (
            '@router.get("/target", response_model=Response)\n'
            "def target(\n    value: str,\n):\n    return value\n"
        )
        before.files[0].content = unrelated + current
        with self.assertRaises(ValueError) as raised:
            apply_repair(
                before,
                ProjectRepair(
                    edits=[
                        dict(
                            path="app.py",
                            old_text=(
                                '@router.get(\n    "/target", '
                                "response_model=Response\n)\n"
                                "def target(\n    value: str,\n):"
                            ),
                            new_text="replacement",
                        )
                    ]
                ),
            )
        self.assertIn(current.rstrip(), str(raised.exception))
        self.assertEqual(before.files[0].content, unrelated + current)

    def test_valid_change_preserves_unaffected_files_tasks_and_executable_metadata(
        self,
    ):
        original = project(500)
        result = apply_repair(
            original,
            ProjectRepair(
                edits=[
                    dict(
                        path="app.py",
                        old_text="500 OK",
                        new_text="200 OK",
                    )
                ],
                new_files=[
                    dict(
                        path="tests/test_regression.py",
                        content="assert status == 200\n",
                    )
                ],
            ),
        )
        self.assertIn("200 OK", result.files[0].content)
        self.assertIn("500 OK", original.files[0].content)
        self.assertEqual(result.tasks, original.tasks)
        self.assertEqual(result.files[1:4], original.files[1:4])
        self.assertEqual(result.files[0].executable, original.files[0].executable)

    def test_stale_ambiguous_noop_and_unknown_paths_fail_atomically(self):
        original = project()
        for path, old, new in [
            ("app.py", "missing", "fixed"),
            ("app.py", " ", "changed"),
            ("app.py", "200 OK", "200 OK"),
            ("test_hidden.py", "x", "fixed"),
            ("../verification/test_api.py", "x", "fixed"),
        ]:
            with self.subTest(path=path, old=old), self.assertRaises(ValueError):
                apply_repair(
                    original,
                    ProjectRepair(
                        edits=[
                            dict(
                                path=path,
                                old_text=old,
                                new_text=new,
                            )
                        ]
                    ),
                )
        with self.assertRaises(ValueError):
            apply_repair(original, ProjectRepair())
        with self.assertRaises(ValueError):
            apply_repair(original, ProjectRepair(new_files=[original.files[0]]))
        self.assertEqual(original.model_dump(), project().model_dump())
