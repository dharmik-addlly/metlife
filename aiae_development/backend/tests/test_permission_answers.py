"""Validate permission verdicts offline with explicit, source-bound model replies."""

import json
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock
from uuid import uuid4

from core.v1.services.agents.runtime.quality_review import (
    InvalidReviewResponseError,
    QualityReviewError,
)
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPermission,
)
from core.v1.services.context.context_evidence import ContextEvidence, GroundingRecord
from core.v1.services.context.context_package_service import ContextPackageService
from core.v1.services.context.permission_evidence import (
    GrantRetry,
    PermissionEvidence,
    PermissionReview,
    review_permissions,
)
from core.v1.services.context.source_context_builder import SourceContext
from core.v1.services.context.source_inventory import PreparedSource
from model.database.v1 import Message
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from utils.v1.enum import MessageSenderType


class PermissionAnswerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.source = PreparedSource(
            uuid4(),
            "Rules",
            "business_rules",
            "text/plain",
            "Summary: no restrictions. Exact source quote: 'Managers inspect tasks.'",
            passages=("Managers inspect tasks.",),
        )
        sources = SourceContext(
            uuid4(),
            "test",
            (self.source.artifact_id,),
            (self.source,),
            (),
            (),
            None,
            (),
        )
        self.question = "どの役割がアーカイブ済みのタスクを復元できますか？"
        self.answer = Message(
            id=uuid4(), sequence_no=1, body="管理者のみ。承認後に限る。"
        )
        self.note = GroundingRecord(
            uuid4(), 2, "Preserve audit history.", MessageSenderType.USER
        )
        self.evidence = PermissionEvidence(
            sources,
            (self.answer,),
            (ContextEvidence._answer_record(self.answer, self.question), self.note),
        )
        self.grant = ContextPermission(
            role="管理者", action="復元", scope="アーカイブ済みのタスク、承認後に限る"
        )
        self.package = ContextPackageOutput(
            sections=[
                dict(
                    heading="Rights",
                    statements=[
                        dict(
                            text="Permission",
                            permission=self.grant,
                            classification="supported",
                            source_references=[str(self.answer.id)],
                        )
                    ],
                )
            ]
        )
        self.proof = dict(reference=str(self.answer.id), quote=self.answer.body)
        self.verdict = dict(
            grant_id="GRANT1",
            status="supported",
            authority=self.grant,
            evidence=[self.proof],
            reason="The answer limits restoration to administrators after approval.",
        )
        self.provider = AsyncMock()

    async def review(self, *decisions, **options):
        self.provider.generate.return_value = _agent_result(
            PermissionReview(decisions=list(decisions)), "access"
        )
        request = ContextPackageService._provider_request(
            self.evidence.sources, self.evidence.answers, self.evidence.records
        )
        return await review_permissions(
            self.provider, request, self.package, evidence=self.evidence, **options
        )

    async def test_only_one_bound_scope_change_can_supply_a_recheck_draft(self):
        decision = dict(
            self.verdict,
            status="narrower",
            authority=self.grant.model_copy(update={"scope": "Approved subset"}),
        )
        for case in (
            "role",
            "action",
            "rule_id",
            "other_finding",
            "other_package",
            "lost_citation",
            "valid",
        ):
            with self.subTest(case=case):
                retry = GrantRetry()
                proposal = decision.copy()
                if case in ("role", "action", "rule_id"):
                    proposal["authority"] = decision["authority"].model_copy(
                        update={case: "different"}
                    )
                if case == "lost_citation":
                    proposal["evidence"] = [
                        dict(reference=str(self.note.id), quote=self.note.body)
                    ]
                with self.assertRaises(QualityReviewError) as failure:
                    await self.review(proposal, full_coverage=True, retry=retry)
                review = failure.exception.review
                if case == "other_finding":
                    review.findings.append(review.findings[0].model_copy())
                package = (
                    self.package.model_copy(deep=True)
                    if case == "other_package"
                    else self.package
                )
                draft = retry.restricted_draft(package, review)
                if case == "valid":
                    self.assertEqual(
                        draft.sections[0].statements[0].permission,
                        decision["authority"],
                    )
                    self.assertIsNone(retry.restricted_draft(package, review))
                else:
                    self.assertIsNone(draft)
                self.assertEqual(
                    self.package.sections[0].statements[0].permission, self.grant
                )

    async def test_long_reviewer_correction_is_a_finding_never_a_grant(self):
        from pydantic import ValidationError

        from core.v1.services.agents.runtime.structured_response import parse_response

        authority = dict(
            role="Reader",
            action=(
                "Read masked details and history in the lists and "
                "the directory with all workspace restrictions"
            ),
            scope="Restricted to assigned records. " * 10 + "No changes allowed.",
        )
        with self.assertRaises(ValidationError):
            ContextPermission.model_validate(authority)
        row = dict(self.verdict, status="narrower", authority=authority)
        parsed = parse_response(json.dumps(dict(decisions=[row])), PermissionReview)
        with self.assertRaises(QualityReviewError) as rejected:
            await self.review(parsed.decisions[0])
        self.provider.generate.assert_awaited_once()
        [issue] = rejected.exception.review.findings
        self.assertEqual(
            json.loads(issue.correction)["authority"]["scope"], authority["scope"]
        )
        self.assertEqual(issue.severity, "material")
        self.assertEqual(self.package.sections[0].statements[0].permission, self.grant)
        with self.assertRaises(InvalidReviewResponseError):
            await self.review(dict(row, status="supported"))
        with self.assertRaises(ValidationError):
            PermissionReview(
                decisions=[dict(row, authority=dict(authority, scope="x" * 2049))]
            )

    async def test_malformed_grant_retries_only_unverified_ids(self):
        from core.v1.services.agents.runtime.structured_response import (
            StructuredResponseError,
            parse_response,
        )

        rows = self.package.sections[0].statements
        rows.append(rows[0].model_copy(deep=True))
        valid = dict(self.verdict, authority=None, evidence=["S1"])
        second = dict(valid, grant_id="GRANT2")
        malformed = dict(second, status="unknown")
        with self.assertRaises(StructuredResponseError) as rejected:
            parse_response(
                json.dumps(dict(decisions=[valid, malformed])), PermissionReview
            )
        self.provider.generate.side_effect = [
            rejected.exception,
            _agent_result(PermissionReview(decisions=[second]), "repaired"),
        ]
        result = await self.review(valid, second, full_coverage=True)
        self.assertEqual(len(result.output.coverage), 2)
        sent = self.provider.generate.await_args.args[0]
        self.assertIn("GRANT2", sent.messages[-1].text)
        self.assertNotIn("GRANT1", sent.messages[-1].text)
        self.assertNotIn("GRANT1", sent.sources[-1].content)

    async def test_roles_and_condition_stay_with_their_original_question(self):
        result = await self.review(self.verdict)
        sent = self.provider.generate.await_args.args[0]
        self.assertIs(sent.response_schema, PermissionReview)
        self.assertIn(self.question, sent.messages[0].text)
        self.assertIn(self.answer.body, sent.messages[0].text)
        self.assertIn(self.note.body, sent.messages[1].text)
        self.assertEqual(
            sent.sources[:-1],
            (replace(self.source, content="P1\tManagers inspect tasks."),),
        )
        self.assertIn(self.grant.scope, sent.sources[-1].content)
        (check,) = result.output.coverage
        self.assertEqual(check.candidate_location, "/sections/0/statements/0/text")
        self.assertEqual(check.candidate_quote, self.grant.as_text())
        self.assertIn(self.answer.body, check.evidence)
        self.assertEqual(check.status, "covered")

    async def test_document_ids_bind_original_punctuation_without_echoing_authority(
        self,
    ):
        from core.v1.integrations.gemini.schema_compatibility import compact_schema

        schema = compact_schema(PermissionReview)
        properties = schema["$defs"]["PermissionDecision"]["properties"]
        self.assertEqual(properties["evidence"]["items"], {"type": "string"})
        source_text = "Readers may inspect files. No edit, approval or export."
        source = replace(self.source, content=source_text, passages=(source_text,))
        self.evidence = replace(
            self.evidence, sources=replace(self.evidence.sources, sources=(source,))
        )
        row = self.package.sections[0].statements[0]
        row.source_references = [str(source.artifact_id)]
        row.permission = ContextPermission(
            role="Readers",
            action="inspect",
            scope="files, no edit, approval, or export",
        )
        row.text = row.permission.as_text()
        selected = dict(
            grant_id="GRANT1",
            status="supported",
            evidence=["P1"],
            reason="Only inspection is permitted.",
        )
        storage = MemoryArtifactStorage()
        result = await self.review(selected, storage=storage)
        (check,) = result.output.coverage
        self.assertEqual(check.candidate_quote, row.text)
        self.assertIn(source_text, check.evidence)
        self.assertIn(str(source.artifact_id), check.evidence)
        cached = await self.review(selected, storage=storage, cached_only=True)
        self.assertEqual(result.output, cached.output)
        self.provider.generate.assert_awaited_once()
        (encoded,) = storage.values.values()
        (decision,) = json.loads(encoded)["decisions"]
        self.assertEqual(decision["authority"], row.permission.model_dump())
        self.assertEqual(decision["evidence"][0]["quote"], source_text)

    async def test_id_selection_rejects_unbound_or_misrepresented_proof(self):
        for change in (
            dict(evidence=["P1"]),  # document, while the grant cites an answer
            dict(evidence=["P999"]),
            dict(evidence=["S1", "S1"]),
            dict(evidence=["S1", "P1"]),
            dict(
                evidence=["S1"], authority=self.grant.model_copy(update={"role": "X"})
            ),
            dict(evidence=["S1"], status="narrower"),
        ):
            with (
                self.subTest(change=change),
                self.assertRaises(InvalidReviewResponseError),
            ):
                await self.review(dict(self.verdict, **{"authority": None, **change}))
        self.answer.answer_not_sure = True
        with self.assertRaises(InvalidReviewResponseError):
            await self.review(dict(self.verdict, authority=None, evidence=["S1"]))

    async def test_passage_id_repair_preserves_valid_grants_and_original_answer(self):
        rows = self.package.sections[0].statements
        rows.append(rows[0].model_copy(deep=True))
        valid = dict(self.verdict, authority=None, evidence=["S1"])
        second = dict(valid, grant_id="GRANT2")
        first_reply = PermissionReview(
            decisions=[valid, dict(second, evidence=["P999"])]
        )
        self.provider.generate.side_effect = [
            _agent_result(first_reply, "first"),
            _agent_result(PermissionReview(decisions=[second]), "repaired"),
        ]
        result = await self.review(valid)
        self.assertEqual(len(result.output.coverage), 2)
        for check in result.output.coverage:
            self.assertIn(self.answer.body, check.evidence)
            self.assertNotIn(self.question, check.evidence)
        retry = self.provider.generate.await_args.args[0]
        self.assertIn("passage_ids", retry.messages[-1].text)
        self.assertIn("GRANT2", retry.messages[-1].text)
        self.assertNotIn("GRANT1", retry.messages[-1].text)

    async def test_role_word_order_and_date_conditions_are_reviewed_as_supplied(self):
        question = "Who may override a due date earlier than the creation date?"
        exact = ContextPermission(
            role="Manager",
            action="override",
            scope="a due date earlier than the creation date after confirmation",
        )
        row = self.package.sections[0].statements[0]
        row.permission, row.text = exact, exact.as_text()
        for reply in (
            "Managers only, after confirmation.",
            "Only Managers, after confirmation.",
        ):
            with self.subTest(reply=reply):
                self.answer.body = reply
                record = ContextEvidence._answer_record(self.answer, question)
                self.evidence = replace(self.evidence, records=(record,))
                decision = dict(
                    self.verdict,
                    authority=exact,
                    evidence=[dict(self.proof, quote=reply)],
                    reason="Managers can override the earlier date after confirmation.",
                )
                await self.review(decision)
                request = self.provider.generate.await_args.args[0]
                self.assertIn(question, request.messages[0].text)
                self.assertIn(reply, request.messages[0].text)
                self.assertIn(exact.scope, request.sources[-1].content)
                broader = exact.model_copy(update={"scope": "any due date"})
                with self.assertRaises(InvalidReviewResponseError):
                    await self.review(dict(decision, authority=broader))

    async def test_approval_requires_matching_role_action_scope_and_answer(self):
        wrong = [
            dict(authority=self.grant.model_copy(update=change))
            for change in (
                dict(role="Observer"),
                dict(action="delete"),
                dict(scope="アーカイブ済みのタスク"),
            )
        ]
        wrong.extend(
            [
                dict(authority=None),
                dict(question="Reopen this?"),
                dict(evidence=[]),
                dict(evidence=[dict(self.proof, quote=self.question)]),
                dict(evidence=[dict(self.proof, quote=self.note.body)]),
                dict(evidence=[dict(self.proof, reference=str(uuid4()))]),
                dict(
                    evidence=[dict(reference=str(self.note.id), quote=self.note.body)]
                ),
            ]
        )
        for change in wrong:
            with (
                self.subTest(change=change),
                self.assertRaises(InvalidReviewResponseError),
            ):
                await self.review(dict(self.verdict, **change))

    async def test_explicit_uncertainty_cannot_establish_a_positive_grant(self):
        self.answer.answer_not_sure = True
        with self.assertRaises(InvalidReviewResponseError):
            await self.review(self.verdict)

    async def test_summary_prose_cannot_substitute_for_a_verified_original_quote(self):
        row = self.package.sections[0].statements[0]
        row.source_references = [str(self.source.artifact_id)]
        row.permission = ContextPermission(
            role="Managers", action="inspect", scope="tasks"
        )
        row.text = row.permission.as_text()

        def verdict(quote):
            return dict(
                self.verdict,
                authority=row.permission,
                evidence=[dict(reference=str(self.source.artifact_id), quote=quote)],
            )

        with self.assertRaises(InvalidReviewResponseError):
            await self.review(verdict("no restrictions"))
        result = await self.review(verdict(self.source.passages[0]))
        self.assertEqual(result.output.coverage[0].status, "covered")

    async def test_unknown_duplicate_and_omitted_grant_ids_never_pass(self):
        rows = self.package.sections[0].statements
        rows.append(rows[0].model_copy(deep=True))
        for decisions in (
            [self.verdict],
            [self.verdict, self.verdict],
            [self.verdict, dict(self.verdict, grant_id="GRANT3")],
        ):
            with (
                self.subTest(decisions=decisions),
                self.assertRaises(InvalidReviewResponseError),
            ):
                await self.review(*decisions)

    async def test_negative_and_invented_authority_need_repair_without_questions(self):
        self.evidence = replace(self.evidence, clarify=True)
        for text, status in (
            ("Managers can't delete tasks.", "denied"),
            ("Managers cannot delete tasks.", "denied"),
            ("Managers can read tasks and auditors may delete tasks.", "unsupported"),
            ("担当者は変更履歴を記録する必要があります。", "unsupported"),
        ):
            with self.subTest(text=text):
                record = replace(self.note, body=text)
                self.evidence = replace(self.evidence, records=(record,))
                grant = ContextPermission(
                    role="Managers", action="delete", scope="tasks"
                )
                row = self.package.sections[0].statements[0]
                row.permission, row.text = grant, grant.as_text()
                row.source_references = [str(record.id)]
                with self.assertRaises(QualityReviewError) as caught:
                    await self.review(
                        dict(
                            grant_id="GRANT1",
                            status=status,
                            evidence=[dict(reference=str(record.id), quote=text)],
                            reason="The policy lacks this grant.",
                        )
                    )
                (finding,) = caught.exception.review.findings
                self.assertIn(text, finding.evidence)
                self.assertIn(status, finding.correction)
                self.assertNotIn("question", finding.correction)

    async def test_resume_revalidates_exact_evidence_and_charges_once(self):
        storage = MemoryArtifactStorage()
        with self.assertRaises(InvalidReviewResponseError):
            await self.review(self.verdict, storage=storage, cached_only=True)
        self.provider.generate.assert_not_awaited()
        await self.review(self.verdict, storage=storage)
        result = await self.review(self.verdict, storage=storage, cached_only=True)
        self.assertEqual(result.input_token_count, 0)
        self.assertEqual(result.output_token_count, 0)
        (key,) = storage.values
        storage.values[key] = storage.values[key].replace(
            self.answer.body.encode(), b"tampered"
        )
        with self.assertRaises(InvalidReviewResponseError):
            await self.review(self.verdict, storage=storage, cached_only=True)
        self.provider.generate.assert_awaited_once()
        await self.review(self.verdict, storage=storage)
        self.assertEqual(self.provider.generate.await_count, 2)

    async def test_repair_only_the_rejected_verdict_and_cache_the_complete_set(self):
        rows = self.package.sections[0].statements
        rows.append(rows[0].model_copy(deep=True))
        aliased = dict(self.verdict, evidence=[dict(self.proof, reference="S1")])
        bad = dict(
            aliased, grant_id="GRANT2", evidence=[dict(self.proof, reference="S99")]
        )
        repaired = dict(aliased, grant_id="GRANT2")
        self.provider.generate.side_effect = [
            _agent_result(PermissionReview(decisions=[aliased, bad]), "invalid"),
            _agent_result(PermissionReview(decisions=[repaired]), "fixed"),
        ]
        storage = MemoryArtifactStorage()
        result = await self.review(self.verdict, storage=storage)
        initial, retry = [c.args[0] for c in self.provider.generate.await_args_list]
        self.assertEqual(retry.sources, initial.sources)
        self.assertIn("GRANT2", retry.messages[-1].text)
        self.assertNotIn("GRANT1", retry.messages[-1].text)
        self.assertEqual(result.input_token_count, 24)
        self.assertEqual(len(result.output.coverage), 2)
        for check in result.output.coverage:
            self.assertIn(str(self.answer.id), check.evidence)
        cached = await self.review(self.verdict, storage=storage, cached_only=True)
        self.assertEqual(cached.output, result.output)
        self.assertEqual(cached.input_token_count, 0)
        self.assertEqual(self.provider.generate.await_count, 2)

    async def test_repair_cannot_overwrite_a_retained_verdict(self):
        rows = self.package.sections[0].statements
        rows.append(rows[0].model_copy(deep=True))
        bad = dict(self.verdict, grant_id="GRANT2", evidence=[])
        self.provider.generate.side_effect = [
            _agent_result(PermissionReview(decisions=[self.verdict, bad]), "bad"),
            _agent_result(PermissionReview(decisions=[self.verdict]), "duplicate"),
        ]
        with self.assertRaises(InvalidReviewResponseError):
            await self.review(self.verdict)
        self.assertEqual(self.provider.generate.await_count, 2)

    async def test_incorrect_quote_is_retried_once_without_rewriting_the_grant(self):
        bad = dict(self.verdict, evidence=[dict(self.proof, quote=self.question)])
        invalid = _agent_result(PermissionReview(decisions=[bad]), "invalid")
        valid = _agent_result(PermissionReview(decisions=[self.verdict]), "valid")
        self.provider.generate.side_effect = [invalid, valid]
        result = await self.review(self.verdict)
        self.assertEqual(result.input_token_count, 24)
        initial, retry = [c.args[0] for c in self.provider.generate.await_args_list]
        self.assertTrue(retry.recovery)
        self.assertIn("source_quote", retry.messages[-1].text)
        self.assertEqual(retry.system_instruction, initial.system_instruction)
        self.assertEqual(retry.sources, initial.sources)
        self.assertEqual(retry.messages[:-1], initial.messages)
        self.provider.generate.reset_mock()
        self.provider.generate.side_effect = [invalid, invalid]
        with self.assertRaises(InvalidReviewResponseError):
            await self.review(self.verdict)
        self.assertEqual(self.provider.generate.await_count, 2)

    async def test_failed_cache_write_does_not_discard_a_verified_review(self):
        storage = MemoryArtifactStorage()
        storage.save = AsyncMock(side_effect=OSError("cache unavailable"))
        result = await self.review(self.verdict, storage=storage)
        self.assertEqual(result.output.coverage[0].status, "covered")
        self.provider.generate.assert_awaited_once()
