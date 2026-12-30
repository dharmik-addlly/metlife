"""Check architecture editing, parallel review, recovery and evidence boundaries."""

import asyncio
import json
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from pydantic import ValidationError

from config.v1.metiq_config import gemini_config
from core.v1.integrations.gemini.schema_compatibility import compact_schema
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    InvalidReviewResponseError,
    QualityReviewError,
    _require_review_pass,
    _review_candidate,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import (
    ArchitectureSubjectReview,
    SubjectReview,
)
from core.v1.services.data_design.evidence import (
    compact_flow_sources,
    indexed_flow_prompt,
)
from core.v1.services.data_design.schemas import (
    DataFlowScenarioExclusion,
    RecordWrite,
    ScenarioRun,
)
from core.v1.services.delivery_stages.architecture_profile import (
    workspace_architecture_policy,
)
from core.v1.services.delivery_stages.architecture_review import (
    _claim_sources,
    _passed_locations,
    align_proposed_protocols,
    apply_architecture_revision,
    apply_evidence_revision,
    architecture_draft_request,
    architecture_repair_request,
    architecture_sources_for_prompt,
    check_permissions,
    control_edit,
    review_architecture_claims,
    review_control_edit,
)
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    ArchitectureEvidence,
    ArchitectureEvidenceRevision,
    ArchitectureOmission,
    ArchitectureRevision,
)
from core.v1.services.delivery_stages.service import (
    _architecture_questions,
    _draft_architecture,
    architecture_review_subjects,
)
from core.v1.services.delivery_stages.validation import validate_architecture
from core.v1.services.prototype.draft_cache import reviewed_draft
from core.v1.services.requirements.baseline_contract import scenario_heading_ids
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
)
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.delivery_stage_results import azure_architecture
from tests.test_data_design_lifecycle import flow_result, mapping_result, model_result
from utils.v1.errors import ProviderUnavailableError


def source(category):
    return AISource(uuid4(), category, category, "text/plain", "Approved input")


def request(*sources):
    return AIRequest(
        "Draft", (), tuple(sources), ArchitectureDesign, "fixture", "v1", "low"
    )


def large_design():
    draft = azure_architecture()
    view = draft.views[1]
    for i in range(12):
        node = view.nodes[0].model_copy(update={"node_id": f"agent-{i}"})
        view.edges.append(
            draft.views[0]
            .edges[0]
            .model_copy(
                update={"source": view.nodes[-1].node_id, "target": node.node_id}
            )
        )
        view.nodes.append(node)
    return draft


def finding(source_ids):
    return ArtifactQualityReview(
        coverage=[
            dict(
                evidence="REQ-001",
                candidate_location="ai",
                status="missing",
                explanation="Missing denial.",
            )
        ],
        decision_checks=[],
        findings=[
            dict(
                item_key="REQ-001",
                location="ai",
                issue="Missing denial.",
                evidence="Access check",
                correction="Show denial.",
                severity="material",
                confidence="high",
                repair_source_ids=source_ids,
            )
        ],
    )


