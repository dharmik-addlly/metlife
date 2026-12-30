"""Prove that the host enforces consequential prompt promises."""

import io
import os
import shutil
import unittest

from openpyxl import load_workbook

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.agents.runtime.schemas import (
    TestCaseRetirement,
    TestCaseRevisionOutput,
)
from core.v1.services.build.handover import dataset_workbook
from core.v1.services.build.prompt_context import _selected_case_text
from core.v1.services.build.verification_integrity import case_requirement_links
from core.v1.services.delivery_stages.schemas import (
    CaseFixture,
    FixtureRow,
    SyntheticDataset,
)
from core.v1.services.delivery_stages.validation import (
    validate_dataset,
    validate_fixture_coverage,
)
from core.v1.services.prototype.browser_review import verify_shared_revision
from core.v1.services.prototype.revision_scope import (
    affected_screens,
    retain_protected_markup,
    validate_markup_scope,
    validate_plan_scope,
)
from core.v1.services.requirements.baseline_contract import (
    historical_ids,
    merge_case_revision,
    require_business_views,
    require_case_revision,
    require_revision_identity,
    saved_case_retirements,
    saved_cases,
)
from core.v1.services.requirements.case_baseline import case_sections
from core.v1.services.requirements.rendering import RequirementsRenderer
from tests.agent_stream_results import test_cases_result as planned_cases
from tests.delivery_stage_results import dataset, er_model
from tests.prototype_fixture import application_output, prototype_plan
from utils.v1.errors import ProviderUnavailableError


