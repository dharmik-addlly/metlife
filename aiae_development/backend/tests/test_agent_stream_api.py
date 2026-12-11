"""Single governed agent-stream API tests."""

from uuid import uuid4

from tests.agent_stream_fakes import AgentStreamApiCase, FakeGraph, parse_sse


class AgentStreamApiTests(AgentStreamApiCase):
    async def test_retry_of_completed_work_emits_completion(self):
        response = await self._post(
            {"action": "retry_current_step"}, FakeGraph([{"__completed__": True}])
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [name for name, _ in parse_sse(response.text)], ["workflow_completed"]
        )

    async def test_all_actions_emit_ordered_safe_events(self) -> None:
        question_batch_id = uuid4()
        package_id = uuid4()
        cases = (
            (
                {"action": "start_context"},
                [
                    {
                        "__progress__": {
                            "kind": "workflow_progress",
                            "stage": "clarification",
                            "step": "preparing_sources",
                            "status": "running",
                            "message": "Preparing your documents",
                            "secret": "hidden",
                        }
                    },
                    {
                        "clarification_agent": {
                            "question_batch_id": str(question_batch_id),
                            "prompt": "do not expose",
                        }
                    },
                    {
                        "__interrupt__": (
                            {"kind": "clarification_answers", "secret": "hidden"},
                        )
                    },
                ],
                [
                    "clarification_started",
                    "workflow_progress",
                    "clarification_completed",
                    "waiting_for_answers",
                ],
            ),
            (
                {
                    "action": "submit_answers",
                    "question_batch_id": str(question_batch_id),
                    "answers": [],
                },
                [
                    {
                        "context_package_agent": {
                            "context_package_artifact_id": str(package_id)
                        }
                    },
                    {"__interrupt__": ({"kind": "data_owner_decision"},)},
                ],
                [
                    "context_package_started",
                    "context_package_completed",
                    "waiting_for_approval",
                ],
            ),
            (
                {
                    "action": "decide_context_package",
                    "package_artifact_id": str(package_id),
                    "decision": "request_changes",
                    "comment": "Correct the channel rules.",
                },
                [{"decision_gate": {"phase": "revision_discussion"}}],
                ["revision_discussion"],
            ),
            (
                {"action": "revise_context_package"},
                [
                    {
                        "context_package_agent": {
                            "context_package_artifact_id": str(uuid4())
                        }
                    },
                    {"__interrupt__": ({"kind": "data_owner_decision"},)},
                ],
                [
                    "revision_started",
                    "context_package_completed",
                    "revision_completed",
                    "waiting_for_approval",
                ],
            ),
            (
                {"action": "retry_current_step"},
                [
                    {
                        "clarification_agent": {
                            "question_batch_id": str(question_batch_id)
                        }
                    },
                    {"__interrupt__": ({"kind": "clarification_answers"},)},
                ],
                ["clarification_completed", "waiting_for_answers"],
            ),
        )

        for payload, updates, expected_names in cases:
            with self.subTest(action=payload["action"]):
                response = await self._post(payload, FakeGraph(updates))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    [name for name, _ in parse_sse(response.text)],
                    expected_names,
                )
                serialized = response.text.lower()
                self.assertNotIn("do not expose", serialized)
                self.assertNotIn("secret", serialized)

    async def test_progress_event_has_user_facing_message_and_workflow_scope(
        self,
    ) -> None:
        response = await self._post(
            {"action": "start_context"},
            FakeGraph(
                [
                    {
                        "__progress__": {
                            "kind": "workflow_progress",
                            "stage": "clarification",
                            "step": "drafting",
                            "status": "running",
                            "message": "Finding questions that need your input",
                            "current_document": "requirements.pdf",
                            "documents_completed": 2,
                            "documents_total": 5,
                            "chunks_completed": 7,
                            "chunks_total": 12,
                            "internal_cache_key": "must-not-leak",
                        }
                    }
                ]
            ),
        )

        progress = parse_sse(response.text)[1]
        self.assertEqual(progress[0], "workflow_progress")
        self.assertEqual(progress[1]["stage"], "clarification")
        self.assertEqual(progress[1]["step"], "drafting")
        self.assertEqual(progress[1]["status"], "running")
        self.assertEqual(
            progress[1]["message"], "Finding questions that need your input"
        )
        self.assertEqual(progress[1]["system_id"], str(self.system_id))
        self.assertEqual(progress[1]["conversation_id"], str(self.conversation_id))
        self.assertEqual(progress[1]["current_document"], "requirements.pdf")
        self.assertEqual(progress[1]["documents_completed"], 2)
        self.assertEqual(progress[1]["documents_total"], 5)
        self.assertEqual(progress[1]["chunks_completed"], 7)
        self.assertEqual(progress[1]["chunks_total"], 12)
        self.assertNotIn("internal_cache_key", progress[1])

    async def test_context_approval_emits_continuation_event(self) -> None:
        response = await self._post(
            {
                "action": "decide_context_package",
                "package_artifact_id": str(uuid4()),
                "decision": "approve",
            },
            FakeGraph([{"decision_gate": {"phase": "requirements_started"}}]),
        )

        self.assertEqual(
            [name for name, _ in parse_sse(response.text)],
            ["context_approval_recorded"],
        )
