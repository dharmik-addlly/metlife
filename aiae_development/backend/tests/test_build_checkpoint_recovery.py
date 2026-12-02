"""Recover only an explicitly matched source checkpoint after executor upgrades.

Old successful phases never authorize completion; current execution policy must
run again, while edited source and historical diagnostics remain available.
"""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from core.v1.services.build.checkpoint import (
    BuildCheckpoint,
    recover_checkpoint,
    save_snapshot,
    save_source_reference,
    source_reference_path,
)
from tests.test_build import project, verification


class BuildCheckpointRecoveryTests(unittest.TestCase):
    def test_upgrade_preserves_source_but_requires_fresh_coding_and_checks(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            old = BuildCheckpoint(
                workspace_key="a" * 32, phase="assessment", project=project()
            )
            save_snapshot(root / "old.json", old)
            recovered = recover_checkpoint(root / "current.json", root / "old.json")
            self.assertEqual(recovered.project, old.project)
            self.assertEqual(recovered.phase, "coding")
            self.assertIn("rerun current developer", recovered.feedback)
            self.assertEqual(
                BuildCheckpoint.model_validate_json(
                    (root / "old.json").read_text()
                ).phase,
                "assessment",
            )
            self.assertIsNone(recover_checkpoint(root / "missing.json", None))

    def test_changed_prompt_reuses_only_the_same_scope_and_keeps_current_qa(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            old_path = root / "resume" / ("a" * 64 + ".json")
            current = old_path.with_name("b" * 64 + ".json")
            old = BuildCheckpoint(
                workspace_key="a" * 32, phase="assessment", project=project()
            )
            save_snapshot(old_path, old)
            reference = source_reference_path(
                root, {"approved_input": "first", "task": "TASK-001"}
            )
            save_source_reference(reference, old_path)
            recovered = recover_checkpoint(current, None, reference)
            self.assertEqual(recovered.project, old.project)
            self.assertEqual(recovered.phase, "coding")
            self.assertIsNone(recovered.verification)
            for identity in (
                {"approved_input": "changed", "task": "TASK-001"},
                {"approved_input": "first", "task": "TASK-002"},
            ):
                self.assertIsNone(
                    recover_checkpoint(
                        current, None, source_reference_path(root, identity)
                    )
                )
            reference.write_text(
                '{"checkpoint_name":"../outside.json","scope_digest":"'
                + reference.stem
                + '"}'
            )
            self.assertIsNone(recover_checkpoint(current, None, reference))

    def test_exact_current_checkpoint_takes_priority(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            current = BuildCheckpoint(
                workspace_key="b" * 32, phase="checks", project=project()
            )
            save_snapshot(root / "current.json", current)
            self.assertEqual(
                recover_checkpoint(root / "current.json", root / "old.json"), current
            )

    def test_scoped_source_is_used_only_when_both_checkpoint_paths_are_missing(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            saved = root / "resume" / ("a" * 64 + ".json")
            current = saved.with_name("b" * 64 + ".json")
            previous_executor = saved.with_name("c" * 64 + ".json")
            scoped = BuildCheckpoint(
                workspace_key="a" * 32,
                phase="assessment",
                project=project(),
                verification=verification(),
            )
            save_snapshot(saved, scoped)
            reference = source_reference_path(root, {"task": "TASK-001"})
            save_source_reference(reference, saved)

            recovered = recover_checkpoint(current, previous_executor, reference)
            self.assertIsNotNone(recovered)
            self.assertEqual(recovered.workspace_key, scoped.workspace_key)
            self.assertEqual(recovered.phase, "coding")
            self.assertIsNone(recovered.verification)

            previous = scoped.model_copy(
                update={"workspace_key": "c" * 32, "phase": "checks"}
            )
            save_snapshot(previous_executor, previous)
            recovered = recover_checkpoint(current, previous_executor, reference)
            self.assertIsNotNone(recovered)
            self.assertEqual(recovered.workspace_key, previous.workspace_key)
            self.assertEqual(recovered.verification, previous.verification)
