"""Check reuse of verified architecture claims across a bound owner revision."""

import hashlib
import json
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.agents.runtime.quality_review import ArtifactQualityReview
from core.v1.services.delivery_stages.architecture_review import (
    ArchitectureClaimHistory,
    review_architecture_claims,
)
from core.v1.services.delivery_stages.service import architecture_review_subjects
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence, PriorEvidence
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import LifecycleProvider, _agent_result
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

    async def test_bound_edit_rechecks_component_neighbors_and_both_global_checks(self):
        draft, evidence = self.owner_edit()
        await self.review(draft, evidence)
        self.assertEqual(
            self.batches, [{"ARCH-AI-NODE-012", "ARCH-AI-NODE-013", "ARCH-AI-EDGE-012"}]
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
