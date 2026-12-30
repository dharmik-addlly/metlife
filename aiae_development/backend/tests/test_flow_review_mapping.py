"""Round-trip approved mapping facts through Data Flow prompts."""

import json
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.data_design.evidence import (
    compact_flow_sources,
    compact_review_mapping,
    flow_prompt_sources,
)
from core.v1.services.data_design.flow_scope import compact_section_evidence
from core.v1.services.data_design.flow_views import (
    FlowViewRevision,
    RoutePlanRevision,
    draft_graph,
)
from core.v1.services.data_design.generation import _revise_design
from tests.agent_stream_results import _agent_result
from tests.test_data_design_lifecycle import (
    data_sources_result,
    flow_result,
    mapping_result,
)


class FlowReviewMappingTests(unittest.IsolatedAsyncioTestCase):
    def mapping(self, *, exceptions=False):
        design = mapping_result().output.model_dump(mode="json")
        row = design["mappings"][0]
        design["mappings"] = [
            dict(
                row,
                mapping_id=f"MAP-{i:03d}",
                source_field=f"field_{i}",
                target_field=f"field_{i}",
                requirement_ids=[f"REQ-{i % 3 + 1:03d}"],
                status="conflict" if i == 15 else "confirmed",
                source_references=[f"source document / evidence block {i // 12}"],
            )
            for i in range(1, 37)
        ]
        feature = design["feature_feasibility"][0]
        design["feature_feasibility"] = [
            dict(
                feature,
                requirement_id=key,
                mapping_ids=[
                    m["mapping_id"]
                    for m in design["mappings"]
                    if key in m["requirement_ids"]
                ],
            )
            for key in ("REQ-001", "REQ-002", "REQ-003")
        ]
        if exceptions:
            design["mappings"][9]["target_field"] = "external_consent"
            design["feature_feasibility"][0]["mapping_ids"].reverse()
        source = AISource(
            uuid4(),
            "mapping.json",
            "data_mapping_feasibility",
            "application/json",
            json.dumps(design),
        )
        return flow_prompt_sources(compact_flow_sources((source,)))[0]

    def test_preserves_order_aliases_status_changes_and_mismatched_reverse_links(self):
        for exceptions in (False, True):
            source = self.mapping(exceptions=exceptions)
            before = json.loads(source.content)
            packed = compact_review_mapping(source)
            self.assertLess(len(packed.content.encode()), len(source.content.encode()))
            self.assertEqual(replace(packed, content=source.content), source)
            self.assertEqual(compact_review_mapping(packed), packed)
            data = json.loads(packed.content)
            self.assertEqual(before["citation_key"], data["citation_key"])
            original = before["evidence"]
            revised = data["evidence"]
            table = revised["mappings"]
            self.assertEqual("target_field" in table["columns"], exceptions)
            restored = []
            for group in table["groups"]:
                for row in group["rows"]:
                    values = group["shared"] | dict(
                        zip(table["columns"], row, strict=True)
                    )
                    values.setdefault("target_field", values["source_field"])
                    restored.append(values)
            original_table = original["mappings"]
            self.assertEqual(
                restored,
                [
                    dict(zip(original_table["columns"], row, strict=True))
                    for row in original_table["rows"]
                ],
            )
            features = revised["feature_feasibility"]
            self.assertEqual("mapping_ids" in features["columns"], exceptions)
            if not exceptions:
                self.assertIn("target_field", data["format"])
                self.assertIn("mapping_ids", data["format"])
                index = features["columns"].index("requirement_id")
                for row in features["rows"]:
                    row.append(
                        [
                            m["mapping_id"]
                            for m in restored
                            if row[index] in m["requirement_ids"]
                        ]
                    )
                features["columns"].append("mapping_ids")
            self.assertEqual(features, original["feature_feasibility"])
            self.assertEqual(json.loads(source.content), before)

    def test_section_fields_share_only_identical_values_and_restore_every_cell(self):
        catalog = data_sources_result().output
        mapping = mapping_result().output
        for obj in (catalog.sources[0], mapping.target_entities[0]):
            first = obj.fields[0]
            for i in range(1, 9):
                obj.fields.append(
                    first.model_copy(
                        update={
                            "name": f"field_{i}",
                            "data_type": "date" if i == 8 else "string",
                        }
                    )
                )
        catalog.sources[0].fields[-1].source_references = ["Exception reference"]
        mapping.target_entities[0].fields[-1].required = False
        for category, output, table in (
            ("data_source_catalog", catalog, "sources"),
            ("data_mapping_feasibility", mapping, "target_entities"),
        ):
            # Keep both the first and last field dictionaries distinct.
            collection = getattr(output, table)
            id_field = "source_id" if table == "sources" else "entity_id"
            collection.append(
                collection[0].model_copy(
                    deep=True,
                    update={id_field: "SRC-002" if table == "sources" else "ENT-002"},
                )
            )
            for field in collection[1].fields:
                field.data_type = "string"
                if table == "target_entities":
                    field.required = True
            source = AISource(
                uuid4(),
                category,
                category,
                "application/json",
                output.model_dump_json(),
            )
            (packed,) = flow_prompt_sources(compact_flow_sources((source,)))
            (shorter,) = compact_section_evidence((packed,))
            self.assertLess(len(shorter.content.encode()), len(packed.content.encode()))
            self.assertEqual(compact_section_evidence((shorter,)), (shorter,))
            main = json.loads(shorter.content)["evidence"][table]
            original = json.loads(packed.content)["evidence"][table]
            index = main["columns"].index("fields")
            for record, original_record in zip(
                main["rows"], original["rows"], strict=True
            ):
                fields, before = record[index], original_record[index]
                shared = fields.get("shared", {})
                if record == main["rows"][0]:
                    self.assertNotIn("data_type", shared)
                    self.assertNotIn("required", shared)
                    self.assertNotIn("source_references", shared)
                else:
                    self.assertEqual(shared["data_type"], "string")
                self.assertEqual(
                    [
                        shared | dict(zip(fields["columns"], row, strict=True))
                        for row in fields["rows"]
                    ],
                    [
                        dict(zip(before["columns"], row, strict=True))
                        for row in before["rows"]
                    ],
                )
            malformed = json.loads(packed.content)
            malformed["evidence"][table]["rows"][0][index]["rows"][0].pop()
            invalid = replace(packed, content=json.dumps(malformed))
            self.assertEqual(compact_section_evidence((invalid,)), (invalid,))

    def test_unfamiliar_or_invalid_table_is_kept_intact(self):
        source = self.mapping()
        data = json.loads(source.content)
        table = data["evidence"]["mappings"]
        table["rows"][0].pop()
        for text in ("", "[]", "{}", json.dumps(data)):
            item = replace(source, content=text)
            self.assertIs(compact_review_mapping(item), item)
        table["columns"][-1] = table["columns"][0]
        table["rows"][0].append("other")
        item = replace(source, content=json.dumps(data))
        self.assertIs(compact_review_mapping(item), item)

    async def test_graph_writer_keeps_all_mapping_exceptions_in_compact_form(self):
        graph = flow_result().output
        evidence = self.mapping(exceptions=True)
        request = AIRequest("Flow", (), (evidence,), type(graph), "fake", "v1", "low")
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result(graph, "graph"))
        )
        await draft_graph(provider, request, None, None)
        sent = provider.generate.await_args.args[0]
        self.assertEqual(sent.sources, (compact_review_mapping(evidence),))
        self.assertLess(len(sent.sources[0].content), len(evidence.content))
        self.assertEqual(request.sources, (evidence,))

    async def test_graph_and_route_corrections_share_only_mapping_values(self):
        graph = flow_result().output
        evidence = self.mapping(exceptions=True)
        request = AIRequest("Flow", (), (evidence,), type(graph), "fake", "v1", "low")
        path = graph.scenario_paths[0]
        change = graph.steps[0].model_copy(update={"description": "Check consent."})
        for schema in (FlowViewRevision, RoutePlanRevision):
            paths = [path] if schema is RoutePlanRevision else []
            patch = schema(steps=[change], remove_step_ids=[], scenario_paths=paths)
            provider = SimpleNamespace(
                generate=AsyncMock(return_value=_agent_result(patch, "patch"))
            )
            result = await _revise_design(
                provider,
                request,
                graph,
                True,
                path_ids=frozenset(p.scenario_id for p in paths),
            )
            self.assertEqual(result.output.steps[0], change)
            provider.generate.assert_awaited_once()
            sent = provider.generate.await_args.args[0]
            self.assertIs(sent.response_schema, schema)
            self.assertEqual(sent.sources, (compact_review_mapping(evidence),))
            self.assertLess(len(sent.sources[0].content), len(evidence.content))
            self.assertEqual(request.sources, (evidence,))

        # Sharing the same transport must not change another stage's sources.
        provider = SimpleNamespace(generate=AsyncMock(side_effect=TimeoutError))
        with self.assertRaises(TimeoutError):
            await _revise_design(provider, request, mapping_result().output, True)
        self.assertEqual(provider.generate.await_args.args[0].sources, request.sources)
