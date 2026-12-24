"""Verify source-first planning, semantic repair and reuse of fully reviewed drafts."""

import json
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.build_config import RUNTIME_PROFILES_DIR, BuildConfig
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIMessage, AISource
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    ReviewCoveragePatch,
)
from core.v1.services.delivery_stages.schemas import CaseFixture, SyntheticDataset
from core.v1.services.lifecycle.evidence_service import (
    ApprovedEvidence,
    PriorEvidence,
)
from core.v1.services.planning.drafting import (
    _expand_outcomes,
    _outcomes,
    _planning_sources,
    draft_implementation_plan,
)
from core.v1.services.planning.schemas import (
    PlanningObligations,
    TaskPlan,
    TaskPlanRevision,
    TestPrerequisite,
    TestPrerequisites,
)
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.planning_results import task_plan
from tests.prototype_fixture import application_output, prototype_plan
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ProviderUnavailableError


class PlanningDraftingTests(unittest.IsolatedAsyncioTestCase):
    def test_outcomes_restore_exact_evidence_once_and_reject_unknown_ids(self):
        original = task_plan()
        ledger = PlanningObligations(
            criteria=[
                source for task in original.tasks for source in task.source_criteria
            ]
        )
        outcomes = _outcomes(ledger)
        draft = original.model_copy(deep=True)
        draft.tasks[0].source_criteria = []
        draft.tasks[0].acceptance_criteria = ["OBL-001"]
        draft.tasks[1].acceptance_criteria = ["OBL-002"]
        _expand_outcomes(draft, outcomes)
        _expand_outcomes(draft, outcomes)
        self.assertEqual(draft, original)
        draft.tasks[0].acceptance_criteria.append("OBL-999")
        with self.assertRaises(ProviderUnavailableError):
            _expand_outcomes(draft, outcomes)

    def test_planning_keeps_the_screen_contract_and_falls_back_for_legacy_previews(
        self,
    ):
        plan = prototype_plan().model_dump(mode="json")
        bundle = {
            "inputs": [],
            "prompt_version": "v1",
            "plan": plan,
            "application": application_output().model_dump(mode="json"),
        }
        source = AISource(
            uuid4(),
            "preview.json",
            "html_prototype",
            "application/json",
            json.dumps(bundle),
        )
        legacy = replace(source, content='{"html":"only preview"}')
        scoped, fallback = _planning_sources((source, legacy))
        self.assertEqual(
            json.loads(scoped.content),
            {
                "inputs": [],
                "prompt_version": "v1",
                "plan": plan,
            },
        )
        self.assertIs(fallback, legacy)
        self.assertEqual(json.loads(source.content), bundle)

    @staticmethod
    def verdict(*ids):
        return ArtifactQualityReview(
            coverage=[
                dict(
                    evidence=f"{key} Confirmed consent",
                    candidate_location=key,
                    status="covered",
                    explanation="Required permission outcomes represented",
                )
                for key in ids
            ],
            decision_checks=[],
            findings=[],
        )

    def evidence(self, test_text="TC-001: Check permission before contact."):
        identifier, test_identifier = uuid4(), uuid4()
        return ApprovedEvidence(
            system_version_id=uuid4(),
            artifact_id=identifier,
            object_id=identifier,
            checksum_sha256="fixture",
            fingerprint="fixture",
            classification=ArtifactClassification.INTERNAL,
            prior=None,
            source=AISource(
                identifier,
                "requirements.md",
                "requirement_baseline",
                "text/markdown",
                "# REQ-001\nOnly contact leads with confirmed consent.",
            ),
            additional=(
                PriorEvidence(
                    artifact_id=test_identifier,
                    object_id=test_identifier,
                    checksum_sha256="test-fixture",
                    classification=ArtifactClassification.INTERNAL,
                    source=AISource(
                        test_identifier,
                        "tests.md",
                        "test_case_baseline",
                        "text/markdown",
                        test_text,
                    ),
                ),
            ),
            review_messages=(
                AIMessage(role="user", text="Preserve the original scope."),
            ),
        )

    async def test_missing_clock_control_patches_owner_once_then_reuses_audit(self):
        for mandatory in ("Yes", "No"):
            with self.subTest(mandatory=mandatory):
                await self._check_clock_repair(mandatory)

    async def _check_clock_repair(self, mandatory):
        evidence = self.evidence(
            "## TC-001 · Review\n- **Expected result:** Permission shown.\n"
            f"## TC-002 · Guard\n- **Mandatory:** {mandatory}\n- **Preconditions:**\n"
            "- An authorized authentication clock test fixture is configured.\n"
            "- **Steps:**\n1. Advance time.\n"
            "- **Expected result:** Reject missing permission.\n"
        )
        plan = task_plan()
        ledger = PlanningObligations(
            criteria=[c for task in plan.tasks for c in task.source_criteria]
        )
        ui = TestPrerequisite(
            test_id="TC-001",
            test_quote="Permission shown.",
            required_task_ids=["TASK-001"],
            reason="Displays permission.",
        )
        missing = TestPrerequisite(
            test_id="TC-002",
            test_quote="authentication clock test fixture",
            status="unmapped",
            required_task_ids=[],
            reason="Missing clock setup.",
        )
        mapped = TestPrerequisite(
            test_id="TC-002",
            test_quote="Reject missing permission.",
            required_task_ids=["TASK-002"],
            reason="Guard owns the isolated clock.",
        )
        guard = plan.tasks[1].model_copy(deep=True)
        guard.title = "Unrelated edit"
        guard.description += (
            " Test control TC-002: Inject the clock in isolated tests only."
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(item, "fixture")
            for item in (
                ledger,
                self.verdict("REQ-001"),
                plan,
                TestPrerequisites(cases=[ui, missing]),
                TaskPlanRevision(tasks=[guard], remove_task_ids=[]),
                TestPrerequisites(cases=[mapped]),
                self.verdict("OBL-001", "OBL-002", "TC-001", "TC-002"),
            )
        ]
        storage = MemoryArtifactStorage()
        result = await draft_implementation_plan(provider, evidence, storage=storage)
        calls = [c.args[0] for c in provider.generate.call_args_list]
        self.assertEqual([r.response_schema for r in calls].count(TaskPlan), 1)
        self.assertIn("TC-002", calls[2].messages[-1].text)
        self.assertIs(calls[4].response_schema, TaskPlanRevision)
        body = next(
            s.content for s in calls[4].sources if s.category == "test_case_baseline"
        )
        self.assertIn("authentication clock", body)
        self.assertNotIn("TC-001", body)
        audit = next(
            s.content for s in calls[5].sources if s.category == "test_case_baseline"
        )
        self.assertIn("TC-002", audit)
        self.assertNotIn("TC-001", audit)
        self.assertEqual(result.output.test_dependencies, [ui, mapped])
        self.assertEqual(result.output.plan.tasks[1].title, plan.tasks[1].title)
        self.assertFalse(result.output.plan.open_decisions)
        cached = AsyncMock()
        warm = await draft_implementation_plan(cached, evidence, storage=storage)
        cached.generate.assert_not_awaited()
        self.assertEqual(warm.output, result.output)

    async def test_pinned_brd_and_failed_fixture_check_reach_the_existing_reviews(self):
        evidence = self.evidence(
            "## TC-001\n- **Preconditions:**\n- The database is empty.\n"
            "- **Expected result:** Seeding succeeds.\n"
            "## TC-002\n- **Expected result:** A prohibited action is blocked."
        )
        brd = AISource(
            uuid4(),
            "requirements.txt",
            "business_requirements",
            "text/plain",
            "Original business requirements for repeatable seeding.",
        )
        dataset = SyntheticDataset(
            title="Approved fixture",
            tables=[],
            scenario_coverage=[
                CaseFixture(test_id="TC-001", rows=[], execution_input="Seed data."),
                CaseFixture(
                    test_id="TC-002",
                    rows=[],
                    disposition="no_data",
                    reason="Checks only the permission guard.",
                ),
            ],
            limitations=[],
        )
        identifier = uuid4()
        evidence = replace(
            evidence,
            additional=(
                *evidence.additional,
                PriorEvidence(
                    artifact_id=identifier,
                    object_id=identifier,
                    checksum_sha256="fixture-data",
                    classification=ArtifactClassification.INTERNAL,
                    source=AISource(
                        identifier,
                        "fixtures.json",
                        "synthetic_dataset",
                        "application/json",
                        dataset.model_dump_json(),
                    ),
                ),
            ),
        )
        plan = task_plan()
        ledger = PlanningObligations(
            criteria=[source for task in plan.tasks for source in task.source_criteria]
        )
        prerequisites = TestPrerequisites(
            cases=[
                TestPrerequisite(
                    test_id="TC-001",
                    test_quote="Seeding succeeds.",
                    required_task_ids=[task.task_id for task in plan.tasks],
                    reason="Open an isolated empty database before running the test.",
                ),
                TestPrerequisite(
                    test_id="TC-002",
                    test_quote="A prohibited action is blocked.",
                    required_task_ids=["TASK-002"],
                    reason="Exercises the backend guard independently.",
                ),
            ]
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(output, "fixture")
            for output in (
                ledger,
                self.verdict("REQ-001"),
                plan,
                prerequisites,
                self.verdict("OBL-001", "OBL-002", "TC-001", "TC-002"),
            )
        ]
        result = await draft_implementation_plan(
            provider, evidence, source_documents=(brd,)
        )
        requests = [call.args[0] for call in provider.generate.call_args_list]
        self.assertEqual(len(requests), 5)
        for index in (0, 1, 4):
            self.assertIn(brd, requests[index].sources)
        self.assertNotIn(brd, requests[2].sources)
        self.assertIn("planning_obligations", {s.category for s in requests[2].sources})
        for index in (2, 3, 4):
            checks = next(
                s
                for s in requests[index].sources
                if s.category == "planning_fixture_checks"
            )
            self.assertIn("TC-001 requires an empty isolated seed", checks.content)
        self.assertNotIn(brd.artifact_id, {i.artifact_id for i in result.output.inputs})

    @patch(
        "core.v1.services.planning.drafting.audit_test_dependencies",
        new_callable=AsyncMock,
    )
    async def test_source_ledger_survives_task_repair_and_is_cached_with_evidence(
        self, audit
    ):
        audit.return_value = TestPrerequisites(
            cases=[
                TestPrerequisite(
                    test_id="TC-001",
                    test_quote="Check permission before contact.",
                    required_task_ids=["TASK-002"],
                    reason="Fixture permission guard",
                )
            ]
        )
        evidence = self.evidence()
        architecture_id = uuid4()
        architecture = PriorEvidence(
            artifact_id=architecture_id,
            object_id=architecture_id,
            checksum_sha256="architecture-fixture",
            classification=ArtifactClassification.INTERNAL,
            source=AISource(
                architecture_id,
                "architecture.json",
                "architecture_design",
                "application/json",
                '{"build_profile_id": "react-fastapi", "deployment": "PostgreSQL"}',
            ),
        )
        evidence = replace(evidence, additional=(*evidence.additional, architecture))
        profiles = BuildConfig(
            _env_file=None,
            AIAE_BUILD_PROFILES_FILE=RUNTIME_PROFILES_DIR / "react-fastapi.json",
        )
        configure_build = patch(
            "core.v1.services.planning.drafting.BuildConfig", return_value=profiles
        )
        configure_build.start()
        self.addCleanup(configure_build.stop)
        plan = task_plan()
        ledger = PlanningObligations(
            criteria=[source for task in plan.tasks for source in task.source_criteria]
        )
        clear = self.verdict("OBL-001", "OBL-002", "TC-001")
        defect = clear.model_copy(deep=True)
        defect.coverage[0].status = "missing"
        defect.coverage[0].explanation = "Clarify the affected permission outcome."
        repaired = task_plan()
        repaired.tasks[
            0
        ].description = "Display the reviewed permission before contact."
        revision = TaskPlanRevision(tasks=[repaired.tasks[0]], remove_task_ids=[])
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(ledger, "o"),
            _agent_result(self.verdict("REQ-001"), "r"),
            _agent_result(plan, "p"),
            _agent_result(defect, "q"),
            _agent_result(revision, "s"),
            _agent_result(clear, "t"),
        ]
        storage = MemoryArtifactStorage()
        with patch(
            "core.v1.services.planning.drafting.perf_counter", side_effect=[10, 11.25]
        ):
            result = await draft_implementation_plan(
                provider, evidence, storage=storage
            )
        self.assertEqual(result.latency_ms, 1250)
        self.assertEqual(result.output.obligations, ledger.criteria)
        self.assertEqual(result.output.plan, repaired)
        requests = [call.args[0] for call in provider.generate.call_args_list]
        self.assertIs(requests[0].response_schema, PlanningObligations)
        self.assertEqual([r.response_schema for r in requests].count(TaskPlan), 1)
        self.assertIs(requests[4].response_schema, TaskPlanRevision)
        task_request = requests[2]
        self.assertEqual(task_request.sources[-1].category, "planning_obligations")
        self.assertEqual(
            json.loads(task_request.sources[-1].content),
            [
                {
                    "requirement_id": "REQ-001",
                    "source_quote": ledger.criteria[0].source_quote,
                    "outcomes": {
                        "OBL-001": ledger.criteria[0].acceptance_criteria[0],
                        "OBL-002": ledger.criteria[1].acceptance_criteria[0],
                    },
                }
            ],
        )
        self.assertNotIn("SQLite", requests[0].system_instruction)
        self.assertIn(
            "Architecture pins Build profile react-fastapi",
            task_request.system_instruction,
        )
        self.assertIn("SQLite", task_request.system_instruction)
        self.assertIn(
            "provides no PostgreSQL service or driver", task_request.system_instruction
        )
        self.assertIn(
            "Independent implementation planning review", requests[3].system_instruction
        )
        self.assertIn(
            "Clarify the affected permission outcome", requests[4].messages[-1].text
        )
        final_review_context = "\n".join(m.text for m in requests[5].messages)
        self.assertIn("SQLite", final_review_context)
        self.assertIn("provides no PostgreSQL service or driver", final_review_context)
        self.assertIn("Clarify the affected permission outcome", final_review_context)
        self.assertIn("Preserve the original scope.", final_review_context)
        self.assertEqual(requests[5].sources[-1].content, repaired.model_dump_json())
        self.assertEqual(len(result.output.inputs), 3)
        cached_provider = AsyncMock()
        cached = await draft_implementation_plan(
            cached_provider, evidence, storage=storage
        )
        cached_provider.generate.assert_not_called()
        self.assertEqual(cached.output, result.output)
        audit.side_effect = ProviderUnavailableError("provider_unavailable")
        with self.assertRaises(ProviderUnavailableError):
            await draft_implementation_plan(cached_provider, evidence, storage=storage)
        cached_provider.generate.assert_not_called()

    async def test_five_calls_keep_a_real_test_gap_visible_to_final_review(self):
        evidence = self.evidence()
        plan = task_plan()
        plan.tasks[0].readiness = "ready"
        ledger = PlanningObligations(
            criteria=[source for task in plan.tasks for source in task.source_criteria]
        )
        prerequisites = TestPrerequisites(
            cases=[
                TestPrerequisite(
                    test_id="TC-001",
                    test_quote="Check permission before contact.",
                    required_task_ids=["TASK-001"],
                    reason="This case verifies the UI outcome only.",
                )
            ]
        )
        clear = self.verdict("OBL-001", "OBL-002", "TC-001")
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(output, "fixture")
            for output in (ledger, self.verdict("REQ-001"), plan, prerequisites, clear)
        ]
        storage = MemoryArtifactStorage()
        result = await draft_implementation_plan(provider, evidence, storage=storage)
        requests = [call.args[0] for call in provider.generate.call_args_list]
        self.assertEqual(
            [r.response_schema for r in requests],
            [
                PlanningObligations,
                ArtifactQualityReview,
                TaskPlan,
                TestPrerequisites,
                ArtifactQualityReview,
            ],
        )
        self.assertEqual(requests[0].sources, (evidence.source,))
        self.assertNotIn(
            "test_case_baseline", [s.category for s in requests[1].sources]
        )
        self.assertIn("test_case_baseline", [s.category for s in requests[-1].sources])
        self.assertNotIn("Preserve the original scope.", requests[0].messages[-1].text)
        for request in (requests[2], requests[-1]):
            self.assertTrue(
                any("Preserve the original scope." in m.text for m in request.messages)
            )
        audit = next(
            s
            for s in requests[-1].sources
            if s.category == "planning_test_prerequisites"
        )
        self.assertIn("This case verifies the UI outcome only.", audit.content)
        reviewed = TaskPlan.model_validate_json(requests[-1].sources[-1].content)
        reviewer_instructions = " ".join(
            [requests[-1].system_instruction, *(m.text for m in requests[-1].messages)]
        )
        self.assertNotIn("Return an empty `test_ids` list", reviewer_instructions)
        dependent, blocked = reviewed.tasks
        self.assertEqual(dependent.test_ids, ["TC-001"])
        self.assertEqual(dependent.readiness, "proposed")
        self.assertEqual(blocked.test_ids, [])
        self.assertEqual(blocked.readiness, "blocked")
        self.assertIn("No approved acceptance test", blocked.open_decisions[0])
        self.assertEqual(blocked.blockers, blocked.open_decisions)
        self.assertEqual(result.output.plan, reviewed)

        cached_provider = AsyncMock()
        cached = await draft_implementation_plan(
            cached_provider, evidence, storage=storage
        )
        cached_provider.generate.assert_not_called()
        self.assertEqual(cached.output, result.output)

        # Replacing intermediate evidence cannot silently reuse final review approval.
        audit_key = next(
            key for key, raw in storage.values.items() if "cases" in json.loads(raw)
        )
        del storage.values[audit_key]
        prerequisites.cases[0].reason = "Recreated audit still verifies the UI only."
        recovered_provider = AsyncMock()
        recovered_provider.generate.side_effect = [
            _agent_result(prerequisites, "audit"),
            _agent_result(clear, "review"),
        ]
        recovered = await draft_implementation_plan(
            recovered_provider, evidence, storage=storage
        )
        self.assertEqual(
            [
                call.args[0].response_schema
                for call in recovered_provider.generate.call_args_list
            ],
            [TestPrerequisites, ArtifactQualityReview],
        )
        self.assertEqual(recovered.output.test_dependencies, prerequisites.cases)

    async def test_link_errors_share_one_patch_and_resume_after_interrupted_audit(self):
        evidence = self.evidence()
        good = task_plan()
        ledger = PlanningObligations(
            criteria=[c for t in good.tasks for c in t.source_criteria]
        )
        broken = good.model_copy(deep=True)
        broken.tasks[0].source_criteria[0].source_quote = "invented"
        broken.tasks[0].depends_on = ["TASK-999"]
        broken.coverage[0].task_ids = ["TASK-002"]
        revision = TaskPlanRevision(
            tasks=[good.tasks[0]], remove_task_ids=[], coverage=good.coverage
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(ledger, "ledger"),
            _agent_result(self.verdict("REQ-001"), "review"),
            _agent_result(broken, "plan"),
            _agent_result(revision, "patch"),
            ProviderUnavailableError("provider_unavailable"),
        ]
        storage = MemoryArtifactStorage()
        with (
            patch.object(gemini_config, "GEMINI_THINKING_LEVEL", "medium"),
            patch.object(gemini_config, "GEMINI_REVIEW_THINKING_LEVEL", "high"),
        ):
            with self.assertRaises(ProviderUnavailableError):
                await draft_implementation_plan(provider, evidence, storage=storage)
            requests = [call.args[0] for call in provider.generate.call_args_list]
            self.assertEqual(requests[1].thinking_level, "medium")
            self.assertIs(requests[3].response_schema, TaskPlanRevision)
            self.assertEqual(
                [s.category for s in requests[3].sources],
                ["requirement_baseline", "planning_obligations"],
            )
            findings = requests[3].messages[-1].text
            for issue in (
                "unknown task",
                "coverage must match",
                "Missing source-first",
                "invented",
            ):
                self.assertIn(issue, findings)
            resumed = AsyncMock()
            audit = TestPrerequisites(
                cases=[
                    TestPrerequisite(
                        test_id="TC-001",
                        test_quote="Check permission before contact.",
                        required_task_ids=["TASK-001"],
                        reason="Only the UI exposes this permission.",
                    )
                ]
            )
            resumed.generate.side_effect = [
                _agent_result(audit, "audit"),
                _agent_result(self.verdict("OBL-001", "OBL-002", "TC-001"), "review"),
            ]
            result = await draft_implementation_plan(resumed, evidence, storage=storage)
        audit_request, final = [
            call.args[0] for call in resumed.generate.call_args_list
        ]
        self.assertIs(audit_request.response_schema, TestPrerequisites)
        self.assertIs(final.response_schema, ArtifactQualityReview)
        self.assertEqual(final.thinking_level, "high")
        self.assertEqual(result.output.plan.tasks[0].depends_on, ["TASK-002"])
        self.assertNotIn("planning_obligations", {s.category for s in final.sources})
        checklist = final.messages[-1].text
        self.assertIn("tasks[1].source_criteria[0].acceptance_criteria[0]", checklist)
        self.assertIn("test-prerequisites.json[0]", checklist)
        self.assertNotIn(audit.cases[0].reason, checklist)
        self.assertNotIn(ledger.criteria[0].source_quote, checklist)

    async def test_repeated_bad_patch_stops_without_full_regeneration(self):
        plan = task_plan()
        ledger = PlanningObligations(
            criteria=[c for t in plan.tasks for c in t.source_criteria]
        )
        plan.tasks[0].depends_on = ["TASK-999"]
        empty = TaskPlanRevision(tasks=[], remove_task_ids=[])
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(item, "fixture")
            for item in (ledger, self.verdict("REQ-001"), plan, empty, empty)
        ]
        with self.assertRaises(ProviderUnavailableError):
            await draft_implementation_plan(provider, self.evidence())
        self.assertEqual(
            [c.args[0].response_schema for c in provider.generate.call_args_list],
            [
                PlanningObligations,
                ArtifactQualityReview,
                TaskPlan,
                TaskPlanRevision,
                TaskPlanRevision,
            ],
        )

    async def test_later_executable_case_triggers_task_patch_before_plan_review(self):
        evidence = self.evidence()
        split = task_plan()
        ui, guard = split.tasks
        ledger = PlanningObligations(
            criteria=[*ui.source_criteria, *guard.source_criteria]
        )
        combined = split.model_copy(deep=True)
        combined.tasks = [
            ui.model_copy(
                update={
                    "title": "Review and enforce contact permission",
                    "description": f"{ui.description} {guard.description}",
                    "acceptance_criteria": [
                        *ui.acceptance_criteria,
                        *guard.acceptance_criteria,
                    ],
                    "source_criteria": ledger.criteria,
                    "depends_on": [],
                }
            )
        ]
        combined.coverage[0].task_ids = [ui.task_id]
        case = TestPrerequisite(
            test_id="TC-001",
            test_quote="Check permission before contact.",
            required_task_ids=[guard.task_id, ui.task_id],
            reason="The same case checks both capabilities.",
        )
        combined_case = case.model_copy(update={"required_task_ids": [ui.task_id]})
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(item, "fixture")
            for item in (
                ledger,
                self.verdict("REQ-001"),
                split,
                TestPrerequisites(cases=[case]),
                TaskPlanRevision(
                    tasks=combined.tasks,
                    remove_task_ids=[guard.task_id],
                    coverage=combined.coverage,
                ),
                TestPrerequisites(cases=[combined_case]),
                self.verdict("OBL-001", "OBL-002", "TC-001"),
            )
        ]

        result = await draft_implementation_plan(provider, evidence)

        requests = [call.args[0] for call in provider.generate.call_args_list]
        self.assertEqual(
            [request.response_schema for request in requests],
            [
                PlanningObligations,
                ArtifactQualityReview,
                TaskPlan,
                TestPrerequisites,
                TaskPlanRevision,
                TestPrerequisites,
                ArtifactQualityReview,
            ],
        )
        self.assertIn("TASK-002", requests[4].messages[-1].text)
        self.assertIn("TC-001", requests[4].messages[-1].text)
        (task,) = result.output.plan.tasks
        self.assertEqual(task.test_ids, ["TC-001"])
        self.assertEqual(task.source_criteria, ledger.criteria)
        self.assertEqual(task.blockers, [])
        self.assertEqual(result.output.test_dependencies, [combined_case])

    async def test_review_omissions_retry_only_the_reviewer_and_wrong_mapping_reaudits(
        self,
    ):
        evidence = self.evidence("TC-001: Send a marketing notice after contact.")
        plan = task_plan()
        ledger = PlanningObligations(
            criteria=[source for task in plan.tasks for source in task.source_criteria]
        )
        mapped = TestPrerequisites(
            cases=[
                dict(
                    test_id="TC-001",
                    test_quote="Send a marketing notice after contact.",
                    required_task_ids=["TASK-002"],
                    reason="Incorrectly attributes the acceptance check to the guard.",
                )
            ]
        )
        unmapped = mapped.model_copy(deep=True)
        unmapped.cases[0].status = "unmapped"
        unmapped.cases[0].required_task_ids = []
        unmapped.cases[
            0
        ].reason = "No approved requirement authorizes marketing notices."
        clear = self.verdict("OBL-001", "OBL-002", "TC-001")
        defect = clear.model_copy(deep=True)
        defect.coverage[-1].status = "conflict"
        defect.coverage[-1].explanation = "TC-001 requires a capability outside scope."
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(output, "fixture")
            for output in (
                ledger,
                self.verdict("REQ-001"),
                plan,
                mapped,
                self.verdict("OBL-001"),
                ReviewCoveragePatch(
                    corrections=[], missing_coverage=defect.coverage[1:]
                ),
                unmapped,
                clear,
            )
        ]
        storage = MemoryArtifactStorage()
        result = await draft_implementation_plan(provider, evidence, storage=storage)
        requests = [call.args[0] for call in provider.generate.call_args_list]
        self.assertEqual(
            [r.response_schema for r in requests],
            [
                PlanningObligations,
                ArtifactQualityReview,
                TaskPlan,
                TestPrerequisites,
                ArtifactQualityReview,
                ReviewCoveragePatch,
                TestPrerequisites,
                ArtifactQualityReview,
            ],
        )
        self.assertIn("OBL-002", requests[5].messages[-1].text)
        self.assertIn("outside scope", requests[6].messages[-1].text)
        self.assertEqual(result.output.test_dependencies, unmapped.cases)
        self.assertTrue(all(not task.test_ids for task in result.output.plan.tasks))
        self.assertIn("TC-001", result.output.plan.open_decisions[0])
        cached = AsyncMock()
        self.assertEqual(
            (await draft_implementation_plan(cached, evidence, storage=storage)).output,
            result.output,
        )
        cached.generate.assert_not_called()

        # If mapping generation is interrupted, resume from the rejected evidence.
        expected = result.output.model_copy(deep=True)
        interrupted = AsyncMock()
        interrupted.generate.side_effect = [
            *(
                _agent_result(output, "fixture")
                for output in (
                    ledger,
                    self.verdict("REQ-001"),
                    task_plan(),
                    mapped,
                    defect,
                )
            ),
            ProviderUnavailableError("provider_unavailable"),
        ]
        storage = MemoryArtifactStorage()
        with self.assertRaises(ProviderUnavailableError):
            await draft_implementation_plan(interrupted, evidence, storage=storage)
        resumed = AsyncMock()
        resumed.generate.side_effect = [
            _agent_result(unmapped, "audit"),
            _agent_result(clear, "review"),
        ]
        restored = await draft_implementation_plan(resumed, evidence, storage=storage)
        self.assertEqual(restored.output, expected)
        self.assertEqual(
            [call.args[0].response_schema for call in resumed.generate.call_args_list],
            [TestPrerequisites, ArtifactQualityReview],
        )
