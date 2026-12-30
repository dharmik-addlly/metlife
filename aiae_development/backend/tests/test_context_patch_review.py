"""Exercise the Context generation, patch, citation and review path offline."""

import asyncio
import json
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
)
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
    ContextPermission,
    SourceInventoryItem,
)
from core.v1.services.context.context_package_service import (
    ContextPackageService,
    _audit_package,
)
from core.v1.services.context.package_review import RepairScope
from core.v1.services.context.package_revision import (
    PackageRevision,
    StatementEdit,
    apply_revision,
)
from core.v1.services.context.permission_evidence import (
    PermissionEvidence,
    PermissionReview,
)
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from utils.v1.errors import ProviderUnavailableError

TARGET = "/sections/0/statements/0/text"
RELATED = "/sections/1/statements/0/text"
RULE = "LN-01 Keep settings"
CORRECTED = "LN-01 Keep settings after restart"
CASE = "T01 Check LN-01 after restart"


def covered(key, path, quote):
    return dict(
        evidence=f"{key} Settings persist",
        candidate_location=path,
        candidate_quote=quote,
        explanation="Verified against evidence",
        status="covered",
    )


def passed(*rows):
    return ArtifactQualityReview(coverage=list(rows), decision_checks=[], findings=[])


class ContextPatchTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.rules = AISource(
            uuid4(), "Rules", "business_rules", "text/plain", CORRECTED + "\n" + CASE
        )
        self.other = AISource(
            uuid4(),
            "Manual",
            "business_requirements",
            "text/plain",
            "Unrelated instructions. " * 500,
        )
        self.context = SimpleNamespace(sources=(self.rules, self.other))
        self.answer = SimpleNamespace(
            id=uuid4(), body="The settings apply to all staff."
        )
        self.draft = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading=title,
                    statements=[
                        ContextPackageStatementOutput(
                            text=text,
                            classification="supported",
                            source_references=[str(source.artifact_id)],
                        )
                    ],
                )
                for title, text, source in (
                    ("Rules", RULE, self.rules),
                    ("Checks", CASE, self.rules),
                    ("Other", "Unrelated instructions.", self.other),
                )
            ]
        )
        self.rejection = ArtifactQualityReview(
            coverage=[
                covered("T01", RELATED, CASE),
                dict(
                    evidence=CORRECTED,
                    candidate_location=TARGET,
                    explanation="Missing restart",
                    status="missing",
                ),
            ],
            decision_checks=[],
            findings=[
                dict(
                    location=TARGET,
                    evidence=CORRECTED,
                    issue="Missing restart",
                    correction="Preserve settings after restart",
                    severity="material",
                    confidence="high",
                    repair_source_ids=[str(self.rules.artifact_id)],
                )
            ],
        )
        self.revision = PackageRevision(
            edits=[
                StatementEdit(
                    heading="Rules",
                    old_text=RULE,
                    statement=self.draft.sections[0]
                    .statements[0]
                    .model_copy(update={"text": CORRECTED}),
                )
            ]
        )
        self.scope = RepairScope.local(self.draft, self.rejection)
        self.request = ContextPackageService._provider_request(
            self.context, (self.answer,)
        )

    async def generate(self, *outputs):
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(result, "synthetic")
            for result in (self.draft, self.rejection, self.revision, *outputs)
        ]
        _, markdown = await ContextPackageService._generate_markdown(
            provider, self.context, self.context, (self.answer,)
        )
        self.assertIn(CORRECTED, markdown)
        self.assertIn(CASE, markdown)
        self.assertIn("Unrelated instructions.", markdown)
        return [call.args[0] for call in provider.generate.await_args_list]

    async def test_one_local_fix_finishes_without_repeating_full_review(self):
        requests = await self.generate(
            passed(
                covered("FIX1", TARGET, CORRECTED), covered("EDIT1", TARGET, CORRECTED)
            )
        )
        draft, original, repair, focused = requests
        self.assertEqual(
            draft.sources,
            (replace(self.rules, content=f"L1\t{CORRECTED}\nL2\t{CASE}"), self.other),
        )
        self.assertEqual(original.sources[:-1], self.context.sources)
        self.assertEqual(repair.sources, (self.rules,))
        self.assertNotIn("Unrelated instructions.", repair.messages[-1].text)
        self.assertEqual(focused.sources[:-1], (self.rules,))
        self.assertIn(CASE, focused.sources[-1].content)
        self.assertNotIn("Unrelated instructions.", focused.sources[-1].content)
        self.assertIn(self.answer.body, focused.messages[0].text)
        self.assertEqual(
            focused.thinking_level, gemini_config.GEMINI_REVIEW_THINKING_LEVEL
        )
        self.assertIn("FIX1", focused.system_instruction)
        self.assertIn("EDIT1", focused.system_instruction)
        # A linked statement remains visible for contradictions but cannot
        # close a finding on an edited field.
        index = next(
            m.text for m in focused.messages if "Candidate field references:" in m.text
        )
        self.assertIn(TARGET, index)
        self.assertNotIn(RELATED, index)

    def answer_gap(self):
        answer = str(self.answer.id)
        sample = replace(self.other, category="data_sample")
        self.context.sources = (self.rules, sample)
        record = SimpleNamespace(
            id=self.answer.id,
            answered_question="Which staff are in scope?",
            sender_type=None,
        )
        request = ContextPackageService._provider_request(
            self.context, (self.answer,), (record,)
        )
        self.draft.sections[0].statements[0].source_references.append(answer)
        self.rejection.findings[0].repair_source_ids = [answer]
        missing = self.rejection.coverage[-1]
        missing.candidate_location = "Rules"
        missing.evidence = f"Answer {answer[:8]} applies to all staff"
        self.rejection.findings.append(
            self.rejection.findings[0].model_copy(
                update=dict(
                    location="Rules",
                    issue=missing.explanation,
                    evidence=missing.evidence,
                    correction=missing.coverage_correction,
                    repair_source_ids=None,
                )
            )
        )
        after = self.draft.model_copy(deep=True)
        after.sections[0].statements.append(
            ContextPackageStatementOutput(
                text=self.answer.body,
                source_references=[answer],
                classification="supported",
            )
        )
        return request, after, RepairScope.local(self.draft, self.rejection)

    def test_formal_answer_omission_preserves_policy_and_excludes_unrelated_samples(
        self,
    ):
        request, after, scope = self.answer_gap()
        repair = scope.evidence(request, self.draft)
        self.assertEqual(repair.sources, (self.rules,))
        self.assertEqual(repair.messages, request.messages)
        review = scope.after_patch(request, self.draft, after)
        self.assertEqual(review.request.sources, (self.rules,))
        self.assertEqual(review.request.messages, request.messages)
        self.assertEqual(review.candidate.sections, after.sections)
        self.assertEqual(set(review.checks), {"EDIT1", "FIX1", "FIX2"})
        self.assertEqual(self.request.sources[1], self.other)

    def test_answer_selection_never_hides_linked_samples_or_unknown_findings(self):
        request, after, scope = self.answer_gap()
        answer = str(self.answer.id)
        for package in (self.draft, after):
            package.sections[-1].statements[0].source_references.append(answer)
        self.assertEqual(scope.evidence(request, self.draft), request)
        self.assertEqual(scope.after_patch(request, self.draft, after).request, request)
        for package in (self.draft, after):
            package.sections[-1].statements[0].source_references.remove(answer)
        for untrusted in (
            replace(
                request, messages=(replace(request.messages[0], decision_records=()),)
            ),
            replace(request, messages=(*request.messages, request.messages[0])),
        ):
            self.assertEqual(scope.evidence(untrusted, self.draft), untrusted)
            self.assertEqual(
                scope.after_patch(untrusted, self.draft, after).request, untrusted
            )
        after.sections[0].statements[-1].source_references.append(
            str(self.other.artifact_id)
        )
        self.assertEqual(scope.after_patch(request, self.draft, after).request, request)
        self.rejection.findings[-1].evidence = "Another unresolved finding"
        self.assertEqual(scope.evidence(request, self.draft), request)
        self.rejection.findings[-1].evidence = self.rejection.coverage[-1].evidence = (
            f"Linked evidence {answer[:8]} and {self.other.artifact_id}"
        )
        self.assertEqual(scope.evidence(request, self.draft), request)

    async def test_equivalent_finding_pointer_preserves_scoped_review(self):
        self.rejection.findings[0].location = "$.sections[0].statements[0].text"
        self.assertIsNotNone(RepairScope.local(self.draft, self.rejection))
        draft, _, repair, focused = await self.generate(
            passed(
                covered("FIX1", TARGET, CORRECTED), covered("EDIT1", TARGET, CORRECTED)
            )
        )
        self.assertEqual(repair.sources, (self.rules,))
        self.assertEqual(focused.sources[:-1], (self.rules,))
        self.assertIn("EDIT1", focused.system_instruction)
        self.assertIn("every affected example", draft.system_instruction)
        self.assertIn("exact expected result", repair.system_instruction)
        self.assertEqual(
            repair.prompt_version, draft.prompt_version + "-statement-repair-v6"
        )

    def test_heading_and_pointer_must_agree_before_scoping_review(self):
        finding = self.rejection.findings[0]
        for location in (f"Rules ({TARGET})", f"Rules ({TARGET}"):
            finding.location = location
            self.assertEqual(
                RepairScope.local(self.draft, self.rejection).sections, {0}
            )
        for location in (
            f"Checks ({TARGET})",
            f"Rules ({RELATED})",
            f"Rules ({TARGET} or {RELATED})",
            "Rules (/sections/0/statements/98/text)",
        ):
            finding.location = location
            self.assertIsNone(RepairScope.local(self.draft, self.rejection))
        finding.location = f"Rules ({TARGET})"
        self.draft.sections[2].heading = "Rules"
        self.assertIsNone(RepairScope.local(self.draft, self.rejection))

    def test_finding_pointer_which_also_names_another_heading_is_ambiguous(self):
        self.draft.sections[2].heading = TARGET
        self.assertIsNone(RepairScope.local(self.draft, self.rejection))

    async def test_repair_totals_include_rejected_review_and_original_draft(self):
        provider = AsyncMock()
        focused = passed(
            covered("FIX1", TARGET, CORRECTED), covered("EDIT1", TARGET, CORRECTED)
        )
        provider.generate.side_effect = [
            replace(
                _agent_result(value, "m"),
                cached_input_token_count=i,
                explicit_cache_used=i == 1,
            )
            for i, value in enumerate(
                (self.draft, self.rejection, self.revision, focused), 1
            )
        ]
        with patch(
            "core.v1.services.context.context_package_service.perf_counter",
            side_effect=[10, 11.5],
        ):
            result, _ = await ContextPackageService._generate_markdown(
                provider, self.context, self.context, (self.answer,)
            )
        self.assertEqual(provider.generate.await_count, 4)
        self.assertEqual(
            (result.input_token_count, result.output_token_count), (48, 32)
        )
        self.assertEqual(result.cached_input_token_count, 10)
        self.assertTrue(result.explicit_cache_used)
        self.assertEqual(result.latency_ms, 1500)
        self.assertEqual(result.output.sections[0].statements[0].text, CORRECTED)

    async def test_resume_rebuilds_scope_only_from_the_original_review(self):
        self.context.system_version_id = uuid4()
        self.context.state_hash = "unchanged"
        self.context.selected_artifact_ids = (
            self.rules.artifact_id,
            self.other.artifact_id,
        )
        for lost_review in (False, True):
            with self.subTest(lost_review=lost_review):
                storage = MemoryArtifactStorage()
                progress = []
                provider = AsyncMock()
                focused = passed(
                    covered("FIX1", TARGET, CORRECTED),
                    covered("EDIT1", TARGET, CORRECTED),
                )
                full = passed(covered("LN-01", TARGET, CORRECTED))
                provider.generate.side_effect = [
                    _agent_result(self.draft, "draft"),
                    _agent_result(self.rejection, "review"),
                    _agent_result(self.revision, "revision"),
                    ProviderUnavailableError("provider_timeout"),
                    _agent_result(full if lost_review else focused, "complete"),
                ]

                async def generate(
                    provider=provider, progress=progress, storage=storage
                ):
                    return await ContextPackageService._generate_markdown(
                        provider,
                        self.context,
                        self.context,
                        (self.answer,),
                        progress.append,
                        storage=storage,
                        checkpoint_scope="same-scope",
                    )

                with self.assertRaises(ProviderUnavailableError):
                    await generate()
                self.assertEqual(provider.generate.await_count, 4)
                if lost_review:
                    for key in list(storage.values):
                        if key.startswith("review-cache/"):
                            del storage.values[key]
                progress.clear()
                result, markdown = await generate()
                self.assertEqual(result.input_token_count, 12)
                self.assertEqual(result.output_token_count, 8)
                self.assertIn(CORRECTED, markdown)
                self.assertEqual(provider.generate.await_count, 5)
                final = provider.generate.call_args.args[0]
                self.assertEqual("EDIT1" in final.system_instruction, not lost_review)
                self.assertEqual(
                    "Unrelated instructions." in final.sources[-1].content, lost_review
                )
                self.assertEqual(progress[0]["step"], "resuming_draft")
                self.assertNotIn("drafting", [p["step"] for p in progress])

    async def test_parallel_reviews_collect_both_findings_before_repair(self):
        source = replace(
            self.rules,
            content="Role\tPermissions\nManager\tview team tasks\n"
            "Employee\tview own tasks\n"
            "Unrelated project history",
        )
        self.draft.sections[1].statements.extend(
            ContextPackageStatementOutput(
                classification="supported",
                text="Permission",
                permission=ContextPermission(role=role, action="view", scope=scope),
                source_references=[str(source.artifact_id)],
            )
            for role, scope in (("Manager", "tasks"), ("Employee", "own tasks"))
        )
        self.context.sources = (source, self.other)
        request = ContextPackageService._provider_request(self.context, (self.answer,))
        provider = AsyncMock()
        started = asyncio.Barrier(2)

        async def review(sent):
            await started.wait()
            if sent.response_schema is not PermissionReview:
                self.assertIn(CASE, sent.sources[-1].content)
                return _agent_result(self.rejection, "coverage")
            for indexed, original in zip(
                sent.sources[:-1], self.context.sources, strict=True
            ):
                self.assertEqual(replace(indexed, content=original.content), original)
                self.assertEqual(
                    [line.split("\t", 1)[1] for line in indexed.content.splitlines()],
                    [line for line in original.content.splitlines() if line.strip()],
                )
            self.assertIn("Unrelated project history", sent.sources[0].content)
            wire = json.loads(sent.sources[-1].content)
            self.assertEqual(wire["scope"], "grants_and_uncertainties")
            rows = wire["sections"][0]["statements"]
            self.assertEqual([row["grant_id"] for row in rows], ["GRANT1", "GRANT2"])
            self.assertNotIn(CASE, sent.sources[-1].content)
            self.assertEqual(sent.messages, request.messages)
            extra = PermissionReview(
                decisions=[
                    dict(
                        grant_id="GRANT1",
                        status="narrower",
                        reason="Managers can view only team tasks.",
                        evidence=[
                            dict(
                                reference=str(source.artifact_id),
                                quote="Manager\tview team tasks",
                            )
                        ],
                        authority=ContextPermission(
                            role="Manager", action="view", scope="team tasks"
                        ),
                    ),
                    dict(
                        grant_id="GRANT2",
                        status="supported",
                        reason="The second row grants access to own tasks.",
                        evidence=[
                            dict(
                                reference=str(source.artifact_id),
                                quote="Employee\tview own tasks",
                            )
                        ],
                        authority=self.draft.sections[1].statements[2].permission,
                    ),
                ]
            )
            return _agent_result(extra, "access")

        provider.generate.side_effect = review
        with self.assertRaises(QualityReviewError) as rejected:
            await asyncio.wait_for(
                _audit_package(
                    provider,
                    request,
                    self.draft,
                    [],
                    None,
                    None,
                    has_cases=False,
                    permission_evidence=PermissionEvidence(
                        self.context, (self.answer,), ()
                    ),
                ),
                2,
            )
        self.assertEqual(provider.generate.await_count, 2)
        self.assertEqual(len(rejected.exception.usage), 2)
        self.assertEqual(
            {item.location for item in rejected.exception.review.findings},
            {TARGET, "/sections/1/statements/1/text"},
        )

    async def test_valid_quote_from_wrong_statement_requires_full_review(self):
        requests = await self.generate(
            passed(covered("FIX1", TARGET, CORRECTED), covered("EDIT1", RELATED, CASE)),
            passed(covered("LN-01", TARGET, CORRECTED)),
        )
        self.assertEqual(len(requests), 5)
        self.assertEqual(requests[-1].sources[:-1], self.context.sources)
        self.assertIn("Missing restart", requests[-1].messages[1].text)

    def test_unknown_or_omitted_evidence_selection_retains_both_documents(self):
        for ids in (None, [], [str(uuid4())]):
            self.rejection.findings[0].repair_source_ids = ids
            view = self.scope.repair_view(self.draft)
            after = apply_revision(self.draft, self.revision)
            self.assertIsNone(self.scope.after_patch(self.request, self.draft, after))
            self.assertEqual(
                self.scope.evidence(self.request, view).sources, self.request.sources
            )

    def test_related_prose_follows_reviewed_sources_without_business_ids(self):
        before = self.draft.model_copy(deep=True)
        before.sections[1].statements[0].text = "再起動後も設定を保持する"
        after = apply_revision(before, self.revision)
        patch_review = self.scope.after_patch(self.request, before, after)
        self.assertEqual(patch_review.candidate.sections[1], before.sections[1])
        self.assertFalse(patch_review.candidate.sections[2].statements)
        self.rejection.findings[0].repair_source_ids.append(str(self.other.artifact_id))
        self.assertIsNone(self.scope.after_patch(self.request, before, after))

    def test_append_only_repair_keeps_all_context_when_all_sections_are_linked(self):
        before = self.draft.model_copy(deep=True)
        before.sections[-1].statements[0].source_references.append(
            str(self.rules.artifact_id)
        )
        after = before.model_copy(deep=True)
        after.sections[0].statements.append(self.revision.edits[0].statement)
        review = self.scope.after_patch(self.request, before, after)
        self.assertEqual(review.request.sources, self.request.sources)
        self.assertEqual(review.candidate.sections, after.sections)
        self.rejection.findings[0].repair_source_ids = None
        no_selection = self.scope.after_patch(self.request, before, after)
        self.assertEqual(no_selection.request, self.request)
        self.assertEqual(no_selection.candidate.sections, after.sections)
        self.assertFalse(review.verified(passed(covered("FIX1", TARGET, RULE))))
        added = "/sections/0/statements/1/text"
        self.assertTrue(
            review.verified(
                passed(
                    covered("FIX1", added, CORRECTED),
                    covered("EDIT1", added, CORRECTED),
                )
            )
        )
        after.sections[0].statements[0].text += " and reset them on restart"
        self.assertIsNone(self.scope.after_patch(self.request, before, after))

    def test_global_blocking_and_conflicting_reviews_are_not_local(self):
        for field, value in (
            ("location", "ContextPackageOutput"),
            ("location", "/sections/9"),
            ("location", "$.sections[0].statements[9].text"),
            ("location", "$.sections[*].statements[0].text"),
            ("location", "$.sections[0].statements[0].text or /sections/2"),
            ("severity", "blocker"),
        ):
            review = self.rejection.model_copy(deep=True)
            setattr(review.findings[0], field, value)
            self.assertIsNone(RepairScope.local(self.draft, review))
        self.rejection.coverage[-1].status = "conflict"
        self.assertIsNone(RepairScope.local(self.draft, self.rejection))

    def test_scope_escape_and_unresolved_decisions_force_complete_review(self):
        for change in ("removed", "unrelated", "citation", "open_item", "lost_id"):
            with self.subTest(change=change):
                after = apply_revision(self.draft, self.revision)
                row = after.sections[0].statements[0]
                if change == "removed":
                    after.sections[0].statements.clear()
                if change == "unrelated":
                    after.sections[-1].statements[0].text = "Changed"
                if change == "citation":
                    row.source_references = [str(self.other.artifact_id)]
                if change == "open_item":
                    row.classification = "open_item"
                if change == "lost_id":
                    row.text = "Keep settings"
                self.assertIsNone(
                    self.scope.after_patch(self.request, self.draft, after)
                )

    def test_new_citation_and_unknown_document_alias_keep_source_available(self):
        for ref in (str(self.other.artifact_id), self.other.display_name):
            with self.subTest(ref=ref):
                view = self.scope.repair_view(self.draft).model_copy(deep=True)
                view.sections[0].statements[0].source_references.append(ref)
                self.assertEqual(
                    self.scope.evidence(self.request, view).sources,
                    self.request.sources,
                )

    def test_added_permission_forces_a_full_review(self):
        after = apply_revision(self.draft, self.revision)
        after.sections[0].statements.append(
            ContextPackageStatementOutput(
                text="Permission",
                classification="supported",
                permission=ContextPermission(
                    role="Manager", action="view", scope="tasks"
                ),
                source_references=[str(self.rules.artifact_id)],
            )
        )
        self.assertIsNone(self.scope.after_patch(self.request, self.draft, after))

    def test_missing_fix_and_wrong_fix_anchor_do_not_close_review(self):
        after = apply_revision(self.draft, self.revision)
        scoped = self.scope.after_patch(self.request, self.draft, after)
        self.assertIsNotNone(scoped)
        edit = covered("EDIT1", TARGET, CORRECTED)
        self.assertFalse(scoped.verified(passed(edit)))
        self.assertFalse(scoped.verified(passed(edit, covered("FIX1", RELATED, CASE))))

    def test_decision_link_expands_scope_and_shared_change_escalates(self):
        ref = str(self.answer.id)
        for label in (ref, f"[Conversation answer | {ref.upper()}]"):
            with self.subTest(label=label):
                before = self.draft.model_copy(deep=True)
                before.sections[-1].statements[0].source_references.append(label)
                after = apply_revision(before, self.revision)
                after.sections[0].statements[0].source_references.append(ref)
                self.assertIsNone(self.scope.after_patch(self.request, before, after))

    def test_prior_verified_obligation_is_included_in_edit_check(self):
        self.rejection.coverage.append(
            self.rejection.coverage[0].model_copy(
                update={
                    "candidate_location": TARGET,
                    "candidate_quote": RULE,
                    "evidence": "Retain user settings",
                }
            )
        )
        after = apply_revision(self.draft, self.revision)
        scoped = self.scope.after_patch(self.request, self.draft, after)
        self.assertEqual(scoped.checks["EDIT1"]["retain"], "Retain user settings")

    def test_absent_inventory_item_prevents_scoped_pass(self):
        source = AISource(
            uuid4(),
            "Other needs",
            "business_rules",
            "text/plain",
            "| Requirement ID | Requirement |\n| LN-77 | Retain all audit records |",
        )
        request = ContextPackageService._provider_request(
            SimpleNamespace(sources=(*self.context.sources, source)), (self.answer,)
        )
        self.draft.source_inventory = [
            SourceInventoryItem(
                source_reference=str(source.artifact_id),
                kind="need",
                identifier="LN-77",
                quote="| LN-77 | Retain all audit records |",
            )
        ]
        after = apply_revision(self.draft, self.revision)
        self.assertIsNone(self.scope.after_patch(request, self.draft, after))