class PromptContractTests(unittest.TestCase):
    def test_isolated_setup_requires_related_parent_rows(self):
        value = dataset()
        case = value.scenario_coverage[0]
        case.seed_mode = "isolated"
        case.rows = [FixtureRow(entity_id="ENT-002", row=1)]
        report = validate_dataset(value, er_model())
        self.assertFalse(report["ok"])
        self.assertTrue(
            any(
                error.get("test_id") == "TC-001" and "Foreign key" in error["message"]
                for error in report["errors"]
            )
        )
        case.rows.append(FixtureRow(entity_id="ENT-001", row=2))
        self.assertTrue(validate_dataset(value, er_model())["ok"])
        workbook = load_workbook(io.BytesIO(dataset_workbook(value.model_dump_json())))
        self.assertEqual(workbook["Test setup"]["A2"].value, "TC-001")
        self.assertEqual(
            workbook["Test setup"]["B2"].value, "Reset storage; load only listed rows"
        )
        self.assertIn("ENT-001:2", workbook["Test setup"]["C2"].value)

    def test_no_data_design_has_a_valid_preview_and_export(self):
        empty = dataset().model_copy(update={"tables": []})
        er = er_model().model_copy(update={"entities": [], "relationships": []})
        self.assertTrue(validate_dataset(empty, er)["ok"])
        self.assertFalse(validate_dataset(dataset(), er)["ok"])
        self.assertFalse(validate_dataset(empty, er_model())["ok"])
        workbook = load_workbook(io.BytesIO(dataset_workbook(empty.model_dump_json())))
        self.assertIn("No stored tables", workbook.active["A1"].value)

    def test_synthetic_fixture_values_keep_deliberate_whitespace(self):
        value = SyntheticDataset.model_validate(
            dict(
                title="Boundary fixtures",
                tables=[
                    dict(
                        entity_id=" ENT-001 ",
                        columns=[" name "],
                        rows=[[" Ren "], ["  "]],
                        record_count_rationale="Two name boundary values",
                    )
                ],
                scenario_coverage=[
                    dict(test_id="TC-001", rows=[dict(entity_id="ENT-001", row=1)]),
                    dict(test_id="TC-002", rows=[], execution_input="  "),
                    dict(test_id="TC-003", rows=[], execution_input=""),
                ],
                limitations=[],
            )
        )
        saved = SyntheticDataset.model_validate_json(value.model_dump_json())
        self.assertEqual(saved.tables[0].rows, [[" Ren "], ["  "]])
        self.assertEqual(saved.tables[0].columns, ["name"])
        self.assertEqual(saved.tables[0].entity_id, "ENT-001")
        self.assertEqual(saved.scenario_coverage[1].execution_input, "  ")
        self.assertEqual(saved.scenario_coverage[2].execution_input, "")
        # A literal blank survives serialization, but cannot by itself describe
        # how to execute a case. Supply a stored boundary row or concrete action.
        with self.assertRaises(ProviderUnavailableError):
            validate_fixture_coverage(saved, {"TC-001", "TC-002", "TC-003"})
        saved.scenario_coverage[1].rows = [FixtureRow(entity_id="ENT-001", row=2)]
        saved.scenario_coverage[2].execution_input = 'Submit name=""'
        validate_fixture_coverage(saved, {"TC-001", "TC-002", "TC-003"})
        saved.scenario_coverage[2].execution_input = None
        with self.assertRaises(ProviderUnavailableError):
            validate_fixture_coverage(saved, {"TC-001", "TC-002", "TC-003"})
        workbook = load_workbook(io.BytesIO(dataset_workbook(value.model_dump_json())))
        self.assertEqual(workbook.active["A2"].value, " Ren ")
        self.assertEqual(workbook.active["A3"].value, "  ")

    def test_new_fixture_coverage_cannot_cite_an_invented_case_or_row(self):
        output = dataset()
        accepted = CaseFixture(
            test_id="TC-001", rows=[FixtureRow(entity_id="ENT-001", row=1)]
        )
        output.scenario_coverage = [accepted]
        baseline = {"TC-001"}
        validate_fixture_coverage(output, baseline)
        for disposition in ("blocked", "no_data"):
            output.scenario_coverage = [
                CaseFixture(
                    test_id="TC-002",
                    rows=[],
                    disposition=disposition,
                    reason="Reviewed prerequisite",
                ),
                accepted,
            ]
            validate_fixture_coverage(output, {"TC-001", "TC-002"})
        with self.assertRaisesRegex(ProviderUnavailableError, "validated"):
            validate_fixture_coverage(output, {"TC-001", "TC-002", "TC-003"})
        for binding in (
            accepted.model_copy(update={"test_id": "TC-999"}),
            accepted.model_copy(
                update={"rows": [FixtureRow(entity_id="ENT-001", row=500)]}
            ),
            "Uncheckable coverage statement",
        ):
            output.scenario_coverage = [binding]
            with self.assertRaises(ProviderUnavailableError):
                validate_fixture_coverage(output, baseline)

    def test_business_walkthrough_can_explicitly_share_user_actions(self):
        case = planned_cases().output.cases[0]
        values = case.model_dump(exclude={"business_uat"})
        shared = type(case).model_validate(dict(values, reuse_business_steps=True))
        self.assertEqual(shared.business_uat.scenario, case.title)
        self.assertEqual(shared.business_uat.steps, case.steps)
        self.assertEqual(shared.business_uat.expected_result, case.expected_result)
        self.assertNotIn("reuse_business_steps", shared.model_dump())
        self.assertEqual(
            type(case).model_validate_json(shared.model_dump_json()), shared
        )
        shared.steps.append("Extra executable check.")
        self.assertNotEqual(shared.steps, shared.business_uat.steps)
        with self.assertRaises(ValueError):
            type(case).model_validate(
                dict(case.model_dump(), reuse_business_steps=True)
            )
        with self.assertRaises(ValueError):
            type(case).model_validate(
                dict(
                    values,
                    audience="technical",
                    business_workflow=None,
                    reuse_business_steps=True,
                )
            )

    def test_legacy_case_is_readable_but_new_output_requires_a_business_view(self):
        output = planned_cases().output
        require_business_views(output)
        output.cases[0].business_uat = None
        with self.assertRaises(ProviderUnavailableError) as rejected:
            require_business_views(output)
        self.assertIn("TC-001", rejected.exception.detail)

    def test_unchanged_case_cannot_be_renumbered_or_reclaim_a_retired_id(self):
        baseline = (
            "## TC-001 · Submit the form\n\n"
            "- **Requirements:** REQ-001\n- **Scenarios:** REQ-001-SC-01\n"
            "- **Steps:**\n1. Submit.\n- **Expected result:** Confirmation appears.\n"
        )
        require_revision_identity(baseline, baseline, set())
        for revised, history in (
            (
                baseline.replace("TC-001", "TC-002").replace(
                    "Submit the form", "Send the form"
                ),
                set(),
            ),
            (baseline.replace("REQ-001-SC-01", "REQ-001-SC-02"), set()),
            (
                baseline.replace("TC-001", "TC-002").replace("Submit", "Cancel"),
                {"TC-002"},
            ),
        ):
            with self.assertRaises(ProviderUnavailableError):
                require_revision_identity(baseline, revised, history)
        self.assertEqual(
            historical_ids([("REQ-001", "### REQ-001-SC-01 · Positive · Submit")]),
            {"REQ-001", "REQ-001-SC-01"},
        )

    def test_case_revision_requires_lineage_and_a_new_outcome_identity(self):
        prior = (
            "## TC-001 · Submit\n- **Requirements:** REQ-001\n"
            "- **Scenarios:** REQ-001-SC-01\n- **Steps:** Submit.\n"
            "- **Expected result:** Draft remains available.\n"
        )
        outcome_changed = prior.replace("remains available", "is deleted")
        reworded = prior.replace("Submit.", "Send the form.")
        output = planned_cases().output
        require_case_revision(prior, reworded, {"TC-005"}, output)
        for invalid in (outcome_changed, reworded.replace("TC-001", "TC-006")):
            with self.assertRaises(ProviderUnavailableError):
                require_case_revision(prior, invalid, {"TC-005"}, output)
        output.retirements = [
            TestCaseRetirement(
                prior_case_id="TC-001",
                replacement_case_id="TC-006",
                reason="The approved proof now verifies cleanup.",
            )
        ]
        require_case_revision(
            prior, outcome_changed.replace("TC-001", "TC-006"), {"TC-005"}, output
        )
        with self.assertRaises(ProviderUnavailableError):
            require_case_revision(
                prior, outcome_changed.replace("TC-001", "TC-004"), {"TC-005"}, output
            )

    def test_case_inventory_ignores_fenced_case_lookalikes(self):
        baseline = (
            "## Case revisions\n- TC-998 retired.\n"
            "## TC-001 · Original\n- **Requirements:** REQ-001\n"
            "````text\n## TC-999 · Example\n```\nTC-777: Another example\n````\n"
            "TC-002: REQ-002: Legacy original\n"
        )
        self.assertEqual(set(case_sections(baseline)), {"TC-001", "TC-002"})
        self.assertEqual(
            _selected_case_text(baseline, {"TC-002"}),
            "TC-002: REQ-002: Legacy original\n",
        )
        self.assertEqual(
            case_requirement_links(baseline),
            {"TC-001": {"REQ-001"}, "TC-002": {"REQ-002"}},
        )

    def test_case_revision_preserves_omitted_cases_and_retires_explicit_ids(self):
        output = planned_cases().output
        requirements = {key for case in output.cases for key in case.requirement_ids}
        scenarios = {key for case in output.cases for key in case.scenario_ids}
        before = RequirementsRenderer.test_cases(
            output, requirements, scenarios
        ).markdown
        saved = saved_cases(before)
        original = output.cases[0]
        edit = original.model_copy(
            update={"case_id": "TC-099", "expected_result": "Visible change."}
        )
        revision = TestCaseRevisionOutput(
            cases=[edit],
            retirements=[
                TestCaseRetirement(
                    prior_case_id=original.case_id,
                    replacement_case_id=edit.case_id,
                    reason="New proof.",
                )
            ],
        )
        merged = merge_case_revision(saved, revision)
        after = RequirementsRenderer.test_cases(
            merged, requirements, scenarios
        ).markdown
        self.assertEqual(saved_case_retirements(after), merged.retirements)
        self.assertEqual(saved_case_retirements(before), [])
        require_case_revision(before, after, set(saved), merged)
        require_revision_identity(before, after, set(saved))
        for key, section in case_sections(before).items():
            if key != original.case_id:
                self.assertEqual(case_sections(after)[key].strip(), section.strip())
        self.assertNotIn(original.case_id, case_sections(after))
        with self.assertRaisesRegex(ProviderUnavailableError, "AI response"):
            merge_case_revision(
                saved, revision.model_copy(update={"cases": [edit, edit]})
            )

    def test_screen_feedback_protects_unrelated_plan_and_markup(self):
        plan = prototype_plan()
        extra = plan.screens[0].model_copy(update={"screen_id": "SCR-003"})
        plan.screens.append(extra)
        comments = (
            AIMessage("user", "REVIEW COMMENT [id]\nSCR-001 · Fix the first screen"),
        )
        scope = affected_screens(comments, plan)
        self.assertEqual(scope, {"SCR-001", "SCR-002"})
        saved_comment = render_prompt(
            "shared/evidence_service_messages",
            "review_comment",
            id="saved",
            body="SCR-001 · Fix the first screen",
        )
        self.assertEqual(
            affected_screens((AIMessage("user", saved_comment),), plan), scope
        )
        self.assertEqual(
            affected_screens(
                (AIMessage("user", "Make only the mobile CSS change in SCR-001."),),
                plan,
            ),
            scope,
        )
        self.assertIsNone(
            affected_screens(
                (AIMessage("user", "Change only labels in SCR-001 and SCR-003."),),
                plan,
            )
        )
        self.assertIsNone(
            affected_screens((*comments, AIMessage("user", "Update all screens")), plan)
        )
        revised = plan.model_copy(deep=True)
        revised.screens[0].title = "Updated title"
        validate_plan_scope(plan, revised, scope)
        revised.screens[-1].title = "Unrelated edit"
        with self.assertRaises(ProviderUnavailableError):
            validate_plan_scope(plan, revised, scope)
        html = application_output().html
        changed = html.replace(
            'data-screen-id="SCR-002"', 'data-screen-id="SCR-002" class="new"'
        )
        self.assertFalse(validate_markup_scope(html, changed, {"SCR-001"}))
        self.assertTrue(
            validate_markup_scope(
                html,
                html.replace("</style>", "button{display:none}</style>"),
                {"SCR-001"},
            )
        )
        with self.assertRaises(ProviderUnavailableError):
            validate_markup_scope(html, changed, {"SCR-002"})
        mixed = changed.replace(
            'data-screen-id="SCR-001"', 'data-screen-id="SCR-001" class="updated"'
        )
        retained = retain_protected_markup(html, mixed, {"SCR-002"})
        self.assertEqual(
            retained,
            html.replace(
                'data-screen-id="SCR-001"', 'data-screen-id="SCR-001" class="updated"'
            ),
        )
        self.assertFalse(validate_markup_scope(html, retained, {"SCR-002"}))


