"""Exercise architecture references and actual ER-bound uploaded dataset values."""

import io
import unittest
from uuid import uuid4

from openpyxl import Workbook

from core.v1.services.delivery_stages.importing import import_report
from core.v1.services.delivery_stages.schemas import (
    ArchitectureCoverage,
    ArchitectureEvidence,
    ArchitectureOmission,
    ArchitectureStackItem,
)
from core.v1.services.delivery_stages.validation import (
    valid_type,
    validate_architecture,
    validate_dataset,
)
from tests.delivery_stage_results import (
    architecture,
    azure_architecture,
    dataset,
    er_model,
)
from utils.v1.errors import ProviderUnavailableError


class DeliveryStageTests(unittest.TestCase):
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

        from core.v1.services.delivery_stages.importing import parse_datasets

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
