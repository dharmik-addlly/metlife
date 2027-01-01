"""Exercise architecture references and actual ER-bound uploaded dataset values."""

import asyncio
import hashlib
import io
import json
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from openpyxl import Workbook
from pwdlib import PasswordHash

from core.v1.services.agents.runtime.contracts import (
    AIRequest,
    AISource,
    request_digest,
)
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
)
from core.v1.services.agents.runtime.quality_review_models import ReviewCoveragePatch
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.delivery_stages.fixture_auth import (
    build_snapshot_cases,
    prepare_fixture_auth,
    seed_account_cases,
)
from core.v1.services.delivery_stages.fixture_groups import (
    FixtureDirectory,
    FixtureSetups,
    _table_evidence,
    draft_case_setups,
    draft_catalog_groups,
    fixture_groups,
    merge_fixture_groups,
    repair_fixture_groups,
)
from core.v1.services.delivery_stages.fixture_links import fixture_link_warnings
from core.v1.services.delivery_stages.fixture_repair import (
    FixtureCatalogDraft,
    FixtureSeedDraft,
    InvalidFixtureRevisionError,
    SyntheticDatasetRevision,
    apply_fixture_revision,
    fixture_errors,
    fixture_generation_request,
    fixture_review_targets,
    fixture_revision_request,
    include_isolated_fixture_parents,
    normalize_fixture_blanks,
    predictable_fixture,
    reconcile_isolated_fixture_counts,
)
from core.v1.services.delivery_stages.fixture_review import (
    EarlyFixtureReviews,
    FixtureRejection,
    _boundary_inputs,
    review_fixture_batches,
)
from core.v1.services.delivery_stages.importing import import_report
from core.v1.services.delivery_stages.schemas import (
    ArchitectureCoverage,
    ArchitectureEvidence,
    ArchitectureOmission,
    ArchitectureStackItem,
    CaseFixture,
    FixtureCount,
    FixtureFilter,
    FixtureRead,
    FixtureRow,
    SyntheticDataset,
    SyntheticTable,
)
from core.v1.services.delivery_stages.validation import (
    approved_fixture_totals,
    valid_type,
    validate_architecture,
    validate_dataset,
    validate_fixture_coverage,
)
from core.v1.services.prototype.draft_cache import reviewed_draft
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.delivery_stage_results import (
    architecture,
    azure_architecture,
    dataset,
    er_model,
)
from utils.v1.errors import ProviderUnavailableError


