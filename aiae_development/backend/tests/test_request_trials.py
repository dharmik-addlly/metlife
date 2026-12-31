"""Test the offline trial checker with incomplete, miscounted and unpaired runs."""

import unittest

from scripts.check_request_trials import native, paired, timings, usage, verified


class TrialChecks(unittest.TestCase):
    def test_unknown_cache_and_usage_cannot_turn_into_zero_usage(self):
        call = dict(
            generation_http_attempts=1,
            input_tokens=78,
            output_tokens=None,
            cached_input_tokens=None,
            usage_complete=False,
            provider_total_tokens=None,
        )
        row = dict(http_sends=1, calls=[call])
        report = usage((row,))
        self.assertIsNone(report["cached"])
        self.assertIsNone(report["uncached"])
        self.assertIsNone(report["tokens"])
        self.assertIsNone(report["output_reported"])
        self.assertEqual(report["input_split_unknown"], 78)
        self.assertEqual(report["missing_usage"], 1)
        self.assertEqual(usage((dict(http_sends=0, calls=[]),))["tokens"], 0)
        with self.assertRaises(ValueError):
            usage((dict(row, http_sends=2),))

    def test_missing_execution_or_incorrect_verdict_cannot_count_as_verified(self):
        row = dict(
            fixture="exception",
            passed=True,
            enabled=True,
            reason="deny",
            calls=[],
            http_sends=0,
        )
        self.assertFalse(verified(row))
        self.assertTrue(verified(dict(row, fixture="scan", reason="local")))
        sent = dict(
            row,
            calls=[dict(status="completed", output_validation="accepted")],
            http_sends=1,
        )
        self.assertTrue(verified(sent))
        self.assertFalse(verified(dict(sent, reason="allow")))
        self.assertFalse(verified(dict(sent, fixture="scan", reason="local")))

    def test_slow_tail_and_missing_pairs(self):
        rows = [
            dict(pair=n, enabled=on, wall_ms=ms)
            for n, durations in enumerate(((6, 5), (7, 4), (8, 10)))
            for on, ms in zip((False, True), durations, strict=True)
        ]
        groups = paired(rows, "enabled", (False, True))
        self.assertFalse(timings(groups)["latency_improved"])
        for invalid in [rows[:-1], rows[2:], rows + [rows[0]]]:
            with self.assertRaises(ValueError):
                paired(invalid, "enabled", (False, True))

    def test_native_replay_cannot_drop_a_required_case(self):
        rows = [
            dict(
                pair=n,
                policy=policy,
                source_sha256="current",
                suite_sha256="frozen",
                native_final_runs=1,
                regenerated_edits=0,
                interruptions=1,
                verified_test_ids=["TC-001"],
            )
            for n in range(3)
            for policy in ("observe", "targeted_v1")
        ]
        with self.assertRaisesRegex(ValueError, "regression is incomplete"):
            native([dict(image_id="pinned", runs=rows)])