class ArchitectureReviewTests(unittest.IsolatedAsyncioTestCase):
    def test_question_inventory_tracks_rewordings_without_assigning_an_answer(self):
        prior = replace(
            source("prior_architecture_design"),
            content=json.dumps(
                {
                    "legacy_diagram": {},
                    "unresolved_inputs": [
                        "Which template is allowed?",
                        "Is the connected endpoint provisioned yet?",
                    ],
                }
            ),
        )
        evidence = SimpleNamespace(
            prior=SimpleNamespace(artifact_id=prior.artifact_id, source=prior),
            decision_messages=(
                AIMessage(
                    "user",
                    "Owner replies",
                    decision_records=(
                        (
                            "a",
                            "Which template is allowed?",
                            "Use the approved default.",
                        ),
                        ("b", "How can testing proceed?", "Use offline fixtures."),
                        (
                            "c",
                            "Is the connected endpoint provisioned yet?",
                            "Other-stage reply.",
                        ),
                    ),
                ),
            ),
            architecture_answer_ids={"a", "b"},
        )
        keys, (note,) = _architecture_questions(evidence)
        self.assertEqual(keys, {"ARCH-QUESTION-001", "ARCH-QUESTION-002"})
        rows = json.loads(note.text.splitlines()[1])
        self.assertEqual(rows["ARCH-QUESTION-001"]["exact_answer_id"], "a")
        self.assertIsNone(rows["ARCH-QUESTION-002"]["exact_answer_id"])
        self.assertIn('["a", "b"]', note.text)
        self.assertIn(str(prior.artifact_id), note.text)
        evidence.architecture_answer_ids = set()
        self.assertEqual(_architecture_questions(evidence), (set(), ()))

    async def test_question_verdict_requires_a_persisted_choice_or_specific_blocker(
        self,
    ):
        draft = azure_architecture()
        draft.decisions = ["Use fixtures until connected access is verified."]
        draft.unresolved_inputs = ["Who may authorize access to the restricted list?"]
        provider = AsyncMock()
        subject = "ARCH-QUESTION-001"
        for path, text, passes in (
            ("/decisions/0", draft.decisions[0], True),
            ("/unresolved_inputs/0", draft.unresolved_inputs[0], True),
            ("/views/0/title", draft.views[0].title, False),
        ):
            with self.subTest(path=path):
                verdict = ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence=subject,
                            candidate_location=path,
                            candidate_quote=text,
                            status="covered",
                            explanation="Checked.",
                        )
                    ],
                    decision_checks=[],
                    findings=[],
                )
                provider.generate.return_value = _agent_result(verdict, "q")
                result = review_artifact(
                    provider,
                    request(source("requirement_baseline")),
                    draft,
                    required_coverage_ids={subject},
                    require_candidate_quotes=True,
                    enforce_source_inventory=False,
                    retry_invalid_response=False,
                )
                if passes:
                    self.assertEqual(
                        (await result).output.coverage[0].candidate_location, path
                    )
                else:
                    with self.assertRaises(InvalidReviewResponseError):
                        await result

    def test_owner_selected_view_preserves_sibling_and_shared_references(self):
        draft = azure_architecture()
        selected, sibling = draft.views
        repair = architecture_repair_request(
            request(source("requirement_baseline")),
            draft,
            ["Clarify this view."],
            view_target=selected.kind,
        )
        context = json.loads(repair.messages[-2].text)
        self.assertEqual(context["views"], [selected.model_dump(mode="json")])
        self.assertIn(sibling.kind, context["other_view_components"])
        self.assertEqual(
            context["coverage"], [row.model_dump(mode="json") for row in draft.coverage]
        )
        self.assertEqual(repair.revision_binding, ("architecture_view", selected.kind))
        patch = ArchitectureRevision(
            views=[sibling.model_copy(update={"title": "Unexpected"})]
        )
        with self.assertRaises(ProviderUnavailableError):
            apply_architecture_revision(draft, patch, view_target=selected.kind)

    def test_local_claim_scope_preserves_dependencies_quotes_and_shared_controls(self):
        draft = azure_architecture()
        coverage = draft.coverage[0]
        for key in ("REQ-002", "REQ-003", "REQ-004"):
            draft.coverage.append(
                coverage.model_copy(update={"requirement_id": key, "node_ids": []})
            )
        baseline = replace(
            source("requirement_baseline"),
            content=(
                "## REQ-001 · Intake\n- **Type:** functional\nUses REQ-002.\n"
                "## REQ-002 · Storage\n- **Type:** functional\nKeep identity.\n"
                "## REQ-003 · Reporting\n- **Type:** functional\nSeparate reports.\n"
                "## REQ-004 · Permissions\n- **Type:** control\nNo exports.\n"
            ),
        )
        cite = f"[BRD | {uuid4()}]"
        context = replace(
            source("context_package"),
            content=(
                "# Context Package\n\n## Intake\n\n"
                f"- **Supported:** Intake uses a local store. {cite}\n\n"
                "## Reports\n\n"
                f"- **Supported:** Separate reports. {cite}\n\n"
                "## Source register\n"
                f"- Source: {cite}\n"
            ),
        )
        mapping = replace(
            source("data_mapping_feasibility"),
            content=json.dumps(
                {
                    "format": "Packed",
                    "evidence": {
                        "target_entities": ["Lead"],
                        "mappings": ["Internal field"],
                        "design_rationale": "Approved sources.",
                        "unmapped_fields": [],
                        "unresolved_questions": ["Confirm owner."],
                        "feature_feasibility": {
                            "columns": ["requirement_id", "status"],
                            "rows": [["REQ-001", "Offline only."]],
                        },
                    },
                }
            ),
        )
        item = draft.views[0].nodes[0]
        item.evidence = [
            "REQ-001",
            ArchitectureEvidence(
                reference_id=str(context.artifact_id),
                quote="Intake uses a local store.",
            ),
            ArchitectureEvidence(
                reference_id=str(mapping.artifact_id), quote="Offline only."
            ),
        ]
        original = request(baseline, context, mapping)
        scoped = _claim_sources(original, draft, [item], global_check=True)
        self.assertIn("Keep identity.", scoped[0].content)
        self.assertIn("No exports.", scoped[0].content)
        self.assertNotIn("Separate reports.", scoped[0].content)
        self.assertIn("Intake uses a local store.", scoped[1].content)
        self.assertNotIn("Separate reports.", scoped[1].content)
        self.assertIn("Offline only.", scoped[2].content)
        self.assertIn("Confirm owner.", scoped[2].content)
        self.assertNotIn("Internal field", scoped[2].content)
        self.assertEqual(
            _claim_sources(original, draft, [item], global_check=False),
            original.sources,
        )
        item.evidence.append("REQ-999")
        self.assertEqual(
            _claim_sources(original, draft, [item], global_check=True),
            original.sources,
        )

    def test_approved_dependency_cases_keep_linked_and_direct_examples(self):
        draft = azure_architecture()
        draft.coverage.append(
            draft.coverage[0].model_copy(
                update={"requirement_id": "REQ-002", "node_ids": []}
            )
        )
        baseline = replace(
            source("requirement_baseline"),
            content=(
                "## REQ-001 · Intake\n- **Type:** functional\nUses REQ-002.\n"
                "### REQ-001-SC-01 · Intake case\nKeep direct.\n"
                "## REQ-002 · Storage\n- **Type:** functional\nKeep identity.\n"
                "### REQ-002-SC-01 · Storage case\nRepeated example.\n"
                "### REQ-002-SC-02 · Rejection case\nKeep linked.\n"
                "- **Exclusions:** No exports.\n"
            ),
        )
        graph = {
            "steps": {
                "columns": ["step_id", "actor", "transitions", "requirement_ids"],
                "rows": [["STEP-001", "Operator", [], ["REQ-001", "REQ-002"]]],
            },
            "scenario_paths": {
                "columns": ["scenario_id", "result_step_ids"],
                "rows": [
                    [key, ["STEP-001"]]
                    for key in ("REQ-001-SC-01", "REQ-002-SC-01", "REQ-002-SC-02")
                ],
            },
        }
        flow = replace(
            source("data_flow_design"), content=json.dumps({"evidence": graph})
        )
        original = replace(
            request(baseline, flow),
            messages=(AIMessage("user", "Keep REQ-002-SC-02."),),
        )
        item = draft.views[0].nodes[0]
        scoped = _claim_sources(original, draft, [item], global_check=True)
        self.assertNotIn("Repeated example.", scoped[0].content)
        for term in ("Keep identity.", "No exports.", "Keep direct.", "Keep linked."):
            self.assertIn(term, scoped[0].content)
        graph["scenario_paths"]["rows"][1][1] = ["UNKNOWN"]
        invalid = replace(flow, content=json.dumps({"evidence": graph}))
        scoped = _claim_sources(
            request(baseline, invalid), draft, [item], global_check=True
        )
        self.assertEqual(scoped[0], baseline)

    async def test_mixed_review_binds_components_and_verifies_requirement_quotes(self):
        design = large_design()
        design.views[1].nodes = design.views[1].nodes[:2]
        design.views[1].edges = design.views[1].edges[:1]
        subjects = architecture_review_subjects(design)
        verdict = ArchitectureSubjectReview(
            coverage=[
                dict(evidence=key, status="covered", explanation="Supported.")
                for key in subjects
            ],
            requirements=[
                dict(
                    evidence="REQ-001",
                    candidate_location="/views/0/nodes/0/responsibility",
                    candidate_quote=design.views[0].nodes[0].responsibility,
                    status="covered",
                    explanation="The API checks access.",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        provider = AsyncMock()
        journal = WorkflowObservations()
        original = request(source("requirement_baseline"))

        async def check():
            provider.generate.return_value = _agent_result(verdict, "review")
            return await review_artifact(
                ObservedProvider(provider, journal),
                original,
                design,
                coverage_subjects=subjects,
                required_coverage_ids={"REQ-001"},
                require_candidate_quotes=True,
                enforce_source_inventory=False,
                retry_invalid_response=False,
            )

        result = await check()
        sent = provider.generate.call_args.args[0]
        self.assertIs(sent.response_schema, ArchitectureSubjectReview)
        self.assertEqual(sent.coverage_subject_ids, tuple(subjects))
        self.assertEqual(journal.rows[0]["step"], "ArtifactQualityReview")
        self.assertEqual(journal.rows[0]["covered_items"], len(subjects) + 1)
        self.assertEqual(result.output.coverage[-1], verdict.requirements[0])
        for row in result.output.coverage[:-1]:
            self.assertEqual(
                (row.candidate_location, row.candidate_quote), subjects[row.evidence]
            )
        verdict.requirements[0].candidate_quote = "An invented grant"
        with self.assertRaises(InvalidReviewResponseError):
            await check()

    async def test_review_uses_exact_claim_pointers_without_repeating_claims(self):
        draft = azure_architecture()
        subjects = architecture_review_subjects(draft)
        original = request(source("requirement_baseline"))
        sent = []

        async def capture(current):
            sent.append(current)
            raise ProviderUnavailableError("provider_unavailable")

        for claims in (subjects, {**subjects, "EXTRA": ("unknown", "Extra scope")}):
            with self.assertRaises(ProviderUnavailableError):
                await review_artifact(
                    SimpleNamespace(generate=capture),
                    original,
                    draft,
                    coverage_subjects=claims,
                    required_coverage_ids={"REQ-001"},
                    require_candidate_quotes=True,
                    review_instruction="Review",
                )
        actual = sent[0].messages[-2].text
        for key, (_, claim) in subjects.items():
            self.assertIn(key, actual)
            self.assertNotIn(claim, actual)
        self.assertIn("/views/0/nodes/0/responsibility", actual)
        self.assertIn("Extra scope", sent[1].messages[-2].text)
        self.assertEqual(sent[0].sources, sent[1].sources)
        self.assertIn("REQ-001", sent[0].messages[-1].text)

    async def test_compact_draft_expands_before_review_without_changing_evidence(self):
        design = azure_architecture()
        source_text = "Only the application can write records."
        artifact = replace(
            source("requirement_baseline"), content="# REQ-001\n" + source_text
        )
        evidence = SimpleNamespace(
            source=artifact,
            additional=(),
            prior=None,
            generation_messages=(),
            review_messages=(),
        )
        raw = design.model_dump()
        for view in raw["views"]:
            for row in [*view["nodes"], *view["edges"]]:
                row["evidence"] = ["REQ-001"]
        citation = dict(reference_id=str(artifact.artifact_id), quote=source_text)
        raw["views"][0]["edges"][0]["evidence"].append(citation)
        expected = design.model_dump()
        expected["views"][0]["edges"][0]["evidence"].append(citation)

        async def review(provider, request, validate, *args, **kwargs):
            self.assertIn("as strings in node", request.system_instruction)
            output = request.response_schema.model_validate_json(json.dumps(raw))
            validate(output)
            expected["build_profile_id"] = output.build_profile_id
            self.assertEqual(output.model_dump(), expected)
            return output

        with patch(
            "core.v1.services.delivery_stages.service.reviewed_draft",
            side_effect=review,
        ) as reviewer:
            await _draft_architecture(
                evidence, LifecycleProvider([]), None, (), [], None
            )
        reviewer.assert_awaited_once()

    def test_edge_reference_shorthand_is_strict_and_input_only(self):
        wire = compact_schema(ArchitectureDesign)
        stored = ArchitectureDesign.model_json_schema(mode="serialization")
        edge = wire["$defs"]["ArchitectureEdge"]["properties"]["evidence"]["items"]
        self.assertIn("pattern", edge["anyOf"][0])
        persisted = stored["$defs"]["ArchitectureEdge"]["properties"]["evidence"]
        self.assertEqual(persisted["items"], {"$ref": "#/$defs/ArchitectureEvidence"})
        raw = azure_architecture().model_dump()
        row = raw["views"][0]["edges"][0]
        for invalid in ("REQ-1", "REQ-001 extra", str(uuid4()), "REQ-001,REQ-002"):
            row["evidence"] = [invalid]
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                ArchitectureDesign.model_validate(raw)
        row["evidence"] = ["REQ-999"]
        with self.assertRaises(ProviderUnavailableError):
            validate_architecture(ArchitectureDesign.model_validate(raw), {"REQ-001"})

    def test_draft_includes_the_exact_coverage_inventory(self):
        original = request(source("requirement_baseline"))
        draft = architecture_draft_request(original, {"REQ-007", "REQ-002"})
        self.assertIn("2 coverage rows", draft.system_instruction)
        self.assertIn("REQ-002, REQ-007", draft.system_instruction)
        self.assertEqual(draft.messages, original.messages)

    def test_explicit_proposals_do_not_approve_the_underlying_protocol(self):
        draft = large_design()
        view = draft.views[1]
        engine = view.nodes[0]
        engine.technology = "Proposed embedded LangGraph orchestrator"
        engine.label = "LangGraph engine"
        engine.status = "approved"
        for edge in view.edges[:4]:
            edge.status = "approved"
            edge.protocol = "LangGraph interrupt"
            edge.evidence = [
                view.edges[0].evidence[0].model_copy(update={"reference_id": "REQ-001"})
            ]
        view.edges[1].status = "unresolved"
        view.edges[2].protocol = "Human decision"
        view.edges[3].evidence[0].reference_id = str(uuid4())
        align_proposed_protocols(draft)
        self.assertEqual(engine.status, "proposed")
        self.assertEqual(
            [e.status for e in view.edges[:4]],
            ["proposed", "unresolved", "approved", "approved"],
        )

    def test_status_findings_override_covered_labels_without_rechecking_siblings(self):
        rejected = finding([])
        a, b, c = "ai.edges[0].label", "ai.edges[1].label", "ai.nodes[0].responsibility"
        rejected.coverage = [
            rejected.coverage[0].model_copy(
                update={"status": "covered", "candidate_location": loc}
            )
            for loc in [a, b, c]
        ]
        assigned = {a, b, c, "ai.nodes[1].responsibility"}
        for location, expected in [
            ("ai.edges[0].status", {b, c}),
            ("ai.edges", {c}),
            ("ai.nodes[0].evidence", {a, b}),
            ("ai.edges[15]", set()),
            ("unscoped", set()),
        ]:
            rejected.findings[0].location = location
            self.assertEqual(_passed_locations(rejected, assigned), expected)

    def test_scoped_correction_retains_explicit_documents_and_decision_messages(self):
        baseline, flow, doc = map(
            source, ["requirement_baseline", "data_flow_design", "doc"]
        )
        req = replace(
            request(baseline, flow, doc),
            messages=(AIMessage("user", "Use the approved roles."),),
        )
        review = finding([str(doc.artifact_id)])
        review.findings[0].location = review.coverage[0].candidate_location = (
            "ai.nodes[0].responsibility"
        )
        repair = architecture_repair_request(
            req, azure_architecture(), [review.model_dump_json()]
        )
        self.assertEqual(repair.sources, (baseline, doc))
        self.assertEqual(repair.messages[0], req.messages[0])
        self.assertEqual(repair.thinking_level, gemini_config.GEMINI_THINKING_LEVEL)

    def test_exact_architecture_summary_keeps_source_scope_and_both_blockers(self):
        baseline, flow, doc = map(
            source, ["requirement_baseline", "data_flow_design", "doc"]
        )
        req = request(baseline, flow, doc)
        draft = azure_architecture()
        review = finding([str(doc.artifact_id)])
        row = review.coverage[0]
        owner = review.findings[0]
        owner.item_key = row.evidence = "ARCH-INFRASTRUCTURE-EDGE-001"
        owner.location = row.candidate_location = "infrastructure.edges[0].label"
        row.status = "unsupported"
        owner.issue = row.explanation = "The edge names an absent gateway."

        def prepare(update, output=draft.views[0]):
            rejected = review.model_copy(deep=True)
            rejected.findings[0] = owner.model_copy(update=update)
            with self.assertRaises(QualityReviewError) as failure:
                _require_review_pass(
                    rejected, output, "", {}, set(), bind_coverage_subjects=False
                )
            issues = failure.exception.review.findings
            self.assertEqual(issues[-1].severity, "material")
            self.assertEqual(issues[-1].issue, row.explanation)
            history = [failure.exception.repair_detail]
            return architecture_repair_request(req, draft, history), issues

        repair, issues = prepare({})
        self.assertIs(repair.response_schema, ArchitectureRevision)
        self.assertEqual(repair.sources, (baseline, doc))
        self.assertIn(owner.correction, repair.messages[-1].text)
        self.assertIn(row.coverage_correction, repair.messages[-1].text)
        self.assertEqual(len(issues), 2)
        repair, issues = prepare({"severity": "minor", "repair_source_ids": []})
        self.assertEqual(repair.sources, (baseline,))
        self.assertEqual(len(issues), 1)
        self.assertEqual(prepare({}, output=draft)[0].sources, req.sources)
        for update in (
            {"item_key": "ARCH-INFRASTRUCTURE-EDGE-002"},
            {"location": "infrastructure.edges[1].label"},
            {"repair_source_ids": None},
            {"repair_source_ids": [str(uuid4())]},
            {"confidence": "low"},
            {"severity": "minor", "issue": "A different credential defect."},
        ):
            with self.subTest(update=update):
                fallback, _ = prepare(update)
                self.assertEqual(fallback.sources, req.sources)
        review.findings.append(
            owner.model_copy(update={"severity": "minor", "repair_source_ids": []})
        )
        self.assertEqual(prepare({})[0].sources, req.sources)

    async def test_local_proposal_review_uses_current_trusted_policy_only(self):
        draft = large_design()
        policy = workspace_architecture_policy()
        self.assertTrue(any(n.status == "proposed" for n in draft.views[0].nodes))
        passed = {}
        provider = LifecycleProvider([])
        baseline = source("requirement_baseline")

        async def check():
            await review_architecture_claims(
                provider,
                request(baseline),
                draft,
                architecture_review_subjects(draft),
                None,
                [],
                "Review design",
                passed,
            )

        module = "core.v1.services.delivery_stages.architecture_review"
        with patch(
            module + ".review_artifact", return_value=_agent_result(draft, "pass")
        ) as local:
            await check()
            sent = {
                call.args[2].kind: call.kwargs["review_instruction"]
                for call in local.await_args_list
            }
            self.assertIn(policy, sent["infrastructure"])
            self.assertIn("cannot grant approval", sent["infrastructure"])
            self.assertNotIn(policy, sent["ai"])
            await check()
            self.assertEqual(local.await_count, 2)
            with patch(
                module + ".workspace_architecture_policy",
                return_value=policy + " Updated",
            ):
                await check()
            self.assertEqual(local.await_count, 4)

    async def test_patch_with_bad_citation_keeps_edits_and_only_repairs_the_row(self):
        draft = azure_architecture()
        node = draft.views[0].nodes[0]
        changed = node.model_copy(
            update={
                "responsibility": "Check permission before forwarding requests.",
                "evidence": ["REQ-404"],
            }
        )
        patch_result = ArchitectureRevision(
            patches=[dict(kind="infrastructure", nodes=[changed])]
        )
        citation = ArchitectureEvidenceRevision(
            edits=[
                dict(
                    location="infrastructure.nodes[0]",
                    status=node.status,
                    evidence=[dict(reference_id="REQ-001")],
                )
            ]
        )
        provider = LifecycleProvider(
            [
                _agent_result(draft, "draft"),
                _agent_result(patch_result, "edit"),
                _agent_result(citation, "citation"),
            ]
        )
        reject = QualityReviewError(finding([]))
        with patch(
            "core.v1.services.prototype.draft_cache.review_artifact",
            side_effect=[reject, _agent_result(draft, "pass")],
        ) as reviews:
            result = await reviewed_draft(
                provider,
                request(source("requirement_baseline")),
                lambda value: validate_architecture(value, {"REQ-001"}),
                "Check design",
                [],
                None,
                MemoryArtifactStorage(),
                stage="architecture",
                review_messages=(),
                required_coverage_ids={"REQ-001"},
            )
        self.assertEqual(reviews.await_count, 2)
        self.assertEqual(
            result.views[0].nodes[0].responsibility, changed.responsibility
        )
        self.assertEqual(
            [r.response_schema for r in provider.requests],
            [ArchitectureDesign, ArchitectureRevision, ArchitectureEvidenceRevision],
        )
        self.assertNotIn("technology_stack", provider.requests[-1].messages[-1].text)

    async def test_control_pointers_bind_exact_text_without_repeating_grants(self):
        draft = large_design()
        draft.views[0].controls = [
            f"Only the assigned approver can view item {i}." for i in range(8)
        ]
        provider = LifecycleProvider([])
        usage = []
        with patch.object(provider, "generate", wraps=provider.generate) as send:
            await check_permissions(provider, request(), draft, None, usage)
        req = send.await_args.args[0]
        inventory = json.loads(req.messages[-1].text.split("Coverage subjects: ")[1])
        self.assertEqual(
            inventory["ARCH-INFRASTRUCTURE-CONTROL-001"], "/views/0/controls/0"
        )
        for index, text in enumerate(draft.views[0].controls):
            row = usage[0].output.coverage[index]
            self.assertEqual(row.candidate_location, f"/views/0/controls/{index}")
            self.assertEqual(row.candidate_quote, text)
            self.assertNotIn(text, req.messages[-1].text)

    async def test_permissions_reuse_requires_unchanged_controls_and_evidence(self):
        draft = large_design()
        draft.views[0].controls = ["Only approved staff can export records."]
        draft.unresolved_inputs = ["Who approves exports?"]
        original = draft.model_copy(deep=True)
        provider = LifecycleProvider([])
        storage = MemoryArtifactStorage()
        evidence = request(source("requirement_baseline"), source("source_document"))
        sent = []
        generate = provider.generate

        async def capture(req):
            sent.append(req)
            return await generate(req)

        async def check(current=evidence):
            self.assertIsNone(
                await check_permissions(provider, current, draft, storage, [])
            )

        with patch.object(provider, "generate", side_effect=capture):
            await check()
            self.assertEqual(draft, original)
            draft.views[1].edges[0].label = "Updated connection"
            await check()
            self.assertEqual(len(sent), 1)
            candidate = json.loads(sent[0].sources[-1].content)
            self.assertEqual(sent[0].sources[:-1], evidence.sources)
            self.assertEqual(candidate["unresolved_inputs"], draft.unresolved_inputs)
            for view, saved in zip(candidate["views"], draft.views, strict=True):
                self.assertFalse(view["nodes"] or view["edges"])
                self.assertEqual(view["controls"], saved.controls)
            draft.views[0].controls[0] = "All users can export records."
            await check()
            draft.unresolved_inputs.clear()
            await check()
            draft.decisions.append("Exports require renewed consent.")
            await check()
            await check(replace(evidence, messages=(AIMessage("user", "No exports."),)))
            await check(request(*evidence.sources, source("business_rules")))
            self.assertEqual(len(sent), 6)

    async def test_no_ai_design_runs_infrastructure_permissions_and_global_together(
        self,
    ):
        draft = large_design()
        infra, ai = draft.views
        infra.nodes.extend(ai.nodes)
        infra.edges.extend(ai.edges)
        infra.edges.append(
            infra.edges[0].model_copy(update={"target": ai.nodes[0].node_id})
        )
        ai.nodes = []
        ai.edges = []
        ai.not_applicable = ArchitectureOmission(
            reason="Fixed rules only.",
            evidence=[dict(reference_id="REQ-001")],
        )
        baseline = source("requirement_baseline")
        original = source("source_document")
        prior = source("prior_architecture_design")
        answer = AIMessage("user", "Recorded answer for this project")
        started = set()
        ready = asyncio.Event()

        async def review(*args, **kwargs):
            self.assertIn(answer, args[1].messages)
            if "required_coverage_ids" in kwargs:
                started.add("global")
                self.assertIn(prior, args[1].sources)
                self.assertEqual(args[2].views[0].nodes, infra.nodes)
                self.assertEqual(args[2].views[0].edges, infra.edges)
                self.assertEqual(args[2].technology_stack, draft.technology_stack)
            elif isinstance(args[2], ArchitectureDesign):
                self.assertEqual(args[1].sources, (baseline, original))
                self.assertFalse(args[2].views[0].nodes or args[2].views[0].edges)
                self.assertEqual(args[2].views[1].not_applicable, ai.not_applicable)
                self.assertEqual(kwargs["thinking_level"], "high")
                self.assertTrue(kwargs["resume_coverage"])
                self.assertIn(
                    "exact assigned control ID in evidence",
                    kwargs["review_instruction"],
                )
                started.add("permissions")
                self.assertEqual(
                    kwargs["coverage_subjects"]["ARCH-INFRASTRUCTURE-CONTROL-001"][0],
                    "/views/0/controls/0",
                )
            else:
                started.add(args[2].kind)
            if len(started) == 3:
                ready.set()
            await asyncio.wait_for(ready.wait(), 2)
            return _agent_result(finding([]), "pass")

        with (
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3),
            patch.object(gemini_config, "GEMINI_REVIEW_THINKING_LEVEL", "high"),
            patch(
                "core.v1.services.delivery_stages.architecture_review.review_artifact",
                side_effect=review,
            ),
            patch(
                "core.v1.services.prototype.draft_cache.review_artifact",
                side_effect=review,
            ),
        ):
            await reviewed_draft(
                LifecycleProvider([_agent_result(draft, "draft")]),
                replace(request(baseline, original, prior), thinking_level="medium"),
                lambda value: validate_architecture(value, {"REQ-001"}),
                "Check",
                [],
                None,
                MemoryArtifactStorage(),
                stage="architecture",
                review_messages=(answer,),
                coverage_subjects=architecture_review_subjects,
                required_coverage_ids={"REQ-001"},
            )
        self.assertEqual(started, {"infrastructure", "permissions", "global"})

    async def test_control_patch_rechecks_only_affected_requirements(
        self,
    ):
        base = azure_architecture()
        base.views[0].controls = ["Managers can assign team tasks."]
        base.coverage.append(
            base.coverage[0].model_copy(update={"requirement_id": "REQ-002"})
        )
        baseline = replace(
            source("requirement_baseline"),
            content=(
                "## REQ-001\nTeam tasks\n"
                "### REQ-001-SC-01 · Permission · Assignment\n"
                "Recheck role at save.\n"
                "### REQ-001-SC-02 · Negative · Revocation\n"
                "Deny revoked accounts.\n"
                "## REQ-002\nOther rule\n"
                "### REQ-002-SC-01 · Permission · Other action\n"
                "Unrelated scenario.\n"
            ),
        )
        original = source("business_requirements")
        document = source("general_document")
        req = request(
            baseline, original, document, source("entity_relationship_design")
        )
        review = finding([])
        review.findings[0].location = review.coverage[0].candidate_location = (
            "/views/0/controls/0"
        )
        review.coverage.append(
            review.coverage[0].model_copy(
                update={
                    "evidence": "REQ-002",
                    "status": "covered",
                    "candidate_location": "/coverage/1/rationale",
                }
            )
        )
        history = [review.model_dump_json()]
        repair = architecture_repair_request(req, base, history)
        self.assertEqual(repair.sources[1:], (original, document))
        self.assertEqual(
            repair.sources[0].content, baseline.content.partition("## REQ-002")[0]
        )
        self.assertNotIn("nodes", json.loads(repair.messages[-2].text))
        new = base.model_copy(deep=True)
        new.views[0].controls[0] = "Managers may assign team tasks to active users."
        with patch(
            "core.v1.services.delivery_stages.architecture_review.review_artifact",
            return_value=_agent_result(review, "check"),
        ) as check:
            await review_control_edit(
                LifecycleProvider([]), req, base, new, history, None
            )
            self.assertEqual(
                check.await_args.kwargs["required_coverage_ids"], {"REQ-001"}
            )
            self.assertEqual(
                check.await_args.kwargs["thinking_level"],
                gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
            )
            self.assertEqual(check.await_args.args[1].sources, repair.sources)
            new.views[0].controls[0] = "Allow reassignment under REQ-002-SC-01."
            self.assertIsNone(
                await review_control_edit(
                    LifecycleProvider([]), req, base, new, history, None
                )
            )
            check.assert_awaited_once()
            new.views[0].controls[0] = "Managers may assign team tasks to active users."
            new.views[0].nodes[0].responsibility = "Other change"
            self.assertIsNone(
                await review_control_edit(
                    LifecycleProvider([]), req, base, new, history, None
                )
            )
        self.assertIsNone(control_edit(base, review, (original,)))
        self.assertIsNone(control_edit(base, review, (baseline, *req.sources)))
        base.views[0].controls[0] += " Related rule REQ-002-SC-01."
        edit = control_edit(base, review, req.sources)
        self.assertEqual(edit.requirements, {"REQ-001", "REQ-002"})
        self.assertEqual(edit.sources[0].content, baseline.content)
        review.findings[0].repair_source_ids = None
        self.assertIsNone(control_edit(base, review, req.sources))

    async def test_unsupported_control_keeps_its_bound_reviewer_evidence(self):
        draft = azure_architecture()
        draft.views[0].controls = ["The local client uses HTTPS."]
        draft.views[1].controls = []
        baseline, rules, flow = map(
            source, ("requirement_baseline", "business_rules", "data_flow_design")
        )
        req = request(baseline, rules, flow)
        provider = LifecycleProvider([])
        generate = provider.generate
        note = (
            finding([str(rules.artifact_id)])
            .findings[0]
            .model_copy(
                update={
                    "item_key": "ARCH-INFRASTRUCTURE-CONTROL-001",
                    "location": "views[0].controls[0]",
                    "severity": "minor",
                    "issue": "The client transport has no approved TLS decision.",
                    "evidence": "REQ-001 specifies only a local client.",
                    "correction": "Mark the transport choice as proposed.",
                }
            )
        )

        async def blocking_review(request):
            result = await generate(request)
            verdict = result.output.coverage[0]
            verdict.status = "unsupported"
            verdict.explanation = (
                "The HTTPS assertion exceeds the approved REQ-001 scope."
            )
            result.output.findings = [note.model_copy(deep=True)]
            return result

        with patch.object(provider, "generate", side_effect=blocking_review):
            rejected = await check_permissions(provider, req, draft, None, [])
        self.assertEqual(rejected.coverage[0].status, "unsupported")
        self.assertEqual(len(rejected.findings), 1)
        blocker = rejected.findings[0]
        self.assertEqual(blocker.severity, "material")
        self.assertEqual(blocker.repair_source_ids, note.repair_source_ids)
        self.assertEqual(blocker.location, "/views/0/controls/0")
        self.assertIn(note.correction, QualityReviewError(rejected).repair_detail)
        self.assertEqual(
            control_edit(draft, rejected, req.sources).requirements, {"REQ-001"}
        )
        history = [QualityReviewError(rejected).repair_detail]
        repair = architecture_repair_request(req, draft, history)
        self.assertNotIn(flow, repair.sources)
        self.assertEqual(json.loads(repair.messages[-2].text)["edit_index"], 0)

        subjects = {note.item_key: (blocker.location, draft.views[0].controls[0])}
        for change in (
            {"item_key": "ARCH-INFRASTRUCTURE-CONTROL-002"},
            {"location": "/views/0/controls/1"},
            {"confidence": "medium"},
            {"repair_source_ids": None},
            {"repair_source_ids": [str(uuid4())]},
        ):
            with self.subTest(change=change):
                ambiguous = rejected.model_copy(deep=True)
                ambiguous.findings = [note.model_copy(update=change)]
                with self.assertRaises(QualityReviewError) as error:
                    _require_review_pass(
                        ambiguous,
                        draft,
                        draft.model_dump_json(),
                        {},
                        set(subjects),
                        bind_coverage_subjects=True,
                        coverage_subjects=subjects,
                    )
                self.assertIsNone(
                    control_edit(draft, error.exception.review, req.sources)
                )

    async def test_control_edit_rechecks_global_design_only(
        self,
    ):
        draft = large_design()
        req = request(source("requirement_baseline"))
        passed = {}
        calls = []

        async def global_check():
            calls.append("global")
            return _agent_result(draft, "global")

        with patch(
            "core.v1.services.delivery_stages.architecture_review.review_artifact",
            return_value=_agent_result(draft, "local"),
        ) as local:
            for title in ("Old control", "New control"):
                draft.views[0].controls = [title]
                await review_architecture_claims(
                    LifecycleProvider([]),
                    req,
                    draft,
                    architecture_review_subjects(draft),
                    None,
                    [],
                    "Check",
                    passed,
                    cross_review=global_check,
                )
        self.assertEqual(calls, ["global", "global"])
        self.assertEqual(local.await_count, 2)

    def test_reasoning_escalates_on_complex_incomplete_or_revised_designs(self):
        graph = flow_result().output
        mapping = mapping_result().output
        er = model_result().output
        graph.unresolved_questions = []
        mapping.unresolved_questions = []
        mapping.mappings[0].status = "confirmed"
        feature = mapping.feature_feasibility[0]
        feature.status = "fully_feasible"
        feature.limitations = []
        feature.additional_data_needed = []
        er.unresolved_questions = []

        def draft():
            return request(
                *(
                    replace(
                        source(k),
                        media_type="application/json",
                        content=obj.model_dump_json(),
                    )
                    for k, obj in [
                        ("data_flow_design", graph),
                        ("data_mapping_feasibility", mapping),
                        ("entity_relationship_design", er),
                    ]
                )
            )

        def level(req):
            return architecture_draft_request(req, {"REQ-001"}).thinking_level

        with patch.object(gemini_config, "GEMINI_THINKING_LEVEL", "medium"):
            small = draft()
            self.assertEqual(level(small), "medium")
            exclusions = graph.non_flow_scenarios
            graph.non_flow_scenarios = [
                DataFlowScenarioExclusion(
                    scenario_id=f"REQ-001-SC-{i:02}", reason="Deployment evidence"
                )
                for i in range(2, 67)
            ]
            self.assertEqual(level(draft()), "high")
            graph.non_flow_scenarios = graph.non_flow_scenarios[:48]
            self.assertEqual(level(draft()), "medium")
            graph.non_flow_scenarios = exclusions
            self.assertEqual(level(replace(small, recovery=True)), "high")
            self.assertEqual(
                level(request(*small.sources, source("prior_architecture_design"))),
                "high",
            )
            self.assertEqual(level(request(*small.sources[:-1])), "high")
            self.assertEqual(
                level(
                    request(*small.sources[:-1], source("entity_relationship_design"))
                ),
                "high",
            )
            for kind in ("agents", "approvals", "recovery"):
                graph.required_views[0].kind = kind
                self.assertEqual(level(draft()), "high")
            graph.required_views[0].kind = "operation"
            er.unresolved_questions = ["Confirm database choice"]
            self.assertEqual(level(draft()), "high")
            er.unresolved_questions = []
            mapping.mappings[0].status = "suggested"
            self.assertEqual(level(draft()), "high")

            mapping.unresolved_questions = ["Confirm contact permission?"]
            graph.unresolved_questions = ["Which source records the reply?"]
            feature.status = "partially_feasible"
            partial = AIMessage(
                "user", "Yes", questions_with_replies=("Confirm contact permission",)
            )
            answered = AIMessage(
                "user",
                "Yes. Use the account.",
                questions_with_replies=(
                    "Confirm contact permission",
                    "Which source records the reply",
                ),
            )
            self.assertEqual(level(replace(draft(), messages=(partial,))), "high")
            self.assertEqual(level(replace(draft(), messages=(answered,))), "medium")
            graph.unresolved_questions = list(mapping.unresolved_questions)
            er.unresolved_questions = list(mapping.unresolved_questions)
            self.assertEqual(level(draft()), "high")
            with patch.object(gemini_config, "GEMINI_THINKING_LEVEL", "low"):
                self.assertEqual(
                    level(replace(draft(), messages=(answered,))), "medium"
                )
            er.unresolved_questions = ["Which source records the reply?"]
            self.assertEqual(level(replace(draft(), messages=(answered,))), "high")
            er.unresolved_questions = []
            mapping.mappings[0].status = "conflict"
            self.assertEqual(level(replace(draft(), messages=(answered,))), "high")
            mapping.mappings[0].status = "suggested"
            er.entities[0].fields[0].mapping_ids = []
            self.assertEqual(level(replace(draft(), messages=(answered,))), "high")

    def test_compact_evidence_keeps_original_source_ids_and_exact_locators(self):
        graph = flow_result().output
        original = graph.steps[0].evidence[0]
        second = original.model_copy(
            update={"artifact_id": uuid4(), "locator": "Access rule 4"}
        )
        for step in graph.steps:
            step.evidence = [original, second, original]
        flow = replace(
            source("data_flow_design"),
            media_type="application/json",
            content=graph.model_dump_json(),
        )
        citation = f"[Original BRD | {second.artifact_id}]"
        text = "\n".join(f"Claim {n} {citation}" for n in range(10))
        context = replace(source("context_package"), content=text)
        packed_context, packed = architecture_sources_for_prompt((flow, context))
        self.assertLess(len(packed_context.content), len(text))
        body, legend = packed_context.content.rsplit("\n\n", 1)
        tag, ref = legend.split(" = ")
        self.assertEqual(body.replace(tag, ref), text)
        self.assertEqual(context.content, text)
        self.assertEqual(flow.content, graph.model_dump_json())
        data = json.loads(packed.content)
        data = data.get("evidence", data)
        lookup = data["evidence_key"]["artifact_ids"]
        steps = data["steps"]
        rows = [dict(zip(steps["columns"], r, strict=True)) for r in steps["rows"]]
        for row, step in zip(rows, graph.steps, strict=True):
            self.assertEqual(
                [(lookup[str(n)], loc) for n, loc in row["evidence"]],
                [(str(e.artifact_id), e.locator) for e in step.evidence],
            )
            self.assertEqual(row["rules"], step.rules)
            self.assertEqual(row["failure_handling"], step.failure_handling)
        self.assertEqual(len(data["scenario_paths"]["rows"]), len(graph.scenario_paths))
        self.assertEqual(
            architecture_sources_for_prompt((packed_context, packed)),
            (packed_context, packed),
        )

    def test_repeated_er_citations_are_reversible_and_local_to_the_source(self):
        er = model_result().output
        reference = str(uuid4())
        field = er.entities[0].fields[0]
        er.entities[0].fields = [
            field.model_copy(
                update={"name": f"code{i}", "source_references": [reference]}
            )
            for i in range(16)
        ]
        source_er = replace(
            source("entity_relationship_design"),
            media_type="application/json",
            content=er.model_dump_json(),
        )
        (packed,) = architecture_sources_for_prompt((source_er,))
        data = json.loads(packed.content)
        self.assertEqual(packed.content.count(reference), 1)
        self.assertEqual(source_er.content, er.model_dump_json())
        self.assertEqual(architecture_sources_for_prompt((packed,)), (packed,))
        fields = data["evidence"]["entities"][0]["fields"]
        for expected, row in zip(er.entities[0].fields, fields["rows"], strict=True):
            restored = dict(zip(fields["columns"], row, strict=True))
            restored["source_references"] = [
                data["citation_key"][key] for key in restored["source_references"]
            ]
            self.assertEqual(restored, expected.model_dump(mode="json"))
        # An existing alias in the original evidence must never acquire new meaning.
        er.entities[0].fields[0].rationale = "Retain original reference [ref-1]."
        collision = replace(source_er, content=er.model_dump_json())
        (safe,) = architecture_sources_for_prompt((collision,))
        self.assertNotIn("citation_key", json.loads(safe.content))

    async def test_mixed_flow_rows_round_trip_and_invalidate_older_drafts(self):
        graph = flow_result().output.business_flow()
        graph.steps[0].actor = None
        graph.steps[1].record_writes = [
            RecordWrite(entity_id="ENT-001", operation="create", fields=["consent"])
        ]
        graph.scenario_paths[0].required_step_ids = ["STEP-001"]
        graph.scenario_paths[1].additional_runs = [
            ScenarioRun(trigger_step_id="STEP-001", result_step_ids=["STEP-002"])
        ]
        flow = replace(
            source("data_flow_design"),
            media_type="application/json",
            content=graph.model_dump_json(),
        )
        indexed = indexed_flow_prompt(graph)
        (previous,) = compact_flow_sources(
            (replace(flow, content=indexed),), include_flow=True
        )
        (packed,) = architecture_sources_for_prompt((flow,))
        self.assertLess(len(packed.content.encode()), len(previous.content.encode()))
        self.assertEqual(flow.content, graph.model_dump_json())
        self.assertEqual(architecture_sources_for_prompt((packed,)), (packed,))

        def restore(value):
            if isinstance(value, list):
                return [restore(item) for item in value]
            if not isinstance(value, dict):
                return value
            if set(value) == {"columns", "rows"}:
                return [
                    dict(zip(value["columns"], restore(row), strict=True))
                    for row in value["rows"]
                ]
            return {k: restore(v) for k, v in value.items()}

        restored = restore(json.loads(packed.content)["evidence"])
        for row in restored["steps"]:
            if row["record_writes"] == []:
                del row["record_writes"]
        for row in restored["scenario_paths"]:
            for name in ("required_step_ids", "additional_runs"):
                if row[name] == []:
                    del row[name]
        self.assertEqual(restored, json.loads(indexed))

        storage = MemoryArtifactStorage()
        provider = LifecycleProvider(
            [_agent_result(azure_architecture(), "draft") for _ in range(3)]
        )

        async def preview(evidence):
            usage = []
            await reviewed_draft(
                provider,
                request(evidence),
                lambda value: validate_architecture(
                    value, {"REQ-001"}, require_deployment=True
                ),
                "Check design",
                usage,
                None,
                storage,
                stage="architecture",
                review_messages=(),
                coverage_subjects=architecture_review_subjects,
                required_coverage_ids={"REQ-001"},
            )
            return len(usage)

        self.assertEqual(await preview(previous), 2)
        self.assertEqual(await preview(packed), 2)
        self.assertEqual(await preview(packed), 0)
        graph.steps[1].record_writes[0].fields.append("owner")
        (changed,) = architecture_sources_for_prompt(
            (replace(flow, content=graph.model_dump_json()),)
        )
        self.assertEqual(await preview(changed), 2)

    def test_unrecognized_and_explicit_empty_flow_fields_are_left_intact(self):
        for field, value in (
            ("record_writes", None),
            ("record_writes", []),
            ("record_writes", ["invalid"]),
            ("external_field", "legacy"),
        ):
            with self.subTest(field=field, value=value):
                raw = flow_result().output.model_dump(mode="json")
                raw["steps"][0][field] = value
                flow = replace(
                    source("data_flow_design"),
                    media_type="application/json",
                    content=json.dumps(raw),
                )
                self.assertEqual(architecture_sources_for_prompt((flow,)), (flow,))

    def test_prompt_shares_unanimous_status_without_losing_any_approved_case(self):
        scenarios = [
            f"### REQ-001-SC-{i:02d} · Positive · Grant {i}\n\n"
            "- **Coverage status:** specified\n"
            f"- **Coverage rationale:** Policy {i}\n"
            "- **Given:** A current grant\n"
            "- **When:** A reviewer saves\n"
            f"- **Then:** Record {i} exactly once.\n"
            for i in range(1, 17)
        ]
        text = "# Requirement Story Baseline\n## REQ-001 · Access\n" + "".join(
            scenarios
        )
        baseline = replace(source("requirement_baseline"), content=text)
        (packed,) = architecture_sources_for_prompt((baseline,))
        self.assertIn(
            "All scenario rows have Coverage status specified", packed.content
        )
        self.assertEqual(
            [
                json.loads(line)
                for line in packed.content.splitlines()
                if line.startswith("[")
            ],
            [
                [
                    f"Policy {i}",
                    "A current grant",
                    "A reviewer saves",
                    f"Record {i} exactly once.",
                ]
                for i in range(1, 17)
            ],
        )
        self.assertEqual(architecture_sources_for_prompt((packed,)), (packed,))
        self.assertEqual(baseline.content, text)

    def test_prompt_shares_scenario_labels_preserving_boundaries_and_citations(self):
        template = (
            "### {} · Permission · Access\n\n"
            "- **Coverage status:** decision_required\n"
            "- **Coverage rationale:** BR-01 requires review\n"
            "- **Given:** 利用者がログインした\n"
            '- **When:** A "manager" asks for access\n'
            "- **Then:** Deny without a grant. {}\n"
        )
        citation = f"[Original BRD | {uuid4()}]"
        keys = ("REQ-001-SC-01", "REQ-001-SC-02", "REQ-001-SC-03")
        legacy = "### REQ-002-SC-01 · Existing format\n- **Then:** No change."
        text = (
            "# Requirement Story Baseline\n\n## REQ-001 · Access\n"
            + "".join(template.format(key, citation) for key in keys)
            + "## REQ-002 · Other\n"
            + legacy
        )
        baseline = replace(source("requirement_baseline"), content=text)
        (packed,) = architecture_sources_for_prompt((baseline,))
        body, legend = packed.content.rsplit("\n\n## Citation key\n", 1)
        tag, ref = legend.split(" = ")
        self.assertEqual(ref, citation)
        self.assertEqual(scenario_heading_ids(body, "REQ-001"), keys)
        self.assertTrue(body.endswith(legacy))
        self.assertEqual(
            [json.loads(line) for line in body.splitlines() if line.startswith("[")],
            [
                [
                    "decision_required",
                    "BR-01 requires review",
                    "利用者がログインした",
                    'A "manager" asks for access',
                    f"Deny without a grant. {tag}",
                ]
            ]
            * len(keys),
        )
        self.assertEqual(architecture_sources_for_prompt((packed,)), (packed,))
        self.assertEqual(baseline.content, text)
        self.assertLess(len(packed.content.encode()), len(text.encode()))

    def test_patch_keeps_other_nodes_and_uses_original_edge_indexes(self):
        draft = azure_architecture()
        view = draft.views[0]
        edge = view.edges[0].model_copy(update={"label": "Authorized SQL"})
        changed = apply_architecture_revision(
            draft,
            ArchitectureRevision(
                patches=[
                    dict(
                        kind="infrastructure", remove_edge_indices=[0], add_edges=[edge]
                    )
                ],
                coverage_updates=[
                    draft.coverage[0].model_copy(update={"rationale": "Access control"})
                ],
            ),
        )
        self.assertEqual(changed.views[0].edges, [*view.edges[1:], edge])
        self.assertEqual(changed.views[0].nodes, view.nodes)
        self.assertEqual(changed.views[1], draft.views[1])
        self.assertNotEqual(changed.coverage, draft.coverage)
        validate_architecture(changed, {"REQ-001"}, require_deployment=True)
        for update in (
            dict(remove_edge_indices=[999]),
            dict(remove_edge_indices=[0, 0]),
            dict(remove_node_ids=["api"], nodes=[view.nodes[0]]),
            dict(),
        ):
            with (
                self.subTest(update=update),
                self.assertRaises(ProviderUnavailableError),
            ):
                apply_architecture_revision(
                    draft,
                    ArchitectureRevision(
                        patches=[dict(kind="infrastructure", **update)]
                    ),
                )

    async def test_two_citation_errors_get_one_local_patch_and_full_review(self):
        baseline = source("requirement_baseline")
        decision = AIMessage("user", "Approved session policy")
        original = replace(request(baseline, source("other")), messages=(decision,))
        expected = azure_architecture()
        draft = expected.model_copy(deep=True)
        view = draft.views[0]
        view.nodes[0].status = None
        view.edges[0].evidence[0].quote = "Do not quote requirement IDs"
        revision = ArchitectureEvidenceRevision(
            edits=[
                dict(
                    location=f"infrastructure.{section}[0]",
                    status=row.status,
                    evidence=row.evidence,
                )
                for section, row in (
                    ("nodes", expected.views[0].nodes[0]),
                    ("edges", expected.views[0].edges[0]),
                )
            ]
        )
        provider = LifecycleProvider(
            [_agent_result(draft, "initial"), _agent_result(revision, "edit")]
        )
        with (
            patch.object(gemini_config, "GEMINI_THINKING_LEVEL", "medium"),
            patch.object(provider, "generate", wraps=provider.generate) as calls,
        ):
            output = await reviewed_draft(
                provider,
                original,
                lambda value: validate_architecture(
                    value, {"REQ-001"}, require_deployment=True
                ),
                "Check design",
                [],
                None,
                MemoryArtifactStorage(),
                stage="architecture",
                review_messages=(),
                coverage_subjects=architecture_review_subjects,
                required_coverage_ids={"REQ-001"},
            )
        self.assertEqual(output, expected)
        self.assertIsNone(view.nodes[0].status)
        initial, repair, review = [call.args[0] for call in calls.await_args_list]
        self.assertIs(initial.response_schema, ArchitectureDesign)
        self.assertIs(repair.response_schema, ArchitectureEvidenceRevision)
        self.assertEqual(repair.thinking_level, "medium")
        self.assertEqual(repair.sources, (baseline,))
        self.assertEqual(repair.messages[0], decision)
        self.assertNotIn("technology_stack", repair.messages[-1].text)
        self.assertIs(review.response_schema, ArtifactQualityReview)
        self.assertIn("technology_stack", review.sources[-1].content)

    def test_local_patch_rejects_scope_changes_and_falls_back_for_mixed_errors(self):
        draft = azure_architecture()
        view = draft.views[0]
        view.edges[0].evidence = []
        original = request(source("requirement_baseline"), source("other"))
        with self.assertRaises(ProviderUnavailableError) as failure:
            validate_architecture(draft, {"REQ-001"})
        history = [failure.exception.detail]
        repair = architecture_repair_request(original, draft, history)
        self.assertEqual(repair.sources, original.sources)
        edit = dict(
            location="infrastructure.edges[0]",
            status=view.edges[0].status,
            evidence=[dict(reference_id="REQ-001")],
        )
        for edits in (
            [edit, edit],
            [dict(edit, location="infrastructure.nodes[0]")],
            [dict(edit, status="unresolved")],
        ):
            with self.assertRaises(ProviderUnavailableError):
                apply_evidence_revision(
                    draft, ArchitectureEvidenceRevision(edits=edits), history
                )
        self.assertEqual(view.edges[0].evidence, [])
        view.edges[0].target = "missing"
        with self.assertRaises(ProviderUnavailableError) as failure:
            validate_architecture(draft, {"REQ-001"})
        report = json.loads(failure.exception.detail)["architecture_errors"]
        self.assertIn("infrastructure", report)
        self.assertIn("infrastructure.edges[0]", report)
        for feedback in ([failure.exception.detail], [*history, "edit failed"]):
            self.assertIs(
                architecture_repair_request(original, draft, feedback).response_schema,
                ArchitectureRevision,
            )

    def test_reference_repair_preserves_original_indices_and_revalidates_coverage(self):
        draft = azure_architecture()
        edge = draft.views[0].edges[0]
        original = edge.model_copy()
        edge.target = "missing"
        draft.coverage[0].node_ids = ["missing"]
        with self.assertRaises(ProviderUnavailableError) as failure:
            validate_architecture(draft, {"REQ-001"})
        feedback = failure.exception.detail
        req = request(source("requirement_baseline"))
        repair = architecture_repair_request(req, draft, [feedback])
        context = json.loads(repair.messages[-2].text)
        self.assertEqual(context["affected_edges"][0]["index"], 0)
        self.assertEqual(context["coverage"][0]["node_ids"], ["missing"])
        self.assertLess(len(repair.messages[-2].text), len(draft.model_dump_json()))
        self.assertEqual(repair.thinking_level, gemini_config.GEMINI_THINKING_LEVEL)
        revision = ArchitectureRevision(
            patches=[
                dict(
                    kind="infrastructure", remove_edge_indices=[0], add_edges=[original]
                )
            ],
            coverage_updates=[azure_architecture().coverage[0]],
        )
        merged = apply_architecture_revision(draft, revision)
        validate_architecture(merged, {"REQ-001"})
        self.assertEqual(merged.views[1], draft.views[1])
        self.assertEqual(merged.technology_stack, draft.technology_stack)
        fallback = architecture_repair_request(
            req, draft, [feedback, "Further changes"]
        )
        self.assertEqual(fallback.messages[-2].text, draft.model_dump_json())

    def test_repair_narrows_known_sources_only(self):
        baseline, flow, doc, other = map(
            source, ["requirement_baseline", "data_flow_design", "doc", "other"]
        )
        original = request(
            *architecture_sources_for_prompt((other, baseline, doc, flow))
        )
        self.assertEqual(
            [s.cacheable for s in original.sources], [True, True, False, False]
        )
        for ids, expected in (
            ([str(doc.artifact_id)], (baseline, flow, doc)),
            ([], (baseline, flow)),
            (None, original.sources),
            (["unknown"], original.sources),
        ):
            repair = architecture_repair_request(
                original,
                azure_architecture(),
                [finding(ids).model_dump_json(), "Additional validation issue"],
            )
            self.assertEqual(repair.sources, expected)
            self.assertEqual(repair.thinking_level, "high")
            self.assertIn("Additional validation issue", repair.messages[-1].text)
            self.assertIn("Show denial.", repair.messages[-1].text)

    async def test_parallel_checks_patch_only_neighbours_then_recheck_all_requirements(
        self,
    ):
        draft = large_design()
        changed = (
            draft.views[1]
            .nodes[-1]
            .model_copy(update={"responsibility": "Show denial."})
        )
        revision = ArchitectureRevision(patches=[dict(kind="ai", nodes=[changed])])
        provider = LifecycleProvider(
            [_agent_result(draft, "a"), _agent_result(revision, "b")]
        )
        generate = provider.generate
        source_baseline = source("requirement_baseline")
        batches = []
        final = []
        active = peak = 0
        storage = MemoryArtifactStorage()

        async def respond(req):
            nonlocal active, peak
            if req.response_schema in (ArtifactQualityReview, SubjectReview):
                # Count all active checks. The shared review competes for
                # the same two slots as both local reviewers.
                active += 1
                peak = max(peak, active)
                await asyncio.sleep(0)
                active -= 1
                candidate = json.loads(req.sources[-1].content)
                if "views" in candidate:
                    self.assertIs(req.response_schema, ArtifactQualityReview)
                    final.append(candidate)
                    self.assertIn("REQ-001", req.messages[-1].text)
                    if len(final) == 1:
                        return _agent_result(finding([]), "reject")
                else:
                    self.assertIn(
                        "only the exact subject ID in evidence", req.system_instruction
                    )
                    self.assertNotIn("short cue in evidence", req.system_instruction)
                    if len(batches) == 2:
                        self.assertEqual(candidate["nodes"][0], {"out_of_scope": True})
                        self.assertIn("node_id", candidate["nodes"][12])
                        self.assertIn("source", candidate["edges"][11])
                    batches.append(
                        next(
                            json.loads(m.text.split("Coverage subjects: ")[1])
                            for m in req.messages
                            if "Coverage subjects: " in m.text
                        )
                    )
            return await generate(req)

        with (
            patch.object(provider, "generate", side_effect=respond),
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 2),
        ):
            for _ in range(2):
                output = await reviewed_draft(
                    provider,
                    request(source_baseline),
                    lambda value: validate_architecture(value, {"REQ-001"}),
                    "Check design",
                    [],
                    None,
                    storage,
                    stage="architecture",
                    review_messages=(),
                    coverage_subjects=architecture_review_subjects,
                    required_coverage_ids={"REQ-001"},
                )
        self.assertEqual(peak, 2)
        self.assertEqual(len(batches), 3)
        self.assertEqual(
            set(batches[-1]),
            {"ARCH-AI-NODE-012", "ARCH-AI-NODE-013", "ARCH-AI-EDGE-012"},
        )
        self.assertEqual(len(final), 2)
        self.assertEqual(output.views[1].nodes[-1], changed)
        self.assertEqual(
            [r.response_schema for r in provider.requests],
            [ArchitectureDesign, ArchitectureRevision],
        )

    def test_scoped_view_labels_hidden_rows_without_making_them_evidence(self):
        view = large_design().views[1]
        original = view.model_dump(mode="json")
        candidate, locations = _review_candidate(
            request(), view, None, {"nodes": {1}, "edges": {2}}, True
        )
        data = json.loads(candidate)
        self.assertEqual(data["nodes"][0], {"out_of_scope": True})
        self.assertEqual(data["edges"][1], {"out_of_scope": True})
        self.assertEqual(data["nodes"][1], original["nodes"][1])
        self.assertEqual(data["edges"][2], original["edges"][2])
        self.assertFalse(any(k.startswith("/nodes/0/") for k in locations))
        self.assertIn("/nodes/1/node_id", locations)
        self.assertEqual(view.model_dump(mode="json"), original)

    async def test_failed_claim_is_rechecked_without_repeating_valid_siblings(self):
        draft = large_design()
        provider = LifecycleProvider([])
        generate = provider.generate
        baseline = source("requirement_baseline")
        storage = MemoryArtifactStorage()
        batches = []

        async def respond(req):
            result = await generate(req)
            if json.loads(req.sources[-1].content)["kind"] == "ai":
                batches.append([row.evidence for row in result.output.coverage])
                if len(batches) == 1:
                    result.output.coverage[-1].status = "unsupported"
                    result.output.coverage[-1].explanation = "Missing evidence."
            return result

        async def check():
            await review_architecture_claims(
                provider,
                request(baseline),
                draft,
                architecture_review_subjects(draft),
                storage,
                [],
                "Check design",
                {},
            )

        with patch.object(provider, "generate", side_effect=respond):
            with self.assertRaises(QualityReviewError):
                await check()
            draft.views[1].edges[-1].label = "Corrected authorization"
            await check()
        self.assertEqual(len(batches), 2)
        self.assertEqual(
            set(batches[-1]),
            {
                "ARCH-AI-NODE-012",
                "ARCH-AI-NODE-013",
                "ARCH-AI-EDGE-012",
            },
        )

    async def test_recovery_reuses_passed_view_and_rechecks_changed_evidence(self):
        draft = large_design()
        provider = LifecycleProvider([])
        storage = MemoryArtifactStorage()
        baseline = source("requirement_baseline")
        subjects = architecture_review_subjects(draft)

        async def check(evidence):
            usage = []
            await review_architecture_claims(
                provider,
                request(evidence),
                draft,
                subjects,
                storage,
                usage,
                "Review design",
                {},
            )
            return len(usage)

        self.assertEqual(await check(baseline), 2)
        self.assertEqual(await check(baseline), 0)
        self.assertEqual(
            await check(replace(baseline, content="Updated requirements")), 2
        )

    async def test_queued_cross_review_starts_early_and_keeps_finding_order(self):
        draft = large_design()
        calls = []

        async def review(*args, **kwargs):
            label = args[2].kind if args else "shared"
            calls.append(label)
            await asyncio.sleep(0)
            rejection = finding(None)
            rejection.findings[0].issue = label
            raise QualityReviewError(rejection)

        with (
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 2),
            patch(
                "core.v1.services.delivery_stages.architecture_review.review_artifact",
                side_effect=review,
            ),
            self.assertRaises(QualityReviewError) as failure,
        ):
            await review_architecture_claims(
                LifecycleProvider([]),
                request(),
                draft,
                architecture_review_subjects(draft),
                None,
                [],
                "Check design",
                {},
                cross_review=review,
            )
        self.assertEqual(calls[0], "shared")
        self.assertEqual(
            [f.issue for f in failure.exception.review.findings],
            [v.kind for v in draft.views if v.nodes] + ["shared"],
        )

    async def test_global_and_local_reviews_overlap_and_merge_all_findings(self):
        draft = large_design()
        running = 0
        ready = asyncio.Event()

        async def review(*args, **kwargs):
            nonlocal running
            running += 1
            if running == 3:
                ready.set()
            await asyncio.wait_for(ready.wait(), 2)
            raise QualityReviewError(finding(None))

        with (
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3),
            patch(
                "core.v1.services.delivery_stages.architecture_review.review_artifact",
                side_effect=review,
            ),
            self.assertRaises(QualityReviewError) as failure,
        ):
            await review_architecture_claims(
                LifecycleProvider([]),
                request(),
                draft,
                architecture_review_subjects(draft),
                None,
                [],
                "Check design",
                {},
                cross_review=review,
            )
        self.assertEqual(len(failure.exception.review.findings), 3)

    async def test_failures_from_both_views_block_and_reach_one_repair(self):
        draft = large_design()
        with (
            patch(
                "core.v1.services.delivery_stages.architecture_review.review_artifact",
                side_effect=QualityReviewError(finding(None)),
            ),
            self.assertRaises(QualityReviewError) as failure,
        ):
            await review_architecture_claims(
                LifecycleProvider([]),
                request(),
                draft,
                architecture_review_subjects(draft),
                None,
                [],
                "Check design",
                {},
            )
        self.assertEqual(len(failure.exception.review.findings), 2)
