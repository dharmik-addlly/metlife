import json
import unittest
from typing import cast
from uuid import uuid4

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.agents.runtime.state import (
    AgentResultSink,
    AgentRuntimeContext,
    chat_thread_id,
    create_context_state,
    lifecycle_thread_id,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal


class _Result(BaseModel):
    value: str


class AgentStateTests(unittest.TestCase):
    def test_initial_state_normalizes_identifiers_for_checkpointing(self) -> None:
        identifiers = [uuid4() for _ in range(7)]

        state = create_context_state(
            operation="lifecycle",
            workspace_id=identifiers[0],
            system_id=identifiers[1],
            system_version_id=identifiers[2],
            conversation_id=identifiers[3],
            actor_id=identifiers[4],
            correlation_id=identifiers[5],
            artifact_ids=[identifiers[6]],
        )

        self.assertEqual(state["operation"], "lifecycle")
        self.assertEqual(state["phase"], "starting")
        self.assertEqual(state["workspace_id"], str(identifiers[0]))
        self.assertEqual(state["conversation_id"], str(identifiers[3]))
        self.assertEqual(state["artifact_ids"], [str(identifiers[6])])
        json.dumps(state)

    def test_lifecycle_and_chat_use_isolated_thread_ids(self) -> None:
        conversation_id = uuid4()

        lifecycle = lifecycle_thread_id(conversation_id)
        chat = chat_thread_id(conversation_id)

        self.assertEqual(lifecycle, f"context:{conversation_id}")
        self.assertEqual(chat, f"context-chat:{conversation_id}")
        self.assertNotEqual(lifecycle, chat)

    def test_initial_state_preserves_omitted_source_selection(self) -> None:
        state = create_context_state(
            operation="lifecycle",
            workspace_id=uuid4(),
            system_id=uuid4(),
            system_version_id=uuid4(),
            conversation_id=uuid4(),
            actor_id=uuid4(),
            correlation_id=uuid4(),
        )

        self.assertNotIn("artifact_ids", state)

    def test_result_sink_is_request_local_and_not_checkpointed(self) -> None:
        sink = AgentResultSink()
        result = _Result(value="generated body")
        sink.set("clarification", result)

        context = AgentRuntimeContext(
            session=cast(AsyncSession, object()),
            principal=cast(CurrentPrincipal, object()),
            provider=cast(AIProvider, object()),
            storage=cast(ArtifactStorage, object()),
            correlation_id=uuid4(),
            results=sink,
        )
        state = create_context_state(
            operation="chat",
            workspace_id=uuid4(),
            system_id=uuid4(),
            system_version_id=uuid4(),
            conversation_id=uuid4(),
            actor_id=uuid4(),
            correlation_id=context.correlation_id,
        )

        self.assertIs(sink.require("clarification", _Result), result)
        serialized = json.dumps(state)
        for forbidden in (
            "generated body",
            "prompt",
            "credential",
            "session",
            "provider",
            "storage",
        ):
            self.assertNotIn(forbidden, serialized.lower())

    def test_result_sink_rejects_missing_or_wrong_result_type(self) -> None:
        sink = AgentResultSink()
        sink.set("clarification", _Result(value="ready"))

        with self.assertRaisesRegex(LookupError, "understanding"):
            sink.require("understanding", _Result)
        with self.assertRaisesRegex(TypeError, "clarification"):
            sink.require("clarification", dict)


if __name__ == "__main__":
    unittest.main()
