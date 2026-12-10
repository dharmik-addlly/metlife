"""Recognize the attached review items recorded in Conversation.

Identify accepted answers in saved conversation turns.
"""

import re

from core.v1.services.agents.runtime.schemas import ReviewAnswerOutput

RESPONSE_SEPARATOR = "\n\nResponse:\n"
REVIEW_HEADER = re.compile(
    r"^(?:Question|Assumption|Unmapped field|Clarification|Scope note|Decision) \d+ · "
    r"(?:Business requirements|Requirements|Field mapping|"
    r"Data flow|ER diagram|Implementation plan) "
    r"(?:version|working draft based on version) \d+\n"
)

_REFERENCE_ONLY = re.compile(
    r"(?:yes[, ]+)?(?:please )?(?:apply (?:this|that|it)|"
    r"use (?:this|that|it)|go ahead|do it)"
    r"(?: (?:to|for) (?:this|the) (?:open )?question)?[.!]?",
    re.I,
)


def has_answer(body: str) -> bool:
    """Older clients recorded bare confirmation commands as answers."""
    context, separator, answer = body.partition(RESPONSE_SEPARATOR)
    return bool(
        separator
        and "\n\nDiscussion:\n" not in context
        and answer.strip()
        and not _REFERENCE_ONLY.fullmatch(answer.strip())
    )


def is_attached_review_turn(body: str) -> bool:
    """Identify replies scoped to an attached question or review item."""
    return bool(
        REVIEW_HEADER.match(body)
        and (RESPONSE_SEPARATOR in body or "\n\nDiscussion:\n" in body)
    )


def discussion_body(body: str) -> str:
    """Treat attached replies from older clients as discussion until confirmed."""
    if "\n\nDiscussion:\n" in body.partition(RESPONSE_SEPARATOR)[0]:
        return body
    return body.replace(RESPONSE_SEPARATOR, "\n\nDiscussion:\n", 1)


def confirmed_answer(
    body: str, decision: ReviewAnswerOutput, prior_user: str, prior_reply: str
) -> str | None:
    """Bind the selected answer to this attachment and its immediate exchange."""
    context, sep, reply = body.partition("\n\nDiscussion:\n")
    header = REVIEW_HEADER.match(context)
    if not sep or not header or not context[header.end() :].strip():
        return None
    if any(REVIEW_HEADER.match(part) for part in context.split("\n\n")[1:]):
        return None
    text = decision.text
    if decision.source == "user":
        if text.casefold() not in reply.casefold():
            return None
    else:
        # A recommendation about a different attached question cannot be reused.
        prior_header = REVIEW_HEADER.match(prior_user)
        if prior_header:
            prior_context = re.split(
                r"\n\n(?:Response|Discussion):\n", prior_user, maxsplit=1
            )[0]
            if prior_context != context:
                return None
        question = context[header.end() :].strip()
        paired = re.findall(
            r"^Question: (.+)\nSuggested answer: (.+)$", prior_reply, re.M
        )
        if paired:
            matches = [
                answer.strip() for item, answer in paired if item.strip() == question
            ]
            if matches != [text]:
                return None
        elif text not in prior_reply or (
            question not in prior_user and question not in prior_reply
        ):
            return None
    answer_body = context + RESPONSE_SEPARATOR + text
    return answer_body if has_answer(answer_body) else None
