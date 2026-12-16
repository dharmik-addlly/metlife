"""Recognize repeated questions that already have substantive project replies.

Use host-provided question and reply links so punctuation changes do not reopen
the same decision while different question scopes remain independent.
"""

from core.v1.services.agents.runtime.contracts import AIMessage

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


def question_key(text: str) -> str:
    """Normalize presentation without merging differently scoped questions."""
    return " ".join(text.casefold().split()).rstrip(" ?.!。？！")


def substantive_answer(text: str) -> bool:
    """Exclude explicit non-answers before considering the substance of a reply."""
    key = question_key(text).replace("’", "'")
    return bool(key) and key not in _NON_ANSWERS


def answered_question_keys(messages: tuple[AIMessage, ...]) -> set[str]:
    """Read host-supplied question identities rather than parsing model text."""
    return {
        question_key(question)
        for message in messages
        for question in message.questions_with_replies
    }
