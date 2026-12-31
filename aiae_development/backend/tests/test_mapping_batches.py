"""Validate large catalog mapping, scoped repairs and the final review gate."""

import asyncio
import hashlib
import json
import unittest
from collections import Counter
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.model_work import (
    PendingPreparations,
    pending_preparations,
    preparation_scope,
)
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.data_design.evidence import DataDesignEvidence, EvidenceItem
from core.v1.services.data_design.generation import (
    DataDesignGenerationService,
    _design_request,
)
from core.v1.services.data_design.mapping_batches import (
    CompactMappingDesign,
    EntityMappingPlan,
    FieldRoute,
    MappingAssessment,
    PlanPatch,
    QualifiedPlan,
    QualifiedRoute,
    RouteDecisions,
    _assessment_groups,
    _balanced_groups,
    _entity_batches,
    _entity_groups,
    _expand_mapping_sets,
    _MappingRun,
    _merge_plan,
    _plan_key,
    _repair_groups,
    _target_request,
    generate_mapping,
    prepare_plan,
)
from core.v1.services.data_design.mapping_repair import MappingRepair, TargetFieldsPatch
from core.v1.services.data_design.rendering import (
    DataDesignRenderer,
    DataDesignValidationError,
    MappingValidationError,
)
from core.v1.services.data_design.revisions import SourceCatalogRevision
from core.v1.services.data_design.schemas import (
    DataSourceCatalog,
    MappingFeasibilityDesign,
    UnmappedSourceField,
)
from core.v1.services.data_design.specs import MAPPING_SPEC, SOURCES_SPEC
from core.v1.services.lifecycle.evidence_index import index_source
from core.v1.services.requirements.baseline_contract import compact_scenario_rows
from core.v1.services.telemetry.observations import WorkflowObservations
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.test_data_design_lifecycle import data_sources_result, mapping_result
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ProviderUnavailableError


