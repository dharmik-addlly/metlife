"""New application data can be buildable without inventing existing-system access."""

import unittest
from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.data_design.generation import DataDesignGenerationService
from core.v1.services.data_design.rendering import DataDesignRenderer
from core.v1.services.data_design.specs import MAPPING_SPEC
from tests.test_data_design_lifecycle import data_sources_result, mapping_result
from utils.v1.errors import ProviderUnavailableError


class NewApplicationContractTests(unittest.TestCase):
    def setUp(self):
        self.source = AISource(
            artifact_id=uuid4(),
            display_name="requirements.md",
            category="requirement_baseline",
            media_type="text/markdown",
            content="Create a local consent-decision store for the application.",
        )
        self.catalog = data_sources_result().output.model_copy(deep=True)
        row = self.catalog.sources[0]
        row.origin = "application_created"
        row.creation_authority = self.source.content
        row.source_references = [f"requirements.md | {self.source.artifact_id}"]
        row.existence = "missing"
        row.access = "unknown"
        row.sample_data = "not_applicable"
        for field in row.fields:
            field.availability = "described"
        self.mapping = mapping_result().output.model_copy(deep=True)
        self.mapping.mappings[0].status = "confirmed"
        self.mapping.feature_feasibility[0].status = "fully_feasible"
        self.mapping.feature_feasibility[0].additional_data_needed = []

    def render(self):
        evidence = SimpleNamespace(
            catalog_answers=getattr(self, "answers", ()),
            inputs=(
                SimpleNamespace(
                    source=SimpleNamespace(
                        category="data_source_catalog",
                        content=self.catalog.model_dump_json(),
                    )
                ),
            ),
        )
        return DataDesignGenerationService._render(
            MAPPING_SPEC, self.mapping, evidence, {"REQ-001"}
        )

    def test_authorized_new_contract_does_not_claim_verified_existence(self):
        DataDesignRenderer.reference_ids(self.catalog, (self.source,))
        self.assertIn("Fully Feasible", self.render().markdown)
        self.assertEqual(self.catalog.sources[0].existence, "missing")

    def test_missing_or_invented_creation_authority_is_rejected(self):
        for quote in (
            None,
            "Invented permission to create an external production system.",
        ):
            self.catalog.sources[0].creation_authority = quote
            with self.assertRaises(ProviderUnavailableError):
                DataDesignRenderer.reference_ids(self.catalog, (self.source,))

    def test_creation_quote_tolerates_line_wrapping_but_not_word_or_source_changes(
        self,
    ):
        wrapped = replace(
            self.source,
            content="Create a local consent-decision\nstore\tfor the application.",
        )
        DataDesignRenderer.reference_ids(self.catalog, (wrapped,))
        self.catalog.sources[
            0
        ].creation_authority = (
            "Create an external consent-decision store for the application."
        )
        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.reference_ids(self.catalog, (wrapped,))
        self.catalog.sources[0].creation_authority = self.source.content
        self.catalog.sources[0].source_references = [f"requirements.md | {uuid4()}"]
        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.reference_ids(self.catalog, (wrapped,))

    def test_unrelated_unknown_field_does_not_block_a_known_binding(self):
        source = self.catalog.sources[0]
        source.fields.append(
            source.fields[0].model_copy(
                update={"name": "other", "availability": "unknown"}
            )
        )
        self.mapping.mappings.append(
            self.mapping.mappings[0].model_copy(
                update={
                    "source_field": "other",
                    "mapping_id": "MAP-002",
                    "status": "suggested",
                    "requirement_ids": [],
                    "transformation": "Needs confirmation.",
                }
            )
        )
        self.assertIn("Fully Feasible", self.render().markdown)

    def test_confirmed_new_field_needs_specific_answer_and_saved_evidence(self):
        question = "What should be recorded for consent?"
        answer = "Keep the consent decision with the subscriber."
        self.catalog.unresolved_questions = [question]
        self.catalog.sources[0].fields[0].availability = "unknown"
        self.answers = ((question, answer),)
        binding = self.mapping.mappings[0]
        with self.assertRaises(ProviderUnavailableError):
            self.render()
        binding.source_references.append("Recorded answer: " + answer)
        self.assertIn("Fully Feasible", self.render().markdown)
        self.assertEqual(self.catalog.sources[0].fields[0].availability, "unknown")
        for replies in ((), (("Unrelated?", answer),), ((question, "Other answer"),)):
            self.answers = replies
            with self.assertRaises(ProviderUnavailableError):
                self.render()
        self.answers = ((question, answer),)
        self.catalog.sources[0].origin = "existing"
        with self.assertRaises(ProviderUnavailableError):
            self.render()

    def test_existing_missing_source_and_unknown_new_fields_still_block_feasibility(
        self,
    ):
        self.catalog.sources[0].origin = "existing"
        with self.assertRaises(ProviderUnavailableError):
            self.render()
        self.catalog.sources[0].origin = "application_created"
        self.catalog.sources[0].fields[0].availability = "unknown"
        with self.assertRaises(ProviderUnavailableError):
            self.render()
