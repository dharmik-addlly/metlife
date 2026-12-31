"""Exercise Build review, stale inputs, failure stops and authorized source export."""

from io import BytesIO
from uuid import UUID, uuid4
from zipfile import ZipFile

from sqlalchemy import select

from core.v1.api.agents.lifecycle_api import router as lifecycle_router
from core.v1.services.agents.jobs.store import AgentRunStore
from core.v1.services.build.validation import source_contract
from model.database.v1 import (
    AgentRun,
    Approval,
    ArtifactObject,
    Conversation,
    Execution,
    Message,
    SystemVersion,
)
from tests.agent_stream_fakes import parse_sse
from tests.build_lifecycle_fixture import BuildLifecycleCase
from utils.v1.enum import LifecycleStage
from utils.v1.errors import ProviderUnavailableError


class BuildLifecycleTests(BuildLifecycleCase):
    async def test_build_fingerprint_batches_every_gate_and_rechecks_revocation(self):
        from datetime import UTC, datetime

        from core.v1.services.lifecycle.evidence_queries import deliverable_inputs
        from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
        from utils.v1.errors import ConflictError

        args = (
            self.session,
            self.system.id,
            self.system.working_version_id,
            self.conversation.id,
            "requirement_baseline",
            deliverable_inputs("build_candidate"),
        )
        self.reset_statement_count()
        fingerprint = await ArtifactEvidenceService.current_fingerprint(*args)
        self.assertEqual(self.executed_statements, 3)
        self.assertEqual(
            fingerprint, await ArtifactEvidenceService.current_fingerprint(*args)
        )
        plan = next(a for a in self.input_artifacts if a.kind == "implementation_plan")
        for approval in await self.session.scalars(
            select(Approval).where(Approval.subject_id == plan.id)
        ):
            approval.invalidated_at = datetime.now(UTC)
        await self.session.flush()
        with self.assertRaises(ConflictError):
            await ArtifactEvidenceService.current_fingerprint(*args)

    async def test_signed_and_legacy_inputs_reject_unreviewed_content(self):
        from core.v1.services.lifecycle.evidence_queries import approved_input
        from utils.v1.errors import ConflictError

        for kind in ("implementation_plan", "html_prototype"):
            args = self.session, self.system.id, self.system.working_version_id, kind
            artifact, original = await approved_input(*args)
            for checksum in (original.checksum_sha256, "0" * 64):
                copy = ArtifactObject(
                    artifact_id=artifact.id,
                    container_name=original.container_name,
                    object_key=str(uuid4()),
                    blob_version_id=original.blob_version_id,
                    checksum_sha256=checksum,
                    size_bytes=original.size_bytes,
                    storage_status=original.storage_status,
                    content_type=original.content_type,
                )
                self.session.add(copy)
                await self.session.flush()
                if checksum == original.checksum_sha256:
                    _, accepted = await approved_input(*args)
                    self.assertEqual(accepted.id, copy.id)
                else:
                    with self.assertRaisesRegex(ConflictError, "reviewed artifact"):
                        await approved_input(*args)

    async def test_parallel_validation_failure_keeps_its_error_code(self):
        self.draft.side_effect = ExceptionGroup(
            "Verification batch failed",
            [ProviderUnavailableError("provider_invalid_response")],
        )
        response = await self._stream({"action": "start_build"})
        self.assertIn("workflow_failed", dict(parse_sse(response.text)))
        execution = await self.session.scalar(
            select(Execution).where(
                Execution.system_id == self.system.id,
                Execution.run_type == "build_candidate",
            )
        )
        self.assertEqual(execution.error_code, "provider_invalid_response")

    async def test_invalid_revision_does_not_save_feedback(self):
        response = await self._stream(
            {"action": "revise_build", "comment": "Rejected revision feedback"}
        )
        self.assertNotEqual(response.status_code, 200)
        self.assertIsNone(
            await self.session.scalar(
                select(Message).where(Message.body == "Rejected revision feedback")
            )
        )

    async def test_passed_build_one_approval_advances_to_test(self):
        response, artifact_id = await self.start_build()
        self.assertIn(
            "waiting_for_build_approval", [e for e, _ in parse_sse(response.text)]
        )
        await self.assert_gate(
            UUID(artifact_id), [a.id for a in self.input_artifacts], "build"
        )
        saved = await self.client.get(f"/systems/{self.system.id}/builds/{artifact_id}")
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["status"], "checks_passed")
        exported = await self.client.get(
            f"/systems/{self.system.id}/builds/{artifact_id}/source.zip"
        )
        with ZipFile(BytesIO(exported.content)) as archive:
            self.assertIn("project/app.py", archive.namelist())
            self.assertNotIn("build-evidence.json", archive.namelist())
        qa = await self.client.get(
            f"/systems/{self.system.id}/builds/{artifact_id}/qa.zip"
        )
        self.assertEqual(qa.status_code, 200, qa.text)
        self.assertEqual(qa.headers["cache-control"], "no-store")
        with ZipFile(BytesIO(qa.content)) as archive:
            self.assertIn("verification/test_http.py", archive.namelist())
        decision = await self._stream(
            dict(action="decide_build", artifact_id=artifact_id, decision="approve")
        )
        self.assertEqual(decision.status_code, 200, decision.text)
        self.assertNotIn("workflow_failed", [e for e, _ in parse_sse(decision.text)])
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.TEST)

    async def test_changed_plan_prevents_review_and_preserves_pending_decisions(self):
        _, artifact_id = await self.start_build()
        await self.add_build_input("implementation_plan", "changed planning source")
        await self.session.commit()
        response = await self._stream(
            dict(action="decide_build", artifact_id=artifact_id, decision="approve")
        )
        self.assertIn("workflow_failed", [e for e, _ in parse_sse(response.text)])
        approvals = list(
            await self.session.scalars(
                select(Approval).where(Approval.subject_id == UUID(artifact_id))
            )
        )
        self.assertTrue(all(a.status == "pending" for a in approvals))
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.BUILD)

    async def test_failed_build_has_no_approval_and_can_be_revised(self):
        self.output.status = "checks_failed"
        self.output.checks[0].exit_code = 1
        response, artifact_id = await self.start_build()
        self.assertIn("build_checks_failed", [e for e, _ in parse_sse(response.text)])
        approvals = list(
            await self.session.scalars(
                select(Approval).where(Approval.subject_id == UUID(artifact_id))
            )
        )
        self.assertEqual(approvals, [])
        self.output.status = "checks_passed"
        self.output.checks[0].exit_code = 0
        revised = await self._stream(
            {
                "action": "revise_build",
                "comment": "Measured API rejection needs correction",
            }
        )
        self.assertEqual(revised.status_code, 200, revised.text)
        self.assertIn(
            "waiting_for_build_approval", [e for e, _ in parse_sse(revised.text)]
        )
        evidence = self.draft.call_args.args[1]
        self.assertTrue(
            any(
                "Measured API rejection needs correction" in row.text
                for row in evidence.review_messages
            )
        )
        denied = await self.client.get(
            f"/systems/{uuid4()}/builds/{artifact_id}/source.zip"
        )
        self.assertEqual(denied.status_code, 404)
        denied_qa = await self.client.get(
            f"/systems/{uuid4()}/builds/{artifact_id}/qa.zip"
        )
        self.assertEqual(denied_qa.status_code, 404)


