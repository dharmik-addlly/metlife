"""Check flexible task decomposition and reject invalid coverage and dependencies."""

import unittest

from core.v1.services.planning.revisions import apply_task_revision
from core.v1.services.planning.schemas import TaskCriterion, TaskPlan, TaskPlanRevision
from core.v1.services.planning.validation import (
    requirement_sections,
    validate_obligations,
    validate_task_evidence,
    validate_task_plan,
)
from core.v1.services.prototype.validation import bind_criterion_tasks, validate_plan
from tests.planning_results import task_plan
from tests.prototype_fixture import prototype_plan
from utils.v1.errors import ProviderUnavailableError


class PlanningValidationTests(unittest.TestCase):
    def test_generated_plan_derives_owners_and_preserves_saved_test_assignments(self):
        for model in (TaskPlan, TaskPlanRevision):
            schema = model.model_json_schema()
            self.assertNotIn("coverage", schema["properties"])
            task = schema["$defs"]["ImplementationTask"]
            self.assertNotIn("test_ids", task["properties"])
        saved = task_plan()
        self.assertEqual(TaskPlan.model_validate_json(saved.model_dump_json()), saved)
        raw = saved.model_dump(
            exclude={"coverage": True, "tasks": {"__all__": {"test_ids"}}}
        )
        draft = TaskPlan.model_validate(raw)
        self.assertEqual(draft.coverage[0].task_ids, ["TASK-001", "TASK-002"])
        self.assertTrue(all(t.test_ids == [] for t in draft.tasks))
        validate_task_plan(draft, {"REQ-001"}, set())
        with self.assertRaises(ProviderUnavailableError):
            validate_task_plan(draft, {"REQ-001", "REQ-002"}, set())

    def test_repair_reindexes_changed_owners_and_keeps_unchanged_evidence(self):
        saved = task_plan()
        added = saved.tasks[0].model_copy(
            update={"task_id": "TASK-003", "requirement_ids": ["REQ-002"]}
        )
        revised = apply_task_revision(
            saved, TaskPlanRevision(tasks=[added], remove_task_ids=[])
        )
        self.assertEqual(revised.coverage[0], saved.coverage[0])
        self.assertEqual(revised.coverage[1].task_ids, ["TASK-003"])
        removed = apply_task_revision(
            revised, TaskPlanRevision(tasks=[], remove_task_ids=["TASK-003"])
        )
        self.assertEqual(saved, removed)

    def test_plan_round_trips_and_validates_more_than_one_thousand_tasks(self):
        plan = task_plan()
        template = plan.tasks[0]
        ids = [f"TASK-{number:03d}" for number in range(1, 1002)]
        plan.tasks = [
            template.model_copy(
                update={"task_id": key, "depends_on": [ids[i - 1]] if i else []}
            )
            for i, key in enumerate(ids)
        ]
        plan.coverage[0].task_ids = ids
        loaded = type(plan).model_validate_json(plan.model_dump_json())
        validate_task_plan(loaded, {"REQ-001"}, {"TC-001"})
        self.assertEqual([task.task_id for task in loaded.tasks], ids)

    def test_unlinked_requirement_feedback_names_the_missing_owner(self):
        task = task_plan().tasks[0]
        task.requirement_ids.append("REQ-002")
        with self.assertRaises(ProviderUnavailableError) as rejected:
            validate_task_evidence(
                task, "Only contact leads with confirmed consent.", {}
            )
        self.assertIn("Unlinked requirements: ['REQ-002']", rejected.exception.detail)

    def test_all_task_evidence_defects_are_returned_in_one_repair_feedback(self):
        plan = task_plan()
        for task in plan.tasks:
            task.source_criteria[0].source_quote = "Contact without permission."
            task.source_criteria[0].acceptance_criteria = ["A missing exact outcome."]
        with self.assertRaises(ProviderUnavailableError) as rejected:
            validate_task_plan(
                plan,
                {"REQ-001"},
                {"TC-001"},
                requirement_text=(
                    "# REQ-001\nOnly contact leads with confirmed consent."
                ),
            )
        for expected in (
            *[task.task_id for task in plan.tasks],
            "Only contact leads with confirmed consent.",
            "A missing exact outcome.",
        ):
            self.assertIn(expected, rejected.exception.detail)

    def test_invalid_quotes_report_all_owners_and_nearby_original_words(self):
        text = (
            "## REQ-001\nKeep the exact original audit label.\n"
            "## REQ-002\nPreserve every declared result field.\n"
        )
        criteria = [
            TaskCriterion(
                requirement_id=key, source_quote=quote, acceptance_criteria=[quote]
            )
            for key, quote in (
                ("REQ-001", "Keep the original audit label."),
                ("REQ-002", "Preserve declared result fields."),
            )
        ]
        with self.assertRaises(ProviderUnavailableError) as rejected:
            validate_obligations(criteria, {"REQ-001", "REQ-002"}, text)
        detail = rejected.exception.detail
        for expected in (
            "REQ-001",
            "REQ-002",
            "Keep the exact original audit label.",
            "Preserve every declared result field.",
        ):
            self.assertIn(expected, detail)

    def test_scenario_headings_remain_inside_their_requirement(self):
        text = (
            "## REQ-001 · Contact\nOnly contact leads with confirmed consent.\n"
            "### REQ-001-SC-01 · Positive\nConsent allows contact.\n"
            "### REQ-001-SC-02 · Negative\nNo consent blocks contact.\n"
            "## REQ-002 · Other\nA different obligation.\n"
            "### REQ-002-SC-01 · Positive\nA different outcome."
        )
        sections = requirement_sections(text)
        self.assertEqual(set(sections), {"REQ-001", "REQ-002"})
        self.assertIn("Consent allows contact.", sections["REQ-001"])
        self.assertNotIn("A different obligation.", sections["REQ-001"])
        obligations = [s for t in task_plan().tasks for s in t.source_criteria]
        validate_obligations(obligations, {"REQ-001"}, text)
        validate_task_plan(task_plan(), {"REQ-001"}, {"TC-001"}, requirement_text=text)

    def test_source_first_outcomes_cannot_disappear_behind_requirement_coverage(self):
        plan = task_plan()
        obligations = [source for t in plan.tasks for source in t.source_criteria]
        text = "# REQ-001\nOnly contact leads with confirmed consent."
        validate_obligations(obligations, {"REQ-001"}, text)
        validate_task_plan(
            plan,
            {"REQ-001"},
            {"TC-001"},
            requirement_text=text,
            obligations=obligations,
        )
        changed = plan.model_copy(deep=True)
        changed.tasks[0].acceptance_criteria = ["A partial implementation."]
        changed.tasks[0].source_criteria[0].acceptance_criteria = [
            "A partial implementation."
        ]
        validate_task_plan(changed, {"REQ-001"}, {"TC-001"}, requirement_text=text)
        with self.assertRaises(ProviderUnavailableError):
            validate_task_plan(
                changed,
                {"REQ-001"},
                {"TC-001"},
                requirement_text=text,
                obligations=obligations,
            )
        for source in ("# REQ-001\nUnrelated.", "# REQ-002\n" + text):
            with self.subTest(source=source):
                if source.startswith("# REQ-002"):
                    with self.assertRaises(ProviderUnavailableError):
                        validate_obligations(obligations, {"REQ-002"}, source)
                else:
                    with self.assertRaises(ProviderUnavailableError):
                        validate_obligations(obligations, {"REQ-001"}, source)

    def test_task_bookkeeping_uses_declared_criteria_without_creating_views(self):
        plan, tasks = prototype_plan(), task_plan()
        for screen in plan.screens:
            screen.task_ids = []
        original = [
            (screen.screen_id, screen.requirement_ids, screen.fields)
            for screen in plan.screens
        ]
        bind_criterion_tasks(plan, tasks)
        validate_plan(plan, {"REQ-001"}, tasks)
        self.assertEqual(
            original,
            [
                (screen.screen_id, screen.requirement_ids, screen.fields)
                for screen in plan.screens
            ],
        )
        plan.criterion_coverage[0].task_ids = ["TASK-999"]
        with self.assertRaises(ProviderUnavailableError):
            validate_plan(plan, {"REQ-001"}, tasks)
        bind_criterion_tasks(plan, tasks)
        validate_plan(plan, {"REQ-001"}, tasks)
        self.assertNotIn("TASK-999", plan.criterion_coverage[0].task_ids)

    def test_every_task_outcome_has_verbatim_evidence_and_separate_readiness(self):
        source = "# REQ-001\nOnly contact leads with confirmed consent."
        plan = task_plan()
        validate_task_plan(plan, {"REQ-001"}, {"TC-001"}, requirement_text=source)
        validate_task_plan(
            plan,
            {"REQ-001"},
            {"TC-001"},
            requirement_text=source.replace("confirmed consent", "confirmed\nconsent"),
        )
        for mutate in [
            lambda p: p.tasks[0].source_criteria.clear(),
            lambda p: setattr(
                p.tasks[0].source_criteria[0], "source_quote", "Invented rule"
            ),
            lambda p: p.tasks[0].acceptance_criteria.append("Unsupported outcome"),
            lambda p: setattr(p.tasks[0], "ui_impact", "blocked"),
            lambda p: setattr(p.tasks[0], "readiness", "blocked"),
        ]:
            candidate = task_plan()
            mutate(candidate)
            with (
                self.subTest(change=mutate),
                self.assertRaises(ProviderUnavailableError),
            ):
                validate_task_plan(
                    candidate, {"REQ-001"}, {"TC-001"}, requirement_text=source
                )

    def test_blocked_prerequisite_prevents_ready_status(self):
        plan = task_plan()
        plan.tasks[0].readiness = "ready"
        plan.tasks[1].readiness = "blocked"
        plan.tasks[1].blockers = ["Approved consent definition pending"]
        plan.tasks[1].open_decisions = ["Define approved consent semantics"]
        with self.assertRaises(ProviderUnavailableError):
            validate_task_plan(
                plan,
                {"REQ-001"},
                {"TC-001"},
                requirement_text="Only contact leads with confirmed consent.",
            )

    def test_quote_from_another_requirement_is_rejected(self):
        plan = task_plan()
        text = (
            "# REQ-001\nA different obligation.\n# REQ-002\n"
            "Only contact leads with confirmed consent."
        )
        with self.assertRaises(ProviderUnavailableError):
            validate_task_plan(plan, {"REQ-001"}, {"TC-001"}, requirement_text=text)

    def test_quote_ownership_handles_all_markdown_heading_levels(self):
        for level in range(1, 7):
            heading = "#" * level
            source = f"{heading} REQ-001\nOnly contact leads with confirmed consent."
            with self.subTest(level=level):
                validate_task_plan(
                    task_plan(), {"REQ-001"}, {"TC-001"}, requirement_text=source
                )
                for wrong_source in (
                    f"{heading} REQ-001\nUnrelated.\n{heading} REQ-002\n"
                    "Only contact leads with confirmed consent.",
                    f"{heading} REQ-002\nOnly contact leads with confirmed consent.",
                ):
                    with self.assertRaises(ProviderUnavailableError):
                        validate_task_plan(
                            task_plan(),
                            {"REQ-001"},
                            {"TC-001"},
                            requirement_text=wrong_source,
                        )

    def test_proposed_task_does_not_hide_a_transitive_blocker(self):
        plan = task_plan()
        middle = plan.tasks[1].model_copy(deep=True)
        middle.task_id = "TASK-003"
        middle.depends_on = ["TASK-002"]
        plan.tasks.append(middle)
        plan.coverage[0].task_ids.append("TASK-003")
        plan.tasks[0].depends_on = ["TASK-003"]
        plan.tasks[0].readiness = "ready"
        plan.tasks[1].readiness = "blocked"
        plan.tasks[1].blockers = ["Approved consent semantics pending"]
        plan.tasks[1].open_decisions = ["Approve consent semantics"]
        with self.assertRaises(ProviderUnavailableError):
            validate_task_plan(
                plan,
                {"REQ-001"},
                {"TC-001"},
                requirement_text="Only contact leads with confirmed consent.",
            )
        plan.tasks[0].readiness = "proposed"
        validate_task_plan(
            plan,
            {"REQ-001"},
            {"TC-001"},
            requirement_text="Only contact leads with confirmed consent.",
        )

    def test_prototype_cannot_drop_or_change_quoted_task_criteria(self):
        for mutate in [
            lambda p: p.criterion_coverage.clear(),
            lambda p: setattr(
                p.criterion_coverage[0], "source_quote", "Different rule"
            ),
            lambda p: p.criterion_coverage[0].task_ids.pop(),
            lambda p: p.criterion_coverage[0].screen_ids.append("SCR-999"),
        ]:
            plan = prototype_plan()
            mutate(plan)
            with (
                self.subTest(change=mutate),
                self.assertRaises(ProviderUnavailableError),
            ):
                validate_plan(plan, {"REQ-001"}, task_plan())

    def test_one_requirement_can_have_multiple_tasks_and_one_task_multiple_views(self):
        tasks = task_plan()
        validate_task_plan(tasks, {"REQ-001"}, {"TC-001"})
        validate_plan(prototype_plan(), {"REQ-001"}, tasks)
        self.assertEqual(len(tasks.coverage[0].task_ids), 2)

    def test_missing_invented_and_cyclic_task_links_are_rejected(self):
        for mutate in [
            lambda p: p.coverage.clear(),
            lambda p: p.coverage[0].task_ids.pop(),
            lambda p: p.tasks[0].requirement_ids.append("REQ-999"),
            lambda p: p.tasks[0].test_ids.append("TC-999"),
            lambda p: p.tasks[0].depends_on.append("TASK-999"),
            lambda p: p.tasks[1].depends_on.append("TASK-001"),
        ]:
            plan = task_plan()
            mutate(plan)
            with (
                self.subTest(change=mutate),
                self.assertRaises(ProviderUnavailableError),
            ):
                validate_task_plan(plan, {"REQ-001"}, {"TC-001"})

    def test_prototype_must_cover_every_ui_task_with_consistent_requirement_links(self):
        plan = prototype_plan()
        for screen in plan.screens:
            screen.task_ids = []
        with self.assertRaises(ProviderUnavailableError):
            validate_plan(plan, {"REQ-001"}, task_plan())

    def test_planning_bundle_v2_round_trips_and_accepts_legacy_v1(self):
        import json
        from uuid import uuid4

        from core.v1.services.planning.schemas import (
            PlanningBundle,
            PlanningInput,
            TaskCriterion,
        )

        plan = task_plan()
        # Duplicate a criterion string and share another across source owners.
        dup = plan.tasks[0].acceptance_criteria[0]
        plan.tasks[0].acceptance_criteria.append(dup)
        obligations = [
            criterion.model_copy(deep=True)
            for task in plan.tasks
            for criterion in task.source_criteria
        ]
        bundle = PlanningBundle(
            prompt_version="implementation-plan-test",
            inputs=[
                PlanningInput(
                    artifact_id=uuid4(),
                    object_id=uuid4(),
                    kind="requirement_baseline",
                    checksum_sha256="a" * 64,
                )
            ],
            plan=plan,
            obligations=obligations,
            test_dependencies=[],
        )
        # Legacy v1 dump stays canonical without schema_version field.
        v1_json = bundle.model_dump_json()
        self.assertNotIn('"schema_version"', v1_json)
        self.assertEqual(PlanningBundle.model_validate_json(v1_json), bundle)

        # Compact v2 uses indexes & obligation_refs and hydrates identically.
        v2_json = bundle.to_storage_json()
        v2_data = json.loads(v2_json)
        self.assertEqual(v2_data["schema_version"], 2)
        self.assertEqual(v2_data["obligations"], [])
        self.assertTrue(v2_data["obligation_refs"])
        self.assertIn(
            "criterion_indexes", v2_data["plan"]["tasks"][0]["source_criteria"][0]
        )
        self.assertNotIn(
            "acceptance_criteria", v2_data["plan"]["tasks"][0]["source_criteria"][0]
        )
        self.assertLess(len(v2_json), len(v1_json))
        self.assertEqual(PlanningBundle.model_validate_json(v2_json), bundle)

        # Outbound Build copy can omit obligations cleanly.
        no_obl = json.loads(bundle.to_storage_json(include_obligations=False))
        self.assertEqual(no_obl["obligations"], [])
        self.assertNotIn("obligation_refs", no_obl)
        hydrated_no_obl = PlanningBundle.model_validate(no_obl)
        self.assertEqual(hydrated_no_obl.obligations, [])
        self.assertEqual(hydrated_no_obl.plan, bundle.plan)

        # Split/unmatched obligation falls back to full obligations list safely.
        split = bundle.model_copy(
            update={
                "obligations": [
                    TaskCriterion(
                        requirement_id=obligations[0].requirement_id,
                        source_quote=obligations[0].source_quote,
                        acceptance_criteria=["Unmatched split outcome."],
                    ),
                    *obligations,
                ]
            }
        )
        split_v2 = split.to_storage_json()
        split_data = json.loads(split_v2)
        self.assertNotIn("obligation_refs", split_data)
        self.assertEqual(len(split_data["obligations"]), len(split.obligations))
        self.assertEqual(PlanningBundle.model_validate_json(split_v2), split)

        # Invalid version or out-of-range criterion index fails closed.
        bad_ver = {**v2_data, "schema_version": 99}
        with self.assertRaises(ValueError):
            PlanningBundle.model_validate(bad_ver)
        bad_idx = json.loads(v2_json)
        bad_idx["plan"]["tasks"][0]["source_criteria"][0]["criterion_indexes"] = [999]
        with self.assertRaises(ValueError):
            PlanningBundle.model_validate(bad_idx)
