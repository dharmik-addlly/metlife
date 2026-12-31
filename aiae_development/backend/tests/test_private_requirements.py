"""Speculation must stay private, bounded and revocable until approval."""

import asyncio
from dataclasses import replace
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.agents.runtime.preparation import (
    ContextPreview,
    PrivateDrafts,
    SpareCapacity,
    preview_context,
    private_drafts,
    take_prepared_requirements,
)
from core.v1.services.agents.runtime.progress import report_progress
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.context.context_approval_service import ContextApprovalService
from core.v1.services.context.context_evidence import GroundingRecord
from core.v1.services.context.context_records import (
    OwnerReview,
    read_context_record,
    save_context_record,
)
from core.v1.services.context.source_context_builder import SourceContext
from core.v1.services.lifecycle.evidence_service import review_note
from core.v1.services.requirements import generation_service as gen
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import requirements_result
from utils.v1.enum import ArtifactClassification, MessageSenderType


class PrivateRequirementsTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.key = (uuid4(), uuid4(), uuid4())
        self.preview = ContextPreview(
            self.key,
            uuid4(),
            uuid4(),
            ArtifactClassification.INTERNAL,
            (AIMessage("user", "Recorded decision."),),
        )
        self.text = (
            "# Context Package\n\n## Scope\n\n- **Supported:** Verified evidence.\n"
        )
        self.result = requirements_result(self.preview.artifact_id)
        self.compose = AsyncMock(return_value=self.result)
        self.group = await self.enterAsyncContext(asyncio.TaskGroup())
        self.pool = PrivateDrafts(self.group, self.compose)
        self.enterContext(private_drafts.set(self.pool))
        self.enterContext(
            patch.object(gen.gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 8)
        )
        self.enterContext(
            patch.object(gen.agent_run_config, "AIAE_AGENT_TOKEN_LIMIT", None)
        )

    def start(self):
        self.preview.offer(self.text)
        return self.pool.jobs[self.key].package.evidence

    async def take(self, evidence):
        return await take_prepared_requirements(
            self.key[0], self.key[2], evidence, "requirement_baseline"
        )

    async def owner_edit(self, *, proof="Show the warning.", cited=True):
        self.storage = MemoryArtifactStorage()
        note = GroundingRecord(
            uuid4(),
            1,
            "Warn staff about overlapping appointments.",
            MessageSenderType.USER,
        )
        citation = f"[Conversation note | {note.id}]"
        reference = citation if cited else f"[Rules | {uuid4()}]"
        self.text = (
            "# Context Package\n\n## Scope\n\n"
            f"- **Supported:** Show the warning. {reference}\n"
            f"\n## Source register\n\n- Project note: {citation}"
        )
        path = "/sections/0/statements/0/text"
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="CONTEXT-CHANGE",
                    candidate_location=path,
                    candidate_quote=proof,
                    explanation="The change is present.",
                    status="covered",
                )
            ],
            findings=[],
            decision_checks=[],
        )
        sources = SourceContext(
            self.key[1], "verified", (), (), (), (), self.preview.classification, ()
        )
        await save_context_record(
            self.storage,
            self.preview.artifact_id,
            self.text,
            sources,
            (),
            (note,),
            (),
            review,
            owner_review=OwnerReview(
                feedback_id=note.id, changed_paths=[path], removed=[]
            ),
        )
        evidence = self.start()
        self.preview.finish(self.text)
        message = SimpleNamespace(id=note.id, body=note.body, revision_scope=None)
        self.message = message
        return replace(
            evidence,
            object_id=uuid4(),
            fingerprint="full-approval",
            review_messages=(review_note(message, None),),
        )

    async def test_verified_context_change_joins_private_draft_with_full_approval(self):
        async def wait_for_approval(package):
            await package.approval.wait()
            return self.result

        self.compose.side_effect = wait_for_approval
        approved = await self.owner_edit()
        provider = AsyncMock()
        with (
            patch.object(
                gen.ArtifactEvidenceService, "load", AsyncMock(return_value=approved)
            ),
            patch.object(gen.ExecutionService, "start", AsyncMock()) as start,
            patch.object(gen.GeneratedArtifactService, "stage_markdown", AsyncMock()),
            patch.object(gen.ArtifactPersistence, "persist", AsyncMock()) as persist,
        ):
            async with asyncio.timeout(2):
                await gen.RequirementsGenerationService.generate_requirements(
                    None,
                    None,
                    self.key[0],
                    self.key[2],
                    provider,
                    self.storage,
                    uuid4(),
                )
        self.assertEqual(start.await_args.kwargs["input_hash"], approved.fingerprint)
        self.assertIs(persist.await_args.args[4], approved)
        provider.generate.assert_not_awaited()
        self.assertFalse(self.pool.jobs)

    async def test_verified_change_uses_same_inputs_on_another_worker(self):
        approved = await self.owner_edit()
        with private_drafts.set(None):
            inputs = await gen.initial_requirements_inputs(
                None, self.storage, self.key[2], approved
            )
            self.assertEqual(inputs.review_messages, ())
            self.assertTrue(self.pool.jobs[self.key].package.matches(inputs))
        self.assertIsNotNone(await self.take(inputs))

    async def test_legacy_note_needs_original_context_input_fingerprint(self):
        approved = await self.owner_edit()
        record = await read_context_record(
            self.storage, approved.artifact_id, self.text
        )
        record.owner_review.review_message_sha256 = None
        self.message.conversation_id = self.key[2]
        conversation = SimpleNamespace(
            system_id=self.key[0], system_version_id=self.key[1]
        )
        artifact = SimpleNamespace(
            system_id=self.key[0], introduced_in_version_id=self.key[1]
        )
        session = AsyncMock()
        session.get.side_effect = [self.message, conversation, artifact] * 2
        with (
            patch(
                "core.v1.services.requirements.generation_service.read_context_record",
                return_value=record,
            ),
            patch.object(
                ContextApprovalService,
                "require_fresh_evidence",
                side_effect=[gen.ConflictError("Input changed"), None],
            ) as verify,
        ):
            for expected in (approved.review_messages, ()):
                inputs = await gen.initial_requirements_inputs(
                    session, self.storage, self.key[2], approved
                )
                self.assertEqual(inputs.review_messages, expected)
        self.assertEqual(verify.await_count, 2)
        self.assertTrue(verify.await_args.kwargs["at_generation"])

    async def test_partial_change_proof_keeps_the_review_comment(self):
        approved = await self.owner_edit()
        record = await read_context_record(
            self.storage, approved.artifact_id, approved.source.content
        )
        record.owner_review.changed_paths.append("/sections/0/statements/1/text")
        content = approved.source.content.replace(
            "## Source register",
            "- **Supported:** Show the time.\n\n## Source register",
        )
        self.assertFalse(gen._reviewed_change(record, content))

    async def test_unverified_change_keeps_the_review_comment(self):
        approved = await self.owner_edit()
        note = approved.review_messages[0]
        for altered in (
            replace(
                approved, review_messages=(replace(note, text=note.text + " More."),)
            ),
            replace(
                approved, review_messages=(note, AIMessage("user", "Another note."))
            ),
            replace(approved, prior=object()),
            replace(approved, checksum_sha256="changed"),
            await self.owner_edit(proof="An unrelated quote."),
            await self.owner_edit(cited=False),
        ):
            inputs = await gen.initial_requirements_inputs(
                None, self.storage, self.key[2], altered
            )
            self.assertIs(inputs, altered)
        self.assertIsNone(await self.take(inputs))

    async def test_committed_identical_inputs_reuse_once_after_authorized_load(self):
        evidence = self.start()
        self.start()
        await asyncio.sleep(0)
        self.compose.assert_awaited_once()
        self.assertIsNone(await self.take(evidence))
        self.preview.finish(self.text)
        approved = replace(evidence, object_id=uuid4(), fingerprint="verified")
        provider = AsyncMock()
        with (
            patch.object(
                gen.ArtifactEvidenceService, "load", AsyncMock(return_value=approved)
            ) as load,
            patch.object(gen.ExecutionService, "start", AsyncMock()),
            patch.object(gen.GeneratedArtifactService, "stage_markdown", AsyncMock()),
            patch.object(gen.ArtifactPersistence, "persist", AsyncMock()) as persist,
        ):
            await gen.RequirementsGenerationService.generate_requirements(
                None,
                None,
                self.key[0],
                self.key[2],
                provider,
                MemoryArtifactStorage(),
                uuid4(),
            )
        load.assert_awaited_once()
        provider.generate.assert_not_awaited()
        persist.assert_awaited_once()
        saved = persist.await_args.kwargs["result"]
        self.assertEqual(saved.output, self.result.output)
        self.assertEqual(saved.input_token_count, 0)
        self.assertEqual(saved.output_token_count, 0)
        self.assertIsNone(await self.take(evidence))

    async def test_changed_evidence_answers_scope_and_prior_require_fresh_review(self):
        e = self.start()
        for other in (
            replace(e, source=replace(e.source, content=e.source.content + "new")),
            replace(e, artifact_id=uuid4()),
            replace(e, checksum_sha256="other"),
            replace(e, review_messages=e.decision_messages),
            replace(e, decision_messages=()),
            replace(e, prior=object()),
            replace(e, revalidate_prior=True),
        ):
            self.start()
            self.preview.finish(self.text)
            self.assertIsNone(await self.take(other))
            self.assertFalse(self.pool.jobs)

    async def test_active_work_is_shared_with_immediate_approval(self):
        ready = asyncio.Event()

        async def work(_):
            await ready.wait()
            return self.result

        self.compose.side_effect = work
        e = self.start()
        self.preview.finish(self.text)
        task = asyncio.create_task(self.take(e))
        await asyncio.sleep(0)
        self.assertFalse(task.done())
        ready.set()
        self.assertEqual(await task, self.result)
        self.compose.assert_awaited_once()

    async def test_second_join_cannot_take_or_cancel_an_approved_private_draft(self):
        release = asyncio.Event()

        async def work(_):
            await release.wait()
            return self.result

        self.compose.side_effect = work
        evidence = self.start()
        self.preview.finish(self.text)
        item = self.pool.jobs[self.key]
        owner = asyncio.create_task(self.pool.take(self.key, evidence, lambda _: None))
        await item.package.approval.wait()
        stale = replace(evidence, checksum_sha256="stale")
        self.assertIsNone(await self.take(stale))
        self.assertIsNone(await self.take(evidence))
        release.set()
        self.assertEqual(await owner, self.result)
        self.assertIsNone(await self.take(evidence))

    async def test_only_matching_approval_gets_current_and_new_milestones(self):
        waiting = asyncio.Event()
        joined = asyncio.Event()
        done = asyncio.Event()
        messages = []

        async def background(package):
            for step in ("drafting", "reviewing_scope"):
                report_progress(
                    package.milestone, stage="requirements", step=step, message=step
                )
            report_progress(
                package.milestone,
                stage="requirements",
                step="draft_ready",
                message="private",
                draft_checkpoint="private-reference",
            )
            waiting.set()
            await joined.wait()
            report_progress(
                package.milestone,
                stage="requirements",
                step="checking",
                message="checking",
            )
            await done.wait()
            return self.result

        def forward(event):
            messages.append(event["step"])
            (joined if len(messages) == 1 else done).set()

        self.compose.side_effect = background
        evidence = self.start()
        await waiting.wait()
        self.assertIsNone(await self.pool.take(self.key, evidence, forward))
        self.assertFalse(messages)
        self.preview.finish(self.text)
        result = await asyncio.wait_for(self.pool.take(self.key, evidence, forward), 2)
        self.assertEqual(result, self.result)
        self.assertEqual(messages, ["reviewing_scope", "checking"])

    async def test_joined_failure_reaches_worker_without_second_draft(self):
        from utils.v1.errors import ProviderUnavailableError

        async def fail(package):
            await package.approval.wait()
            raise ProviderUnavailableError("provider_invalid_response")

        self.compose.side_effect = fail
        evidence = self.start()
        self.preview.finish(self.text)
        with self.assertRaises(ProviderUnavailableError):
            await self.take(evidence)
        self.compose.assert_awaited_once()
        self.assertFalse(self.pool.jobs)

    async def test_fallback_reuses_only_matching_approved_work(self):
        evidence = self.start()
        self.preview.finish()
        other = replace(evidence, object_id=uuid4(), fingerprint="new-object")
        keys = []

        async def observe(*args, **kwargs):
            keys.append(kwargs["checkpoint_scope"])
            raise LookupError

        with patch.object(gen, "generate_stories", observe):
            for current in (
                evidence,
                other,
                replace(other, decision_messages=()),
                replace(other, artifact_id=uuid4()),
            ):
                with self.assertRaises(LookupError):
                    await gen.RequirementsGenerationService._compose(
                        self.key[0],
                        self.key[2],
                        AsyncMock(),
                        MemoryArtifactStorage(),
                        uuid4(),
                        current,
                        gen.REQUIREMENTS_SPEC,
                        None,
                    )
        self.assertEqual(keys[0], keys[1])
        self.assertEqual(len(set(keys)), 3)

    async def test_failure_rejection_and_replacement_discard_work(self):
        self.compose.side_effect = ValueError("invalid")
        e = self.start()
        self.preview.finish(self.text)
        self.assertIsNone(await self.take(e))
        self.start()
        self.preview.finish("different")
        self.assertFalse(self.pool.jobs)
        self.start()
        self.preview.finish()
        self.assertFalse(self.pool.jobs)

    async def test_restart_uses_private_candidate_only_for_exact_approved_evidence(
        self,
    ):
        """Simulate a lost worker after review and before the publication commit."""
        from tests.test_story_patch_review import proof, verdict

        evidence = self.start()
        self.preview.finish(self.text)
        storage = MemoryArtifactStorage()
        provider = AsyncMock()
        approved = replace(evidence, object_id=uuid4(), fingerprint="approved")

        async def compose(current):
            return await gen.RequirementsGenerationService._compose(
                self.key[0],
                self.key[2],
                provider,
                storage,
                uuid4(),
                current,
                gen.REQUIREMENTS_SPEC,
            )

        with (
            patch.object(gen, "generate_stories", return_value=self.result) as writer,
            patch.object(
                gen,
                "review_artifact",
                return_value=verdict(
                    proof(
                        "REQ-001",
                        "/requirements/0/description",
                        self.result.output.requirements[0].description,
                    )
                ),
            ) as review,
        ):
            _, _, key, checkpoint = await compose(evidence)
            self.assertTrue(checkpoint["verified"])
            _, recovered, restored, _ = await compose(approved)
            self.assertEqual(restored, key)
            self.assertEqual(recovered.output, self.result.output)
            writer.assert_awaited_once()
            review.assert_awaited_once()
            await compose(replace(approved, decision_messages=()))
            self.assertEqual(writer.await_count, 2)
            self.assertEqual(review.await_count, 2)

    async def test_unsuccessful_preparation_releases_slot_without_approval(self):
        self.compose.return_value = None
        self.start()
        await self.pool.jobs[self.key].task
        await asyncio.sleep(0)
        self.assertFalse(self.pool.jobs)

    async def test_open_items_assumptions_and_capped_runs_do_not_start(self):
        for tag in ("Assumption", "Open item"):
            self.preview.offer(self.text + f"- **{tag}:** Pending.")
        with patch.object(gen.agent_run_config, "AIAE_AGENT_TOKEN_LIMIT", 1000):
            self.assertIsNone(
                await preview_context(
                    None, *self.key, uuid4(), self.preview.classification
                )
            )
        self.assertFalse(self.pool.jobs)

    async def test_matching_approval_restores_full_concurrency_for_new_calls(self):
        shared = asyncio.Semaphore(8)
        spare = SpareCapacity(shared, 8)
        six = asyncio.Event()
        eight = asyncio.Event()
        finish = asyncio.Event()
        active = 0

        async def call():
            nonlocal active
            async with spare:
                active += 1
                if active == 6:
                    six.set()
                if active == 8:
                    eight.set()
                await finish.wait()
                active -= 1

        async def prepare(_):
            async with asyncio.TaskGroup() as group:
                for _ in range(6):
                    group.create_task(call())
                await self.pool.jobs[self.key].package.approval.wait()
                for _ in range(4):
                    group.create_task(call())
            return self.result

        self.compose.side_effect = prepare
        evidence = self.start()
        self.preview.finish(self.text)
        await asyncio.wait_for(six.wait(), 2)
        self.assertTrue(spare.private.locked())
        approval = asyncio.create_task(self.take(evidence))
        await asyncio.wait_for(eight.wait(), 2)
        self.assertEqual(active, 8)
        self.assertTrue(shared.locked())
        finish.set()
        self.assertEqual(await approval, self.result)
        self.assertFalse(spare._reserved)

    async def test_two_review_slots_remain_available_and_all_calls_share_limit(self):
        shared = asyncio.Semaphore(8)
        spare = SpareCapacity(shared, 8)
        ready = asyncio.Event()
        finish = asyncio.Event()
        active = 0

        async def call():
            nonlocal active
            async with spare:
                active += 1
                if active == 6:
                    ready.set()
                await finish.wait()
                active -= 1

        async with asyncio.TaskGroup() as group:
            for _ in range(15):
                group.create_task(call())
            await asyncio.wait_for(ready.wait(), 2)
            async with shared, shared:
                self.assertTrue(shared.locked())
                self.assertEqual(active, 6)
                finish.set()
        self.assertEqual(active, 0)

    async def test_table_plan_waits_for_matching_approval_before_fanout(self):
        from core.v1.services.agents.runtime.preparation import preparing_package
        from core.v1.services.requirements.story_generation import (
            StoryPlan,
            generate_stories,
        )
        from tests.test_story_generation import StoryGenerationTests, StoryProvider

        planned = asyncio.Event()
        providers = []

        async def compose(package):
            self.assertIs(preparing_package.get(), package)
            request = replace(
                StoryGenerationTests().request(), sources=(package.evidence.source,)
            )
            provider = StoryProvider()
            providers.append(provider)
            generate = provider.generate

            async def track(sent):
                result = await generate(sent)
                if sent.response_schema is StoryPlan:
                    self.assertIn("View a receipt", sent.messages[-1].text)
                    planned.set()
                else:
                    self.assertTrue(package.approval.is_set())
                    self.assertNotIn("View a receipt", str(sent.messages))
                return result

            provider.generate = track
            return await generate_stories(provider, request, baseline_review=True)

        self.pool.compose = compose
        for outcome in ("revised", "changed_answers", "approved"):
            planned.clear()
            self.preview.offer(
                self.text,
                stories=(("History", "View a receipt", "Retry keeps receipt."),),
                hold_writers=True,
            )
            pending = self.pool.jobs[self.key]
            await asyncio.wait_for(planned.wait(), 2)
            self.assertEqual(len(providers[-1].requests), 1)
            self.preview.finish(
                self.text + "changed" if outcome == "revised" else self.text
            )
            # Saving a Context version for review is not a decision to approve.
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            self.assertEqual(len(providers[-1].requests), 1)
            evidence = pending.package.evidence
            if outcome == "approved":
                result = await self.take(evidence)
                self.assertEqual(len(result.output.requirements), 2)
                self.assertEqual(
                    sum(r.response_schema is StoryPlan for r in providers[-1].requests),
                    1,
                )
            else:
                if outcome == "changed_answers":
                    self.assertIsNone(
                        await self.take(replace(evidence, decision_messages=()))
                    )
                await asyncio.gather(pending.task, return_exceptions=True)
                self.assertTrue(pending.task.cancelled())
                self.assertEqual(len(providers[-1].requests), 1)
