"""Story exclusions apply to the whole requirement across each Data Flow review."""

import unittest

from core.v1.services.data_design.evidence import (
    FLOW_SCENARIO_SECTIONS,
    scope_flow_baseline,
    scope_flow_baselines,
)


class FlowStoryExclusionsTests(unittest.TestCase):
    def setUp(self):
        self.source = (
            "# Requirement Story Baseline\n"
            "## REQ-001 · Test mode\n"
            "### Acceptance scenarios\n"
            "### REQ-001-SC-01 · First\n- **Then:** Save locally.\n"
            "### REQ-001-SC-02 · Second\n- **Then:** Read locally.\n"
            "- **Exclusions:**\n- No live sends.\n- No exports.\n\n"
            "## REQ-002 · Jobs\n"
            "### REQ-002-SC-01 · Example\n- **Then:** Stop.\n"
            "- **Exclusions:**\n- No retries.\n\n"
            "## Open questions\n- Who owns the policy?\n"
        )

    def test_explicit_scenario_dependencies_are_verified_before_narrowing(self):
        for linked in ("REQ-001-SC-02", "REQ-002-SC-01", "REQ-002-SC-99"):
            text = self.source.replace("Save locally.", "Apply " + linked + ".")
            scoped = scope_flow_baseline(text, {"REQ-001-SC-01"})
            if linked.endswith("99"):
                self.assertEqual(scoped, text)
            else:
                self.assertIn("### " + linked, scoped)

    def test_follow_only_reachable_links_and_keep_shared_rules(self):
        source = self.source.replace("Save locally.", "Save REQ-001-SC-01 locally.")
        source = source.replace("Read locally.", "Check REQ-002-SC-01 first.")
        isolated = scope_flow_baseline(source, {"REQ-001-SC-01"})
        self.assertEqual(FLOW_SCENARIO_SECTIONS.findall(isolated), ["REQ-001-SC-01"])
        source = source.replace("Save REQ-001-SC-01 locally.", "Check REQ-001-SC-02.")
        linked = scope_flow_baseline(source, {"REQ-001-SC-01"})
        self.assertEqual(
            set(FLOW_SCENARIO_SECTIONS.findall(linked)),
            {
                "REQ-001-SC-01",
                "REQ-001-SC-02",
                "REQ-002-SC-01",
            },
        )
        ambiguous = source.replace("### REQ-002-SC-01", "### REQ-001-SC-01")
        self.assertEqual(scope_flow_baseline(ambiguous, {"REQ-001-SC-01"}), ambiguous)

    def test_global_review_preserves_every_exclusion_without_any_scenarios(self):
        scoped = FLOW_SCENARIO_SECTIONS.sub("", self.source)
        self.assertNotIn("-SC-", scoped)
        self.assertEqual(scoped.count("- **Exclusions:**"), 2)
        self.assertIn("- No live sends.\n- No exports.", scoped)
        self.assertIn("- No retries.", scoped)
        self.assertIn("Who owns the policy?", scoped)

    def test_partial_batches_and_owner_only_views_retain_their_own_exclusions(self):
        groups = [{"REQ-001-SC-01"}, {"REQ-001-SC-02"}, {"REQ-001"}]
        for keys, scoped in zip(
            groups, scope_flow_baselines(self.source, groups), strict=True
        ):
            self.assertEqual(scoped, scope_flow_baseline(self.source, keys))
            self.assertEqual(
                set(FLOW_SCENARIO_SECTIONS.findall(scoped)),
                {key for key in keys if "-SC-" in key},
            )
            self.assertEqual(scoped.count("- **Exclusions:**"), 1)
            self.assertIn("- No live sends.\n- No exports.", scoped)
            self.assertNotIn("- No retries.", scoped)
            self.assertIn("Who owns the policy?", scoped)
