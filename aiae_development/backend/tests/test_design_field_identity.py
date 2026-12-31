"""Verify stable Design identities without depending on a database or an AI writer."""

import unittest

from core.v1.services.data_design.schemas import (
    DataSourceCatalog,
    MappingFeasibilityDesign,
)
from tests.test_data_design_lifecycle import data_sources_result, mapping_result


class FieldIdentityTests(unittest.TestCase):
    def test_exact_fields_survive_reordering_and_display_changes(self):
        catalog = data_sources_result().output
        source = catalog.sources[0]
        field = source.fields[0]
        first = catalog.field_references().fields[source.source_id][field.name]
        source.name = "Display caption"
        source.fields.insert(0, field.model_copy(update={"name": field.name.upper()}))
        other = source.model_copy(update={"source_id": "SRC-002"})
        catalog.sources = [other, source]
        refs = DataSourceCatalog.model_validate_json(
            catalog.model_dump_json()
        ).field_references()
        self.assertEqual(refs.fields[source.source_id][field.name], first)
        self.assertNotEqual(refs.fields[source.source_id][field.name.upper()], first)
        self.assertNotEqual(refs.fields[other.source_id][field.name], first)

    def test_sharing_preserves_input_and_output_units_defaults_and_full_rule(self):
        catalog = data_sources_result().output
        mapping = mapping_result().output
        owner = mapping.target_entities[0]
        other = owner.model_copy(deep=True, update={"entity_id": "ENT-002"})
        mapping.target_entities.append(other)
        original = mapping.mappings[0]
        alias = original.model_copy(
            update={"mapping_id": "MAP-002", "target_entity_id": "ENT-002"}
        )
        mapping.mappings.insert(0, alias)
        index = mapping.field_references(catalog)
        common = index.mappings["MAP-001"].transformation_id
        self.assertEqual(index.mappings["MAP-002"].transformation_id, common)
        self.assertEqual(len(index.transformations), 1)
        self.assertEqual(
            index.transformations[common].null_handling, original.null_handling
        )
        self.assertEqual(
            index.transformations[common].transformation, original.transformation
        )
        self.assertEqual(
            index.mappings["MAP-001"].source_field_id,
            catalog.field_references().fields["SRC-001"][original.source_field],
        )
        mapping.mappings.reverse()
        self.assertEqual(mapping.field_references(catalog), index)
        for key, replacement in (
            ("data_type", "decimal(12,4)"),
            ("business_meaning", "In JPY"),
            ("required", False),
        ):
            changed = mapping.model_copy(deep=True)
            setattr(changed.target_entities[-1].fields[0], key, replacement)
            self.assertNotEqual(
                changed.field_references(catalog).mappings["MAP-002"].transformation_id,
                common,
            )
        for key, replacement in (
            ("null_handling", "Use zero for missing input."),
            ("transformation", "Round down."),
        ):
            changed = mapping.model_copy(deep=True)
            setattr(changed.mappings[-1], key, replacement)
            self.assertNotEqual(
                changed.field_references(catalog).mappings["MAP-002"].transformation_id,
                common,
            )
        changed_catalog = catalog.model_copy(deep=True)
        changed_catalog.sources[0].fields[0].data_type = "decimal(9,2) USD"
        self.assertNotEqual(
            mapping.field_references(changed_catalog)
            .mappings["MAP-001"]
            .transformation_id,
            common,
        )
        legacy = MappingFeasibilityDesign.model_validate_json(
            mapping.model_dump_json()
        ).field_references()
        self.assertEqual(legacy.unresolved_contracts, ["MAP-001", "MAP-002"])
        self.assertEqual(len(legacy.transformations), 2)