class DeliveryStageTests(unittest.TestCase):
    def test_predictable_empty_setup_uses_only_the_approved_literals(self):
        model = er_model()
        body = (
            "## TC-001 · Enter code\n- **Preconditions:**\n- The database is empty."
            "\n- **Steps:**\n1. Enter 'sample-22' in code."
            "\n- **Expected result:** Saved."
        )
        seed = predictable_fixture(model, {"TC-001": body}, {})
        self.assertTrue(validate_dataset(seed, model)["ok"])
        validate_fixture_coverage(seed, {"TC-001": body})
        self.assertEqual(
            seed.scenario_coverage[0].execution_input, "Enter 'sample-22' in code."
        )
        self.assertEqual(seed.scenario_coverage[0].seed_mode, "isolated")
        self.assertTrue(all(not table.rows for table in seed.tables))
        self.assertIsNone(
            predictable_fixture(
                model, {"TC-001": body.replace("is empty.", "has users.")}, {}
            )
        )

    def test_unambiguous_counts_share_an_exact_catalog_with_isolated_seeds(self):
        model = er_model()
        users = model.entities[0].model_copy(
            update={"fields": [model.entities[0].fields[0]]}
        )
        model = model.model_copy(update={"entities": [users], "relationships": []})
        texts = {
            f"TC-{n:03d}": f"## TC-{n:03d} · Count\n- **Preconditions:**\n"
            f"- A total of {n} users exist in the database.\n"
            "- **Steps:**\n1. List users."
            for n in [2, 3]
        }
        totals = approved_fixture_totals(texts, {users.entity_id: users.name})
        seed = predictable_fixture(model, texts, totals)
        self.assertEqual(seed.tables[0].rows, [[1], [2], [3]])
        self.assertEqual([len(case.rows) for case in seed.scenario_coverage], [2, 3])
        validate_fixture_coverage(seed, texts, approved_totals=totals)
        self.assertTrue(validate_dataset(seed, model)["ok"])

    def test_fixture_batch_scopes_only_verified_unassigned_fields(self):
        model = er_model()
        source = AISource(
            uuid4(),
            "ER",
            "entity_relationship_design",
            "application/json",
            model.model_dump_json(),
        )
        request = AIRequest(
            "Generate", (), (source,), SyntheticDataset, "test", "v1", "low"
        )
        packed = fixture_generation_request(request).sources
        (scope,), fallback = _table_evidence(packed, model, [["ENT-001"], ["unknown"]])
        self.assertIs(fallback, packed)
        self.assertLess(len(scope.content), len(packed[0].content))
        self.assertIn("owner_id", scope.content)
        self.assertIn("Owner isolation", scope.content)
        self.assertIn("email", scope.content)
        self.assertNotIn('"name","string"', scope.content)
        self.assertFalse(scope.cacheable)
        legacy = (replace(source, content="{}"),)
        self.assertIs(_table_evidence(legacy, model, [["ENT-001"]])[0], legacy)
        model.relationships[0].to_field = "unknown"
        invalid = (replace(source, content=model.model_dump_json()),)
        self.assertIs(_table_evidence(invalid, model, [["ENT-001"]])[0], invalid)

    def test_catalog_sees_only_complete_approved_boundary_setup(self):
        source = AISource(
            uuid4(), "cases.md", "test_case_baseline", "text/markdown", "original"
        )
        case = (
            "## TC-035 · Threshold\n- **Category:** boundary\n"
            "- **Preconditions:**\n- A has 3 sends.\n- A starts at 0.2500.\n"
            "- **Steps:**\n1. Trigger the next step.\n- **Expected result:** 0.8000"
        )
        normal = case.replace("boundary", "positive")
        inputs = _boundary_inputs(source, {"TC-035": case, "TC-036": normal})
        self.assertEqual(len(inputs), 1)
        self.assertEqual(inputs[0].artifact_id, source.artifact_id)
        self.assertEqual(
            json.loads(inputs[0].content),
            {"TC-035": "- A has 3 sends.\n- A starts at 0.2500."},
        )
        self.assertEqual(source.content, "original")
        self.assertEqual(_boundary_inputs(source, {"TC-036": normal}), ())
        large = case.replace("0.2500", "例" * 3000)
        self.assertEqual(_boundary_inputs(source, {"TC-035": large}), ())

    def test_seed_account_inventory_uses_only_explicit_approved_credentials(self):
        def case(line):
            return (
                f"## TC\n- **Preconditions:**\n- {line}\n"
                "- **Steps:**\n1. Use password 'bad123'."
            )

        cases = {
            "TC-001": case(
                "Account exists with email a@example.test and a known valid password."
            ),
            "TC-002": case(
                "Account exists with email b@example.test and password 'fixture-123'."
            ),
            "TC-003": case(
                "No account exists with email c@example.test and password 'bad-1'."
            ),
        }
        self.assertEqual(seed_account_cases(cases), {"TC-002": ["b@example.test"]})

    def test_build_snapshot_excludes_any_password_precondition(self):
        data = dataset()
        cases = {
            "TC-001": "A user exists with a valid password.\n- **Steps:**\n1. Sign in.",
            "TC-002": "A user exists.\n- **Steps:**\n1. Enter a password.",
            "TC-003": "Account exists with PASSWORD 'test-123'.",
        }
        self.assertFalse(build_snapshot_cases(data, cases))
        table = data.tables[0]
        table.columns = ["email", "password_hash"]
        table.rows = [["new@example.test", "@seed-password"]]
        self.assertEqual(build_snapshot_cases(data, cases), {"TC-002"})
        self.assertFalse(seed_account_cases(cases))
        with self.assertRaises(ProviderUnavailableError):
            prepare_fixture_auth(data, cases)
        prepare_fixture_auth(data, cases, runtime_accounts={(table.entity_id, 1)})
        self.assertTrue(table.rows[0][1].startswith("$argon2id$"))

    def test_username_reference_account_gets_a_stable_non_login_verifier(self):
        data = dataset()
        data.tables[0].columns = ["user_id", "username", "password_verifier"]
        data.tables[0].rows = [[1, "historical-actor", "@reference-only"]]
        uploaded = data.model_copy(deep=True, update={"origin": "uploaded"})
        prepare_fixture_auth(uploaded, {})
        self.assertEqual(uploaded.tables[0].rows[0][2], "@reference-only")
        prepare_fixture_auth(data, {})
        verifier = data.tables[0].rows[0][2]
        self.assertTrue(verifier.startswith("$argon2id$"))
        self.assertFalse(PasswordHash.recommended().verify("@reference-only", verifier))
        prepare_fixture_auth(data, {})
        self.assertEqual(data.tables[0].rows[0][2], verifier)
        data.tables[0].rows[0][1] = "@reference-only"
        with self.assertRaises(ProviderUnavailableError):
            prepare_fixture_auth(data, {})

    def test_preview_only_derives_selected_verifiers_and_final_checks_all_accounts(
        self,
    ):
        """The last pass must still detect a missing login prerequisite."""
        from core.v1.services.delivery_stages.fixture_auth import _HASHER

        data = dataset()
        table = data.tables[0]
        table.columns = ["email", "password_hash"]
        table.rows = [
            ["first@example.test", "@seed-password"],
            ["second@example.test", "@seed-password"],
            ["history@example.test", "@reference-only"],
        ]
        data.scenario_coverage = [
            CaseFixture(
                test_id=f"TC-{i:03}",
                seed_mode="isolated",
                rows=[FixtureRow(entity_id=table.entity_id, row=i)],
            )
            for i in range(1, 4)
        ]
        cases = {
            f"TC-{i:03}": f"## TC-{i:03}\n- **Preconditions:**\n"
            f"- An account exists for {email} with password 'Seed{i}!'.\n"
            "- **Steps:**\n1. Sign in."
            for i, email in enumerate(("first@example.test", "second@example.test"), 1)
        }
        preview = data.model_copy(deep=True)
        preview.scenario_coverage.pop(1)
        verifiers = {}
        with patch.object(_HASHER, "hash", wraps=_HASHER.hash) as generated:
            prepare_fixture_auth(preview, cases, preview=True, verifiers=verifiers)
            self.assertEqual(generated.call_count, 2)
            self.assertEqual(preview.tables[0].rows[1][1], "@seed-password")
            completed = data.model_copy(deep=True)
            prepare_fixture_auth(completed, cases, verifiers=verifiers)
            self.assertEqual(generated.call_count, 3)
            self.assertEqual(completed.tables[0].rows[0], preview.tables[0].rows[0])
            self.assertEqual(completed.tables[0].rows[2], preview.tables[0].rows[2])
            self.assertNotIn("Seed1!", str(verifiers))
            self.assertNotIn("first@example.test", str(verifiers))
            with self.assertRaises(ProviderUnavailableError):
                prepare_fixture_auth(
                    data.model_copy(deep=True),
                    {"TC-001": cases["TC-001"]},
                    verifiers=verifiers,
                )

    def test_reference_account_cannot_replace_approved_sign_in(self):
        data = dataset()
        data.tables[0].columns = ["email", "password_hash"]
        data.tables[0].rows = [["first@example.test", "@reference-only"]]
        data.scenario_coverage = [
            CaseFixture(
                test_id="TC-001",
                rows=[FixtureRow(entity_id="ENT-001", row=1)],
                seed_mode="isolated",
            )
        ]
        cases = {
            "TC-001": "## TC-001\n- **Preconditions:**\n"
            "- An account exists for first@example.test with password 'Pass123!'.\n"
            "- **Steps:**\n1. Sign in."
        }
        with self.assertRaises(ProviderUnavailableError):
            prepare_fixture_auth(data, cases)

    def test_seed_uses_existing_password_and_keeps_case_clocks(self):
        data = dataset()
        data.tables[0].columns = ["email_address", "password_verifier"]
        data.tables[0].rows = [
            ["first@example.test", "@seed-password"],
            ["next@example.test", "$argon2id$invalid"],
        ]
        data.tables[1].columns = ["session_id", "session_status", "last_activity_at"]
        data.tables[1].rows = [["old", "active", "2026-04-01T00:00:00Z"]]
        data.scenario_coverage = [
            CaseFixture(
                test_id=f"TC-00{i}",
                seed_mode="isolated",
                rows=[
                    FixtureRow(entity_id="ENT-001", row=i),
                    FixtureRow(entity_id="ENT-002", row=1),
                ],
                execution_input="Use the second task." if i == 1 else "Advance clock.",
            )
            for i in (1, 2)
        ]
        cases = {
            "TC-001": "## TC-001\n- **Preconditions:**\n"
            "- An account exists (email: first@example.test, password: Sample123!) "
            "and is signed in with an active session.\n"
            "- **Steps:**\n1. Try password 'Wrong123!'.",
            "TC-002": "## TC-002\n- **Preconditions:**\n"
            "- An account exists for next@example.test with password 'Next123!'.\n"
            "- The user has an active session.\n- **Steps:**\n1. Wait.",
        }
        uploaded = data.model_copy(deep=True, update={"origin": "uploaded"})
        prepare_fixture_auth(uploaded, cases)
        self.assertEqual(uploaded.tables, data.tables)
        prepare_fixture_auth(data, cases)
        for row, password in zip(
            data.tables[0].rows, ["Sample123!", "Next123!"], strict=True
        ):
            self.assertTrue(PasswordHash.recommended().verify(password, row[1]))
        first, second = data.scenario_coverage
        self.assertIn("fresh authenticated session", first.execution_input)
        self.assertEqual(second.execution_input, "Advance clock.")
        saved = data.model_dump_json()
        prepare_fixture_auth(data, cases)
        self.assertEqual(saved, data.model_dump_json())
        first.rows.pop()
        prepare_fixture_auth(data, cases)
        self.assertEqual(first.execution_input, "Use the second task.")

    def test_seed_lists_all_unbound_rows_and_accepts_registered_preconditions(self):
        data = dataset()
        data.tables[0].columns = ["email", "password_hash"]
        data.tables[0].rows = [
            [f"person{i}@example.test", "@seed-password"] for i in range(1, 4)
        ]
        data.scenario_coverage = [
            CaseFixture(
                test_id=f"TC-00{i}",
                seed_mode="isolated",
                rows=[FixtureRow(entity_id="ENT-001", row=i)],
            )
            for i in range(1, 4)
        ]
        cases = {
            "TC-001": "## TC-001\n- **Preconditions:**\n"
            '- A local account with email "person1@example.test" and password '
            '"Example123!" is registered.\n- **Steps:**\n1. Sign in.'
        }
        with self.assertRaises(ProviderUnavailableError) as error:
            prepare_fixture_auth(data, cases)
        detail = error.exception.detail
        self.assertIn("ENT-001 row 2", detail)
        self.assertIn("ENT-001 row 3", detail)
        self.assertNotIn("ENT-001 row 1", detail)
        self.assertNotIn("Example123!", detail)
        self.assertNotIn("@example.test", detail)

    def test_mixed_seed_errors_scope_one_patch_to_all_consumers(self):
        data = dataset()
        table = data.tables[0]
        table.columns = ["email", "password_hash"]
        table.rows = [
            ["a@example.test", "@seed-password"],
            ["@reference-only", "wrong"],
            ["c@example.test", "unchanged"],
        ]
        data.scenario_coverage = [
            CaseFixture(
                test_id=f"TC-00{i}",
                seed_mode="isolated",
                rows=[FixtureRow(entity_id=table.entity_id, row=n)],
            )
            for i, n in enumerate([1, 2, 3, 1], 1)
        ]
        baseline = "".join(f"## TC-00{i}\nScenario {i}.\n" for i in range(1, 5))
        source = AISource(
            uuid4(), "cases.md", "test_case_baseline", "text/markdown", baseline
        )
        request = AIRequest(
            "Create fixtures", (), (source,), SyntheticDataset, "fixture", "v1", "low"
        )
        with self.assertRaises(ProviderUnavailableError) as error:
            prepare_fixture_auth(data, {})
        detail = error.exception.detail
        for number in (1, 2):
            self.assertIn(f"ENT-001 row {number}", detail)
        self.assertNotIn("@example.test", detail)
        patch = fixture_revision_request(request, data, [detail])
        self.assertNotIn("TC-003", patch.sources[0].content)
        self.assertNotIn("TC-003", patch.messages[-1].text)
        for key in ("TC-001", "TC-002", "TC-004"):
            self.assertIn(key, patch.sources[0].content)
            self.assertIn(key, patch.messages[-1].text)
        table.rows.append(["unused@example.test", "@seed-password"])
        with self.assertRaises(ProviderUnavailableError) as error:
            prepare_fixture_auth(data, {})
        self.assertEqual(
            fixture_revision_request(request, data, [error.exception.detail]).sources,
            request.sources,
        )

    def test_seed_marker_cannot_use_another_rows_or_action_password(self):
        data = dataset()
        data.tables[0].columns = ["email", "password_hash"]
        data.tables[0].rows = [["other@example.test", "@seed-password"]]
        cases = {
            "TC-001": "## TC-001\n- **Preconditions:**\n"
            "- An account exists for first@example.test with password 'Seed123!'.\n"
            "- **Steps:**\n1. Sign in as other@example.test with password 'Wrong123!'."
        }
        with self.assertRaises(ProviderUnavailableError) as error:
            prepare_fixture_auth(data, cases)
        self.assertNotIn("Seed123!", error.exception.detail)
        self.assertNotIn("Wrong123!", error.exception.detail)

    def test_only_generated_optional_placeholders_become_null(self):
        model = er_model()
        fields = model.entities[1].fields
        fields[1].required = fields[2].required = False
        model.relationships[0].required = False
        fields[2].data_type = "datetime"
        data = dataset()
        data.tables[1].rows[0] = ["", "", ""]
        data.tables[0].rows[0][1] = ""
        uploaded = data.model_copy(deep=True, update={"origin": "uploaded"})
        normalize_fixture_blanks(uploaded, model)
        self.assertEqual(uploaded.tables, data.tables)
        normalize_fixture_blanks(data, model)
        self.assertEqual(data.tables[1].rows[0], ["", None, None])
        self.assertEqual(data.tables[0].rows[0][1], "")
        fields[2].data_type = "string"
        data.tables[0].rows[0][0] = ""
        data.tables[1].rows[0] = [1, "", ""]
        normalize_fixture_blanks(data, model)
        self.assertEqual(data.tables[1].rows[0], [1, "", ""])

    def test_grouped_fixture_errors_keep_every_original_row(self):
        data = dataset()
        case = data.scenario_coverage[0]
        case.seed_mode = "isolated"
        case.rows = [FixtureRow(entity_id="ENT-002", row=42)]
        for row in data.tables[1].rows:
            row[2] = None
        errors = validate_dataset(data, er_model())["errors"]
        local = [err for err in errors if err.get("test_id") == case.test_id]
        self.assertTrue(local)
        self.assertEqual({err["row"] for err in local}, {42})
        grouped = json.loads(fixture_errors(errors))
        self.assertEqual(
            [e["rows"] for e in grouped if e["field"] == "name"], [list(range(1, 51))]
        )

    def test_cell_repairs_are_atomic_and_bound_to_the_exact_dataset(self):
        data = dataset()
        cell = dict(entity_id="ENT-002", row=42, column="name", value="Changed")
        revision = SyntheticDatasetRevision(
            dataset_sha256=hashlib.sha256(data.model_dump_json().encode()).hexdigest(),
            cell_edits=[cell],
        )
        updated = apply_fixture_revision(data, revision)
        self.assertEqual(updated.tables[1].rows[41], [42, 1, "Changed"])
        with self.assertRaises(ProviderUnavailableError):
            apply_fixture_revision(updated, revision)
        for edits in (
            dict(cell_edits=[cell, cell]),
            dict(cell_edits=[cell, dict(cell, column="unknown")]),
            dict(tables=[data.tables[1]]),
            dict(
                row_edits=[dict(entity_id="ENT-002", row=42, values=[42, 1, "Other"])]
            ),
        ):
            with self.subTest(edits=edits), self.assertRaises(ProviderUnavailableError):
                apply_fixture_revision(
                    data,
                    SyntheticDatasetRevision.model_validate(
                        {**revision.model_dump(), **edits}
                    ),
                )
        self.assertEqual(data, dataset())

    def test_fixture_rejects_identical_setup_for_distinct_approved_mock_outcomes(self):
        candidate = dataset()
        row = FixtureRow(entity_id="ENT-002", row=1)
        candidate.scenario_coverage = [
            CaseFixture(test_id="TC-001", rows=[row]),
            CaseFixture(test_id="TC-002", rows=[row]),
        ]
        cases = {
            "TC-001": "## TC-001\n- **Preconditions:**\n"
            "- Mock update fixture is available and configured "
            "to return success on attempt 1.\n",
            "TC-002": "## TC-002\n- **Preconditions:**\n"
            "- Mock update fixture is configured to return failure on attempt 1 "
            "and success on attempt 2.\n",
        }
        with self.assertRaises(ProviderUnavailableError) as error:
            validate_fixture_coverage(candidate, cases)
        self.assertIn(
            "TC-001, TC-002 require different mock outcomes", error.exception.detail
        )
        candidate.scenario_coverage[1].execution_input = "Fail first, then succeed."
        validate_fixture_coverage(candidate, cases)

    def linked_order(self):
        candidate = dataset()
        candidate.tables.append(
            SyntheticTable(
                entity_id="ENT-003",
                columns=["id", "owner_id", "product_id"],
                rows=[[1, 1, 1]],
                record_count_rationale="One related order fixture.",
            )
        )
        candidate.scenario_coverage = [
            CaseFixture(
                test_id="TC-001",
                rows=[
                    FixtureRow(entity_id="ENT-001", row=1),
                    FixtureRow(entity_id="ENT-002", row=1),
                ],
            )
        ]
        model = er_model()
        product = model.entities[1]
        model.entities.append(
            product.model_copy(
                update={
                    "entity_id": "ENT-003",
                    "name": "orders",
                    "purpose": "Product orders",
                    "fields": [
                        *product.fields[:2],
                        product.fields[1].model_copy(update={"name": "product_id"}),
                    ],
                }
            )
        )
        ownership = model.relationships[0]
        model.relationships.extend(
            [
                ownership.model_copy(
                    update={"relationship_id": "REL-002", "to_entity_id": "ENT-003"}
                ),
                ownership.model_copy(
                    update={
                        "relationship_id": "REL-003",
                        "from_entity_id": "ENT-002",
                        "to_entity_id": "ENT-003",
                        "to_field": "product_id",
                    }
                ),
            ]
        )
        return model, candidate

    def test_fixture_link_diagnostics_find_valid_keys_with_inconsistent_records(self):
        model, candidate = self.linked_order()
        before = candidate.model_dump()
        self.assertTrue(validate_dataset(candidate, model)["ok"])
        warnings = fixture_link_warnings(candidate, model)
        self.assertEqual(len(warnings), 2)
        self.assertIn("TC-001: selected ENT-002 row 1", warnings[0])
        self.assertIn("ENT-003 row 1 has owner_id=1", warnings[1])
        self.assertEqual(candidate.model_dump(), before)

    def test_required_child_repair_identifies_the_stale_dependent_reference(self):
        model, candidate = self.linked_order()
        model.relationships[0].to_minimum = 1
        candidate.tables[2].rows.append([2, 1, 1])
        order = FixtureRow(entity_id="ENT-003", row=2)
        case = CaseFixture(test_id="TC-005", seed_mode="isolated", rows=[order])
        candidate.scenario_coverage = [case]
        include_isolated_fixture_parents(candidate, model)
        report = validate_dataset(candidate, model)
        self.assertFalse(report["ok"])
        detail = fixture_errors(report["errors"])
        request = AIRequest("Seed", (), (), SyntheticDataset, "test", "v1", "low")
        repair = fixture_revision_request(request, candidate, [detail])
        self.assertEqual(repair.fixture_case_ids, ("TC-005",))
        feedback = repair.messages[-1].text
        self.assertIn("Required child: ENT-002.owner_id", feedback)
        self.assertIn("ENT-003 row 2 has owner_id=1", feedback)
        self.assertIn("linked ENT-002 has owner_id=2", feedback)
        self.assertNotIn("ENT-003 row 1", feedback)

        # Removing the parent alone fails because the order still selects it.
        clean_case = case.model_copy(update={"rows": [order]})
        patch = SyntheticDatasetRevision(scenario_coverage=[clean_case])
        stale = apply_fixture_revision(candidate, patch, request=repair)
        include_isolated_fixture_parents(stale, model)
        self.assertFalse(validate_dataset(stale, model)["ok"])
        patch = SyntheticDatasetRevision(
            scenario_coverage=[clean_case],
            cell_edits=[dict(entity_id="ENT-003", row=2, column="owner_id", value=2)],
        )
        repaired = apply_fixture_revision(candidate, patch, request=repair)
        include_isolated_fixture_parents(repaired, model)
        self.assertTrue(validate_dataset(repaired, model)["ok"])
        self.assertEqual(repaired.tables[2].rows[0], [1, 1, 1])

    def test_isolated_repair_identifies_every_missing_row_and_table_size(self):
        candidate = dataset()
        table = candidate.tables[0]
        size = len(table.rows)
        candidate.scenario_coverage = [
            CaseFixture(
                test_id="TC-002",
                seed_mode="isolated",
                rows=[
                    FixtureRow(entity_id=table.entity_id, row=n)
                    for n in (size + 1, size + 2)
                ],
            )
        ]
        report = validate_dataset(candidate, er_model())
        self.assertFalse(report["ok"])
        messages = json.loads(fixture_errors(report["errors"]))
        problem = next(e for e in messages if e["test_id"] == "TC-002")
        self.assertEqual(problem["table"], table.entity_id)
        self.assertEqual(problem["rows"], [size + 1, size + 2])
        self.assertIn(f"row_count={size}", problem["message"])

    def test_fixture_fresh_database_case_requires_an_empty_isolated_seed(self):
        candidate = dataset()
        case = CaseFixture(
            test_id="TC-001", rows=[], execution_input="Execute the seed routine."
        )
        candidate.scenario_coverage = [case]
        baseline = {
            "TC-001": "## TC-001\n- **Preconditions:**\n"
            "- The system database is freshly initialized and unpopulated.\n"
            "- **Steps:**\n1. Execute the seed routine.\n",
        }
        with self.assertRaises(ProviderUnavailableError) as error:
            validate_fixture_coverage(candidate, baseline)
        self.assertIn("TC-001 requires an empty isolated seed", error.exception.detail)
        case.seed_mode = "isolated"
        validate_fixture_coverage(candidate, baseline)
        case.rows = [FixtureRow(entity_id=candidate.tables[0].entity_id, row=1)]
        with self.assertRaises(ProviderUnavailableError):
            validate_fixture_coverage(candidate, baseline)

    def test_named_prepared_records_exclude_attributes_and_action_results(self):
        from core.v1.services.delivery_stages.validation import named_preconditions

        cases = (
            "## TC-001\n- **Preconditions:**\n"
            "- Two drafts are prepared for active journeys: draft-incomplete "
            "(missing unsubscribe_link) and draft-fallback (uses a template).\n"
            "- **Steps:**\n1. Create draft-new.\n"
        )
        self.assertEqual(
            named_preconditions(cases), {"draft-incomplete", "draft-fallback"}
        )

    def test_missing_input_fields_do_not_create_named_seed_records(self):
        from core.v1.services.delivery_stages.validation import named_preconditions

        text = (
            "## TC-001\n- **Preconditions:**\n"
            "- Three intake rows are prepared: one missing enquiry_id, one missing "
            "received_at, and one missing source.\n"
            "- **Steps:**\n1. Preview the invalid inputs.\n"
        )
        self.assertEqual(named_preconditions(text), set())
        validate_fixture_coverage(dataset(), {"TC-001": text})
        with_record = text.replace("one missing source", "row intake_07 missing source")
        self.assertEqual(named_preconditions(with_record), {"intake_07"})
        with self.assertRaises(ProviderUnavailableError):
            validate_fixture_coverage(dataset(), {"TC-001": with_record})

    def test_named_records_distinguish_permissions_and_session_state_from_ids(self):
        from core.v1.services.delivery_stages.validation import named_preconditions

        text = (
            "## TC-001\n- **Preconditions:**\n"
            "- Accounts exist: a Reviewer whose allow_sales permission is revoked, "
            "a Manager without approve_orders permission and a logged-in user "
            "with base_role set to Reviewer and explicit read_only permission.\n"
            "- States are prepared for separate probes: a signed-out session, "
            "a logged-out account and a disabled user.\n"
            "- **Steps:**\n1. Sign in.\n"
        )
        self.assertEqual(named_preconditions(text), set())
        validate_fixture_coverage(dataset(), {"TC-001": text})
        names = (
            "- Users exist: user2@example.test, operator_01 "
            "(member of named group group_alpha), a user called signed-out "
            "and `logged-out`.\n"
            "- Permissions exist: allow_sales, approve_orders.\n"
            "- Products exist: item_07 set to active.\n"
        )
        required = text.replace("- **Steps:**", names + "- **Steps:**")
        self.assertEqual(
            named_preconditions(required),
            {
                "user2@example.test",
                "operator_01",
                "group_alpha",
                "signed-out",
                "logged-out",
                "allow_sales",
                "approve_orders",
                "item_07",
            },
        )
        with self.assertRaises(ProviderUnavailableError):
            validate_fixture_coverage(dataset(), {"TC-001": required})

    def test_field_assignments_table_refs_and_clocks_are_not_seed_records(self):
        from core.v1.services.delivery_stages.validation import named_preconditions

        text = (
            "## TC-050\n- **Preconditions:**\n"
            "- Two leads with 0 prior email_logs rows exist: LD-OPTOUT-01 with "
            "opt_out = 1 and dnc_flag = 0, and LD-DNC-01 with primary_category = "
            "'TERM_LIFE' sent at T_NOW minus 23 hours.\n"
            "- **Steps:**\n1. Run dispatch.\n"
        )
        self.assertEqual(
            named_preconditions(text), {"LD-OPTOUT-01", "LD-DNC-01", "TERM_LIFE"}
        )
        structured = (
            "## TC-050\n"
            '- **Prerequisite records:** ["LD-OPTOUT-01", "LD-DNC-01"]\n'
            "- **Preconditions:**\n"
            "- Two leads with 0 prior email_logs rows exist: LD-OPTOUT-01 with "
            "opt_out = 1 and dnc_flag = 0, and LD-DNC-01 with primary_category = "
            "'TERM_LIFE' sent at T_NOW minus 23 hours.\n"
            "- **Steps:**\n1. Run dispatch.\n"
        )
        self.assertEqual(
            named_preconditions(structured), {"LD-OPTOUT-01", "LD-DNC-01"}
        )

    def test_fixture_revision_keeps_projection_after_invalid_patch(self):
        from core.v1.services.delivery_stages.fixture_repair import (
            fixture_revision_request,
        )

        ds = dataset()
        ds.tables[0].rows.extend(
            [list(ds.tables[0].rows[0]) for _ in range(30)]
        )
        ds.scenario_coverage.append(
            CaseFixture(
                test_id="TC-002",
                rows=[FixtureRow(entity_id=ds.tables[0].entity_id, row=2)],
                seed_mode="isolated",
                execution_input="Check second case.",
            )
        )
        req = AIRequest(
            "Seed data", (), (), SyntheticDataset, "fixture", "v1", "low"
        )
        feedback = [
            "TC-001 must seed named prerequisite records: missing_row.",
            "The fixture patch was not applied. The edit left the dataset unchanged.",
        ]
        repaired = fixture_revision_request(req, ds, feedback)
        self.assertNotIn("TC-002", repaired.messages[-1].text)
        self.assertIn("TC-001", repaired.messages[-1].text)

    def test_named_prerequisites_need_exact_selected_records(self):
        data = dataset()
        baseline = {
            "TC-001": (
                "## TC-001\n- **Preconditions:**\n"
                "- Accounts exist: user2@example.test "
                "(member of named group group_alpha).\n"
                "- Tickets exist: ticket_one (created by user2@example.test, "
                "due_date = 2026-01-10).\n- **Steps:**\n1. Check ticket_two.\n"
            )
        }
        case = data.scenario_coverage[0]
        case.seed_mode = "isolated"
        case.execution_input = "Create user2@example.test, group_alpha and ticket_one."
        data.tables[1].rows[0][2] = "ticket_one"
        data.tables[1].rows[1][2] = "group_alpha"
        case.rows = [FixtureRow(entity_id="ENT-001", row=2)]
        with self.assertRaises(ProviderUnavailableError) as rejected:
            validate_fixture_coverage(data, baseline)
        self.assertIn("group_alpha, ticket_one", rejected.exception.detail)
        self.assertNotIn("due_date", rejected.exception.detail)
        self.assertNotIn("ticket_two", rejected.exception.detail)
        case.rows.extend(FixtureRow(entity_id="ENT-002", row=i) for i in (1, 2))
        validate_fixture_coverage(data, baseline)

    def test_targeted_fixture_repair_preserves_full_baseline_for_general_findings(self):
        source = AISource(
            uuid4(),
            "cases.md",
            "test_case_baseline",
            "text/markdown",
            "## TC-001\nTest intake.\n## TC-002\nTest authorization.\n",
        )
        request = AIRequest(
            "Create fixtures", (), (source,), SyntheticDataset, "fixture", "v1", "low"
        )
        scoped = fixture_revision_request(request, dataset(), ["TC-001 needs input."])
        self.assertEqual(scoped.sources[0].content, "## TC-001\nTest intake.\n")
        general = fixture_revision_request(
            request, dataset(), ["Check database keys.\nTC-001 needs input."]
        )
        self.assertEqual(general.sources, request.sources)

    def test_isolated_fixture_edits_keep_shared_rules_and_linked_scenarios(self):
        cases = AISource(
            uuid4(),
            "cases.md",
            "test_case_baseline",
            "text/markdown",
            "TC-001: REQ-001: Intake\nTC-002: REQ-002: Reports\n",
        )
        rules = AISource(
            uuid4(),
            "rules.md",
            "requirement_baseline",
            "text/markdown",
            "# Requirement Story Baseline\n"
            + "".join(
                f"## REQ-00{i} · Item\n- **Type:** {kind}\n"
                f"### Acceptance scenarios\n- **Then:** scenario {i}\n"
                for i, kind in enumerate(("functional", "functional", "control"), 1)
            ),
        )
        request = AIRequest(
            "Create fixtures",
            (),
            (rules, cases),
            SyntheticDataset,
            "fixture",
            "v1",
            "low",
        )
        data = dataset()
        case = CaseFixture(test_id="TC-001", rows=[], seed_mode="isolated")
        data.scenario_coverage = [case]
        notes = ["TC-001 needs input."]
        changes = fixture_revision_request(request, data, notes)
        text = changes.sources[0].content
        self.assertIn("scenario 1", text)
        self.assertNotIn("scenario 2", text)
        self.assertIn("scenario 3", text)
        case.seed_mode = "shared"
        self.assertEqual(
            fixture_revision_request(request, data, notes).sources[0], rules
        )

    def test_repair_keeps_existing_case_setup_when_replacement_is_empty(self):
        candidate = dataset()
        case = CaseFixture(test_id="TC-001", rows=[], execution_input="Enter ID 'A'.")
        candidate.scenario_coverage = [case]
        revision = SyntheticDatasetRevision(
            dataset_sha256=hashlib.sha256(
                candidate.model_dump_json().encode()
            ).hexdigest(),
            scenario_coverage=[
                CaseFixture(test_id="TC-001", rows=[]),
                CaseFixture(test_id="TC-002", rows=[], execution_input="Enter ID 'B'."),
            ],
        )
        repaired = apply_fixture_revision(candidate, revision)
        self.assertEqual(
            repaired.scenario_coverage, [case, revision.scenario_coverage[1]]
        )

    def test_isolated_counts_select_existing_rows_without_changing_other_cases(self):
        candidate = dataset()
        table = candidate.tables[1]
        table.columns = ["key", "status"]
        table.rows = [[1, "Open"], [2, "Open"], [3, "Completed"]]
        quote = "The database contains 1 Open and 1 Completed."
        isolated = CaseFixture(
            test_id="TC-001",
            seed_mode="isolated",
            rows=[FixtureRow(entity_id=table.entity_id, row=i) for i in (1, 2)],
            count_checks=[
                FixtureCount(
                    evidence_quote=quote,
                    entity_id=table.entity_id,
                    expected=1,
                    filters=[
                        FixtureFilter(column="status", operator="eq", value=value)
                    ],
                )
                for value in ("Open", "Completed")
            ],
        )
        shared = isolated.model_copy(
            deep=True, update={"test_id": "TC-002", "seed_mode": "shared"}
        )
        candidate.scenario_coverage = [isolated, shared]
        approved = {
            case.test_id: f"## {case.test_id}\n- **Preconditions:**\n- {quote}\n"
            for case in (isolated, shared)
        }

        reconcile_isolated_fixture_counts(candidate, approved, {})
        self.assertEqual([row.row for row in isolated.rows], [1, 3])
        self.assertEqual([row.row for row in shared.rows], [1, 2])
        self.assertEqual(table.rows, [[1, "Open"], [2, "Open"], [3, "Completed"]])

    def test_fixture_coverage_reports_all_empty_and_missing_cases(self):
        candidate = dataset()
        candidate.scenario_coverage = [
            CaseFixture(test_id="TC-001", rows=[]),
            CaseFixture(test_id="TC-002", rows=[], execution_input=" "),
        ]
        with self.assertRaises(ProviderUnavailableError) as error:
            validate_fixture_coverage(candidate, {"TC-001", "TC-002", "TC-003"})
        for item in (
            "TC-001 needs",
            "TC-002 needs",
            "Missing fixture dispositions for TC-003",
        ):
            self.assertIn(item, error.exception.detail)

    def test_utc_timestamp_requires_an_explicit_zero_offset(self):
        for text in ("2026-01-12T03:04:05Z", "2026-01-12T03:04:05.23+00:00"):
            self.assertTrue(valid_type(text, "timestamp_utc"))
        for value in (
            "2026-01-12",
            "2026-01-12T03:04:05",
            "2026-01-12T03:04:05+05:30",
            "invalid",
            None,
        ):
            self.assertFalse(valid_type(value, "timestamp_utc"))
        self.assertTrue(valid_type("2026-01-12T03:04:05+05:30", "timestamptz"))
        self.assertFalse(valid_type("2026-01-12T03:04:05Z", "unknown_timestamp"))

    def test_structured_cells_use_json_strings_and_enforce_declared_shape(self):
        for declaration, good, bad in (
            ("object", '{"journey":"S6","events":[]}', "[]"),
            ("array", '["source-1",{"score":0.8}]', "{}"),
        ):
            with self.subTest(declaration=declaration):
                self.assertTrue(valid_type(good, declaration))
                for value in (bad, "null", '"text"', "invalid", "", None):
                    self.assertFalse(valid_type(value, declaration))
                model = er_model()
                model.entities[1].fields[2].data_type = declaration
                rows = dataset()
                for row in rows.tables[1].rows:
                    row[2] = good
                self.assertTrue(validate_dataset(rows, model)["ok"])
                rows.tables[1].rows[0][2] = bad
                self.assertFalse(validate_dataset(rows, model)["ok"])

    def test_cardinality_is_validated_without_inventing_junction_tables(self):
        model = er_model()
        model.relationships[0].cardinality = "one_to_one"
        report = validate_dataset(dataset(), model)
        self.assertTrue(any("One-to-one" in e["message"] for e in report["errors"]))
        model.relationships[0].cardinality = "many_to_many"
        report = validate_dataset(dataset(), model)
        self.assertFalse(report["ok"])
        self.assertTrue(any("junction" in e["message"] for e in report["errors"]))

    def test_multiple_csv_tables_retain_exact_values_and_validate_together(self):
        import csv
        from io import StringIO

        from core.v1.services.delivery_stages.importing import (
            check_uploaded_cases,
            parse_datasets,
        )

        source = dataset()
        files = []
        for table in source.tables:
            output = StringIO()
            writer = csv.writer(output)
            writer.writerow(table.columns)
            writer.writerows(table.rows)
            files.append((table.entity_id + ".csv", output.getvalue().encode()))
        uploaded = parse_datasets(tuple(files), er_model())
        self.assertTrue(validate_dataset(uploaded, er_model())["ok"])
        self.assertEqual(uploaded.tables[1].rows, source.tables[1].rows)
        manifest = json.dumps(
            {"scenario_coverage": [c.model_dump() for c in source.scenario_coverage]}
        ).encode()
        covered = parse_datasets(
            (*files, ("scenario-coverage.json", manifest)), er_model()
        )
        self.assertNotEqual(covered.source_sha256, uploaded.source_sha256)
        report = check_uploaded_cases(
            covered,
            er_model(),
            "## TC-001 · Enter contact",
            validate_dataset(covered, er_model()),
        )
        self.assertTrue(report["coverage_verified"])
        self.assertEqual(report["covered_case_ids"], ["TC-001"])
        with self.assertRaises(ValueError):
            parse_datasets((files[0], files[0]), er_model())

    def test_auth_crud_architecture_is_connected_and_covered(self):
        validate_architecture(architecture(), {"REQ-001"})
        broken = architecture()
        broken.views[0].edges[0].target = "invented"
        with self.assertRaises(ProviderUnavailableError):
            validate_architecture(broken, {"REQ-001"})
        with self.assertRaises(ProviderUnavailableError):
            validate_architecture(architecture(), {"REQ-001", "REQ-002"})

    def test_stack_requires_unique_technologies_and_known_components(self):
        design = architecture()
        api = ArchitectureStackItem(
            layer="backend",
            name="FastAPI",
            purpose="Serve requests",
            component_ids=["api"],
        )
        design.technology_stack = [api]
        validate_architecture(design, {"REQ-001"})
        design.technology_stack.append(api.model_copy(update={"name": "FASTAPI"}))
        with self.assertRaises(ProviderUnavailableError):
            validate_architecture(design, {"REQ-001"})
        design.technology_stack = [
            api.model_copy(update={"component_ids": ["missing"]})
        ]
        with self.assertRaises(ProviderUnavailableError):
            validate_architecture(design, {"REQ-001"})

    def test_generated_azure_services_must_connect_to_their_mapped_consumers(self):
        design = azure_architecture()
        validate_architecture(design, {"REQ-001"}, require_deployment=True)

        acr = next(
            row
            for row in design.technology_stack
            if row.name.startswith("Azure Container")
        )
        acr.component_ids = ["acr", "db"]
        with self.assertRaises(ProviderUnavailableError) as failure:
            validate_architecture(design, {"REQ-001"}, require_deployment=True)
        self.assertIn(
            "unmapped services: Azure Container Registry", failure.exception.detail
        )

    def test_deployment_override_requires_an_exact_approved_source_quote(self):
        design = architecture()
        source_id = str(uuid4())
        approved = "Run this service on the existing private hosting platform."
        design.deployment_override = ArchitectureEvidence(
            reference_id=source_id, quote=approved
        )
        validate_architecture(
            design, {"REQ-001"}, {source_id: approved}, require_deployment=True
        )

        with self.assertRaises(ProviderUnavailableError) as failure:
            validate_architecture(
                design,
                {"REQ-001"},
                {source_id: "Hosting is undecided."},
                require_deployment=True,
            )
        self.assertIn(
            "Deployment override needs an exact quote", failure.exception.detail
        )

    def test_architecture_coverage_ids_are_unambiguous_across_views(self):
        broken = architecture()
        broken.views[1].nodes[0].node_id = "api"
        with self.assertRaises(ProviderUnavailableError):
            validate_architecture(broken, {"REQ-001"})
        broken = architecture()
        broken.views[0].edges[0].label = " "
        with self.assertRaises(ProviderUnavailableError):
            validate_architecture(broken, {"REQ-001"})

    def test_architecture_design_notes_cover_requirements_without_fake_nodes(self):
        output = architecture()
        note = ArchitectureCoverage(
            requirement_id="REQ-002",
            node_ids=[],
            rationale="The handover guide is a document, not a runtime component.",
            representation="design_note",
        )
        output.coverage.append(note)
        validate_architecture(output, {"REQ-001", "REQ-002"})
        note.node_ids = ["api"]
        with self.assertRaises(ProviderUnavailableError) as failure:
            validate_architecture(output, {"REQ-001", "REQ-002"})
        self.assertIn("without node IDs", failure.exception.detail)
        note.node_ids = []
        note.representation = "diagram"
        with self.assertRaises(ProviderUnavailableError) as failure:
            validate_architecture(output, {"REQ-001", "REQ-002"})
        self.assertIn("reference real architecture nodes", failure.exception.detail)

    def test_no_ai_view_has_evidence_instead_of_a_placeholder_node(self):
        output = architecture()
        ai = output.views[1]
        ai.not_applicable = ArchitectureOmission(
            reason="The approved app only authenticates users and manages records.",
            evidence=[ArchitectureEvidence(reference_id="REQ-001")],
        )
        with self.assertRaises(ProviderUnavailableError) as failure:
            validate_architecture(output, {"REQ-001"})
        self.assertIn("Only an empty AI view", failure.exception.detail)
        ai.nodes = []
        validate_architecture(output, {"REQ-001"})
        ai.not_applicable.evidence[0].reference_id = "REQ-999"
        with self.assertRaises(ProviderUnavailableError) as failure:
            validate_architecture(output, {"REQ-001"})
        self.assertIn("cites unapproved evidence", failure.exception.detail)
        ai.not_applicable = None
        with self.assertRaises(ProviderUnavailableError) as failure:
            validate_architecture(output, {"REQ-001"})
        self.assertIn("explicit no-AI explanation", failure.exception.detail)

    def test_architecture_evidence_matches_exact_approved_inputs(self):
        artifact_id = str(uuid4())
        sources = {artifact_id: "Only the API\nmay write contact records."}
        output = architecture()
        output.views[0].nodes[0].evidence = ["REQ-999"]
        with self.assertRaises(ProviderUnavailableError) as rejected:
            validate_architecture(output, {"REQ-001"}, sources)
        self.assertIn(
            "node api cites unapproved evidence 'REQ-999'", rejected.exception.detail
        )

        output = architecture()
        edge = output.views[0].edges[0]
        for reference_id, quote, message in (
            (str(uuid4()), "the API may write", "cites unapproved evidence"),
            (artifact_id, "may write billing records", "needs an exact quote"),
            (artifact_id, None, "needs an exact quote"),
        ):
            with self.subTest(reference_id=reference_id, quote=quote):
                edge.evidence = [
                    ArchitectureEvidence(reference_id=reference_id, quote=quote)
                ]
                with self.assertRaises(ProviderUnavailableError) as rejected:
                    validate_architecture(output, {"REQ-001"}, sources)
                self.assertIn(message, rejected.exception.detail)
        edge.evidence = [
            ArchitectureEvidence(
                reference_id=artifact_id,
                quote="the API may write contact records",
            )
        ]
        validate_architecture(output, {"REQ-001"}, sources)

    def test_saved_architecture_without_structured_citations_remains_readable(self):
        output = architecture()
        saved = output.model_dump()
        for view in saved["views"]:
            for node in view["nodes"]:
                node["evidence"] = ["Legacy citation"]
                del node["status"]
            for edge in view["edges"]:
                del edge["status"], edge["evidence"]
        restored = type(output).model_validate(saved)
        self.assertEqual(restored.views[0].nodes[0].evidence, ["Legacy citation"])
        self.assertEqual(restored.views[0].edges[0].evidence, [])

    def test_auth_and_crud_rows_have_real_keys_and_measured_constraint_results(self):
        report = validate_dataset(dataset(), er_model())
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["records"], 53)
        broken = dataset()
        broken.tables[1].rows[7][1] = 999
        report = validate_dataset(broken, er_model())
        self.assertFalse(report["ok"])
        self.assertTrue(any("Foreign key" in r["message"] for r in report["errors"]))
        self.assertEqual(broken.tables[1].rows[7][1], 999)

    def test_json_upload_preserves_values_and_does_not_generate_missing_tables(self):
        raw = dataset().model_dump_json().encode()
        parsed, report = import_report(raw, "existing.json", er_model())
        self.assertTrue(report["ok"], report)
        self.assertEqual(parsed.origin, "uploaded")
        self.assertEqual(parsed.tables, dataset().tables)
        existing = dataset()
        existing.tables[1].rows = []
        empty, report = import_report(
            existing.model_dump_json().encode(), "existing.json", er_model()
        )
        self.assertTrue(report["ok"], report)
        self.assertEqual(empty.tables[1].rows, [])
        partial, report = import_report(
            b"id,email\n1,one@example.test\n", "users.csv", er_model(), "ENT-001"
        )
        self.assertFalse(report["ok"])
        self.assertEqual(len(partial.tables), 1)

    def test_relationship_minima_apply_in_both_directions(self):
        model, output = er_model(), dataset()
        relation = model.relationships[0]
        model.entities[1].fields[1].required = False
        relation.required = None
        relation.from_minimum = 1
        output.tables[1].rows[0][1] = None
        report = validate_dataset(output, model)
        self.assertFalse(report["ok"])
        self.assertTrue(
            any("non-null reference" in e["message"] for e in report["errors"])
        )
        relation.from_minimum = 0
        self.assertTrue(validate_dataset(output, model)["ok"])
        relation.to_minimum = 1
        output.tables[1].rows = []
        report = validate_dataset(output, model)
        self.assertFalse(report["ok"])
        self.assertEqual(
            sum("requires a related record" in e["message"] for e in report["errors"]),
            len(output.tables[0].rows),
        )

    def test_unresolved_relationship_is_not_an_executable_constraint(self):
        model, output = er_model(), dataset()
        output.tables[1].rows[0][1] = 999
        self.assertFalse(validate_dataset(output, model)["ok"])
        relation = model.relationships[0]
        relation.status = "proposed"
        relation.cardinality = "unknown"
        self.assertTrue(validate_dataset(output, model)["ok"])

    def test_import_normalizes_invalid_formats_and_bounds_table_rows(self):
        model = er_model()
        with self.assertRaisesRegex(ValueError, "CSV is malformed"):
            import_report(b'id,email\n"1,broken\n', "input.csv", model, "ENT-001")
        with self.assertRaisesRegex(ValueError, "Excel workbook is malformed"):
            import_report(b"invalid workbook", "input.xlsx", model)
        raw = b"id,email\n" + b"1,test@example.test\n" * 500
        output, _ = import_report(raw, "input.csv", model, "ENT-001")
        self.assertEqual(len(output.tables[0].rows), 500)
        with self.assertRaisesRegex(ValueError, "at most 500 rows"):
            import_report(raw + b"1,test@example.test\n", "input.csv", model, "ENT-001")

    def test_excel_upload_uses_all_er_tables_and_rejects_executable_formulas(self):
        book = Workbook()
        book.remove(book.active)
        for t in dataset().tables:
            sheet = book.create_sheet(t.entity_id)
            sheet.append(t.columns)
            for row in t.rows:
                sheet.append(row)
        stream = io.BytesIO()
        book.save(stream)
        parsed, report = import_report(stream.getvalue(), "existing.xlsx", er_model())
        self.assertTrue(report["ok"], report)
        self.assertEqual(parsed.tables[1].rows[0], [1, 2, "Product 1"])
        book["ENT-002"]["C2"] = "=1+1"
        stream = io.BytesIO()
        book.save(stream)
        with self.assertRaises(ValueError):
            import_report(stream.getvalue(), "existing.xlsx", er_model())

    def test_duplicate_keys_and_wrong_types_are_failed_not_silently_fixed(self):
        broken = dataset()
        broken.tables[1].rows[1][0] = 1
        broken.tables[0].rows[0][0] = True
        report = validate_dataset(broken, er_model())
        self.assertFalse(report["ok"])
        messages = [e["message"] for e in report["errors"]]
        self.assertTrue(any("Duplicate" in m for m in messages))
        self.assertTrue(any("type" in m for m in messages))


class FixtureReviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_resume_fixture_checks_clears_stale_errors_after_noop_patch(self):
        from core.v1.services.prototype.draft_cache import _resume_fixture_checks

        ds = dataset()
        stale_fk = '[{"table":"ENT-005","field":"lead_id","message":"bad"}]'
        stale_named = "TC-050 must seed named prerequisite records: opt_out."
        noop = (
            "The fixture patch was not applied. The edit left the dataset unchanged."
        )
        history = [stale_fk, stale_named, noop]
        saved = {"feedback": noop, "pending_review": False}

        async def fresh_check(_candidate):
            error = ProviderUnavailableError("provider_invalid_response")
            error.detail = "Missing fixture dispositions for TC-099."
            raise error

        _, _, detail, pending = await _resume_fixture_checks(
            ds, saved, None, fresh_check, None, lambda *_: "scope", history
        )
        self.assertFalse(pending)
        self.assertEqual(detail, "Missing fixture dispositions for TC-099.")
        self.assertEqual(history, ["Missing fixture dispositions for TC-099."])

    async def test_review_accepts_runtime_registration_without_seed_password(self):
        from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt

        self.source = replace(
            self.source,
            content=(
                "## TC-006 · Sign in\n- **Preconditions:**\n"
                "- A registered account exists for user@example.test "
                "with a known valid password.\n"
                "- **Steps:**\n1. Sign in with the registered email and password.\n"
            ),
        )
        self.ids = ["TC-006"]
        self.data.scenario_coverage = [
            CaseFixture(
                test_id="TC-006",
                seed_mode="isolated",
                rows=[],
                execution_input=(
                    "Register user@example.test with a fresh disposable password "
                    "before sign-in."
                ),
            )
        ]
        self.request = replace(
            self.request,
            sources=(self.source,),
            system_instruction=load_agent_prompt(
                AgentPromptName.SYNTHETIC_DATA_REVIEWER
            ),
        )
        await self.run_review()
        sent = self.provider.generate.await_args.args[0]
        self.assertIn(
            "runtime registration", " ".join(sent.system_instruction.lower().split())
        )
        self.assertIn("explicitly required in the seed", sent.system_instruction)
        self.assertNotIn(
            "A prerequisite about an existing record needs proof from the stored data.",
            "\n".join(m.text for m in sent.messages),
        )
        self.assertIn("execution_input", "\n".join(m.text for m in sent.messages))

    def test_setup_payload_keeps_exact_case_fields_and_unknown_text(self):
        from core.v1.services.agents.runtime.schemas import TestCaseBaselineOutput
        from core.v1.services.delivery_stages.fixture_groups import _setup_evidence
        from core.v1.services.requirements.rendering import RequirementsRenderer

        cases = TestCaseBaselineOutput(
            cases=[
                dict(
                    case_id=f"TC-{i:03d}",
                    requirement_ids=["REQ-001"],
                    scenario_ids=["REQ-001-SC-01"],
                    title=f"Case {i}",
                    category="boundary",
                    mandatory=True,
                    audience="technical",
                    business_workflow=None,
                    preconditions=["Exactly 3 records exist."],
                    steps=["Inspect the records."],
                    expected_result="Three remain.",
                )
                for i in range(1, 7)
            ]
        )
        text = RequirementsRenderer.test_cases(
            cases, {"REQ-001"}, {"REQ-001-SC-01"}
        ).markdown
        source = replace(self.source, content=text)
        packed = _setup_evidence(source)
        self.assertLess(len(packed.content), len(text))
        table = json.loads(packed.content)["evidence"]
        rows = [dict(zip(table["columns"], row, strict=True)) for row in table["rows"]]
        self.assertEqual(rows, [c.model_dump(mode="json") for c in cases.cases])
        self.assertEqual(source.content, text)
        part = replace(
            source,
            content=text.removeprefix("# Acceptance Test Case Baseline\n\n") + "\n\n",
        )
        self.assertEqual(_setup_evidence(part).content, packed.content)
        for changed in (
            text.replace(
                "- **Category:**", "- **Rule:** Extra policy\n- **Category:**"
            ),
            text.replace("Case 1", "Case 1\nCaution"),
        ):
            legacy = replace(source, content=changed)
            self.assertEqual(_setup_evidence(legacy), legacy)

    def setUp(self):
        self.data = dataset()
        self.ids = [f"TC-{i:03}" for i in range(1, 50)]
        self.data.scenario_coverage = [
            CaseFixture(
                test_id=key,
                seed_mode="isolated",
                rows=[FixtureRow(entity_id="ENT-002", row=i)],
                execution_input=f"Open the approved product number {i}.",
            )
            for i, key in enumerate(self.ids, 1)
        ]
        self.source = AISource(
            uuid4(),
            "tests.md",
            "test_case_baseline",
            "text/markdown",
            "".join(f"## {key}\nCheck the product.\n" for key in self.ids),
        )
        self.request = AIRequest(
            "Check fixtures",
            (),
            (self.source,),
            SyntheticDataset,
            "fixture",
            "v1",
            "low",
        )
        self.storage = MemoryArtifactStorage()
        self.active = self.peak = 0
        self.batches = []
        self.missing = set()
        self.provider = AsyncMock()
        self.provider.generate.side_effect = self.review

    async def review(self, request):
        self.assertIs(request.response_schema, ArtifactQualityReview)
        candidate = json.loads(
            next(
                s.content
                for s in request.sources
                if s.category == "candidate_for_review"
            )
        )
        cases = candidate["scenario_coverage"]
        self.batches.append(candidate)
        self.active += 1
        self.peak = max(self.peak, self.active)
        await asyncio.sleep(0)
        self.active -= 1
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence=f"{key}: product setup",
                    candidate_location=f"/scenario_coverage/{key}/execution_input",
                    candidate_quote=case["execution_input"]
                    if key not in self.missing
                    else None,
                    status="missing" if key in self.missing else "covered",
                    explanation="Check the selected product number.",
                )
                for key, case in cases.items()
            ],
            decision_checks=[],
            findings=[],
        )
        return _agent_result(review, "fixture review")

    async def run_review(self):
        await review_fixture_batches(
            self.provider,
            self.request,
            self.data,
            set(self.ids),
            self.storage,
            [],
            None,
        )

    async def test_setup_reviews_overlap_and_only_reuse_identical_normalized_cases(
        self,
    ):
        """Pause one writer until its sibling's review has received the exact rows."""
        from core.v1.services.delivery_stages.service import draft_dataset
        from core.v1.services.lifecycle.evidence_service import (
            ApprovedEvidence,
            PriorEvidence,
        )
        from utils.v1.enum import ArtifactClassification

        ids = self.ids[:43]
        for i, row in enumerate(self.data.tables[1].rows, 1):
            row[2] = f"item_{i}"
        baseline = replace(
            self.source,
            content="".join(
                f"## {key}\n- **Preconditions:**\n- Products exist: item_{i}.\n"
                "- **Steps:**\n1. Open the product.\n"
                for i, key in enumerate(ids, 1)
            ),
        )
        model = er_model()
        user_fields = model.entities[0].fields
        user_fields.append(
            user_fields[-1].model_copy(
                update={
                    "name": "password_hash",
                    "unique": False,
                }
            )
        )
        self.data.tables[0].columns.append("password_hash")
        for row in self.data.tables[0].rows:
            row.append("@reference-only")
        er = replace(
            self.source,
            artifact_id=uuid4(),
            category="entity_relationship_design",
            content=model.model_dump_json(),
        )
        source = replace(
            self.source,
            artifact_id=uuid4(),
            category="requirement_baseline",
            content="## REQ-001 · Products",
        )
        category = ArtifactClassification.INTERNAL
        evidence = ApprovedEvidence(
            uuid4(),
            source.artifact_id,
            uuid4(),
            "baseline",
            category,
            "initial",
            source,
            (),
            None,
            additional=tuple(
                PriorEvidence(s.artifact_id, uuid4(), "source", category, s)
                for s in (er, baseline)
            ),
        )
        catalog = FixtureCatalogDraft.model_validate(
            self.data.model_dump(exclude={"scenario_coverage"})
        )
        reviewed = asyncio.Event()
        requests = []

        async def send(req):
            if req.response_schema is FixtureCatalogDraft:
                return _agent_result(catalog, "catalog")
            self.assertIs(req.response_schema, FixtureSetups)
            names = next(
                json.loads(m.text.splitlines()[-1])
                for m in req.messages
                if m.text.splitlines()[-1].startswith('{"TC-')
            )
            self.assertEqual(set(names), set(req.fixture_case_ids))
            if "TC-043" in req.fixture_case_ids:
                await asyncio.wait_for(reviewed.wait(), 2)
            return _agent_result(
                FixtureSetups(
                    scenario_coverage=[
                        c
                        for c in self.data.scenario_coverage
                        if c.test_id in req.fixture_case_ids
                    ]
                ),
                "setups",
            )

        async def review(provider, request, candidate, **options):
            requests.append(request.fixture_case_ids)
            if "TC-001" in request.fixture_case_ids:
                self.assertEqual(len(candidate.scenario_coverage["TC-001"].rows), 2)
                reviewed.set()
            return _agent_result({}, "review")

        self.provider.generate.side_effect = send
        with patch(
            "core.v1.services.delivery_stages.fixture_review.review_artifact", review
        ):
            result = await draft_dataset(evidence, self.provider, self.storage, (), [])
        self.assertEqual([c.test_id for c in result.scenario_coverage], ids)
        self.assertEqual(len(requests), 3)
        self.assertEqual(sum(not group for group in requests), 1)
        self.assertCountEqual([case for group in requests for case in group], ids)

    async def test_changed_row_requires_a_new_review_after_overlap(self):
        """A changed cell invalidates its provisional review even with equal row IDs."""

        async def validate(candidate):
            validate_fixture_coverage(candidate, set(self.ids[:16]))
            return ()

        early = EarlyFixtureReviews(
            self.provider, self.request, self.storage, [], validate
        )
        self.addAsyncCleanup(early.aclose)
        ids = tuple(self.ids[:16])
        early.start(self.data, ids, self.data.scenario_coverage[:16], 3)
        await early.jobs[ids]
        self.data.tables[1].rows[0][2] = "Corrected product"
        await review_fixture_batches(
            self.provider,
            self.request,
            self.data,
            set(self.ids),
            self.storage,
            [],
            None,
            early=early,
        )
        self.assertEqual(len(self.batches), 4)
        self.assertEqual(
            sum("TC-001" in batch["scenario_coverage"] for batch in self.batches), 2
        )

    async def test_failed_preview_or_single_slot_keeps_the_full_review(self):
        async def fail(candidate):
            raise ProviderUnavailableError("provider_timeout")

        early = EarlyFixtureReviews(self.provider, self.request, self.storage, [], fail)
        self.addAsyncCleanup(early.aclose)
        ids = tuple(self.ids[:16])
        self.provider.concurrency_limit = 1
        early.start(self.data, ids, self.data.scenario_coverage[:16], 3)
        self.assertFalse(early.jobs)
        self.provider.concurrency_limit = 3
        early.start(self.data, ids, self.data.scenario_coverage[:16], 3)
        self.assertIsNone(await early.jobs[ids])
        await review_fixture_batches(
            self.provider,
            self.request,
            self.data,
            set(self.ids),
            self.storage,
            [],
            None,
            early=early,
        )
        self.assertEqual(len(self.batches), 3)
        self.assertCountEqual(
            [key for batch in self.batches for key in batch["scenario_coverage"]],
            self.ids,
        )

    async def test_missing_named_catalog_rows_are_added_before_review(self):
        source = replace(
            self.source,
            content=(
                "## TC-001\n- **Preconditions:**\n- Products exist: product_one.\n"
                "- **Steps:**\nOpen the product.\n## TC-002\nRead the catalog.\n"
            ),
        )
        request = replace(self.request, sources=(source,))
        seed = self.data.model_copy(update={"scenario_coverage": []})

        async def send(req):
            if req.response_schema is FixtureSetups:
                return _agent_result(
                    FixtureSetups(scenario_coverage=self.data.scenario_coverage[:2]),
                    "setups",
                )
            self.assertEqual(req.fixture_case_ids, ("TC-001",))
            return _agent_result(
                SyntheticDatasetRevision(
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
                ),
                "missing record",
            )

        self.provider.generate.side_effect = send
        result = await draft_case_setups(
            self.provider,
            request,
            seed,
            er_model(),
            {"TC-001", "TC-002"},
            [],
            self.storage,
            "fixture-test",
        )
        self.assertEqual(result.tables[1].rows[-1], [51, 1, "product_one"])
        self.assertEqual(result.scenario_coverage[1], self.data.scenario_coverage[1])
        self.assertEqual(self.provider.generate.await_count, 2)
        validate_fixture_coverage(
            result,
            {
                "TC-001": source.content.split("## TC-002")[0],
                "TC-002": "Read the catalog.",
            },
        )

    async def test_only_writers_sharing_primary_keys_receive_cross_case_hints(self):
        model = er_model()
        model.entities[1].fields[0].data_type = "string"
        for i, row in enumerate(self.data.tables[1].rows, 1):
            row[0] = f"item_{i:02}"
        seed = self.data.model_copy(update={"scenario_coverage": []})
        mentions = {
            "TC-001": "item_01 is pending and item_02 is active.",
            "TC-002": "item_02 is active.",
            "TC-049": "item_01 is approved.",
        }
        text = "".join(
            f"## {key}\n- **Preconditions:**\n- {mentions.get(key, 'None.')}\n"
            "- **Steps:**\n1. Inspect item_03.\n"
            for key in self.ids
        )
        request = replace(self.request, sources=(replace(self.source, content=text),))

        async def send(req):
            hints = [message.text for message in req.messages[:-1]]
            if set(req.fixture_case_ids) & {"TC-001", "TC-049"}:
                self.assertEqual(len(hints), 1)
                self.assertEqual(
                    json.loads(hints[0].splitlines()[-1]),
                    {"item_01": ["TC-001", "TC-049"]},
                )
            else:
                self.assertEqual(hints, [])
            rows = [
                c
                for c in self.data.scenario_coverage
                if c.test_id in req.fixture_case_ids
            ]
            return _agent_result(FixtureSetups(scenario_coverage=rows), "setups")

        self.provider.generate.side_effect = send
        result = await draft_case_setups(
            self.provider, request, seed, model, set(self.ids), [], self.storage, "test"
        )
        self.assertEqual(result, self.data)
        self.assertEqual(self.provider.generate.await_count, 3)

    async def test_revised_review_counts_one_round_and_reads_every_case(self):
        self.request = replace(self.request, recovery=True)
        await self.run_review()
        calls = [call.args[0] for call in self.provider.generate.await_args_list]
        self.assertEqual(len(calls), 3)
        self.assertEqual(sum(req.recovery for req in calls), 1)
        self.assertCountEqual(
            [key for req in calls for key in req.fixture_case_ids], self.ids
        )

    async def test_large_seed_freezes_keys_and_only_merges_assigned_tables(self):
        model = er_model()
        by_id = {t.entity_id: t for t in self.data.tables}
        keys = [e.entity_id for e in model.entities]
        request = replace(
            self.request,
            response_schema=FixtureCatalogDraft,
            fixture_case_ids=tuple(self.ids),
        )
        directory = FixtureDirectory(
            title="Products",
            limitations=[],
            tables=[
                dict(entity_id=k, test_ids=self.ids, records=["shared-identity"])
                for k in reversed(keys)
            ],
        )
        wrong_owner = False

        async def send(req):
            if req.response_schema is FixtureDirectory:
                return _agent_result(directory, "plan")
            self.assertIs(req.response_schema, FixtureCatalogDraft)
            self.assertIn("shared-identity", req.sources[0].content)
            self.active += 1
            self.peak = max(self.peak, self.active)
            await asyncio.sleep(0)
            self.active -= 1
            (key,) = (k for k in keys if json.dumps([k]) in req.messages[-1].text)
            return _agent_result(
                FixtureCatalogDraft(
                    title="Part",
                    tables=[by_id[keys[0] if wrong_owner else key]],
                    limitations=[],
                ),
                "table",
            )

        self.provider.generate.side_effect = send

        async def run():
            return await draft_catalog_groups(
                self.provider, request, model, [], self.storage, "test"
            )

        result = await run()
        self.assertGreater(self.peak, 1)
        self.assertEqual(result.tables, [by_id[k] for k in keys])
        self.assertEqual(result.scenario_coverage, [])
        wrong_owner = True
        with self.assertRaises(InvalidFixtureRevisionError):
            await run()
        wrong_owner = False
        self.provider.generate.reset_mock()
        self.assertEqual((await run()).tables, [by_id[k] for k in keys])
        self.provider.generate.assert_awaited_once()
        retry = self.provider.generate.await_args.args[0]
        self.assertIs(retry.response_schema, FixtureCatalogDraft)
        self.assertIn(json.dumps([keys[-1]]), retry.messages[-1].text)
        self.assertFalse(self.storage.values)
        directory.tables[-1].test_ids = ["TC-999"]
        with self.assertRaises(InvalidFixtureRevisionError):
            await run()

    async def test_small_tables_share_a_call_and_resume_the_same_directory(self):
        request = replace(
            self.request,
            response_schema=FixtureCatalogDraft,
            fixture_case_ids=tuple(self.ids),
        )
        plans = []
        attempts = []

        async def send(req):
            if req.response_schema is FixtureDirectory:
                plans.append(req)
                return _agent_result(
                    FixtureDirectory(
                        title="Products",
                        limitations=[],
                        tables=[
                            dict(
                                entity_id=t.entity_id, test_ids=self.ids[:5], records=[]
                            )
                            for t in self.data.tables
                        ],
                    ),
                    "plan",
                )
            attempts.append(req)
            if len(attempts) == 1:
                raise TimeoutError
            return _agent_result(
                FixtureCatalogDraft(
                    title="Products", tables=self.data.tables[::-1], limitations=[]
                ),
                "tables",
            )

        self.provider.generate.side_effect = send

        async def run():
            return await draft_catalog_groups(
                self.provider, request, er_model(), [], self.storage, "test"
            )

        with self.assertRaises(TimeoutError):
            await run()
        self.assertEqual((await run()).tables, self.data.tables)
        self.assertEqual(len(plans), 1)
        self.assertEqual(len(attempts), 2)
        self.assertFalse(self.storage.values)
        await run()
        self.assertEqual(len(plans), 2)

    async def test_partial_catalog_repair_only_generates_missing_setups(self):
        for case in self.data.scenario_coverage:
            case.rows.append(
                FixtureRow(entity_id="ENT-001", row=(case.rows[0].row % 3) + 1)
            )
        supplied = self.data.scenario_coverage[0]
        partial = self.data.model_copy(update={"scenario_coverage": [supplied]})
        sent = []

        async def generate(req):
            sent.extend(req.fixture_case_ids)
            catalog = json.loads(
                next(
                    s for s in req.sources if s.category == "fixture_catalog"
                ).content
            )
            self.assertNotIn("scenario_coverage", catalog)
            products = catalog["tables"][1]
            self.assertEqual(products["row_count"], 50)
            self.assertEqual(products["rows"]["49"], self.data.tables[1].rows[48])
            return _agent_result(
                FixtureSetups(
                    scenario_coverage=[
                        c
                        for c in self.data.scenario_coverage
                        if c.test_id in req.fixture_case_ids
                    ]
                ),
                "group",
            )

        self.provider.generate.side_effect = generate
        result = await draft_case_setups(
            self.provider,
            self.request,
            partial,
            er_model(),
            set(self.ids),
            [],
            self.storage,
            "scope",
        )
        self.assertCountEqual(sent, self.ids[1:])
        self.assertEqual(result, self.data)

    async def test_one_local_case_scope_error_retries_only_that_group(self):
        seed = self.data.model_copy(update={"scenario_coverage": []})
        calls = []

        async def send(req):
            group = req.fixture_case_ids
            calls.append(group)
            rows = [c for c in self.data.scenario_coverage if c.test_id in group]
            if "TC-001" in group and not req.recovery:
                rows[0] = self.data.scenario_coverage[-1]
            if req.recovery:
                self.assertIn("assigned case", "\n".join(m.text for m in req.messages))
            return _agent_result(FixtureSetups(scenario_coverage=rows), "setups")

        self.provider.generate.side_effect = send
        usage = []
        result = await draft_case_setups(
            self.provider,
            self.request,
            seed,
            er_model(),
            set(self.ids),
            usage,
            self.storage,
            "test",
        )
        self.assertEqual(result, self.data)
        self.assertEqual(len(calls), 4)
        self.assertEqual(sum("TC-001" in group for group in calls), 2)
        self.assertEqual(sum(item.input_token_count for item in usage), 48)
        self.assertFalse(self.storage.values)

    async def test_invalid_setup_owner_keeps_valid_siblings_for_retry(self):
        seed = self.data.model_copy(update={"scenario_coverage": []})
        calls = []
        invalid = True

        async def send(req):
            group = req.fixture_case_ids
            calls.append(group)
            rows = [c for c in self.data.scenario_coverage if c.test_id in group]
            if invalid and "TC-001" in group:
                rows[0] = self.data.scenario_coverage[-1]
            return _agent_result(FixtureSetups(scenario_coverage=rows), "setups")

        self.provider.generate.side_effect = send

        async def run():
            return await draft_case_setups(
                self.provider,
                self.request,
                seed,
                er_model(),
                set(self.ids),
                [],
                self.storage,
                "test",
            )

        with self.assertRaises(InvalidFixtureRevisionError):
            await run()
        failed = next(group for group in calls if "TC-001" in group)
        self.assertEqual(len(calls), 4)
        calls.clear()
        invalid = False
        self.assertEqual(await run(), self.data)
        self.assertEqual(calls, [failed])
        self.assertFalse(self.storage.values)

    async def test_interrupted_setups_resume_only_the_unfinished_group(self):
        seed = FixtureCatalogDraft.model_validate(
            self.data.model_copy(update={"scenario_coverage": []}).model_dump()
        )
        pending = asyncio.Event()
        seeds, groups = [], []

        async def send(req):
            if req.response_schema is FixtureCatalogDraft:
                self.assertNotIn(
                    "scenario_coverage",
                    json.dumps(req.response_schema.model_json_schema()),
                )
                seeds.append(req)
                return _agent_result(seed, "seed")
            if req.response_schema is FixtureSetups:
                group = req.fixture_case_ids
                groups.append(group)
                if "TC-049" in group and not pending.is_set():
                    pending.set()
                    await asyncio.Future()
                return _agent_result(
                    FixtureSetups(
                        scenario_coverage=[
                            c for c in self.data.scenario_coverage if c.test_id in group
                        ]
                    ),
                    "group",
                )
            return await self.review(req)

        async def generate():
            return await reviewed_draft(
                self.provider,
                self.request,
                lambda output: validate_fixture_coverage(output, set(self.ids)),
                "",
                [],
                None,
                self.storage,
                stage="synthetic_data",
                fixture_model=er_model(),
                review_request=self.request,
                required_coverage_ids=set(self.ids),
            )

        self.provider.generate.side_effect = send
        preparation = asyncio.create_task(generate())
        try:
            async with asyncio.timeout(3):
                await pending.wait()
                while (
                    sum(k.startswith("repair-groups/") for k in self.storage.values) < 2
                ):
                    await asyncio.sleep(0)
        finally:
            preparation.cancel()
            await asyncio.gather(preparation, return_exceptions=True)
        self.assertTrue(preparation.cancelled())
        self.assertEqual(await generate(), self.data)
        self.assertEqual(len(seeds), 1)
        self.assertEqual(len(groups), 4)
        self.assertIn("TC-049", groups[-1])
        self.assertEqual(len(self.batches), 3)

    async def test_large_catalog_corrects_only_bad_table_before_full_review(self):
        model = er_model()
        for i in range(50, 73):
            key = f"TC-{i:03}"
            self.ids.append(key)
            self.data.scenario_coverage.append(
                CaseFixture(
                    test_id=key,
                    seed_mode="isolated",
                    rows=[FixtureRow(entity_id="ENT-002", row=i)],
                    execution_input=f"Open the approved product number {i}.",
                )
            )
            if i > 50:
                self.data.tables[1].rows.append([i, 1, f"Product {i}"])
        self.source = replace(
            self.source,
            content="".join(f"## {key}\nCheck the product.\n" for key in self.ids),
        )
        self.request = replace(self.request, sources=(self.source,))
        for case in self.data.scenario_coverage:
            parent = self.data.tables[1].rows[case.rows[0].row - 1][1]
            case.rows.append(FixtureRow(entity_id="ENT-001", row=parent))
        for index in range(3, 7):
            key = f"ENT-{index:03}"
            model.entities.append(
                model.entities[1].model_copy(
                    update={"entity_id": key, "name": f"items_{index}"}
                )
            )
            self.data.tables.append(
                self.data.tables[1].model_copy(update={"entity_id": key})
            )
        tables = {table.entity_id: table for table in self.data.tables}
        directory = FixtureDirectory(
            title=self.data.title,
            limitations=[],
            tables=[
                dict(entity_id=key, test_ids=self.ids, records=[]) for key in tables
            ],
        )
        calls = []
        checks = []

        async def send(req):
            if req.response_schema is FixtureDirectory:
                calls.append("directory")
                return _agent_result(directory, "directory")
            if req.response_schema is FixtureCatalogDraft:
                (key,) = (k for k in tables if json.dumps([k]) in req.messages[-1].text)
                calls.append(key)
                wrong = key == "ENT-003" and not req.recovery
                return _agent_result(
                    FixtureCatalogDraft(
                        title=self.data.title,
                        limitations=[],
                        tables=[tables["ENT-001" if wrong else key]],
                    ),
                    "catalog",
                )
            if req.response_schema is FixtureSetups:
                return _agent_result(
                    FixtureSetups(
                        scenario_coverage=[
                            c
                            for c in self.data.scenario_coverage
                            if c.test_id in req.fixture_case_ids
                        ]
                    ),
                    "setups",
                )
            return await self.review(req)

        def validate(output):
            checks.append(output)
            report = validate_dataset(output, model)
            self.assertTrue(report["ok"], report["errors"])
            validate_fixture_coverage(output, set(self.ids))

        self.provider.generate.side_effect = send
        result = await reviewed_draft(
            self.provider,
            self.request,
            validate,
            "",
            [],
            None,
            self.storage,
            stage="synthetic_data",
            fixture_model=model,
            review_request=self.request,
            required_coverage_ids=set(self.ids),
        )
        self.assertEqual(result, self.data)
        self.assertEqual(checks, [self.data])
        self.assertCountEqual(calls, ["directory", *tables, "ENT-003"])
        requests = [call.args[0] for call in self.provider.generate.await_args_list]
        self.assertEqual(
            len({request_digest(req, self.provider) for req in requests}), len(requests)
        )
        self.assertCountEqual(
            [key for batch in self.batches for key in batch["scenario_coverage"]],
            self.ids,
        )
        self.assertFalse(
            any(k.startswith("repair-groups/") for k in self.storage.values)
        )

    async def test_split_generation_freezes_records_and_separates_catalog_review(self):
        model = er_model()
        schema = replace(
            self.source, category="fixture_storage_schema", content="Columns"
        )
        seed = FixtureCatalogDraft.model_validate(
            self.data.model_copy(update={"scenario_coverage": []}).model_dump()
        )
        groups = []
        catalog = []

        async def send(req):
            if req.response_schema is FixtureCatalogDraft:
                return _agent_result(seed, "seed")
            if req.response_schema is FixtureSetups:
                groups.append(req.fixture_case_ids)
                tables = json.loads(
                    next(
                        s for s in req.sources if s.category == "fixture_catalog"
                    ).content
                )["tables"]
                for table in tables:
                    count = table.pop("row_count")
                    self.assertEqual(len(table["rows"]), count)
                    table["rows"] = [table["rows"][str(i + 1)] for i in range(count)]
                self.assertEqual(tables, seed.model_dump()["tables"])
                entries = [
                    c
                    for c in self.data.scenario_coverage
                    if c.test_id in req.fixture_case_ids
                ]
                await asyncio.sleep(0)
                return _agent_result(FixtureSetups(scenario_coverage=entries), "setups")
            if req.prompt_version.endswith("-catalog"):
                catalog.append(req)
                self.assertIn("only its exact ID in evidence", req.system_instruction)
                candidate = json.loads(req.sources[-1].content)
                self.assertFalse(candidate["scenario_coverage"])
                self.assertTrue(candidate["complete_catalog"])
                return _agent_result(
                    ArtifactQualityReview(
                        coverage=[
                            dict(
                                evidence=f"CATALOG-{key} records",
                                candidate_location=f"/tables/{key}/columns/0",
                                candidate_quote=table["columns"][0],
                                status="covered",
                                explanation="Checked catalog",
                            )
                            for key, table in candidate["tables"].items()
                        ],
                        findings=[],
                        decision_checks=[],
                    ),
                    "catalog",
                )
            self.assertTrue(req.fixture_case_ids)
            return await self.review(req)

        self.provider.generate.side_effect = send
        result = await reviewed_draft(
            self.provider,
            self.request,
            lambda output: validate_fixture_coverage(output, set(self.ids)),
            "",
            [],
            None,
            self.storage,
            stage="synthetic_data",
            fixture_model=model,
            review_request=self.request,
            review_sources=lambda: (schema,),
            required_coverage_ids=set(self.ids),
        )
        self.assertEqual(result, self.data)
        self.assertEqual([len(g) for g in groups], [16, 16, 17])
        self.assertEqual(len(catalog), 1)
        self.assertEqual(len(self.batches), 3)
        self.assertFalse(any(b["complete_catalog"] for b in self.batches))

    async def test_shared_reads_follow_old_and_new_matches_and_unknown_dependencies(
        self,
    ):
        for case in self.data.scenario_coverage:
            case.seed_mode = "shared"
            case.read_scope = [
                FixtureRead(
                    entity_id="ENT-002",
                    filters=[
                        dict(
                            column="name",
                            operator="eq",
                            value=f"Product {case.rows[0].row}",
                        )
                    ],
                )
            ]
        self.data.scenario_coverage[4].read_scope = None
        self.missing = {"TC-001"}
        with self.assertRaises(QualityReviewError) as error:
            await self.run_review()
        prior = FixtureRejection(self.request, self.data, error.exception.review)
        updated = self.data.model_copy(deep=True)
        updated.tables[1].rows[1][2] = "Product 3"
        updated.tables[1].rows.append([51, 2, "Product 4"])
        scope = prior.affected_cases(self.request, updated, set(self.ids))
        self.assertEqual(
            scope.case_ids, {"TC-001", "TC-002", "TC-003", "TC-004", "TC-005"}
        )

    async def test_numeric_fixture_corrects_evidence_using_its_column_name(self):
        self.ids = ["TC-001"]
        self.source = replace(self.source, content="## TC-001\nCheck score 45.\n")
        self.request = replace(self.request, sources=(self.source,))
        self.data.scenario_coverage = [
            CaseFixture(
                test_id="TC-001",
                seed_mode="isolated",
                rows=[FixtureRow(entity_id="ENT-002", row=2)],
            )
        ]
        table = self.data.tables[1]
        table.columns = ["lead_id", "score"]
        table.rows = [[6, 40], [7, 45]]
        row = dict(
            evidence="TC-001: score 45",
            status="covered",
            candidate_location="/tables/ENT-002/columns/1",
            candidate_quote="score",
            explanation="ENT-002 row 2, column score is 45.",
        )
        self.provider.generate.side_effect = [
            _agent_result(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            row,
                            candidate_location="/tables/ENT-002/rows/2/1",
                            candidate_quote="45",
                        )
                    ],
                    decision_checks=[],
                    findings=[],
                ),
                "number-as-text",
            ),
            _agent_result(
                ReviewCoveragePatch(
                    corrections=[dict(row, coverage_index=0)], missing_coverage=[]
                ),
                "column",
            ),
        ]
        await self.run_review()
        initial, correction = [
            c.args[0] for c in self.provider.generate.await_args_list
        ]
        self.assertIn("numeric-only row", initial.system_instruction)
        self.assertIn("numeric-only row", " ".join(m.text for m in correction.messages))
        batch = json.loads(
            next(
                s.content
                for s in correction.sources
                if s.category == "candidate_for_review"
            )
        )
        self.assertEqual(
            batch["tables"]["ENT-002"],
            {"columns": ["lead_id", "score"], "rows": {"2": [7, 45]}},
        )

    async def test_fixture_locations_select_exact_setup_or_stored_cell(self):
        async def review(request):
            result = await self.review(request)
            index = next(
                m.text
                for m in request.messages
                if "Candidate field references:" in m.text
            )
            self.assertIn("directly into candidate_location", index)
            refs = json.loads(index.split("Candidate field references: ")[1])
            fields = {path: key for key, path in refs.items()}
            for row in result.output.coverage:
                if row.evidence.startswith("TC-003:"):
                    row.candidate_location = "/tables/ENT-002/rows/3/2"
                    row.candidate_quote = "Product 3"
                elif row.candidate_location in fields:
                    row.candidate_location = fields[row.candidate_location]
                    row.candidate_quote = None
            return result

        self.provider.generate.side_effect = review
        await self.run_review()
        self.assertEqual(self.provider.generate.await_count, 3)

    async def test_unloaded_record_retries_only_its_case_with_original_row_keys(self):
        patches = []
        rules = replace(self.source, category="business_rules", content="Policy")
        self.request = replace(self.request, sources=(self.source, rules))

        async def review(request):
            if request.response_schema is ReviewCoveragePatch:
                patches.append(request)
                return _agent_result(
                    ReviewCoveragePatch(
                        corrections=[
                            dict(
                                coverage_index=1,
                                evidence="TC-002: product setup",
                                status="covered",
                                candidate_location="/tables/ENT-002/rows/2/2",
                                candidate_quote="Product 2",
                                explanation="Product 2 is loaded.",
                            )
                        ],
                        missing_coverage=[],
                    ),
                    "corrected",
                )
            result = await self.review(request)
            if result.output.coverage[0].evidence.startswith("TC-001:"):
                # This quote is real and exists in the full catalog, but belongs
                # to a different isolated setup.
                row = result.output.coverage[1]
                row.candidate_location = "/tables/ENT-002/rows/1/2"
                row.candidate_quote = "Product 1"
            return result

        self.provider.generate.side_effect = review
        await self.run_review()
        await self.run_review()
        self.assertEqual(len(patches), 1)
        self.assertEqual(self.provider.generate.await_count, 4)
        sources = {s.category: s.content for s in patches[0].sources}
        self.assertNotIn("business_rules", sources)
        self.assertEqual(
            sources["test_case_baseline"], "## TC-002\nCheck the product.\n"
        )
        batch = json.loads(sources["candidate_for_review"])
        self.assertFalse(batch["complete_catalog"])
        self.assertEqual(list(batch["scenario_coverage"]), ["TC-002"])
        self.assertEqual(list(batch["tables"]["ENT-002"]["rows"]), ["2"])
        messages = "".join(m.text for m in patches[0].messages)
        self.assertNotIn("TC-001", messages)
        self.assertNotIn("/columns/", messages)
        choices = next(
            m.text for m in patches[0].messages if "permitted stored rows" in m.text
        )
        self.assertIn("/tables/ENT-002/rows/2", choices)
        self.assertNotIn("/tables/ENT-002/rows/1", choices)

    async def test_missing_verdict_retains_policy_and_full_batch(self):
        rules = replace(self.source, category="business_rules", content="Policy")
        self.request = replace(self.request, sources=(self.source, rules))
        missing = []

        async def review(request):
            if request.response_schema is ReviewCoveragePatch:
                self.assertIn(rules, request.sources)
                baseline = next(
                    s for s in request.sources if s.category == "test_case_baseline"
                )
                self.assertIn("TC-002", baseline.content)
                return _agent_result(
                    ReviewCoveragePatch(corrections=[], missing_coverage=missing),
                    "added verdict",
                )
            result = await self.review(request)
            if result.output.coverage[0].evidence.startswith("TC-001:"):
                missing.append(result.output.coverage.pop(0))
            return result

        self.provider.generate.side_effect = review
        await self.run_review()
        self.assertEqual(self.provider.generate.await_count, 4)

    async def test_named_repairs_keep_overlapping_cases_together(self):
        self.data.scenario_coverage[1].rows = self.data.scenario_coverage[0].rows
        cases = "".join(
            f"## {key}\n- **Preconditions:**\n- Products exist: sku_{i}.\n"
            for i, key in enumerate(self.ids[:3])
        )
        source = replace(self.source, content=cases)
        request = replace(self.request, sources=(source,))
        data = self.data.model_copy(
            update={"scenario_coverage": self.data.scenario_coverage[:3]}
        )
        from core.v1.services.requirements.case_baseline import case_sections

        with self.assertRaises(ProviderUnavailableError) as rejected:
            validate_fixture_coverage(data, case_sections(cases))
        groups = fixture_groups(data, [rejected.exception.detail], request)
        self.assertEqual(len(groups), 2)
        self.assertIn("TC-001", groups[0])
        self.assertIn("TC-002", groups[0])
        self.assertNotIn("TC-003", groups[0])
        self.assertIn("TC-003", groups[1])

    async def test_parallel_case_edits_keep_distinct_appended_row_references(self):
        self.missing = set(self.ids[:16])
        with self.assertRaises(QualityReviewError) as caught:
            await self.run_review()
        groups = fixture_groups(self.data, [caught.exception.detail])
        self.assertEqual([len(group.coverage) for group in groups], [8, 8])
        seen = []

        async def generate(request):
            keys = [k for k in self.ids if k in request.sources[-1].content]
            self.assertEqual(len(keys), 8)
            seen.extend(keys)
            rows = [
                dict(entity_id="ENT-002", row=51, values=[50 + len(seen), 2, keys[0]])
            ]
            fixes = [
                dict(
                    test_id=k,
                    seed_mode="isolated",
                    rows=[dict(entity_id="ENT-002", row=51)],
                )
                for k in keys
            ]
            return _agent_result(
                SyntheticDatasetRevision(row_edits=rows, scenario_coverage=fixes),
                "edit",
            )

        provider = AsyncMock()
        provider.generate.side_effect = generate
        usage = []
        result = await repair_fixture_groups(
            provider, self.request, self.data, groups, usage
        )
        self.assertEqual(set(seen), self.missing)
        self.assertEqual(len(usage), 2)
        self.assertEqual(len(self.data.tables[1].rows), 50)
        for index in (0, 8):
            row = result.scenario_coverage[index].rows[0].row
            self.assertEqual(result.tables[1].rows[row - 1][-1], self.ids[index])
        review = caught.exception.review
        review.findings[0].issue += " Also changes TC-049."
        self.assertFalse(fixture_groups(self.data, [review.model_dump_json()]))

    async def test_invalid_case_repair_retries_only_its_group(self):
        groups = ["TC-001 needs a row", "TC-002 needs a row"]
        invalid = True
        calls = []

        async def generate(req):
            (owner,) = req.fixture_case_ids
            calls.append(owner)
            target = "TC-001" if invalid else owner
            case = next(c for c in self.data.scenario_coverage if c.test_id == target)
            change = case.model_copy(update={"execution_input": "Check the product."})
            return _agent_result(
                SyntheticDatasetRevision(scenario_coverage=[change]), "edit"
            )

        provider = AsyncMock()
        provider.generate.side_effect = generate

        async def run():
            return await repair_fixture_groups(
                provider,
                self.request,
                self.data,
                groups,
                [],
                storage=self.storage,
                scope="test",
            )

        with self.assertRaises(InvalidFixtureRevisionError):
            await run()
        self.assertCountEqual(calls, ["TC-001", "TC-002", "TC-002"])
        calls.clear()
        invalid = False
        result = await run()
        self.assertEqual(calls, ["TC-002"])
        self.assertEqual(
            result.scenario_coverage[0].execution_input, "Check the product."
        )
        self.assertEqual(
            result.scenario_coverage[1].execution_input, "Check the product."
        )

    def test_targeted_repair_preserves_records_referenced_by_other_cases(self):
        self.data.scenario_coverage[1].rows = [FixtureRow(entity_id="ENT-002", row=1)]
        request = fixture_revision_request(
            self.request, self.data, ["TC-001 needs a row"]
        )
        edit = SyntheticDatasetRevision(
            cell_edits=[
                dict(entity_id="ENT-002", row=1, column="name", value="Variant")
            ]
        )
        with self.assertRaises(InvalidFixtureRevisionError) as error:
            apply_fixture_revision(self.data, edit, request=request)
        self.assertIn("belongs to another case", error.exception.detail)
        self.assertEqual(self.data.tables[1].rows[0][-1], "Product 1")
        edit = SyntheticDatasetRevision(
            row_edits=[dict(entity_id="ENT-002", row=51, values=[51, 2, "Variant"])],
            scenario_coverage=[
                self.data.scenario_coverage[0].model_copy(
                    update={"rows": [FixtureRow(entity_id="ENT-002", row=51)]}
                )
            ],
        )
        result = apply_fixture_revision(self.data, edit, request=request)
        self.assertEqual(result.tables[1].rows[0][-1], "Product 1")
        self.assertEqual(result.scenario_coverage[0].rows[0].row, 51)

    def test_parallel_case_conflicting_edits_are_atomic(self):
        request = fixture_revision_request(
            self.request, self.data, ["TC-001 needs a row"]
        )

        def part(value):
            edit = SyntheticDatasetRevision(
                cell_edits=[
                    dict(entity_id="ENT-002", row=1, column="name", value=value)
                ]
            )
            return request, {"TC-001"}, edit

        with self.assertRaises(InvalidFixtureRevisionError):
            merge_fixture_groups(self.data, [part("one"), part("two")])
        self.assertEqual(self.data.tables[1].rows[0][-1], "Product 1")

    async def test_shared_citation_retry_keeps_full_catalog_and_own_setup(self):
        self.data.scenario_coverage[0].seed_mode = "shared"
        patches = []

        async def review(request):
            if request.response_schema is ReviewCoveragePatch:
                patches.append(request)
                return _agent_result(
                    ReviewCoveragePatch(
                        corrections=[
                            dict(
                                coverage_index=0,
                                evidence="TC-001: product setup",
                                status="covered",
                                candidate_location="/tables/ENT-002/rows/50/2",
                                candidate_quote="Product 50",
                                explanation="Shared setup loads all products.",
                            )
                        ],
                        missing_coverage=[],
                    ),
                    "corrected",
                )
            result = await self.review(request)
            if result.output.coverage[0].evidence.startswith("TC-001:"):
                result.output.coverage[
                    0
                ].candidate_location = "/scenario_coverage/TC-002/execution_input"
                result.output.coverage[0].candidate_quote = "Open the approved product"
            return result

        self.provider.generate.side_effect = review
        await self.run_review()
        self.assertEqual(len(patches), 1)
        batch = json.loads(
            next(
                s.content
                for s in patches[0].sources
                if s.category == "candidate_for_review"
            )
        )
        self.assertTrue(batch["complete_catalog"])
        self.assertEqual(list(batch["scenario_coverage"]), ["TC-001"])
        self.assertEqual(len(batch["tables"]["ENT-002"]["rows"]), 50)

    def test_missing_parent_repair_is_append_only_and_keeps_full_validation(self):
        model = er_model()
        unrelated = self.data.tables[0].model_copy(
            update={"entity_id": "ENT-003", "rows": [[1, "unrelated@example.test"]]}
        )
        self.data.tables.append(unrelated)
        model.entities.append(
            model.entities[0].model_copy(
                update={"entity_id": "ENT-003", "name": "unrelated"}
            )
        )
        self.data.tables[1].rows[1][1] = 9000
        include_isolated_fixture_parents(self.data, model)
        request = replace(
            self.request,
            sources=(
                self.source,
                replace(self.source, category="requirement_baseline", content="Rules"),
                AISource(
                    uuid4(),
                    "er.json",
                    "entity_relationship_design",
                    "application/json",
                    model.model_dump_json(),
                ),
            ),
        )
        errors = validate_dataset(self.data, model)["errors"]
        self.assertEqual(errors[0]["parent_table"], "ENT-001")
        detail = fixture_errors(errors)
        repair = fixture_revision_request(request, self.data, [detail])
        self.assertNotIn("unrelated@example.test", repair.messages[-1].text)
        self.assertIn("Product 2", repair.messages[-1].text)
        self.assertIn("user1@example.test", repair.messages[-1].text)
        for change in (
            dict(entity_id="ENT-001", row=1, values=[9000, "new@example.test"]),
            dict(entity_id="ENT-003", row=2, values=[9000, "new@example.test"]),
        ):
            with self.assertRaises(ProviderUnavailableError):
                apply_fixture_revision(
                    self.data,
                    SyntheticDatasetRevision(row_edits=[change]),
                    request=repair,
                )
        updated = apply_fixture_revision(
            self.data,
            SyntheticDatasetRevision(
                row_edits=[
                    dict(entity_id="ENT-001", row=4, values=[9000, "new@example.test"])
                ]
            ),
            request=repair,
        )
        self.assertEqual(updated.tables[-1], unrelated)
        self.assertEqual(updated.tables[0].rows[-1][0], 9000)
        self.assertEqual(len(self.data.tables[0].rows), 3)
        include_isolated_fixture_parents(updated, model)
        self.assertTrue(validate_dataset(updated, model)["ok"])
        retry = fixture_revision_request(
            request, self.data, [detail, "The fixture patch was not applied. Invalid."]
        )
        self.assertIn("unrelated@example.test", retry.messages[-1].text)

    async def test_follow_up_foreign_key_repair_keeps_the_original_case_need(self):
        self.missing = {"TC-002", "TC-049"}
        with self.assertRaises(QualityReviewError) as exc:
            await self.run_review()
        review = exc.exception.review
        for finding in review.findings:
            key = finding.evidence.split(":")[0]
            finding.item_key = key
            finding.correction = f"Keep the order for {key}"
        self.data.tables[1].rows[1][1] = 9000
        detail = fixture_errors(validate_dataset(self.data, er_model())["errors"])
        self.assertIn("Required parent: ENT-001.id", detail)
        note = fixture_errors(
            [dict(table="ENT-002", field="owner_id", row=2, message="Missing parent")]
        )
        request = fixture_revision_request(
            self.request, self.data, [review.model_dump_json(), note]
        )
        prompt = request.messages[-1].text
        self.assertIn("Keep the order for TC-002", prompt)
        self.assertNotIn("Keep the order for TC-049", prompt)
        self.assertIn("Missing parent", prompt)

    def test_host_binds_patch_to_unprojected_cases_too(self):
        request = fixture_revision_request(
            self.request, self.data, ["TC-001 needs a name."]
        )
        schema = request.response_schema.model_json_schema()
        self.assertNotIn("dataset_sha256", schema["properties"])
        self.assertNotIn("TC-049", request.messages[-1].text)
        edit = SyntheticDatasetRevision(
            cell_edits=[
                dict(entity_id="ENT-002", row=1, column="name", value="Updated")
            ]
        )
        result = apply_fixture_revision(self.data, edit, request=request)
        self.assertEqual(result.tables[1].rows[0][2], "Updated")
        self.assertEqual(self.data.tables[1].rows[0][2], "Product 1")
        with self.assertRaises(ProviderUnavailableError):
            apply_fixture_revision(self.data, edit)
        with self.assertRaises(ProviderUnavailableError):
            apply_fixture_revision(
                self.data,
                edit.model_copy(update={"dataset_sha256": "0" * 64}),
                request=request,
            )
        self.data.scenario_coverage[-1].execution_input = "Another case changed"
        with self.assertRaises(ProviderUnavailableError):
            apply_fixture_revision(self.data, edit, request=request)

    async def test_verified_catalog_range_includes_shared_and_link_consumers(self):
        self.missing = {"TC-005"}
        self.data.scenario_coverage[-1].seed_mode = "shared"
        with self.assertRaises(QualityReviewError) as error:
            await self.run_review()
        review = error.exception.review
        global_issue = review.findings[0].model_copy(
            update={
                "item_key": None,
                "location": "tables.ENT-002.rows.32",
                "issue": "ENT-002 rows 32-34 have inconsistent owners.",
            }
        )
        review.findings.append(global_issue)
        expected = {"TC-005", "TC-032", "TC-033", "TC-034", "TC-049"}
        self.assertEqual(fixture_review_targets(review, self.data), expected)
        patch_request = fixture_revision_request(
            self.request, self.data, [review.model_dump_json()]
        )
        self.assertNotIn("TC-006", patch_request.messages[-1].text)
        self.assertIn("TC-049", patch_request.messages[-1].text)
        link = AISource(
            uuid4(),
            "links",
            "fixture_link_evidence",
            "application/json",
            json.dumps(
                {
                    "warnings": [
                        "ENT-002 row 9 has mismatched owners",
                        "TC-042: wrong owner",
                    ]
                }
            ),
        )
        previous = FixtureRejection(
            replace(self.request, sources=(self.source, link)), self.data, review
        )
        scope = previous.affected_cases(self.request, self.data, set(self.ids))
        self.assertTrue(scope.catalog_changed)
        self.assertEqual(scope.case_ids, expected | {"TC-009", "TC-042"})
        for issue in (
            "ENT-002 rows 31-34",
            "ENT-002 rows 32-99",
            "Defect such as TC-005",
        ):
            global_issue.issue = issue
            self.assertIsNone(
                previous.affected_cases(self.request, self.data, set(self.ids))
            )

    async def test_retry_restores_only_an_exact_review_and_rechecks_the_edited_case(
        self,
    ):
        self.missing = {"TC-015"}

        async def run():
            return await reviewed_draft(
                self.provider,
                self.request,
                lambda _: None,
                "",
                [],
                None,
                self.storage,
                stage="synthetic_data",
                initial_candidate=self.data,
                review_request=self.request,
                required_coverage_ids=set(self.ids),
                max_attempts=1,
            )

        with self.assertRaises(QualityReviewError):
            await run()
        self.assertEqual(len(self.batches), 3)
        saved = dict(self.storage.values)

        async def generate(req):
            if req.response_schema is ArtifactQualityReview:
                return await self.review(req)
            self.assertIs(req.response_schema, SyntheticDatasetRevision)
            case = self.data.scenario_coverage[14].model_copy(
                update={"execution_input": "Use the corrected product."}
            )
            return _agent_result(
                SyntheticDatasetRevision(scenario_coverage=[case]), "patch"
            )

        async def interrupt_review(req):
            if req.response_schema is ArtifactQualityReview:
                raise asyncio.CancelledError
            return await generate(req)

        self.provider.generate.side_effect = interrupt_review
        self.missing.clear()
        self.batches.clear()
        with self.assertRaises(asyncio.CancelledError):
            await run()
        # Resume the already patched dataset without repeating its generation.
        self.provider.generate.side_effect = self.review
        await run()
        self.assertEqual(
            [list(b["scenario_coverage"]) for b in self.batches], [["TC-015"]]
        )
        self.provider.generate.side_effect = generate
        self.storage.values = {
            k: v for k, v in saved.items() if k.endswith(".repair.json")
        }
        key = next(iter(self.storage.values))
        checkpoint = json.loads(self.storage.values[key])
        checkpoint["fixture_review_scope"] = "0" * 64
        self.storage.values[key] = json.dumps(checkpoint).encode()
        self.batches.clear()
        await run()
        self.assertEqual(sum(len(b["scenario_coverage"]) for b in self.batches), 49)

    async def test_resume_rechecks_obsolete_named_record_error_before_repair(self):
        stale = "TC-021 must seed named prerequisite records: enquiry_id, received_at."

        def obsolete_validator(_):
            error = ProviderUnavailableError("provider_invalid_response")
            error.detail = stale
            raise error

        async def run(check):
            return await reviewed_draft(
                self.provider,
                self.request,
                check,
                "",
                [],
                None,
                self.storage,
                stage="synthetic_data",
                initial_candidate=self.data,
                review_request=self.request,
                required_coverage_ids=set(self.ids),
                max_attempts=1,
            )

        with self.assertRaises(ProviderUnavailableError):
            await run(obsolete_validator)
        key = next(k for k in self.storage.values if k.endswith(".repair.json"))
        saved = json.loads(self.storage.values[key])
        saved.pop("fixture_validation_failed")
        self.storage.values[key] = json.dumps(saved).encode()
        self.provider.generate.assert_not_awaited()
        self.assertEqual(await run(lambda _: None), self.data)
        self.assertEqual(sum(len(b["scenario_coverage"]) for b in self.batches), 49)
        for call in self.provider.generate.await_args_list:
            self.assertNotIn(stale, str(call.args[0].messages))

    async def test_review_survives_a_structurally_invalid_patch_and_worker_retry(self):
        self.missing = {"TC-015"}

        def validate(candidate):
            if candidate.tables[1].rows[14][1] == 999:
                exc = ProviderUnavailableError("provider_invalid_response")
                exc.detail = fixture_errors(
                    [
                        dict(
                            table="ENT-002",
                            field="owner_id",
                            row=15,
                            message="Missing parent",
                        )
                    ]
                )
                raise exc

        def edit(value):
            return _agent_result(
                SyntheticDatasetRevision(
                    cell_edits=[
                        dict(
                            entity_id="ENT-002", column="owner_id", row=15, value=value
                        )
                    ]
                ),
                "edit",
            )

        async def generate(req):
            if req.response_schema is ArtifactQualityReview:
                return await self.review(req)
            self.assertIs(req.response_schema, SyntheticDatasetRevision)
            if self.missing:
                return edit(999)
            self.assertIn("Missing parent", req.messages[-1].text)
            return edit(2)

        async def run(attempts):
            return await reviewed_draft(
                self.provider,
                self.request,
                validate,
                "",
                [],
                None,
                self.storage,
                stage="synthetic_data",
                initial_candidate=self.data,
                review_request=self.request,
                required_coverage_ids=set(self.ids),
                max_attempts=attempts,
            )

        self.provider.generate.side_effect = generate
        with self.assertRaises(ProviderUnavailableError):
            await run(2)
        self.assertEqual(len(self.batches), 3)
        self.batches.clear()
        self.missing.clear()
        await run(1)
        self.assertTrue(
            any(
                "Recheck every listed defect" in msg.text
                for msg in self.provider.generate.call_args.args[0].messages
            )
        )
        self.assertEqual(
            [list(b["scenario_coverage"]) for b in self.batches], [["TC-015"]]
        )
        self.assertTrue(self.batches[0]["complete_catalog"])

    async def test_catalog_only_rejection_rechecks_its_consumers_and_changed_rows(self):
        schema = replace(self.source, category="fixture_storage_schema", content="ER")
        request = replace(self.request, sources=(self.source, schema))
        self.data.scenario_coverage[0].seed_mode = "shared"
        self.data.scenario_coverage[1].rows = [FixtureRow(entity_id="ENT-001", row=1)]
        self.data.scenario_coverage[2].execution_input = "Repeat TC-002."
        self.data.scenario_coverage[3].count_checks = [
            FixtureCount(
                entity_id="ENT-001", evidence_quote="No users", filters=[], expected=0
            )
        ]
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence=f"CATALOG-{table.entity_id}",
                    candidate_location=f"/tables/{table.entity_id}/columns/0",
                    candidate_quote=table.columns[0],
                    status="covered",
                    explanation="Checked catalog",
                )
                for table in self.data.tables
            ],
            findings=[
                dict(
                    item_key="CATALOG-ENT-001",
                    location="ENT-001 row 1, email",
                    issue="Stored address conflicts with TC-005.",
                    evidence="Address of user 1",
                    correction="Restore the assigned email.",
                    severity="material",
                    confidence="high",
                )
            ],
            decision_checks=[],
        )
        prior = FixtureRejection(request, self.data, review)
        updated = self.data.model_copy(deep=True)
        updated.tables[0].rows[0][1] = "new@example.test"
        updated.tables[1].rows[5][2] = "Edited product"
        scope = prior.affected_cases(request, updated, set(self.ids))
        self.assertIsNotNone(scope)
        self.assertTrue(scope.catalog_changed)
        self.assertEqual(scope.case_ids, set(self.ids[:6]))
        with patch(
            "core.v1.services.delivery_stages.fixture_review.review_artifact",
            new_callable=AsyncMock,
        ) as check:
            await review_fixture_batches(
                self.provider,
                request,
                updated,
                set(self.ids),
                self.storage,
                [],
                None,
                affected=scope,
                previous=prior,
            )
        self.assertEqual(check.await_count, 2)
        catalog = next(
            call
            for call in check.await_args_list
            if call.args[1].prompt_version.endswith("-catalog")
        )
        self.assertIn("Restore the assigned email.", catalog.args[1].messages[-1].text)
        self.assertTrue(catalog.args[2].complete_catalog)
        self.assertEqual(len(catalog.args[2].tables["ENT-002"].rows), 50)
        for key in (None, "CATALOG-ENT-999"):
            review.findings[0].item_key = key
            self.assertIsNone(prior.affected_cases(request, updated, set(self.ids)))
        review.findings[0].item_key = "CATALOG-ENT-001"
        review.findings[0].issue = "Unresolved conflict with ENT-002."
        self.assertIsNone(prior.affected_cases(request, updated, set(self.ids)))
        review.findings[0].issue = "Check ENT-999."
        self.assertIsNone(prior.affected_cases(request, updated, set(self.ids)))
        review.findings[0].issue = "Check ENT-001."
        review.coverage[0].status = "conflict"
        self.assertIsNone(prior.affected_cases(request, updated, set(self.ids)))
        review.coverage[0].status = "covered"
        review.coverage.pop()
        self.assertIsNone(prior.affected_cases(request, updated, set(self.ids)))

    async def test_unrelated_catalog_edits_keep_isolated_review_evidence_identical(
        self,
    ):
        for case in self.data.scenario_coverage[:39]:
            case.seed_mode = "shared"
        await self.run_review()
        self.assertEqual(len(self.batches), 3)
        self.assertCountEqual(
            [key for batch in self.batches for key in batch["scenario_coverage"]],
            self.ids,
        )
        isolated = [b for b in self.batches if not b["complete_catalog"]]
        self.assertEqual(len(isolated), 1)
        self.assertEqual(list(isolated[0]["scenario_coverage"]), self.ids[39:])
        self.assertEqual(
            list(isolated[0]["tables"]["ENT-002"]["rows"]),
            [str(i) for i in range(40, 50)],
        )

        self.batches.clear()
        self.data.tables[1].rows[0][2] = "Only shared cases can see this edit"
        await self.run_review()
        self.assertEqual(len(self.batches), 2)
        self.assertTrue(all(b["complete_catalog"] for b in self.batches))
        self.batches.clear()
        self.data.tables[1].rows[48][2] = "An isolated case selects this row"
        await self.run_review()
        self.assertEqual(len(self.batches), 3)
        self.assertCountEqual(
            [key for batch in self.batches for key in batch["scenario_coverage"]],
            self.ids,
        )

    def test_review_grouping_never_increases_calls_or_omits_cases(self):
        from core.v1.services.delivery_stages.fixture_review import (
            REVIEW_BATCH_SIZE,
            _review_groups,
        )

        cases = {case.test_id: case for case in self.data.scenario_coverage}
        for n in (1, 24, 25, 48, 49):
            for shared in range(n + 1):
                for i, key in enumerate(self.ids[:n]):
                    cases[key].seed_mode = "shared" if i < shared else "isolated"
                groups = _review_groups(self.ids[:n], cases)
                self.assertEqual(len(groups), (n - 1) // REVIEW_BATCH_SIZE + 1)
                self.assertTrue(all(0 < len(g) <= REVIEW_BATCH_SIZE for g in groups))
                self.assertEqual([key for g in groups for key in g], self.ids[:n])

    async def test_parallel_review_reuses_only_unchanged_evidence_and_rows(self):
        with patch(
            "core.v1.services.agents.runtime.concurrency.gemini_config"
        ) as config:
            config.GEMINI_EVIDENCE_MAX_CONCURRENCY = 2
            await reviewed_draft(
                self.provider,
                self.request,
                lambda _: None,
                "",
                [],
                None,
                self.storage,
                stage="synthetic_data",
                initial_candidate=self.data,
                review_request=self.request,
                required_coverage_ids=set(self.ids),
            )
        self.assertEqual(self.peak, 2)
        self.assertEqual(
            sorted(len(b["scenario_coverage"]) for b in self.batches), [16, 16, 17]
        )
        self.assertEqual(sum(b["complete_catalog"] for b in self.batches), 1)
        tail = next(b for b in self.batches if "TC-049" in b["scenario_coverage"])
        self.assertEqual(
            list(tail["tables"]["ENT-002"]["rows"]), [str(i) for i in range(33, 50)]
        )
        self.batches.clear()
        await self.run_review()
        self.assertEqual(self.batches, [])
        self.data.tables[1].rows[48][2] = "Updated product"
        await self.run_review()
        self.assertEqual(
            {next(iter(b["scenario_coverage"])) for b in self.batches},
            {"TC-001", "TC-033"},
        )
        self.batches.clear()
        self.request = replace(
            self.request,
            sources=(
                self.source,
                AISource(
                    uuid4(), "policy", "policy", "text/plain", "New approved evidence."
                ),
            ),
        )
        await self.run_review()
        self.assertEqual(len(self.batches), 3)

    async def test_balanced_review_and_one_case_patch_revalidate_whole_dataset(self):
        self.ids = self.ids[:27]
        self.data.scenario_coverage = self.data.scenario_coverage[:27]
        baseline = replace(
            self.source, content="".join(f"## {key}\nCase.\n" for key in self.ids)
        )
        request = replace(self.request, sources=(baseline,))
        self.missing = {"TC-015"}
        validated = []

        def validate(candidate):
            validated.append(len(candidate.scenario_coverage))
            include_isolated_fixture_parents(candidate, er_model())
            report = validate_dataset(candidate, er_model())
            self.assertTrue(report["ok"], report["errors"][:2])

        async def generate(req):
            if req.response_schema is ArtifactQualityReview:
                return await self.review(req)
            self.assertIs(req.response_schema, SyntheticDatasetRevision)
            self.missing.clear()
            case = self.data.scenario_coverage[14].model_copy(
                update={"execution_input": "Check the corrected product."}
            )
            return _agent_result(
                SyntheticDatasetRevision(
                    dataset_sha256=hashlib.sha256(
                        self.data.model_dump_json().encode()
                    ).hexdigest(),
                    scenario_coverage=[case],
                ),
                "patch",
            )

        self.provider.generate.side_effect = generate
        usage = []
        result = await reviewed_draft(
            self.provider,
            request,
            validate,
            "",
            usage,
            None,
            self.storage,
            stage="synthetic_data",
            initial_candidate=self.data,
            review_request=request,
            required_coverage_ids=set(self.ids),
        )
        self.assertEqual(validated, [27, 27])
        # Both original batches (including the rejection), repair and recheck.
        self.assertEqual(len(usage), 4)
        self.assertEqual(sum(item.input_token_count for item in usage), 48)
        self.assertEqual(len(result.scenario_coverage), 27)
        self.assertEqual(
            sorted(len(b["scenario_coverage"]) for b in self.batches[:2]), [13, 14]
        )
        self.assertEqual(len(self.batches), 3)
        self.assertEqual(list(self.batches[-1]["scenario_coverage"]), ["TC-015"])
        self.assertFalse(self.batches[-1]["complete_catalog"])
        self.assertEqual(list(self.batches[-1]["tables"]["ENT-002"]["rows"]), ["15"])
        self.assertIn("ENT-001", self.batches[-1]["tables"])

    async def test_isolated_repairs_trim_context_and_keep_the_full_base_digest(self):
        self.missing = {"TC-003"}
        with self.assertRaises(QualityReviewError) as exc:
            await self.run_review()
        original = replace(self.source, artifact_id=uuid4(), category="business_rules")
        request = replace(self.request, sources=(original, self.source))
        review = exc.exception.review
        for finding in review.findings:
            finding.repair_source_ids = []
        repair = fixture_revision_request(
            request, self.data, [review.model_dump_json()]
        )
        prompt = repair.messages[-1].text
        self.assertNotIn(original, repair.sources)
        self.assertIn("TC-003", prompt)
        self.assertNotIn("TC-049", prompt)
        self.assertNotIn("Product 49", prompt)
        self.assertIn("Product 3", prompt)
        self.assertIn('"row_count":50', prompt)
        self.assertIn(
            hashlib.sha256(self.data.model_dump_json().encode()).hexdigest(), prompt
        )
        review.findings[0].repair_source_ids = None
        repair = fixture_revision_request(
            request, self.data, [review.model_dump_json()]
        )
        self.assertIn(original, repair.sources)

    async def test_single_review_rejection_is_counted_once(self):
        usage = []
        source = replace(self.source, content="## TC-001\nCheck the product.\n")
        request = replace(self.request, sources=(source,))
        self.data.scenario_coverage = self.data.scenario_coverage[:1]
        rejected = QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="TC-001: product setup",
                        candidate_location="/scenario_coverage/0/execution_input",
                        status="missing",
                        explanation="Need a product.",
                    )
                ],
                findings=[],
                decision_checks=[],
            )
        )
        rejected.usage = (_agent_result(rejected.review, "rejection"),)
        with (
            patch(
                "core.v1.services.prototype.draft_cache.review_artifact",
                side_effect=rejected,
            ),
            self.assertRaises(QualityReviewError),
        ):
            await reviewed_draft(
                self.provider,
                request,
                lambda _: None,
                "",
                usage,
                None,
                self.storage,
                stage="synthetic_data",
                initial_candidate=self.data,
                review_request=request,
                required_coverage_ids={"TC-001"},
                max_attempts=1,
            )
        self.assertEqual(usage, list(rejected.usage))

    def test_series_expand_to_canonical_fixture_rows_before_checks(self):
        request = fixture_generation_request(self.request, allow_series=True)
        self.assertIs(request.response_schema, FixtureSeedDraft)
        self.assertIs(self.request.response_schema, SyntheticDataset)
        self.assertIn("{integer}", request.system_instruction)
        original = self.data.model_dump()
        table = original["tables"][1]
        table["rows"] = [[1, 1, "Special"]]
        original["series"] = [
            dict(
                entity_id=table["entity_id"],
                first=2,
                width=3,
                count=48,
                template=["{integer}", 1, "Item-{n}"],
            )
        ]
        seed = FixtureSeedDraft.model_validate(original)
        dataset = seed.materialize()
        self.assertIs(type(dataset), SyntheticDataset)
        self.assertEqual(dataset.tables[1].rows[0], [1, 1, "Special"])
        self.assertEqual(dataset.tables[1].rows[1], [2, 1, "Item-002"])
        self.assertEqual(dataset.tables[1].rows[-1], [49, 1, "Item-049"])
        self.assertEqual(dataset.scenario_coverage, self.data.scenario_coverage)
        self.assertEqual(len(seed.tables[1].rows), 1)
        self.assertEqual(seed.materialize(), dataset)
        self.assertNotIn("series", dataset.model_dump())
        dates = {
            **original["series"][0],
            "first": 1,
            "count": 3,
            "date_start": "2028-02-28",
            "template": ["{integer}", 1, "{date}"],
        }
        dated = FixtureSeedDraft.model_validate_json(
            json.dumps({**original, "series": [dates]})
        )
        self.assertEqual(
            [row[-1] for row in dated.materialize().tables[1].rows[1:]],
            ["2028-02-28", "2028-02-29", "2028-03-01"],
        )
        for update in (
            {"count": 500},
            {"entity_id": "unknown"},
            {"template": [1]},
            {"template": [1, 1, "literal"]},
        ):
            invalid = seed.model_copy(deep=True)
            invalid.series[0] = invalid.series[0].model_copy(update=update)
            with self.assertRaises(InvalidFixtureRevisionError):
                invalid.materialize()

    async def test_walkthrough_omitted_only_from_structured_drafting(self):
        walkthrough = '- **Business UAT:** {"scenario":"Business view"}\n'
        text = (
            f"## TC-001\n{walkthrough}- **Preconditions:**\n- Account.\n"
            f"- **Steps:**\n1. Open.\n## TC-002\n{walkthrough}"
        )
        source = replace(self.source, content=text)
        request = replace(self.request, sources=(source,))
        draft = fixture_generation_request(request)
        self.assertEqual(draft.sources[0].content, text.replace(walkthrough, "", 1))
        self.assertEqual(request.sources[0].content, text)

    async def test_isolated_batches_use_normal_budget_and_shared_stays_high(self):
        self.data.scenario_coverage[0].seed_mode = "shared"
        self.data.limitations.append("Large catalog with unrelated test data")
        self.data.tables[1].rows.extend([[i, 1, str(i)] for i in range(51, 100)])
        with patch(
            "core.v1.services.delivery_stages.fixture_review.gemini_config"
        ) as cfg:
            cfg.GEMINI_THINKING_LEVEL = "medium"
            cfg.GEMINI_REVIEW_THINKING_LEVEL = "high"
            await self.run_review()
        levels = [
            call.args[0].thinking_level
            for call in self.provider.generate.await_args_list
        ]
        self.assertCountEqual(levels, ["high", "medium", "medium"])

    async def test_changed_seed_rechecks_its_consumers_and_unfixed_findings(self):
        self.data.scenario_coverage[10].rows = [FixtureRow(entity_id="ENT-002", row=2)]
        self.data.scenario_coverage[15].seed_mode = "shared"
        self.data.scenario_coverage[
            16
        ].execution_input = "Repeat TC-011 with a second account"
        self.missing = {"TC-005", "TC-040"}
        with self.assertRaises(QualityReviewError) as error:
            await self.run_review()
        previous = FixtureRejection(self.request, self.data, error.exception.review)
        updated = self.data.model_copy(deep=True)
        updated.tables[1].rows[1][2] = "Another name"
        updated.scenario_coverage[22].execution_input = "Changed input"
        required = set(self.ids)
        scope = previous.affected_cases(self.request, updated, required)
        self.assertTrue(scope.catalog_changed)
        self.assertEqual(
            scope.case_ids,
            {"TC-002", "TC-005", "TC-011", "TC-016", "TC-017", "TC-023", "TC-040"},
        )
        self.assertIsNone(
            previous.affected_cases(
                replace(self.request, prompt_version="new"), updated, required
            )
        )
        updated.limitations.append("All clocks changed")
        self.assertIsNone(previous.affected_cases(self.request, updated, required))
        updated.limitations.pop()
        previous.review.findings[0].item_key = None
        previous.review.findings[0].issue = "Global catalog conflict"
        self.assertIsNone(previous.affected_cases(self.request, updated, required))

    async def test_merge_failures_across_groups_before_repair(self):
        self.missing = {"TC-003", "TC-049"}
        with self.assertRaises(QualityReviewError) as exc:
            await self.run_review()
        repair = fixture_revision_request(
            self.request, self.data, [exc.exception.detail]
        )
        cases = repair.sources[0].content
        self.assertIn("TC-003", cases)
        self.assertIn("TC-049", cases)
        self.assertNotIn("TC-004", cases)
        self.assertEqual(len(exc.exception.review.findings), 2)

    async def test_link_warnings_follow_the_selected_case_and_global_catalog(self):
        await self.run_review()
        self.batches.clear()
        warnings = ["TC-049: wrong owner", "ENT-002 row 49 has mismatched owners"]
        source = AISource(
            uuid4(),
            "links",
            "fixture_link_evidence",
            "application/json",
            json.dumps({"count": 2, "warnings": warnings}),
        )
        self.request = replace(self.request, sources=(self.source, source))
        await self.run_review()
        self.assertEqual(len(self.batches), 2)
        for call in self.provider.generate.await_args_list[-2:]:
            sources = {s.category: s.content for s in call.args[0].sources}
            actual = json.loads(sources["fixture_link_evidence"])["warnings"]
            self.assertEqual(
                actual,
                warnings if "TC-049" in sources["test_case_baseline"] else warnings[1:],
            )

    async def test_shared_cases_see_every_row_and_receive_affected_repairs(self):
        self.data.scenario_coverage[-1].seed_mode = "shared"
        await self.run_review()
        shared = next(b for b in self.batches if "TC-049" in b["scenario_coverage"])
        self.assertEqual(len(shared["tables"]["ENT-002"]["rows"]), 50)
        self.data.tables[1].rows[41][2] = None
        detail = fixture_errors(
            [dict(table="ENT-002", row=42, field="name", message="Required")]
        )
        repair = fixture_revision_request(self.request, self.data, [detail])
        cases = repair.sources[0].content
        self.assertIn("TC-042", cases)
        self.assertIn("TC-049", cases)
        self.assertNotIn("TC-041", cases)

    def test_local_unavailable_row_uses_approved_design_and_only_affected_case(self):
        original = replace(self.source, artifact_id=uuid4(), category="business_rules")
        rules = replace(
            self.source,
            artifact_id=uuid4(),
            category="requirement_baseline",
            content="Approved rules",
        )
        model = AISource(
            uuid4(),
            "er.json",
            "entity_relationship_design",
            "application/json",
            er_model().model_dump_json(),
        )
        request = replace(self.request, sources=(original, rules, model, self.source))
        detail = fixture_errors(
            [dict(test_id="TC-042", message="Isolated setup cites an unavailable row.")]
        )
        scoped = fixture_revision_request(request, self.data, [detail])
        self.assertEqual(
            {s.artifact_id for s in scoped.sources},
            {rules.artifact_id, model.artifact_id, self.source.artifact_id},
        )
        self.assertIn("TC-042", scoped.sources[-1].content)
        self.assertNotIn("TC-041", scoped.sources[-1].content)
        unknown = fixture_errors([dict(message="Unknown schema.")])
        self.assertIn(
            original, fixture_revision_request(request, self.data, [unknown]).sources
        )

    async def test_truncated_patch_keeps_the_original_draft_and_the_defect(self):
        data = dataset()
        data.tables[1].rows[41][2] = None
        original = data.model_copy(deep=True)

        def check(candidate):
            report = validate_dataset(candidate, er_model())
            if not report["ok"]:
                exc = ProviderUnavailableError("provider_invalid_response")
                exc.detail = fixture_errors(report["errors"])
                raise exc

        self.provider.generate.side_effect = [
            StructuredResponseError(SyntheticDatasetRevision, "truncated", "cut off"),
            _agent_result(
                SyntheticDatasetRevision(
                    dataset_sha256=hashlib.sha256(
                        data.model_dump_json().encode()
                    ).hexdigest(),
                    cell_edits=[
                        dict(
                            entity_id="ENT-002",
                            row=42,
                            column="name",
                            value="Product 42",
                        )
                    ],
                ),
                "repair",
            ),
        ]
        result = await reviewed_draft(
            self.provider,
            self.request,
            check,
            None,
            [],
            None,
            self.storage,
            stage="synthetic_data",
            initial_candidate=data,
        )
        self.assertEqual(result, dataset())
        self.assertEqual(data, original)
        self.assertEqual(self.provider.generate.await_count, 2)
        for call in self.provider.generate.await_args_list:
            req = call.args[0]
            self.assertIs(req.response_schema, SyntheticDatasetRevision)
            self.assertIn("A required value is missing.", req.messages[-1].text)
