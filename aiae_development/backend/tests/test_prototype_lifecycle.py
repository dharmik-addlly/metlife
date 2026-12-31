"""Exercise generation, stored previews, authorization, revision and stale reviews."""

import hashlib
from unittest.mock import patch
from uuid import UUID, uuid4

from sqlalchemy import select

from core.v1.services.agents.runtime.schemas import (
    GroundedChatOutput,
    StageChangeOutput,
)
from model.database.v1 import (
    AgentRun,
    Approval,
    ArtifactChangeRequest,
    Execution,
    Message,
)
from tests.agent_stream_fakes import parse_sse
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.prototype_fixture import PrototypeLifecycleCase
from utils.v1.enum import LifecycleStage


class PrototypeLifecycleTests(PrototypeLifecycleCase):
    async def test_manual_prototype_edit_requires_browser_pass_and_fresh_approval(self):
        from core.v1.services.prototype.application_revision import (
            HtmlEdit,
            PrototypeApplicationRevision,
        )
        from core.v1.services.prototype.editing import edit_prototype
        from utils.v1.errors import ProviderUnavailableError

        _, original = await self.start_prototype()
        path = f"/systems/{self.system.id}/prototypes"
        html = (await self.client.get(f"{path}/{original}")).json()["application"][
            "html"
        ]
        revision = PrototypeApplicationRevision(
            html_sha256=hashlib.sha256(html.encode()).hexdigest(),
            edits=[HtmlEdit(old_text="Unapproved prototype", new_text="Review copy")],
        )
        with patch(
            "core.v1.services.prototype.editing.verify_rendered_navigation"
        ) as browser:
            browser.side_effect = ProviderUnavailableError("Browser check failed")
            with self.assertRaises(ProviderUnavailableError):
                await edit_prototype(
                    self.session,
                    self.principal,
                    self.system.id,
                    UUID(original),
                    self.storage,
                    uuid4(),
                    revision=revision,
                )
            self.assertEqual(len((await self.client.get(path)).json()), 1)
            browser.side_effect = None
            result = await edit_prototype(
                self.session,
                self.principal,
                self.system.id,
                UUID(original),
                self.storage,
                uuid4(),
                revision=revision,
            )
        versions = (await self.client.get(path)).json()
        self.assertEqual([row["revision"] for row in versions], [2, 1])
        self.assertIn(
            "Review copy",
            (await self.client.get(f"{path}/{result.artifact_id}/preview")).text,
        )
        decision = await self._stream(
            {
                "action": "decide_prototype",
                "artifact_id": str(result.artifact_id),
                "decision": "approve",
            }
        )
        self.assertIn("workflow_completed", decision.text, decision.text)

    async def test_generate_reload_one_approval_advances_to_synthetic_data(self):
        response, artifact_id = await self.start_prototype()
        self.assertIn(
            "waiting_for_prototype_approval",
            [name for name, _ in parse_sse(response.text)],
        )
        path = f"/systems/{self.system.id}/prototypes"
        history = await self.client.get(path)
        self.assertEqual(history.status_code, 200, history.text)
        self.assertEqual(history.json()[0]["artifact_id"], artifact_id)
        self.assertEqual(
            history.json()[0]["conversation_id"], str(self.conversation.id)
        )
        bundle = await self.client.get(f"{path}/{artifact_id}")
        self.assertEqual(bundle.status_code, 200, bundle.text)
        self.assertEqual(len(bundle.json()["plan"]["screens"]), 2)
        self.assertIn("prototypePreview", bundle.json()["application"]["html"])
        self.assertEqual(len(bundle.json()["inputs"]), 7)
        preview = await self.client.get(f"{path}/{artifact_id}/preview")
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertNotIn('<iframe id="preview"', preview.text)
        self.assertNotIn("allow-same-origin", preview.text)
        self.assertIn("prototype-screen-changed", preview.text)
        view = await self.client.get(f"{path}/{artifact_id}/review")
        self.assertEqual(view.status_code, 200, view.text)
        self.assertEqual(view.json()["preview"], preview.text)
        self.assertEqual(view.json()["plan"], bundle.json()["plan"])
        self.assertNotIn("application", view.json())
        download = await self.client.get(f"{path}/{artifact_id}/download")
        self.assertEqual(download.status_code, 200)
        self.assertEqual(
            download.headers["content-disposition"], 'attachment; filename="index.html"'
        )
        self.assertIn('sandbox="allow-scripts allow-forms"', download.text)
        self.assertNotIn("allow-same-origin", download.text)
        self.assertIn("prototypePreview", download.text)
        self.assertNotIn(bundle.json()["application"]["html"], download.text)
        for response in (
            preview,
            await self.client.get(f"{path}/{artifact_id}/preview?tour=true"),
        ):
            self.assertEqual(response.status_code, 200, response.text)
            policy = response.headers["content-security-policy"]
            self.assertIn("frame-ancestors 'none'", policy)
            self.assertIn("sandbox allow-scripts allow-forms", policy)
            self.assertNotIn("allow-same-origin", policy)
        decision = await self._stream(
            {
                "action": "decide_prototype",
                "artifact_id": artifact_id,
                "decision": "approve",
            }
        )
        self.assertEqual(decision.status_code, 200, decision.text)
        self.assertNotIn(
            "workflow_failed", [name for name, _ in parse_sse(decision.text)]
        )
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.SYNTHETIC_DATA)
        self.assertIn(
            "workflow_completed", [name for name, _ in parse_sse(decision.text)]
        )
        replay = await self._stream(
            {
                "action": "decide_prototype",
                "artifact_id": artifact_id,
                "decision": "approve",
            }
        )
        self.assertEqual(replay.status_code, 409)

    async def test_local_generation_failure_is_not_reported_as_provider_outage(self):
        with (
            patch(
                "core.v1.services.prototype.generation.draft_prototype",
                side_effect=RuntimeError("sensitive diagnostic details"),
            ),
            self.assertLogs(
                "core.v1.services.lifecycle.generation_failures", "ERROR"
            ) as logs,
        ):
            response = await self._stream({"action": "start_prototype"})
        failure = self._event_data(response, "workflow_failed")
        self.assertIn("before the deliverable could be saved", failure["message"])
        self.assertNotIn("sensitive diagnostic details", response.text)
        self.assertNotIn("sensitive diagnostic details", "\n".join(logs.output))
        execution = await self.session.scalar(
            select(Execution).where(
                Execution.system_id == self.system.id,
                Execution.run_type == "html_prototype",
            )
        )
        self.assertIsNotNone(execution)
        self.assertEqual(execution.error_code, "generation_failed")

    async def test_feedback_creates_new_revision_and_preserves_old_preview(self):
        _, artifact_id = await self.start_prototype()
        feedback = await self._stream(
            {
                "action": "decide_prototype",
                "artifact_id": artifact_id,
                "decision": "request_changes",
                "comment": "SCR-001 · Make the contact permission explanation clearer.",
            }
        )
        self.assertEqual(feedback.status_code, 200, feedback.text)
        self.assertIn(
            "prototype_revision_requested",
            [name for name, _ in parse_sse(feedback.text)],
        )
        self.set_outputs("Revised contact permission")
        revised = await self._stream({"action": "revise_prototype"})
        self.assertEqual(revised.status_code, 200, revised.text)
        new_id = self._event_data(revised, "prototype_completed")[
            "prototype_artifact_id"
        ]
        self.assertNotEqual(new_id, artifact_id)
        rows = (await self.client.get(f"/systems/{self.system.id}/prototypes")).json()
        self.assertEqual([row["revision"] for row in rows], [2, 1])
        self.assertTrue(
            any(
                "SCR-001 · Make the contact" in message.text
                for request in self.provider.requests
                for message in request.messages
            )
        )
        self.assertTrue(
            any(
                "Current plan:" in message.text and "Contact review" in message.text
                for request in self.provider.requests
                for message in request.messages
            )
        )
        stale = await self._stream(
            {
                "action": "decide_prototype",
                "artifact_id": artifact_id,
                "decision": "approve",
            }
        )
        self.assertEqual(stale.status_code, 409)

        latest_comment = "SCR-002 · Adjust the confirmation heading."
        await self._stream(
            {
                "action": "decide_prototype",
                "artifact_id": new_id,
                "decision": "request_changes",
                "comment": latest_comment,
            }
        )
        self.set_outputs("Revised contact permission")
        third = await self._stream({"action": "revise_prototype"})
        self._event_data(third, "prototype_completed")
        messages = [m.text for req in self.provider.requests for m in req.messages]
        self.assertTrue(any(latest_comment in value for value in messages))
        self.assertFalse(
            any(
                "Make the contact permission explanation" in value for value in messages
            )
        )

    async def test_changed_inputs_block_review_without_recording_approval(self):
        _, artifact_id = await self.start_prototype()
        await self.add_input("entity_relationship_design")
        await self.session.commit()
        response = await self._stream(
            {
                "action": "decide_prototype",
                "artifact_id": artifact_id,
                "decision": "approve",
            }
        )
        self.assertIn("workflow_failed", [name for name, _ in parse_sse(response.text)])
        rows = list(
            await self.session.scalars(
                select(Approval).where(Approval.subject_id == artifact_id)
            )
        )
        self.assertTrue(all(row.status == "pending" for row in rows))

    async def test_chat_revises_one_screen_without_a_second_browser_command(self):
        _, original = await self.start_prototype()
        suggestion = GroundedChatOutput(
            answer="I can clarify the contact permission explanation.",
            evidence_basis="conversation",
            change_intent="apply",
            stage_change=StageChangeOutput(
                kind="html_prototype",
                change="SCR-001 · Make the contact permission explanation clearer.",
            ),
        )
        self.provider = LifecycleProvider([_agent_result(suggestion, "c")])
        chat = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "chat",
                "view_key": "project-conversation",
                "stage_key": LifecycleStage.INTERACTIVE_PROTOTYPE,
                "message": "Update SCR-001 to clarify contact permission.",
                "section_kind": "html_prototype",
                "change_artifact_id": original,
                "target_id": "SCR-001",
            },
        )
        reply_id = UUID(self._event_data(chat, "chat_completed")["chat_message_id"])
        reply = await self.session.get(Message, reply_id)
        self.assertIsNotNone(reply.change_run_id, reply.body)
        run = await self.session.get(AgentRun, reply.change_run_id)
        self.assertTrue(run.request_payload["revise_after_request"])
        self.assertEqual(run.request_payload["artifact_id"], original)
        self.assertEqual(run.request_payload["target_id"], "SCR-001")

        self.set_outputs("Revised contact permission")
        revised = await self._stream(run.request_payload)
        events = parse_sse(revised.text)
        self.assertEqual(events[-1][0], "waiting_for_prototype_approval", revised.text)
        result = self._event_data(revised, "prototype_completed")
        self.assertNotEqual(result["prototype_artifact_id"], original)
        self.assertTrue(
            any(
                "SCR-001 · Make the contact" in message.text
                for request in self.provider.requests
                for message in request.messages
            )
        )

    async def test_approved_appearance_feedback_survives_chat_confirmation(self):
        _, original = await self.start_prototype()
        await self._stream(
            {
                "action": "decide_prototype",
                "artifact_id": original,
                "decision": "approve",
            }
        )
        proposal = GroundedChatOutput(
            answer="The heading can use navy.",
            evidence_basis="conversation",
            change_intent="advisory",
            stage_change=StageChangeOutput(
                kind="html_prototype", change="Make the selected heading navy."
            ),
        )
        self.provider = LifecycleProvider([_agent_result(proposal, "proposal")])
        url = f"/systems/{self.system.id}/agent-stream"
        proposed = await self.client.post(
            url,
            json={
                "action": "chat",
                "view_key": "project-conversation",
                "section_kind": "html_prototype",
                "stage_key": LifecycleStage.INTERACTIVE_PROTOTYPE,
                "message": "Request changes to Prototype: SCR-001 · Navy heading.",
                "change_artifact_id": original,
                "target_id": "SCR-001",
                "revision_mode": "appearance_only",
            },
        )
        message = await self.session.get(
            Message,
            UUID(self._event_data(proposed, "chat_completed")["chat_message_id"]),
        )
        self.assertEqual(message.stage_change["target_id"], "SCR-001")
        self.assertEqual(message.stage_change["revision_mode"], "appearance_only")
        query = select(ArtifactChangeRequest).where(
            ArtifactChangeRequest.artifact_id == UUID(original)
        )
        self.assertIsNone(await self.session.scalar(query))
        confirm = {
            "action": "chat",
            "conversation_id": str(message.conversation_id),
            "message": "do it",
        }
        self.provider = LifecycleProvider(
            [
                _agent_result(
                    GroundedChatOutput(
                        answer="Use the saved proposal.",
                        evidence_basis="conversation",
                        change_intent="confirm_previous",
                    ),
                    "confirmation",
                )
                for _ in range(2)
            ]
        )
        applied = await self.client.post(url, json=confirm)
        saved = await self.session.get(
            Message,
            UUID(self._event_data(applied, "chat_completed")["chat_message_id"]),
        )
        self.assertIn("recorded the change request", saved.body)
        self.assertIsNone(saved.change_run_id)
        followup = (await self.session.scalars(query)).one()
        self.assertEqual(
            followup.revision_scope,
            {
                "artifact_id": original,
                "target_id": "SCR-001",
                "revision_mode": "appearance_only",
            },
        )
        await self.client.post(url, json=confirm)
        self.assertEqual((await self.session.scalars(query)).one().id, followup.id)

    async def test_unapproved_inputs_and_cross_system_reads_are_denied(
        self,
    ):
        # An unknown system and an unknown artifact disclose no prototype data.
        denied = await self.client.get(f"/systems/{uuid4()}/prototypes/{uuid4()}")
        self.assertEqual(denied.status_code, 404)
        self.assertEqual(self.provider.requests, [])
        # A newer unapproved input supersedes the approved revision.
        from core.v1.services.lifecycle.generated_artifact_service import (
            GeneratedArtifactMetadata,
            GeneratedArtifactService,
        )
        from utils.v1.enum import ArtifactClassification

        staged = await GeneratedArtifactService.stage_markdown(
            self.storage, "# REQ-001\nUnapproved replacement"
        )
        await GeneratedArtifactService.add_models(
            self.session,
            staged,
            GeneratedArtifactMetadata(
                system_id=self.system.id,
                system_version_id=self.system.working_version_id,
                created_by_id=self.principal.user_id,
                kind="requirement_baseline",
                filename="replacement.md",
                classification=ArtifactClassification.INTERNAL,
            ),
        )
        await self.session.commit()
        response = await self._stream({"action": "start_prototype"})
        self.assertIn("workflow_failed", [name for name, _ in parse_sse(response.text)])
        self.assertEqual(self.provider.requests, [])
