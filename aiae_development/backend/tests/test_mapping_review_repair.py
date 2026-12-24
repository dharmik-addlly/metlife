"""Exercise a final reviewer rejection after every local mapping check succeeds."""

import json
import unittest
from collections import Counter
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.data_design.evidence import (
    DataDesignEvidence,
    EvidenceItem,
    compact_flow_sources,
    compact_mapping_sources,
)
from core.v1.services.data_design.generation import (
    DataDesignGenerationService,
    _local_mapping_fix,
    _mapping_review,
    _simple_catalog,
    _simple_mapping,
)
from core.v1.services.data_design.mapping_repair import (
    MappingRepair,
    TargetFieldsPatch,
    mapping_scope,
)
from core.v1.services.data_design.rendering import DataDesignValidationError
from core.v1.services.data_design.schemas import (
    MappingFeasibilityDesign,
    UnmappedSourceField,
)
from core.v1.services.data_design.specs import MAPPING_SPEC
from tests.agent_stream_results import _agent_result
from tests.test_data_design_lifecycle import data_sources_result, mapping_result
from utils.v1.enum import ArtifactClassification


def rejection(location):
    return QualityReviewError(
        ArtifactQualityReview.model_validate(
            {
                "coverage": [
                    {
                        "evidence": "Import references",
                        "status": "covered",
                        "candidate_location": "mappings",
                        "explanation": "Source rows present.",
                    }
                ],
                "decision_checks": [],
                "findings": [
                    {
                        "item_key": "REQ-001",
                        "location": location,
                        "issue": "The conversion loses the original reference.",
                        "evidence": "REQ-001 retains the original reference.",
                        "correction": "Keep the original reference.",
                        "severity": "material",
                        "confidence": "high",
                    }
                ],
            }
        )
    )


