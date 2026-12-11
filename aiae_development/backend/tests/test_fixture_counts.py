"""Exercise exact fixture counts across shared test data, before model review."""

import unittest

from core.v1.services.delivery_stages.schemas import FixtureCount, SyntheticDataset
from core.v1.services.delivery_stages.validation import validate_fixture_coverage
from utils.v1.errors import ProviderUnavailableError


class FixtureCountTests(unittest.TestCase):
    def setUp(self):
        self.case = "Two tasks belong to Pat, including one overdue task."
        self.cases = {"TC-001": self.case, "TC-002": "A separate user's task."}
        scope = {"column": "owner", "operator": "eq", "value": "Pat"}
        earlier = {"column": "due", "operator": "lt", "value": "2026-12-10T12:00:00Z"}
        self.data = SyntheticDataset.model_validate(
            {
                "title": "Tasks",
                "tables": [
                    {
                        "entity_id": "task",
                        "columns": ["owner", "due"],
                        "rows": [
                            ["Pat", "2026-12-10T12:59:59+01:00"],
                            ["Pat", "2026-12-10T13:00:00+01:00"],
                            ["Jo", None],
                        ],
                        "record_count_rationale": "Two separate user cohorts.",
                    }
                ],
                "scenario_coverage": [
                    {
                        "test_id": "TC-001",
                        "rows": [{"entity_id": "task", "row": 1}],
                        "count_checks": [
                            {
                                "entity_id": "task",
                                "evidence_quote": self.case,
                                "filters": [scope],
                                "expected": 2,
                            },
                            {
                                "entity_id": "task",
                                "evidence_quote": self.case,
                                "filters": [scope, earlier],
                                "expected": 1,
                            },
                        ],
                    },
                    {"test_id": "TC-002", "rows": [{"entity_id": "task", "row": 3}]},
                ],
                "limitations": [],
            }
        )

    def test_full_table_counts_and_exclusive_timestamp_boundary(self):
        validate_fixture_coverage(self.data, self.cases)
        self.data.tables[0].rows[2] = ["Pat", "2026-12-09T19:00:00Z"]
        with self.assertRaises(ProviderUnavailableError) as caught:
            validate_fixture_coverage(self.data, self.cases)
        self.assertIn("expected 2, found 3", caught.exception.detail)
        self.assertIn("expected 1, found 2", caught.exception.detail)
        self.assertIn("[1, 3]", caught.exception.detail)

    def test_isolated_cases_count_only_their_explicit_seed_rows(self):
        case = self.data.scenario_coverage[0]
        case.seed_mode = "isolated"
        case.count_checks = [
            FixtureCount(
                evidence_quote=self.case,
                entity_id="task",
                filters=[],
                expected=1,
            )
        ]
        validate_fixture_coverage(self.data, self.cases)
        case.seed_mode = "shared"
        with self.assertRaises(ProviderUnavailableError) as caught:
            validate_fixture_coverage(self.data, self.cases)
        self.assertIn("expected 1, found 3", caught.exception.detail)

    def test_isolation_does_not_make_an_incorrect_count_pass(self):
        case = self.data.scenario_coverage[0]
        case.seed_mode = "isolated"
        case.count_checks[0].expected = 2
        with self.assertRaises(ProviderUnavailableError) as caught:
            validate_fixture_coverage(self.data, self.cases)
        self.assertIn("expected 2, found 1", caught.exception.detail)

    def test_count_with_both_ends_of_an_approved_time_window(self):
        quote = (
            "One item is due in the next 24 hours, including now and excluding the end."
        )
        scope, start = self.data.scenario_coverage[0].count_checks[1].filters
        start.operator = "ge"
        end = start.model_copy(
            update={"operator": "lt", "value": "2026-12-11T12:00:00Z"}
        )
        check = FixtureCount(
            evidence_quote=quote,
            entity_id="task",
            filters=[scope, start, end],
            expected=1,
        )
        self.data.scenario_coverage = self.data.scenario_coverage[:1]
        self.data.scenario_coverage[0].count_checks = [check]
        self.data.tables[0].rows += [
            ["Pat", "2026-12-11T13:00:00+01:00"],  # At the end of the window.
            ["Pat", None],
            ["Jo", "2026-12-10T16:00:00Z"],
        ]
        validate_fixture_coverage(self.data, {"TC-001": quote})
        self.data.tables[0].rows[3][1] = "2026-12-11T12:59:59+01:00"
        with self.assertRaises(ProviderUnavailableError) as caught:
            validate_fixture_coverage(self.data, {"TC-001": quote})
        self.assertIn("expected 1, found 2", caught.exception.detail)

    def test_date_checks_ignore_malformed_negative_inputs_outside_the_scope(self):
        check = self.data.scenario_coverage[0].count_checks[1]
        check.filters.reverse()
        self.data.tables[0].rows[2][1] = "invalid date"
        validate_fixture_coverage(self.data, self.cases)
        self.data.tables[0].rows[1][1] = "invalid date"
        with self.assertRaises(ProviderUnavailableError) as caught:
            validate_fixture_coverage(self.data, self.cases)
        self.assertIn(
            "comparable numbers or timezone-consistent ISO dates",
            caught.exception.detail,
        )

    def test_missing_approved_time_window_can_block_case_without_fabricated_counts(
        self,
    ):
        cases = {
            "TC-001": "- **Preconditions:**\n- 2 tasks comprising 1 active task "
            "and 1 task due soon."
        }
        self.data.scenario_coverage = self.data.scenario_coverage[:1]
        coverage = self.data.scenario_coverage[0]
        coverage.disposition = "blocked"
        coverage.reason = "The approved requirements leave the due-soon window open."
        coverage.rows = []
        coverage.count_checks = []
        validate_fixture_coverage(self.data, cases)

    def test_count_claims_must_reference_real_case_table_and_columns(self):
        check = self.data.scenario_coverage[0].count_checks[0]
        for obj, field, value, message in (
            (check, "evidence_quote", self.cases["TC-002"], "exact prerequisite"),
            (check, "entity_id", "unapproved", "unknown entity"),
            (check.filters[0], "column", "hidden", "approved column names"),
        ):
            with self.subTest(field=field):
                old = getattr(obj, field)
                setattr(obj, field, value)
                with self.assertRaises(ProviderUnavailableError) as caught:
                    validate_fixture_coverage(self.data, self.cases)
                self.assertIn(message, caught.exception.detail)
                setattr(obj, field, old)

    def test_total_matches_but_status_breakdown_is_wrong(self):
        prerequisite = (
            "The user has access permissions to 10 tasks comprising 4 active tasks, "
            "3 completed tasks, 2 overdue tasks, and 1 task due soon."
        )
        cases = {"TC-001": f"- **Preconditions:**\n- {prerequisite}\n- **Steps:**\n"}
        self.data.scenario_coverage = self.data.scenario_coverage[:1]
        coverage = self.data.scenario_coverage[0]
        scope = [{"column": "owner", "operator": "eq", "value": "Pat"}]
        table = self.data.tables[0]
        table.columns = ["owner", "state"]
        table.rows = (
            [["Pat", "active"]] * 4
            + [["Pat", "completed"]] * 3
            + [["Pat", "overdue"]] * 3
        )
        coverage.count_checks = [
            FixtureCount(
                entity_id="task",
                evidence_quote=prerequisite,
                expected=10,
                filters=scope,
            )
        ]
        with self.assertRaises(ProviderUnavailableError) as missing:
            validate_fixture_coverage(self.data, cases)
        self.assertIn("2 overdue tasks, 1 task due soon", missing.exception.detail)
        for value, count, quote in (
            ("active", 4, "4 active tasks"),
            ("completed", 3, "3 completed tasks"),
            ("overdue", 2, "2 overdue tasks"),
            ("due soon", 1, "1 task due soon"),
        ):
            coverage.count_checks.append(
                FixtureCount(
                    entity_id="task",
                    evidence_quote=quote,
                    expected=count,
                    filters=[
                        *scope,
                        {"column": "state", "operator": "eq", "value": value},
                    ],
                )
            )
        with self.assertRaises(ProviderUnavailableError) as mismatch:
            validate_fixture_coverage(self.data, cases)
        self.assertIn("expected 2, found 3", mismatch.exception.detail)
        self.assertIn("expected 1, found 0", mismatch.exception.detail)
        table.rows[-1] = ["Pat", "due soon"]
        validate_fixture_coverage(self.data, cases)

    def test_independent_subsets_with_equal_counts_need_distinct_filters(self):
        quote = "2 parcels consisting of 1 sent parcel and 1 held parcel"
        self.data.scenario_coverage = self.data.scenario_coverage[:1]
        coverage = self.data.scenario_coverage[0]
        parent, child = coverage.count_checks
        parent.evidence_quote = child.evidence_quote = quote
        coverage.count_checks.append(child.model_copy())
        cases = {"TC-001": f"- **Preconditions:**\n- {quote}."}
        with self.assertRaises(ProviderUnavailableError) as missing:
            validate_fixture_coverage(self.data, cases)
        self.assertIn("1 held parcel", missing.exception.detail)
        # A breakdown only in the expected result does not require seeding.
        coverage.count_checks = []
        cases = {
            "TC-001": (
                "- **Preconditions:**\n- A user exists.\n"
                f"- **Expected result:** {quote}."
            )
        }
        validate_fixture_coverage(self.data, cases)

    def test_optional_examples_and_capacity_are_not_exact_seed_counts(self):
        coverage = self.data.scenario_coverage[0]
        self.data.scenario_coverage = [coverage]
        coverage.count_checks = []
        enumeration = "2 parcels comprising 1 sent parcel and 1 held parcel"
        for prefix in ("The warehouse can hold up to ", "For example, staff may seed "):
            with self.subTest(prefix=prefix):
                cases = {"TC-001": f"- **Preconditions:**\n- {prefix}{enumeration}."}
                validate_fixture_coverage(self.data, cases)
        cases = {"TC-001": f"- **Preconditions:**\n- {enumeration}."}
        with self.assertRaises(ProviderUnavailableError) as caught:
            validate_fixture_coverage(self.data, cases)
        self.assertIn("scoped count check for '2 parcels'", caught.exception.detail)

    def test_mixed_full_and_partial_quotes_allow_each_valid_breakdown(self):
        quote = "2 parcels consisting of 1 sent parcel and 1 held parcel"
        coverage = self.data.scenario_coverage[0]
        self.data.scenario_coverage = [coverage]
        parent, held = coverage.count_checks
        parent.evidence_quote = held.evidence_quote = quote
        scope, due = held.filters
        sent = held.model_copy(
            update={
                "evidence_quote": "1 sent parcel",
                "filters": [scope, due.model_copy(update={"operator": "ge"})],
            }
        )
        coverage.count_checks.append(sent)
        cases = {"TC-001": f"- **Preconditions:**\n- {quote}."}
        validate_fixture_coverage(self.data, cases)
