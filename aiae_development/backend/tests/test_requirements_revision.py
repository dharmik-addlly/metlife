"""Requirements revisions preserve lineage and reject stale decisions."""

from dataclasses import replace
from uuid import UUID, uuid4

from sqlalchemy import select

from core.v1.api.agents.lifecycle_api import router as lifecycle_router
from core.v1.integrations.gemini.dependency import get_ai_provider
from core.v1.services.agents.runtime.schemas import ContextPackageOutput
from core.v1.services.requirements.approved_revision import RequirementAddition
from core.v1.services.requirements.story_revision import StoryRevision
from model.database.v1 import (
    AgentRun,
    Approval,
    Artifact,
    AuditEvent,
    Execution,
    WorkItem,
)
from tests.agent_stream_fakes import parse_sse
from tests.agent_stream_results import (
    LifecycleProvider,
    requirements_result,
)
from tests.requirements_lifecycle_fixture import RequirementsLifecycleCase
from utils.v1.enum import RoleKey


class RequirementsRevisionTests(RequirementsLifecycleCase):
    async def test_title_edits_preserve_the_approved_baseline_and_stage(self):
        context_id = await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        event = self._event_data(
            self.requirements_started_response, "requirements_completed"
        )
        base_id = event["requirement_baseline_artifact_id"]
        approved = await self.decide(
            event["conversation_id"], "decide_requirements", base_id
        )
        self.assertEqual(approved.status_code, 200, approved.text)
        self.app.include_router(lifecycle_router, prefix="/systems")
        project = f"/systems/{self.system.id}"
        base = f"{project}/requirements/{base_id}"
        story = requirements_result(context_id).output.requirements[0]
        patch = {
            "title": "Lead contact consent",
            "original_title": story.title,
            "priority": story.priority,
            "description": story.description,
        }
        item_url = f"{base}/working-draft/items/REQ-001"
        staged = await self.client.put(item_url, json=patch)
        self.assertEqual(staged.status_code, 200, staged.text)
        self.assertTrue(staged.json()["title_only"])
        submitted = await self.client.post(
            f"{base}/working-draft/submit",
            json={"change_ids": [staged.json()["change_id"]]},
        )
        self.assertEqual(submitted.status_code, 202, submitted.text)
        self.assertEqual(submitted.json()["renamed"], ["REQ-001"])
        self.assertEqual(
            (await self.client.get(f"{base}/working-draft")).json()["changes"], []
        )
        stale = await self.client.put(item_url, json={**patch, "title": "Older title"})
        self.assertEqual(stale.status_code, 409, stale.text)
        direct = await self.client.post(
            f"{base}/items/REQ-001/revisions",
            json={**patch, "original_title": patch["title"], "title": "Lead consent"},
        )
        self.assertEqual(direct.status_code, 201, direct.text)
        self.assertEqual(direct.json()["renamed"], ["REQ-001"])
        history = await self.client.get(
            f"{project}/lifecycle/requirement_baseline/versions"
        )
        self.assertEqual(len(history.json()), 1)
        self.assertEqual(
            history.json()[0]["requirement_titles"]["REQ-001"], "Lead consent"
        )
        self.assertEqual(history.json()[0]["approvals"][0]["status"], "approved")
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, "data_design")
        self.assertIsNone(
            await self.session.scalar(
                select(AgentRun).where(AgentRun.system_id == self.system.id)
            )
        )
        changed = await self.client.put(
            item_url,
            json={**patch, "original_title": "Lead consent", "priority": "should"},
        )
        self.assertFalse(changed.json()["title_only"])
        review = await self.client.post(f"{base}/working-draft/submit")
        self.assertEqual(review.status_code, 202, review.text)
        self.assertEqual(review.json()["action"], "start_requirements")

    async def test_working_draft_batches_feedback_and_manual_edits(self) -> None:
        def results(context_id):
            initial = requirements_result(context_id)
            original = initial.output.requirements[0]
            second = original.model_copy(
                update={
                    "requirement_id": "REQ-002",
                    "title": "Record contact consent",
                    "acceptance_scenarios": [
                        scenario.model_copy(
                            update={
                                "scenario_id": scenario.scenario_id.replace(
                                    "REQ-001", "REQ-002"
                                ),
                            }
                        )
                        for scenario in original.acceptance_scenarios
                    ],
                }
            )
            return [
                replace(
                    initial,
                    output=initial.output.model_copy(
                        update={"requirements": [original, second]}
                    ),
                )
            ]

        context_id = await self.approve_context(results)
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        first = self._event_data(
            self.requirements_started_response, "requirements_completed"
        )
        base_id = first["requirement_baseline_artifact_id"]
        self.app.include_router(lifecycle_router, prefix="/systems")
        self.app.dependency_overrides[get_ai_provider] = lambda: self.provider
        project = f"/systems/{self.system.id}"
        working = f"{project}/requirements/{base_id}/working-draft"
        history = f"{project}/lifecycle/requirement_baseline/versions"
        request_id = uuid4()
        saved = await self.client.post(
            f"{project}/artifacts/{base_id}/change-requests",
            json={
                "id": str(request_id),
                "comment": "REQ-001 · Explain consent before contacting a lead.",
            },
        )
        self.assertEqual(saved.status_code, 201, saved.text)
        self.assertEqual((await self.client.get(working)).json()["changes"], [])
        result = requirements_result(context_id)
        suggestion = result.output.requirements[0].model_copy(
            update={"title": "Explain consent before contact"}
        )
        self.provider = LifecycleProvider([replace(result, output=suggestion)])
        applied = await self.client.post(f"{working}/changes/{request_id}")
        self.assertEqual(applied.status_code, 200, applied.text)
        repeated = await self.client.post(f"{working}/changes/{request_id}")
        self.assertEqual(applied.json(), repeated.json())
        patch = {
            "title": "Record the lead’s consent decision",
            "priority": "should",
            "description": (
                "As an advisor, I want to record consent, "
                "so that the team can review it."
            ),
        }
        edited = await self.client.put(f"{working}/items/REQ-002", json=patch)
        self.assertEqual(edited.status_code, 200, edited.text)
        recorded_edit = await self.session.scalar(
            select(AuditEvent).where(
                AuditEvent.subject_id == UUID(base_id),
                AuditEvent.event_type == "requirements.working_draft_edited",
            )
        )
        self.assertIsNotNone(recorded_edit)
        stale = await self.client.put(
            f"{working}/items/REQ-002", json={**patch, "title": "An older edit"}
        )
        self.assertEqual(stale.status_code, 409, stale.text)
        preview = (await self.client.get(working)).json()
        self.assertEqual(
            [change["requirement_id"] for change in preview["changes"]],
            ["REQ-001", "REQ-002"],
        )
        self.assertIn(suggestion.title, preview["content"])
        self.assertIn(patch["title"], preview["content"])
        self.assertEqual(len((await self.client.get(history)).json()), 1)
        stale_submission = await self.client.post(
            f"{working}/submit", json={"change_ids": [str(uuid4())]}
        )
        self.assertEqual(stale_submission.status_code, 409, stale_submission.text)
        snapshot = {
            "change_ids": [change["change_id"] for change in preview["changes"]]
        }
        started = await self.client.post(f"{working}/submit", json=snapshot)
        self.assertEqual(started.status_code, 202, started.text)
        duplicate = await self.client.post(f"{working}/submit")
        self.assertEqual(started.json()["id"], duplicate.json()["id"])
        gate = await self.client.post(
            f"{project}/agent-stream",
            json={
                "action": "start_requirements",
                "conversation_id": started.json()["conversation_id"],
            },
        )
        self.assertEqual(gate.status_code, 200, gate.text)
        saved_event = self._event_data(gate, "requirements_completed")
        latest_id = UUID(saved_event["requirement_baseline_artifact_id"])
        versions = (await self.client.get(history)).json()
        self.assertEqual([item["revision"] for item in versions], [2, 1])
        self.assertEqual(versions[0]["based_on_artifact_id"], base_id)
        await self.assert_gate(latest_id, [context_id, UUID(base_id)], "requirements")

    async def test_revision_uses_prior_baseline_and_replaces_decision_target(
        self,
    ) -> None:
        for response in self.provider.results:
            if isinstance(response.output, ContextPackageOutput):
                response.output.sections = [
                    section
                    for section in response.output.sections
                    if section.heading != "Open items"
                ]

        def results(package_id):
            valid = requirements_result(package_id)
            with_question = StoryRevision(
                open_questions=["What is the inactivity timeout?"]
            )
            return [
                valid,
                replace(valid, output=with_question),
                replace(valid, output=StoryRevision(open_questions=[])),
            ]

        context_id = await self.approve_context(results)
        self.grant_roles(RoleKey.BUSINESS_OWNER, RoleKey.QA_LEAD)
        await self.session.commit()
        started = self.requirements_started_response
        event = self._event_data(started, "requirements_completed")
        conversation_id = UUID(str(event["conversation_id"]))
        first_id = UUID(str(event["requirement_baseline_artifact_id"]))

        changes = await self.decide(
            conversation_id,
            "decide_requirements",
            first_id,
            decision="request_changes",
            comment="Clarify the consent expiry rule.",
        )
        self.assertEqual(changes.status_code, 200, changes.text)
        self.assertEqual(
            parse_sse(changes.text)[-1][0],
            "requirements_revision_requested",
        )
        revised = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "revise_requirements",
                "conversation_id": str(conversation_id),
            },
        )
        self.assertEqual(revised.status_code, 200, revised.text)
        second_id = UUID(
            str(
                self._event_data(revised, "requirements_completed")[
                    "requirement_baseline_artifact_id"
                ]
            )
        )
        self.assertNotEqual(first_id, second_id)
        self.assertTrue(
            any(
                "no open owner decisions" in message.text
                for request in self.provider.requests
                for message in request.messages
            )
        )
        await self.assert_gate(
            second_id,
            [context_id, first_id],
            "requirements",
        )

        stale = await self.decide(
            conversation_id,
            "decide_requirements",
            first_id,
        )
        self.assertEqual(stale.status_code, 409, stale.text)
        approved = await self.decide(
            conversation_id,
            "decide_requirements",
            second_id,
        )
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual(parse_sse(approved.text)[-1][0], "waiting_for_data_sources")

    async def test_manual_edit_preserves_history_and_can_be_approved(self) -> None:
        context_id = await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        event = self._event_data(
            self.requirements_started_response, "requirements_completed"
        )
        conversation_id = UUID(str(event["conversation_id"]))
        original_id = UUID(str(event["requirement_baseline_artifact_id"]))
        self.app.include_router(lifecycle_router, prefix="/systems")
        project = f"/systems/{self.system.id}"
        feedback = await self.client.post(
            f"{project}/artifacts/{original_id}/change-requests",
            json={
                "id": str(uuid4()),
                "comment": "REQ-001 · Add a clearer consent example.",
            },
        )
        self.assertEqual(feedback.status_code, 201, feedback.text)
        history = await self.client.get(f"{project}/change-requests")
        self.assertEqual(history.json()[0]["artifact_id"], str(original_id))
        await self.assert_gate(original_id, [context_id], "requirements")
        endpoint = (
            f"/systems/{self.system.id}/requirements/{original_id}"
            "/items/REQ-001/revisions"
        )
        patch = {
            "title": "Check consent before contact",
            "priority": "should",
            "description": (
                "As an advisor, I want to check consent, so that contact is permitted."
            ),
            "scenarios": [
                {
                    "scenario_id": "REQ-001-SC-01",
                    "given": "The lead has current consent.",
                    "when": "The advisor schedules contact.",
                    "then": "The request is accepted.",
                }
            ],
        }
        edited = await self.client.post(endpoint, json=patch)
        self.assertEqual(edited.status_code, 201, edited.text)
        updated_id = UUID(edited.json()["artifact_id"])
        self.assertNotEqual(original_id, updated_id)
        await self.assert_gate(updated_id, [context_id, original_id], "requirements")
        rows = list(
            await self.session.scalars(
                select(WorkItem)
                .where(
                    WorkItem.item_key == "REQ-001",
                    WorkItem.system_version_id == self.system.working_version_id,
                )
                .order_by(WorkItem.item_revision)
            )
        )
        self.assertEqual(
            [row.title for row in rows],
            [
                "Consent-based lead contact",
                patch["title"],
            ],
        )
        self.assertIn("The request is accepted.", rows[-1].acceptance_criteria)
        self.assertIn("REQ-001-SC-04", rows[-1].acceptance_criteria)
        stale = await self.client.post(endpoint, json=patch)
        self.assertEqual(stale.status_code, 409, stale.text)
        change = await self.decide(
            conversation_id,
            "decide_requirements",
            updated_id,
            decision="request_changes",
            comment="Make it clear this is lead consent.",
        )
        self.assertEqual(change.status_code, 200, change.text)
        after_feedback = await self.client.post(
            endpoint.replace(str(original_id), str(updated_id)),
            json={**patch, "title": "Check lead consent before contact"},
        )
        self.assertEqual(after_feedback.status_code, 201, after_feedback.text)
        final_id = UUID(after_feedback.json()["artifact_id"])
        history = await self.client.get(
            f"{project}/lifecycle/requirement_baseline/versions"
        )
        self.assertEqual(
            [version["artifact_id"] for version in history.json()],
            [str(value) for value in (final_id, updated_id, original_id)],
        )
        self.assertIn(
            "changes_requested",
            {item["status"] for item in history.json()[1]["approvals"]},
        )
        approved = await self.decide(
            conversation_id,
            "decide_requirements",
            final_id,
        )
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual(parse_sse(approved.text)[-1][0], "waiting_for_data_sources")

    async def test_saved_feedback_can_revise_the_current_unapproved_draft(self) -> None:
        context_id = await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        event = self._event_data(
            self.requirements_started_response, "requirements_completed"
        )
        original_id = UUID(str(event["requirement_baseline_artifact_id"]))
        self.app.include_router(lifecycle_router, prefix="/systems")
        project = f"/systems/{self.system.id}"
        endpoint = f"{project}/artifacts/{original_id}/change-requests"
        request_id = uuid4()
        saved = await self.client.post(
            endpoint,
            json={
                "id": str(request_id),
                "comment": "REQ-001 · Explain consent to owners.",
            },
        )
        self.assertEqual(saved.status_code, 201, saved.text)
        await self.assert_gate(original_id, [context_id], "requirements")
        started = await self.client.post(f"{endpoint}/{request_id}/draft")
        self.assertEqual(started.status_code, 202, started.text)
        result = requirements_result(context_id)
        proposal = result.output.requirements[0].model_copy(
            update={"title": "Explain consent to owners"}
        )
        self.provider = LifecycleProvider([replace(result, output=proposal)])
        revised = await self.client.post(
            f"{project}/agent-stream",
            json={
                "action": "start_requirements",
                "conversation_id": started.json()["conversation_id"],
            },
        )
        self.assertEqual(revised.status_code, 200, revised.text)
        event = self._event_data(revised, "requirements_completed")
        await self.assert_gate(
            UUID(str(event["requirement_baseline_artifact_id"])),
            [context_id, original_id],
            "requirements",
        )

    async def test_existing_addition_keeps_the_approved_version_and_stage(self):
        context_id = await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        event = self._event_data(
            self.requirements_started_response, "requirements_completed"
        )
        original = UUID(event["requirement_baseline_artifact_id"])
        approval = await self.decide(
            event["conversation_id"], "decide_requirements", original
        )
        self.assertEqual(approval.status_code, 200, approval.text)
        await self.session.refresh(self.system)
        previous = self.system.current_stage
        self.app.include_router(lifecycle_router, prefix="/systems")
        request_id = uuid4()
        requests = f"/systems/{self.system.id}/artifacts/{original}/change-requests"
        recorded = await self.client.post(
            requests,
            json={
                "id": str(request_id),
                "comment": "New requirement · Require consent before contact.",
            },
        )
        self.assertEqual(recorded.status_code, 201, recorded.text)
        started = await self.client.post(requests + f"/{request_id}/draft")
        self.assertEqual(started.status_code, 202, started.text)
        prior = requirements_result(context_id)
        proof = dict(
            requirement_id="REQ-001",
            evidence=prior.output.requirements[0].implementation_details[0].detail,
        )
        covered = RequirementAddition(requirement=None, covered_by=[proof])
        self.provider = LifecycleProvider([replace(prior, output=covered)])
        response = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "start_requirements",
                "conversation_id": started.json()["conversation_id"],
            },
        )
        self.assertEqual(
            parse_sse(response.text)[-1][0], "workflow_completed", response.text
        )
        self.assertIn("Already covered by REQ-001", response.text)
        self.assertNotIn("waiting_for_requirements_approval", response.text)
        self.assertEqual(len(self.provider.requests), 1)
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, previous)
        self.assertEqual(
            list(
                await self.session.scalars(
                    select(Artifact.id).where(
                        Artifact.system_id == self.system.id,
                        Artifact.kind == "requirement_baseline",
                    )
                )
            ),
            [original],
        )
        self.assertEqual(
            list(
                await self.session.scalars(
                    select(Approval.status).where(
                        Approval.subject_id == original,
                        Approval.invalidated_at.is_(None),
                        Approval.superseded_by_id.is_(None),
                    )
                )
            ),
            ["approved"],
        )
        execution = await self.session.scalar(
            select(Execution).where(
                Execution.thread_id == started.json()["conversation_id"],
                Execution.agent_key == "requirement_change_proposal",
            )
        )
        self.assertEqual(execution.status, "succeeded")
        self.assertIsNone(execution.output_artifact_id)
        self.assertEqual(execution.input_token_count, 12)

    async def test_saved_approved_change_creates_draft_with_fresh_reviews(self) -> None:
        context_id = await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        event = self._event_data(
            self.requirements_started_response, "requirements_completed"
        )
        original_id = UUID(str(event["requirement_baseline_artifact_id"]))
        approval = await self.decide(
            event["conversation_id"], "decide_requirements", original_id
        )
        self.assertEqual(approval.status_code, 200, approval.text)
        self.app.include_router(lifecycle_router, prefix="/systems")
        request_id = uuid4()
        requests = f"/systems/{self.system.id}/artifacts/{original_id}/change-requests"
        recorded = await self.client.post(
            requests,
            json={
                "id": str(request_id),
                "comment": "REQ-001 · Clarify the consent outcome shown to advisors.",
            },
        )
        self.assertEqual(recorded.status_code, 201, recorded.text)
        started = await self.client.post(requests + f"/{request_id}/draft")
        self.assertEqual(started.status_code, 202, started.text)
        request_run = started.json()
        duplicate = await self.client.post(requests + f"/{request_id}/draft")
        self.assertEqual(duplicate.json()["id"], request_run["id"])
        self.assertTrue(duplicate.json()["reused"])

        original_result = requirements_result(context_id)
        updated = original_result.output.requirements[0].model_copy(
            update={"title": "Show the lead contact consent decision"}
        )
        self.provider = LifecycleProvider([replace(original_result, output=updated)])
        revised = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "start_requirements",
                "conversation_id": request_run["conversation_id"],
            },
        )
        self.assertEqual(revised.status_code, 200, revised.text)
        revised_event = self._event_data(revised, "requirements_completed")
        revised_id = UUID(str(revised_event["requirement_baseline_artifact_id"]))
        self.assertNotEqual(original_id, revised_id)
        await self.assert_gate(revised_id, [context_id, original_id], "requirements")
        rows = await self.session.scalars(
            select(Approval).where(
                Approval.subject_id == original_id,
                Approval.superseded_by_id.is_(None),
            )
        )
        self.assertEqual([row.status for row in rows], ["approved"])
        run = await self.session.get(AgentRun, UUID(request_run["id"]))
        run.status = "waiting_human"
        await self.session.commit()
        listed = await self.client.get(requests)
        self.assertEqual(listed.json()[0]["draft_run_id"], request_run["id"])
        feedback = await self.decide(
            request_run["conversation_id"],
            "decide_requirements",
            revised_id,
            decision="request_changes",
            comment="REQ-001 · Specify that owners can see the consent decision.",
        )
        self.assertEqual(feedback.status_code, 200, feedback.text)
        next_story = updated.model_copy(
            update={"title": "Show consent outcomes to owners"}
        )
        endpoint = f"/systems/{self.system.id}/agent-stream"
        revision_request = {
            "action": "revise_requirements",
            "conversation_id": request_run["conversation_id"],
        }
        self.provider = LifecycleProvider([original_result] * 3)
        failed = await self.client.post(endpoint, json=revision_request)
        self.assertEqual(parse_sse(failed.text)[-1][0], "workflow_failed")
        self.provider = LifecycleProvider([replace(original_result, output=next_story)])
        next_draft = await self.client.post(endpoint, json=revision_request)
        self.assertEqual(next_draft.status_code, 200, next_draft.text)
        next_event = self._event_data(next_draft, "requirements_completed")
        next_id = UUID(str(next_event["requirement_baseline_artifact_id"]))
        await self.assert_gate(next_id, [context_id, revised_id], "requirements")
        approved = await self.decide(
            request_run["conversation_id"], "decide_requirements", next_id
        )
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual(parse_sse(approved.text)[-1][0], "waiting_for_data_sources")
