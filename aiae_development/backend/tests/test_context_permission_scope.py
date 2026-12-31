"""Unverified permissions pause Context once and never become implicit grants."""

import json
from dataclasses import replace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from sqlalchemy import select

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    InvalidReviewResponseError,
    QualityReviewError,
)
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
    ContextPermission,
    SourceInventoryItem,
)
from core.v1.services.context.context_evidence import ContextEvidence, GroundingRecord
from core.v1.services.context.context_package_service import (
    ContextPackageService,
    ContextStatementError,
    PermissionClarificationRequired,
    _audit_package,
)
from core.v1.services.context.package_review import PatchReview
from core.v1.services.context.package_revision import (
    PackageRevision,
    StatementEdit,
    saved_package,
)
from core.v1.services.context.permission_evidence import (
    PermissionEvidence,
    PermissionReview,
    review_permissions,
)
from core.v1.services.context.source_context_builder import SourceContext
from model.database.v1 import Approval, Execution, Message
from tests.agent_lifecycle_fixture import AgentLifecycleCase
from tests.agent_stream_fakes import MemoryArtifactStorage, parse_sse
from tests.agent_stream_results import _agent_result, _package_result
from utils.v1.enum import MessageKind, MessageSenderType, QuestionAnswerMode


def _grant(scope, reference="CONTEXT_EVIDENCE"):
    return ContextPackageStatementOutput(
        text="Permission",
        classification="supported",
        source_references=[str(reference)],
        permission=ContextPermission(role="Employee", action="update", scope=scope),
    )


POLICY = "Employees may update tasks. The permitted teams are undecided."
QUESTION = "Which teams' tasks may employees update?"
REASON = "The task update policy leaves the team boundary open."


def _gap(reference):
    return dict(
        grant_id="GRANT1",
        status="unresolved",
        question=QUESTION,
        reason=REASON,
        evidence=[dict(reference=str(reference), quote=POLICY)],
    )


def _open_item(reference="CONTEXT_EVIDENCE"):
    return ContextPackageStatementOutput(
        text=QUESTION, classification="open_item", source_references=[str(reference)]
    )


class PermissionScopeRenderTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.source = AISource(
            uuid4(), "Roles", "source_document", "text/plain", POLICY
        )
        self.sources = SourceContext(
            uuid4(),
            "test",
            (self.source.artifact_id,),
            (self.source,),
            (),
            (),
            None,
            (),
        )
        self.row = _grant("all tasks", self.source.artifact_id)
        self.package = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(heading="Rules", statements=[self.row])
            ]
        )
        self.provider = AsyncMock()
        self.gap = _gap(self.source.artifact_id)
        coverage = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Policy",
                    candidate_location="Rules",
                    status="covered",
                    explanation="The policy is present.",
                )
            ],
            findings=[],
            decision_checks=[],
        )
        self.coverage = self.enterContext(
            patch(
                "core.v1.services.context.context_package_service.review_artifact",
                return_value=_agent_result(coverage, "coverage"),
            )
        )

    async def generate(self, mode, *decisions, repair=None, storage=None):
        review = _agent_result(PermissionReview(decisions=list(decisions)), "access")
        self.provider.generate.side_effect = [
            _agent_result(self.package, "draft"),
            review,
            _agent_result(repair, "repair") if repair else review,
        ]
        return await ContextPackageService._generate_markdown(
            self.provider,
            self.sources,
            self.sources,
            (),
            permission_scope=mode,
            storage=storage,
        )

    async def test_permission_follow_up_rejects_stale_or_missing_working_drafts(self):
        storage = MemoryArtifactStorage()
        old = Message(
            id=uuid4(), sequence_no=2, body="Team scope.", answer_not_sure=False
        )
        previous = ContextEvidence._answer_record(old, "What is in scope?")
        batch, question = uuid4(), uuid4()
        answer = Message(
            id=uuid4(),
            sequence_no=4,
            body="Assigned teams only.",
            answer_not_sure=False,
            reply_to_message_id=question,
            question_batch_id=batch,
        )
        history = (
            previous,
            GroundingRecord(question, 3, QUESTION, MessageSenderType.AGENT),
            ContextEvidence._answer_record(answer, QUESTION),
        )
        self.provider.generate.side_effect = [
            _agent_result(self.package, "draft"),
            _agent_result(PermissionReview(decisions=[self.gap]), "access"),
        ]
        with self.assertRaises(PermissionClarificationRequired):
            await ContextPackageService._generate_markdown(
                self.provider,
                self.sources,
                self.sources,
                (old,),
                grounding=(previous,),
                checkpoint_scope="project",
                storage=storage,
                permission_scope="clarify",
            )
        self.provider.generate.reset_mock()
        key = next(k for k in storage.values if k.startswith("context-review/"))
        original = storage.values[key]
        for kind in ("earlier answer", "source", "missing", "invalid"):
            with self.subTest(kind=kind):
                records, sources = history, self.sources
                storage.values[key] = original
                if kind == "earlier answer":
                    records = (
                        replace(previous, body="A different policy."),
                        *history[1:],
                    )
                elif kind == "source":
                    sources = replace(self.sources, state_hash="new source version")
                elif kind == "missing":
                    del storage.values[key]
                else:
                    storage.values[key] = b"{}"
                result = await ContextPackageService._resume_permission(
                    self.provider,
                    storage,
                    "project",
                    batch,
                    sources,
                    sources,
                    (old, answer),
                    records,
                    ContextPackageService._provider_request(
                        sources, (old, answer), records
                    ),
                    lambda result: self.fail("The draft was stale."),
                    None,
                )
                self.assertEqual(result, (None, None))
        self.provider.generate.assert_not_awaited()

    async def test_reviewed_owner_question_is_bound_and_repeatable_on_resume(self):
        storage = MemoryArtifactStorage()
        for _ in range(2):
            with self.assertRaises(PermissionClarificationRequired) as gap:
                await self.generate("clarify", self.gap, storage=storage)
            (question,) = gap.exception.questions
            self.assertEqual(question.question, QUESTION)
            self.assertEqual(question.reason, REASON)
            self.assertTrue(question.required)
            self.assertEqual(
                question.source_references, [f"[Roles | {self.source.artifact_id}]"]
            )
        calls = [
            call.args[0].response_schema
            for call in self.provider.generate.await_args_list
        ]
        self.assertEqual(calls.count(PermissionReview), 1)

    async def test_single_declaration_reuses_a_bound_full_coverage_verdict(self):
        from config.v1.metiq_config import gemini_config
        from core.v1.services.agents.runtime.quality_review_models import CoverageCheck

        source = replace(self.source, content=self.row.text)
        self.sources = replace(self.sources, sources=(source,))
        request = ContextPackageService._provider_request(self.sources, ())
        self.coverage.return_value.output.coverage = [
            CoverageCheck(
                evidence="DIRECT-GRANT-1: bound to the sole declaration",
                candidate_location="$.sections[0].statements[0].text",
                candidate_quote=self.row.text,
                status="covered",
                explanation="Verified sole declared authority.",
            )
        ]
        with patch.object(gemini_config, "GEMINI_CONSOLIDATE_PROVEN_REVIEWS", True):
            await _audit_package(
                self.provider,
                request,
                self.package,
                [],
                None,
                None,
                has_cases=False,
                permission_evidence=PermissionEvidence(self.sources, (), ()),
            )
        self.provider.generate.assert_not_awaited()
        self.assertEqual(self.coverage.await_count, 1)
        self.assertIn(
            "DIRECT-GRANT-1", self.coverage.call_args.kwargs["required_coverage_ids"]
        )
        self.assertIn(
            "including misleading headings",
            self.coverage.call_args.kwargs["review_instruction"],
        )

    async def test_grant_with_additional_scope_or_inventory_retains_both_audits(self):
        from config.v1.metiq_config import gemini_config
        from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
        from core.v1.services.agents.runtime.quality_review_models import CoverageCheck

        source_ref = str(self.source.artifact_id)
        full = load_agent_prompt(AgentPromptName.CONTEXT_PACKAGE_REVIEW)
        cases = (
            ("extra prose", "candidate", "Import jobs finish in one step."),
            ("invented denial", "candidate", "Employees cannot update any tasks."),
            ("invented exclusion", "candidate", "Archived tasks are excluded."),
            ("source exception", "source", "Except archived tasks."),
            ("source prohibition", "source", "Changing sealed tasks is prohibited."),
            ("source and candidate exception", "both", "Archived tasks are excluded."),
            ("extra section", "section", ""),
            ("verified source inventory", "inventory", ""),
        )
        for name, shape, extra in cases:
            with self.subTest(name):
                package = self.package.model_copy(deep=True)
                section = package.sections[0]
                if shape in ("candidate", "both"):
                    section.statements.append(
                        ContextPackageStatementOutput(
                            text=extra,
                            classification="supported",
                            source_references=[source_ref],
                        )
                    )
                if shape == "section":
                    package.sections.append(
                        ContextPackageSectionOutput(heading="Exclusions")
                    )
                if shape == "inventory":
                    section.statements[0] = ContextPackageStatementOutput(
                        text="Permission",
                        classification="supported",
                        source_references=[source_ref],
                        permission=ContextPermission(
                            role="Employee",
                            action="update",
                            scope="all tasks",
                            rule_id="POL-1",
                        ),
                    )
                    package.source_inventory.append(
                        SourceInventoryItem(
                            source_reference=source_ref,
                            kind="need",
                            identifier="POL-1",
                            quote=section.statements[0].text,
                        )
                    )
                declaration = section.statements[0].text
                text = (
                    declaration + " " + extra
                    if shape in ("source", "both")
                    else declaration
                )
                sources = replace(
                    self.sources, sources=(replace(self.source, content=text),)
                )
                # A covered first grant alone cannot retire the separate audit.
                self.coverage.return_value.output.coverage = [
                    CoverageCheck(
                        evidence="DIRECT-GRANT-1",
                        candidate_location="/sections/0/statements/0/text",
                        candidate_quote=declaration,
                        status="covered",
                        explanation="Grant matches.",
                    )
                ]
                self.coverage.reset_mock()
                with (
                    patch.object(
                        gemini_config, "GEMINI_CONSOLIDATE_PROVEN_REVIEWS", True
                    ),
                    patch(
                        "core.v1.services.context.context_package_service.review_permissions",
                        side_effect=InvalidReviewResponseError(),
                    ) as access,
                    self.assertRaises(InvalidReviewResponseError),
                ):
                    await _audit_package(
                        self.provider,
                        ContextPackageService._provider_request(sources, ()),
                        package,
                        [],
                        None,
                        None,
                        has_cases=False,
                        permission_evidence=PermissionEvidence(sources, (), ()),
                    )
                self.coverage.assert_awaited_once()
                access.assert_awaited_once()
                self.assertIn(
                    full, self.coverage.call_args.kwargs["review_instruction"]
                )
                self.assertNotIn(
                    "DIRECT-GRANT-1",
                    self.coverage.call_args.kwargs["required_coverage_ids"] or (),
                )

    async def test_missing_direct_grant_proof_runs_independent_permission_review(self):
        from config.v1.metiq_config import gemini_config

        source = replace(self.source, content=self.row.text)
        sources = replace(self.sources, sources=(source,))
        evidence = PermissionEvidence(sources, (), ())
        with (
            patch.object(gemini_config, "GEMINI_CONSOLIDATE_PROVEN_REVIEWS", True),
            patch(
                "core.v1.services.context.context_package_service.review_permissions",
                side_effect=InvalidReviewResponseError(),
            ) as access,
            self.assertRaises(InvalidReviewResponseError),
        ):
            await _audit_package(
                self.provider,
                ContextPackageService._provider_request(sources, ()),
                self.package,
                [],
                None,
                None,
                has_cases=False,
                permission_evidence=evidence,
            )
        self.coverage.assert_awaited_once()
        access.assert_awaited_once()
        self.assertIs(access.call_args.kwargs["evidence"], evidence)

    async def test_full_coverage_rechecks_prose_and_rebinds_cached_grant_to_new_path(
        self,
    ):
        policy = replace(self.source, content="Employees may update all tasks.")
        self.sources = replace(self.sources, sources=(policy,))
        request = ContextPackageService._provider_request(self.sources, ())
        storage = MemoryArtifactStorage()
        evidence = PermissionEvidence(self.sources, (), ())
        self.provider.generate.return_value = _agent_result(
            PermissionReview(
                decisions=[
                    dict(
                        grant_id="GRANT1",
                        status="supported",
                        reason="Access matches the policy.",
                        evidence=["P1"],
                    )
                ]
            ),
            "access",
        )

        async def audit(patch=None):
            return await _audit_package(
                self.provider,
                request,
                self.package,
                [],
                patch,
                storage,
                has_cases=False,
                permission_evidence=evidence,
            )

        await audit()
        rows = self.package.sections[0].statements
        rows.insert(
            0,
            ContextPackageStatementOutput(
                text="Imports finish in one step.",
                classification="supported",
                source_references=[str(self.source.artifact_id)],
            ),
        )
        reviewed = await audit()
        self.assertEqual(
            reviewed.output.coverage[-1].candidate_location,
            "/sections/0/statements/1/text",
        )
        self.assertEqual(self.coverage.await_count, 2)
        self.provider.generate.assert_awaited_once()

        # New prose cannot bypass a finding just because the grant was verified.
        rows[0].text = "Employees must never update tasks."
        self.coverage.side_effect = QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="Policy",
                        candidate_location="Rules",
                        status="conflict",
                        explanation="The prohibition contradicts the existing grant.",
                    )
                ],
                findings=[],
                decision_checks=[],
            )
        )
        with self.assertRaises(QualityReviewError):
            await audit()
        self.assertIn(rows[0].text, self.coverage.await_args.args[2].model_dump_json())
        self.provider.generate.assert_awaited_once()

        # A partial or standalone reviewer has no independent whole-prose proof.
        partial = self.package.model_copy(deep=True)
        partial.sections[0].statements.pop()
        with self.assertRaises(QualityReviewError):
            await audit(PatchReview(request, partial, {}, []))
        self.assertEqual(self.provider.generate.await_count, 2)
        sent = self.provider.generate.await_args.args[0]
        self.assertIn(rows[0].text, sent.sources[-1].content)
        self.assertEqual(json.loads(sent.sources[-1].content)["scope"], "whole_package")
        await review_permissions(
            self.provider, request, self.package, storage=storage, evidence=evidence
        )
        self.assertEqual(self.provider.generate.await_count, 2)

    async def test_authority_and_unresolved_inputs_always_invalidate_the_grant_cache(
        self,
    ):
        storage = MemoryArtifactStorage()
        rows = self.package.sections[0].statements
        self.provider.generate.return_value = _agent_result(
            PermissionReview(decisions=[self.gap]), "access"
        )

        async def audit():
            with self.assertRaises(PermissionClarificationRequired):
                await review_permissions(
                    self.provider,
                    ContextPackageService._provider_request(self.sources, ()),
                    self.package,
                    storage=storage,
                    evidence=PermissionEvidence(self.sources, (), (), clarify=True),
                    full_coverage=True,
                )

        await audit()
        rows.append(_open_item(self.source.artifact_id))
        await audit()
        rows[1].classification = "assumption"
        await audit()
        rows[0] = _grant("assigned tasks", self.source.artifact_id)
        await audit()
        revised = replace(self.source, content=POLICY + " Team boundaries may change.")
        self.sources = replace(self.sources, sources=(revised,))
        await audit()
        self.assertEqual(self.provider.generate.await_count, 5)
        sent = self.provider.generate.await_args.args[0]
        self.assertIn(QUESTION, sent.sources[-1].content)
        self.assertIn("assumption", sent.sources[-1].content)

    async def test_ambiguity_without_a_bound_quote_never_reaches_an_owner(self):
        for changes in (
            dict(question=None),
            dict(evidence=[]),
            dict(
                evidence=[
                    dict(reference=str(self.source.artifact_id), quote="Invented")
                ]
            ),
            dict(evidence=[dict(reference=str(uuid4()), quote=POLICY)]),
            dict(status="unsupported"),
        ):
            with (
                self.subTest(changes=changes),
                self.assertRaises(InvalidReviewResponseError),
            ):
                await self.generate("clarify", dict(self.gap, **changes))

    async def test_visibility_conflict_questions_come_from_both_sources(self):
        view = AISource(
            uuid4(),
            "Visibility",
            "source_document",
            "text/plain",
            "Employees can inspect assigned tasks.",
        )
        edit = AISource(
            uuid4(),
            "Changes",
            "source_document",
            "text/plain",
            "Employees can update all tasks.",
        )
        self.sources = SourceContext(
            uuid4(),
            "test",
            (view.artifact_id, edit.artifact_id),
            (view, edit),
            (),
            (),
            None,
            (),
        )
        inspect = ContextPermission(
            role="Employee", action="inspect", scope="assigned tasks"
        )
        self.package.sections[0].statements = [
            ContextPackageStatementOutput(
                text="Permission",
                permission=inspect,
                classification="supported",
                source_references=[str(view.artifact_id)],
            ),
            _grant("all tasks", edit.artifact_id),
        ]
        proof = [
            dict(reference=str(s.artifact_id), quote=s.content) for s in (view, edit)
        ]
        query = "How can employees update tasks they cannot inspect?"
        with self.assertRaises(PermissionClarificationRequired) as raised:
            await self.generate(
                "clarify",
                dict(
                    grant_id="GRANT1",
                    status="supported",
                    authority=inspect,
                    reason="Assigned tasks are visible.",
                    evidence=proof[:1],
                ),
                dict(
                    grant_id="GRANT2",
                    status="unresolved",
                    reason="Change rights exceed visible tasks.",
                    question=query,
                    evidence=proof,
                ),
            )
        (question,) = raised.exception.questions
        self.assertEqual(question.question, query)
        self.assertEqual(
            question.source_references,
            [f"[{s.display_name} | {s.artifact_id}]" for s in (view, edit)],
        )
        self.assertEqual(len(self.package.sections[0].statements), 2)

    async def test_defer_and_refresh_repair_the_gap_without_granting_access(self):
        for mode in ("defer", "repair"):
            repair = PackageRevision(
                edits=[
                    StatementEdit(
                        heading="Rules",
                        old_text=self.row.text,
                        statement=_open_item(self.source.artifact_id),
                    )
                ]
            )
            with self.subTest(mode=mode):
                _, markdown = await self.generate(mode, self.gap, repair=repair)
                (open_item,) = saved_package(markdown).sections[0].statements
                self.assertEqual(open_item, _open_item(self.source.artifact_id))
                self.assertNotIn("all tasks", markdown)
                sent = self.provider.generate.await_args.args[0]
                self.assertIs(sent.response_schema, PackageRevision)
                self.assertIn(QUESTION, sent.messages[-1].text)

    def test_unknown_citations_fail_before_review(self):
        self.row.source_references = [str(uuid4())]
        with self.assertRaises(ContextStatementError):
            ContextPackageService._render_markdown(
                _agent_result(self.package, "draft"), self.sources, ()
            )


