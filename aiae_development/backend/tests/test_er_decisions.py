"""Exercise compact ER generations without a provider or project database."""

import json
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import _review_candidate
from core.v1.services.data_design.evidence import design_prompt_sources
from core.v1.services.data_design.generation import (
    DataDesignGenerationService,
    _apply_design_revision,
    _edit_context,
    _model_key,
)
from core.v1.services.data_design.model_draft import (
    EntityCorrections,
    LocalDecisionError,
    ModelDecisions,
    expand_model,
    model_draft_request,
)
from core.v1.services.data_design.model_repair import (
    ModelRepair,
    restore_bindings,
    restore_model_references,
)
from core.v1.services.data_design.rendering import (
    DataDesignRenderer,
    DataDesignValidationError,
    ModelValidationError,
)
from core.v1.services.data_design.schemas import (
    DataModelRevision,
    EntityField,
    EntityRelationshipDesign,
    RecoveryRecord,
    Relationship,
    UniqueRule,
)
from core.v1.services.data_design.specs import MODEL_SPEC
from core.v1.services.delivery_stages.storage_summary import (
    has_storage_constraints,
    storage_summary,
)
from tests.agent_stream_results import _agent_result
from tests.test_data_design_lifecycle import (
    data_sources_result,
    flow_result,
    mapping_result,
    model_result,
)


def large_design(count=64):
    mapping = mapping_result().output
    target = mapping.target_entities[0]
    field = target.fields[0]
    target.fields.extend(
        field.model_copy(update={"name": f"item_{i}"}) for i in range(1, count)
    )
    row = mapping.mappings[0]
    row.source_references = [str(uuid4())]
    mapping.mappings.extend(
        row.model_copy(
            update={
                "mapping_id": f"MAP-{i + 1:03}",
                "target_field": f"item_{i}",
                "source_field": f"item_{i}",
            }
        )
        for i in range(1, count)
    )
    decisions = ModelDecisions(
        **model_result().output.model_dump(exclude={"entities"}),
        entities=[
            dict(
                entity_id=target.entity_id,
                entity_kind="record",
                fields=[
                    dict(
                        name=f.name,
                        primary_key=False,
                        unique=False,
                        data_classification="internal",
                        evidence_status="approved",
                    )
                    for f in reversed(target.fields)
                ],
            )
        ],
    )
    return mapping, decisions


