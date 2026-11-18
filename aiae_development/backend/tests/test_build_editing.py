"""Ensure AI-authored repairs cannot overwrite stale or protected source."""

import unittest

from core.v1.services.build.editing import ProjectRepair, apply_repair
from tests.test_build import project


class AnchoredRepairTests(unittest.TestCase):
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