class BuildDecisionConversationTests(BuildLifecycleCase):
    open_build_question = "What should the application call the home screen?"

    async def test_build_sees_prior_owner_review_reply_only_for_its_project_version(
        self,
    ):
        version = SystemVersion(
            system_id=self.system.id,
            created_by_id=self.principal.user_id,
            version_no=2,
            status="draft",
        )
        self.session.add(version)
        await self.session.flush()
        context = (
            "Question 2 · Data flow version 1\nHow should the home screen be named?"
        )
        owner = self.principal.user_id
        for version_id, body, sender in (
            (
                self.system.working_version_id,
                context + "\n\nResponse:\nLead workspace",
                owner,
            ),
            (version.id, context + "\n\nResponse:\nDifferent version", owner),
            (
                self.system.working_version_id,
                "Regular chat\n\nResponse:\nNot a review reply",
                owner,
            ),
            (
                self.system.working_version_id,
                context + "\n\nResponse:\nUnknown author",
                None,
            ),
        ):
            conversation = Conversation(
                system_id=self.system.id,
                system_version_id=version_id,
                created_by_id=self.principal.user_id,
                stage_key=LifecycleStage.DATA_DESIGN,
                view_key="project-conversation:data_flow_design",
                status="open",
            )
            self.session.add(conversation)
            await self.session.flush()
            self.session.add(
                Message(
                    conversation_id=conversation.id,
                    sender_id=sender,
                    sender_type="user",
                    message_kind="comment",
                    sequence_no=1,
                    body="Saved from plain chat"
                    if body.endswith("Lead workspace")
                    else body,
                    review_answer_body=body
                    if body.endswith("Lead workspace")
                    else None,
                )
            )
        await self.session.commit()
        await self.start_build()
        evidence = self.draft.call_args.args[1]
        self.assertEqual(evidence.build_decision_answers, ())
        self.assertEqual(
            [(reply.context, reply.answer) for reply in evidence.prior_owner_replies],
            [(context, "Lead workspace")],
        )

    async def test_owner_reply_is_saved_and_reaches_build_for_a_proposed_task(self):
        self.app.include_router(lifecycle_router, prefix="/systems")
        url = f"/systems/{self.system.id}/build/decisions"
        decisions = await self.client.get(url)
        self.assertEqual(decisions.status_code, 200, decisions.text)
        data = decisions.json()
        question = data["decisions"][0]
        self.assertEqual(question["question"], self.open_build_question)
        payload = {
            "scope_key": data["scope_key"],
            "decision_id": question["id"],
            "answer": "Lead workspace",
        }
        stale = await self.client.post(
            url, json={**payload, "scope_key": "build-decisions-0000000000000000"}
        )
        self.assertEqual(stale.status_code, 409, stale.text)
        for _ in range(2):
            posted = await self.client.post(url, json=payload)
            self.assertEqual(posted.status_code, 200, posted.text)
            self.assertEqual(posted.json()["decisions"][0]["answer"], payload["answer"])
        self.assertEqual(
            len(
                list(
                    await self.session.scalars(
                        select(Message).where(Message.question_topic == question["id"])
                    )
                )
            ),
            1,
        )
        await self.start_build()
        evidence = self.draft.call_args.args[1]
        self.assertEqual(
            evidence.build_decision_answers, ((question["id"], payload["answer"]),)
        )
        plan, _ = source_contract(evidence, {self.open_build_question})
        self.assertEqual(plan.plan.tasks[0].readiness, "proposed")

    async def test_task_activity_advances_before_a_final_build_is_saved(self):
        url = f"/systems/{self.system.id}/build/task-activity"
        initial = await self.client.get(url)
        self.assertEqual(initial.status_code, 200, initial.text)
        task_id = initial.json()["tasks"][0]["task_id"]
        self.assertEqual(initial.json()["tasks"][0]["status"], "not_started")
        run = AgentRun(
            system_id=self.system.id,
            system_version_id=self.system.working_version_id,
            created_by_id=self.principal.user_id,
            action="start_build",
            request_payload={"action": "start_build"},
            request_hash="a" * 64,
            status="running",
            correlation_id=uuid4(),
        )
        self.session.add(run)
        await self.session.flush()
        for step, message, metadata in (
            ("task_implementation", f"{task_id}: Starting task", {}),
            ("verification", "Preparing acceptance tests", {"task_id": task_id}),
        ):
            await AgentRunStore.append(
                self.session,
                run,
                "workflow_progress",
                {
                    "step": step,
                    "message": message,
                    **metadata,
                },
            )
        await self.session.commit()
        running = (await self.client.get(url)).json()["tasks"][0]
        self.assertEqual(running["status"], "in_progress")
        self.assertEqual(running["logs"][-1]["message"], "Preparing acceptance tests")
        await AgentRunStore.append(
            self.session,
            run,
            "workflow_progress",
            {
                "step": "task_completed",
                "message": f"{task_id}: tested",
                "task_id": task_id,
            },
        )
        await self.session.commit()
        complete = (await self.client.get(url)).json()["tasks"][0]
        self.assertEqual(complete["status"], "completed")

        # Retries use the same activity view before a build candidate exists.
        run.status = "failed"
        retry = AgentRun(
            system_id=run.system_id,
            system_version_id=run.system_version_id,
            created_by_id=run.created_by_id,
            action="retry_current_step",
            request_payload={"action": "retry_current_step"},
            request_hash="b" * 64,
            status="running",
            current_stage="build",
            correlation_id=uuid4(),
        )
        self.session.add(retry)
        await self.session.flush()
        await AgentRunStore.append(
            self.session,
            retry,
            "workflow_progress",
            {
                "step": "task_implementation",
                "message": f"{task_id}: Retrying task",
                "task_id": task_id,
            },
        )
        await self.session.commit()
        active_retry = (await self.client.get(url)).json()["tasks"][0]
        self.assertEqual(active_retry["status"], "in_progress")
        self.assertEqual(
            active_retry["logs"][-1]["message"], f"{task_id}: Retrying task"
        )
        await AgentRunStore.append(
            self.session,
            retry,
            "workflow_progress",
            {"step": "task_completed", "message": "Task passed", "task_id": task_id},
        )
        await self.session.commit()
        retried = (await self.client.get(url)).json()["tasks"][0]
        self.assertEqual(retried["status"], "completed")
