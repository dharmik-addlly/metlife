"""Targeted context repair preserves good statements and real validation gates."""

import asyncio
import json
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from config.v1.agent_run_config import agent_run_config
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
    SourceInventoryItem,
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
    _audit_coverage,
    _audit_package,
    _review_level,
    _validate_traceability,
)
from core.v1.services.context.evidence_repair import (
    CitationCorrections,
    StatementCorrections,
)
from core.v1.services.context.package_draft import DraftSection, PackageDraft
from core.v1.services.context.package_passages import number_passages
from core.v1.services.context.package_review import (
    ContextChange,
    grant_retention_checks,
)
from core.v1.services.context.package_revision import (
    InventoryCorrection,
    PackageRefresh,
    PackageRevision,
    StatementEdit,
    _revision_anchors,
    acceptance_cases,
    apply_revision,
    present_case_ids,
    repair_inventory,
    revise_package,
    saved_package,
)
from core.v1.services.context.permission_evidence import (
    PermissionEvidence,
    PermissionReview,
)
from core.v1.services.context.permission_repair import PermissionCorrections
from core.v1.services.context.source_context_builder import SourceContext
from core.v1.services.context.source_inventory import (
    InvalidInventoryEvidence,
    owning_paths,
)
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

    async def test_repeated_citation_patch_recovers_without_rewriting_valid_rows(self):
        source = AISource(uuid4(), "Brief", "source_document", "text/plain", "Rules")
        sources = SourceContext(
            uuid4(), "test", (source.artifact_id,), (source,), (), (), None, ()
        )
        request = ContextPackageService._provider_request(sources, ())
        rows = self.package.sections[0].statements
        rows[:] = [statement("Same text") for _ in range(12)]
        rows.append(statement("Accepted private statement"))
        rows[-1].source_references = [str(source.artifact_id)]
        calls = []

        async def generate(req):
            calls.append(req)
            if len(calls) == 1:
                return _agent_result(self.package, "draft")
            self.assertNotIn(rows[-1].text, req.messages[-1].text)
            if len(calls) <= 3:
                self.assertIs(req.response_schema, CitationCorrections)
                edits = [
                    dict(path=f"sections[0].statements[{i}]", sources=[0])
                    for i in range(11)
                ]
            else:
                self.assertIs(req.response_schema, StatementCorrections)
                self.assertNotIn("statements[0]", req.messages[-1].text)
                edits = [
                    dict(
                        path="sections[0].statements[11]",
                        statement=dict(
                            text="Same text",
                            classification="supported",
                            source_references=[str(source.artifact_id)],
                        ),
                    )
                ]
            return _agent_result(req.response_schema(corrections=edits), "repair")

        result, _ = await ContextPackageService._request_markdown(
            SimpleNamespace(generate=generate), request, sources, ()
        )
        self.assertEqual(len(calls), 4)
        self.assertEqual(len(result.output.sections[0].statements), 13)
        for row in result.output.sections[0].statements:
            self.assertEqual(row.source_references, [str(source.artifact_id)])
        self.assertEqual(rows[0].source_references, ["source-id"])

    def test_large_revision_anchors_retain_exact_text_and_ordered_evidence(self):
        ref, answer = str(uuid4()), str(uuid4())
        package = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading="Policy",
                    statements=[
                        ContextPackageStatementOutput(
                            text=f'{i}: Preserve "record" access · 東京.',
                            classification="supported",
                            source_references=[ref, answer] if i % 2 else [ref],
                        )
                        for i in range(100)
                    ],
                )
            ]
        )
        original = package.statement_json()
        packed = _revision_anchors(package)
        self.assertLess(len(packed), len(original))
        contents = json.loads(packed)
        rows = contents["sections"][0]["statements"]
        restored = [
            dict(
                text=text,
                classification=classification,
                source_references=contents["source_lists"][index],
            )
            for text, classification, index in rows
        ]
        self.assertEqual(restored, json.loads(original)["sections"][0]["statements"])
        self.assertEqual(package.statement_json(), original)

    def test_permission_visibility_and_open_items_survive_rendering_without_mutation(
        self,
    ):
        source = AISource(
            uuid4(),
            "Policy.txt",
            "source_document",
            "text/plain",
            "Managers can inspect team tasks.",
        )
        sources = SourceContext(
            uuid4(), "test", (source.artifact_id,), (source,), (), (), None, ()
        )
        grant = Message(id=uuid4(), sequence_no=1, body="Managers for any task")
        records = (ContextEvidence._answer_record(grant, "Who can archive tasks?"),)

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
            row("inspect", "team tasks", source.artifact_id),
            row("archive", "any task", grant.id),
            ContextPackageStatementOutput(
                text="How can a manager archive a task outside their team?",
                classification="open_item",
                source_references=[str(source.artifact_id), str(grant.id)],
            ),
        ]
        before = self.package.model_copy(deep=True)
        result = _agent_result(self.package, "policy")

        def render():
            return ContextPackageService._render_markdown(
                result, sources, (grant,), records
            )

        markdown = render()
        self.assertEqual(render(), markdown)
        self.assertEqual(self.package, before)
        self.assertEqual(markdown.count(rows[-1].text), 1)
        self.assertEqual(markdown.count("Policy.txt"), 1)
        self.assertIn("[source 1]", markdown)
        self.assertEqual(saved_package(markdown).sections[0].statements, rows)
        self.assertIsNone(
            saved_package(markdown.replace("[source 1]", "[source 99]", 1))
        )

    def test_literal_citation_suffixes_survive_retention_and_alias_compaction(self):
        phrase = f"Keep the label [source 99] [Policy | {uuid4()}]"
        source = AISource(uuid4(), "Rules.txt", "business_rules", "text/plain", phrase)
        context = SourceContext(
            uuid4(), "test", (source.artifact_id,), (source,), (), (), None, ()
        )
        _, passages = number_passages((source,))
        package = PackageDraft(
            sections=[DraftSection(heading="Rules", retain=[1], blocks=[])]
        ).expand({}, passages)
        rows = package.sections[0].statements
        rows.extend(
            rows[0].model_copy(update={"text": text})
            for text in (
                "Ordinary [brackets] & punctuation.",
                "Keep the literal alias [source 1]",
                "Keep the entity &#x5B;source 2]",
                r"Keep the escape \[source-like text]",
            )
        )
        markdown = ContextPackageService._render_markdown(
            _agent_result(package, "draft"), context, ()
        )
        self.assertIn("- Source: [source 1] [Rules.txt | ", markdown)
        self.assertIn("Ordinary [brackets] & punctuation. [source 1]", markdown)
        self.assertNotIn("[source 99]", markdown)
        self.assertEqual(saved_package(markdown), package)
        self.assertEqual(rows[0].text, phrase)

    def test_literal_citations_preserve_full_references_and_uncited_open_items(self):
        source = AISource(uuid4(), "Policy.txt", "business_rules", "text/plain", "")
        context = SourceContext(
            uuid4(), "test", (source.artifact_id,), (source,), (), (), None, ()
        )
        self.package.sections[0].statements = [
            ContextPackageStatementOutput(
                text=rf"Print [Policy \[old\] | {uuid4()}]",
                classification="supported",
                source_references=[str(source.artifact_id)],
            ),
            ContextPackageStatementOutput(
                text="Clarify the identifier [source 17]", classification="open_item"
            ),
        ]
        markdown = ContextPackageService._render_markdown(
            _agent_result(self.package, "draft"), context, ()
        )
        self.assertIn(f"[Policy.txt | {source.artifact_id}]", markdown)
        self.assertEqual(saved_package(markdown), self.package)

    async def test_labelled_grant_owns_its_rule_and_preserves_exact_citations(self):
        key = "返金.α"
        text = f"{key}: Managers can read assigned cases only."
        source = AISource(uuid4(), "Rules", "business_rules", "text/plain", text)
        other = replace(source, artifact_id=uuid4(), content="Other facts")
        ctx = SourceContext(
            uuid4(),
            "test",
            (source.artifact_id, other.artifact_id),
            (source, other),
            (),
            (),
            None,
            (),
        )
        request = ContextPackageService._provider_request(ctx, ())
        row = ContextPackageStatementOutput(
            text="Permission",
            classification="supported",
            source_references=[str(source.artifact_id)],
            permission=ContextPermission(
                role="Managers", action="read", scope="assigned cases only", rule_id=key
            ),
        )
        package = self.package
        package.sections[0].statements = [row]
        package.source_inventory = [
            SourceInventoryItem(
                source_reference="@" + str(source.artifact_id)[:8],
                identifier=key,
                quote=text,
                kind="need",
            )
        ]
        _validate_traceability(request, package)
        self.assertEqual(
            owning_paths(package, [key]), {key: {"/sections/0/statements/0/text"}}
        )
        self.assertFalse(present_case_ids(package, [key]))
        wire = package.statement_json()
        self.assertNotIn(text, wire)
        self.assertNotIn('"permission":', wire)
        self.assertEqual(
            ContextPackageOutput.model_validate_json(wire).sections, package.sections
        )
        rendered = ContextPackageService._render_markdown(
            _agent_result(package, "draft"), ctx, ()
        )
        self.assertEqual(saved_package(rendered).sections, package.sections)
        row.source_references = [str(other.artifact_id)]
        with self.assertRaises(ContextStatementError):
            _validate_traceability(request, package)
        row.source_references = [str(source.artifact_id)]
        package.source_inventory[0] = package.source_inventory[0].model_copy(
            update={"kind": "case"}
        )
        with self.assertRaises(ContextStatementError):
            _validate_traceability(request, package)

        # An absent owning statement is detected before either paid review.
        package.source_inventory[0] = package.source_inventory[0].model_copy(
            update={"kind": "need"}
        )
        row.permission = row.permission.model_copy(update={"rule_id": None})
        row.text = row.permission.as_text()
        provider = AsyncMock()
        with self.assertRaises(QualityReviewError):
            await _audit_package(
                provider,
                request,
                package,
                [],
                None,
                None,
                has_cases=False,
                permission_evidence=PermissionEvidence(ctx, (), ()),
            )
        provider.generate.assert_not_awaited()

    def test_multiple_repair_rounds_preserve_distinct_prior_grant_checks(self):
        self.package.source_inventory = [
            SourceInventoryItem(
                kind="case",
                source_reference="source-id",
                identifier="PRIOR-GRANT-1",
                quote="PRIOR-GRANT-1 retained",
            )
        ]
        disputed = "Permission · Member · Read · Assigned by default to new accounts"
        second = "Permission · Supervisor · Sign · Only after independent review"
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence=key + " original evidence",
                    candidate_quote=old,
                    candidate_location="/sections/0/statements/1/text",
                    status="conflict",
                    explanation="Narrow the original scope.",
                )
                for key, old in (
                    ("GRANT1", disputed),
                    ("GRANT2", second),
                    ("CHECK_1", disputed + " ignored"),
                )
            ],
            decision_checks=[],
            findings=[],
        )
        detail = QualityReviewError(review).repair_detail
        checks = grant_retention_checks(
            ["unstructured finding", detail, detail], self.package
        )
        self.assertEqual(checks, {"PRIOR-GRANT-1_": disputed, "PRIOR-GRANT-2": second})

    async def test_narrower_grant_is_repaired_then_independently_rechecked(self):
        source = AISource(
            uuid4(),
            "Roles",
            "source_document",
            "text/plain",
            "Role\tDuties\nContributor\tAdd notes; export files with approval.",
        )
        sources = SourceContext(
            uuid4(), "test", (source.artifact_id,), (source,), (), (), None, ()
        )

        def grant(scope):
            return ContextPackageStatementOutput(
                text="Permission",
                classification="supported",
                source_references=[str(source.artifact_id)],
                permission=ContextPermission(
                    role="Contributor", action="export", scope=scope
                ),
            )

        broad = grant("files")
        qualified = grant("files with approval")
        self.package.sections[0].statements = [broad]

        def decision(status):
            return _agent_result(
                PermissionReview(
                    decisions=[
                        dict(
                            grant_id="GRANT1",
                            status=status,
                            evidence=[
                                dict(
                                    reference=str(source.artifact_id),
                                    quote=source.content,
                                )
                            ],
                            authority=qualified.permission,
                            reason="The export requires approval.",
                        )
                    ]
                ),
                "access",
            )

        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(self.package, "draft"),
            decision("narrower"),
            decision("supported"),
        ]
        coverage = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Role table",
                    candidate_location="Rules",
                    status="covered",
                    explanation="All rows covered.",
                )
            ],
            findings=[],
            decision_checks=[],
        )
        with patch(
            "core.v1.services.context.context_package_service.review_artifact",
            return_value=_agent_result(coverage, "coverage"),
        ) as reviewer:
            result, markdown = await ContextPackageService._generate_markdown(
                provider, sources, sources, (), permission_scope="clarify"
            )
        self.assertEqual(reviewer.await_count, 2)
        first, second = reviewer.await_args_list
        self.assertIsNone(first.kwargs["required_coverage_ids"])
        self.assertEqual(second.kwargs["required_coverage_ids"], {"PRIOR-GRANT-1"})
        self.assertIn(broad.text, second.args[1].messages[-1].text)
        self.assertEqual(result.output.sections[0].statements, [qualified])
        self.assertEqual(self.package.sections[0].statements, [broad])
        self.assertIn(qualified.text, markdown)
        requests = [call.args[0] for call in provider.generate.await_args_list]
        self.assertEqual(
            [request.response_schema for request in requests[1:]],
            [PermissionReview, PermissionReview],
        )
        wire = json.loads(requests[-1].sources[-1].content)
        row = wire["sections"][0]["statements"][0]
        self.assertEqual(row["permission"], qualified.permission.model_dump())
        self.assertEqual(
            wire["source_ids"][row["source_references"][0]], str(source.artifact_id)
        )
        self.assertNotIn("text", row)
        self.assertEqual(result.input_token_count, 36)

    async def test_rejected_revision_is_not_requeued_as_a_provider_outage(self):
        with (
            patch(
                "core.v1.services.lifecycle.execution_service.ExecutionService.fail",
                new_callable=AsyncMock,
            ) as fail,
            self.assertRaises(ProviderUnavailableError) as caught,
        ):
            await ContextPackageService._fail_provider(
                None, SimpleNamespace(input_hash="saved"), ValueError("Stale anchor")
            )
        self.assertEqual(
            fail.await_args.kwargs["error_code"], "provider_invalid_response"
        )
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

    def test_structured_permission_owns_display_text_and_preserves_evidence(self):
        permission = ContextPermission(
            role="Managers", action="view", scope="team tasks only", rule_id="A/1"
        )
        row = dict(
            text="Managers can view their team's tasks.",
            classification="supported",
            source_references=["@12345678", "@abcdef01"],
            permission=permission.model_dump(),
        )
        raw = {"sections": [{"heading": "Rules", "statements": [row]}]}
        parsed = parse_response(json.dumps(raw), ContextPackageOutput)
        bound = parsed.sections[0].statements[0]
        self.assertEqual(bound.text, permission.as_text())
        self.assertEqual(bound.permission, permission)
        self.assertEqual(bound.source_references, row["source_references"])
        self.assertEqual(
            ContextPackageOutput.model_validate_json(parsed.statement_json()), parsed
        )
        self.assertEqual(
            ContextPackageStatementOutput(**{**row, "permission": None}).text,
            row["text"],
        )

    def test_invalid_permission_has_specific_value_free_diagnostics(self):
        row = dict(
            text="Permission",
            classification="supported",
            source_references=["secret"],
            permission=dict(role="Managers", action="view", scope="team tasks"),
        )
        for change, code in (
            (dict(source_references=[]), "permission_evidence"),
            (dict(classification="open_item"), "permission_evidence"),
            (dict(classification="assumption"), "permission_evidence"),
            (
                dict(text="Permission · Managers · view · all tasks"),
                "permission_conflict",
            ),
            (dict(text="Permission · Managers", permission=None), "permission_format"),
        ):
            with self.subTest(change=change):
                raw = {
                    "sections": [
                        {"heading": "Rules", "statements": [{**row, **change}]}
                    ]
                }
                with self.assertRaises(StructuredResponseError) as caught:
                    parse_response(json.dumps(raw), ContextPackageOutput)
                (issue,) = caught.exception.diagnostics["issues"]
                self.assertEqual(issue["issue"], code)
                self.assertNotEqual(issue["expected"], "the declared schema constraint")
                self.assertNotIn("secret", caught.exception.detail)
                self.assertNotIn("Managers", caught.exception.detail)

    async def test_context_retry_keeps_answers_and_only_the_latest_finding(self):
        source = AISource(uuid4(), "Brief", "source", "text/plain", "Rules")
        context = SimpleNamespace(sources=(source,))
        answer = AIMessage("user", "A formal answer")
        request = replace(
            ContextPackageService._provider_request(context, ()), messages=(answer,)
        )
        for statement in self.package.sections[0].statements:
            statement.source_references = [str(source.artifact_id)]
        provider = AsyncMock()
        provider.generate.side_effect = [
            ContextPackageService._invalid_statement("First finding"),
            ContextPackageService._invalid_statement("Latest finding"),
            _agent_result(self.package, "corrected"),
        ]
        await ContextPackageService._request_markdown(provider, request, context, ())
        retry = provider.generate.await_args.args[0]
        self.assertTrue(retry.recovery)
        self.assertEqual(retry.messages[:-1], (answer,))
        self.assertIn("Latest finding", retry.messages[-1].text)
        self.assertNotIn("First finding", retry.messages[-1].text)

    @patch.object(agent_run_config, "AIAE_CORRECTION_ATTEMPTS", 1)
    async def test_last_attempt_does_not_queue_another_permission_repair(self):
        raw = dict(
            edits=[
                dict(
                    heading="Rules",
                    old_text=None,
                    statement=dict(
                        text="Permission",
                        classification="supported",
                        source_references=["source"],
                        permission=dict(
                            role="Reviewer", action="inspect", scope="x" * 241
                        ),
                    ),
                )
            ]
        )
        with self.assertRaises(StructuredResponseError) as caught:
            parse_response(json.dumps(raw), PackageRevision)
        provider = AsyncMock()
        provider.generate.side_effect = caught.exception
        with self.assertRaises(StructuredResponseError):
            await revise_package(
                provider,
                initial_request(build_evidence()),
                self.package,
                "Check",
                Mock(),
            )
        provider.generate.assert_awaited_once()

    async def test_permission_repair_preserves_valid_edits_and_rejects_other_changes(
        self,
    ):
        grant = dict(
            text="Permission",
            classification="supported",
            source_references=["source-id"],
            permission=dict(
                role="Reviewer", action="inspect", scope="x" * 241, rule_id="R1"
            ),
        )
        raw = dict(
            edits=[
                dict(
                    heading="Rules",
                    old_text=None,
                    statement=statement("Untouched edit").model_dump(),
                ),
                dict(heading="Rules", old_text=None, statement=grant),
            ]
        )

        for changes in (
            dict(scope="assigned records"),
            dict(scope="all", action="delete"),
        ):
            with self.subTest(changes=changes):
                calls = []

                async def generate(req, calls=calls, changes=changes):
                    calls.append(req)
                    if len(calls) == 1:
                        parse_response(json.dumps(raw), PackageRevision)
                    if len(calls) == 2:
                        self.assertIs(req.response_schema, PermissionCorrections)
                        self.assertNotIn("Untouched edit", str(req.messages))
                        self.assertNotIn("Keep existing rule", str(req.messages))
                        row = {"index": 0, **changes}
                        return _agent_result(
                            req.response_schema(corrections=[row]), "fix"
                        )
                    self.assertIs(req.response_schema, PackageRevision)
                    raise ProviderUnavailableError("provider_timeout")

                validated = []
                request = replace(initial_request(build_evidence()), messages=())
                future = revise_package(
                    SimpleNamespace(generate=generate),
                    request,
                    self.package,
                    "Correct grants",
                    validated.append,
                )
                if "action" in changes:
                    with self.assertRaises(ProviderUnavailableError):
                        await future
                    self.assertFalse(validated)
                    self.assertEqual(len(calls), 3)
                    continue
                result = await future
                self.assertEqual(len(calls), 2)
                self.assertEqual(len(validated), 1)
                rows = result.output.sections[0].statements
                self.assertEqual(rows[-2].text, "Untouched edit")
                self.assertEqual(
                    rows[-1].permission.model_dump(), grant["permission"] | changes
                )
                self.assertEqual(rows[-1].source_references, grant["source_references"])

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
        response = PermissionCorrections(corrections=[{"index": 0, "action": "view"}])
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

    @patch.object(gemini_config, "GEMINI_REVIEW_THINKING_LEVEL", "medium")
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
        bad = {
            "corrections": [
                {"path": "sections[0].statements[0]", "sources": [0]},
                {"path": "sections[0].statements[1]", "sources": ["invalid"]},
            ]
        }
        with self.assertRaises(StructuredResponseError) as rejected:
            parse_response(json.dumps(bad), CitationCorrections)
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(self.package, "draft"),
            rejected.exception,
            ProviderUnavailableError("provider_timeout"),
            _agent_result(
                CitationCorrections(
                    corrections=[dict(path="sections[0].statements[1]", sources=[0])]
                ),
                "repair",
            ),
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
            gemini_config.GEMINI_DESIGN_THINKING_LEVEL,
        )
        for call in provider.generate.await_args_list[2:]:
            request = call.args[0]
            self.assertEqual(
                request.thinking_level, gemini_config.GEMINI_DESIGN_THINKING_LEVEL
            )
            self.assertIs(request.response_schema, CitationCorrections)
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
        edits = [dict(path=f"sections[0].statements[{i}]", sources=[0]) for i in (1, 2)]
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(self.package, "draft"),
            _agent_result(CitationCorrections(corrections=edits), "patch"),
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
        self.assertIs(correction.response_schema, CitationCorrections)
        prompt = correction.messages[-1].text
        self.assertNotIn(rows[0].text, prompt)
        self.assertIn("statements[1]", prompt)
        self.assertIn("statements[2]", prompt)
        self.assertEqual(result.output.sections[0].statements[0], rows[0])
        self.assertEqual(markdown.split("## Source register")[0].count("[source 1]"), 3)

    @patch.object(agent_run_config, "AIAE_CORRECTION_ATTEMPTS", 1)
    async def test_partial_final_correction_keeps_only_verified_targets(self):
        src = AISource(uuid4(), "Brief", "source_document", "text/plain", "Rules")
        sources = SourceContext(
            uuid4(), "test", (src.artifact_id,), (src,), (), (), None, ()
        )
        rows = self.package.sections[0].statements
        rows.extend([statement("Private"), statement("Accepted")])
        rows[-1].source_references = [str(src.artifact_id)]
        answer = Message(id=uuid4(), body="Approved")
        request = ContextPackageService._provider_request(sources, (answer,))
        patch = CitationCorrections(
            corrections=[
                dict(path=f"sections[0].statements[{index}]", sources=indices)
                for index, indices in [
                    (0, [1, 1]),
                    (1, [0]),
                    (1, [1]),
                    (2, [-1]),
                    (3, [1]),
                    (99, [0]),
                ]
            ]
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(self.package, "draft"),
            _agent_result(patch, "patch"),
        ]
        save = AsyncMock()
        with (
            self.assertLogs(
                "core.v1.services.context.context_package_service", level="WARNING"
            ) as logs,
            self.assertRaises(ContextStatementError) as caught,
        ):
            await ContextPackageService._request_markdown(
                provider, request, sources, (answer,), save_draft=save
            )
        self.assertEqual(provider.generate.await_count, 2)
        self.assertEqual(set(caught.exception.issues), {(0, 1), (0, 2)})
        self.assertNotIn("Private", caught.exception.message + str(logs.output))
        self.assertIn("partial correction", str(logs.output))
        save.assert_awaited_once()
        self.assertTrue(save.await_args.kwargs["pending"])
        saved = save.await_args.args[0].output.sections[0].statements
        self.assertEqual(saved[0].source_references, [str(answer.id)])
        self.assertEqual(saved[1:], rows[1:])

    async def test_grant_repair_requires_a_verified_need_then_rechecks_citations(self):
        text = "R1: Managers view their cases."
        src = AISource(uuid4(), "Rules", "source_document", "text/plain", text)
        sources = SourceContext(
            uuid4(), "test", (src.artifact_id,), (src,), (), (), None, ()
        )
        request = ContextPackageService._provider_request(sources, ())
        ref = str(src.artifact_id)
        grant = ContextPackageStatementOutput(
            text="Permission",
            classification="supported",
            source_references=[ref],
            permission=ContextPermission(
                role="Managers", action="view", scope="their cases", rule_id="R1"
            ),
        )
        self.package.sections[0].statements[0] = grant

        def fix(quote):
            return _agent_result(
                StatementCorrections(
                    corrections=[
                        dict(
                            path="sections[0].statements[0]",
                            statement=grant,
                            need=dict(
                                identifier="R1",
                                kind="need",
                                source_reference=ref,
                                quote=quote,
                            ),
                        )
                    ]
                ),
                "repair",
            )

        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(self.package, "draft"),
            fix("R1: Invented."),
            fix(text),
            _agent_result(
                CitationCorrections(
                    corrections=[dict(path="sections[0].statements[1]", sources=[0])]
                ),
                "citations",
            ),
        ]
        result, _ = await ContextPackageService._request_markdown(
            provider, request, sources, ()
        )
        calls = [c.args[0] for c in provider.generate.await_args_list]
        self.assertIs(calls[1].response_schema, StatementCorrections)
        self.assertNotEqual(calls[1].messages, calls[2].messages)
        self.assertIs(calls[3].response_schema, CitationCorrections)
        self.assertEqual(result.output.source_inventory[0].quote, text)
        self.assertEqual(result.output.sections[0].statements[0], grant)
        self.assertFalse(self.package.source_inventory)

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
        row.source_references = ["AB123456", "@" + str(answer.id)]
        self.assertEqual(expand(raw, sources, (answer,), ()).output, result.output)
        row.source_references = ["ab123456"]
        named = replace(source, artifact_id=uuid4(), display_name="AB123456")
        collision = replace(sources, sources=(source, named))
        ambiguous = expand(raw, collision, (), ()).output.sections[0].statements[0]
        with self.assertRaises(ProviderUnavailableError):
            ContextPackageService._render_statement(ambiguous, collision, ())
        conflict = Message(id=second, body="Other")
        self.assertEqual(
            expand(raw, sources, (conflict,), ())
            .output.sections[0]
            .statements[0]
            .source_references,
            [""],
        )
        row.source_references = ["@ab123456", "@" + str(answer.id)[:8]]
        for other in ((), (Message(id=second, body="Other"),)):
            ambiguous = expand(raw, sources, other, ()).output.sections[0].statements[0]
            with self.assertRaises(ProviderUnavailableError):
                ContextPackageService._render_statement(ambiguous, sources, other)

    async def test_short_ids_skip_repair_only_after_exact_quote_validation(self):
        text = "R1: Keep this rule"
        source = AISource(uuid4(), "Rules", "source_document", "text/plain", text)
        sources = SourceContext(
            uuid4(), "test", (source.artifact_id,), (source,), (), (), None, ()
        )
        request = ContextPackageService._provider_request(sources, ())
        ref = str(source.artifact_id)
        row = statement(text)
        row.source_references = [ref[:8]]
        self.package.sections[0].statements = [row]
        self.package.source_inventory = [
            SourceInventoryItem(
                identifier="R1", kind="need", source_reference=ref[:8], quote=text
            )
        ]
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(self.package, "draft")
        result, _ = await ContextPackageService._request_markdown(
            provider, request, sources, ()
        )
        provider.generate.assert_awaited_once()
        self.assertEqual(result.output.source_inventory[0].source_reference, ref)
        self.assertEqual(
            result.output.sections[0].statements[0].source_references, [ref]
        )
        result.output.source_inventory[0] = result.output.source_inventory[
            0
        ].model_copy(update={"quote": "R1: Invented quote"})
        with self.assertRaises(InvalidInventoryEvidence):
            _validate_traceability(request, result.output)

    async def test_an_invented_grant_is_retracted_without_an_owner_question(self):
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
        rejected = PermissionReview(
            decisions=[
                dict(
                    grant_id="GRANT1",
                    status="unsupported",
                    evidence=[],
                    reason="The draft invented deletion rights.",
                )
            ]
        )
        patch_result = PackageRevision(
            edits=[
                StatementEdit(heading="Rules", old_text=rows[1].text, statement=None)
            ]
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(self.package, "draft"),
            _agent_result(rejected, "access"),
            _agent_result(patch_result, "patch"),
        ]
        coverage = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Rule",
                    candidate_location="Rules",
                    status="covered",
                    explanation="Source covered.",
                )
            ],
            findings=[],
            decision_checks=[],
        )
        with patch(
            "core.v1.services.context.context_package_service.review_artifact",
            return_value=_agent_result(coverage, "coverage"),
        ):
            result, markdown = await ContextPackageService._generate_markdown(
                provider, sources, sources, (), permission_scope="clarify"
            )
        self.assertEqual(provider.generate.await_count, 3)
        self.assertEqual(result.output.sections[0].statements, rows[:1])
        self.assertIn(
            "invented deletion", provider.generate.await_args.args[0].messages[-1].text
        )
        self.assertNotIn("delete", markdown)
        self.assertEqual(rows[1].classification, "supported")

    def test_context_review_level_escalates_uncertain_or_complex_drafts(self):
        source = AISource(uuid4(), "Brief", "source_document", "text/plain", "Rules")
        answer = AIMessage("user", "Default to Low", ("Which priority?",))
        request = replace(
            initial_request(build_evidence()), messages=(answer,), sources=(source,)
        )
        self.assertEqual(
            _review_level(request, self.package, has_cases=False),
            gemini_config.GEMINI_DESIGN_THINKING_LEVEL,
        )
        initial = replace(
            request,
            messages=(),
            sources=(source, replace(source, artifact_id=uuid4(), content="x" * 20000)),
        )
        self.assertEqual(
            _review_level(initial, self.package, has_cases=False),
            gemini_config.GEMINI_DESIGN_THINKING_LEVEL,
        )
        for escalated in (
            replace(initial, recovery=True),
            replace(initial, messages=(answer,)),
            replace(
                initial,
                sources=(
                    *initial.sources,
                    replace(source, artifact_id=uuid4(), content="y" * 16000),
                ),
            ),
        ):
            self.assertEqual(
                _review_level(escalated, self.package, has_cases=False),
                gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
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
            _review_level(initial, self.package, has_cases=False),
            gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        )
        self.assertEqual(
            _review_level(request, self.package, has_cases=False),
            gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        )

    async def test_mostly_verbatim_review_keeps_evidence_and_escalates_retries(self):
        facts = [
            f"Verify the entire record for workflow {i} before saving."
            for i in range(24)
        ]
        source = AISource(
            uuid4(), "Rules", "source_document", "text/plain", "\n".join(facts)
        )
        sample = AISource(uuid4(), "Example", "data_sample", "text/csv", "id\n1")
        request = replace(
            initial_request(build_evidence()),
            messages=(),
            sources=(source, sample),
            thinking_level="low",
        )
        package = PackageDraft(
            sections=[
                DraftSection(heading="History", retain=list(range(1, 25)), blocks=[])
            ]
        ).expand({}, number_passages(request.sources)[1])
        package.sections[0].statements.append(
            ContextPackageStatementOutput(
                text="Who can archive a record?",
                classification="open_item",
                source_references=[str(source.artifact_id)],
            )
        )
        provider = AsyncMock()
        storage = MemoryArtifactStorage()

        async def generate(req):
            payload = json.loads(req.sources[-1].content)
            rows = payload["sections"][0]["statements"]
            lines = [i for i in rows if isinstance(i, int)]
            if provider.generate.await_count == 1:
                lines.pop()
            return _agent_result(
                req.response_schema(
                    confirmed_lines=lines,
                    matches=[
                        dict(ref=r["ref"], evidence="Unspecified in rules")
                        for r in rows
                        if isinstance(r, dict)
                    ],
                    gaps=[],
                    decision_checks=[],
                ),
                "review",
            )

        provider.generate.side_effect = generate

        async def run(req=request, cases=False):
            return await _audit_coverage(
                provider, req, package, [], None, storage, has_cases=cases
            )

        with (
            patch.object(gemini_config, "GEMINI_THINKING_LEVEL", "low"),
            patch.object(gemini_config, "GEMINI_REVIEW_THINKING_LEVEL", "medium"),
        ):
            with self.assertLogs(
                "core.v1.services.agents.runtime.quality_review", "WARNING"
            ):
                result = await run()
            self.assertEqual(len(result.output.coverage), 25)
            first, retry = [c.args[0] for c in provider.generate.await_args_list]
            self.assertEqual(first.thinking_level, "low")
            self.assertEqual(retry.thinking_level, "medium")
            self.assertEqual(first.sources, retry.sources)
            self.assertTrue(retry.recovery)
            await run()
            self.assertEqual(provider.generate.await_count, 2)
            # The same text in a design request keeps its stronger review.
            await run(replace(request, thinking_level="medium"))
            self.assertEqual(
                provider.generate.await_args.args[0].thinking_level, "medium"
            )
            with patch.object(gemini_config, "GEMINI_REVIEW_THINKING_LEVEL", "high"):
                await run()
                self.assertEqual(
                    provider.generate.await_args.args[0].thinking_level, "high"
                )
            # A medium review may reuse the matching medium proof on these inputs.
            await run(cases=True)
            self.assertEqual(provider.generate.await_count, 4)
            for variant in (
                replace(request, messages=(AIMessage("user", "Owner decision"),)),
                replace(
                    request,
                    sources=(source, replace(sample, category="source_document")),
                ),
                replace(request, recovery=True, prompt_version="recovery"),
            ):
                await run(variant)
                self.assertEqual(
                    provider.generate.await_args.args[0].thinking_level, "medium"
                )
            statements = package.sections[0].statements
            original = statements[-1]
            for change in ({"classification": "assumption"}, {"source_references": []}):
                statements[-1] = original.model_copy(update=change)
                await run()
                self.assertEqual(
                    provider.generate.await_args.args[0].thinking_level, "medium"
                )
            statements[-1] = original
            for row in statements[:4]:
                row.text += " Verify the actor."
            await run()
            self.assertEqual(
                provider.generate.await_args.args[0].thinking_level, "medium"
            )

    async def test_later_reviews_keep_all_prior_findings_and_current_candidate(self):
        service = "core.v1.services.context.context_package_service"
        preview = SimpleNamespace(starters={}, offer=Mock(), finish=Mock())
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
            patch(service + ".acceptance_cases", return_value={"T01": "Example"}),
            patch(service + ".present_case_ids", return_value={"T01"}),
            patch.object(ContextPackageService, "_context_notes", return_value=()),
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
                (SimpleNamespace(body="Approved scope"),),
                progress.append,
                preview=preview,
            )
        self.assertEqual(preview.finish.call_count, 2)
        # A rejected decision-bearing table must never buy a speculative plan.
        self.assertEqual(preview.offer.call_count, 1)
        self.assertTrue(preview.offer.call_args.kwargs["hold_writers"])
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

    def test_case_inventory_verifies_meaning_selected_by_draft(self):
        source = AISource(
            uuid4(),
            "brief.txt",
            "source_document",
            "text/plain",
            "Case ID|Customer\nQ-101|Ada\n"
            "Row 3\t仕様\t試験名\t結果\nRow 4\t再試行\t再送/二\t一件のみ\n"
            "Escenario verde: solo se envía una vez.\n"
            "Regla v.2: guardar los resultados.\n",
        )
        items = [
            SourceInventoryItem(
                source_reference=str(source.artifact_id),
                kind=kind,
                identifier=identifier,
                quote=quote,
            )
            for kind, identifier, quote in (
                ("case", "再送/二", "Row 4\t再試行\t再送/二\t一件のみ"),
                ("case", "Escenario verde", "Escenario verde: solo se envía una vez."),
                ("need", "v.2", "Regla v.2: guardar los resultados."),
            )
        ]
        self.assertEqual(acceptance_cases((source,)), {})
        cases = acceptance_cases((source,), items)
        self.assertEqual(list(cases), ["再送/二", "Escenario verde"])
        self.assertIn("Row 4", cases["再送/二"])
        self.package.sections[0].statements = [
            statement("再送/二：一件のみ"),
            statement("Mentioned Escenario verde"),
            statement("Escenario verdeextra: ignore"),
        ]
        self.assertEqual(present_case_ids(self.package, cases), {"再送/二"})
        for change in (
            {"source_reference": str(uuid4())},
            {"quote": "再送/二: not present"},
            {"identifier": "invented"},
        ):
            with (
                self.subTest(change=change),
                self.assertRaises(ProviderUnavailableError),
            ):
                acceptance_cases((source,), [items[0].model_copy(update=change)])

    async def test_revision_recovers_only_exact_unambiguous_spreadsheet_rows(self):
        from core.v1.services.context.source_inventory import restore_table_rows

        cells = "T-01\tPending\t0.40\tKeep the receipt."
        source = AISource(
            uuid4(), "cases.xlsx", "data_sample", "text/plain", "Row 5\t" + cells
        )
        request = ContextPackageService._provider_request(
            SimpleNamespace(sources=(source,)), ()
        )
        label = SourceInventoryItem(
            source_reference=str(source.artifact_id),
            kind="case",
            identifier="T-01",
            quote=cells.replace("\t", " "),
        )
        update = PackageRevision(
            source_inventory=[label],
            edits=[
                StatementEdit(
                    heading=self.package.sections[0].heading,
                    old_text=None,
                    statement=statement("T-01 Keep the receipt."),
                )
            ],
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(update, "patch")
        result = await revise_package(
            provider,
            request,
            self.package,
            "add the case",
            lambda r: _validate_traceability(request, r.output),
        )
        provider.generate.assert_awaited_once()
        self.assertEqual(result.output.source_inventory[-1].quote, cells)
        self.assertNotEqual(label.quote, cells)
        blanks = cells.replace("Pending\t", "Pending\t\t\t")
        fixed = restore_table_rows(
            (replace(source, content="Row 5\t" + blanks),), [label], [0]
        )
        self.assertEqual(fixed[0].quote, blanks)
        ambiguous = replace(source, content=source.content + "\nRow 6\t" + blanks)
        self.assertIsNone(restore_table_rows((ambiguous,), [label], [0]))
        for other in (
            replace(source, content=source.content + "\nRow 6\t" + cells),
            replace(source, content=source.content.replace("0.40", "0.41")),
            replace(source, content=source.content.replace("receipt.", "receipt!")),
            replace(source, artifact_id=uuid4()),
            replace(source, display_name="text.md"),
        ):
            self.assertIsNone(restore_table_rows((other,), [label], [0]))

    async def test_invalid_inventory_repairs_only_the_rejected_citations(self):
        source = AISource(
            uuid4(), "brief", "source", "text/plain", "A/1: keep existing rule"
        )
        context = SimpleNamespace(sources=(source,))
        request = ContextPackageService._provider_request(context, ())
        item = SourceInventoryItem(
            source_reference=str(source.artifact_id),
            identifier="A/1",
            kind="need",
            quote=source.content,
        )
        self.package.sections[0].statements = [
            ContextPackageStatementOutput(
                text=source.content,
                classification="supported",
                source_references=[str(source.artifact_id)],
            )
        ]
        self.package.source_inventory = [item]
        rejected = self.package.model_copy(
            update={
                "source_inventory": [
                    item.model_copy(update={"quote": "A/1: replace existing rule"})
                ]
            }
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(rejected, "invalid"),
            _agent_result(InventoryCorrection(source_inventory=[item]), "corrected"),
        ]
        result, markdown = await ContextPackageService._request_markdown(
            provider, request, context, ()
        )
        self.assertEqual(result.output.source_inventory, [item])
        self.assertNotIn("source_inventory", markdown)
        self.assertEqual(provider.generate.await_count, 2)
        self.assertTrue(provider.generate.await_args.args[0].recovery)
        sent = provider.generate.await_args.args[0]
        self.assertIs(sent.response_schema, InventoryCorrection)
        self.assertEqual(sent.sources, request.sources)
        self.assertEqual(
            json.loads(sent.messages[0].text),
            [rejected.source_inventory[0].model_dump()],
        )
        self.assertIs(result.output.sections, rejected.sections)
        self.assertNotEqual(rejected.source_inventory[0].quote, item.quote)

        # An earlier schema retry must not consume the focused quote repair.
        provider.generate.reset_mock()
        provider.generate.side_effect = [
            StructuredResponseError(ContextPackageOutput, "schema", "Invalid draft"),
            _agent_result(rejected, "valid-schema"),
            _agent_result(InventoryCorrection(source_inventory=[item]), "corrected"),
        ]
        result, _ = await ContextPackageService._request_markdown(
            provider, request, context, ()
        )
        self.assertIs(
            provider.generate.await_args.args[0].response_schema, InventoryCorrection
        )
        self.assertIs(result.output.sections, rejected.sections)
        self.assertEqual(result.output.source_inventory, [item])

        for invalid in (
            item.model_copy(update={"identifier": "A"}),
            item.model_copy(update={"kind": "case"}),
            item.model_copy(update={"quote": "A/1: invented quote"}),
        ):
            with self.subTest(invalid=invalid):
                provider.generate.reset_mock()
                provider.generate.side_effect = [
                    _agent_result(rejected, "invalid"),
                    _agent_result(
                        InventoryCorrection(source_inventory=[invalid]), "bad"
                    ),
                    _agent_result(self.package, "new-draft"),
                ]
                restored, _ = await ContextPackageService._request_markdown(
                    provider, request, context, ()
                )
                self.assertEqual(restored.output, self.package)
                self.assertIs(
                    provider.generate.await_args.args[0].response_schema,
                    ContextPackageOutput,
                )
        added = item.model_copy(update={"identifier": "A"})
        refreshed = apply_revision(
            result.output, PackageRefresh(edits=[], source_inventory=[added])
        )
        self.assertEqual(refreshed.source_inventory, [item, added])
        self.assertEqual(result.output.source_inventory, [item])

    async def test_retract_only_invalid_labels_and_repair_other_quotes_in_place(self):
        source = AISource(
            uuid4(),
            "brief",
            "source",
            "text/plain",
            "R1: Keep existing rule\nR2: Correct this rule\nR3: Preserve history",
        )
        context = SimpleNamespace(sources=(source,))
        request = ContextPackageService._provider_request(context, ())
        valid = [
            SourceInventoryItem(
                source_reference=str(source.artifact_id),
                identifier=text.split(":")[0],
                kind="need",
                quote=text,
            )
            for text in source.content.splitlines()
        ]
        rows = self.package.sections[0].statements
        for row in rows:
            row.source_references = [str(source.artifact_id)]
        first, middle, last = valid
        self.package.source_inventory = [
            first,
            first.model_copy(update={"identifier": "Heading"}),
            middle.model_copy(update={"quote": "R2: incorrect"}),
            last,
            last.model_copy(update={"identifier": "Checklist"}),
        ]
        before = self.package.model_copy(deep=True)
        correction = InventoryCorrection(
            source_inventory=[middle],
            non_identifiers=[
                dict(position=2, identifier="Checklist", reason="Reference only"),
                dict(position=0, identifier="Heading", reason="Section title"),
            ],
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(self.package, "draft"),
            _agent_result(correction, "repair"),
        ]
        result, _ = await ContextPackageService._request_markdown(
            provider, request, context, ()
        )
        self.assertEqual(provider.generate.await_count, 2)
        sent = provider.generate.await_args.args[0]
        self.assertIs(sent.response_schema, InventoryCorrection)
        self.assertEqual(
            [r["identifier"] for r in json.loads(sent.messages[0].text)],
            ["Heading", "R2", "Checklist"],
        )
        self.assertEqual(result.output.source_inventory, valid)
        self.assertIs(result.output.sections, self.package.sections)
        self.assertEqual(self.package, before)

    async def test_retractions_must_match_rejected_positions_and_identifiers(self):
        source = AISource(uuid4(), "brief", "source", "text/plain", "R1: Keep")
        context = SimpleNamespace(sources=(source,))
        request = ContextPackageService._provider_request(context, ())
        valid = SourceInventoryItem(
            source_reference=str(source.artifact_id),
            identifier="R1",
            kind="need",
            quote=source.content,
        )
        invalid = valid.model_copy(update={"identifier": "Title"})
        self.package.source_inventory = [valid, invalid]
        label = dict(position=0, identifier="Title", reason="Section heading")
        for labels, replacements in (
            ([], []),
            ([dict(label, position=1)], []),
            ([dict(label, identifier="R1")], []),
            ([label, label], []),
            ([label], [invalid]),
        ):
            with self.subTest(labels=labels, replacements=replacements):
                provider = AsyncMock()
                provider.generate.return_value = _agent_result(
                    InventoryCorrection(
                        non_identifiers=labels, source_inventory=replacements
                    ),
                    "bad",
                )
                with self.assertRaises(InvalidInventoryEvidence):
                    await repair_inventory(
                        provider,
                        request,
                        _agent_result(self.package, "draft"),
                        InvalidInventoryEvidence([1]),
                    )
                self.assertEqual(self.package.source_inventory, [valid, invalid])

    async def test_missing_case_and_requirement_are_bound_in_one_reviewed_edit(self):
        source = AISource(
            uuid4(),
            "brief",
            "source",
            "text/plain",
            "Rule.A: Retain history\nTrial.B: Restart and verify history",
        )
        context = SourceContext(
            uuid4(), "test", (source.artifact_id,), (source,), (), (), None, ()
        )
        rows = self.package.sections[0].statements
        rows.clear()
        edits = []
        for kind, text in zip(
            ("need", "case"), source.content.splitlines(), strict=True
        ):
            identifier, fact = text.split(": ")
            self.package.source_inventory.append(
                SourceInventoryItem(
                    source_reference=str(source.artifact_id),
                    identifier=identifier,
                    kind=kind,
                    quote=text,
                )
            )
            row = statement(fact)
            row.source_references = [str(source.artifact_id)]
            rows.append(row)
            edits.append(
                StatementEdit(
                    heading="Rules",
                    old_text=fact,
                    statement=row.model_copy(update={"text": text}),
                )
            )
        before = self.package.model_copy(deep=True)
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(self.package, "draft"),
            _agent_result(PackageRevision(edits=edits), "edit"),
        ]
        with patch(
            "core.v1.services.context.context_package_service.review_artifact",
            return_value=_agent_result(self.package, "review"),
        ) as audit:
            result, markdown = await ContextPackageService._generate_markdown(
                provider, context, context, ()
            )
        self.assertEqual(provider.generate.await_count, 2)
        request = provider.generate.await_args.args[0]
        self.assertIs(request.response_schema, PackageRevision)
        for line in source.content.splitlines():
            self.assertIn(line, request.messages[-1].text)
            self.assertEqual(markdown.count(line), 1)
        self.assertIn(before.statement_json(), request.messages[-1].text)
        self.assertEqual(result.output.source_inventory, before.source_inventory)
        self.assertEqual(len(result.output.sections[0].statements), 2)
        self.assertEqual(self.package, before)
        audit.assert_awaited_once()
        self.assertEqual(audit.await_args.args[2], result.output)
        self.assertTrue(audit.await_args.kwargs["require_candidate_quotes"])

    async def test_binding_rejects_wrong_case_owner_or_unrelated_changes(self):
        source = AISource(uuid4(), "brief", "source", "text/plain", "C9: Test read")
        context = SimpleNamespace(sources=(source,))
        request = ContextPackageService._provider_request(context, ())
        item = SourceInventoryItem(
            source_reference=str(source.artifact_id),
            identifier="C9",
            kind="case",
            quote=source.content,
        )
        self.package.source_inventory = [item]
        case = StatementEdit(
            heading="Rules", old_text=None, statement=statement(item.quote)
        )
        grant = ContextPackageStatementOutput(
            text="Permission",
            classification="supported",
            source_references=[str(source.artifact_id)],
            permission=ContextPermission(
                role="Operator", action="read", scope="own cases", rule_id="C9"
            ),
        )
        unrelated = StatementEdit(
            heading="Rules", old_text="Keep existing rule", statement=None
        )
        cases = {"C9": item.quote}
        for name, invalid in (
            (
                "inventory",
                PackageRevision(
                    edits=[case],
                    source_inventory=[item.model_copy(update={"kind": "need"})],
                ),
            ),
            (
                "grant as case",
                PackageRevision(edits=[case.model_copy(update={"statement": grant})]),
            ),
            ("delete", PackageRevision(edits=[case, unrelated])),
            (
                "rewrite",
                PackageRevision(
                    edits=[
                        case,
                        unrelated.model_copy(
                            update={"statement": statement("Changed")}
                        ),
                    ]
                ),
            ),
        ):
            with self.subTest(change=name):
                provider = AsyncMock()
                provider.generate.side_effect = [
                    _agent_result(invalid, name),
                    _agent_result(PackageRevision(edits=[case]), "verified"),
                ]
                result = await ContextPackageService._bind_inventory(
                    provider,
                    request,
                    self.package,
                    cases,
                    cases,
                    set(cases),
                    lambda result: result.output.statement_json(),
                )
                self.assertEqual(provider.generate.await_count, 2)
                self.assertEqual(result.output.source_inventory, [item])
                self.assertEqual(present_case_ids(result.output, cases), set(cases))
                self.assertEqual(
                    result.output.sections[0].statements[:-1],
                    self.package.sections[0].statements,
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
        self.package.source_inventory = [
            SourceInventoryItem(
                source_reference=str(source.artifact_id),
                kind="case",
                identifier=key,
                quote=f"{key}\tTest passes.",
            )
            for key in sorted(ids)
        ]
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
            self.assertEqual(present_case_ids(package, ids), ids)
            self.assertEqual(package.source_inventory, self.package.source_inventory)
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
        self.assertIn("AC-001", draft.await_args.args[1].sources[0].content)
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