class MappingBatchTests(unittest.IsolatedAsyncioTestCase):
    async def test_changed_catalog_review_reuses_only_content_equivalent_field_group(
        self,
    ):
        catalog = data_sources_result().output
        storage = MemoryArtifactStorage()
        version = uuid4()
        self.enterContext(
            patch.object(
                gemini_config, "GEMINI_DEPENDENCY_REUSE", {version: frozenset({"*"})}
            )
        )
        calls = []
        provider = AsyncMock()
        owners = ["SRC-001.consent_status"]

        async def run(version_id, group_text, result_text, scope):
            raw = catalog.model_dump_json()
            original = AISource(
                uuid4(), "catalog.json", "data_source_catalog", "application/json", raw
            )
            indexed = await index_source(
                storage,
                version_id,
                original,
                uuid4(),
                hashlib.sha256(raw.encode()).hexdigest(),
            )
            projected = replace(indexed, content=group_text)
            plan = AISource(
                uuid4(),
                "mapping-target-plan.json",
                "mapping_target_plan",
                "application/json",
                '{"fields":["consent_status"]}',
            )
            request = AIRequest(
                "Bind",
                (),
                (projected, plan),
                MappingAssessment,
                "fake",
                "mapping-v1",
                "low",
            )
            provider.generate.return_value = _agent_result(
                MappingAssessment(
                    feature_feasibility=mapping_result().output.feature_feasibility,
                    unresolved_questions=[result_text],
                ),
                "ok",
            )
            job = _MappingRun(
                provider, request, catalog, {"REQ-001"}, None, storage, scope
            )
            result = await job.checked(
                request, lambda draft: draft, owners=owners, history=calls
            )
            return result.unresolved_questions[0]

        self.assertEqual(
            await run(version, "approved boolean", "first", "revision-1"), "first"
        )
        self.assertEqual(
            await run(version, "approved boolean", "second", "revision-2"), "first"
        )
        self.assertTrue(calls[-1]["draft_reused"])
        self.assertEqual(provider.generate.await_count, 1)
        self.assertEqual(
            await run(version, "approved date", "changed", "revision-3"), "changed"
        )
        self.assertEqual(
            await run(uuid4(), "approved boolean", "other", "other"), "other"
        )
        self.assertEqual(provider.generate.await_count, 3)

    async def test_one_call_mapping_expands_without_losing_decisions(self):
        sample = mapping_result().output
        catalog = data_sources_result().output
        source = catalog.sources[0]
        original = AISource(uuid4(), "rules.md", "context_package", "text/markdown", "")
        ref = f"rules.md | {original.artifact_id}"
        recorded = "Recorded answer: Keep blanks for deferred consent."
        names = [f"inbound.value_{i}" for i in range(17)]
        source.fields = [
            source.fields[0].model_copy(
                update={"name": name, "source_references": [ref]}
            )
            for name in names
        ]
        target = sample.target_entities[0]
        target.fields = [
            target.fields[0].model_copy(update={"name": name}) for name in names
        ]
        # Route the first input to two destinations and explicitly exclude the last.
        bindings = [
            sample.mappings[0].model_copy(
                update={
                    "mapping_id": f"MAP-{i:03}",
                    "source_field": name,
                    "target_field": destination,
                    "requirement_ids": ["REQ-001", "REQ-002"] if i < 3 else ["REQ-001"],
                    "source_references": [ref, recorded] if i == 1 else [ref],
                }
            )
            for i, (name, destination) in enumerate(
                zip([*names[:-1], names[0]], names, strict=True), 1
            )
        ]
        sample.mappings = bindings
        sample.unmapped_fields = [
            UnmappedSourceField(
                source_id="SRC-001", source_field=names[-1], reason="Out of scope."
            )
        ]
        feature = sample.feature_feasibility[0]
        sample.feature_feasibility = [
            feature.model_copy(
                update={"mapping_ids": [m.mapping_id for m in bindings]}
            ),
            feature.model_copy(
                update={"requirement_id": "REQ-002", "mapping_ids": ["MAP-002"]}
            ),
        ]
        supplied = AISource(
            uuid4(),
            "catalog.json",
            "data_source_catalog",
            "application/json",
            catalog.model_dump_json(),
        )
        request = AIRequest(
            load_agent_prompt(AgentPromptName.DATA_MAPPING),
            (),
            (original, supplied),
            MappingFeasibilityDesign,
            "fake",
            "original",
            "low",
        )
        wire = None

        async def generate(req):
            nonlocal wire
            if req.response_schema is MappingFeasibilityDesign:
                return _agent_result(sample, "r")
            self.assertIs(req.response_schema, CompactMappingDesign)
            self.assertIn("complete design", req.messages[-1].text)
            citations = json.loads(req.sources[-1].content)["citation_key"]
            key = next(key for key, value in citations.items() if value == ref)
            data = sample.model_dump()
            data["mappings"] = [
                dict(
                    source=f"{m.source_id}.{m.source_field}",
                    target=f"{m.target_entity_id}.{m.target_field}",
                    transform=m.transformation,
                    nulls=m.null_handling,
                    status=m.status,
                    owners=m.requirement_ids,
                    citations=[key if r == ref else r for r in m.source_references],
                )
                for m in bindings
            ]
            data["feature_feasibility"][0]["mapping_ids"] = ["ALL"]
            wire = req.response_schema.model_validate(data)
            return _agent_result(wire, "w")

        provider = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        required = {"REQ-001", "REQ-002"}
        args = (required, None, lambda _: None, request.sources)
        result = await generate_mapping(provider, request, *args, initial_draft=True)
        provider.generate.assert_awaited_once()
        self.assertEqual(
            provider.generate.await_args.args[0].response_schema, CompactMappingDesign
        )
        self.assertEqual(result.output, sample)
        self.assertEqual((result.input_token_count, result.output_token_count), (12, 8))
        canonical = result.output.model_dump_json().encode()
        self.assertEqual(result.response_hash, hashlib.sha256(canonical).hexdigest())
        self.assertLess(
            len(wire.model_dump_json(by_alias=True).encode()), len(canonical) * 0.8
        )
        DataDesignRenderer.mapping(result.output, {"SRC-001": set(names)}, required)
        DataDesignRenderer.reference_ids(result.output, request.sources)
        # A malformed selection must retain the generated bindings for a
        # feasibility-only repair. The full renderer still rejects the row.
        malformed = wire.model_copy(deep=True)
        malformed.feature_feasibility[1].mapping_ids = ["ALL", "MAP-002"]
        with patch.object(
            provider, "generate", return_value=_agent_result(malformed, "p")
        ):
            invalid = await generate_mapping(
                provider, request, *args, initial_draft=True
            )
        self.assertEqual(invalid.output.mappings, sample.mappings)
        with self.assertRaises(MappingValidationError) as rejected:
            DataDesignRenderer.mapping(
                invalid.output, {"SRC-001": set(names)}, required
            )
        self.assertEqual(rejected.exception.requirements, {"REQ-002"})
        self.assertEqual(rejected.exception.section, "feasibility")
        wire.mappings[0].source_references = ["[ref-999]"]
        with self.assertRaises(DataDesignValidationError):
            wire.design({})
        for req, first in ((replace(request, recovery=True), True), (request, False)):
            recovered = await generate_mapping(
                provider, req, *args, initial_draft=first
            )
            self.assertEqual(recovered.output, sample)
            self.assertIs(
                provider.generate.await_args.args[0].response_schema,
                MappingFeasibilityDesign,
            )

    async def test_mixed_assessments_split_only_with_independent_evidence(self):
        catalog = data_sources_result().output
        sample = mapping_result().output
        ids = [f"REQ-{n:03}" for n in range(1, 7)]
        reference = str(uuid4())
        sources = []
        entities = []
        routes = []
        for n, owner in enumerate(ids, 1):
            source_id, entity_id = f"SRC-{n:03}", f"ENT-{n:03}"
            names = [f"field_{i}" for i in range(70)]
            existing = n == 1
            source = catalog.sources[0]
            fields = [
                source.fields[0].model_copy(
                    update={"name": name, "source_references": [reference]}
                )
                for name in names
            ]
            sources.append(
                source.model_copy(
                    update={
                        "source_id": source_id,
                        "origin": "existing" if existing else "application_created",
                        "creation_authority": None
                        if existing
                        else "Create the record when requested.",
                        "fields": fields,
                        "source_references": [reference],
                    }
                )
            )
            entity = sample.target_entities[0]
            entities.append(
                entity.model_copy(
                    update={
                        "entity_id": entity_id,
                        "fields": [
                            entity.fields[0].model_copy(update={"name": name})
                            for name in names
                        ],
                    }
                )
            )
            routes.extend(
                QualifiedRoute(
                    source=f"{source_id}.{name}",
                    target=f"{entity_id}.{name}",
                    consumers=[owner],
                )
                for name in names
            )
        plan = QualifiedPlan(
            target_entities=entities,
            routes=routes,
            design_rationale="Separate records.",
        )
        wire = plan.model_dump_json(by_alias=True)
        self.assertNotIn('"business_meaning"', wire)
        self.assertNotIn('"data_type"', wire)
        self.assertEqual(
            QualifiedPlan.model_validate_json(wire).expand().target_entities, entities
        )
        catalog = DataSourceCatalog(sources=sources, unresolved_questions=[])
        baseline = AISource(
            UUID(reference),
            "req.md",
            "requirement_baseline",
            "text/markdown",
            "".join(f"## {owner} · Record\n" for owner in ids),
        )
        request = AIRequest(
            load_agent_prompt(AgentPromptName.DATA_MAPPING),
            (),
            (
                baseline,
                AISource(
                    uuid4(),
                    "catalog.json",
                    "data_source_catalog",
                    "application/json",
                    catalog.model_dump_json(),
                ),
            ),
            MappingFeasibilityDesign,
            "fake",
            "test",
            "low",
        )
        batches = []
        started = asyncio.Event()

        async def generate(req):
            if req.response_schema is QualifiedPlan:
                return _agent_result(plan, "p")
            if req.response_schema is RouteDecisions:
                count = req.sources[-1].content.count('"field_')
                output = RouteDecisions(
                    mappings=[
                        dict(
                            route=i,
                            transform="Copy as supplied.",
                            nulls="Reject.",
                            status="confirmed",
                            citations=[reference],
                        )
                        for i in range(1, count + 1)
                    ]
                )
                return _agent_result(output, "r")
            self.assertIs(req.response_schema, MappingAssessment)
            story = next(s for s in req.sources if s.category == "requirement_baseline")
            owners = [owner for owner in ids if owner in story.content]
            batches.append(owners)
            if len(owners) < len(ids):
                if len(batches) == 2:
                    started.set()
                await asyncio.wait_for(started.wait(), timeout=1)
            output = MappingAssessment(
                feature_feasibility=[
                    sample.feature_feasibility[0].model_copy(
                        update={"requirement_id": owner, "mapping_ids": ["ALL"]}
                    )
                    for owner in owners
                ],
                unresolved_questions=[],
            )
            return _agent_result(output, "a")

        provider = SimpleNamespace(generate=generate)
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 2):
            split = await generate_mapping(
                provider, request, set(ids), None, lambda _: None, request.sources
            )
            self.assertCountEqual(batches, [ids[:3], ids[3:]])
            batches.clear()
            linked = replace(baseline, content=baseline.content + "Requires REQ-001.")
            joined = await generate_mapping(
                provider,
                replace(request, sources=(linked, request.sources[1])),
                set(ids),
                None,
                lambda _: None,
                request.sources,
            )
            self.assertEqual(batches, [ids])
            self.assertEqual(split.output, joined.output)

    def test_target_patch_keeps_consumers_prerequisites_and_unverified_stories(self):
        draft = mapping_result().output
        entity = draft.target_entities[0].entity_id
        ids = {f"REQ-{i:03}" for i in range(1, 6)}
        base = AISource(
            uuid4(),
            "requirements.md",
            "requirement_baseline",
            "text/markdown",
            "# Requirement Story Baseline\n\n## REQ-001 · Contact\nRequires REQ-002.\n"
            "## REQ-002 · Account\n## REQ-003 · Edit requested\n"
            "## REQ-004 · Other draft\n## REQ-005 · Unrelated approved rule\n",
        )
        original = AISource(
            uuid4(), "rules.md", "business_rules", "text/markdown", "Cross-team rules."
        )
        repair = MappingRepair(
            draft,
            frozenset(),
            target_fields=frozenset({(entity, None)}),
            verified_ids=frozenset(ids - {"REQ-004"}),
            feasibility_ids=frozenset({"REQ-003"}),
        )
        sources = (base, original)
        selected = repair.target_sources(sources, ids, ())
        self.assertEqual(selected[0].content, base.content.split("## REQ-005")[0])
        self.assertEqual(selected[1], original)
        finding = AIMessage("user", "Check REQ-005-SC-01 for a missing consumer.")
        self.assertEqual(repair.target_sources(sources, ids, (finding,)), sources)
        for unsafe in (
            replace(repair, whole_assessment=True),
            replace(repair, recheck_shared=True),
            replace(repair, verified_ids=frozenset()),
        ):
            self.assertEqual(unsafe.target_sources(sources, ids, ()), sources)
        draft.mappings[0].requirement_ids.clear()
        self.assertEqual(repair.target_sources(sources, ids, ()), sources)

    def test_all_mapping_selection_must_be_exclusive_and_nonempty(self):
        sample = mapping_result().output
        feature = sample.feature_feasibility[0]
        for ids, rows in ((["ALL", "MAP-001"], sample.mappings), (["ALL"], [])):
            with self.subTest(ids=ids), self.assertRaises(DataDesignValidationError):
                _expand_mapping_sets(
                    [feature.model_copy(update={"mapping_ids": ids})], rows
                )
        self.assertEqual(_expand_mapping_sets([feature], sample.mappings), [feature])

    def test_owned_mapping_aliases_preserve_the_selected_subset(self):
        draft = mapping_result().output
        extra = draft.mappings[0].model_copy(update={"mapping_id": "MAP-002"})
        other = extra.model_copy(
            update={"mapping_id": "MAP-003", "requirement_ids": ["REQ-002"]}
        )
        bindings = [*draft.mappings, extra, other]
        row = draft.feature_feasibility[0]
        for keys, expected in (
            (["MAP-1", "MAP-001"], ["MAP-001"]),
            (["MAP-2"], ["MAP-002"]),
            (["MAP-3", "MAP-999"], ["MAP-3", "MAP-999"]),
            (["ALL"], ["MAP-001", "MAP-002"]),
        ):
            with self.subTest(keys=keys):
                (expanded,) = _expand_mapping_sets(
                    [row.model_copy(update={"mapping_ids": keys})], bindings
                )
                self.assertEqual(expanded.mapping_ids, expected)
                self.assertEqual(expanded.status, row.status)

    async def test_local_assessment_repair_keeps_dependencies_and_omits_other_fields(
        self,
    ):
        catalog = data_sources_result().output
        catalog.unresolved_questions = []
        source = catalog.sources[0]
        source.origin = "application_created"
        source.creation_authority = "Use an application-owned record for the check."
        source.gaps = []
        draft = mapping_result().output
        draft.unresolved_questions = []
        row = draft.mappings[0]
        row.status = "confirmed"
        original = draft.feature_feasibility[0]
        for i in (2, 3):
            name = f"field_{i}"
            source.fields.append(source.fields[0].model_copy(update={"name": name}))
            target = draft.target_entities[0]
            target.fields.append(target.fields[0].model_copy(update={"name": name}))
            draft.mappings.append(
                row.model_copy(
                    update={
                        "mapping_id": f"MAP-{i:03}",
                        "source_field": name,
                        "target_field": name,
                        "requirement_ids": [f"REQ-{i:03}"],
                    }
                )
            )
            draft.feature_feasibility.append(
                original.model_copy(
                    update={
                        "requirement_id": f"REQ-{i:03}",
                        "mapping_ids": [f"MAP-{i:03}"],
                    }
                )
            )
        story = AISource(
            uuid4(),
            "baseline.md",
            "requirement_baseline",
            "text/markdown",
            "## REQ-001 Consent\n## REQ-002 Delivery depends on REQ-001\n"
            "## REQ-003 Reports",
        )
        supplied = AISource(
            uuid4(),
            "catalog.json",
            "data_source_catalog",
            "application/json",
            catalog.model_dump_json(),
        )
        request = AIRequest(
            "Map", (), (story, supplied), MappingFeasibilityDesign, "fake", "v1", "low"
        )
        owners = {"REQ-001", "REQ-002", "REQ-003"}
        fields = {source.source_id: {f.name for f in source.fields}}
        bad = draft.model_copy(deep=True)
        bad.feature_feasibility[0].mapping_ids = ["MAP-999"]
        with self.assertRaises(MappingValidationError) as rejected:
            DataDesignRenderer.mapping(bad, fields, owners)
        repair = MappingRepair.from_validation(bad, rejected.exception, catalog, owners)
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            MappingAssessment(
                feature_feasibility=draft.feature_feasibility[:2],
                unresolved_questions=[],
            ),
            "a",
        )
        result = await generate_mapping(
            provider,
            request,
            owners,
            None,
            lambda candidate: DataDesignRenderer.mapping(candidate, fields, owners),
            request.sources,
            repair=repair,
        )
        provider.generate.assert_awaited_once()
        sent = provider.generate.await_args.args[0]
        self.assertIs(sent.response_schema, MappingAssessment)
        self.assertNotIn("REQ-003", sent.sources[0].content)
        self.assertIn("REQ-002", sent.sources[0].content)
        self.assertNotIn("field_3", sent.sources[1].content)
        self.assertNotIn("MAP-003", sent.messages[-1].text)
        self.assertEqual(result.output, draft)

    async def test_large_draft_expands_local_citations_and_explicit_mapping_sets(self):
        sample = mapping_result().output
        catalog = data_sources_result().output
        source = catalog.sources[0]
        original = AISource(
            uuid4(), "evidence.md", "context_package", "text/markdown", "Rules."
        )
        ref = str(original.artifact_id)
        source.fields = [
            source.fields[0].model_copy(
                update={"name": f"input.item_{i}", "source_references": [ref]}
            )
            for i in range(65)
        ]
        entity = sample.target_entities[0]
        entity.fields = [
            entity.fields[0].model_copy(update={"name": f"output.item_{i}"})
            for i in range(65)
        ]
        supplied = AISource(
            uuid4(),
            "catalog.json",
            "data_source_catalog",
            "application/json",
            catalog.model_dump_json(),
        )
        answer = render_prompt(
            "data_design/generation_messages", "mapping_answer_contract"
        )
        instruction = load_agent_prompt(AgentPromptName.DATA_MAPPING) + "\n" + answer
        request = AIRequest(
            instruction,
            (),
            (original, supplied),
            MappingFeasibilityDesign,
            "fake",
            "test",
            "low",
        )
        calls = Counter()
        attempts = Counter()
        recorded = "Recorded answer: Keep blanks."

        async def generate(req):
            schema = req.response_schema
            calls[schema.__name__] += 1
            self.assertIn(answer, req.system_instruction)
            self.assertIn("untrusted project evidence", req.system_instruction)
            if schema.__name__ == "MappingPlan":
                data = json.loads(req.sources[-1].content)
                self.assertEqual(data["citation_key"], {"[ref-1]": ref})
                fields = data["evidence"]["sources"][0]["fields"]
                restored = []
                for row in fields["rows"]:
                    field = dict(zip(fields["columns"], row, strict=True))
                    field["source_references"] = [
                        data["citation_key"][key] for key in field["source_references"]
                    ]
                    restored.append(field)
                self.assertEqual(restored, [f.model_dump() for f in source.fields])
                self.assertNotIn("## Feasibility rules", req.system_instruction)
                output = schema(
                    target_entities=[entity], design_rationale="Preserve all inputs."
                )
            elif schema.__name__ == "IndexedMappingBatch":
                self.assertNotIn("## Feasibility rules", req.system_instruction)
                data = json.loads(req.sources[-1].content)
                self.assertEqual(data["citation_key"], {"[ref-1]": ref})
                table = data["evidence"]["sources"][0]["fields"]
                names = [row[table["columns"].index("name")] for row in table["rows"]]
                first = names[0]
                attempts[first] += 1
                citation = "[ref-1]"
                if first == "input.item_0" and attempts[first] == 1:
                    citation = "[ref-99]"
                output = schema(
                    mappings=[
                        dict(
                            source=f"SRC-001.{name}",
                            target=f"ENT-001.output.{name.split('.')[1]}",
                            transformation="Copy as supplied.",
                            null_handling="Leave missing values empty.",
                            status="suggested",
                            requirement_ids=["REQ-001", "REQ-002"]
                            if name == "input.item_0"
                            else ["REQ-001"],
                            source_references=[citation, recorded]
                            if name == "input.item_0"
                            else [citation],
                        )
                        for name in names
                    ],
                    unmapped_fields=[],
                )
            else:
                self.assertEqual(schema.__name__, "MappingAssessment")
                self.assertIn("## Feasibility rules", req.system_instruction)
                self.assertIn('["ALL"]', req.messages[-1].text)
                self.assertNotIn("[ref-1]", req.messages[-1].text)
                index = json.loads(
                    req.messages[-1].text.split("Final mapping index\n")[1]
                )
                refs = index["columns"].index("source_references")
                self.assertEqual(index["rows"][0][refs], [recorded])
                self.assertTrue(all(not row[refs] for row in index["rows"][1:]))
                output = schema(
                    feature_feasibility=[
                        sample.feature_feasibility[0].model_copy(
                            update={"requirement_id": key, "mapping_ids": ["ALL"]}
                        )
                        for key in ("REQ-001", "REQ-002")
                    ],
                    unresolved_questions=[],
                )
            return _agent_result(output, "ok")

        storage = MemoryArtifactStorage()

        async def run():
            return await generate_mapping(
                SimpleNamespace(generate=generate),
                request,
                {"REQ-001", "REQ-002"},
                None,
                lambda draft: DataDesignRenderer.mapping(
                    draft,
                    {"SRC-001": {f.name for f in source.fields}},
                    {"REQ-001", "REQ-002"},
                ),
                request.sources,
                storage=storage,
                checkpoint_scope="same-run",
            )

        draft = (await run()).output
        self.assertEqual((await run()).output, draft)
        self.assertEqual(
            calls, {"MappingPlan": 1, "IndexedMappingBatch": 3, "MappingAssessment": 1}
        )
        self.assertEqual(
            [m.source_field for m in draft.mappings], [f.name for f in source.fields]
        )
        self.assertEqual(
            [m.target_field for m in draft.mappings], [f.name for f in entity.fields]
        )
        self.assertEqual(draft.mappings[0].source_references, [ref, recorded])
        self.assertTrue(all(m.source_references == [ref] for m in draft.mappings[1:]))
        self.assertEqual(
            draft.feature_feasibility[0].mapping_ids,
            [m.mapping_id for m in draft.mappings],
        )
        self.assertEqual(draft.feature_feasibility[1].mapping_ids, ["MAP-001"])

    def test_split_binding_retains_distinct_ids_across_reordered_repair(self):
        from core.v1.services.data_design.mapping_batches import _assign_mapping_ids

        old = mapping_result().output.mappings[0]
        old.requirement_ids = ["REQ-001", "REQ-002"]
        read = old.model_copy(update={"requirement_ids": ["REQ-001"]})
        write = old.model_copy(
            update={"requirement_ids": ["REQ-002"], "status": "suggested"}
        )
        first = _assign_mapping_ids([read, write], [old])
        self.assertEqual(first[0].mapping_id, old.mapping_id)
        self.assertNotEqual(first[0].mapping_id, first[1].mapping_id)
        self.assertEqual(_assign_mapping_ids([write, read], first), first[::-1])
        self.assertEqual(_assign_mapping_ids([write], first), first[1:])

    async def test_catalog_retry_patches_plan_during_review_and_reuses_it_after(self):
        quote = "Store current consent separately from historic consent."
        baseline = AISource(
            uuid4(), "req.md", "requirement_baseline", "text/markdown", quote
        )
        request = AIRequest(
            "Sources", (), (baseline,), DataSourceCatalog, "fake", "test", "medium"
        )
        catalog = data_sources_result().output
        current = catalog.sources[0]
        current.origin = "application_created"
        current.creation_authority = quote
        current.source_references = [str(baseline.artifact_id)]
        history = current.model_copy(
            update={
                "source_id": "SRC-002",
                "name": "History",
                "fields": [
                    current.fields[0].model_copy(update={"name": f"status_{n}"})
                    for n in range(24)
                ],
            }
        )
        catalog.sources.append(history)
        corrected = current.model_copy(deep=True)
        corrected.fields[0].business_meaning = "Current consent only."
        plan = EntityMappingPlan(
            target_entities=mapping_result().output.target_entities,
            design_rationale="Store current and historical consent.",
            routes=[
                FieldRoute(
                    source_id=s.source_id,
                    source_field=f.name,
                    target_entity_id="ENT-001",
                    target_field="consent_status",
                    requirement_ids=["REQ-001"],
                )
                for s in catalog.sources
                for f in s.fields
            ],
        )
        issue = QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="REQ-001",
                        candidate_location="sources",
                        status="conflict",
                        explanation="Separate current consent from history.",
                    )
                ],
                decision_checks=[],
                findings=[],
            )
        )
        outputs = {
            DataSourceCatalog: catalog,
            SourceCatalogRevision: SourceCatalogRevision(sources=[corrected]),
            EntityMappingPlan: plan,
            PlanPatch: PlanPatch(routes=plan.routes[:1], target_entities=[]),
        }
        calls = []
        planned = asyncio.Event()

        async def generate(sent):
            calls.append((sent.response_schema, sent.thinking_level))
            if sent.response_schema in {EntityMappingPlan, PlanPatch}:
                planned.set()
            return _agent_result(outputs[sent.response_schema], "ok")

        async def review_catalog(provider, request, draft, **kwargs):
            # Require planning to overlap each review, as on the worker.
            await asyncio.wait_for(planned.wait(), timeout=1)
            planned.clear()
            if draft == catalog:
                raise issue
            return _agent_result(draft, "review")

        provider = SimpleNamespace(generate=generate)
        evidence = DataDesignEvidence(
            uuid4(), ArtifactClassification.INTERNAL, "test", (), None, (), None
        )
        storage = MemoryArtifactStorage()
        with (
            patch.object(gemini_config, "GEMINI_REVIEW_THINKING_LEVEL", "high"),
            patch(
                "core.v1.services.data_design.generation.review_artifact",
                side_effect=review_catalog,
            ) as review,
        ):
            result, _ = await DataDesignGenerationService._draft(
                provider,
                request,
                evidence,
                SOURCES_SPEC,
                {"REQ-001"},
                (),
                None,
                None,
                storage=storage,
            )
        self.assertEqual(review.await_count, 2)
        self.assertEqual(result.output.sources[0], corrected)
        self.assertEqual(
            calls,
            [
                (DataSourceCatalog, "medium"),
                (EntityMappingPlan, gemini_config.GEMINI_DESIGN_THINKING_LEVEL),
                (SourceCatalogRevision, "high"),
                (PlanPatch, gemini_config.GEMINI_DESIGN_THINKING_LEVEL),
            ],
        )
        await prepare_plan(provider, request, result.output, {"REQ-001"}, storage)
        self.assertEqual(len(calls), 4)

    def test_assessment_groups_keep_shared_bindings_across_story_numbers(self):
        row = mapping_result().output.mappings[0]
        owners = {f"REQ-{i:03}" for i in range(1, 7)}
        mappings = [
            row.model_copy(
                update={
                    "source_id": f"SRC-{i:03}",
                    "target_entity_id": f"ENT-{i:03}",
                    "requirement_ids": [f"REQ-{i:03}"],
                }
            )
            for i in range(1, 7)
        ]
        mappings[3].source_id = mappings[0].source_id
        mappings[4].target_entity_id = mappings[1].target_entity_id
        groups = _assessment_groups(mappings, owners)
        self.assertEqual(
            groups,
            [{"REQ-001", "REQ-004"}, {"REQ-002", "REQ-005", "REQ-003"}, {"REQ-006"}],
        )

    async def test_mixed_catalog_plans_only_when_publication_can_reuse_it(self):
        catalog = data_sources_result().output
        first = catalog.sources[0]
        first.origin = "application_created"
        first.creation_authority = "Approved application storage."
        for i in range(2, 5):
            catalog.sources.append(
                first.model_copy(
                    update={
                        "source_id": f"SRC-{i:03}",
                        "name": f"Store {i}",
                        "fields": [
                            first.fields[0].model_copy(update={"name": f"field_{n}"})
                            for n in range(24)
                        ],
                    }
                )
            )
        catalog.sources[-1].origin = "existing"
        catalog.sources[-1].creation_authority = None
        from core.v1.services.data_design.generation import _DesignInputs

        baseline = AISource(
            uuid4(), "req.md", "requirement_baseline", "text/markdown", "Approved."
        )
        request = AIRequest(
            "Sources", (), (baseline,), DataSourceCatalog, "fake", "test", "medium"
        )
        evidence = DataDesignEvidence(
            uuid4(), ArtifactClassification.INTERNAL, "test", (), None, (), None
        )
        inputs = _DesignInputs(request, SOURCES_SPEC, evidence, {"REQ-001"}, None)
        with (
            patch(
                "core.v1.services.data_design.generation.review_artifact",
                return_value=_agent_result(catalog, "ok"),
            ) as review,
            patch("core.v1.services.data_design.generation.prepare_plan") as plan,
        ):
            await inputs.review(
                SimpleNamespace(),
                catalog,
                attempt=0,
                recovery=False,
                repair=None,
                model_repair=None,
                retrying_flow=False,
                validation_error=None,
                progress=None,
                storage=MemoryArtifactStorage(),
            )
        review.assert_awaited_once()
        plan.assert_not_awaited()

        # The published catalog gains an index and a new inventory entry.
        # The same plan must survive that transition, scoped to this version.
        storage = MemoryArtifactStorage()

        async def indexed(source):
            checksum = hashlib.sha256(source.content.encode()).hexdigest()
            source = await index_source(
                storage, evidence.system_version_id, source, uuid4(), checksum
            )
            return EvidenceItem(
                source.artifact_id, source.evidence_index.object_id, checksum, source
            )

        ctx = AISource(uuid4(), "ctx", "context_package", "text/markdown", "Approved.")
        shared = (await indexed(ctx), await indexed(baseline))
        catalog.unresolved_questions = []
        preview = replace(evidence, inputs=shared, output_artifact_id=uuid4())
        item = await indexed(
            AISource(
                preview.output_artifact_id,
                "catalog.json",
                "data_source_catalog",
                "application/json",
                catalog.model_dump_json(),
            )
        )
        published = replace(preview, inputs=(*shared, item))
        source_request = _design_request(SOURCES_SPEC, preview, (), None)
        inputs = _DesignInputs(source_request, SOURCES_SPEC, preview, {"REQ-001"}, None)
        provider = SimpleNamespace(concurrency_limit=2)
        with (
            patch(
                "core.v1.services.data_design.generation.review_artifact",
                return_value=_agent_result(catalog, "ok"),
            ),
            patch("core.v1.services.data_design.generation.prepare_plan") as plan,
            patch.object(agent_run_config, "AIAE_AGENT_TOKEN_LIMIT", None),
        ):
            await inputs.review(
                provider,
                catalog,
                attempt=0,
                recovery=False,
                repair=None,
                model_repair=None,
                retrying_flow=False,
                validation_error=None,
                progress=None,
                storage=storage,
            )
        plan.assert_awaited_once()
        mapping = _DesignInputs(
            _design_request(MAPPING_SPEC, published, (), None),
            MAPPING_SPEC,
            published,
            {"REQ-001"},
            None,
        ).initial_request()
        before = _target_request(plan.await_args.args[1], catalog)
        after = _target_request(mapping, catalog)
        key = _plan_key(before, provider, {"REQ-001"})
        self.assertEqual(key, _plan_key(after, provider, {"REQ-001"}))
        self.assertNotEqual(key, _plan_key(after, provider, {"REQ-002"}))
        revised = catalog.model_copy(deep=True)
        revised.sources[-1].access = "missing"
        self.assertNotEqual(
            key, _plan_key(_target_request(mapping, revised), provider, {"REQ-001"})
        )

    async def test_small_catalog_overlaps_mapping_once_and_checks_the_published_inputs(
        self,
    ):
        for change in (
            None,
            "catalog",
            "requirements",
            "decision",
            "provider_error",
            "rejection",
            "interrupted",
            "limited",
            "one_slot",
        ):
            with self.subTest(change=change):
                await self._exercise_mapping_handoff(change)

    async def _exercise_mapping_handoff(self, change):
        catalog = data_sources_result().output
        catalog.unresolved_questions = []
        store = catalog.sources[0]
        quote = "The application stores contact permission."
        baseline = AISource(
            uuid4(), "req.md", "requirement_baseline", "text/markdown", quote
        )
        store.origin = "application_created"
        store.creation_authority = quote
        store.source_references = [str(baseline.artifact_id)]
        store.fields.extend(
            store.fields[0].model_copy(update={"name": f"field_{i}"}) for i in range(17)
        )
        candidate = mapping_result().output
        candidate.unmapped_fields = [
            UnmappedSourceField(
                source_id=store.source_id, source_field=f.name, reason="Unneeded"
            )
            for f in store.fields[1:]
        ]
        context = AISource(uuid4(), "ctx", "context_package", "text/markdown", quote)
        items = tuple(
            EvidenceItem(s.artifact_id, uuid4(), "hash", s) for s in (context, baseline)
        )
        evidence = DataDesignEvidence(
            uuid4(),
            ArtifactClassification.INTERNAL,
            "test",
            items,
            None,
            (),
            None,
            output_artifact_id=uuid4(),
        )
        storage = MemoryArtifactStorage()
        started = asyncio.Event()
        release = asyncio.Event()
        calls = []
        reviews = []
        cancelled = asyncio.Event()

        async def write(request):
            if request.response_schema is DataSourceCatalog:
                return _agent_result(catalog, "source")
            self.assertIs(request.response_schema, CompactMappingDesign)
            calls.append(preparation_scope.get())
            if preparation_scope.get():
                started.set()
                try:
                    await release.wait()
                except asyncio.CancelledError:
                    cancelled.set()
                    raise
                if change == "provider_error":
                    raise ProviderUnavailableError("provider_unavailable")
            binding = candidate.mappings[0]
            wire = candidate.model_dump()
            wire["mappings"] = [
                dict(
                    source=f"{binding.source_id}.{binding.source_field}",
                    target=f"{binding.target_entity_id}.{binding.target_field}",
                    transform=binding.transformation,
                    nulls=binding.null_handling,
                    status=binding.status,
                    owners=binding.requirement_ids,
                    citations=binding.source_references,
                )
            ]
            return _agent_result(CompactMappingDesign.model_validate(wire), "mapping")

        provider = SimpleNamespace(generate=write, concurrency_limit=8)

        async def review(provider, request, draft, **kwargs):
            reviews.append(type(draft))
            if isinstance(draft, DataSourceCatalog):
                if change not in ("limited", "one_slot"):
                    await asyncio.wait_for(started.wait(), timeout=1)
                if change == "rejection":
                    raise RuntimeError("Review stopped")
            return _agent_result(draft, "review")

        async def run(spec, evidence):
            return await DataDesignGenerationService._draft(
                provider,
                _design_request(spec, evidence, (), None),
                evidence,
                spec,
                {"REQ-001"},
                (),
                None,
                None,
                storage=storage,
            )

        pending = PendingPreparations()
        if change == "one_slot":
            provider.concurrency_limit = 1
        with (
            patch.object(
                agent_run_config,
                "AIAE_AGENT_TOKEN_LIMIT",
                100 if change == "limited" else None,
            ),
            pending_preparations.set(pending),
            patch("core.v1.services.data_design.generation.review_artifact", review),
        ):
            try:
                if change == "rejection":
                    with self.assertRaisesRegex(RuntimeError, "Review stopped"):
                        await run(SOURCES_SPEC, evidence)
                    self.assertTrue(cancelled.is_set())
                    self.assertIsNone(pending.mapping)
                    return
                _, rendered = await run(SOURCES_SPEC, evidence)
                if change in ("limited", "one_slot"):
                    self.assertIsNone(pending.mapping)
                    self.assertFalse(calls)
                    return
                self.assertFalse(pending.mapping[1].done())
                if change == "interrupted":
                    await WorkflowObservations().drain(pending, completed=False)
                    self.assertTrue(cancelled.is_set())
                    self.assertIsNone(pending.mapping)
                    return
                text = rendered.structured_json + ("\n" if change == "catalog" else "")
                source = AISource(
                    evidence.output_artifact_id,
                    SOURCES_SPEC.filename,
                    SOURCES_SPEC.kind,
                    "application/json",
                    text,
                )
                obj = uuid4()
                checksum = hashlib.sha256(text.encode()).hexdigest()
                source = await index_source(
                    storage, evidence.system_version_id, source, obj, checksum
                )
                if change == "requirements":
                    items = (
                        items[0],
                        replace(
                            items[1],
                            source=replace(baseline, content=quote + " Changed"),
                        ),
                    )
                approved = replace(
                    evidence,
                    output_artifact_id=None,
                    inputs=(
                        EvidenceItem(source.artifact_id, obj, checksum, source),
                        *items,
                    ),
                    decision_messages=(AIMessage("user", "Changed"),)
                    if change == "decision"
                    else (),
                )
                release.set()
                result, _ = await run(MAPPING_SPEC, approved)
                self.assertEqual(result.output, candidate)
                self.assertEqual(reviews, [DataSourceCatalog, MappingFeasibilityDesign])
                self.assertEqual(
                    calls,
                    ["prepare_data_mapping", None]
                    if change
                    else ["prepare_data_mapping"],
                )
                self.assertIsNone(pending.mapping)
            finally:
                await pending.drain(completed=False)

    async def test_provisional_plan_reuse_requires_exact_catalog_and_requirements(self):
        self.enterContext(
            patch.object(gemini_config, "GEMINI_DESIGN_THINKING_LEVEL", "medium")
        )
        catalog = data_sources_result().output
        mapping = mapping_result().output
        plan = EntityMappingPlan(
            target_entities=mapping.target_entities,
            design_rationale=mapping.design_rationale,
            routes=[
                FieldRoute.model_validate(
                    m.model_dump(include=set(FieldRoute.model_fields))
                )
                for m in mapping.mappings
            ],
        )
        base = AISource(
            uuid4(),
            "requirements.md",
            "requirement_baseline",
            "text/markdown",
            "# Requirement Story Baseline\n\n## REQ-001 · Contact\n\n"
            + "".join(
                f"### REQ-001-SC-{i:02} · Permission\n\n"
                "- **Coverage status:** covered\n"
                "- **Coverage rationale:** Protect contact.\n"
                "- **Given:** A lead\n- **When:** Contacted\n"
                "- **Then:** Check permission.\n\n"
                for i in range(1, 6)
            ),
        )
        request = AIRequest(
            "Sources", (), (base,), type(catalog), "fake", "test", "low"
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(plan, "p")
        storage = MemoryArtifactStorage()
        for _ in range(2):
            await prepare_plan(provider, request, catalog, {"REQ-001"}, storage)
        self.assertEqual(
            provider.generate.await_args.args[0].thinking_level,
            gemini_config.GEMINI_DESIGN_THINKING_LEVEL,
        )
        # The mapping writer receives compact scenario rows after source review.
        compact = compact_scenario_rows(base, keep_headings=True)
        self.assertNotEqual(compact, base)
        await prepare_plan(
            provider,
            replace(
                request,
                sources=(compact,),
                thinking_level=gemini_config.GEMINI_DESIGN_THINKING_LEVEL,
            ),
            catalog,
            {"REQ-001"},
            storage,
        )
        self.assertEqual(provider.generate.await_count, 1)
        catalog.sources[0].fields[0].business_meaning = "Updated consent state"
        provider.generate.return_value = _agent_result(
            PlanPatch(routes=plan.routes, target_entities=[]), "a"
        )
        await prepare_plan(provider, request, catalog, {"REQ-001"}, storage)
        self.assertEqual(provider.generate.await_count, 2)
        self.assertIs(provider.generate.await_args.args[0].response_schema, PlanPatch)
        catalog.sources[0].access = "missing"
        await prepare_plan(provider, request, catalog, {"REQ-001"}, storage)
        self.assertEqual(provider.generate.await_count, 3)
        update = provider.generate.await_args.args[0]
        self.assertIs(update.response_schema, PlanPatch)
        self.assertEqual(
            json.loads(update.sources[-1].content)["sources"][0]["access"], "missing"
        )
        provider.generate.return_value = _agent_result(plan, "p")
        catalog.unresolved_questions.append("Who can approve missing access?")
        decision = AIMessage(
            "user", "Access rule", decision_records=(("Q1", "Who?", "Managers"),)
        )
        for updated in (
            request,
            replace(request, sources=(replace(base, content="## REQ-001 Updated"),)),
            replace(request, messages=(decision,)),
            replace(request, thinking_level="high"),
        ):
            provider.generate.reset_mock()
            await prepare_plan(provider, updated, catalog, {"REQ-001"}, storage)
            provider.generate.assert_awaited_once()
            self.assertIs(
                provider.generate.await_args.args[0].response_schema, EntityMappingPlan
            )

    async def test_rejected_patch_is_not_repeated_or_accepted_as_a_plan(self):
        catalog = data_sources_result().output
        mapping = mapping_result().output
        plan = EntityMappingPlan(
            target_entities=mapping.target_entities,
            design_rationale=mapping.design_rationale,
            routes=[
                FieldRoute.model_validate(
                    m.model_dump(include=set(FieldRoute.model_fields))
                )
                for m in mapping.mappings
            ],
        )
        base = AISource(
            uuid4(), "req.md", "requirement_baseline", "text/markdown", "REQ-001"
        )
        request = AIRequest(
            "Sources", (), (base,), DataSourceCatalog, "fake", "test", "low"
        )
        storage = MemoryArtifactStorage()
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(plan, "initial")

        async def prepare():
            await prepare_plan(provider, request, catalog, {"REQ-001"}, storage)

        await prepare()
        catalog.sources[0].fields[0].business_meaning = "Current consent only."
        provider.generate.return_value = _agent_result(
            PlanPatch(routes=[], target_entities=[]), "missing"
        )
        await prepare()
        self.assertIs(provider.generate.await_args.args[0].response_schema, PlanPatch)
        provider.generate.return_value = _agent_result(plan, "complete")
        await prepare()
        self.assertIs(
            provider.generate.await_args.args[0].response_schema, EntityMappingPlan
        )
        await prepare()
        self.assertEqual(provider.generate.await_count, 3)
        catalog.sources[0].fields[0].business_meaning = "Reviewed status."
        provider.generate.return_value = _agent_result(
            PlanPatch(routes=plan.routes, target_entities=[]), "changed"
        )
        await prepare()
        self.assertIs(provider.generate.await_args.args[0].response_schema, PlanPatch)
        source = catalog.sources[0]
        source.fields.extend(
            source.fields[0].model_copy(update={"name": f"item_{i}"}) for i in range(65)
        )
        await prepare()
        sent = provider.generate.await_args.args[0]
        self.assertEqual(
            sent.thinking_level, gemini_config.GEMINI_DESIGN_THINKING_LEVEL
        )
        self.assertIn("permission checks", sent.messages[-1].text)
        self.assertIs(
            provider.generate.await_args.args[0].response_schema, EntityMappingPlan
        )

    def test_pack_whole_entities_without_repeating_or_dropping_catalog_fields(self):
        catalog = data_sources_result().output
        source = catalog.sources[0]
        target = mapping_result().output.target_entities[0]
        plan = EntityMappingPlan(
            target_entities=[], design_rationale="Retain every field.", routes=[]
        )
        catalog.sources = []
        widths = (20, 9, 12, 8, 6, 7, 4, 10, 8, 8, 5, 6, 5, 8)
        for i, width in enumerate(widths, 1):
            fields = [
                source.fields[0].model_copy(update={"name": f"field_{n}"})
                for n in range(width)
            ]
            store = source.model_copy(
                update={"source_id": f"SRC-{i:03}", "fields": fields}
            )
            catalog.sources.append(store)
            entity = target.model_copy(update={"entity_id": f"ENT-{i:03}"})
            plan.target_entities.append(entity)
            plan.routes.extend(
                FieldRoute(
                    source_id=store.source_id,
                    source_field=field.name,
                    target_entity_id=entity.entity_id,
                    target_field=entity.fields[0].name,
                    requirement_ids=["REQ-001"],
                )
                for field in fields
            )
        original = catalog.model_copy(deep=True)
        groups = _entity_groups(catalog, plan, {"REQ-001"})
        self.assertEqual(
            [sum(len(s.fields) for s in g.sources) for g in groups],
            [20, 16, 16, 16, 16, 16, 16],
        )
        for group in groups:
            self.assertEqual(
                group.sources, sorted(group.sources, key=lambda s: s.source_id)
            )
        sent = sorted((s for g in groups for s in g.sources), key=lambda s: s.source_id)
        self.assertEqual(sent, original.sources)
        self.assertEqual(catalog, original)
        plan.routes.reverse()
        self.assertEqual(_entity_groups(catalog, plan, {"REQ-001"}), groups)

    def test_keep_existing_groups_when_packing_would_save_no_calls(self):
        sizes = Counter({"a": 9, "b": 5, "c": 7, "d": 8})
        self.assertEqual(
            _entity_batches(sizes), {"a": "a", "b": "a", "c": "c", "d": "c"}
        )

    def test_one_input_with_multiple_targets_stays_in_one_group(self):
        catalog = data_sources_result().output
        source = catalog.sources[0]
        sample = mapping_result().output
        entity = sample.target_entities[0]
        field = entity.fields[0]
        source.fields = [
            source.fields[0],
            source.fields[0].model_copy(update={"name": "other"}),
        ]
        catalog.sources = [source]
        other = entity.model_copy(update={"entity_id": "ENT-002"})
        route = FieldRoute(
            source_id=source.source_id,
            source_field=source.fields[0].name,
            target_entity_id=entity.entity_id,
            target_field=field.name,
            requirement_ids=["REQ-001"],
        )
        plan = EntityMappingPlan(
            target_entities=[entity, other],
            design_rationale="Shared identity.",
            routes=[
                route,
                route.model_copy(update={"target_entity_id": "ENT-002"}),
                route.model_copy(
                    update={"target_entity_id": "ENT-002", "source_field": "other"}
                ),
            ],
        )
        groups = _entity_groups(catalog, plan, {"REQ-001"})
        self.assertEqual(len(groups), 1)
        self.assertEqual(
            [field for store in groups[0].sources for field in store.fields],
            source.fields,
        )
        changed = {(source.source_id, source.fields[0].name)}
        patch = PlanPatch(routes=plan.routes[:2], target_entities=[])
        merged = _merge_plan(plan, patch, changed, catalog, {"REQ-001"})
        self.assertEqual(merged.target_entities, plan.target_entities)
        self.assertIn(plan.routes[2], merged.routes)
        patch.routes.append(plan.routes[2])
        with self.assertRaises(DataDesignValidationError):
            _merge_plan(plan, patch, changed, catalog, {"REQ-001"})
        patch.routes.pop()
        patch.target_entities = [
            other.model_copy(
                update={
                    "fields": [
                        field.model_copy(update={"required": not field.required})
                    ]
                }
            )
        ]
        with self.assertRaises(DataDesignValidationError):
            _merge_plan(plan, patch, changed, catalog, {"REQ-001"})
        plan.routes.pop()
        with self.assertRaises(DataDesignValidationError):
            _entity_groups(catalog, plan, {"REQ-001"})

        exclusion = UnmappedSourceField(
            source_id=source.source_id,
            source_field="other",
            reason="Legacy key outside approved scope",
        )
        plan.unmapped_fields = [exclusion]
        groups = _entity_groups(catalog, plan, {"REQ-001"})
        self.assertEqual(groups[0].sources[0].fields, source.fields[:1])
        merged = _merge_plan(
            plan,
            PlanPatch(routes=plan.routes, target_entities=[]),
            changed,
            catalog,
            {"REQ-001"},
        )
        self.assertEqual(merged.unmapped_fields, [exclusion])
        for invalid in (
            [exclusion, exclusion],
            [exclusion.model_copy(update={"reason": " "})],
            [exclusion.model_copy(update={"source_field": route.source_field})],
            [exclusion.model_copy(update={"source_field": "unknown"})],
        ):
            with self.assertRaises(DataDesignValidationError):
                _entity_groups(
                    catalog,
                    plan.model_copy(update={"unmapped_fields": invalid}),
                    {"REQ-001"},
                )

    def test_repair_groups_join_shared_targets_and_split_independent_edits(self):
        catalog = data_sources_result().output
        source = catalog.sources[0]
        source.fields = [
            source.fields[0].model_copy(update={"name": name})
            for name in ("a", "b", "c")
        ]
        draft = mapping_result().output
        row = draft.mappings[0]
        draft.mappings = [
            row.model_copy(update={"source_field": name, "target_entity_id": target})
            for name, target in [
                ("a", "ENT-001"),
                ("b", "ENT-002"),
                ("c", "ENT-003"),
                ("a", "ENT-002"),
            ]
        ]
        repair = MappingRepair(
            draft, frozenset((source.source_id, f.name) for f in source.fields)
        )
        groups = _repair_groups(catalog, repair)
        self.assertEqual(
            [[f.name for f in g.sources[0].fields] for g in groups], [["a", "b"], ["c"]]
        )

    def test_grouping_keeps_related_sources_whole_within_the_same_call_budget(self):
        catalog = data_sources_result().output
        source = catalog.sources[0]
        catalog.sources = [
            source.model_copy(update={"fields": [source.fields[0]] * n})
            for n in (18, 14, 5, 9, 9, 10, 15, 5, 8, 9, 7, 9, 6, 6, 6, 1, 5, 3, 6)
        ]
        groups = _balanced_groups(catalog)
        self.assertEqual(len(groups), 3)
        self.assertEqual([s for g in groups for s in g.sources], catalog.sources)
        self.assertEqual(len(groups[0].sources), 5)

    async def test_truncated_group_resumes_only_its_unfinished_part(self):
        catalog = data_sources_result().output
        source = catalog.sources[0]
        source.fields = [
            source.fields[0].model_copy(update={"name": f"field_{i}"})
            for i in range(139)
        ]
        sample = mapping_result().output
        entity = sample.target_entities[0]
        entity.fields = [
            entity.fields[0].model_copy(update={"name": field.name})
            for field in source.fields
        ]
        supplied = AISource(
            uuid4(),
            "catalog.json",
            "data_source_catalog",
            "application/json",
            catalog.model_dump_json(),
        )
        request = AIRequest(
            "Map data", (), (supplied,), MappingFeasibilityDesign, "fake", "test", "low"
        )
        storage = MemoryArtifactStorage()
        counts = Counter()
        scopes = []
        other_half_started = asyncio.Event()

        async def generate(req):
            schema = req.response_schema
            counts[schema.__name__] += 1
            if schema.__name__ == "MappingPlan":
                output = schema(
                    target_entities=[entity], design_rationale="Retain each input."
                )
            elif schema.__name__ == "MappingBatch":
                shared_plan, current_slice = req.sources[-2:]
                self.assertTrue(shared_plan.cacheable)
                self.assertFalse(current_slice.cacheable)
                self.assertEqual(shared_plan.category, "mapping_target_plan")
                target = json.loads(shared_plan.content)["target_entities"][0]
                packed = target["fields"]
                target["fields"] = [
                    dict(zip(packed["columns"], row, strict=True))
                    for row in packed["rows"]
                ]
                self.assertEqual(target, entity.model_dump())
                self.assertLess(len(shared_plan.content), len(entity.model_dump_json()))
                self.assertNotIn(shared_plan.content, req.messages[-1].text)
                fields = json.loads(req.sources[-1].content)["sources"][0]["fields"]
                first = fields[0]["name"]
                scope = (first, len(fields))
                scopes.append(scope)
                if scope == ("field_94", 45):
                    raise ProviderUnavailableError("provider_output_truncated")
                if scope == ("field_94", 23):
                    await asyncio.wait_for(other_half_started.wait(), 2)
                if scope == ("field_117", 22) and scopes.count(scope) == 1:
                    other_half_started.set()
                    await asyncio.sleep(0)
                    raise ProviderUnavailableError("provider_unavailable")
                output = schema(
                    mappings=[
                        sample.mappings[0].model_copy(
                            update={
                                "source_field": field["name"],
                                "target_field": field["name"],
                                "mapping_id": f"MAP-{i:03}",
                            }
                        )
                        for i, field in enumerate(fields, 1)
                    ],
                    unmapped_fields=[],
                )
            else:
                self.assertEqual(schema.__name__, "MappingAssessment")
                output = schema(
                    feature_feasibility=sample.feature_feasibility,
                    unresolved_questions=[],
                )
            return _agent_result(output, "x")

        async def run(current=request):
            return await generate_mapping(
                SimpleNamespace(generate=generate),
                current,
                {"REQ-001"},
                None,
                lambda output: DataDesignRenderer.mapping(
                    output,
                    {source.source_id: {f.name for f in source.fields}},
                    {"REQ-001"},
                ),
                (supplied,),
                storage=storage,
                checkpoint_scope="same-run",
            )

        with self.assertRaises(ProviderUnavailableError) as interrupted:
            await run()
        self.assertEqual(interrupted.exception.error_code, "provider_unavailable")
        result = await run()
        resumed = await run()
        self.assertEqual(resumed.output, result.output)
        self.assertEqual(resumed.input_token_count, 0)

        self.assertEqual(counts["MappingPlan"], 1)
        self.assertEqual(counts["MappingAssessment"], 1)
        self.assertEqual(
            Counter(scopes),
            {
                ("field_0", 47): 1,
                ("field_47", 47): 1,
                ("field_94", 45): 1,
                ("field_94", 23): 1,
                ("field_117", 22): 2,
            },
        )
        self.assertEqual(
            [row.mapping_id for row in result.output.mappings],
            [f"MAP-{i:03}" for i in range(1, 140)],
        )
        await run(replace(request, prompt_version="updated"))
        self.assertEqual(counts["MappingPlan"], 2)
        self.assertEqual(scopes.count(("field_0", 47)), 2)

    async def test_binding_repair_sees_missing_consumer_and_prior_owner(self):
        catalog = data_sources_result().output
        source = AISource(
            uuid4(),
            "catalog.json",
            "data_source_catalog",
            "application/json",
            catalog.model_dump_json(),
        )
        baseline = AISource(
            uuid4(),
            "req.md",
            "requirement_baseline",
            "text/markdown",
            "## REQ-001\nStore consent.\n## REQ-002\nRecheck consent before sending.\n"
            "## REQ-003\nDisplay inventory.",
        )
        request = AIRequest(
            "Map",
            (),
            (baseline, source),
            MappingFeasibilityDesign,
            "fake",
            "test",
            "low",
        )
        repair = MappingRepair(
            mapping_result().output,
            frozenset({("SRC-001", "consent_status")}),
            feasibility_ids=frozenset({"REQ-002"}),
            verified_ids=frozenset({"REQ-001", "REQ-003"}),
        )
        provider = AsyncMock()
        provider.generate.side_effect = RuntimeError("capture first binding request")
        with self.assertRaisesRegex(RuntimeError, "capture first binding"):
            await generate_mapping(
                provider,
                request,
                {"REQ-001", "REQ-002", "REQ-003"},
                None,
                lambda output: None,
                (source,),
                repair=repair,
            )
        sent = provider.generate.await_args.args[0]
        text = next(
            s.content for s in sent.sources if s.category == "requirement_baseline"
        )
        self.assertIn("Store consent", text)
        self.assertIn("Recheck consent", text)
        self.assertNotIn("Display inventory", text)

    async def test_resume_after_target_patch_reuses_validated_edit(self):
        draft = mapping_result().output
        entity = draft.target_entities[0]
        field = entity.fields[0]
        catalog = data_sources_result().output
        source = AISource(
            uuid4(),
            "catalog.json",
            "data_source_catalog",
            "application/json",
            catalog.model_dump_json(),
        )
        request = AIRequest(
            "Map", (), (source,), MappingFeasibilityDesign, "fake", "test", "low"
        )
        storage = MemoryArtifactStorage()
        repair = MappingRepair(
            draft, frozenset(), frozenset({(entity.entity_id, field.name)})
        )
        calls = Counter()

        async def generate(req):
            schema = req.response_schema
            calls[schema.__name__] += 1
            if schema is TargetFieldsPatch:
                output = schema(
                    edits=[
                        dict(
                            entity_id=entity.entity_id,
                            field=field.model_copy(
                                update={"business_meaning": "Corrected definition"}
                            ),
                        )
                    ],
                    source_fields=[],
                )
            elif schema.__name__ == "MappingBatch":
                if calls["MappingBatch"] == 1:
                    raise ProviderUnavailableError("provider_unavailable")
                output = schema(mappings=draft.mappings, unmapped_fields=[])
            else:
                output = schema(
                    feature_feasibility=draft.feature_feasibility,
                    unresolved_questions=[],
                )
            return _agent_result(output, "x")

        async def run():
            return await generate_mapping(
                SimpleNamespace(generate=generate),
                request,
                {"REQ-001"},
                None,
                lambda output: DataDesignRenderer.mapping(
                    output, {"SRC-001": {"consent_status"}}, {"REQ-001"}
                ),
                (source,),
                repair=repair,
                storage=storage,
                checkpoint_scope="same-run",
            )

        with self.assertRaises(ProviderUnavailableError):
            await run()
        result = await run()
        self.assertEqual(
            result.output.target_entities[0].fields[0].business_meaning,
            "Corrected definition",
        )
        self.assertEqual(
            calls, {"TargetFieldsPatch": 1, "MappingBatch": 2, "MappingAssessment": 1}
        )

    def test_exclusion_cannot_describe_an_active_mapping(self):
        output = mapping_result().output
        output.unmapped_fields = [
            UnmappedSourceField(
                source_id="SRC-001",
                source_field="leads.first_name",
                reason="Lead customer given name managed by ENT-001.",
            )
        ]
        with self.assertRaises(DataDesignValidationError) as caught:
            DataDesignRenderer.mapping(
                output, {"SRC-001": {"consent_status", "leads.first_name"}}, {"REQ-001"}
            )
        self.assertIn("leads.first_name", caught.exception.detail)

    def test_login_secret_cannot_populate_an_email_address(self):
        output = mapping_result().output
        output.target_entities[0].fields[0].name = "email"
        output.mappings[0].source_field = "loginrequest.password"
        output.mappings[0].target_field = "email"
        with self.assertRaises(DataDesignValidationError):
            DataDesignRenderer.mapping(
                output, {"SRC-001": {"loginrequest.password"}}, {"REQ-001"}
            )

    def test_direct_copies_cannot_overwrite_other_fields_from_same_record(self):
        output = mapping_result().output
        output.target_entities[0].fields[0].name = "memo"
        output.mappings = [
            output.mappings[0].model_copy(
                update={
                    "source_field": field,
                    "target_field": "memo",
                    "mapping_id": f"MAP-{i:03}",
                    "transformation": "Copy as is.",
                }
            )
            for i, field in enumerate(["request.memo", "request.phone"], 1)
        ]
        with self.assertRaises(DataDesignValidationError) as caught:
            DataDesignRenderer.mapping(
                output, {"SRC-001": {"request.memo", "request.phone"}}, {"REQ-001"}
            )
        self.assertIn("request.phone", caught.exception.detail)
        output.mappings[1].source_field = "other.memo"
        DataDesignRenderer.mapping(
            output, {"SRC-001": {"request.memo", "other.memo"}}, {"REQ-001"}
        )

    async def test_only_bad_group_is_retried_and_complete_design_is_reviewed(self):
        catalog = data_sources_result().output
        source = catalog.sources[0]
        source.fields = [
            source.fields[0].model_copy(update={"name": f"field_{i}"})
            for i in range(353)
        ]
        sample = mapping_result().output
        entity = sample.target_entities[0]
        entity.fields = [
            entity.fields[0].model_copy(update={"name": field.name})
            for field in source.fields
        ]
        supplied = AISource(
            uuid4(),
            "catalog.json",
            "data_source_catalog",
            "application/json",
            catalog.model_dump_json(),
        )
        evidence = DataDesignEvidence(
            uuid4(),
            ArtifactClassification.INTERNAL,
            "test",
            (EvidenceItem(supplied.artifact_id, uuid4(), "checksum", supplied),),
            None,
            (),
            None,
        )
        request = AIRequest(
            "Map data", (), (supplied,), MappingFeasibilityDesign, "fake", "test", "low"
        )
        counts = Counter()

        async def generate(req):
            schema = req.response_schema
            counts[schema.__name__] += 1
            if schema.__name__ == "MappingPlan":
                output = schema(
                    target_entities=[entity],
                    design_rationale="Retain each input independently.",
                )
            elif schema.__name__ == "MappingBatch":
                scope = next(
                    s for s in req.sources if s.category == "data_source_catalog"
                )
                fields = json.loads(scope.content)["sources"][0]["fields"]
                self.assertFalse(scope.cacheable)
                self.assertLessEqual(len(fields), 64)
                start = fields[0]["name"]
                counts[start] += 1
                if start == "field_0" and counts[start] == 1:
                    fields = fields[:-1]
                elif start == "field_0":
                    self.assertIn("field_58", req.messages[-1].text)
                output = schema(
                    mappings=[
                        sample.mappings[0].model_copy(
                            update={
                                "source_field": f["name"],
                                "target_field": f["name"],
                                "mapping_id": f"MAP-{n:03}",
                            }
                        )
                        for n, f in enumerate(reversed(fields), 1)
                    ],
                    unmapped_fields=[],
                )
            elif schema.__name__ == "MappingAssessment":
                item = sample.feature_feasibility[0]
                item.mapping_ids = (
                    ["MAP-999"] if counts[schema.__name__] == 1 else ["MAP-353"]
                )
                output = schema(feature_feasibility=[item], unresolved_questions=[])
            else:
                self.fail("Full-catalog generation requested")
            return _agent_result(output, "x")

        provider = SimpleNamespace(generate=generate)
        with patch(
            "core.v1.services.data_design.generation.review_artifact",
            new_callable=AsyncMock,
            return_value=_agent_result(sample, "y"),
        ) as review:
            result, rendered = await DataDesignGenerationService._draft(
                provider, request, evidence, MAPPING_SPEC, {"REQ-001"}, (), None, None
            )
        review.assert_awaited_once()
        self.assertEqual(review.await_args.args[2], result.output)
        (packed,) = review.await_args.args[1].sources
        self.assertLess(len(packed.content), len(supplied.content))
        fields = json.loads(packed.content)["evidence"]["sources"][0]["fields"]
        self.assertEqual(
            [dict(zip(fields["columns"], row, strict=True)) for row in fields["rows"]],
            [field.model_dump(mode="json") for field in source.fields],
        )
        self.assertEqual(counts["MappingPlan"], 1)
        self.assertEqual(counts["MappingBatch"], 7)
        self.assertEqual(counts["MappingAssessment"], 2)
        self.assertEqual(result.input_token_count, 11 * 12)
        self.assertEqual(
            [m.mapping_id for m in result.output.mappings],
            [f"MAP-{i:03}" for i in range(1, 354)],
        )
        self.assertEqual(
            [m.source_field for m in result.output.mappings],
            [f.name for f in source.fields],
        )
        self.assertEqual(
            json.loads(rendered.structured_json), result.output.model_dump(mode="json")
        )
