"""Supply generation stages with decisions already recorded for a project version.

Review answers, clarification replies and Build decisions retain their question
context when they are assembled into messages for the provider.
"""

import json
import re
from collections import Counter
from datetime import datetime
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import String, cast, func, literal, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.agents.runtime.decision_evidence import (
    question_key,
    substantive_answer,
)
from core.v1.services.conversation.review_reply import RESPONSE_SEPARATOR, REVIEW_HEADER
from core.v1.services.lifecycle.review_answers import load_project_review_answers
from model.database.v1 import Artifact, Conversation, Message
from utils.v1.enum import LifecycleStage, MessageKind, MessageSenderType
from utils.v1.errors import ProviderUnavailableError

_MAX_DECISION_BYTES = 48_000
_RULE_OR_LINK = re.compile(
    r"\b(?:TASK|TC|REQ|BR|FR|NFR|AC)-\d+\b|"
    r"\b(?:mandatory|required|must|shall|never|forbidden|prohibited)\b",
    re.IGNORECASE,
)


def _decision_message(
    decisions: list[tuple[str, str, str]], optional: set[str]
) -> AIMessage:
    """Keep the full decision inventory and drop only optional reply bodies."""

    def render(payload: str) -> str:
        """Include the evidence instructions in the byte allowance."""
        return render_prompt(
            "shared/evidence_service_messages", "previous_answers", decisions=payload
        )

    def encode(value: object) -> str:
        """Preserve the exact Unicode text without JSON padding."""
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

    fields = ("id", "question", "answer")
    entries = [
        json.dumps(dict(zip(fields, row, strict=True)), ensure_ascii=False)
        for row in decisions
    ]
    text = render("[\n" + ",\n".join(entries) + "\n]")
    if len(text.encode()) > _MAX_DECISION_BYTES:
        # Compact repeated field names before removing any optional evidence.
        # One-field rows keep omitted IDs visible without claiming an answer.
        rows = [row[:1] if row[0] in optional else row for row in decisions]

        def compact() -> str:
            """Retain IDs in chronological order, including omitted replies."""
            return render(
                encode(
                    {
                        "fields": fields,
                        "id_only": "Optional reply omitted for space",
                        "records": rows,
                    }
                )
            )

        remaining = _MAX_DECISION_BYTES - len(compact().encode())
        if remaining < 0:
            raise ProviderUnavailableError(
                "source_evidence_too_dense",
                message="Required decisions exceed the evidence budget.",
            )
        for i, row in enumerate(decisions):
            if row[0] in optional:
                cost = len(encode(row).encode()) - len(encode(rows[i]).encode())
                if cost <= remaining:
                    rows[i] = row
                    remaining -= cost
        text = compact()
        decisions = [row for row in rows if len(row) == 3]
    return AIMessage(
        role="user",
        text=text,
        questions_with_replies=tuple(question for _, question, _ in decisions),
        decision_records=tuple(decisions),
    )


def _clarification_evidence(
    records: list[tuple[str, str, str, str]],
    metadata: dict[str, dict],
) -> tuple[AIMessage, ...]:
    """Let the clarification model assess every latest reply, including uncertainty.

    Do not collapse identically worded questions from different decisions. The
    caller budgets the complete message with its history before dispatch.
    """
    if not records:
        return ()
    replies = tuple((key, q, a) for _, key, q, a in sorted(records, reverse=True))
    entries = [
        {"id": key, "question": question, "answer": answer, **metadata.get(key, {})}
        for key, question, answer in replies
    ]
    return (
        AIMessage(
            "user",
            render_prompt(
                "shared/evidence_service_messages",
                "clarification_replies",
                replies=json.dumps(entries, ensure_ascii=False, separators=(",", ":")),
            ),
            decision_records=replies,
        ),
    )


async def load_decision_messages(
    session: AsyncSession,
    system_id: UUID,
    version_id: UUID,
    *,
    included_answers: list[tuple[str, str]] | None = None,
    architecture_questions: dict[str, int] | None = None,
    for_clarification: bool = False,
    as_of: datetime | None = None,
) -> tuple[AIMessage, ...]:
    """Collect accepted replies for this project version at the start of a run."""
    records: list[tuple[str, str, str, str]] = []
    saved = await load_project_review_answers(session, system_id, version_id)
    if as_of is not None:
        saved = [
            row for row in saved if datetime.fromisoformat(row["created_at"]) <= as_of
        ]
    counts = Counter(row["id"] for row in saved)
    for row in saved:
        context, _, answer = row["body"].partition(RESPONSE_SEPARATOR)
        header = REVIEW_HEADER.match(context)
        if header:
            question_text = context[header.end() :]
            answer_id = row["id"]
            if counts[answer_id] > 1:
                answer_id = str(
                    uuid5(NAMESPACE_URL, f"aiae:answer:{answer_id}:{question_text}")
                )
            records.append((row["created_at"], answer_id, question_text, answer))
            if (
                architecture_questions is not None
                and header["artifact"] == "Architecture"
                and header["item"] == "Question"
                and header["version_type"] == "version"
            ):
                architecture_questions[answer_id] = int(header["revision"])

    question = aliased(Message)
    extra = ()
    if for_clarification:
        attachments = (
            select(func.array_agg(Artifact.id))
            .where(
                Artifact.origin_message_id == Message.id,
                Artifact.system_id == system_id,
            )
            .correlate(Message)
            .scalar_subquery()
        )
        extra = (Message.question_batch_id, Message.answer_not_sure, attachments)
    scope = (
        Conversation.system_id == system_id,
        Conversation.system_version_id == version_id,
        Message.sender_type == MessageSenderType.USER,
        Message.sender_id.is_not(None),
    )
    if as_of is not None:
        scope += (Message.created_at <= as_of,)
    replies = await session.execute(
        union_all(
            select(
                Message.id,
                Message.created_at,
                question.body,
                Message.body,
                cast(question.id, String),
                question.is_required,
                *extra,
            )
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
                Message.id,
                Message.created_at,
                Message.question_reason,
                Message.body,
                Conversation.view_key + ":" + Message.question_topic,
                literal(True),
                *(literal(None) for _ in extra),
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
    latest = set()
    optional = set()
    metadata = {}
    for row_id, created, text, answer, target, required, *details in sorted(
        replies, key=lambda row: (row[1], row[0]), reverse=True
    ):
        if target in latest:
            continue
        latest.add(target)
        records.append((created.isoformat(), str(row_id), text, answer))
        if for_clarification:
            batch_id, not_sure, attachments = details
            if batch_id is not None:
                metadata[str(row_id)] = {
                    "question_id": target,
                    "batch_id": str(batch_id),
                    "required": required,
                    "answer_not_sure": not_sure,
                    "attachment_ids": sorted(map(str, attachments or ())),
                }
            continue
        if required is False and not _RULE_OR_LINK.search(f"{text}\n{answer}"):
            optional.add(str(row_id))

    if for_clarification:
        return _clarification_evidence(records, metadata)

    mandatory = {
        question_key(text)
        for _, record_id, text, _ in records
        if record_id not in optional
    }
    seen: set[str] = set()
    decisions = []
    for _, record_id, text, answer in sorted(records, reverse=True):
        text = text.strip()
        answer = answer.strip()
        key = question_key(text)
        if not key or key in seen or not substantive_answer(answer):
            continue
        seen.add(key)
        if key in mandatory:
            optional.discard(record_id)
        decisions.append((record_id, text, answer))

    if not decisions:
        return ()
    message = _decision_message(decisions, optional)
    if included_answers is not None:
        included_answers.extend((q, a) for _, q, a in message.decision_records)
    return (message,)
