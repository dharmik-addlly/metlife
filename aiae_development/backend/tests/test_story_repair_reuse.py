"""Protect cache identities and owner boundaries across repeated story repairs."""

import json
from dataclasses import replace
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIMessage, AISource
from core.v1.services.agents.runtime.quality_review_models import IndexedReview
from core.v1.services.requirements import generation_service as generation
from core.v1.services.requirements.story_generation import (
    ScenarioRecheck,
    StoryCounterexamples,
    StoryDetailPatch,
    detail_patch_targets,
)
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result, requirements_result
from tests.test_story_detail_patch import FIRST, SECOND, review


class StoryRepairReuseTests(IsolatedAsyncioTestCase):
    def test_bound_row_repair_does_not_invalidate_other_field_edits(self):
        baseline = requirements_result(uuid4()).output
        other = baseline.requirements[0].model_copy(deep=True)
        other.requirement_id = "REQ-002"
        for scenario in other.acceptance_scenarios:
            scenario.scenario_id = scenario.scenario_id.replace("REQ-001", "REQ-002")
        baseline.requirements.append(other)
        for path, expected in (
            (SECOND.removesuffix("/detail"), {FIRST: "REQ-001"}),
            ("/requirements/1/acceptance_scenarios/2", {FIRST: "REQ-001"}),
            ("/requirements/1/acceptance_scenarios/222", {}),
            ("/requirements/0/implementation_details/0", {}),
        ):
            with self.subTest(path=path):
                findings = {
                    "REQ-001": review("REQ-001", FIRST, "Correct this rule."),
                    "REQ-002": review("REQ-002", path, "Correct the whole row."),
                }
                self.assertEqual(detail_patch_targets(baseline, findings), expected)

    async def test_worksheet_cache_tracks_only_visible_changes_after_two_repairs(self):
        for case_changed in (False, True):
            with self.subTest(case_changed=case_changed):
                await self._check_worksheet_cache(case_changed)

    async def _check_worksheet_cache(self, case_changed):
        uid, answer = uuid4(), str(uuid4())
        rules = [f"Rule {i}." for i in range(64)]
        rules.append("T09: Action: Withdraw · Expected: Stop.")
        text = (
            "# Context Package\n\n## Rules\n\n"
            + "".join(f"- **Supported:** {row} [source 1]\n" for row in rules)
            + "- **Supported:** Daily. [source 2]\n"
            + f"\n## Source register\n\n- Source: [source 1] [brief | {uid}]\n"
            + f"- Formal answer: [source 2] [Conversation answer | {answer}]"
        )
        note = AIMessage("user", "Keep contact restricted.")
        evidence = SimpleNamespace(
            source=AISource(uid, "ctx", "context_package", "text/markdown", text),
            system_version_id=uuid4(),
            artifact_id=uid,
            fingerprint="approved",
            additional=(),
            prior=None,
            review_messages=(note,),
            generation_messages=(
                AIMessage(
                    "user", "Daily.", decision_records=((answer, "When?", "Daily."),)
                ),
                note,
            ),
        )
        initial = requirements_result(uid)
        first = initial.output.requirements[0]
        for n in (2, 3):
            row = first.model_copy(deep=True)
            row.requirement_id = f"REQ-{n:03}"
            row.title += f" {n}"
            for s in row.acceptance_scenarios:
                s.scenario_id = s.scenario_id.replace("REQ-001", row.requirement_id)
            initial.output.requirements.append(row)
        first.acceptance_scenarios[0].given = "T09 begins."
        target = (
            "/requirements/0/acceptance_scenarios/0/then" if case_changed else FIRST
        )
        initial = replace(
            initial, rule_owners=tuple((i, "REQ-001") for i in range(5, 28))
        )
        provider = AsyncMock()
        worksheets = []
        domains = []
        challenges = []

        async def infer(request):
            if request.response_schema is ScenarioRecheck:
                challenges.append(request)
                return _agent_result(
                    ScenarioRecheck(gaps=[], checked_rows=[target.rpartition("/")[0]]),
                    "recheck",
                )
            if request.response_schema is StoryCounterexamples:
                challenges.append(request)
                return _agent_result(StoryCounterexamples(gaps=[]), "probe")
            if request.response_schema is StoryDetailPatch:
                return _agent_result(
                    StoryDetailPatch(
                        edits=[
                            dict(
                                requirement_id="REQ-001",
                                location=target,
                                text=f"New decision {len(domains)}.",
                            )
                        ]
                    ),
                    "patch",
                )
            self.assertIs(request.response_schema, IndexedReview)
            self.assertIn(note, request.messages)
            msg = request.messages[-1].text
            ids = json.loads(msg[msg.index("[") : msg.rindex("]") + 1])
            gaps = []
            worksheet = "CHECK_65" in ids
            if worksheet:
                worksheets.append(request)
            if "CHECK_1" in ids:
                domains.append(request)
                if len(domains) <= 2:
                    gaps.append(
                        dict(
                            item_key="REQ-001",
                            location=target,
                            status="missing",
                            issue=f"Gap {len(domains)}.",
                            evidence="CHECK_1",
                            correction="Fix the rule.",
                            confidence="high",
                            severity="material",
                        )
                    )
                    ids.remove("CHECK_1")
            matches = [
                dict(
                    evidence=k,
                    ref="T0.0"
                    if worksheet
                    else (
                        f"/requirements/{int(k[4:]) - 1}/description"
                        if k.startswith("REQ-")
                        else FIRST
                    ),
                )
                for k in ids
            ]
            return _agent_result(
                IndexedReview(gaps=gaps, matches=matches, decision_checks=[]), "review"
            )

        provider.generate.side_effect = infer
        with (
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 8),
            patch.object(generation, "generate_stories", return_value=initial),
        ):
            _, result, _, _ = await generation.RequirementsGenerationService._compose(
                uuid4(),
                uuid4(),
                provider,
                MemoryArtifactStorage(),
                uuid4(),
                evidence,
                generation.REQUIREMENTS_SPEC,
            )
        repaired = result.output.requirements[0]
        self.assertEqual(
            repaired.acceptance_scenarios[0].then
            if case_changed
            else repaired.implementation_details[0].detail,
            "New decision 2.",
        )
        retry = ScenarioRecheck if case_changed else StoryCounterexamples
        self.assertEqual(
            [request.response_schema for request in challenges],
            [StoryCounterexamples, retry, retry],
        )
        self.assertEqual(len(domains), 3)
        self.assertIn("Gap 2.", str(domains[-1].messages))
        self.assertNotIn("Gap 1.", str(domains[-1].messages))
        self.assertEqual(len(worksheets), 3 if case_changed else 1)
