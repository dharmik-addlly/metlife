"""Check reuse of verified architecture claims across a bound owner revision."""

import hashlib
import json
import unittest
from dataclasses import replace
from functools import partial
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.agents.runtime.quality_review import ArtifactQualityReview
from core.v1.services.delivery_stages.architecture_review import (
    ArchitectureClaimHistory,
    architecture_check_summary,
    architecture_repair_request,
    review_architecture_claims,
)
from core.v1.services.delivery_stages.schemas import (
    ArchitectureEvidence,
    ArchitectureRevision,
)
from core.v1.services.delivery_stages.service import (
    _architecture_questions,
    architecture_review_subjects,
)
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence, PriorEvidence
from core.v1.services.prototype.draft_cache import reviewed_draft
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.delivery_stage_results import architecture
from tests.test_architecture_review import large_design, request, source
from utils.v1.enum import ArtifactClassification


class ArchitectureOwnerClaimTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.draft = large_design()
        self.baseline = source("requirement_baseline")
        self.provider = LifecycleProvider([])
        self.storage = MemoryArtifactStorage()
        self.batches = []
        self.cross = AsyncMock(return_value=_agent_result({}, "whole design"))
        self.permissions = AsyncMock(return_value=None)
        self.draft.views[0].controls.append("Verify role access before entry.")
        self.evidence = ApprovedEvidence(
            uuid4(),
            self.baseline.artifact_id,
            uuid4(),
            "approved-input",
            ArtifactClassification.INTERNAL,
            "stage-fingerprint",
            self.baseline,
            (),
            None,
        )

        async def local(provider, req, view, *, coverage_subjects, **options):
            self.batches.append(set(coverage_subjects))
            return _agent_result(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence=key,
                            candidate_location=path,
                            status="covered",
                            explanation=claim,
                        )
                        for key, (path, claim) in coverage_subjects.items()
                    ],
                    findings=[],
                    decision_checks=[],
                ),
                "local",
            )

        module = "core.v1.services.delivery_stages.architecture_review"
        self.enterContext(patch(module + ".review_artifact", side_effect=local))
        self.enterContext(patch(module + ".check_permissions", self.permissions))
        history = await self.review(self.draft, self.evidence)
        self.published = self.draft.model_copy(deep=True)
        await history.save(self.storage, self.draft, self.published)
        self.passed_cache = self.storage.values.copy()

    async def review(self, draft, evidence, question_messages=()):
        self.batches.clear()
        self.cross.reset_mock()
        self.permissions.reset_mock()
        history = ArchitectureClaimHistory(
            evidence, question_messages=question_messages
        )
        prior = (evidence.prior.source,) if evidence.prior else ()
        req = replace(
            request(self.baseline, *prior),
            messages=(*evidence.generation_messages, *question_messages),
        )
        await review_architecture_claims(
            self.provider,
            req,
            draft,
            architecture_review_subjects(draft),
            self.storage,
            [],
            "same policy",
            {},
            cross_review=self.cross,
            history=history,
        )
        self.cross.assert_awaited_once()
        self.permissions.assert_awaited_once()
        return history

    def owner_edit(self):
        raw = self.published.model_dump_json()
        prior = replace(source("prior_architecture_design"), content=raw)
        digest = hashlib.sha256(raw.encode()).hexdigest()
        evidence = replace(
            self.evidence,
            review_messages=(
                AIMessage("user", "Update the final component", revision_target="ai"),
            ),
            prior=PriorEvidence(
                prior.artifact_id, uuid4(), digest, self.evidence.classification, prior
            ),
        )
        draft = self.published.model_copy(deep=True)
        draft.views[1].nodes[-1].responsibility = "Reconcile the completed review."
        return draft, evidence

    async def test_component_writer_keeps_original_indices_and_reviews_full_design(
        self,
    ):
        draft = self.published
        view = draft.views[1]
        comment = AIMessage("user", "Clarify agent-6.", revision_target="ai")
        prior = replace(
            source("prior_architecture_design"), content=draft.model_dump_json()
        )
        req = replace(request(self.baseline, prior), messages=(comment,))
        changed = view.nodes[7].model_copy(
            update={"responsibility": "Verify the handoff."}
        )
        edge = view.edges[7].model_copy(update={"label": "Verified handoff"})
        patch_result = ArchitectureRevision(
            patches=[
                dict(
                    kind="ai",
                    nodes=[changed],
                    remove_edge_indices=[7],
                    add_edges=[edge],
                )
            ]
        )
        provider = LifecycleProvider([_agent_result(patch_result, "edit")])
        check = AsyncMock()
        with patch(
            "core.v1.services.prototype.draft_cache._review_architecture"
        ) as review:
            result = await reviewed_draft(
                provider,
                req,
                check,
                "Check design",
                [],
                None,
                MemoryArtifactStorage(),
                stage="architecture",
                review_messages=(comment,),
                coverage_subjects=architecture_review_subjects,
                required_coverage_ids={"REQ-001"},
                review_request=req,
            )
        writer = provider.requests[0]
        excerpt = json.loads(writer.messages[-2].text)
        self.assertEqual(excerpt["original_edge_indices"], [6, 7])
        self.assertEqual(
            [node["node_id"] for node in excerpt["views"][0]["nodes"]],
            ["agent-5", "agent-6", "agent-7"],
        )
        self.assertEqual(
            result.views[1].edges, [*view.edges[:7], *view.edges[8:], edge]
        )
        self.assertEqual(result.views[0], draft.views[0])
        self.assertEqual(result.views[1].nodes[7], changed)
        self.assertEqual(result.coverage, draft.coverage)
        check.assert_awaited_with(result)
        self.assertEqual(review.call_args.args[1].sources, req.sources)
        self.assertEqual(review.call_args.args[2], result)

    def test_unique_label_scopes_edit_but_ambiguous_or_shared_edits_keep_view(self):
        draft = self.published.model_copy(deep=True)
        view = draft.views[1]
        view.nodes[7].label = "Email review gate"
        comment = AIMessage("user", "Clarify Email review gate.", revision_target="ai")
        req = replace(request(self.baseline), messages=(comment,))

        def context():
            writer = architecture_repair_request(
                req,
                draft,
                ["Apply the edit."],
                view_target="ai",
                owner_comments=(comment,),
            )
            return json.loads(writer.messages[-2].text)

        self.assertEqual(context()["original_edge_indices"], [6, 7])
        view.nodes[3].label = "Email review gate"
        self.assertEqual(len(context()["views"][0]["nodes"]), len(view.nodes))
        view.nodes[3].label = "Other gate"
        draft.unresolved_inputs = ["Who approves?"]
        self.assertEqual(len(context()["views"][0]["nodes"]), len(view.nodes))

    def test_shared_changes_keep_both_views_and_exact_artifact_quotes(self):
        draft = self.published.model_copy(deep=True)
        draft.unresolved_inputs = ["Which gateway should be used?"]
        citation = ArchitectureEvidence(
            reference_id=str(self.baseline.artifact_id), quote="Approved input"
        )
        draft.views[1].nodes[0].evidence = [
            ArchitectureEvidence(reference_id="REQ-001"),
            citation,
        ]
        comment = AIMessage("user", "Resolve gateway choice for agent-6.")
        req = replace(request(self.baseline), messages=(comment,))
        writer = architecture_repair_request(
            req, draft, ["Apply the answer."], owner_comments=(comment,)
        )
        context = json.loads(writer.messages[-2].text)
        self.assertEqual(len(context["views"]), 2)
        self.assertEqual(
            context["views"][1]["nodes"][0]["evidence"],
            ["REQ-001", citation.model_dump()],
        )
        self.assertEqual(context["unresolved_inputs"], draft.unresolved_inputs)
        self.assertEqual(
            context["coverage"], [row.model_dump() for row in draft.coverage]
        )
        self.assertEqual(writer.sources, req.sources)

    async def test_bound_edit_rechecks_component_neighbors_and_both_global_checks(self):
        draft, evidence = self.owner_edit()
        history = await self.review(draft, evidence)
        changed = {"ARCH-AI-NODE-012", "ARCH-AI-NODE-013", "ARCH-AI-EDGE-012"}
        self.assertEqual(self.batches, [changed])
        await history.save(self.storage, draft, draft)
        digest = hashlib.sha256(draft.model_dump_json().encode()).hexdigest()
        groups = await architecture_check_summary(
            self.storage, evidence.system_version_id, evidence.fingerprint, digest
        )
        self.assertEqual(
            set(next(g["items"] for g in groups if not g["reused"])), changed
        )
        self.assertTrue(next(g["items"] for g in groups if g["reused"]))
        self.assertEqual(
            await architecture_check_summary(
                self.storage, evidence.system_version_id, "other-fingerprint", digest
            ),
            [],
        )

    async def test_question_checklist_is_scoped_to_the_whole_design(self):
        draft, evidence = self.owner_edit()
        note = AIMessage("user", "Check ARCH-QUESTION-001 on the complete design.")
        await self.review(draft, evidence, (note,))
        self.assertEqual(
            self.batches, [{"ARCH-AI-NODE-012", "ARCH-AI-NODE-013", "ARCH-AI-EDGE-012"}]
        )
        permission_request = self.permissions.await_args.args[1]
        self.assertEqual(permission_request.messages, evidence.generation_messages)

    async def test_resolved_control_reuses_only_unaffected_small_design_claims(self):
        base = architecture()
        question = "REQ-001: require confirmation before saving?"
        base.unresolved_inputs = [question]
        base.views[1].nodes[0].evidence = ["REQ-002"]
        base.coverage.append(
            base.coverage[0].model_copy(
                update={"requirement_id": "REQ-002", "node_ids": ["no-ai"]}
            )
        )
        subjects = architecture_review_subjects(base)
        review = AsyncMock(return_value=_agent_result({}, "whole design"))

        async def run(draft, evidence):
            keys, notes = _architecture_questions(evidence)
            history = ArchitectureClaimHistory(evidence, question_messages=notes)
            prior = (evidence.prior.source,) if evidence.prior else ()
            req = replace(
                request(self.baseline, *prior),
                messages=(*evidence.generation_messages, *notes),
            )
            await history.review_small(
                self.storage,
                req,
                self.provider,
                "same policy",
                draft,
                subjects,
                partial(
                    review,
                    req,
                    draft,
                    required_coverage_ids={"REQ-001", "REQ-002"} | keys,
                    coverage_subjects=subjects,
                ),
            )
            return history

        history = await run(base, self.evidence)
        await history.save(self.storage, base, base)
        raw = base.model_dump_json()
        prior = replace(source("prior_architecture_design"), content=raw)
        evidence = replace(
            self.evidence,
            prior=PriorEvidence(
                prior.artifact_id,
                uuid4(),
                hashlib.sha256(raw.encode()).hexdigest(),
                self.evidence.classification,
                prior,
            ),
            decision_messages=(
                AIMessage(
                    "user",
                    "Confirm before saving.",
                    decision_records=(("answer", question, "Confirm before saving."),),
                ),
            ),
            architecture_answer_ids=frozenset({"answer"}),
        )
        revised = base.model_copy(deep=True)
        revised.unresolved_inputs.clear()
        revised.views[0].controls[0] = "Verify JWT and confirm before saving."
        revised.decisions.append("REQ-001 requires confirmation.")
        history = await run(revised, evidence)
        self.assertEqual(history.inherited, {"ARCH-AI-NODE-001"})
        call = review.await_args
        self.assertEqual(
            set(call.kwargs["coverage_subjects"]), subjects.keys() - history.inherited
        )
        self.assertEqual(
            call.kwargs["required_coverage_ids"],
            {"REQ-001", "REQ-002", "ARCH-QUESTION-001"},
        )
        self.assertEqual(call.args[0].messages[0], evidence.decision_messages[0])
        self.assertEqual(call.args[0].sources, (self.baseline, prior))
        self.assertEqual(call.args[1], revised)

        attached = AIMessage(
            "user",
            render_prompt(
                "shared/evidence_service_messages",
                "review_comment",
                id="answer",
                body=(
                    f"Question 1 · Architecture version 1\n{question}"
                    "\n\nDiscussion:\nConfirm before saving."
                ),
            ),
        )
        with_comment = replace(evidence, review_messages=(attached,))
        self.assertEqual(
            (await run(revised, with_comment)).inherited, history.inherited
        )
        for invalid in (
            replace(
                with_comment,
                review_messages=(
                    replace(attached, text=attached.text + " And export records."),
                ),
            ),
            replace(evidence, checksum_sha256="new-input"),
            replace(evidence, architecture_answer_ids=frozenset({"unrelated"})),
            replace(evidence, review_messages=(AIMessage("user", "Other work"),)),
        ):
            self.assertFalse((await run(revised, invalid)).inherited)
        revised.views[0].controls[0] += " Apply REQ-002 too."
        self.assertFalse((await run(revised, evidence)).inherited)
        revised.views[0].controls[0] = "Verify JWT and confirm before saving."
        revised.views[1].assumptions.append("Different operating environment")
        self.assertFalse((await run(revised, evidence)).inherited)

    async def test_changed_evidence_decisions_or_shared_design_require_all_claims(self):
        draft, evidence = self.owner_edit()
        changed = draft.model_copy(deep=True)
        changed.decisions.append("Use a separate deployment.")
        cases = (
            (
                draft,
                replace(
                    evidence,
                    decision_messages=(AIMessage("user", "Other permission decision"),),
                ),
            ),
            (draft, replace(evidence, system_version_id=uuid4())),
            (draft, replace(evidence, checksum_sha256="new-input")),
            (
                draft,
                replace(
                    evidence,
                    review_messages=(
                        AIMessage("user", "Change the whole architecture"),
                    ),
                ),
            ),
            (
                draft,
                replace(evidence, prior=replace(evidence.prior, checksum_sha256="bad")),
            ),
            (changed, evidence),
        )
        for candidate, scope in cases:
            with self.subTest(scope=scope.fingerprint):
                self.storage.values = self.passed_cache.copy()
                await self.review(candidate, scope)
                self.assertEqual(sorted(map(len, self.batches)), [13, 25])

    async def test_missing_or_corrupt_parent_proof_falls_back_to_full_review(self):
        draft, evidence = self.owner_edit()
        key = next(k for k in self.passed_cache if "/published-architecture/" in k)
        for broken in (None, {"checksum": "broken", "claims": {}}):
            self.storage.values = self.passed_cache.copy()
            self.storage.values.pop(key)
            if broken is not None:
                self.storage.values[key] = json.dumps(broken).encode()
            await self.review(draft, evidence)
            self.assertEqual(sorted(map(len, self.batches)), [13, 25])

    async def test_host_normalized_claims_are_rechecked_with_incident_edges(self):
        history = await self.review(self.draft, self.evidence)
        self.published.views[0].nodes[0].technology = "Host-selected runtime."
        await history.save(self.storage, self.draft, self.published)
        draft, evidence = self.owner_edit()
        await self.review(draft, evidence)
        covered = set.union(*self.batches)
        self.assertIn("ARCH-INFRASTRUCTURE-NODE-001", covered)
        self.assertIn("ARCH-AI-NODE-013", covered)
        self.assertLess(len(covered), 38)

        # Reverting the host-normalized component cannot reuse its unpublished form.
        before = self.published.model_copy(deep=True)
        before.views[0].nodes[0] = self.draft.views[0].nodes[0]
        evidence = replace(
            evidence,
            review_messages=(
                AIMessage(
                    "user",
                    "Change the first component",
                    revision_target="infrastructure",
                ),
            ),
        )
        await self.review(before, evidence)
        self.assertIn("ARCH-INFRASTRUCTURE-NODE-001", set.union(*self.batches))

    async def test_optional_proof_write_failure_preserves_successful_review(self):
        history = await self.review(self.draft, self.evidence)
        with patch.object(
            self.storage, "save", side_effect=OSError("unavailable")
        ) as save:
            await history.save(self.storage, self.draft, self.published)
        save.assert_awaited_once()
