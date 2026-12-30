"""Keep sample observations lossless while removing repeated text from draft input."""

import csv
import json
import unittest
from dataclasses import replace
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.context.source_extractors import label_untrusted_text
from core.v1.services.data_design.catalog_repair import (
    catalog_draft_request,
    compact_catalog_sources,
)
from core.v1.services.data_design.schemas import DataSourceCatalog
from core.v1.services.data_design.tabular_evidence import mapped_samples
from tests.test_data_design_lifecycle import data_sources_result, mapping_result


class CatalogColumnProfileTests(unittest.TestCase):
    def setUp(self):
        self.body = "event,occurred,comment\n" + "\n".join(
            f'{n},2026-12-29T12:12:00+09:00,"ID, {n}"' for n in range(45)
        )
        self.source = AISource(
            uuid4(),
            "records.csv",
            "data_sample",
            "text/csv",
            label_untrusted_text(self.body),
        )

    def test_restore_all_values_order_and_row_numbers(self):
        (packed,) = compact_catalog_sources((self.source,))
        self.assertLess(len(packed.content), len(self.source.content))
        self.assertEqual(packed.artifact_id, self.source.artifact_id)
        body = packed.content.split("BEGIN SOURCE DATA\n")[1].removesuffix(
            "\nEND SOURCE DATA"
        )
        profile, csv_text = body.split("\n", 1)
        meta = json.loads(profile)
        rows = list(csv.DictReader(csv_text.splitlines()))
        self.assertEqual(meta["data_rows"], len(rows))
        expanded = [meta["columns"]] + [
            [(row | meta["constant_values"])[c] for c in meta["columns"]]
            for row in rows
        ]
        self.assertEqual(expanded, list(csv.reader(self.body.splitlines())))
        self.assertEqual(self.source.content, label_untrusted_text(self.body))

    def test_draft_observations_require_approved_fields_and_keep_original_evidence(
        self,
    ):
        approved = tuple(
            AISource(
                uuid4(),
                "approved.md",
                category,
                "text/markdown",
                "event occurred comment",
            )
            for category in ("context_package", "requirement_baseline")
        )
        request = AIRequest(
            "Catalog",
            (),
            (*approved, self.source),
            DataSourceCatalog,
            "fake",
            "v1",
            "low",
        )
        draft = catalog_draft_request(request)
        sample = draft.sources[-1]
        profile = json.loads(
            sample.content.split("BEGIN SOURCE DATA\n")[1].removesuffix(
                "\nEND SOURCE DATA"
            )
        )
        self.assertEqual(sample.artifact_id, self.source.artifact_id)
        self.assertEqual(profile["data_rows"], 45)
        self.assertEqual(
            [field["name"] for field in profile["columns"]],
            ["event", "occurred", "comment"],
        )
        self.assertEqual(profile["columns"][1]["duplicate_count"], 44)
        self.assertEqual(
            profile["example_row_2"], next(csv.reader(self.body.splitlines()[1:2]))
        )
        self.assertLess(len(sample.content), len(self.source.content))
        self.assertEqual(request.sources[-1], self.source)

        for content in (
            "event occurred",
            "event occurred comment\n- **Open item:** policy",
        ):
            baseline = replace(approved[1], content=content)
            fallback = replace(request, sources=(approved[0], baseline, self.source))
            self.assertEqual(
                catalog_draft_request(fallback).sources,
                compact_catalog_sources(fallback.sources),
            )
        self.assertEqual(
            catalog_draft_request(replace(request, recovery=True)).sources,
            compact_catalog_sources(request.sources),
        )

    def test_downstream_profile_requires_complete_verified_bindings(self):
        catalog = data_sources_result().output
        mapping = mapping_result().output
        store = catalog.sources[0]
        store.object_name = self.source.display_name
        store.source_references = [str(self.source.artifact_id)]
        store.gaps = []
        fields = ["event", "occurred", "comment"]
        store.fields = [
            store.fields[0].model_copy(
                update={"name": name, "availability": "verified"}
            )
            for name in fields
        ]
        mapping.unresolved_questions = []
        mapping.unmapped_fields = []
        mapping.mappings = [
            mapping.mappings[0].model_copy(
                update={
                    "source_id": store.source_id,
                    "source_field": name,
                    "mapping_id": f"MAP-{i:03d}",
                    "status": "confirmed",
                }
            )
            for i, name in enumerate(fields, 1)
        ]
        originals = tuple(
            AISource(uuid4(), kind, kind, "text/plain", text)
            for kind, text in (
                ("context_package", "event occurred comment"),
                ("requirement_baseline", "event occurred comment"),
                ("data_source_catalog", catalog.model_dump_json()),
                ("data_mapping_feasibility", mapping.model_dump_json()),
            )
        )
        (projected,) = mapped_samples((self.source,), originals)
        self.assertIn('"data_rows":45', projected.content)
        self.assertFalse(projected.cacheable)
        self.assertEqual(projected.artifact_id, self.source.artifact_id)
        self.assertEqual(self.source.content, label_untrusted_text(self.body))
        for changes in (
            {"mappings": mapping.mappings[:-1]},
            {"unresolved_questions": ["Check the sample."]},
            {
                "mappings": [
                    mapping.mappings[0].model_copy(update={"status": "conflict"})
                ]
            },
        ):
            changed = mapping.model_copy(update=changes)
            inputs = (
                *originals[:-1],
                replace(originals[-1], content=changed.model_dump_json()),
            )
            self.assertEqual(mapped_samples((self.source,), inputs), (self.source,))

    def test_preserve_ambiguous_sources_and_non_samples(self):
        for text in [
            self.body + "\nmore,fields",
            self.body.replace("event,", "comment,"),
            "a,b\n1,2",
            "a,b\n1,2\n3,4",
            self.body + '\nno,"closing,quote',
        ]:
            source = replace(self.source, content=label_untrusted_text(text))
            self.assertEqual(compact_catalog_sources((source,)), (source,))
        narrative = replace(self.source, category="business_requirements")
        self.assertEqual(compact_catalog_sources((narrative,)), (narrative,))
