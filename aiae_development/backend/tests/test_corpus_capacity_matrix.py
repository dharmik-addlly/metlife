"""Check the offline capacity release gate against the recorded synthetic trial."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.run_corpus_capacity_matrix import report, series


class CorpusCapacityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        repo = Path(__file__).resolve().parents[3]
        sample = json.loads((repo / "docs/aiae/corpus-request-trial.json").read_bytes())
        cls.rows = sample["runs"]
        cls.final = sample["unclassified_passage_check"]["runs"]

    def check_gate(self, rows, final, expected):
        gate = report(rows, 3, final)["assessment"]
        self.assertEqual(
            gate["local_controlled_capacity"], expected, gate["failed_runs"]
        )
        self.assertEqual(bool(gate["failed_runs"]), expected == "failed")

    def test_matrix_does_not_credit_artifacts_from_a_previous_invocation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for variant in ("45k", "90k", "section"):
                old = root / f"searchable-100-{variant}-0.json"
                old.write_text('[{"source": "stale"}]')

            def run(args, **kwargs):
                Path(args[-1]).write_text('[{"source": "fresh"}]')

            with patch("scripts.run_corpus_capacity_matrix.subprocess.run", run):
                rows = series(("searchable", 100, root, 1))
            self.assertEqual([r["source"] for r in rows], ["fresh"] * 3)

    def test_invalid_timing_or_unverified_evidence_cannot_earn_throughput(self):
        for changes in ({"seconds": 0}, {"missing_assertions": 1}):
            with self.subTest(changes=changes):
                row = self.rows[0]
                results = report([dict(row, **changes), *self.rows[1:]], 3, self.final)
                self.assertEqual(
                    results["assessment"]["local_controlled_capacity"], "failed"
                )
                summary = next(
                    s
                    for s in results["measurements"]
                    if s["strategy"] == row["variant"]
                    and all(s[k] == row[k] for k in ("format", "pages_each", "trial"))
                )
                self.assertFalse(summary["all_verified"])
                self.assertIsNone(summary["verified_pages_per_second"])

    def test_complete_recorded_sample_passes(self):
        self.check_gate(self.rows, self.final, "passed")

    def test_each_required_edit_and_recovery_record_must_exist(self):
        for i, row in enumerate(self.rows):
            if row["trial"] not in {"cold", "warm"}:
                with self.subTest(trial=row["trial"], pages=row["pages_each"]):
                    self.check_gate(
                        self.rows[:i] + self.rows[i + 1 :], self.final, "failed"
                    )

    def test_missing_or_duplicated_safeguard_cannot_pass(self):
        self.check_gate(self.rows, [], "failed")
        for i in range(len(self.final)):
            with self.subTest(trial=self.final[i]["trial"]):
                self.check_gate(
                    self.rows, self.final[:i] + self.final[i + 1 :], "failed"
                )
                self.check_gate(self.rows, self.final + [self.final[i]], "failed")

    def test_duplicate_repetition_cannot_replace_an_independent_sample(self):
        first = self.rows[0]
        rewritten = [
            dict(row, repetition=1)
            if row.get("repetition") == 2
            and all(
                row[k] == first[k] for k in ("trial", "format", "variant", "pages_each")
            )
            else row
            for row in self.rows
        ]
        result = report(rewritten, 3, self.final)
        self.assertEqual(result["assessment"]["local_controlled_capacity"], "failed")
        self.assertFalse(
            any(
                pair["format"] == first["format"]
                and pair["pages_each"] == first["pages_each"]
                and pair["trial"] == first["trial"]
                and first["variant"] in (pair["baseline"], pair["candidate"])
                for pair in result["comparisons"]
            )
        )

    def test_safeguard_requires_the_configured_corpus_and_verified_section_receipts(
        self,
    ):
        for changes in (
            {"documents": 99},
            {"indexed_pages": 10000},
            {"variant": "45k"},
            {"max_concurrent_requests": 5},
            {"quote_positions_checked": 0},
            {"remote_model_sends": 1},
        ):
            with self.subTest(changes=changes):
                self.check_gate(
                    self.rows,
                    [dict(self.final[0], **changes), *self.final[1:]],
                    "failed",
                )

    def test_changed_inputs_and_resumed_work_reconcile_against_verified_groups(self):
        for trial, changes in (
            ("interrupt", {"verified_groups_before_interruption": 0}),
            ("recovered", {"reused_groups": 3, "generation_requests": {"map": 497}}),
            ("shared", {"changed_dependency_bindings": 1}),
            ("local", {"reused_groups": 0}),
        ):
            with self.subTest(trial=trial):
                rows = [
                    dict(r, **changes) if r["trial"] == trial else r for r in self.rows
                ]
                self.check_gate(rows, self.final, "failed")
