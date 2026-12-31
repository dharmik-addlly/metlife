"""Keep business UAT separate while retaining the complete technical evidence."""

import csv
import json
import unittest
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from core.v1.services.build.business_uat import (
    UATCaseScope,
    UATScope,
    business_uat_scope,
    read_business_uat_scope,
)
from core.v1.services.build.handover import case_csv, uat_csv
from core.v1.services.requirements.test_case_editing import TestCaseEdit, _render_change
from model.database.v1 import WorkItem
from tests.agent_stream_results import _agent_result
from tests.test_build import verification
from utils.v1.errors import BadRequestError, ConflictError

BASELINE = """## TC-001 · Submit an order

- **Steps:**
1. Enter an order and submit
- **Expected result:** The order confirmation is displayed

## TC-002 · Inspect database constraints

- **Steps:**
1. Connect directly to the database and inspect constraints
- **Expected result:** A uniqueness constraint exists
"""


def scope():
    """Use a domain-independent example with one case per audience."""
    return UATScope(
        cases=[
            UATCaseScope(
                test_id="TC-001",
                audience="business",
                workflow="Order entry",
                reason="Normal user actions and visible outcome",
                business_scenario="Submit an order",
                business_steps=["Enter an order and submit"],
                business_expected_result="The order confirmation is displayed",
            ),
            UATCaseScope(
                test_id="TC-002",
                audience="technical",
                workflow=None,
                reason="Requires direct database inspection",
            ),
        ]
    )


