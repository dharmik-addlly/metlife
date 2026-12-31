"""Exercise the preflight on a shared record ID and an unrelated foreign key."""

import unittest
from dataclasses import replace
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.data_design.mapping_batches import EntityMappingPlan, FieldRoute
from core.v1.services.data_design.mapping_preflight import (
    mapping_writer_sources,
    repair_grouping_keys,
)
from core.v1.services.requirements.baseline_contract import pack_review_scenarios
from tests.test_data_design_lifecycle import data_sources_result, mapping_result


class MappingPreflightTests(unittest.TestCase):
    def setUp(self):
        self.catalog = data_sources_result().output
        store = self.catalog.sources[0]
        store.origin = "application_created"
        store.creation_authority = (
            "Persist the approved import records in the local store."
        )
        store.fields[0].name = "order_id"
        store.fields.append(store.fields[0].model_copy(update={"name": "customer_ref"}))
        other = store.model_copy(deep=True, update={"source_id": "SRC-002"})
        other.fields.pop()
        self.catalog.sources.append(other)
        record = mapping_result().output.target_entities[0]
        record.fields[0].name = "order_id"
        record.fields[0].required = True
        other_record = record.model_copy(deep=True, update={"entity_id": "ENT-002"})
        self.plan = EntityMappingPlan(
            target_entities=[record, other_record],
            design_rationale="Keep each order and its audit reference.",
            routes=[
                FieldRoute(
                    source_id=source.source_id,
                    source_field="order_id",
                    target_entity_id=entity.entity_id,
                    target_field="order_id",
                    requirement_ids=["REQ-001"],
                )
                for source, entity in zip(
                    self.catalog.sources, [record, other_record], strict=True
                )
            ],
        )
        self.baseline = AISource(
            uuid4(),
            "requirements.md",
            "requirement_baseline",
            "text/markdown",
            "# Requirement Story Baseline\n"
            "## REQ-001 · Import\n- **Type:** functional\n"
            "- **Business Rule (specified):** Import the CSV batch.\n"
            "- **Data (specified):** Persist order_id and customer_ref, "
            "one record per order_id.\n"
            "### Acceptance scenarios\n"
            "### REQ-001-SC-01 · Positive · Import\n\n"
            "- **Coverage status:** specified\n- **Coverage rationale:** Import.\n"
            "- **Given:** A file containing several orders from different customers.\n"
            "- **When:** Import.\n- **Then:** Retain the customer reference.\n"
            "## REQ-002 · Report\n- **Type:** functional\n"
            "- **Business Rule (specified):** Filter lists by the same batch.\n"
            "- REQ-001\n### Acceptance scenarios\n"
            "### REQ-002-SC-01 · Positive · Report\n\n"
            "- **Coverage status:** specified\n- **Coverage rationale:** Export.\n"
            "- **Given:** Imported records.\n- **When:** Export the batch.\n"
            "- **Then:** The same order IDs appear in both lists.\n",
        )

    def test_only_the_owning_record_receives_the_key(self):
        result = repair_grouping_keys(self.plan, self.catalog, (self.baseline,))
        self.assertEqual(result.target_entities[0].fields[-1].name, "batch_id")
        self.assertEqual(result.target_entities[1], self.plan.target_entities[1])
        self.assertEqual(result.routes, self.plan.routes)
        self.assertEqual(len(self.plan.target_entities[0].fields), 1)
        self.assertEqual(
            repair_grouping_keys(result, self.catalog, (self.baseline,)), result
        )

    def test_ambiguous_or_incomplete_evidence_keeps_the_original_plan(self):
        for term in ("same batch", "CSV batch", "order IDs", "customer_ref"):
            changed = replace(
                self.baseline, content=self.baseline.content.replace(term, "other")
            )
            self.assertEqual(
                repair_grouping_keys(self.plan, self.catalog, (changed,)), self.plan
            )
        self.catalog.sources[0].creation_authority = None
        self.assertEqual(
            repair_grouping_keys(self.plan, self.catalog, (self.baseline,)), self.plan
        )

    def test_scoped_writer_keeps_prerequisite_outcomes_and_rejects_stale_evidence(self):
        sources = (pack_review_scenarios(self.baseline),)
        scoped = mapping_writer_sources(sources, self.baseline, {"REQ-002"})
        self.assertIn("Retain the customer reference.", scoped[0].content)
        self.assertIn("Imported records.", scoped[0].content)
        self.assertNotIn("different customers", scoped[0].content)
        changed = replace(self.baseline, content=self.baseline.content + "New rule.")
        self.assertEqual(mapping_writer_sources(sources, changed, {"REQ-002"}), sources)
