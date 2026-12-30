"""Ensure an outline retry keeps the behavior in the already-packed baseline."""

import json
import unittest
from dataclasses import replace
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.data_design.flow_outline_sources import compact_outline_sources
from core.v1.services.requirements.baseline_contract import compact_scenario_rows


class OutlineSourcesTests(unittest.TestCase):
    def test_recovery_preserves_every_rationale_route_and_exclusion(self):
        rows = [
            "# Requirement Story Baseline",
            "",
            "## REQ-001 · Release",
            "",
            "### Acceptance scenarios",
            "",
        ]
        for number in range(1, 20):
            rows.extend(
                [
                    f"### REQ-001-SC-{number:02d} · Positive · Release item {number}",
                    "",
                    "- **Coverage status:** specified",
                    "- **Coverage rationale:** "
                    f"Only an assigned owner may release item {number}.",
                    "- **Given:** One pending request.",
                    "- **When:** The owner releases it.",
                    "- **Then:** Persist one audit record.",
                ]
            )
        rows.extend(["- **Exclusions:**", "- Exclude batches.", ""])
        source = AISource(
            uuid4(),
            "baseline.md",
            "requirement_baseline",
            "text/markdown",
            "\n".join(rows),
        )
        first = compact_scenario_rows(source, keep_headings=True)
        mapping = replace(
            source, category="data_mapping_feasibility", content="unrecognized"
        )
        compact, retained = compact_outline_sources((first, mapping))
        self.assertIs(retained, mapping)
        self.assertEqual(replace(compact, content=first.content), first)
        self.assertLess(len(compact.content), len(first.content))
        self.assertIn(
            "All scenario rows have Coverage status specified.", compact.content
        )
        lines = compact.content.splitlines()
        for number in range(1, 20):
            i = lines.index(
                f"### REQ-001-SC-{number:02d} · Positive · Release item {number}"
            )
            self.assertEqual(
                json.loads(lines[i + 1]),
                [
                    f"Only an assigned owner may release item {number}.",
                    "One pending request.",
                    "The owner releases it.",
                    "Persist one audit record.",
                ],
            )
        self.assertIn("- **Exclusions:**\n- Exclude batches.", compact.content)
        mixed = replace(
            first,
            content=first.content.replace('"specified"', '"decision_required"', 1),
        )
        self.assertIs(compact_outline_sources((mixed,))[0], mixed)
