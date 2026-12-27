"""Exercise compact ER generations without a provider or project database."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.data_design.evidence import design_prompt_sources
from core.v1.services.data_design.generation import (
    DataDesignGenerationService,
    _apply_design_revision,
)
from core.v1.services.data_design.model_draft import ModelDecisions, expand_model
from core.v1.services.data_design.model_repair import ModelRepair, restore_bindings
from core.v1.services.data_design.rendering import (
    DataDesignRenderer,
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
        decisions.entities[0].fields[0].rationale = "An explicit exception."
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result(decisions, "a"))
        )
        sources = tuple(
            AISource(uuid4(), kind, kind, "application/json", output.model_dump_json())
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

    def test_unknown_decision_cannot_inherit_approved_values(self):
        mapping, decisions = large_design()
        decisions.entities[0].fields[0].name = "unknown"
        with self.assertRaises(ModelValidationError):
            expand_model(decisions, mapping)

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
