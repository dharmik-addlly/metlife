"""Single governed agent-stream API tests."""

from uuid import uuid4

from tests.agent_stream_fakes import AgentStreamApiCase, FakeGraph, parse_sse


class AgentStreamApiTests(AgentStreamApiCase):
    async def test_all_actions_emit_ordered_safe_events(self) -> None:
        question_batch_id = uuid4()
        package_id = uuid4()
        cases = (
            (
                {"action": "start_context"},
                [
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
                    {"understanding_agent": {"phase": "understanding_completed"}},
                    {
                        "context_package_agent": {
                            "context_package_artifact_id": str(package_id)
                        }
                    },
                    {"__interrupt__": ({"kind": "data_owner_decision"},)},
                ],
                [
                    "understanding_started",
                    "understanding_completed",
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
                    {"understanding_agent": {"phase": "understanding_completed"}},
                    {
                        "context_package_agent": {
                            "context_package_artifact_id": str(uuid4())
                        }
                    },
                    {"__interrupt__": ({"kind": "data_owner_decision"},)},
                ],
                [
                    "revision_started",
                    "understanding_completed",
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

    async def test_approve_emits_workflow_completed(self) -> None:
        response = await self._post(
            {
                "action": "decide_context_package",
                "package_artifact_id": str(uuid4()),
                "decision": "approve",
            },
            FakeGraph([{"decision_gate": {"phase": "completed"}}]),
        )

        self.assertEqual(
            [name for name, _ in parse_sse(response.text)],
            ["workflow_completed"],
        )
