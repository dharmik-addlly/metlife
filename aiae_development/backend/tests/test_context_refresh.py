"""Exercise Context sync from uploads and saved Conversation changes."""

from io import BytesIO
from unittest.mock import AsyncMock, Mock, patch
from uuid import UUID, uuid4

from fastapi import UploadFile
from sqlalchemy import select
from starlette.datastructures import Headers

from core.v1.api.agents.lifecycle_api import router as lifecycle_router
from core.v1.services.agents.jobs.queue import AgentRunQueue
from core.v1.services.agents.jobs.worker import AgentRunWorker
from core.v1.services.source.artifact_service import ArtifactService
from model.database.v1 import AgentRun, Approval, Artifact, Message
from tests.agent_stream_fakes import parse_sse
from tests.agent_stream_results import (
    LifecycleProvider,
    _package_result,
    requirements_result,
)
from tests.requirements_lifecycle_fixture import RequirementsLifecycleCase
from utils.v1.enum import ArtifactClassification, LifecycleStage, RoleKey


class ContextRefreshTests(RequirementsLifecycleCase):
    async def start_from_approved_requirements(self):
        package_id = await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        event = self._event_data(
            self.requirements_started_response, "requirements_completed"
        )
        requirements_id = UUID(event["requirement_baseline_artifact_id"])
        response = await self.decide(
            event["conversation_id"], "decide_requirements", requirements_id
        )
        self.assertEqual(parse_sse(response.text)[-1][0], "waiting_for_data_sources")
        self.app.include_router(lifecycle_router, prefix="/systems")
        return package_id, requirements_id

    async def upload(
        self, filename: str, content: bytes, *, replaces=None, classification=None
    ):
        return await ArtifactService.upload(
            self.session,
            self.principal,
            self.system.id,
            UploadFile(
                BytesIO(content),
                filename=filename,
                headers=Headers({"content-type": "text/markdown"}),
            ),
            "general_document",
            None,
            classification,
            uuid4(),
            self.storage,
            replaces_artifact_id=replaces,
        )

    async def test_upload_queues_review_and_only_approval_updates_downstream(self):
        original, old_requirements = await self.start_from_approved_requirements()
        project = f"/systems/{self.system.id}"
        impact = (
            await self.client.get(f"{project}/lifecycle/impact/{original}")
        ).json()
        self.assertEqual(
            [item["artifact_id"] for item in impact], [str(old_requirements)]
        )
        document = await self.upload(
            "new-rules.md", b"# Contact rules\nRecord consent."
        )
        queued = await AgentRunQueue.claim(self.session, "fixture", 60)
        self.assertEqual(queued.id, document.context_refresh_run_id)
        self.provider = LifecycleProvider([_package_result("after upload")])
        worker = AgentRunWorker(
            Mock(),
            self.graph,
            Mock(),
            self.storage,
            worker_id="fixture",
            lease_seconds=60,
            poll_seconds=1,
        )
        with (
            patch.object(worker, "_record_event", AsyncMock()) as record,
            patch.object(worker, "_complete", AsyncMock()) as complete,
        ):
            await worker.execute_claimed(
                self.session, queued, self.principal, self.provider
            )
        complete.assert_awaited_once_with(queued.id, waiting=True)
        created = next(
            data
            for _, name, data in (item.args for item in record.await_args_list)
            if name == "context_package_completed"
        )
        self.assertEqual(str(queued.conversation_id), created["conversation_id"])
        refreshed = UUID(created["context_package_artifact_id"])
        self.assertNotEqual(refreshed, original)
        self.assertTrue(
            any(
                source.artifact_id == document.id
                for request in self.provider.requests
                for source in request.sources
            )
        )
        prior = await self.session.scalar(
            select(Approval).where(
                Approval.subject_id == old_requirements,
                Approval.superseded_by_id.is_(None),
            )
        )
        self.assertEqual(prior.status, "approved")
        self.assertIsNone(prior.invalidated_at)
        await self.session.refresh(queued)
        queued.status = "waiting_human"
        await self.session.commit()
        duplicate = await self.upload("copy.md", b"# Contact rules\nRecord consent.")
        self.assertIsNotNone(duplicate.context_refresh_run_id)
        self.assertIsNone(await AgentRunQueue.claim(self.session, "fixture", 60))

        self.provider = LifecycleProvider([requirements_result(refreshed)])
        accepted = await self.client.post(
            f"{project}/agent-stream",
            json={
                "action": "decide_context_package",
                "conversation_id": created["conversation_id"],
                "package_artifact_id": str(refreshed),
                "decision": "approve",
            },
        )
        new_req = self._event_data(accepted, "requirements_completed")
        await self.session.refresh(prior)
        self.assertEqual(prior.status, "approved")
        self.assertIsNotNone(prior.invalidated_at)
        self.assertNotEqual(
            new_req["requirement_baseline_artifact_id"], str(old_requirements)
        )
        history = (
            await self.client.get(f"{project}/lifecycle/context_package/versions")
        ).json()
        self.assertEqual(
            [item["artifact_id"] for item in history], [str(refreshed), str(original)]
        )
        self.assertEqual(history[0]["based_on_artifact_id"], str(original))
        await self.decide(
            new_req["conversation_id"],
            "decide_requirements",
            new_req["requirement_baseline_artifact_id"],
        )

        queued_again = await AgentRunQueue.claim(self.session, "fixture", 60)
        self.assertEqual(queued_again.id, duplicate.context_refresh_run_id)
        self.provider = LifecycleProvider([])
        unchanged = await self.client.post(
            f"{project}/agent-stream", json=queued_again.request_payload
        )
        self.assertEqual(
            parse_sse(unchanged.text)[-1][0],
            "context_refresh_unchanged",
            unchanged.text,
        )
        self.assertEqual(self.provider.requests, [])

    async def test_replacement_selects_only_new_source_and_other_active_documents(self):
        from core.v1.services.context.refresh import prepare_refresh
        from model.api.v1.context import RefreshContextAction

        old = await self.upload(
            "policy.md",
            b"Retain records for 10 days.",
            classification=ArtifactClassification.CONFIDENTIAL,
        )
        shared = await self.upload("roles.md", b"Only the owner may export.")
        await self.start_from_approved_requirements()
        revised = await self.upload(
            "policy-v2.md", b"Retain records for 20 days.", replaces=old.id
        )
        self.assertEqual(revised.classification, old.classification)
        queued = await self.session.get(AgentRun, revised.context_refresh_run_id)
        selection = await prepare_refresh(
            self.session,
            self.principal,
            self.system.id,
            RefreshContextAction.model_validate(queued.request_payload),
        )
        self.assertIn(revised.id, selection.artifact_ids)
        self.assertIn(shared.id, selection.artifact_ids)
        self.assertNotIn(old.id, selection.artifact_ids)
        self.assertIsNotNone(await self.session.get(Artifact, old.id))
        await self.session.commit()
        self.provider = LifecycleProvider([_package_result("replacement")])
        updated = await self.client.post(
            f"/systems/{self.system.id}/agent-stream", json=queued.request_payload
        )
        created = self._event_data(updated, "context_package_completed")
        self.provider = LifecycleProvider(
            [requirements_result(UUID(created["context_package_artifact_id"]))]
        )
        accepted = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "decide_context_package",
                "conversation_id": created["conversation_id"],
                "package_artifact_id": created["context_package_artifact_id"],
                "decision": "approve",
            },
        )
        self._event_data(accepted, "requirements_completed")
        from core.v1.services.lifecycle.artifact_decision_service import (
            _refresh_source_selection,
        )

        current = await _refresh_source_selection(
            self.session, self.system.id, self.system.working_version_id
        )
        self.assertEqual(set(current), set(selection.artifact_ids))
        listing = await ArtifactService.list_visible(
            self.session, self.principal, self.system.id, limit=100, offset=0
        )
        statuses = {s.id: s.superseded for s in listing.items}
        self.assertTrue(statuses[old.id])
        self.assertFalse(statuses[revised.id])
        from core.v1.services.context.source_context_builder import SourceContextBuilder

        context = await SourceContextBuilder().load_fingerprint_state(
            self.session, self.system.id, self.system.working_version_id, None
        )
        self.assertNotIn(old.id, context.selected_artifact_ids)
        self.assertIn(revised.id, context.selected_artifact_ids)

    async def test_last_source_cannot_be_removed(self):
        from utils.v1.errors import ConflictError

        only = await self.upload("only.md", b"One approved source.")
        await self.start_from_approved_requirements()
        with self.assertRaisesRegex(ConflictError, "last Context source"):
            await ArtifactService.remove(
                self.session, self.principal, self.system.id, only.id, uuid4()
            )

    async def test_unused_upload_is_removed_without_new_context_review(self):
        await self.start_from_approved_requirements()
        unused = await self.upload("unselected.md", b"Unselected document.")
        run = await self.session.get(AgentRun, unused.context_refresh_run_id)
        run.status = "cancelled"
        await self.session.commit()
        result = await ArtifactService.remove(
            self.session, self.principal, self.system.id, unused.id, uuid4()
        )
        self.assertIsNone(result.context_refresh_run_id)
        listing = await ArtifactService.list_visible(
            self.session, self.principal, self.system.id, limit=100, offset=0
        )
        self.assertNotIn(unused.id, {item.id for item in listing.items})

    async def test_failed_removal_can_be_retried(self):
        obsolete = await self.upload("obsolete.md", b"Old record.")
        await self.upload("retained.md", b"Retain this record.")
        await self.start_from_approved_requirements()

        async def remove():
            return await ArtifactService.remove(
                self.session, self.principal, self.system.id, obsolete.id, uuid4()
            )

        first = await remove()
        run = await self.session.get(AgentRun, first.context_refresh_run_id)
        run.status = "failed"
        await self.session.commit()
        listing = await ArtifactService.list_visible(
            self.session, self.principal, self.system.id, limit=100, offset=0
        )
        self.assertFalse(
            next(s for s in listing.items if s.id == obsolete.id).removal_pending
        )
        second = await remove()
        self.assertNotEqual(first.context_refresh_run_id, second.context_refresh_run_id)
        listing = await ArtifactService.list_visible(
            self.session, self.principal, self.system.id, limit=100, offset=0
        )
        self.assertTrue(
            next(s for s in listing.items if s.id == obsolete.id).removal_pending
        )

    async def test_removal_uses_exact_selection_and_only_retires_after_approval(self):
        from core.v1.services.context.refresh import prepare_refresh
        from core.v1.services.lifecycle.artifact_decision_service import (
            _refresh_source_selection,
        )
        from model.api.v1.context import RefreshContextAction
        from utils.v1.errors import ConflictError, NotFoundError

        document = await self.upload("obsolete.md", b"Remove old eligibility rule.")
        keep = await self.upload("keep.md", b"Retain the new records.")
        await self.start_from_approved_requirements()

        async def remove():
            return await ArtifactService.remove(
                self.session, self.principal, self.system.id, document.id, uuid4()
            )

        queued = await remove()
        run = await self.session.get(AgentRun, queued.context_refresh_run_id)
        self.assertEqual(run.request_payload["removes_artifact_id"], str(document.id))
        selection = await prepare_refresh(
            self.session,
            self.principal,
            self.system.id,
            RefreshContextAction.model_validate(run.request_payload),
        )
        self.assertNotIn(document.id, selection.artifact_ids)
        self.assertIn(keep.id, selection.artifact_ids)
        await self.session.commit()
        source = await ArtifactService.get_visible(
            self.session, self.principal, self.system.id, document.id
        )
        self.assertTrue(source.removal_pending)
        payload = run.request_payload
        with self.assertRaises(ConflictError):
            await remove()
        await self.session.refresh(self.system)
        self.provider = LifecycleProvider([_package_result("before review")])
        response = await self.client.post(
            f"/systems/{self.system.id}/agent-stream", json=payload
        )
        draft = self._event_data(response, "context_package_completed")
        source = await ArtifactService.get_visible(
            self.session, self.principal, self.system.id, document.id
        )
        self.assertTrue(source.removal_pending)
        self.provider = LifecycleProvider(
            [requirements_result(UUID(draft["context_package_artifact_id"]))]
        )
        accepted = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "decide_context_package",
                "conversation_id": draft["conversation_id"],
                "package_artifact_id": draft["context_package_artifact_id"],
                "decision": "approve",
            },
        )
        self._event_data(accepted, "requirements_completed")
        listing = await ArtifactService.list_visible(
            self.session, self.principal, self.system.id, limit=100, offset=0
        )
        self.assertNotIn(document.id, {item.id for item in listing.items})
        self.assertEqual(listing.total, len(listing.items))
        with self.assertRaises(NotFoundError):
            await ArtifactService.get_visible(
                self.session, self.principal, self.system.id, document.id
            )
        await self.session.refresh(self.system)
        current = await _refresh_source_selection(
            self.session, self.system.id, self.system.working_version_id
        )
        self.assertEqual(set(current), set(selection.artifact_ids))

    async def test_saved_change_reuses_formal_answers_and_rejects_the_wrong_base(self):
        original, _ = await self.start_from_approved_requirements()
        project = f"/systems/{self.system.id}"
        note_id = uuid4()
        comment = "Require a documented reason when marking a lead ineligible."
        saved = await self.client.post(
            f"{project}/artifacts/{original}/change-requests",
            json={
                "id": str(note_id),
                "comment": comment,
            },
        )
        self.assertEqual(saved.status_code, 201, saved.text)
        command = {
            "action": "refresh_context",
            "base_artifact_id": str(original),
            "feedback_id": str(note_id),
        }
        stale = await self.client.post(
            f"{project}/agent-stream",
            json={**command, "base_artifact_id": str(uuid4())},
        )
        self.assertEqual(stale.status_code, 409, stale.text)
        self.assertIsNone(await self.session.get(Message, note_id))
        self.provider = LifecycleProvider([_package_result("with a reason")])
        started = await self.client.post(f"{project}/agent-stream", json=command)
        self.assertEqual(
            parse_sse(started.text)[-1][0], "waiting_for_approval", started.text
        )
        note = await self.session.get(Message, note_id)
        self.assertEqual(note.body, comment)
        prompts = "\n".join(
            message.text for message in self.provider.requests[0].messages
        )
        self.assertIn("Answer: India", prompts)
        self.assertIn(comment, prompts)
        self.assertIn("Current package, for exact statement anchors", prompts)
        self.assertNotIn("## Source register", prompts)
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.CONTEXT)

    async def test_failed_refresh_does_not_reopen_the_project(self):
        original, _ = await self.start_from_approved_requirements()
        document = await self.upload("new.md", b"# New field\nRecord consent.")
        run = await self.session.get(AgentRun, document.context_refresh_run_id)
        self.provider = LifecycleProvider([])
        response = await self.client.post(
            f"/systems/{self.system.id}/agent-stream", json=run.request_payload
        )
        self.assertEqual(
            parse_sse(response.text)[-1][0], "workflow_failed", response.text
        )
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.DATA_DESIGN)
        latest = await self.session.scalar(
            select(Artifact.id)
            .where(
                Artifact.system_id == self.system.id,
                Artifact.kind == "context_package",
            )
            .order_by(Artifact.artifact_revision.desc())
            .limit(1)
        )
        self.assertEqual(latest, original)

    async def test_identical_context_change_keeps_existing_version_and_approvals(self):
        original, requirements = await self.start_from_approved_requirements()
        project = f"/systems/{self.system.id}"
        note = uuid4()
        await self.client.post(
            f"{project}/artifacts/{original}/change-requests",
            json={
                "id": str(note),
                "comment": "Retain the previously approved scope.",
            },
        )
        self.provider = LifecycleProvider([_package_result("before review")])
        result = await self.client.post(
            f"{project}/agent-stream",
            json={
                "action": "refresh_context",
                "base_artifact_id": str(original),
                "feedback_id": str(note),
            },
        )
        self.assertEqual(
            parse_sse(result.text)[-1][0], "context_refresh_unchanged", result.text
        )
        lifecycle = (await self.client.get(f"{project}/lifecycle")).json()
        self.assertEqual(
            lifecycle["artifacts"]["context_package"]["artifact_id"], str(original)
        )
        self.assertEqual(
            lifecycle["artifacts"]["requirement_baseline"]["artifact_id"],
            str(requirements),
        )
        self.assertEqual(
            lifecycle["artifacts"]["requirement_baseline"]["approvals"][0]["status"],
            "approved",
        )
