"""Exercise Build recovery without rewriting an approved plan or suppressing tests."""

import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch

from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.build.preflight import include_preflight_usage, prepare_build
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import BuildBundle
from core.v1.services.build.structured_generation import BuildProvider
from core.v1.services.build.validation import open_build_decisions, source_contract
from core.v1.services.delivery_stages.fixture_repair import SyntheticDatasetRevision
from core.v1.services.delivery_stages.schemas import SyntheticDataset
from core.v1.services.planning.schemas import (
    PlanningBundle,
    TestPrerequisite,
    TestPrerequisites,
)
from core.v1.services.planning.test_dependencies import repair_test_placement
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.delivery_stage_results import dataset, er_model
from utils.v1.errors import ConflictError, ProviderUnavailableError

SETUP = (
    "An authorized calendar and timezone test fixture is configured "
    "to offset local dates from UTC."
)


def example(quote=SETUP, mandatory="No", setup=SETUP):
    evidence = build_evidence(
        requirements={"REQ-001": "Validate due dates against the user's local date."},
        cases={
            "TC-001": "REQ-001: Create a task.",
            "TC-027": "REQ-001: Check local dates.\n"
            f"- **Mandatory:** {mandatory}\n- **Preconditions:**\n- {setup}\n"
            "- **Steps:**\n1. Create a task.\n"
            "- **Expected result:** Accept local today.",
        },
    )
    row = next(
        r for r in evidence.additional if r.source.category == "implementation_plan"
    )
    plan = PlanningBundle.model_validate_json(row.source.content)
    plan.test_dependencies = [
        TestPrerequisite(
            test_id="TC-001",
            test_quote="Create a task.",
            required_task_ids=["TASK-001"],
            reason="Creates a task.",
        ),
        TestPrerequisite(
            test_id="TC-027",
            test_quote=quote,
            required_task_ids=[],
            status="unmapped",
            reason="Missing setup.",
        ),
    ]
    repair_test_placement(plan.plan, plan.test_dependencies)
    revised = replace(row, source=replace(row.source, content=plan.model_dump_json()))
    return replace(
        evidence,
        additional=tuple(revised if r is row else r for r in evidence.additional),
    )


class BuildPreflightTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_named_setup_is_repaired_only_in_build_and_reused(self):
        evidence = build_evidence(
            cases={
                "TC-001": "REQ-001: Use the product.\n- **Preconditions:**\n"
                "- Products exist: product_one.\n- **Steps:**\n1. Read product_one."
            }
        )
        seed = dataset()
        seed.scenario_coverage[0].seed_mode = "isolated"
        sources = {
            "synthetic_dataset": seed.model_dump_json(),
            "entity_relationship_design": er_model().model_dump_json(),
        }
        evidence = replace(
            evidence,
            additional=tuple(
                replace(
                    row,
                    source=replace(row.source, content=sources[row.source.category]),
                )
                if row.source.category in sources
                else row
                for row in evidence.additional
            ),
        )
        patch_data = SyntheticDatasetRevision(
            row_edits=[
                dict(entity_id="ENT-002", row=51, values=[51, 1, "product_one"])
            ],
            scenario_coverage=[
                dict(
                    test_id="TC-001",
                    seed_mode="isolated",
                    rows=[dict(entity_id="ENT-002", row=51)],
                )
            ],
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(patch_data, "setup")
        storage = MemoryArtifactStorage()
        with patch(
            "core.v1.services.build.fixture_preflight.review_fixture_batches",
            new_callable=AsyncMock,
        ) as review:
            prepared = await prepare_build(evidence, provider, storage, [])
            cached = await prepare_build(evidence, provider, storage, [])
        self.assertEqual(evidence.additional, prepared.additional)
        self.assertEqual(prepared.execution_fixture, cached.execution_fixture)
        self.assertEqual(provider.generate.await_count, 1)
        review.assert_awaited_once()
        repaired = SyntheticDataset.model_validate_json(
            prepared.execution_fixture.content
        )
        self.assertEqual(repaired.tables[1].rows[:50], seed.tables[1].rows)
        self.assertEqual(
            {(r.entity_id, r.row) for r in repaired.scenario_coverage[0].rows},
            {("ENT-001", 1), ("ENT-002", 51)},
        )

    async def test_repair_only_after_targeted_audit_and_keep_approved_input(self):
        for mandatory in ("No", "Yes"):
            original = example(mandatory=mandatory)
            with self.assertRaisesRegex(ConflictError, "unmapped.*TC-027"):
                source_contract(original)
            result = TestPrerequisites(
                cases=[
                    TestPrerequisite(
                        test_id="TC-027",
                        test_quote="Accept local today.",
                        required_task_ids=["TASK-001"],
                        reason="Owns local due dates.",
                    )
                ]
            )
            with patch(
                "core.v1.services.build.preflight.audit_test_dependencies",
                return_value=result,
            ) as audit:
                effective = await prepare_build(
                    original, AsyncMock(), MemoryArtifactStorage(), []
                )
                self.assertEqual(audit.await_args.kwargs["case_ids"], {"TC-027"})
                self.assertEqual(audit.await_count, 1)
            self.assertEqual(original.additional, effective.additional)
            self.assertFalse(open_build_decisions(effective))
            plan, active = source_contract(effective)
            self.assertEqual(active, {"TC-001", "TC-027"})
            self.assertEqual(plan.plan.tasks[0].test_ids, ["TC-001", "TC-027"])
            self.assertIn("TC-027", plan.plan.tasks[0].description)
            source = next(
                s
                for s in initial_request(effective).sources
                if s.category == "implementation_plan"
            )
            self.assertEqual(PlanningBundle.model_validate_json(source.content), plan)
            with self.assertRaisesRegex(ConflictError, "unmapped.*TC-027"):
                source_contract(original)

    async def test_unknown_policy_or_outcome_gap_does_not_trigger_setup_repair(self):
        for evidence in (
            example("Accept local today."),
            example("Approve business rules.", setup="Approve business rules."),
        ):
            provider = AsyncMock()
            with self.assertRaisesRegex(ConflictError, "TC-027"):
                await prepare_build(evidence, provider, MemoryArtifactStorage(), [])
            provider.generate.assert_not_awaited()

    async def test_missing_or_wrong_audit_result_cannot_unlock_build(self):
        for quote, owner in (
            ("Invented", "TASK-001"),
            ("Accept local today.", "TASK-099"),
        ):
            result = TestPrerequisites(
                cases=[
                    TestPrerequisite(
                        test_id="TC-027",
                        test_quote=quote,
                        required_task_ids=[owner],
                        reason="Setup.",
                    )
                ]
            )
            with (
                patch(
                    "core.v1.services.build.preflight.audit_test_dependencies",
                    return_value=result,
                ),
                self.assertRaises((ConflictError, ProviderUnavailableError)),
            ):
                await prepare_build(example(), AsyncMock(), MemoryArtifactStorage(), [])

    async def test_only_missing_case_sent_and_metered_then_reused(self):
        original = example()
        storage = MemoryArtifactStorage()
        provider = AsyncMock()
        audit = TestPrerequisites(
            cases=[
                TestPrerequisite(
                    test_id="TC-027",
                    test_quote="Accept local today.",
                    required_task_ids=["TASK-001"],
                    reason="Owns the local calendar check.",
                )
            ]
        )
        verdict = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="TC-027 Accept local today.",
                    candidate_location="TC-027",
                    status="covered",
                    explanation="The feature task provides the isolated test clock.",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        provider.generate.side_effect = [
            _agent_result(audit, "audit"),
            _agent_result(verdict, "review"),
        ]
        meter = BuildProvider(provider, [])
        effective = await prepare_build(original, meter, storage, [])
        self.assertEqual(provider.generate.await_count, 2)
        for call in provider.generate.await_args_list:
            for source in call.args[0].sources:
                if source.category == "test_case_baseline":
                    self.assertNotIn("TC-001", source.content)
                    self.assertIn("TC-027", source.content)
        result = _agent_result(
            BuildBundle.model_construct(
                model_calls=1, latency_ms=4, invocation_latency_ms=4
            ),
            "build",
        )
        counted = include_preflight_usage(result, meter)
        self.assertEqual(counted.output.model_calls, 3)
        self.assertEqual(counted.input_token_count, 36)
        self.assertIsNone(counted.cached_input_token_count)
        self.assertEqual(counted.output.model_requests, meter.calls)
        self.assertNotEqual(counted.response_hash, result.response_hash)
        cached = BuildProvider(AsyncMock(), [])
        self.assertEqual(await prepare_build(original, cached, storage, []), effective)
        self.assertFalse(cached.calls)
        self.assertIs(include_preflight_usage(result, cached), result)

    async def test_existing_blocker_prevents_any_repair_request(self):
        evidence = example()
        row = next(
            r for r in evidence.additional if r.source.category == "implementation_plan"
        )
        plan = PlanningBundle.model_validate_json(row.source.content)
        plan.plan.tasks[0].blockers.append("Owner must decide the calendar policy.")
        blocked = replace(
            row, source=replace(row.source, content=plan.model_dump_json())
        )
        evidence = replace(
            evidence,
            additional=tuple(blocked if r is row else r for r in evidence.additional),
        )
        provider = AsyncMock()
        with self.assertRaisesRegex(ConflictError, "blockers"):
            await prepare_build(evidence, provider, MemoryArtifactStorage(), [])
        provider.generate.assert_not_awaited()

    async def test_already_valid_skips_repair(self):
        evidence = build_evidence()
        provider = AsyncMock()
        self.assertIs(
            await prepare_build(evidence, provider, MemoryArtifactStorage(), []),
            evidence,
        )
        provider.generate.assert_not_awaited()