class ReviewRepairTests(unittest.IsolatedAsyncioTestCase):
    def test_patch_review_retains_only_explicit_independent_passes(self):
        draft = mapping_result().output
        draft.mappings.append(
            draft.mappings[0].model_copy(
                update={
                    "mapping_id": "MAP-002",
                    "source_field": "region",
                    "target_field": "region",
                    "requirement_ids": ["REQ-002"],
                }
            )
        )
        draft.feature_feasibility.append(
            draft.feature_feasibility[0].model_copy(
                update={"requirement_id": "REQ-002", "mapping_ids": ["MAP-002"]}
            )
        )
        baseline = AISource(
            uuid4(),
            "requirements.md",
            "requirement_baseline",
            "text/markdown",
            "## REQ-001 Consent\n### REQ-001-SC-01 Decision\n"
            "## REQ-002 Region\n## Assumptions\nShared rule",
        )
        request = AIRequest(
            "Map", (), (baseline,), MappingFeasibilityDesign, "fake", "test", "low"
        )
        options = {"focus": "Review", "required_coverage_ids": {"REQ-001", "REQ-002"}}
        review = rejection("MAP-001").review
        fixed = draft.model_copy(deep=True)
        fixed.mappings[0].transformation = "Preserve the original decision."
        uncertain = MappingRepair.from_review(draft, review)
        self.assertIsNone(uncertain.review_scope(fixed, request.sources))
        review.coverage[0].evidence = "REQ-002 region"
        repair = MappingRepair.from_review(draft, review)
        scoped, checks = _mapping_review(request, options, repair, fixed)
        self.assertEqual(checks["required_coverage_ids"], {"REQ-001"})
        self.assertEqual(
            checks["review_rows"], {"mappings": {0}, "feature_feasibility": {0}}
        )
        self.assertIn("REQ-001-SC-01", scoped.sources[0].content)
        self.assertIn("Shared rule", scoped.sources[0].content)
        self.assertNotIn("REQ-002", scoped.sources[0].content)
        self.assertIn("REQ-002", request.sources[0].content)
        doc = AISource(uuid4(), "policy.pdf", "business_rules", "text/plain", "Rules")
        full = replace(request, sources=(*request.sources, doc))
        selected = replace(repair, supplemental_ids=frozenset())
        limited, _ = _mapping_review(full, options, selected, fixed)
        self.assertNotIn(doc, limited.sources)
        broader, _ = _mapping_review(
            full, options, replace(selected, verified_ids=frozenset()), fixed
        )
        self.assertEqual(broader, full)
        self.assertIsNone(repair.review_scope(fixed, ()))
        upstream = replace(
            baseline,
            content=baseline.content.replace("Consent", "Consent depends on REQ-002"),
        )
        self.assertEqual(
            mapping_scope((upstream,), {"REQ-001"}, options["required_coverage_ids"]),
            ({"REQ-001"}, (upstream,)),
        )
        for text in (
            "## REQ-001 Only one story",
            baseline.content.replace("Region", "Uses REQ-001"),
        ):
            self.assertEqual(
                mapping_scope(
                    (replace(baseline, content=text),),
                    {"REQ-001"},
                    options["required_coverage_ids"],
                )[0],
                options["required_coverage_ids"],
            )
        fixed.unresolved_questions.append("Which regions may be served?")
        self.assertIsNone(repair.review_scope(fixed, request.sources))
        fixed.unresolved_questions.pop()
        fixed.mappings[0].target_field = "region"
        self.assertIsNone(repair.review_scope(fixed, request.sources))

    def test_citation_key_survives_removal_of_last_story(self):
        citation = f"[policy.pdf | {uuid4()}]"
        text = (
            f"## REQ-001 First\nKeep this {citation}\n"
            f"## REQ-002 Last\nSkip this {citation}\nAnother {citation}"
        )
        baseline = AISource(
            uuid4(), "requirements.md", "requirement_baseline", "text/markdown", text
        )
        compact = compact_mapping_sources((baseline,))
        _, (filtered,) = mapping_scope(compact, {"REQ-001"}, {"REQ-001", "REQ-002"})
        self.assertIn("Keep this [cite-1]", filtered.content)
        self.assertIn(f"[cite-1] = {citation}", filtered.content)
        self.assertNotIn("Skip this", filtered.content)
        self.assertEqual(baseline.content, text)

    def test_supplemental_evidence_requires_valid_selection(self):
        source = AISource(uuid4(), "notes", "source_document", "text/plain", "Notes")
        shared = replace(source, artifact_id=uuid4(), category="context_package")
        review = rejection("MAP-001").review
        for ids, expected in (
            (None, (shared, source)),
            (["unknown"], (shared, source)),
            ([], (shared,)),
            ([str(source.artifact_id)], (shared, source)),
        ):
            review.findings[0].repair_source_ids = ids
            repair = MappingRepair.from_review(mapping_result().output, review)
            self.assertEqual(repair.patch_sources((shared, source)), expected)

    def test_patch_filters_real_business_upload_categories(self):
        brd = AISource(uuid4(), "BRD", "business_requirements", "text/plain", "BRD")
        rules = replace(brd, artifact_id=uuid4(), category="business_rules")
        review = rejection("MAP-001").review
        review.findings[0].repair_source_ids = [str(rules.artifact_id)]
        repair = MappingRepair.from_review(mapping_result().output, review)
        self.assertEqual(repair.patch_sources((brd, rules)), (rules,))

    def test_light_review_requires_known_application_data_and_confirmed_bindings(self):
        catalog = data_sources_result().output
        source = catalog.sources[0]
        source.origin = "application_created"
        source.creation_authority = "The application stores this record."
        source.fields[0].availability = "described"
        self.assertTrue(_simple_catalog(catalog, {"REQ-001"}))
        source.fields[0].availability = "unknown"
        self.assertFalse(_simple_catalog(catalog, {"REQ-001"}))
        draft = mapping_result().output
        draft.mappings[0].status = "confirmed"
        self.assertTrue(_simple_mapping(draft))
        draft.mappings[0].status = "suggested"
        self.assertFalse(_simple_mapping(draft))

    def test_locations_include_exclusions_and_multi_target_inputs_once(self):
        draft = mapping_result().output
        draft.mappings.append(
            draft.mappings[0].model_copy(
                update={"mapping_id": "MAP-002", "target_field": "permission_history"}
            )
        )
        draft.unmapped_fields = [
            UnmappedSourceField(
                source_id="SRC-002",
                source_field="bounce_flag",
                reason="No current use.",
            )
        ]
        findings = [
            rejection("mappings -> MAP-001 and MAP-002").review.findings[0],
            rejection("$.unmapped_fields[0].reason").review.findings[0],
        ]
        repair = MappingRepair.from_findings(draft, findings)
        self.assertEqual(
            repair.fields, {("SRC-001", "consent_status"), ("SRC-002", "bounce_flag")}
        )
        findings.append(rejection("target_entities[0]").review.findings[0])
        self.assertIsNone(MappingRepair.from_findings(draft, findings))

    def test_repair_groups_explicit_sibling_edits_in_one_correction(self):
        draft = mapping_result().output
        entity = draft.target_entities[0]
        first = entity.fields[0]
        entity.fields.extend(
            first.model_copy(update={"name": name}) for name in ("owner", "accepted_at")
        )
        finding = rejection(r"\/target_entities\/0\/fields\/0").review.findings[0]
        finding.correction = (
            "Change required to false on /target_entities/0/fields/0, "
            "/target_entities/0/fields/1 and /target_entities/0/fields/2."
        )
        repair = MappingRepair.from_findings(draft, [finding])
        self.assertEqual(
            repair.target_fields, {(entity.entity_id, f.name) for f in entity.fields}
        )
        finding.correction = "See /target_entities/0/fields/1 for comparison."
        repair = MappingRepair.from_findings(draft, [finding])
        self.assertEqual(repair.target_fields, {(entity.entity_id, first.name)})

    async def run_repair(
        self,
        locations,
        enabled=True,
        patch_field=None,
        extra=False,
        questions=(),
        expect_full=False,
        invalid_assessment=None,
    ):
        catalog = data_sources_result().output
        source = catalog.sources[0]
        source.fields = [
            source.fields[0].model_copy(update={"name": f"ref_{i}"}) for i in range(75)
        ]
        sample = mapping_result().output
        assessments = []
        if extra:
            sample.feature_feasibility.append(
                sample.feature_feasibility[0].model_copy(
                    update={
                        "requirement_id": "REQ-002",
                        "mapping_ids": [],
                        "data_dependency": "none",
                        "data_dependency_rationale": "No data input.",
                        "status": "fully_feasible",
                        "additional_data_needed": [],
                    }
                )
            )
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
            (EvidenceItem(supplied.artifact_id, uuid4(), "hash", supplied),),
            None,
            (),
            None,
        )
        baseline = AISource(
            uuid4(),
            "requirements.md",
            "requirement_baseline",
            "text/markdown",
            "## REQ-001 References\n## REQ-002 Independent story",
        )
        request = AIRequest(
            "Map",
            (),
            (baseline, supplied) if extra else (supplied,),
            MappingFeasibilityDesign,
            "fake",
            "test",
            "low",
        )
        counts = Counter()
        scopes = []
        reviewed = []

        async def generate(req):
            schema = req.response_schema
            counts[schema.__name__] += 1
            if schema.__name__ == "MappingPlan":
                output = schema(
                    target_entities=[entity], design_rationale="Preserve references."
                )
            elif schema.__name__ == "TargetFieldsPatch":
                output = schema.model_validate(
                    {
                        "edits": [
                            {
                                "entity_id": entity.entity_id,
                                "field": {
                                    **entity.fields[0].model_dump(),
                                    "name": patch_field or "advisor_brief_priority",
                                    "business_meaning": "Revised field definition",
                                },
                            }
                        ],
                        "source_fields": [],
                    }
                )
            elif schema.__name__ == "MappingBatch":
                fields = json.loads(req.sources[-1].content)["sources"][0]["fields"]
                scopes.append([f["name"] for f in fields])
                output = schema(
                    mappings=[
                        sample.mappings[0].model_copy(
                            update={
                                "mapping_id": f"MAP-{i:03}",
                                "source_field": field["name"],
                                "target_field": field["name"],
                                "transformation": f"Conversion {len(reviewed)}",
                            }
                        )
                        for i, field in enumerate(fields, 1)
                    ],
                    unmapped_fields=[],
                )
            else:
                self.assertEqual(schema.__name__, "MappingAssessment")
                text = req.messages[-1].text.split("Approved requirement IDs\n", 1)[1]
                ids = json.loads(text.splitlines()[0])
                assessments.append(set(ids))
                if not reviewed and len(assessments) == 1:
                    raw = req.messages[-1].text.split("Final mapping index\n", 1)[1]
                    packed = json.loads(raw)
                    decoded = [
                        dict(zip(packed["columns"], row, strict=True))
                        for row in packed["rows"]
                    ]
                    self.assertEqual(len(decoded), 75)
                    self.assertEqual(decoded[-1]["mapping_id"], "MAP-075")
                    self.assertIn("null_handling", decoded[0])
                    self.assertLess(
                        len(raw), len(json.dumps(decoded, separators=(",", ":")))
                    )
                output = schema(
                    feature_feasibility=[
                        row
                        for row in sample.feature_feasibility
                        if row.requirement_id in ids
                    ],
                    unresolved_questions=list(questions) if not reviewed else ["New?"],
                )
                if invalid_assessment:
                    if len(assessments) == 1 and invalid_assessment == "missing":
                        output.feature_feasibility.pop(0)
                    elif len(assessments) == 1:
                        output.feature_feasibility[0] = output.feature_feasibility[
                            0
                        ].model_copy(update={"mapping_ids": ["MAP-999"]})
                    else:
                        self.assertEqual(ids, ["REQ-001"])
                        self.assertNotIn("REQ-002", req.sources[0].content)
                        self.assertIn(
                            "Missing" if invalid_assessment == "missing" else "MAP-999",
                            str(req.messages),
                        )
            return _agent_result(output, "x")

        async def review(provider, req, candidate, **kwargs):
            if (
                reviewed
                and extra
                and not expect_full
                and candidate.unresolved_questions == reviewed[0].unresolved_questions
            ):
                self.assertEqual(kwargs["required_coverage_ids"], {"REQ-001"})
                self.assertEqual(kwargs["review_rows"]["feature_feasibility"], {0})
                self.assertNotIn("REQ-002", req.sources[0].content)
            else:
                self.assertNotIn("review_rows", kwargs)
                self.assertEqual(
                    req, replace(request, sources=compact_flow_sources(request.sources))
                )
            self.assertEqual(len(candidate.mappings), 75)
            reviewed.append(candidate)
            if len(reviewed) <= len(locations):
                error = rejection(locations[len(reviewed) - 1])
                if extra:
                    error.review.coverage[0].evidence = "REQ-002 Independent story"
                raise error
            return _agent_result(sample, "y")

        with (
            patch.object(gemini_config, "AIAE_MAPPING_SCOPED_REPAIR_ENABLED", enabled),
            patch(
                "core.v1.services.data_design.generation.review_artifact",
                side_effect=review,
            ),
        ):
            result, _ = await DataDesignGenerationService._draft(
                SimpleNamespace(generate=generate),
                request,
                evidence,
                MAPPING_SPEC,
                {"REQ-001", "REQ-002"} if extra else {"REQ-001"},
                (),
                None,
                None,
            )
        if extra:
            all_ids = {"REQ-001", "REQ-002"}
            self.assertEqual(
                assessments, [all_ids, all_ids if expect_full else {"REQ-001"}]
            )
            self.assertIn(
                sample.feature_feasibility[1], reviewed[-1].feature_feasibility
            )
        self.assertEqual(len(reviewed), len(locations) + 1)
        self.assertEqual(result.output, reviewed[-1])
        return counts, scopes, reviewed

    async def test_invalid_batched_assessment_retries_only_bad_story_before_full_review(
        self,
    ):
        counts, scopes, reviewed = await self.run_repair(
            [], extra=True, invalid_assessment="unknown_id"
        )
        self.assertEqual((counts["MappingPlan"], len(scopes), len(reviewed)), (1, 2, 1))
        self.assertNotIn("MAP-999", reviewed[0].feature_feasibility[0].mapping_ids)

    async def test_missing_batched_assessment_retains_other_story(self):
        _, _, reviewed = await self.run_repair(
            [], extra=True, invalid_assessment="missing"
        )
        self.assertEqual(
            {f.requirement_id for f in reviewed[0].feature_feasibility},
            {"REQ-001", "REQ-002"},
        )

    async def test_changed_field_reassesses_only_its_feasibility_owner(self):
        await self.run_repair(["mappings[67] (MAP-068)"], extra=True)

    async def test_unrelated_questions_survive_scoped_reassessment(self):
        _, _, reviewed = await self.run_repair(
            ["/target_entities/0/fields/67/business_meaning"],
            patch_field="ref_67",
            extra=True,
            questions=["Previous?", "New?"],
        )
        self.assertEqual(reviewed[-1].unresolved_questions, ["Previous?", "New?"])

    async def test_review_of_question_allows_replacing_it(self):
        _, _, reviewed = await self.run_repair(
            ["/unresolved_questions/0"],
            extra=True,
            questions=["Obsolete?"],
            expect_full=True,
        )
        self.assertEqual(reviewed[-1].unresolved_questions, ["New?"])

    async def test_new_unbound_field_cannot_borrow_neighboring_dependencies(self):
        await self.run_repair(
            ["/target_entities/0/fields"], extra=True, expect_full=True
        )

    def test_include_review_owner_even_if_missing_from_binding(self):
        draft = mapping_result().output
        draft.feature_feasibility.append(
            draft.feature_feasibility[0].model_copy(
                update={"requirement_id": "REQ-002"}
            )
        )
        finding = rejection("MAP-001").review.findings[0]
        finding.item_key = "REQ-002"
        self.assertEqual(
            MappingRepair.from_findings(draft, [finding]).feasibility_ids, {"REQ-002"}
        )
        finding.item_key = None
        self.assertTrue(MappingRepair.from_findings(draft, [finding]).whole_assessment)

    async def test_repair_changes_only_the_cited_input_then_reassesses_and_reviews_all(
        self,
    ):
        counts, scopes, reviewed = await self.run_repair(["mappings[67] (MAP-068)"])
        self.assertEqual(counts["MappingPlan"], 1)
        self.assertEqual(counts["MappingAssessment"], 2)
        self.assertEqual(len(scopes), 3)
        self.assertEqual(scopes[-1], ["ref_67"])
        changed = [
            a.mapping_id
            for a, b in zip(reviewed[0].mappings, reviewed[1].mappings, strict=True)
            if a != b
        ]
        self.assertEqual(changed, ["MAP-068"])

    async def test_nested_limitation_keeps_all_completed_groups(self):
        counts, scopes, _ = await self.run_repair(
            ["/feature_feasibility/0/limitations/0"], extra=True
        )
        self.assertEqual((counts["MappingPlan"], len(scopes)), (1, 2))

    def test_nested_references_require_an_existing_list_item(self):
        draft = mapping_result().output
        for path in (
            "$.feature_feasibility[0].additional_data_needed[0]",
            "#/feature_feasibility/0/mapping_ids/0",
            "/mappings/0/requirement_ids/0",
        ):
            with self.subTest(path=path):
                self.assertIsNotNone(
                    MappingRepair.from_review(draft, rejection(path).review)
                )
        for path in (
            "/feature_feasibility/0/limitations/1",
            "/mappings/0/status/0",
            "/mappings/0/source_references/-1",
            "/feature_feasibility/0/limits/0",
        ):
            with self.subTest(path=path):
                self.assertIsNone(
                    MappingRepair.from_review(draft, rejection(path).review)
                )

    def test_supplementary_failed_coverage_preserves_verified_neighbors(self):
        draft = mapping_result().output
        draft.feature_feasibility.append(
            draft.feature_feasibility[0].model_copy(
                update={"requirement_id": "REQ-002"}
            )
        )
        review = rejection("/feature_feasibility/0").review
        review.coverage[0].evidence = "REQ-002 unrelated"
        path = "/feature_feasibility/0/limitations/0"
        evidence = "REQ-001 missing restriction"
        review.coverage.append(
            review.coverage[0].model_copy(
                update={
                    "candidate_location": path,
                    "evidence": evidence,
                    "status": "missing",
                }
            )
        )
        review.findings.append(
            review.findings[0].model_copy(
                update={"location": path, "evidence": evidence, "item_key": None}
            )
        )
        repair = MappingRepair.from_review(draft, review)
        self.assertFalse(repair.whole_assessment)
        self.assertEqual(repair.verified_ids, {"REQ-002"})
        self.assertEqual(repair.feasibility_ids, {"REQ-001"})
        self.assertIsNone(review.findings[-1].item_key)
        self.assertTrue(_local_mapping_fix(repair, QualityReviewError(review), False))
        review.findings[0].severity = "blocker"
        self.assertFalse(_local_mapping_fix(repair, QualityReviewError(review), False))
        review.findings[-1].evidence = "Unrelated"
        self.assertTrue(MappingRepair.from_review(draft, review).whole_assessment)

    async def test_assessment_finding_reuses_all_field_bindings(self):
        counts, scopes, _ = await self.run_repair(["feature_feasibility[0]"])
        self.assertEqual(
            (counts["MappingPlan"], len(scopes), counts["MappingAssessment"]), (1, 2, 2)
        )

    async def test_missing_target_field_is_patched_without_rebuilding_mapping_groups(
        self,
    ):
        counts, scopes, reviewed = await self.run_repair(["/target_entities/0/fields"])
        self.assertEqual(counts["MappingPlan"], 1)
        self.assertEqual(counts["TargetFieldsPatch"], 1)
        self.assertEqual(counts["MappingAssessment"], 2)
        self.assertEqual(len(scopes), 2)
        before, after = reviewed
        self.assertEqual(before.mappings, after.mappings)
        self.assertEqual(
            before.target_entities[0],
            after.target_entities[0].model_copy(
                update={"fields": after.target_entities[0].fields[:-1]}
            ),
        )
        self.assertEqual(
            after.target_entities[0].fields[-1].name, "advisor_brief_priority"
        )

    async def test_target_field_edit_rechecks_only_its_dependent_binding(self):
        counts, scopes, reviewed = await self.run_repair(
            ["/target_entities/0/fields/67/business_meaning"], patch_field="ref_67"
        )
        self.assertEqual(counts["MappingPlan"], 1)
        self.assertEqual(counts["TargetFieldsPatch"], 1)
        self.assertEqual(scopes[-1], ["ref_67"])
        before, after = reviewed
        self.assertEqual(before.mappings[:67], after.mappings[:67])
        self.assertEqual(before.mappings[68:], after.mappings[68:])
        self.assertEqual(before.mappings[67].mapping_id, after.mappings[67].mapping_id)

    def test_target_field_patch_rejects_unrelated_fields_and_unknown_inputs(self):
        draft = mapping_result().output
        field = draft.target_entities[0].fields[0]
        entity_id = draft.target_entities[0].entity_id
        repair = MappingRepair.from_findings(
            draft, rejection("/target_entities/0/fields").review.findings
        )
        self.assertIsNotNone(repair)
        catalog = data_sources_result().output
        for edit, inputs in (
            (field.model_copy(update={"business_meaning": "Uncited update"}), []),
            (
                field.model_copy(update={"name": "priority"}),
                [{"source_id": "SRC-999", "source_field": "missing"}],
            ),
        ):
            patch = TargetFieldsPatch.model_validate(
                {
                    "edits": [{"entity_id": entity_id, "field": edit.model_dump()}],
                    "source_fields": inputs,
                }
            )
            with self.assertRaises(DataDesignValidationError):
                repair.apply_target_patch(patch, catalog)
        self.assertEqual(draft.target_entities[0].fields, [field])

    async def test_repeated_rejection_falls_back_to_full_plan(self):
        counts, scopes, _ = await self.run_repair(["mappings[0]", "mappings[0]"])
        self.assertEqual((counts["MappingPlan"], len(scopes)), (2, 5))

    async def test_flag_off_and_unresolvable_findings_use_full_plan(self):
        for location, enabled in [
            ("mappings[0]", False),
            ("mappings[0] (MAP-002)", True),
            ("target_entities[0] and mappings[0]", True),
            ("unmapped_fields[9]", True),
        ]:
            with self.subTest(location=location):
                counts, scopes, _ = await self.run_repair([location], enabled)
                self.assertEqual((counts["MappingPlan"], len(scopes)), (2, 4))
