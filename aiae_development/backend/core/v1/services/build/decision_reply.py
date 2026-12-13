"""Match an operator's reply to the Build decisions it answers.

Numbered and labeled replies can answer several questions at once. Ambiguous
matches stay unsaved so the operator can clarify the intended decision.
"""

import re
from collections import defaultdict

_NUMBERED = re.compile(r"^[ \t]*(?:\*\*)?(\d{1,3})\\?[.)][ \t]+", re.M)
_LABEL = re.compile(r"^\*\*([^*\n]+)\*\*[: \t]*|^([^:\n]{3,100}):[ \t]+")
_CASE = re.compile(r"\bTC-\d+\b", re.I)
_PLAN_NOTE = re.compile(
    r"^TC-\d+ · Approved acceptance test has no supported task mapping\.", re.I
)
_QUESTION = re.compile(
    r"^(?:who|when|where|how|why|what|which|can|could|should|would|is|are|"
    r"show|compare|suggest|recommend|explain|list)\b",
    re.I,
)
_DECISION = re.compile(
    r"^(?:use|adopt|allow|set|keep|choose|only|no|enable|disable|enforce|require|"
    r"we (?:will|need|want|require))\b",
    re.I,
)
_UNDECIDED = re.compile(
    r"^(?:not sure|unknown|tbd|undecided|still open|to be confirmed)\b", re.I
)
_CHANGE = re.compile(
    r"^(?:add|update|remove|edit|revise|regenerate|rewrite|implement|include)\b",
    re.I,
)
_REFERENCE = re.compile(r"^adopt the same\b.*\bbaseline\b", re.I)
_STOP = set(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "in",
        "into",
        "is",
        "it",
        "of",
        "on",
        "or",
        "per",
        "the",
        "to",
        "with",
        "app",
        "application",
        "formal",
        "decisions",
        "decision",
        "remain",
        "open",
        "require",
        "required",
        "use",
        "should",
        "will",
        "managed",
        "needs",
        "include",
        "specific",
    ]
)


def _terms(text: str) -> set[str]:
    """Extract significant terms for matching a reply to an open question."""
    return {
        word
        for raw in re.findall(r"[a-z][a-z0-9]+", text.lower())
        if raw not in _STOP and (word := raw.removesuffix("s")) not in _STOP
    }


def _equivalent(left: set[str], right: set[str]) -> bool:
    """Share a reply only when differing terms add no new policy dimension."""
    return len(left & right) >= 6 and (left ^ right) <= {"duration", "user", "value"}


def _answerable(text: str) -> bool:
    """Exclude questions, change requests and explicitly undecided replies."""
    return bool(
        text
        and not text.endswith("?")
        and not _QUESTION.match(text)
        and not _UNDECIDED.match(text)
        and not _CHANGE.match(text)
    )


def _targets(title: str, answer: str, questions: dict[str, str]) -> list[str]:
    """Find the unambiguous decision targets for a supplied reply."""
    title_terms = _terms(title)
    answer_terms = _terms(answer)
    # A case ID is exact. It must never be interpreted as a broader policy answer.
    case = _CASE.search(title)
    candidates = {
        key: _terms(question)
        for key, question in questions.items()
        if not _PLAN_NOTE.match(question)
        and (not case or case.group().upper() in _CASE.findall(question.upper()))
    }
    ranked = sorted(
        (
            (2 * len(title_terms & terms) + len(answer_terms & terms), key)
            for key, terms in candidates.items()
            if (
                len(title_terms & terms) >= 2
                or (len(title_terms & terms) >= 1 and len(answer_terms & terms) >= 3)
                or (not title and len(answer_terms & terms) >= 3)
                or case
            )
        ),
        reverse=True,
    )
    if not ranked:
        return []
    score, best = ranked[0]
    equivalents = [
        key
        for key in candidates
        if key == best or _equivalent(candidates[best], candidates[key])
    ]
    if any(score - other < 2 and key not in equivalents for other, key in ranked[1:]):
        return []
    return equivalents


def match_build_reply(
    text: str,
    questions: dict[str, str],
    unanswered: dict[str, str],
) -> tuple[bool, dict[str, str], list[str]]:
    """Identify a decision reply, its assignments, and parts left unsaved."""
    marks = list(_NUMBERED.finditer(text))
    if not marks or text[: marks[0].start()].strip():
        if _DECISION.match(text) and _answerable(text):
            targets = _targets("", text, unanswered)
            if targets:
                return True, dict.fromkeys(targets, text), []
        return False, {}, []

    numbered = list(questions)
    sections = {}
    proposals = defaultdict(list)
    unsaved = set()
    has_answer = False
    for index, mark in enumerate(marks):
        end = marks[index + 1].start() if index + 1 < len(marks) else len(text)
        section = text[mark.end() : end].strip()
        label = _LABEL.match(section)
        title = next((part for part in label.groups() if part), "") if label else ""
        answer = section[label.end() :].strip() if label else section
        sections[index] = text[mark.start() : end].strip()
        number = int(mark[1])
        if not _answerable(answer):
            unsaved.add(index)
            continue
        has_answer = True
        if title:
            targets = _targets(title, answer, questions)
        elif 1 <= number <= len(numbered) and not _PLAN_NOTE.match(
            questions[numbered[number - 1]]
        ):
            targets = [numbered[number - 1]]
        else:
            targets = []
        if not targets:
            unsaved.add(index)
        for key in targets:
            proposals[key].append((index, answer))

    if not has_answer:
        return False, {}, []

    for entries in proposals.values():
        substantive = {body for _, body in entries if not _REFERENCE.match(body)}
        if len(substantive) != 1:
            unsaved.update(index for index, _ in entries)
        else:
            chosen = next(iter(substantive))
            numbers = set(re.findall(r"\b\d+\b", chosen))
            unsaved.update(
                index
                for index, body in entries
                if _REFERENCE.match(body)
                and set(re.findall(r"\b\d+\b", body)) - numbers
            )
    matched = {}
    for key, entries in proposals.items():
        remaining = [body for index, body in entries if index not in unsaved]
        concrete = [body for body in remaining if not _REFERENCE.match(body)]
        if concrete:
            matched[key] = concrete[0]
        else:
            unsaved.update(index for index, _ in entries)
    return True, matched, [sections[index] for index in sorted(unsaved)]
