"""Recognize the attached review items recorded in Conversation.

Identify accepted answers in saved conversation turns.
"""

import re

from core.v1.services.agents.runtime.schemas import ReviewAnswerOutput

RESPONSE_SEPARATOR = "\n\nResponse:\n"
DISCUSSION_SEPARATOR = "\n\nDiscussion:\n"
REVIEW_HEADER = re.compile(
    r"^(?P<item>Question|Assumption|Unmapped field|Clarification|Scope note|Decision)"
    r" \d+ · "
    r"(?P<artifact>Business requirements|Requirements|Field mapping|"
    r"Data flow|ER diagram|Implementation plan) "
    r"(?P<version_type>version|working draft based on version) (?P<revision>\d+)\n"
)

_REFERENCE_ONLY = re.compile(
    r"(?:yes[, ]+)?(?:please )?(?:apply (?:this|that|it)|"
    r"use (?:this|that|it)|go ahead|do it)"
    r"(?: (?:to|for) (?:this|the) (?:open )?question)?[.!]?",
    re.I,
)
_NO_EXPLICIT_ANSWER = re.compile(
    r"(?:yes|ok(?:ay)?|agreed|sounds good(?: to me)?|not sure|i don['’]t know)[.!]?",
    re.I,
)
_ADVICE_REQUEST = re.compile(
    r"^(?:(?:(?:can|could|would) you )?(?:please )?(?:suggest|recommend|explain)\b"
    r"|(?:what|which|how)\b[^\n]*\?)",
    re.I,
)
_RECORD_ONLY = re.compile(
    r"\b(?:(?:just|only) (?:save|record) (?:this|the answer|my answer)|"
    r"(?:do not|don['’]t) (?:change|edit|revise|update) "
    r"(?:the |any )?(?:business )?requirements?\b|"
    r"(?:do not|don['’]t) apply (?:this|the change)\b)",
    re.I,
)


def review_revision_target(body: str) -> str | None:
    """Identify the saved Requirements revision eligible for an attached change."""
    header = REVIEW_HEADER.match(body)
    if (
        header
        and header["artifact"] in {"Business requirements", "Requirements"}
        and header["version_type"] == "version"
        and not _RECORD_ONLY.search(body.partition(DISCUSSION_SEPARATOR)[2])
    ):
        return header["revision"]
    return None


def has_answer(body: str) -> bool:
    """Older clients recorded bare confirmation commands as answers."""
    context, separator, answer = body.partition(RESPONSE_SEPARATOR)
    return bool(
        separator
        and DISCUSSION_SEPARATOR not in context
        and answer.strip()
        and not _REFERENCE_ONLY.fullmatch(answer.strip())
    )


def is_attached_review_turn(body: str) -> bool:
    """Identify replies scoped to an attached question or review item."""
    return bool(
        REVIEW_HEADER.match(body)
        and (RESPONSE_SEPARATOR in body or DISCUSSION_SEPARATOR in body)
    )


def discussion_body(body: str) -> str:
    """Treat attached replies from older clients as discussion until confirmed."""
    if DISCUSSION_SEPARATOR in body.partition(RESPONSE_SEPARATOR)[0]:
        return body
    return body.replace(RESPONSE_SEPARATOR, DISCUSSION_SEPARATOR, 1)


def explicit_review_answer(body: str, *, suggestion: bool = False) -> str | None:
    """Bind a deliberate form action to exactly one attached question."""
    context, sep, reply = body.partition(DISCUSSION_SEPARATOR)
    header = REVIEW_HEADER.match(context)
    if (
        not sep
        or not header
        or header["item"] not in {"Question", "Decision"}
        or not context[header.end() :].strip()
        or any(REVIEW_HEADER.match(part) for part in context.split("\n\n")[1:])
    ):
        return None
    text = reply.strip()
    if not suggestion and re.fullmatch(
        r"(?:not sure|unknown|tbd|unresolved|still open|needs confirmation)[.!]?",
        text,
        re.I,
    ):
        return None
    answer = context + RESPONSE_SEPARATOR + text
    return answer if has_answer(answer) else None


def confirmed_answer(
    body: str, decision: ReviewAnswerOutput, prior_user: str, prior_reply: str
) -> str | None:
    """Bind the selected answer to this attachment and its immediate exchange."""
    context, sep, reply = body.partition(DISCUSSION_SEPARATOR)
    header = REVIEW_HEADER.match(context)
    if not sep or not header or not context[header.end() :].strip():
        return None
    if any(REVIEW_HEADER.match(part) for part in context.split("\n\n")[1:]):
        return None
    if decision.source == "user":
        # The model classifies intent. The human's actual words are the evidence.
        text = reply.strip()
        if (
            _NO_EXPLICIT_ANSWER.fullmatch(text)
            or _ADVICE_REQUEST.match(text)
            or text.startswith(('"', "“", "`", ">"))
        ):
            return None
    else:
        text = decision.text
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
