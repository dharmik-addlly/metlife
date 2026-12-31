"""Exercise private evidence reuse without a database or a provider."""

import asyncio
import hashlib
import json
import unittest.mock
from dataclasses import replace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.context.context_evidence import GroundingRecord
from core.v1.services.context.context_records import (
    read_clarification_record,
    read_context_record,
    replacement_anchors,
    reuse_complete_documents,
    revision_inventory,
    save_clarification_record,
    save_context_record,
    stable_rule_ids,
)
from core.v1.services.context.early_draft import (
    EarlyDrafts,
    early_drafts,
    start_early_draft,
    start_empty_batch_draft,
)
from core.v1.services.context.large_source_evidence import LargeSourceEvidence
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceContextBuilder,
    SourceObjectIdentity,
)
from core.v1.services.context.source_extractors import label_untrusted_text
from core.v1.services.context.source_inventory import PreparedSource
from model.api.v1.context_source import ClarificationQuestionResponse
from model.database.v1 import Message
from tests.agent_stream_fakes import MemoryArtifactStorage
from utils.v1.enum import ArtifactClassification, MessageSenderType, QuestionAnswerMode
from utils.v1.errors import ProviderUnavailableError


class ContextRecordTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.storage = MemoryArtifactStorage()
        self.artifact_id = uuid4()
        self.rule = "Cancel open requests and preserve receipts."
        doc = self.rule + "\n\nApproval required.\nApproval required."
        self.source = AISource(
            uuid4(),
            "rules.txt",
            "business_requirements",
            "text/plain",
            label_untrusted_text(doc),
        )
        self.ref = str(self.source.artifact_id)
        self.storage.values["raw"] = doc.encode()
        self.identity = SourceObjectIdentity(
            self.source.artifact_id,
            uuid4(),
            hashlib.sha256(doc.encode()).hexdigest(),
            "raw",
            len(doc.encode()),
            ".txt",
        )
        self.context = SourceContext(
            uuid4(),
            "verified",
            (self.source.artifact_id,),
            (self.source,),
            (),
            (),
            ArtifactClassification.INTERNAL,
            (self.identity,),
        )
        self.deferred = replace(
            self.context, sources=(replace(self.source, content=""),)
        )
        self.question = ClarificationQuestionResponse(
            id=uuid4(),
            question="Who may cancel?",
            topic="Access",
            reason="Scope",
            answer_mode=QuestionAnswerMode.FREE_TEXT,
            source_references=[self.ref],
            is_required=True,
        )
        self.answer = Message(
            id=uuid4(),
            body="Owner only.",
            answer_not_sure=False,
            reply_to_message_id=self.question.id,
        )
        self.grounding = GroundingRecord(
            self.answer.id,
            1,
            self.answer.body,
            MessageSenderType.USER,
            self.question.question,
        )
        self.md = (
            "# Context Package\n\n## Procedure\n\n"
            f"- **Supported:** {self.rule} [source 1]\n"
            "- **Supported:** Permission · Owner · Cancel · Own records [source 2]\n"
            "- **Assumption:** Approval required. [source 1]\n"
            "- **Open item:** Who may override?\n\n## Source register\n\n"
            f"- Source: [source 1] [rules.txt | {self.ref}]\n"
            f"- Formal answer: [source 2] [Conversation answer | {self.answer.id}]"
        )

    async def test_empty_batch_draft_cannot_survive_questions_or_changed_sources(self):
        key = uuid4(), self.context.system_version_id, uuid4()
        started = asyncio.Event()

        async def compose(brief):
            started.set()
            await asyncio.Event().wait()

        async with asyncio.TaskGroup() as tasks:
            pool = EarlyDrafts(tasks, compose, 2, self.storage)
            with (
                early_drafts.set(pool),
                patch(
                    "core.v1.services.context.early_draft._eligible", return_value=True
                ),
            ):
                start_empty_batch_draft(key, uuid4(), self.context)
                brief, task, _ = pool.jobs[key]
                await asyncio.wait_for(started.wait(), 2)
                pool.discard(key)
                await asyncio.gather(task, return_exceptions=True)
                self.assertTrue(task.cancelled())
                self.assertFalse(pool.jobs)
                start_empty_batch_draft(key, uuid4(), self.context)
                brief, task, _ = pool.jobs[key]
                changed = replace(self.context, state_hash="changed")
                self.assertIsNone(
                    await pool.take(key, changed, {}, expected=brief.request)
                )
                await asyncio.gather(task, return_exceptions=True)
                self.assertTrue(task.cancelled())
                self.assertFalse(any("early-context" in k for k in self.storage.values))

    async def test_answer_wait_uses_only_same_version_questions_and_files(self):
        base = replace(self.source, content=self.rule * 400)
        sources = replace(self.context, sources=(base,))
        key = uuid4(), sources.system_version_id, uuid4()
        questions = {self.question.id: self.question.question}
        correlation = uuid4()
        compose = AsyncMock(return_value="draft")
        async with asyncio.TaskGroup() as tasks:
            pool = EarlyDrafts(tasks, compose, 2)
            with (
                early_drafts.set(pool),
                patch(
                    "core.v1.services.context.early_draft._eligible", return_value=True
                ),
            ):

                def start():
                    start_early_draft(key, correlation, sources, questions)

                start()
                start()
                self.assertIsNone(
                    await pool.take((uuid4(), *key[1:]), sources, questions)
                )
                self.assertEqual(await pool.take(key, sources, questions), "draft")
                compose.assert_awaited_once()
                self.assertIsNone(await pool.take(key, sources, questions))
                start()
                self.assertIsNone(
                    await pool.take(key, sources, {self.question.id: "Changed?"})
                )
                start()
                self.assertIsNone(
                    await pool.take(
                        key,
                        replace(sources, sources=(replace(base, content="Changed"),)),
                        questions,
                    )
                )
                start()
                self.assertIsNone(
                    await pool.take(
                        key, replace(sources, state_hash="changed"), questions
                    )
                )
                compose.side_effect = ValueError("malformed")
                start()
                self.assertIsNone(await pool.take(key, sources, questions))
                self.assertFalse(pool.jobs)

    async def test_restart_reuses_only_current_unpublished_draft(self):
        from tests.agent_stream_results import _package_result

        sources = replace(
            self.context, sources=(replace(self.source, content=self.rule * 400),)
        )
        key = uuid4(), sources.system_version_id, uuid4()
        questions = {self.question.id: self.question.question}
        result = _package_result("private")
        compose = AsyncMock(return_value=result)
        async with asyncio.TaskGroup() as tasks:
            pool = EarlyDrafts(tasks, compose, 2, self.storage)
            with (
                early_drafts.set(pool),
                patch(
                    "core.v1.services.context.early_draft._eligible", return_value=True
                ),
            ):
                start_early_draft(key, uuid4(), sources, questions)
                await pool.jobs[key][1]
                pool.discard(key)
                restarted = EarlyDrafts(tasks, compose, 2, self.storage)
                self.assertIsNone(
                    await restarted.take((uuid4(), *key[1:]), sources, questions)
                )
                self.assertIsNone(
                    await restarted.take(
                        key, sources, {uuid4(): self.question.question}
                    )
                )
                self.assertIsNone(
                    await restarted.take(
                        key, replace(sources, state_hash="new"), questions
                    )
                )
                checkpoint = next(
                    k
                    for k in self.storage.values
                    if k.startswith("evidence/early-context/")
                )
                original = self.storage.values[checkpoint]
                for alteration in ({"created_at": 0}, {"hash": "tampered"}):
                    self.storage.values[checkpoint] = json.dumps(
                        json.loads(original) | alteration
                    ).encode()
                    self.assertIsNone(await restarted.take(key, sources, questions))
                self.storage.values[checkpoint] = original
                saved = await restarted.take(key, sources, questions)
                self.assertEqual(saved.output, result.output)
                self.assertEqual(saved.input_token_count, 0)
                self.assertIsNone(await restarted.take(key, sources, questions))
                compose.assert_awaited_once()

    async def test_failed_provisional_schema_uses_full_format_directly(self):
        from core.v1.services.agents.runtime.schemas import ContextPackageOutput
        from core.v1.services.agents.runtime.structured_response import (
            StructuredResponseError,
        )
        from core.v1.services.context.context_package_service import (
            ContextPackageService,
        )
        from core.v1.services.context.package_draft import ProvisionalDraft
        from tests.agent_stream_results import _agent_result

        sources = replace(
            self.context, sources=(replace(self.source, content=self.rule * 400),)
        )
        draft = ContextPackageOutput(
            sections=[
                dict(
                    heading="Rules",
                    statements=[
                        dict(
                            text=self.rule,
                            classification="supported",
                            source_references=[self.ref],
                        )
                    ],
                )
            ]
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(draft, "full")
        preview = Mock(key=(uuid4(), sources.system_version_id, uuid4()), starters={})
        compose = AsyncMock(
            side_effect=StructuredResponseError(ProvisionalDraft, "schema", "Invalid")
        )
        async with asyncio.TaskGroup() as tasks:
            pool = EarlyDrafts(tasks, compose, 2)
            with (
                early_drafts.set(pool),
                patch(
                    "core.v1.services.context.early_draft._eligible", return_value=True
                ),
                patch(
                    "core.v1.services.context.context_package_service._audit_package",
                    new_callable=AsyncMock,
                ) as review,
            ):
                start_early_draft(
                    preview.key,
                    uuid4(),
                    sources,
                    {self.question.id: self.question.question},
                )
                await ContextPackageService._generate_markdown(
                    provider,
                    sources,
                    sources,
                    (self.answer,),
                    grounding=(self.grounding,),
                    preview=preview,
                )
        provider.generate.assert_awaited_once()
        self.assertIs(
            provider.generate.await_args.args[0].response_schema, ContextPackageOutput
        )
        review.assert_awaited_once()

    async def test_private_revision_joins_only_the_exact_submitted_answers(self):
        from core.v1.services.agents.runtime.schemas import ContextPackageOutput
        from core.v1.services.context.context_package_service import (
            ContextPackageService,
        )
        from tests.agent_stream_results import _agent_result
        from utils.v1.enum import MessageKind

        source = replace(self.source, content=self.rule * 400)
        sources = replace(self.context, sources=(source,))
        key = uuid4(), sources.system_version_id, uuid4()
        batch = uuid4()
        question = Message(
            id=self.question.id,
            body=self.question.question,
            message_kind=MessageKind.CLARIFICATION_QUESTION,
            question_batch_id=batch,
        )
        self.answer.message_kind = MessageKind.CLARIFICATION_ANSWER
        self.answer.question_batch_id = batch
        self.answer.sequence_no = 2
        draft = ContextPackageOutput(
            sections=[
                dict(
                    heading="Rules",
                    statements=[
                        dict(
                            text=self.rule,
                            classification="supported",
                            source_references=[self.ref],
                        )
                    ],
                )
            ]
        )
        revised = draft.model_copy(deep=True)
        revised.sections[0].statements[0].text = self.answer.body
        revised.sections[0].statements[0].source_references = [str(self.answer.id)]
        started = asyncio.Event()

        async def compose(brief):
            if brief.revision:
                started.set()
                return _agent_result(revised, "private-edit")
            return _agent_result(draft, "private-draft")

        async with asyncio.TaskGroup() as tasks:
            pool = EarlyDrafts(tasks, compose, 2)
            with (
                early_drafts.set(pool),
                patch(
                    "core.v1.services.context.early_draft._eligible", return_value=True
                ),
                patch(
                    "core.v1.services.context.context_package_service._audit_package",
                    new_callable=AsyncMock,
                ) as review,
            ):
                for changed in (False, True):
                    started.clear()
                    start_early_draft(
                        key, uuid4(), sources, {question.id: question.body}
                    )
                    self.assertTrue(
                        pool.prepare_answers(
                            key, uuid4(), sources, batch, [question, self.answer]
                        )
                    )
                    await asyncio.wait_for(started.wait(), 2)
                    provider = AsyncMock()
                    provider.generate.return_value = _agent_result(draft, "fresh")
                    if changed:
                        self.answer.body = "A different answer."
                    result, _ = await ContextPackageService._generate_markdown(
                        provider,
                        sources,
                        sources,
                        (self.answer,),
                        grounding=(self.grounding,),
                        preview=Mock(key=key, starters={}),
                    )
                    if changed:
                        self.assertNotEqual(result.output, revised)
                        provider.generate.assert_awaited()
                    else:
                        self.assertEqual(result.output, revised)
                        provider.generate.assert_not_awaited()
                self.assertEqual(review.await_count, 2)

    async def test_reply_updates_provisional_fact_before_complete_review(self):
        from core.v1.services.agents.runtime.schemas import ContextPackageOutput
        from core.v1.services.context.context_package_service import (
            ContextPackageService,
        )
        from core.v1.services.context.package_revision import PackageRevision
        from tests.agent_stream_results import _agent_result

        draft = ContextPackageOutput(
            sections=[
                dict(
                    heading="Process",
                    statements=[
                        dict(
                            text=self.rule,
                            classification="supported",
                            source_references=[self.ref],
                        )
                    ],
                )
            ]
        )
        revision = PackageRevision(
            edits=[
                dict(
                    heading="Process",
                    old_text=None,
                    statement=dict(
                        text=self.answer.body,
                        classification="supported",
                        source_references=[str(self.answer.id)],
                    ),
                )
            ]
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(revision, "patch")
        pool = AsyncMock()
        pool.take.return_value = _agent_result(draft, "private")
        preview = Mock(starters={})
        with (
            early_drafts.set(pool),
            patch(
                "core.v1.services.context.context_package_service._audit_package",
                new_callable=AsyncMock,
            ) as review,
        ):
            result, text = await ContextPackageService._generate_markdown(
                provider,
                self.context,
                self.context,
                (self.answer,),
                None,
                grounding=(self.grounding,),
                preview=preview,
            )
        self.assertEqual(provider.generate.await_count, 1)
        self.assertIs(
            provider.generate.await_args.args[0].response_schema, PackageRevision
        )
        pool.take.assert_awaited_once_with(
            preview.key,
            self.context,
            {self.question.id: self.question.question},
            starters=preview.starters,
            expected=unittest.mock.ANY,
            revised=[],
        )
        preview.offer.assert_called_once_with(text, stories=(), hold_writers=True)
        review.assert_awaited_once()
        self.assertEqual(review.await_args.args[2], result.output)
        self.assertIn(self.rule, text)
        self.assertIn(self.answer.body, text)
        self.assertEqual(len(draft.sections[0].statements), 1)

    async def index(self, quote="Cancel open requests"):
        await save_clarification_record(
            self.storage,
            self.context,
            [self.question],
            quotes={str(self.question.id): [quote]},
        )

    async def test_revising_an_unrelated_section_keeps_verified_rule_inventory(self):
        from core.v1.services.agents.runtime.schemas import SourceInventoryItem
        from core.v1.services.context.context_package_service import (
            ContextPackageService,
        )
        from core.v1.services.context.package_revision import PackageRevision
        from tests.agent_stream_results import _agent_result

        quote = "TD-01: Owners may cancel their own records."
        sources = replace(self.context, sources=(replace(self.source, content=quote),))
        prior = self.md.replace(
            "Own records [source 2]", "Own records · TD-01 [source 1]"
        )
        item = SourceInventoryItem(
            source_reference=self.ref, kind="need", identifier="TD-01", quote=quote
        )
        await save_context_record(
            self.storage, self.artifact_id, prior, sources, (), (), [item], None
        )
        change = PackageRevision(
            edits=[
                dict(
                    heading="Design",
                    old_text=None,
                    statement=dict(
                        text="Use dark backgrounds.",
                        classification="supported",
                        source_references=[str(self.answer.id)],
                    ),
                )
            ]
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(change, "edit")
        with patch(
            "core.v1.services.context.context_package_service._audit_package"
        ) as audit:
            result, text = await ContextPackageService._generate_markdown(
                provider,
                sources,
                sources,
                (self.answer,),
                prior_markdown=prior,
                prior_artifact_id=self.artifact_id,
                storage=self.storage,
            )
        provider.generate.assert_awaited_once()
        audit.assert_awaited_once()
        self.assertEqual(result.output.source_inventory, [item])
        self.assertIn("Use dark backgrounds.", text)
        for modified, evidence in ((prior + "\n", sources), (prior, self.context)):
            self.assertEqual(
                await revision_inventory(
                    self.storage, self.artifact_id, modified, evidence
                ),
                [],
            )

    async def publish(self, review=None):
        await save_context_record(
            self.storage,
            self.artifact_id,
            self.md,
            self.context,
            [self.answer],
            [self.grounding],
            [],
            review,
        )
        return await read_context_record(self.storage, self.artifact_id, self.md)

    def test_ids_bind_text_classification_and_resolved_source(self):
        ids = stable_rule_ids(self.md)
        self.assertEqual(len(ids), 4)
        self.assertTrue(all(0 < n < 2**53 for n in ids.values()))
        moved = self.md.replace(
            "## Procedure", "## Other\n\n- **Open item:** New?\n\n## Policy"
        )
        moved = moved.replace("source 1", "source 12")
        self.assertEqual(
            set(ids.values()) - set(stable_rule_ids(moved).values()), set()
        )
        for changed in (
            self.md.replace("Cancel open requests", "Suspend open requests"),
            self.md.replace("Supported", "Assumption", 1),
            self.md.replace(self.ref, str(uuid4())),
        ):
            self.assertNotEqual(ids[5], stable_rule_ids(changed)[5])
        two = (
            self.md.replace("Approval required.", self.rule)
            .replace("Assumption", "Supported")
            .replace(self.rule + " [source 1]", self.rule + " [source 2]", 1)
        )
        self.assertNotEqual(stable_rule_ids(two)[5], stable_rule_ids(two)[7])
        self.assertEqual(
            stable_rule_ids(two.replace("[source 2]", "[source 1]", 1)), {}
        )
        self.assertEqual(
            stable_rule_ids(self.md.replace("[source 1]", "[source 8]", 1)), {}
        )
        self.assertEqual(stable_rule_ids("Legacy text."), {})

    async def test_exact_sources_answers_permissions_and_review_round_trip(self):
        await self.index()
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    status="covered",
                    evidence=self.rule,
                    candidate_location="Procedure",
                    candidate_quote=self.rule,
                    explanation="The cancellation and retention clauses match.",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        record = await self.publish(review)
        self.assertEqual(record.review, review)
        self.assertEqual(record.objects[self.ref], str(self.identity.object_id))
        self.assertEqual(len(record.rules), 4)
        first, grant, duplicate, unresolved = record.rules
        self.assertEqual(first.text, self.rule)
        self.assertEqual(record.passages[0].text, self.rule)
        self.assertEqual(first.passage_ids, [record.passages[0].id])
        self.assertEqual(record.questions[0].passage_ids, first.passage_ids)
        self.assertEqual(grant.permission.scope, "Own records")
        self.assertEqual(grant.decision_ids, [str(self.answer.id)])
        self.assertEqual(record.decisions[0].rule_ids, [grant.id])
        self.assertEqual(record.decisions[0].question, self.question.question)
        self.assertEqual(record.decisions[0].answer, self.answer.body)
        self.assertFalse(record.decisions[0].uncertain)
        self.assertEqual(duplicate.passage_ids, [])
        self.assertEqual(unresolved.classification, "open_item")
        self.assertIsNone(await read_context_record(self.storage, uuid4(), self.md))
        self.assertIsNone(
            await read_context_record(self.storage, self.artifact_id, self.md + "\n")
        )

    async def test_worksheet_link_requires_original_complete_unique_row(self):
        from core.v1.services.agents.runtime.schemas import SourceInventoryItem

        row = "A01\tSubmit form\tOne record"
        text = "Worksheet: Checks\nRow 2\t" + row
        self.md = self.md.replace(
            self.rule, "A01: Action: Submit form · Expected: One record"
        )
        item = SourceInventoryItem(
            source_reference=self.ref, kind="case", identifier="A01", quote=row
        )
        for data, linked in ((text, True), (text + "\nRow 3\t" + row, False)):
            source = replace(self.source, content=data, display_name="test.xlsx")
            context = replace(self.context, sources=(source,))
            await save_context_record(
                self.storage, self.artifact_id, self.md, context, [], [], [item], None
            )
            record = await read_context_record(self.storage, self.artifact_id, self.md)
            self.assertEqual(bool(record.rules[0].passage_ids), linked)
            if linked:
                self.assertEqual(record.passages[0].row, 2)

    async def test_direct_intake_keeps_formal_decisions_without_an_index(self):
        self.answer.answer_not_sure = True
        self.answer.body = "Not sure"
        record = await self.publish()
        self.assertEqual(record.questions, [])
        self.assertTrue(record.decisions[0].uncertain)
        self.assertEqual(record.decisions[0].question, self.question.question)
        self.assertTrue(record.rules[0].passage_ids)

    async def test_selectors_must_resolve_to_unique_lines(self):
        for quote in ("Approval required.", "Missing.", "", "Cancel open requests\n"):
            await self.index(quote)
            record = await read_clarification_record(self.storage, self.context)
            self.assertEqual(record.questions[0].passage_ids, [])
            self.assertEqual(len(set(p.id for p in record.passages)), 3)
        self.question.source_references.append(str(uuid4()))
        await self.index()
        record = await read_clarification_record(self.storage, self.context)
        self.assertEqual(record.questions[0].passage_ids, [])

    async def test_reuse_binds_exact_selection_and_prepared_text(self):
        await self.index()
        restored = await reuse_complete_documents(self.storage, self.deferred, 10000)
        self.assertEqual(restored, self.context)
        self.assertIsNone(
            await reuse_complete_documents(self.storage, self.deferred, 12)
        )
        for changed in (
            replace(self.context, system_version_id=uuid4()),
            replace(self.context, state_hash="changed"),
            replace(self.context, classification=ArtifactClassification.RESTRICTED),
            replace(self.context, selected_artifact_ids=()),
            replace(self.context, sources=(replace(self.source, content="changed"),)),
            replace(
                self.context, sources=(replace(self.source, display_name="new.txt"),)
            ),
            replace(
                self.context,
                object_identities=(replace(self.identity, object_id=uuid4()),),
            ),
            replace(
                self.context,
                object_identities=(replace(self.identity, checksum_sha256="b" * 64),),
            ),
        ):
            self.assertIsNone(await read_clarification_record(self.storage, changed))

    async def test_skip_only_extraction_and_keep_source_checksum_check(self):
        await self.index()
        provider = AsyncMock()
        with patch.object(
            SourceContextBuilder, "materialize_deferred_source"
        ) as extract:
            for purpose in ("clarification", "context_package"):
                actual = await LargeSourceEvidence.prepare(
                    self.deferred, provider, self.storage, purpose=purpose
                )
                self.assertEqual(actual, self.context)
            self.storage.values["raw"] = b"!" + self.storage.values["raw"][1:]
            with self.assertRaises(ProviderUnavailableError):
                await LargeSourceEvidence.prepare(self.deferred, provider, self.storage)
            extract.assert_not_called()
            provider.generate.assert_not_awaited()

    async def test_replacement_rebinds_unique_rules_and_reopens_changed_sections(self):
        from core.v1.services.context.package_revision import saved_package

        ref = f"[old.md | {self.ref}]"
        self.md = (
            "# Context Package\n\n## Routing\n\n"
            + f"- **Supported:** {self.rule} {ref}\n"
            + f"\n## Retention\n\n- **Supported:** Retain 8 days. {ref}\n"
            + f"\n## Source register\n\n- Source: {ref}"
        )
        record = await self.publish()
        new = uuid4()
        updated = replace(
            self.context,
            selected_artifact_ids=(new,),
            sources=(
                replace(
                    self.source,
                    artifact_id=new,
                    content=self.rule + "\nRetain 12 days.",
                ),
            ),
            object_identities=(
                replace(self.identity, artifact_id=new, object_id=uuid4()),
            ),
        )
        base = saved_package(self.md)
        view = replacement_anchors(
            record, base, updated, self.source.artifact_id, (self.answer,)
        )
        self.assertEqual(base.sections[0].statements[0].source_references, [str(new)])
        self.assertEqual(view.sections[0].statements, [])
        self.assertEqual(view.sections[1].statements, base.sections[1].statements)
        self.assertIsNone(
            replacement_anchors(record, base, updated, uuid4(), (self.answer,))
        )
        self.assertIsNone(
            replacement_anchors(record, base, updated, self.source.artifact_id, ())
        )

    async def test_individual_extractions_survive_a_new_source_selection(self):
        from core.v1.services.context.source_context_builder import SourceContextBuilder
        from core.v1.services.context.source_extractors import extract_source

        raw = b"name,code\nA,001\n"
        identity = replace(
            self.identity,
            object_id=uuid4(),
            object_key="new-sheet",
            size_bytes=len(raw),
            checksum_sha256=hashlib.sha256(raw).hexdigest(),
            extension=".csv",
        )
        self.storage.values[identity.object_key] = raw
        source = replace(
            self.source,
            display_name="input.csv",
            media_type="text/csv",
            category="data_sample",
            content="",
        )
        with patch(
            "core.v1.services.context.source_context_builder.extract_source",
            wraps=extract_source,
        ) as extract:
            samples = {}
            first = await SourceContextBuilder.materialize_deferred_source(
                source, identity, self.storage, samples=samples
            )
            later = {}
            second = await SourceContextBuilder.materialize_deferred_source(
                source, identity, self.storage, samples=later
            )
        self.assertEqual(extract.call_count, 1)
        self.assertEqual(first, second)
        self.assertEqual(samples, later)
        self.assertIn("001", second.content)

    async def test_digest_never_substitutes_for_original_text(self):
        prepared = PreparedSource(
            self.source.artifact_id,
            self.source.display_name,
            self.source.category,
            self.source.media_type,
            "Generated summary.",
            passages=(self.rule,),
        )
        context = replace(self.context, sources=(prepared,))
        await save_clarification_record(self.storage, context, [])
        record = await read_clarification_record(self.storage, context)
        self.assertEqual([p.text for p in record.passages], [self.rule])
        self.assertIsNone(record.passages[0].line)
        self.assertIsNone(
            await reuse_complete_documents(self.storage, self.deferred, 10000)
        )
        self.assertIsNone(await read_clarification_record(self.storage, self.context))

    async def test_sheet_row_and_pdf_page_are_preserved(self):
        for name, text, expected in (
            ("a.xlsx", "Worksheet: Rules\nRow 8\tCancel", ("Rules", 8, None)),
            ("b.pdf", "Page 3\nCancel", (None, None, 3)),
        ):
            context = replace(
                self.context,
                sources=(replace(self.source, display_name=name, content=text),),
            )
            await save_clarification_record(self.storage, context, [])
            record = await read_clarification_record(self.storage, context)
            p = record.passages[-1]
            self.assertEqual((p.sheet, p.row, p.page), expected)

    async def test_corrupt_or_unavailable_optional_cache_has_no_effect(self):
        await self.index()
        await self.publish()
        for k, v in self.storage.values.items():
            if "context-records" in k:
                altered = json.loads(v)
                altered["record"]["passages"][0]["text"] = "Changed"
                self.storage.values[k] = json.dumps(altered).encode()
        self.assertIsNone(await read_clarification_record(self.storage, self.context))
        self.assertIsNone(
            await read_context_record(self.storage, self.artifact_id, self.md)
        )
        with (
            patch.object(self.storage, "save", side_effect=OSError("offline")),
            patch.object(self.storage, "stream", side_effect=OSError("offline")),
        ):
            await self.index()
            self.assertIsNone(await self.publish())