class PermissionScopeStreamTests(AgentLifecycleCase):
    def _plan_permission_review(self):
        draft, resumed = self.provider.results
        for package, row in ((draft, _grant("all tasks")), (resumed, _open_item())):
            rules = next(s for s in package.output.sections if s.heading == "Rules")
            rules.statements = [row]
        generate = self.provider.generate

        async def review(request):
            if request.response_schema is not PermissionReview:
                return await generate(request)
            self.provider.requests.append(request)
            candidate = json.loads(request.sources[-1].content)
            rule = next(s for s in candidate["sections"] if s["heading"] == "Rules")
            (grant,) = rule["statements"]
            self.assertEqual(grant["grant_id"], "GRANT1")
            (reference,) = grant["source_references"]
            self.assertIn(reference, candidate["source_ids"])
            return _agent_result(
                PermissionReview(decisions=[_gap(reference)]), "access"
            )

        self.provider.generate = review

    async def _question(self, response):
        batch = self._event_data(response, "clarification_completed")[
            "question_batch_id"
        ]
        return (
            await self.session.scalars(
                select(Message).where(
                    Message.question_batch_id == UUID(str(batch)),
                    Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
                )
            )
        ).one()

    async def _answer(self, question, answer, **kwargs):
        return await self._stream(
            {
                "action": "submit_answers",
                "question_batch_id": str(question.question_batch_id),
                "answers": [{"question_id": str(question.id), "custom_answer": answer}],
                **kwargs,
            }
        )

    async def test_focused_question_preserves_the_draft_being_replaced(self):
        started = await self._stream({"action": "start_context"})
        original = await self._question(started)
        drafted = await self._answer(original, "India only.")
        previous = self._event_data(drafted, "context_package_completed")[
            "context_package_artifact_id"
        ]
        self.provider.results.append(_package_result("after clarification"))
        self._plan_permission_review()
        paused = await self._answer(
            original, "Asia. " + POLICY, replaces_package_id=previous
        )
        self.assertIn("waiting_for_answers", paused.text)
        resumed = await self._answer(await self._question(paused), "Not sure")
        self.assertIn("waiting_for_approval", resumed.text)
        replacement = self._event_data(resumed, "context_package_completed")
        self.assertNotEqual(replacement["context_package_artifact_id"], previous)
        prior = await self.session.scalar(
            select(Approval).where(Approval.subject_id == UUID(str(previous)))
        )
        self.assertEqual(str(prior.superseded_by_id), replacement["approval_id"])

    async def test_permission_answer_reuses_interrupted_draft_and_checks_new_grant(
        self,
    ):
        started = await self._stream({"action": "start_context"})
        self._plan_permission_review()
        paused = await self._answer(
            await self._question(started), "India only. " + POLICY
        )
        question = await self._question(paused)
        generate = self.provider.generate
        calls = []

        async def resume(request):
            calls.append(request.response_schema)
            if request.response_schema is PackageRevision:
                reply = next(
                    key
                    for message in request.messages
                    for key, text, _ in message.decision_records
                    if text == QUESTION
                )
                row = _grant("assigned teams only", reply)
                return _agent_result(
                    PackageRevision(
                        edits=[
                            StatementEdit(
                                heading="Rules",
                                old_text=_grant("all tasks").text,
                                statement=row,
                            )
                        ]
                    ),
                    "edited",
                )
            if request.response_schema is PermissionReview:
                candidate = json.loads(request.sources[-1].content)
                rule = next(s for s in candidate["sections"] if s["heading"] == "Rules")
                grant = rule["statements"][0]
                self.assertEqual(grant["permission"]["scope"], "assigned teams only")
                return _agent_result(
                    PermissionReview(
                        decisions=[
                            dict(
                                grant_id=grant["grant_id"],
                                status="supported",
                                reason="Only assigned teams are in scope.",
                                evidence=grant["source_references"],
                            )
                        ]
                    ),
                    "checked",
                )
            self.assertIsNot(request.response_schema, ContextPackageOutput)
            return await generate(request)

        self.provider.generate = resume
        resumed = await self._answer(
            question, "Employees may update assigned teams only."
        )
        self.assertIn("waiting_for_approval", resumed.text)
        self.assertEqual(calls.count(PackageRevision), 1)
        self.assertEqual(calls.count(PermissionReview), 1)
        self.assertIn(ArtifactQualityReview, calls)
        markdown = next(
            v.decode()
            for v in self.storage.values.values()
            if b"# Context Package" in v
        )
        self.assertIn("assigned teams only", markdown)
        self.assertNotIn("all tasks", markdown)
        self.assertIn("Confirm goal before review.", markdown)

    async def test_ambiguous_scope_asks_once_then_defers_an_unsure_answer(self):
        started = await self._stream({"action": "start_context"})
        self._plan_permission_review()
        paused = await self._answer(
            await self._question(started), "India only. " + POLICY
        )
        events = [name for name, _ in parse_sse(paused.text)]
        self.assertNotIn("context_package_completed", events)
        self.assertIn("clarification_completed", events)
        self.assertIn("waiting_for_answers", events)
        self.assertNotIn("waiting_for_approval", events)
        self.assertEqual(
            sum(r.response_schema is PermissionReview for r in self.provider.requests),
            1,
        )

        question = await self._question(paused)
        self.assertEqual(question.body, QUESTION)
        self.assertEqual(question.question_topic, "Permission scope")
        self.assertTrue(question.is_required)
        self.assertEqual(question.question_answer_mode, QuestionAnswerMode.FREE_TEXT)
        execution = await self.session.get(
            Execution, question.generated_by_execution_id
        )
        self.assertEqual(execution.provider_key, "context-review")
        self.assertEqual(
            (execution.input_token_count, execution.output_token_count), (0, 0)
        )
        blocked = await self.session.scalar(
            select(Execution).where(
                Execution.system_id == self.system.id,
                Execution.error_code == "execution_blocked",
            )
        )
        self.assertEqual(blocked.status, "blocked")
        self.assertIsNone(blocked.output_artifact_id)

        resumed = await self._answer(question, "Not sure")
        events = [name for name, _ in parse_sse(resumed.text)]
        self.assertNotIn("waiting_for_answers", events)
        self.assertIn("context_package_completed", events)
        self.assertIn("waiting_for_approval", events)
        markdown = next(
            value.decode()
            for value in self.storage.values.values()
            if b"# Context Package" in value
        )
        self.assertIn(QUESTION, markdown)
        self.assertNotIn("all tasks", markdown)
