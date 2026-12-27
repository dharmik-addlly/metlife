"""Build compact advisory history without another inference request.

Extract complete user statements with sequence references, prefer current
decisions and reserve space for different kinds of evidence. Never treat an
old statement as an approved decision or as a tool result.
"""

import re
from collections.abc import Iterable

from pydantic import BaseModel, ConfigDict

CATEGORIES = {
    "constraint": r"\b(?:must not|never|cannot|only|forbidden|exclude)\b|禁止|不可",
    "decision": r"\b(?:decided|chose|agreed|approved|decision|instead)\b|決定|承認済み",
    "pending": r"\b(?:pending|todo|blocked|outstanding|unresolved)\b",
    "completed": r"\b(?:completed|finished|verified|passed|implemented)\b",
    "requirement": r"\b(?:must|required|requirement|shall|needs? to)\b|必須|要件",
    "evidence": r"\b(?:REQ-|STEP-|evidence|source|reference|test case)",
}


class Extract(BaseModel):
    """A verbatim, traceable user statement. A category is only a retrieval hint."""

    model_config = ConfigDict(strict=True, extra="forbid")
    sequence: int
    category: str
    text: str


def terms(query: str) -> list[str]:
    """Limit relevance matching to a few literal terms from the current turn."""
    return list(
        dict.fromkeys(
            word for word in re.findall(r"\w{5,}", query.casefold()) if len(word) <= 64
        )
    )[:6]


def _statements(text: str, budget: int) -> Iterable[str]:
    """Recover complete sentences from paragraphs too large for one record."""
    for line in text.splitlines():
        if len(line.encode()) + 128 <= budget:
            yield line
        else:
            yield from re.split(r"(?<=[.!?])\s+|(?<=[。！？])\s*", line)


def summarize(rows: Iterable[tuple[int, str]], query: str, budget: int) -> str:
    """Pack recent and relevant excerpts fairly, leaving original records intact."""
    if budget < 256:
        return ""
    keywords = terms(query)
    groups: dict[str, dict[str, tuple[int, Extract]]] = {}
    # Even the shortest serialized excerpt needs its sequence and category.
    capacity = max(8, budget // 32)
    for sequence, text in rows:
        for line in _statements(text, budget):
            if not line.strip() or len(line.encode()) > budget:
                continue
            folded = line.casefold()
            hits = sum(word in folded for word in keywords)
            category = next(
                (
                    label
                    for label, pattern in CATEGORIES.items()
                    if re.search(pattern, line, re.I)
                ),
                None,
            )
            # A question about a decision does not establish one.
            if line.rstrip().endswith(("?", "？")):
                category = "question" if hits else None
            if not category and not hits:
                continue
            item = Extract(sequence=sequence, category=category or "related", text=line)
            group = groups.setdefault(item.category, {})
            if line in group and group[line][1].sequence >= sequence:
                continue
            group[line] = (hits, item)
            if len(group) >= 2 * capacity:
                ranked = sorted(
                    group.values(),
                    key=lambda pair: (pair[0], pair[1].sequence),
                    reverse=True,
                )
                groups[item.category] = {
                    pair[1].text: pair for pair in ranked[:capacity]
                }
    ordered = []
    for unique in groups.values():
        group = list(unique.values())
        group.sort(key=lambda pair: (pair[0], pair[1].sequence), reverse=True)
        ordered.extend(
            (i, -hits, -item.sequence, item) for i, (hits, item) in enumerate(group)
        )
    header = "Advisory history (newer and formal records take precedence)"
    used = len(header.encode())
    chosen = []
    seen = set()
    for _, _, _, item in sorted(ordered, key=lambda entry: entry[:3]):
        text = item.model_dump_json()
        size = len(text.encode()) + 1
        if item.text not in seen and used + size <= budget:
            chosen.append((item.sequence, text))
            used += size
            seen.add(item.text)
    return "\n".join([header, *(text for _, text in sorted(chosen))]) if chosen else ""