class ERDecisionTests(unittest.IsolatedAsyncioTestCase):
    def test_only_confirmed_empty_storage_omits_database_guidance(self):
        mapping = mapping_result().output
        mapping.target_entities = []
        mapping.mappings = []
        mapping.unresolved_questions = []
        flow = flow_result().output
        flow.unresolved_questions = []
        model = EntityRelationshipDesign(
            design_rationale="Read-only data",
            entities=[],
            relationships=[],
            data_controls=[],
            unresolved_questions=[],
        )
        sources = tuple(
            AISource(uuid4(), kind, kind, "application/json", value.model_dump_json())
            for kind, value in (
                ("data_mapping_feasibility", mapping),
                ("data_flow_design", flow),
                ("entity_relationship_design", model),
            )
        )
        self.assertFalse(has_storage_constraints(sources))
        self.assertTrue(has_storage_constraints(sources[:-1]))
        model.data_controls = ["Keep the access log for 30 days."]
        controlled = replace(sources[-1], content=model.model_dump_json())
        self.assertTrue(has_storage_constraints((*sources[:-1], controlled)))

    def test_small_confirmed_contract_inherits_fields_and_rejects_omissions(self):
        mapping, decisions = large_design(3)
        request = AIRequest("ER", (), (), EntityRelationshipDesign, "fake", "v1", "low")
        self.assertIs(model_draft_request(request, mapping), request)
        mapping.unresolved_questions = []
        for row in mapping.mappings:
            row.status = "confirmed"
        self.assertIs(
            model_draft_request(request, mapping).response_schema, ModelDecisions
        )
        model = expand_model(decisions, mapping)
        self.assertEqual(len(model.entities[0].fields), 3)
        decisions.entities[0].fields.pop()
        with self.assertRaises(ModelValidationError) as invalid:
            expand_model(decisions, mapping)
        self.assertIn("exactly once", invalid.exception.detail)
        mapping.mappings.pop()
        self.assertIs(model_draft_request(request, mapping), request)

    def test_architecture_writer_reuses_mapped_fields_but_retains_keys_and_controls(
        self,
    ):
        mapping, decisions = large_design()
        mapping.unresolved_questions = []
        model = expand_model(decisions, mapping)
        model.unresolved_questions = []
        model.entities[0].fields[0].primary_key = True
        original = (
            AISource(
                uuid4(),
                "Mapping",
                "data_mapping_feasibility",
                "application/json",
                mapping.model_dump_json(),
            ),
            AISource(
                uuid4(),
                "ER",
                "entity_relationship_design",
                "application/json",
                model.model_dump_json(),
            ),
        )
        prepared = design_prompt_sources(original)
        mapped, compact = storage_summary(original, prepared)
        self.assertIs(mapped, prepared[0])
        self.assertLess(len(compact.content), len(prepared[1].content))
        self.assertIn(str(mapped.artifact_id), compact.content)
        self.assertIn("mapped_fields_by_classification", compact.content)
        self.assertIn(model.data_controls[0], compact.content)
        self.assertIn(model.entities[0].fields[0].name, compact.content)
        self.assertIn("primary_key", compact.content)
        self.assertEqual(json.loads(original[1].content), model.model_dump(mode="json"))
        self.assertIs(storage_summary(original[:1], prepared), prepared)
        incomplete = mapping.model_copy(deep=True)
        incomplete.mappings.pop()
        for content in ("{}", incomplete.model_dump_json()):
            with self.subTest(incomplete_size=len(content)):
                partial = (replace(mapped, content=content), prepared[1])
                self.assertIs(storage_summary(original, partial), partial)
        model.unresolved_questions = ["Check retention."]
        doubtful = (original[0], replace(original[1], content=model.model_dump_json()))
        self.assertIs(storage_summary(doubtful, prepared), prepared)

    def test_malformed_route_inputs_keep_the_original_request(self):
        cases = [
            {
                "scenario_id": f"REQ-001-SC-{n:02d}",
                "trigger_step_id": "STEP-001",
                "result_step_ids": ["STEP-001"],
            }
            for n in range(1, 31)
        ]
        for change in (
            {"scenario_id": cases[0]["scenario_id"]},
            {"trigger_step_id": "STEP-002"},
            {"result_step_ids": "STEP-001"},
            {"additional_runs": {"rows": [], "columns": ["new_policy"]}},
            {"future_policy": "preserve"},
        ):
            with self.subTest(change=change):
                graph = {
                    "steps": [{"step_id": "STEP-001"}],
                    "scenario_paths": [*cases[:-1], {**cases[-1], **change}],
                }
                flow = AISource(
                    uuid4(),
                    "flow",
                    "data_flow_design",
                    "application/json",
                    json.dumps({"evidence": graph}),
                )
                request = AIRequest(
                    "ER", (), (flow,), EntityRelationshipDesign, "fake", "v1", "low"
                )
                self.assertIs(model_draft_request(request, None), request)

    def test_fresh_er_preserves_path_conditions_and_non_flow_cases(self):
        mapping, _ = large_design()
        mapping.unresolved_questions = []
        baseline = AISource(
            uuid4(),
            "baseline",
            "requirement_baseline",
            "text/markdown",
            "## REQ-001 · Consent\n- **Rule:** Keep withdrawal history.\n"
            "### REQ-001-SC-01 · Flow\nReject duplicate withdrawal events.\n"
            "### REQ-001-SC-02 · Handover\nKeep this exception.\n",
        )
        graph = {
            "steps": {
                "columns": ["step_id", "actor", "transitions", "requirement_ids"],
                "rows": [["STEP-001", "Operator", [], ["REQ-001"]]],
            },
            "scenario_paths": {
                "columns": ["scenario_id", "trigger_step_id", "result_step_ids"],
                "rows": [["REQ-001-SC-01", "STEP-001", ["STEP-001"]]],
            },
            "non_flow_scenarios": [{"scenario_id": "REQ-001-SC-02"}],
        }
        flow = AISource(
            uuid4(),
            "flow",
            "data_flow_design",
            "application/json",
            json.dumps({"evidence": graph}),
        )
        request = AIRequest(
            "ER", (), (baseline, flow), EntityRelationshipDesign, "fake", "v1", "low"
        )
        scoped, retained = model_draft_request(request, mapping).sources
        self.assertIs(retained, flow)
        self.assertIn("Reject duplicate withdrawal events.", scoped.content)
        self.assertIn("Keep this exception", scoped.content)
        self.assertIn("Keep withdrawal history", scoped.content)
        self.assertIs(scoped, baseline)
        self.assertEqual(
            model_draft_request(replace(request, recovery=True), mapping),
            replace(request, recovery=True),
        )
        for bad in (
            ["REQ-001-SC-01", "STEP-001", ["STEP-999"]],
            ["REQ-001-SC-01", "STEP-999", ["STEP-001"]],
        ):
            graph["scenario_paths"]["rows"][0] = bad
            invalid = replace(flow, content=json.dumps({"evidence": graph}))
            draft = model_draft_request(
                replace(request, sources=(baseline, invalid)), mapping
            )
            self.assertIs(draft.sources[0], baseline)

    def test_model_citation_keys_must_resolve_within_the_current_prompt(self):
        mapping, decisions = large_design()
        original = AISource(
            uuid4(),
            "mapping",
            "data_mapping_feasibility",
            "application/json",
            mapping.model_dump_json(),
        )
        citation = f"[source.txt | {uuid4()}]"
        context = AISource(
            uuid4(),
            "context",
            "context_package",
            "text/plain",
            f"Claim {citation}\n" * 10,
        )
        sources = (original, context)
        request = AIRequest(
            "ER",
            (),
            design_prompt_sources(sources),
            EntityRelationshipDesign,
            "fake",
            "v1",
            "low",
        )
        model = expand_model(decisions, mapping)
        model.relationships = [
            Relationship(
                relationship_id="REL-001",
                from_entity_id="ENT-001",
                to_entity_id="ENT-001",
                from_field="item_1",
                to_field="item_2",
                cardinality="many_to_many",
                source_references=["[cite-1]", "[ref-1]", "REQ-001"],
            )
        ]
        expanded = restore_model_references(model, request, sources)
        self.assertEqual(
            expanded.relationships[0].source_references,
            [citation, mapping.mappings[0].source_references[0], "REQ-001"],
        )
        self.assertEqual(model.relationships[0].source_references[0], "[cite-1]")
        self.assertIs(restore_model_references(expanded, None, ()), expanded)

        # A different table can assign the same label to a different document.
        other = replace(
            original, artifact_id=uuid4(), content=large_design()[0].model_dump_json()
        )
        both = (*sources, other)
        conflict = replace(request, sources=design_prompt_sources(both))
        legacy = replace(
            request, messages=(AIMessage("assistant", model.model_dump_json()),)
        )
        for prompt in (conflict, legacy, None):
            with self.assertRaises(DataDesignValidationError) as invalid:
                restore_model_references(model, prompt, both)
            self.assertIn("REL-001", invalid.exception.detail)
        for unknown in ("[ref-99]", "[cite-2]", "file [ref-1]", "[ref-1]#path"):
            model.relationships[0].source_references = [unknown]
            with (
                self.subTest(unknown=unknown),
                self.assertRaises(DataDesignValidationError),
            ):
                restore_model_references(model, request, sources)

    def test_er_review_keeps_real_quote_locations_and_omits_hidden_citations(self):
        mapping, decisions = large_design()
        model = expand_model(decisions, mapping)
        item = model.entities[0]
        ref, hidden = str(uuid4()), str(uuid4())
        for field in item.fields:
            field.source_references = [ref]
        model.entities.insert(
            0, item.model_copy(deep=True, update={"entity_id": "ENT-002"})
        )
        model.entities[0].fields[0].source_references = [hidden]
        request = AIRequest("ER", (), (), EntityRelationshipDesign, "fake", "v1", "low")
        wire, locations = _review_candidate(
            request, model, None, {"entities": {1}}, True
        )
        self.assertNotIn(hidden, wire)
        data = json.loads(wire)
        self.assertEqual(data.pop("source_ids"), {"S1": ref})
        self.assertIsNone(data["entities"][0])
        self.assertEqual(
            locations["/entities/1/fields/0/rationale"], item.fields[0].rationale
        )
        self.assertEqual(locations["/entities/1/fields/0/source_references/0"], ref)
        for field in data["entities"][1]["fields"]:
            self.assertEqual(field["source_references"], ["S1"])
            field["source_references"] = [ref]
        self.assertEqual(data["entities"][1], item.model_dump(mode="json"))

    def test_model_patch_context_preserves_all_fields_and_decisions(self):
        mapping, decisions = large_design()
        model = expand_model(decisions, mapping)
        model.entities[0].fields[0].rationale = "A scoped exception."
        text = _edit_context(model, set())
        self.assertLess(len(text), len(model.model_dump_json()))
        content = json.loads(text)["evidence"]
        table = content["entities"][0]["fields"]
        content["entities"][0]["fields"] = [
            dict(zip(table["columns"], row, strict=True)) for row in table["rows"]
        ]
        self.assertEqual(model.model_dump(mode="json"), content)

    def test_named_decisions_expand_to_the_same_individual_fields(self):
        mapping, original = large_design()
        mapping.target_entities[0].fields[1].required = False
        mapping.target_entities[0].fields[1].business_meaning = "Individual meaning"
        fields = original.entities[0].fields
        fields[0].data_classification = "restricted"
        fields[-1].primary_key = True
        compact = original.model_copy(deep=True)
        group = compact.entities[0].fields[1]
        group.same_decision_for = [field.name for field in fields[2:-1]]
        compact.entities[0].fields = [fields[0], group, fields[-1]]
        saved = compact.model_dump_json()
        self.assertLess(len(saved), len(original.model_dump_json()) // 2)
        expanded = expand_model(ModelDecisions.model_validate_json(saved), mapping)
        self.assertEqual(expanded, expand_model(original, mapping))
        self.assertNotIn("same_decision_for", expanded.model_dump_json())
        self.assertFalse(expanded.entities[0].fields[-2].required)
        self.assertEqual(
            expanded.entities[0].fields[-2].rationale, "Individual meaning"
        )
        self.assertEqual(compact.model_dump_json(), saved)

    def test_grouping_rejects_ambiguous_fields_and_independent_decisions(self):
        mapping, draft = large_design(3)
        entity = draft.entities[0]
        first, second, third = entity.fields
        first.same_decision_for = [second.name]
        for update in (
            {"same_decision_for": ["unknown"]},
            {"same_decision_for": [first.name]},
            {"same_decision_for": [second.name, third.name]},
            {"primary_key": True},
            {"unique": True},
            {"evidence_status": "observed"},
            {"evidence_status": "proposed"},
            {"evidence_status": "unresolved"},
            {"rationale": "This one has a different meaning."},
            {"source_references": ["separate citation"]},
        ):
            entity.fields = [first.model_copy(update=update), third]
            with self.subTest(update=update), self.assertRaises(ModelValidationError):
                expand_model(draft, mapping)
        entity.fields = [first]
        with self.assertRaises(ModelValidationError):
            expand_model(draft, mapping)
        entity.fields = [first, third]
        mapping.mappings = [
            row for row in mapping.mappings if row.target_field != second.name
        ]
        with self.assertRaises(ModelValidationError):
            expand_model(draft, mapping)

    def test_compact_model_retains_pending_assignment_beside_decision_actor(self):
        mapping, draft = large_design(1)
        actor = mapping.target_entities[0].fields[0]
        actor.name = draft.entities[0].fields[0].name = "decided_by"
        actor.required = False
        mapping.mappings[0].target_field = actor.name
        assignment = EntityField(
            name="assigned_to",
            primary_key=False,
            unique=False,
            data_classification="internal",
            evidence_status="proposed",
            data_type="string",
            required=True,
            mapping_ids=[],
            generated_by={"source_id": "SRC-001", "step_ids": ["STEP-001"]},
            rationale="Current assignee while a request awaits a decision.",
        )
        draft.entities[0].additional_fields = [assignment]
        draft.data_controls = [
            "Check the current assignment and overrides before saving decided_by."
        ]
        expanded = expand_model(draft, mapping)
        saved, pending = expanded.entities[0].fields
        self.assertEqual((saved.name, saved.required), ("decided_by", False))
        self.assertEqual(saved.mapping_ids, ["MAP-001"])
        self.assertEqual(pending, assignment)
        self.assertEqual(expanded.data_controls, draft.data_controls)
        self.assertEqual(len(mapping.target_entities[0].fields), 1)

    def test_unspecified_timeout_equality_survives_model_expansion(self):
        mapping, decisions = large_design()
        decisions.data_controls = [
            "Check expiry before refresh. Active below 30 minutes and expired above."
        ]
        decisions.unresolved_questions = ["Does exactly 30 minutes expire the session?"]
        model = expand_model(decisions, mapping)
        self.assertEqual(model.data_controls, decisions.data_controls)
        self.assertEqual(model.unresolved_questions, decisions.unresolved_questions)
        for prompt in (
            load_agent_prompt(AgentPromptName.DATA_MODEL),
            render_prompt("data_design/generation_messages", "data_model_review_focus"),
            load_agent_prompt(AgentPromptName.TEST_CASES),
        ):
            text = " ".join(prompt.split())
            self.assertIn("If equality is ambiguous", text)
            self.assertIn("activity definition and comparison operator", text)
            self.assertNotIn("including equality", text)
            self.assertNotIn(">= T", text)

    def test_unbound_fields_need_evidence_together(self):
        mapping, decisions = large_design(4)
        mapping.mappings = mapping.mappings[:1]
        draft = expand_model(decisions, mapping)
        draft.entities[0].fields[0].evidence_status = "observed"
        draft.entities[0].fields[1].rationale = "Unverified additional claim."
        with self.assertRaises(ModelValidationError) as rejected:
            DataDesignRenderer.model(draft, {"ENT-001"}, {})
        for name in ("item_1", "item_2", "item_3"):
            self.assertIn(name, rejected.exception.detail)
        source = str(uuid4())
        bound = restore_bindings(draft, mapping, mapping_id=source)
        observed, different, approved, mapped = bound.entities[0].fields
        self.assertEqual(
            approved.source_references, [source + "#/target_entities/0/fields/1"]
        )
        for field in (observed, different, mapped):
            self.assertFalse(field.source_references)
        self.assertFalse(draft.entities[0].fields[2].source_references)

    async def test_compact_initial_generation_reviews_full_fields_once(self):
        mapping, decisions = large_design()
        catalog_id = uuid4()
        for row in mapping.mappings:
            row.source_references = [str(catalog_id)]
        decisions.entities[0].fields[0].rationale = "An explicit exception."
        decisions.entities[0].fields[0].source_references = ["[ref-1]"]
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result(decisions, "a"))
        )
        sources = tuple(
            AISource(
                catalog_id if kind == "data_source_catalog" else uuid4(),
                kind,
                kind,
                "application/json",
                output.model_dump_json(),
            )
            for kind, output in (
                ("data_source_catalog", data_sources_result().output),
                ("data_mapping_feasibility", mapping),
                ("data_flow_design", flow_result().output),
            )
        )
        evidence = SimpleNamespace(
            inputs=[SimpleNamespace(source=s) for s in sources],
            prior=None,
            raw_context=None,
            generation_messages=(),
            decision_messages=(),
            review_messages=(),
        )
        request = AIRequest(
            load_agent_prompt(MODEL_SPEC.prompt),
            (),
            sources,
            EntityRelationshipDesign,
            "fake",
            "v1",
            "medium",
        )
        with patch(
            "core.v1.services.data_design.generation.review_artifact",
            return_value=_agent_result(model_result().output, "b"),
        ) as review:
            result, rendered = await DataDesignGenerationService._draft(
                provider, request, evidence, MODEL_SPEC, {"REQ-001"}, (), None, None
            )
        provider.generate.assert_awaited_once()
        self.assertIs(
            provider.generate.await_args.args[0].response_schema, ModelDecisions
        )
        review.assert_awaited_once()
        author = " ".join(
            provider.generate.await_args.args[0].system_instruction.split()
        )
        reviewer = " ".join(review.await_args.kwargs["focus"].split())
        for policy in (author, reviewer):
            self.assertIn("citation_key", policy)
            self.assertIn("[ref-N]", policy)
            self.assertIn("pending assignee", policy)
            self.assertIn("individual overrides", policy)
            self.assertIn("stable actor identities", policy)
            self.assertIn("effective value", policy)
            self.assertIn("audit history", policy)
            self.assertIn("historical calculations", policy)
        self.assertIn("additional_fields", author)
        self.assertIn("optional draft link becomes mandatory", author)
        self.assertIn(
            "a missing approval, a different target and a changed payload", reviewer
        )
        self.assertEqual(result.output, review.await_args.args[2])
        self.assertEqual(
            result.output,
            EntityRelationshipDesign.model_validate_json(rendered.structured_json),
        )
        fields = result.output.entities[0].fields
        self.assertEqual(fields[0].source_references, [str(catalog_id)])
        self.assertEqual(decisions.entities[0].fields[0].source_references, ["[ref-1]"])
        self.assertEqual(fields[0].mapping_ids, ["MAP-064"])
        self.assertEqual(fields[0].rationale, "An explicit exception.")
        self.assertEqual(fields[-1].mapping_ids, ["MAP-001"])
        self.assertEqual(
            fields[-1].rationale, mapping.target_entities[0].fields[0].business_meaning
        )
        self.assertLess(
            len(decisions.model_dump_json()), len(result.output.model_dump_json())
        )
        self.assertIn("citation_key", design_prompt_sources(sources)[1].content)

    async def test_invalid_field_group_retries_only_its_entity_before_full_review(self):
        mapping, decisions = large_design()
        other = mapping.target_entities[0].model_copy(deep=True)
        other.entity_id, other.name = "ENT-002", "Preferences"
        other.fields = other.fields[:2]
        mapping.target_entities.append(other)
        for i in range(len(other.fields)):
            mapping.mappings.append(
                mapping.mappings[i].model_copy(
                    update={
                        "target_entity_id": other.entity_id,
                        "mapping_id": f"MAP-{65 + i:03}",
                    }
                )
            )
        repaired = decisions.entities[0].model_copy(deep=True)
        repaired.entity_id = other.entity_id
        repaired.fields = repaired.fields[-2:]
        decisions.entities.append(repaired)
        valid = expand_model(decisions, mapping)
        invalid = decisions.model_copy(deep=True)
        damaged = invalid.entities[-1]
        damaged.fields[0].same_decision_for = [damaged.fields[-1].name]
        damaged.fields[0].unique = True
        damaged.fields.pop()
        sources = tuple(
            AISource(uuid4(), kind, kind, "application/json", out.model_dump_json())
            for kind, out in (
                ("data_source_catalog", data_sources_result().output),
                ("data_mapping_feasibility", mapping),
                ("data_flow_design", flow_result().output),
            )
        )
        evidence = SimpleNamespace(
            inputs=[SimpleNamespace(source=s) for s in sources],
            prior=None,
            raw_context=None,
            generation_messages=(),
            decision_messages=(),
            review_messages=(),
        )
        request = AIRequest(
            "ER", (), sources, EntityRelationshipDesign, "fake", "v1", "medium"
        )

        async def respond(req):
            if req.response_schema is ModelDecisions:
                return _agent_result(invalid, "c")
            self.assertIs(req.response_schema, EntityCorrections)
            self.assertTrue(req.recovery)
            self.assertIn("ENT-002", req.messages[-1].text)
            self.assertNotIn("item_63", req.messages[-1].text)
            return _agent_result(req.response_schema(entities=[repaired]), "d")

        provider = SimpleNamespace(generate=AsyncMock(side_effect=respond))
        with patch(
            "core.v1.services.data_design.generation.review_artifact",
            return_value=_agent_result(valid, "b"),
        ) as review:
            result, _ = await DataDesignGenerationService._draft(
                provider, request, evidence, MODEL_SPEC, {"REQ-001"}, (), None, None
            )
        self.assertEqual(provider.generate.await_count, 2)
        review.assert_awaited_once()
        self.assertEqual(review.await_args.args[2], valid)
        self.assertEqual(result.output, valid)
        self.assertTrue(damaged.fields[0].unique)

    async def test_missing_small_entity_keeps_other_decisions_and_relationships(self):
        mapping, decisions = large_design()
        other = mapping.target_entities[0].model_copy(deep=True)
        other.entity_id, other.name = "ENT-002", "Preferences"
        other.fields = other.fields[:1]
        mapping.target_entities.append(other)
        choice = decisions.entities[0].model_copy(
            update={
                "entity_id": other.entity_id,
                "fields": decisions.entities[0].fields[-1:],
            }
        )
        with self.assertRaises(LocalDecisionError) as failure:
            expand_model(decisions, mapping)
        self.assertEqual(failure.exception.entities, {other.entity_id})
        provider = SimpleNamespace(
            generate=AsyncMock(
                return_value=_agent_result(EntityCorrections(entities=[choice]), "edit")
            )
        )
        request = AIRequest(
            "ER", (), (), EntityRelationshipDesign, "fake", "v1", "medium"
        )
        repaired = await failure.exception.correct(provider, request, mapping)
        provider.generate.assert_awaited_once()
        self.assertEqual(
            repaired.output,
            expand_model(
                decisions.model_copy(
                    update={"entities": [*decisions.entities, choice]}
                ),
                mapping,
            ),
        )
        self.assertEqual(len(decisions.entities), 1)
        decisions.entities.append(decisions.entities[0])
        with self.assertRaises(ModelValidationError) as duplicate:
            expand_model(decisions, mapping)
        self.assertNotIsInstance(duplicate.exception, LocalDecisionError)

    async def test_compact_repair_rejects_outside_tables_duplicates_and_bad_groups(
        self,
    ):
        mapping, decisions = large_design()
        request = AIRequest(
            "ER", (), (), EntityRelationshipDesign, "fake", "v1", "medium"
        )
        entity = decisions.entities[0]
        unknown = entity.model_copy(update={"entity_id": "ENT-999"})
        invalid = entity.model_copy(deep=True)
        invalid.fields[0].same_decision_for = ["unmapped"]
        reject = LocalDecisionError(decisions, {entity.entity_id: "Choice conflict"})
        for rows in ([unknown], [entity, entity], [invalid]):
            provider = SimpleNamespace(
                generate=AsyncMock(
                    return_value=_agent_result(EntityCorrections(entities=rows), "f")
                )
            )
            with self.assertRaises(ModelValidationError):
                await reject.correct(provider, request, mapping)
            provider.generate.assert_awaited_once()
        decisions.entities = [invalid]
        with self.assertRaises(ModelValidationError) as broad:
            expand_model(decisions, mapping)
        self.assertNotIsInstance(broad.exception, LocalDecisionError)

    def test_unknown_decision_cannot_inherit_approved_values(self):
        mapping, decisions = large_design()
        decisions.entities[0].fields[0].name = "unknown"
        with self.assertRaises(ModelValidationError):
            expand_model(decisions, mapping)

    def test_er_mapping_context_shares_exact_repeated_column_values(self):
        mapping, _ = large_design()
        source = AISource(
            uuid4(),
            "mapping",
            "data_mapping_feasibility",
            "application/json",
            mapping.model_dump_json(),
        )
        (prompt,) = design_prompt_sources((source,))
        table = json.loads(prompt.content)["evidence"]["mappings"]
        self.assertIn("groups", table)
        self.assertEqual(
            sum(len(g["rows"]) for g in table["groups"]), len(mapping.mappings)
        )
        self.assertEqual(source.content, mapping.model_dump_json())

    def test_er_preparation_binds_actual_field_decision_prompt(self):
        mapping, _ = large_design()
        inputs = SimpleNamespace(
            approved_mapping=mapping,
            original_sources=(),
            evidence=SimpleNamespace(system_version_id=uuid4()),
            requirement_ids={"REQ-001"},
        )
        request = AIRequest(
            "ER", (), (), EntityRelationshipDesign, "model", "v1", "medium"
        )
        key = _model_key(self, inputs, request)
        with patch(
            "core.v1.services.data_design.model_draft.render_prompt",
            return_value="Updated field decisions.",
        ):
            self.assertNotEqual(key, _model_key(self, inputs, request))

    def test_composite_and_conditional_rules_patch_without_field_replacement(self):
        mapping, decisions = large_design()
        original = expand_model(decisions, mapping)
        rules = [
            UniqueRule(fields=["item_1", "item_2"]),
            UniqueRule(fields=["item_3"], condition="the record is active"),
        ]
        patch = DataModelRevision(
            entities=[],
            relationships=[],
            remove_ids=[],
            rule_edits=[dict(entity_id="ENT-001", unique_rules=rules)],
        )
        changed = _apply_design_revision(original, patch)
        self.assertFalse(original.entities[0].unique_rules)
        self.assertEqual(changed.entities[0].fields, original.entities[0].fields)
        self.assertEqual(changed.entities[0].unique_rules, rules)
        self.assertFalse(ModelRepair(original, {"REQ-001"}).changed_entities(changed))
        targets = {
            row.mapping_id: (row.target_entity_id, row.target_field)
            for row in mapping.mappings
        }
        DataDesignRenderer.model(changed, {"ENT-001"}, targets)
        for invalid in [
            ["unknown", "item_2"],
            ["item_1", "item_1"],
            ["item_1"],
            ["item_2", "item_1"],
        ]:
            changed.entities[0].unique_rules = [rules[0], UniqueRule(fields=invalid)]
            with self.assertRaises(ModelValidationError):
                DataDesignRenderer.model(changed, {"ENT-001"}, targets)

    def test_patch_review_keeps_recovery_neighbors_and_hides_unrelated_entities(self):
        mapping = mapping_result().output
        flow = flow_result().output
        model = model_result().output
        model.entities.extend(
            model.entities[0].model_copy(deep=True, update={"entity_id": f"ENT-00{i}"})
            for i in (2, 3, 4)
        )
        model.relationships = [
            Relationship(
                relationship_id="REL-001",
                from_entity_id="ENT-001",
                to_entity_id="ENT-002",
                from_field="consent_status",
                to_field="consent_status",
                cardinality="unknown",
                status="proposed",
                rationale="Pending association.",
            )
        ]
        model.recovery_records = [
            RecoveryRecord(
                entity_id="ENT-004",
                identity_fields=["consent_status"],
                resume_trigger="On restart",
                recovery_rule="Check the saved status.",
            )
        ]
        inputs = tuple(
            AISource(uuid4(), kind, kind, "text/plain", content)
            for kind, content in (
                ("data_mapping_feasibility", mapping.model_dump_json()),
                ("data_flow_design", flow.model_dump_json()),
                ("requirement_baseline", "## REQ-001 Consent\n## REQ-002 Unrelated"),
            )
        )
        request = AIRequest(
            "review", (), inputs, EntityRelationshipDesign, "test", "v1", "medium"
        )
        options = dict(
            focus="Check model", required_coverage_ids={"REQ-001", "REQ-002"}
        )
        repair = ModelRepair(model, {"REQ-001"})
        updated = model.model_copy(deep=True)
        extra = (
            updated.entities[0]
            .fields[0]
            .model_copy(
                update={
                    "name": "note",
                    "mapping_ids": [],
                    "evidence_status": "proposed",
                }
            )
        )
        updated.entities[0].fields.append(extra)
        _, scoped = repair.review(request, options, updated, inputs)
        self.assertEqual(
            scoped["review_rows"], {"entities": {0, 1, 3}, "relationships": {0}}
        )
        self.assertNotIn("thinking_level", scoped)
        updated.entities[3].fields[0].rationale = "Changes the restart record."
        self.assertEqual(
            repair.review(request, options, updated, inputs), (request, options)
        )
