"""Keep the independent comparison honest, including stopped and missing cases."""

import unittest

from scripts.score_lifecycle import Trial, compare


def trial(arm="aiae", **changes):
    return Trial.model_validate(
        dict(
            pair="todo-1",
            arm=arm,
            conditions=dict(
                evidence="todo",
                model="same",
                tools="same",
                suite="hidden",
                required=["own", "other"],
                time_limit_ms=500,
                cost_limit_micros=100,
            ),
            interventions=0,
            outcome="full",
            elapsed_ms=100,
            cost_micros=80,
            calls=1,
            input_tokens=50,
            output_tokens=3,
            checks={"own": "passed", "other": "passed"},
        )
        | changes
    )


class LifecycleScoreTests(unittest.TestCase):
    def test_different_evidence_or_incomplete_pairs_are_rejected(self):
        other = trial("single")
        other.conditions.evidence = "changed"
        for rows in ([], [trial()], [trial(), trial()], [trial(), other]):
            with self.assertRaises(ValueError):
                compare(rows)

    def test_missing_check_false_claim_blocked_and_interrupted_stay_visible(self):
        score = compare(
            [
                trial(checks={"own": "passed"}),
                trial("single", cost_micros=101),
                trial(pair="todo-2", outcome="blocked", checks={}),
                trial("single", pair="todo-2", outcome="interrupted", checks={}),
            ]
        )
        self.assertEqual(score["aiae"]["trials"], 2)
        self.assertEqual(score["aiae"]["autonomous_terminal"], 2)
        self.assertEqual(score["aiae"]["fully_verified"], 0)
        self.assertEqual(score["aiae"]["false_full_claims"], 1)
        self.assertEqual(score["single"]["autonomous_terminal"], 1)
        self.assertEqual(score["single"]["limit_violations"], 1)
        self.assertEqual(score["single"]["fully_verified"], 1)
        self.assertEqual(score["single"]["full_autonomous_within_limits"], 0)