@unittest.skipUnless(
    os.environ.get("AIAE_RUN_CONTAINER_TESTS") == "1" and shutil.which("docker"),
    "Set AIAE_RUN_CONTAINER_TESTS=1 to run the offline Chromium check",
)
class PrototypeBrowserRevisionTests(unittest.IsolatedAsyncioTestCase):
    async def test_shared_edits_preserve_protected_controls_and_transitions(self):
        html = application_output().html
        screens = ["SCR-001", "SCR-002"]
        await verify_shared_revision(
            html, html.replace("font:14px", "font:15px"), screens, {"SCR-002"}
        )
        for width, revised in (
            (
                "1440px",
                html.replace(
                    "</style>",
                    '@media(min-width:1000px){[data-screen-id="SCR-002"] '
                    "button{display:none}}</style>",
                ),
            ),
            (
                "390px",
                html.replace(
                    "()=>navigate(b.dataset.screenTarget)",
                    "()=>{if(b.textContent!=='Edit')navigate(b.dataset.screenTarget)}",
                ),
            ),
        ):
            with (
                self.subTest(width=width),
                self.assertRaises(ProviderUnavailableError) as failure,
            ):
                await verify_shared_revision(html, revised, screens, {"SCR-002"})
            self.assertIn(width, failure.exception.detail)
            self.assertIn("SCR-002", failure.exception.detail)

    async def test_shared_code_cannot_clear_a_protected_draft(self):
        html = application_output().html
        revised = html.replace(
            "current=id;",
            "current=id; if(id==='SCR-001') document.querySelector('input').value='';",
        )
        with self.assertRaises(ProviderUnavailableError) as failure:
            await verify_shared_revision(
                html, revised, ["SCR-001", "SCR-002"], {"SCR-001"}
            )
        self.assertIn("draft state changed on SCR-001", failure.exception.detail)
