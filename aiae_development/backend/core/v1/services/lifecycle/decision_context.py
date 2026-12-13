"""Supply generation stages with decisions already recorded for a project version.

Review answers, clarification replies and Build decisions retain their question
context when they are assembled into messages for the provider.
"""

import json
from uuid import UUID

from sqlalchemy import select, union_all
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.conversation.review_reply import RESPONSE_SEPARATOR, REVIEW_HEADER
from core.v1.services.lifecycle.review_answers import load_project_review_answers
from model.database.v1 import Conversation, Message
from utils.v1.enum import LifecycleStage, MessageKind, MessageSenderType

_MAX_DECISION_BYTES = 48_000
_NON_ANSWERS = {
    "not sure",
    "unknown",
    "tbd",
    "unresolved",
    "still open",
    "needs confirmation",
    "i don't know",
    "answer provided in attached document",
}


def _question_key(text: str) -> str:
    """Identify exact restatements without conflating different decisions."""
    return " ".join(text.casefold().split()).rstrip(" ?.!。？！")


async def load_decision_messages(
    session: AsyncSession, system_id: UUID, version_id: UUID
) -> tuple[AIMessage, ...]:
    """Collect accepted replies for this project version at the start of a run."""
    records: list[tuple[str, str, str, str]] = []
    for row in await load_project_review_answers(session, system_id, version_id):
        context, _, answer = row["body"].partition(RESPONSE_SEPARATOR)
        header = REVIEW_HEADER.match(context)
        if header:
            records.append(
                (row["created_at"], row["id"], context[header.end() :], answer)
            )

    question = aliased(Message)
    scope = (
        Conversation.system_id == system_id,
        Conversation.system_version_id == version_id,
        Message.sender_type == MessageSenderType.USER,
        Message.sender_id.is_not(None),
    )
    replies = await session.execute(
        union_all(
            select(Message.id, Message.created_at, question.body, Message.body)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .join(
                question,
                (question.id == Message.reply_to_message_id)
                & (question.conversation_id == Message.conversation_id),
            )
            .where(
                *scope,
                Message.message_kind == MessageKind.CLARIFICATION_ANSWER,
                question.message_kind == MessageKind.CLARIFICATION_QUESTION,
            ),
            select(
                Message.id, Message.created_at, Message.question_reason, Message.body
            )
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(
                *scope,
                Conversation.stage_key == LifecycleStage.BUILD,
                Conversation.view_key.startswith("build-decisions-"),
                Message.message_kind == MessageKind.COMMENT,
                Message.question_topic.is_not(None),
                Message.question_reason.is_not(None),
            ),
        )
    )
    records.extend(
        (created.isoformat(), str(row_id), text, answer)
        for row_id, created, text, answer in replies
    )

    seen: set[str] = set()
    entries: list[str] = []
    remaining_bytes = _MAX_DECISION_BYTES
    for _, record_id, text, answer in sorted(records, reverse=True):
        key = _question_key(text)
        if not key or key in seen:
            continue
        seen.add(key)
        answer = answer.strip()
        answer_key = _question_key(answer).replace("’", "'")
        if not answer_key or answer_key in _NON_ANSWERS:
            continue
        entry = json.dumps(
            {"id": record_id, "question": text.strip(), "answer": answer},
            ensure_ascii=False,
        )
        size = len(entry.encode()) + 2
        if size <= remaining_bytes:
            entries.append(entry)
            remaining_bytes -= size

    if not entries:
        return ()
    return (
        AIMessage(
            role="user",
            text=render_prompt(
                "shared/evidence_service_messages",
                "previous_answers",
                decisions="[\n" + ",\n".join(entries) + "\n]",
            ),
        ),
    )
