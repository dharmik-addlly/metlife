"""Targeted context repair preserves good statements and real validation gates."""

import asyncio
import json
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIMessage, AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
)
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
    ContextPermission,
)
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    parse_response,
)
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.context.context_evidence import ContextEvidence, GroundingRecord
from core.v1.services.context.context_package_service import (
    ContextCorrectionError,
    ContextPackageService,
    ContextStatementError,
    _review_level,
)
from core.v1.services.context.package_review import ContextChange
from core.v1.services.context.package_revision import (
    PackageRevision,
    StatementEdit,
    acceptance_cases,
    apply_revision,
    present_case_ids,
    revise_package,
    saved_package,
)
from core.v1.services.context.source_context_builder import SourceContext
from model.database.v1 import Message
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from utils.v1.enum import MessageSenderType
from utils.v1.errors import ProviderUnavailableError


def statement(text):
    return ContextPackageStatementOutput(
        text=text, classification="supported", source_references=["source-id"]
    )


class ContextPackageRevisionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.package = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading="Rules",
                    statements=[
                        statement("Keep existing rule"),
                        statement("Correct this rule"),
                    ],
                )
            ]
        )

    def test_permission_scope_is_bound_to_the_action_and_survives_revision(self):
        source = AISource(
            uuid4(),
            "Policy.txt",
            "source_document",
            "text/plain",
            "Managers can assign tasks to users. Managers cannot modify any record.",
        )
        sources = SourceContext(
            uuid4(), "test", (source.artifact_id,), (source,), (), (), None, ()
        )
        grant = Message(id=uuid4(), sequence_no=1, body="Managers for any task")
        visibility = Message(id=uuid4(), sequence_no=2, body="Managers view team tasks")
        records = (
            ContextEvidence._answer_record(grant, "Who can delete or archive tasks?"),
            ContextEvidence._answer_record(visibility, "Who can view tasks?"),
        )

        def row(action, scope, ref):
            return ContextPackageStatementOutput(
                text="Permission",
                classification="supported",
                source_references=[str(ref)],
                permission=ContextPermission(
                    role="Managers", action=action, scope=scope
                ),
            )

        rows = self.package.sections[0].statements
        rows[:] = [
            row("delete", "any task", grant.id),
            row("view", "team tasks", visibility.id),
            row("archive", "any task", grant.id),
        ]
        result = _agent_result(self.package, "policy")

        def render():
            return ContextPackageService._render_markdown(
                result, sources, (grant, visibility), records
            )

        markdown = render()
        self.assertEqual(render(), markdown)
        self.assertIn(
            "delete or archive records outside the scope they can view", markdown
        )
        self.assertEqual(markdown.count("Policy.txt"), 1)
        self.assertIn("[source 1]", markdown)
        restored = saved_package(markdown)
        self.assertEqual(restored.sections[0].statements, rows)
        self.assertIsNone(
            saved_package(markdown.replace("[source 1]", "[source 99]", 1))
        )
        rows.append(row("assign", "any task", grant.id))
        rows[-1].source_references.append(str(source.artifact_id))
        with self.assertRaises(ProviderUnavailableError):
            render()
        rows[-1] = row("modify", "any record", source.artifact_id)
        with self.assertRaises(ProviderUnavailableError):
            render()

    def test_role_table_and_answer_bind_the_action_to_its_own_scope(self):
        source = AISource(
            uuid4(),
            "Brief",
            "source_document",
            "text/plain",
            "Role\tResponsibilities\n"
            "Administrator\tManage users; view all tasks.\n"
            "Employee\tCreate own tasks; update assigned tasks; add comments.",
        )
        sources = SourceContext(
            uuid4(), "test", (source.artifact_id,), (source,), (), (), None, ()
        )
        answer = Message(
            id=uuid4(), sequence_no=1, body="Administrators and Managers only"
        )
        record = ContextEvidence._answer_record(
            answer, "Which roles are permitted to delete or archive tasks?"
        )

        def render(role, action, scope, ref):
            row = ContextPackageStatementOutput(
                text="Permission",
                classification="supported",
                source_references=[str(ref)],
                permission=ContextPermission(role=role, action=action, scope=scope),
            )
            return ContextPackageService._render_statement(
                row, sources, (answer,), (record,)
            )

        render("Administrator", "view", "all tasks", source.artifact_id)
        render("Employee", "update", "assigned tasks", source.artifact_id)
        render("Manager", "archive", "tasks", answer.id)
        for role, action, scope, ref in (
            ("Employee", "update", "own tasks", source.artifact_id),
            ("Employee", "view", "all tasks", source.artifact_id),
            ("Manager", "archive", "all tasks", answer.id),
            ("Employee", "delete", "tasks", answer.id),
        ):
            with self.assertRaises(ProviderUnavailableError):
                render(role, action, scope, ref)

    def test_inferred_resource_is_replaced_only_by_exact_role_table_clause(self):
        source = AISource(
            uuid4(),
            "Roles",
            "source_document",
            "text/plain",
            "Role\tResponsibilities\n"
            "Contributor\tAdd notes; export files with approval.",
        )
        sources = SourceContext(
            uuid4(), "test", (source.artifact_id,), (source,), (), (), None, ()
        )
        grant = ContextPackageStatementOutput(
            text="Permission",
            classification="supported",
            source_references=[str(source.artifact_id)],
            permission=ContextPermission(
                role="Contributor", action="add notes", scope="projects"
            ),
        )
        self.package.sections[0].statements = [grant]
        result = _agent_result(self.package, "draft")
        markdown = ContextPackageService._render_markdown(result, sources, ())
        self.assertIn("Contributor · add · notes", markdown)
        self.assertNotIn("projects", markdown)
        self.assertEqual(grant.text, grant.permission.as_text())
        for role, verb, scope in (
            ("Observer", "add notes", "projects"),
            ("Contributor", "add notes", "assigned projects"),
            ("Contributor", "export files", "projects"),
        ):
            grant.permission = ContextPermission(role=role, action=verb, scope=scope)
            grant.text = grant.permission.as_text()
            with self.assertRaises(ProviderUnavailableError):
                ContextPackageService._render_markdown(result, sources, ())

    def test_roles_only_answers_preserve_compound_actions_and_date_conditions(self):
        from core.v1.services.context.permission_evidence import _answered

        delete = "Which roles are permitted to delete or archive tasks?"
        due = (
            "Which roles can explicitly permit a task due date "
            "earlier than its creation date?"
        )

        def supported(action, scope, question, role="Administrator"):
            return _answered(
                ContextPermission(role=role, action=action, scope=scope),
                "Administrators only",
                question,
            )

        self.assertTrue(supported("delete or archive", "tasks", delete))
        self.assertTrue(supported("delete", "tasks", delete))
        self.assertTrue(
            supported(
                "explicitly permit", "task due date earlier than creation date", due
            )
        )
        self.assertTrue(
            supported(
                "explicitly permit",
                "a task due date earlier than its creation date",
                due,
            )
        )
        self.assertFalse(supported("delete or archive", "tasks", delete, "Manager"))
        self.assertFalse(supported("delete", "all tasks", delete))
        self.assertFalse(supported("delete", "tasks", due))
        self.assertFalse(supported("explicitly permit", "a task due date", due))
        self.assertFalse(
            supported(
                "explicitly permit", "a task due date later than its creation date", due
            )
        )

    def test_answered_scope_and_conditional_grants_require_the_exact_authority(self):
        from core.v1.services.context.permission_evidence import _answered

        question = (
            "Can Managers view and manage all tasks in the system, "
            "or only tasks belonging to their assigned team?"
        )
        scoped = ContextPermission(
            role="Manager",
            action="view and manage",
            scope="all tasks in the application",
        )
        self.assertTrue(_answered(scoped, "All tasks in the application", question))
        self.assertFalse(_answered(scoped, "Only team tasks", question))
        self.assertFalse(
            _answered(
                scoped.model_copy(update={"action": "delete"}),
                "All tasks in the application",
                question,
            )
        )
        question = (
            "Which roles can permit a task due date earlier than its creation date, "
            "and how is that override applied?"
        )
        answer = "Managers and Administrators via a per-task confirmation"
        for role in ("Manager", "Administrator"):
            grant = ContextPermission(
                role=role,
                action="permit",
                scope=(
                    "a task due date earlier than its creation date "
                    "via a per-task confirmation"
                ),
            )
            self.assertTrue(_answered(grant, answer, question))
            self.assertFalse(
                _answered(
                    grant.model_copy(update={"role": "Employee"}), answer, question
                )
            )
            self.assertFalse(
                _answered(
                    grant.model_copy(
                        update={
                            "scope": "a task due date earlier than its creation date"
                        }
                    ),
                    answer,
                    question,
                )
            )

    async def test_rejected_revision_is_not_requeued_as_a_provider_outage(self):
        with (
            patch.object(ContextPackageService, "_fail_execution", AsyncMock()) as fail,
            self.assertRaises(ProviderUnavailableError) as caught,
        ):
            await ContextPackageService._fail_provider(
                None, SimpleNamespace(input_hash="saved"), ValueError("Stale anchor")
            )
        self.assertEqual(fail.await_args.args[2], "provider_invalid_response")
        self.assertFalse(caught.exception.retryable_generation)
        self.assertNotIn("Stale anchor", caught.exception.message)

    async def test_repeated_citation_only_revisions_never_reach_review(self):
        source = AISource(
            uuid4(), "Brief", "source_document", "text/plain", "Keep both rules."
        )
        sources = SourceContext(
            uuid4(), "test", (source.artifact_id,), (source,), (), (), None, ()
        )
        for row in self.package.sections[0].statements:
            row.source_references = [str(source.artifact_id)]
        prior = ContextPackageService._render_markdown(
            _agent_result(self.package, "original"), sources, ()
        )
        note = GroundingRecord(uuid4(), 2, "Add hover effects.", MessageSenderType.USER)
        older = replace(note, id=uuid4(), sequence_no=1, body="Earlier feedback.")
        row = self.package.sections[0].statements[0]
        edit = StatementEdit(
            heading="Rules",
            old_text=row.text,
            statement=row.model_copy(
                update={
                    "text": "Keep  existing rule",
                    "source_references": [str(note.id)],
                }
            ),
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            PackageRevision(edits=[edit]), "ignored"
        )
        with self.assertRaises(ContextCorrectionError):
            await ContextPackageService._generate_markdown(
                provider,
                sources,
                sources,
                (),
                grounding=(older, note),
                prior_markdown=prior,
                feedback_id=note.id,
            )
        self.assertEqual(provider.generate.await_count, 3)
        for call in provider.generate.await_args_list:
            request = call.args[0]
            self.assertIs(request.response_schema, PackageRevision)
            self.assertTrue(request.messages[0].text.startswith("PROJECT NOTE"))
            self.assertTrue(
                request.messages[1].text.startswith("CURRENT CONTEXT CHANGE")
            )
            self.assertIn(note.body, request.messages[1].text)
        self.assertIn("Only references", request.messages[-1].text)

    def test_review_must_quote_an_edited_statement_for_the_current_change(self):
        revised = self.package.model_copy(deep=True)
        revised.sections[0].statements[1].text = "Buttons respond to hover."
        change = ContextChange.between(self.package, revised)
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="CONTEXT-CHANGE",
                    candidate_location="/sections/0/statements/0/text",
                    candidate_quote="Keep existing rule",
                    status="covered",
                    explanation="The earlier statement is still valid.",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        with self.assertRaises(QualityReviewError):
            change.require_proof(review)
        review.coverage[0].candidate_location = "/sections/0/statements/1/text"
        review.coverage[0].candidate_quote = "Buttons respond to hover."
        change.require_proof(review)

    def test_deletion_is_a_change_even_when_remaining_rows_only_move_up(self):
        revised = self.package.model_copy(deep=True)
        revised.sections[0].statements.pop(0)
        change = ContextChange.between(self.package, revised)
        self.assertEqual(change.changed_paths, [])
        self.assertEqual(change.removed, [("Rules", "supported", "Keep existing rule")])

    async def test_overlong_permission_retries_only_its_original_statement(self):
        source = AISource(
            uuid4(),
            "Brief",
            "source_document",
            "text/plain",
            "Managers view team tasks.",
        )
        sources = SourceContext(
            uuid4(), "test", (source.artifact_id,), (source,), (), (), None, ()
        )
        keep = self.package.sections[0].statements[0]
        keep.source_references = [str(source.artifact_id)]
        grant = ContextPackageStatementOutput(
            text="Permission",
            classification="supported",
            source_references=[str(source.artifact_id)],
            permission=ContextPermission(
                role="Managers", action="view", scope="team tasks"
            ),
        )
        self.package.sections[0].statements[1] = grant
        raw = self.package.model_dump(mode="json")
        raw["sections"][0]["statements"][1]["permission"]["action"] = "x" * 81
        with self.assertRaises(StructuredResponseError) as rejected:
            parse_response(json.dumps(raw), ContextPackageOutput)
        response = ContextPackageOutput(
            sections=[ContextPackageSectionOutput(heading="Rules", statements=[grant])]
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            rejected.exception,
            _agent_result(response, "repair"),
        ]
        result, _ = await ContextPackageService._request_markdown(
            provider, ContextPackageService._provider_request(sources, ()), sources, ()
        )
        self.assertEqual(provider.generate.await_count, 2)
        self.assertNotIn(
            keep.text, provider.generate.await_args.args[0].messages[-1].text
        )
        self.assertEqual(result.output, self.package)

    async def test_restart_reuses_the_valid_edit_from_a_malformed_patch(self):
        source = AISource(
            uuid4(), "Brief", "source_document", "text/plain", "Keep both rules."
        )
        sources = SourceContext(
            uuid4(), "test", (source.artifact_id,), (source,), (), (), None, ()
        )
        rows = self.package.sections[0].statements
        edits = [
            StatementEdit(
                heading="Rules",
                old_text=row.text,
                statement=row.model_copy(
                    update={"source_references": [str(source.artifact_id)]}
                ),
            )
            for row in rows
        ]
        bad = PackageRevision(edits=edits).model_dump(mode="json")
        bad["edits"][1]["statement"].update(
            text="Permission",
            permission={"role": "Manager", "action": "x" * 81, "scope": "tasks"},
        )
        with self.assertRaises(StructuredResponseError) as rejected:
            parse_response(json.dumps(bad), PackageRevision)
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(self.package, "draft"),
            rejected.exception,
            ProviderUnavailableError("provider_timeout"),
            _agent_result(PackageRevision(edits=edits[1:]), "repair"),
        ]
        options = dict(storage=MemoryArtifactStorage(), checkpoint_scope="same-source")
        with patch(
            "core.v1.services.context.context_package_service.review_artifact",
            return_value=_agent_result(self.package, "review"),
        ) as review:
            with self.assertRaises(ProviderUnavailableError) as error:
                await ContextPackageService._generate_markdown(
                    provider, sources, sources, (), **options
                )
            self.assertEqual(error.exception.error_code, "provider_timeout")
            review.assert_not_awaited()
            result, _ = await ContextPackageService._generate_markdown(
                provider, sources, sources, (), **options
            )
        review.assert_awaited_once()
        self.assertEqual(provider.generate.await_count, 4)
        self.assertEqual(
            provider.generate.await_args_list[0].args[0].thinking_level,
            gemini_config.GEMINI_ROUTING_THINKING_LEVEL,
        )
        for call in provider.generate.await_args_list[2:]:
            request = call.args[0]
            self.assertEqual(
                request.thinking_level, gemini_config.GEMINI_THINKING_LEVEL
            )
            self.assertIs(request.response_schema, PackageRevision)
            self.assertNotIn(rows[0].text, request.messages[-1].text)
            self.assertIn(rows[1].text, request.messages[-1].text)
        self.assertEqual(
            result.output.sections[0].statements, [e.statement for e in edits]
        )

    async def test_invalid_citations_repair_together_without_rewriting_good_rows(self):
        source = AISource(
            uuid4(), "Brief", "source_document", "text/plain", "Keep all three rules."
        )
        sources = SourceContext(
            uuid4(), "test", (source.artifact_id,), (source,), (), (), None, ()
        )
        request = replace(initial_request(build_evidence()), sources=(source,))
        rows = self.package.sections[0].statements
        rows[0].source_references = [str(source.artifact_id)]
        rows.append(statement("Third rule"))
        rows[2].source_references = []
        edits = [
            StatementEdit(
                heading="Rules",
                old_text=row.text,
                statement=row.model_copy(
                    update={"source_references": [str(source.artifact_id)]}
                ),
            )
            for row in rows[1:]
        ]
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(self.package, "draft"),
            _agent_result(PackageRevision(edits=edits), "patch"),
        ]
        with patch.object(
            ContextPackageService,
            "_render_markdown",
            wraps=ContextPackageService._render_markdown,
        ) as render:
            result, markdown = await ContextPackageService._request_markdown(
                provider, request, sources, ()
            )
        # Validate once for the draft and once for its corrected replacement.
        self.assertEqual(render.call_count, 2)
        self.assertEqual(provider.generate.await_count, 2)
        correction = provider.generate.await_args.args[0]
        self.assertIs(correction.response_schema, PackageRevision)
        prompt = correction.messages[-1].text
        self.assertNotIn(rows[0].text, prompt)
        self.assertIn("statements[1]", prompt)
        self.assertIn("statements[2]", prompt)
        self.assertEqual(result.output.sections[0].statements[0], rows[0])
        self.assertEqual(markdown.split("## Source register")[0].count("[source 1]"), 3)

    def test_short_draft_references_are_local_and_reject_ambiguous_ids(self):
        from uuid import UUID

        first = UUID("ab123456-1111-4000-8000-000000000000")
        second = UUID("ab123456-2222-4000-8000-000000000000")
        source = AISource(first, "@ab123456", "source_document", "text/plain", "Team")
        answer = Message(id=uuid4(), body="Confirmed")
        sources = SourceContext(uuid4(), "test", (first,), (source,), (), (), None, ())
        row = self.package.sections[0].statements[0]
        row.source_references = ["@ab123456", "@" + str(answer.id)[:8]]
        raw = _agent_result(self.package, "draft")
        expand = ContextPackageService._expand_draft_references
        result = expand(raw, sources, (answer,), ())
        self.assertEqual(
            result.output.sections[0].statements[0].source_references,
            [str(first), str(answer.id)],
        )
        self.assertEqual(row.source_references[0], "@ab123456")
        self.assertNotEqual(result.response_hash, raw.response_hash)
        for other in ((), (Message(id=second, body="Other"),)):
            ambiguous = expand(raw, sources, other, ()).output.sections[0].statements[0]
            with self.assertRaises(ProviderUnavailableError):
                ContextPackageService._render_statement(ambiguous, sources, other)

    def test_only_explicit_answer_repairs_drop_uploaded_documents(self):
        key = str(uuid4())
        message = AIMessage(
            "user",
            "Managers may view team tasks.",
            decision_records=((key, "Who can view team tasks?", "Managers"),),
        )
        source = AISource(
            uuid4(), "Brief", "source_document", "text/plain", "Other rules"
        )
        request = replace(
            initial_request(build_evidence()), sources=(source,), messages=(message,)
        )
        row = ContextPackageStatementOutput(
            text="Permission",
            classification="supported",
            source_references=[key],
            permission=ContextPermission(
                role="Manager", action="view", scope="all tasks"
            ),
        )
        self.package.sections[0].statements[0] = row
        error = ContextStatementError({(0, 0): "needs one cited passage"}, self.package)
        repair = error.repair_request(request, self.package)
        self.assertEqual(repair.sources, ())
        self.assertEqual(repair.messages, request.messages)
        self.assertEqual(request.sources, (source,))
        for refs in ([key, str(source.artifact_id)], [str(uuid4())], []):
            row.source_references = refs
            self.assertIs(error.repair_request(request, self.package), request)

    async def test_unsupported_grant_remains_a_question_after_repeated_rejection(self):
        source = AISource(
            uuid4(),
            "Brief",
            "source_document",
            "text/plain",
            "Managers view team tasks.",
        )
        sources = SourceContext(
            uuid4(), "test", (source.artifact_id,), (source,), (), (), None, ()
        )
        request = replace(initial_request(build_evidence()), sources=(source,))
        rows = self.package.sections[0].statements
        rows[0].source_references = [str(source.artifact_id)]
        rows[1] = ContextPackageStatementOutput(
            text="Permission",
            classification="supported",
            source_references=[str(source.artifact_id)],
            permission=ContextPermission(
                role="Managers", action="delete", scope="all tasks"
            ),
        )
        bad = rows[1].model_copy(
            update={
                "permission": ContextPermission(
                    role="Managers", action="delete", scope="any task"
                ),
                "text": "Permission · Managers · delete · any task",
            }
        )
        rows.append(statement("Keep corrected source"))
        corrected = rows[2].model_copy(
            update={"source_references": [str(source.artifact_id)]}
        )
        patch_result = _agent_result(
            PackageRevision(
                edits=[
                    StatementEdit(
                        heading="Rules", old_text=rows[1].text, statement=bad
                    ),
                    StatementEdit(
                        heading="Rules", old_text=rows[2].text, statement=corrected
                    ),
                ]
            ),
            "patch",
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(self.package, "draft"),
            patch_result,
            patch_result,
        ]
        result, markdown = await ContextPackageService._request_markdown(
            provider, request, sources, ()
        )
        self.assertEqual(provider.generate.await_count, 3)
        self.assertEqual(
            result.output.sections[0].statements[1].classification, "open_item"
        )
        self.assertEqual(result.output.sections[0].statements[2], corrected)
        self.assertIn("Can Managers delete all tasks?", markdown)
        self.assertNotIn("Permission · Managers · delete", markdown)
        self.assertEqual(rows[1].classification, "supported")

    def test_context_review_level_escalates_uncertain_or_complex_drafts(self):
        source = AISource(uuid4(), "Brief", "source_document", "text/plain", "Rules")
        answer = AIMessage("user", "Default to Low", ("Which priority?",))
        request = replace(
            initial_request(build_evidence()), messages=(answer,), sources=(source,)
        )
        self.assertEqual(
            _review_level(request, self.package, has_cases=False),
            gemini_config.GEMINI_THINKING_LEVEL,
        )
        for changed in (
            replace(request, recovery=True),
            replace(request, sources=(source, replace(source, artifact_id=uuid4()))),
            replace(request, sources=(replace(source, content="a" * 12_001),)),
            replace(request, sources=(replace(source, content=b"binary"),)),
            replace(request, messages=(AIMessage("user", "Not sure"),)),
        ):
            self.assertEqual(
                _review_level(changed, self.package, has_cases=False),
                gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
            )
        self.assertEqual(
            _review_level(request, self.package, has_cases=True),
            gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        )
        self.package.sections[0].statements[0].classification = "open_item"
        self.assertEqual(
            _review_level(request, self.package, has_cases=False),
            gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        )

    async def test_later_reviews_keep_all_prior_findings_and_current_candidate(self):
        self.package.sections.extend(
            [
                ContextPackageSectionOutput(
                    heading="Related", statements=[statement("NEED-001 Related rule")]
                ),
                ContextPackageSectionOutput(
                    heading="Other", statements=[statement("Keep unrelated policy")]
                ),
            ]
        )

        def missing(evidence):
            return QualityReviewError(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence=evidence,
                            candidate_location="Rules",
                            status="missing",
                            explanation="Missing behavior",
                        )
                    ],
                    decision_checks=[],
                    findings=[],
                )
            )

        edits = [
            PackageRevision(
                edits=[
                    StatementEdit(
                        heading="Rules",
                        old_text=None,
                        statement=statement(text),
                    )
                ]
            )
            for text in (
                "Persist settings after restart",
                "NEED-001 Expire inactive leases",
            )
        ]
        provider = AsyncMock()
        provider.generate.side_effect = [_agent_result(edit, "edit") for edit in edits]
        clear = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Source",
                    candidate_location="Rules",
                    status="covered",
                    explanation="Both repairs checked",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        reviewer = AsyncMock(
            side_effect=[
                missing("Persistent settings required"),
                missing("Lease expiry required"),
                _agent_result(clear, "review"),
            ]
        )
        request = initial_request(build_evidence())
        progress = []
        with (
            patch.object(
                ContextPackageService, "_provider_request", return_value=request
            ),
            patch.object(
                ContextPackageService,
                "_request_markdown",
                new=AsyncMock(
                    return_value=(_agent_result(self.package, "draft"), "draft"),
                ),
            ),
            patch.object(
                ContextPackageService, "_render_markdown", return_value="rendered"
            ),
            patch(
                "core.v1.services.context.context_package_service.review_artifact",
                reviewer,
            ),
        ):
            result, _ = await ContextPackageService._generate_markdown(
                provider,
                None,
                None,
                (),
                progress.append,
            )
        # No passed comparison or scoped finding can be reused in this case.
        self.assertEqual(reviewer.await_count, 3)
        final = reviewer.call_args_list[-1]
        self.assertEqual([len(s.statements) for s in final.args[2].sections], [4, 1, 1])
        self.assertFalse(final.kwargs["include_generation_contract"])
        self.assertTrue(final.kwargs["require_candidate_quotes"])
        self.assertIn("coverage", final.kwargs["review_instruction"].lower())
        self.assertEqual(
            final.kwargs["thinking_level"], gemini_config.GEMINI_REVIEW_THINKING_LEVEL
        )
        final_request = final.args[1]
        final_review_text = "\n".join(
            message.text for message in final_request.messages
        )
        self.assertIn("Persistent settings required", final_review_text)
        self.assertIn("Lease expiry required", final_review_text)
        self.assertIn("CURRENT candidate", final_review_text)
        self.assertEqual(
            [item.text for item in result.output.sections[0].statements][-2:],
            ["Persist settings after restart", "NEED-001 Expire inactive leases"],
        )
        self.assertEqual(sum(p["step"] == "refining" for p in progress), 2)

    def test_case_inventory_uses_table_rows_and_ignores_id_references(self):
        source = AISource(
            uuid4(),
            "brief.txt",
            "source_document",
            "text/plain",
            "Run T01 to T05.\n"
            "| Test ID | Setup | Expected decision |\n"
            "| --- | --- | --- |\n"
            "| Q-101 | Pending review | Hold |\n"
            "| C-106 | Saved decision | Replay |\n\n"
            "Case and rule\tWhat to test\tExpected outcome\n"
            "T01LN-01/02\tIntake\tOne lead\n"
            "T02\nLN-02/03\tReplay\tNo duplicate\n\n"
            "Rule\tOutcome\tTests\nLN-03\tHold\tT03",
        )
        self.assertEqual(
            list(acceptance_cases((source,))), ["Q-101", "C-106", "T01", "T02"]
        )

    async def test_missing_cases_are_batched_and_saved_before_full_review(self):
        ids = {f"AC-{i:03d}" for i in range(1, 50)}
        source = AISource(
            uuid4(),
            "brief.txt",
            "source_document",
            "text/plain",
            "Test ID\tExpected outcome\n"
            + "\n".join(f"{key}\tTest passes." for key in sorted(ids)),
        )
        request = replace(initial_request(build_evidence()), sources=(source,))
        provider = AsyncMock()
        request_batches = []
        pair_started = asyncio.Event()

        async def generate(request):
            batch = {
                line.split(":")[0]
                for line in request.messages[-1].text.splitlines()
                if line.startswith("AC-")
            }
            request_batches.append(batch)
            if len(request_batches) == 4:
                pair_started.set()
                raise ProviderUnavailableError("provider_timeout")
            # The fourth batch must start while the first is still waiting.
            if len(request_batches) == 1:
                await asyncio.wait_for(pair_started.wait(), 2)
            return _agent_result(
                PackageRevision(
                    edits=[
                        StatementEdit(
                            heading="Rules",
                            old_text=None,
                            statement=statement(f"{key}: Test passes.").model_copy(
                                update={"source_references": [str(source.artifact_id)]}
                            ),
                        )
                        for key in sorted(batch)
                    ]
                ),
                "repair",
            )

        def audit(_provider, audit_request, package, **_):
            self.assertEqual(present_case_ids(package), ids)
            return _agent_result(package, "full review")

        provider.generate.side_effect = generate
        draft = AsyncMock(return_value=(_agent_result(self.package, "draft"), "draft"))
        scope = (uuid4(), uuid4())
        options = dict(storage=MemoryArtifactStorage(), checkpoint_scope=scope)
        with (
            patch.object(
                ContextPackageService, "_provider_request", return_value=request
            ),
            patch.object(ContextPackageService, "_request_markdown", draft),
            patch.object(
                ContextPackageService, "_render_markdown", return_value="rendered"
            ),
            patch(
                "core.v1.services.context.context_package_service.review_artifact",
                side_effect=audit,
            ) as review,
            patch(
                "core.v1.services.context.context_package_service.InputFingerprint.build",
                return_value="approved",
            ),
        ):
            with self.assertRaises(ProviderUnavailableError):
                await ContextPackageService._generate_markdown(
                    provider, None, None, (), **options
                )
            review.assert_not_awaited()
            await ContextPackageService._generate_markdown(
                provider, None, None, (), **options
            )
        self.assertEqual([len(batch) for batch in request_batches], [16, 16, 16, 1, 1])
        self.assertEqual(request_batches[3], request_batches[4])
        self.assertTrue(request_batches[0].isdisjoint(request_batches[4]))
        self.assertEqual(set.union(*request_batches), ids)
        self.assertIn("AC-001", draft.await_args.args[1].messages[-1].text)
        draft.assert_awaited_once()
        review.assert_awaited_once()

    async def test_complete_oversized_patch_is_validated_in_bounded_groups(self):
        edits = [
            StatementEdit(
                heading="Rules", old_text=None, statement=statement(f"Add rule {i}.")
            ).model_dump(mode="json")
            for i in range(45)
        ]
        with self.assertRaises(StructuredResponseError) as rejected:
            parse_response(json.dumps({"edits": edits}), PackageRevision)
        provider = AsyncMock()
        provider.generate.side_effect = rejected.exception
        validated = []
        result = await revise_package(
            provider,
            initial_request(build_evidence()),
            self.package,
            "Add the missing rules.",
            validated.append,
        )
        self.assertEqual(len(result.output.sections[0].statements), 47)
        self.assertEqual(validated, [result])
        provider.generate.assert_awaited_once()

    async def test_oversized_patch_with_a_stale_anchor_is_not_partially_applied(self):
        edits = [
            StatementEdit(
                heading="Rules", old_text=None, statement=statement(f"Add rule {i}.")
            ).model_dump(mode="json")
            for i in range(40)
        ]
        edits.append(
            StatementEdit(
                heading="Rules", old_text="Missing anchor", statement=None
            ).model_dump(mode="json")
        )
        with self.assertRaises(StructuredResponseError) as rejected:
            parse_response(json.dumps({"edits": edits}), PackageRevision)
        provider = AsyncMock()
        provider.generate.side_effect = rejected.exception
        validated = []
        with self.assertRaisesRegex(ValueError, "uniquely match"):
            await revise_package(
                provider,
                initial_request(build_evidence()),
                self.package,
                "Repair.",
                validated.append,
            )
        self.assertEqual(len(self.package.sections[0].statements), 2)
        self.assertEqual(validated, [])

    async def test_review_timeout_resumes_the_validated_context_draft(self):
        provider = AsyncMock()
        draft = AsyncMock(return_value=(_agent_result(self.package, "draft"), "draft"))
        reviewed = AsyncMock(
            side_effect=[
                ProviderUnavailableError("provider_timeout"),
                _agent_result(self.package, "review"),
                _agent_result(self.package, "review after source change"),
            ]
        )
        with (
            patch.object(
                ContextPackageService,
                "_provider_request",
                return_value=initial_request(build_evidence()),
            ),
            patch.object(ContextPackageService, "_request_markdown", draft),
            patch.object(
                ContextPackageService, "_render_markdown", return_value="rendered"
            ),
            patch(
                "core.v1.services.context.context_package_service.review_artifact",
                reviewed,
            ),
            patch(
                "core.v1.services.context.context_package_service.InputFingerprint.build",
                side_effect=("approved", "approved", "changed"),
            ),
        ):
            options = dict(storage=MemoryArtifactStorage(), checkpoint_scope="attempt")
            with self.assertRaises(ProviderUnavailableError):
                await ContextPackageService._generate_markdown(
                    provider, None, None, (), **options
                )
            storage = options["storage"]
            with patch.object(storage, "save", wraps=storage.save) as writes:
                result, _ = await ContextPackageService._generate_markdown(
                    provider, None, None, (), **options
                )
                writes.assert_not_awaited()
            draft.assert_awaited_once()
            await ContextPackageService._generate_markdown(
                provider, None, None, (), **options
            )
        self.assertEqual(result.output, self.package)
        self.assertEqual(draft.await_count, 2)
        self.assertEqual(reviewed.await_count, 3)

    def test_patch_preserves_unrelated_content_and_does_not_mutate_original(self):
        result = apply_revision(
            self.package,
            PackageRevision(
                edits=[
                    StatementEdit(
                        heading="Rules",
                        old_text="Correct this rule",
                        statement=statement("Fixed rule"),
                    )
                ]
            ),
        )
        self.assertEqual(
            result.sections[0].statements[0], self.package.sections[0].statements[0]
        )
        self.assertEqual(
            self.package.sections[0].statements[1].text, "Correct this rule"
        )
        self.assertEqual(result.sections[0].statements[1].text, "Fixed rule")

    def test_missing_anchor_and_duplicate_append_are_rejected(self):
        for edit in [
            StatementEdit(heading="Rules", old_text="stale", statement=None),
            StatementEdit(
                heading="Unknown", old_text="stale", statement=statement("New")
            ),
            StatementEdit(
                heading="Rules",
                old_text=None,
                statement=statement("Keep existing rule"),
            ),
        ]:
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                apply_revision(self.package, PackageRevision(edits=[edit]))

    def test_missing_evidence_can_be_added_under_a_new_topic(self):
        topic = "Reminders and notifications"
        result = apply_revision(
            self.package,
            PackageRevision(
                edits=[
                    StatementEdit(
                        heading=topic,
                        old_text=None,
                        statement=statement(
                            "Users can choose when to receive a reminder"
                        ),
                    )
                ]
            ),
        )

        self.assertEqual(result.sections[0], self.package.sections[0])
        self.assertEqual([item.heading for item in result.sections], ["Rules", topic])

    async def test_rejected_edit_is_retried_and_assembled_package_is_validated(self):
        bad = PackageRevision(
            edits=[StatementEdit(heading="Rules", old_text="stale", statement=None)]
        )
        good = PackageRevision(
            edits=[
                StatementEdit(
                    heading="Rules", old_text=None, statement=statement("Missing rule")
                )
            ]
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            ProviderUnavailableError("provider_invalid_response"),
            _agent_result(bad, "bad"),
            _agent_result(good, "good"),
        ]
        validated = []
        request = replace(
            initial_request(build_evidence()),
            messages=(AIMessage(role="user", text="Approved context"),),
        )
        result = await revise_package(
            provider, request, self.package, "Missing rule", validated.append
        )
        self.assertEqual(len(validated), 1)
        self.assertIs(validated[0].output, result.output)
        self.assertEqual(len(result.output.sections[0].statements), 3)
        self.assertEqual(provider.generate.await_count, 3)
        followup = provider.generate.call_args_list[2].args[0]
        self.assertIs(followup.response_schema, PackageRevision)
        self.assertIn("uniquely match", followup.messages[-1].text)
