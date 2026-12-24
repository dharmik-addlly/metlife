"""Exercise the Context generation, patch, citation and review path offline."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.quality_review import ArtifactQualityReview
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
)
from core.v1.services.context.context_package_service import ContextPackageService
from core.v1.services.context.package_review import RepairScope
from core.v1.services.context.package_revision import (
    PackageRevision,
    StatementEdit,
    apply_revision,
)
from tests.agent_stream_results import _agent_result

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
        self.assertEqual(draft.sources, self.context.sources)
        self.assertEqual(original.sources[:-1], self.context.sources)
        self.assertEqual(repair.sources, (self.rules,))
        self.assertNotIn("Unrelated instructions.", repair.messages[-1].text)
        self.assertEqual(focused.sources[:-1], (self.rules,))
        self.assertIn(CASE, focused.sources[-1].content)
        self.assertNotIn("Unrelated instructions.", focused.sources[-1].content)
        self.assertIn(self.answer.body, focused.messages[0].text)
        self.assertEqual(focused.thinking_level, gemini_config.GEMINI_THINKING_LEVEL)
        self.assertIn("FIX1", focused.system_instruction)
        self.assertIn("EDIT1", focused.system_instruction)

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
            self.assertEqual(
                self.scope.evidence(self.request, view).sources, self.request.sources
            )

    def test_global_blocking_and_conflicting_reviews_are_not_local(self):
        for field, value in (
            ("location", "ContextPackageOutput"),
            ("location", "/sections/9"),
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

    def test_missing_fix_and_wrong_fix_anchor_do_not_close_review(self):
        after = apply_revision(self.draft, self.revision)
        scoped = self.scope.after_patch(self.request, self.draft, after)
        self.assertIsNotNone(scoped)
        edit = covered("EDIT1", TARGET, CORRECTED)
        self.assertFalse(scoped.verified(passed(edit)))
        self.assertFalse(scoped.verified(passed(edit, covered("FIX1", RELATED, CASE))))

    def test_decision_link_expands_scope_and_shared_change_escalates(self):
        ref = str(self.answer.id)
        self.draft.sections[-1].statements[0].source_references.append(ref)
        after = apply_revision(self.draft, self.revision)
        after.sections[0].statements[0].source_references.append(ref)
        self.assertIsNone(self.scope.after_patch(self.request, self.draft, after))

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
        after = apply_revision(self.draft, self.revision)
        self.assertIsNone(self.scope.after_patch(request, self.draft, after))