class BusinessUATTests(unittest.IsolatedAsyncioTestCase):
    def test_manual_edit_invalidates_only_changed_business_projection(self):
        view = json.dumps(
            {
                "scenario": "Submit an order",
                "steps": ["Submit"],
                "expected_result": "Confirmed",
            }
        )
        case = (
            "## TC-001 · Submit an order\n\n"
            "- **Audience:** business\n- **Business workflow:** Order entry\n"
            f"- **Business UAT:** {view}\n"
            "- **Preconditions:**\n- None recorded\n- **Steps:**\n1. Submit\n"
            "- **Expected result:** Confirmed\n\n"
        )
        rows = [
            WorkItem(
                item_key=key,
                item_type="test_scenario",
                title="Submit an order",
                description="Submit an order",
                acceptance_criteria="Confirmed",
            )
            for key in ("TC-001", "TC-002")
        ]
        baseline = case + case.replace("TC-001", "TC-002", 1)
        same = TestCaseEdit(
            title="Submit an order",
            preconditions=[],
            steps=["Submit"],
            expected_result="Confirmed",
        )
        with self.assertRaises(BadRequestError):
            _render_change(baseline, rows, "TC-001", same)
        changed = _render_change(
            baseline,
            rows,
            "TC-001",
            same.model_copy(update={"expected_result": "Confirmation number shown"}),
        ).markdown
        self.assertIn("- TC-001 replaced by TC-003.", changed)
        wording = _render_change(
            baseline,
            rows,
            "TC-001",
            same.model_copy(update={"title": "Place an order"}),
        )
        self.assertIn("## TC-001 · Place an order", wording.markdown)
        high_water = _render_change(
            baseline,
            rows,
            "TC-001",
            same.model_copy(
                update={"expected_result": "Updated value", "change_kind": "behavior"}
            ),
            previous_ids=("TC-010",),
        )
        self.assertIn("- TC-001 replaced by TC-011.", high_water.markdown)
        first, second = changed.split("## TC-002", 1)
        self.assertNotIn("**Business UAT:**", first)
        self.assertIn(view, second)

    def test_approved_projection_is_read_without_a_provider(self):
        view = json.dumps(
            {
                "scenario": "Submit an order",
                "steps": ["Submit the form"],
                "expected_result": "A confirmation appears",
            }
        )
        baseline = BASELINE.replace(
            "## TC-001 · Submit an order\n",
            (
                "## TC-001 · Submit an order\n- **Audience:** business\n"
                f"- **Business workflow:** Order entry\n- **Business UAT:** {view}\n"
            ),
        ).replace(
            "## TC-002 · Inspect database constraints\n",
            ("## TC-002 · Inspect database constraints\n- **Audience:** technical\n"),
        )
        with TemporaryDirectory() as directory:
            self.assertIsNone(read_business_uat_scope(BASELINE, Path(directory)))
            prepared = read_business_uat_scope(baseline, Path(directory))
        self.assertEqual(prepared.cases[0].business_steps, ["Submit the form"])
        self.assertEqual(prepared.cases[1].audience, "technical")

    async def test_legacy_selection_is_model_driven_validated_and_cached(self):
        invalid = UATScope(cases=[scope().cases[0], scope().cases[0]])
        provider = SimpleNamespace(
            generate=AsyncMock(
                side_effect=[
                    _agent_result(invalid, "invalid"),
                    _agent_result(scope(), "classified"),
                ]
            )
        )
        with (
            TemporaryDirectory() as directory,
            patch(
                "core.v1.services.build.business_uat.review_artifact",
                new_callable=AsyncMock,
            ) as review,
        ):
            for _ in range(2):
                selected = await business_uat_scope(
                    BASELINE, provider=provider, cache_root=Path(directory)
                )
                self.assertEqual(selected, scope())
        self.assertEqual(provider.generate.await_count, 2)
        review.assert_awaited_once()
        retry = provider.generate.call_args.args[0]
        self.assertNotIn("every original case exactly once", retry.system_instruction)
        self.assertEqual(retry.messages[-1].role, "user")
        correction = retry.messages[-1].text
        self.assertIn("every original case exactly once", correction)

    async def test_approved_classification_still_projects_mixed_technical_wording(self):
        baseline = BASELINE.replace(
            "## TC-001 · Submit an order\n",
            "## TC-001 · Submit an order\n- **Audience:** business\n"
            "- **Business workflow:** Order entry\n",
        ).replace(
            "## TC-002 · Inspect database constraints\n",
            "## TC-002 · Inspect database constraints\n- **Audience:** technical\n",
        )
        baseline = baseline.replace(
            "The order confirmation is displayed",
            "The order confirmation is displayed and its database row is committed",
        )
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result(scope(), "business-view"))
        )
        with (
            TemporaryDirectory() as directory,
            patch(
                "core.v1.services.build.business_uat.review_artifact",
                new_callable=AsyncMock,
            ) as review,
        ):
            selected = await business_uat_scope(
                baseline, provider=provider, cache_root=Path(directory)
            )
        self.assertEqual(
            [case.audience for case in selected.cases], ["business", "technical"]
        )
        provider.generate.assert_awaited_once()
        review.assert_awaited_once()
        self.assertEqual(
            selected.cases[0].business_expected_result,
            "The order confirmation is displayed",
        )

    async def test_unprojectable_approved_business_case_is_not_exported(self):
        """Report the specific unresolved approved case and cache no projection."""
        baseline = BASELINE.replace(
            "## TC-002 · Inspect database constraints\n",
            "## TC-002 · Inspect database constraints\n- **Audience:** business\n"
            "- **Business workflow:** Database review\n",
        )
        draft = scope()
        draft.cases[1] = UATCaseScope(
            test_id="TC-002",
            audience="business",
            workflow="Database review",
            reason="The approved case only calls for direct database inspection.",
        )
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result(draft, "unprojectable"))
        )
        with TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(ConflictError, "TC-002"):
                await business_uat_scope(baseline, provider=provider, cache_root=root)
            self.assertIsNone(read_business_uat_scope(baseline, root))

    async def test_business_export_excludes_technical_but_preserves_evidence(self):
        suite = verification()
        suite.cases.append(
            suite.cases[0].model_copy(
                update={"test_id": "TC-002", "test_name": "test_database_constraint"}
            )
        )
        bundle = SimpleNamespace(
            verification=suite,
            checks=[SimpleNamespace(test_reports={})],
            task_results=[],
            deferred_cases=[],
        )
        business = list(
            csv.DictReader(StringIO(uat_csv(bundle, BASELINE, scope=scope())))
        )
        self.assertEqual([row["Test ID"] for row in business], ["TC-001"])
        self.assertEqual(business[0]["Business UAT"], "not_run")
        self.assertEqual(business[0]["Workflow"], "Order entry")
        self.assertEqual(business[0]["Scenario"], "Submit an order")
        self.assertNotIn("Tasks", business[0])
        technical = list(
            csv.DictReader(StringIO(case_csv(bundle, BASELINE, scope=None)))
        )
        self.assertEqual([row["Test ID"] for row in technical], ["TC-001", "TC-002"])
        self.assertTrue(all(row["Automated result"] == "not_run" for row in technical))
        with self.assertRaises(ValueError):
            uat_csv(bundle, BASELINE, scope=UATScope(cases=[scope().cases[0]]))
        technical_only = UATScope(
            cases=[
                UATCaseScope(
                    test_id=case.test_id,
                    audience="technical",
                    workflow=None,
                    reason="Technical-only scope",
                )
                for case in scope().cases
            ]
        )
        self.assertEqual(
            list(
                csv.DictReader(
                    StringIO(uat_csv(bundle, BASELINE, scope=technical_only))
                )
            ),
            [],
        )
