"""Bind shared decisions to approved rows.

The plan supplies references and ownership. Writers and reviewers read the
original conditions, exceptions and examples from the same Context version.
"""

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from pydantic import Field

from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.requirements.story_scope import WORKSHEET_CASE

if TYPE_CHECKING:
    from core.v1.services.requirements.story_generation import StoryPlan


class SharedDecision(StructuredOutput):
    """Other readers of a decision and the source rows defining its branches."""

    readers: list[str] = Field(min_length=1)
    rule_ids: list[int] = Field(min_length=1)
    example_ids: list[str] = Field(default_factory=list)


@dataclass
class StoryEvidence:
    """Read-only evidence shared at a handoff, separate from scenario ownership."""

    cases: set[str] = field(default_factory=set)
    rules: set[int] = field(default_factory=set)
    peers: set[str] = field(default_factory=set)
    references: set[int] = field(default_factory=set)


def _phrases(text: str) -> set[tuple[str, str, str]]:
    """Index exact phrases without interpreting the business rule."""
    phrases = set()
    for span in re.findall(r"[^\W\d_]+(?:[ \t]+[^\W\d_]+){2,}", text.casefold()):
        words = span.split()
        phrases.update(zip(words[:-2], words[1:-1], words[2:], strict=True))
    return phrases


def _cross_references(
    plan: StoryPlan,
    policies: dict[int, tuple[str, str]],
    index: dict[str, StoryEvidence],
) -> None:
    """Keep uniquely referenced policy text visible across section boundaries."""
    by_phrase = defaultdict(set)
    for uid, (_, text) in policies.items():
        for phrase in _phrases(text.partition(" [source ")[0]):
            by_phrase[phrase].add(uid)
    for story in plan.stories:
        if story.related_story_ids is None or story.unresolved_decisions:
            continue
        evidence = index[story.requirement_id]
        for phrase in _phrases(story.outcome):
            matches = by_phrase.get(phrase)
            if matches and len(matches) == 1:
                uid = next(iter(matches))
                if policies[uid][0] not in story.context_sections:
                    evidence.references.add(uid)


def shared_evidence(
    plan: StoryPlan, content: str, headings: dict[int, tuple[str, int]]
) -> dict[str, StoryEvidence]:
    """Build one index per plan from the approved source, including older plans."""
    index = {row.requirement_id: StoryEvidence() for row in plan.stories}
    explicit = set()
    for row in plan.stories:
        for decision in row.shared_decisions:
            group = {row.requirement_id, *decision.readers}
            for key in group:
                index[key].rules.update(decision.rule_ids)
                index[key].cases.update(decision.example_ids)
                index[key].peers.update(group - {key})
                explicit.update((key, other) for other in group - {key})

    # A legacy or incomplete allocation can split a single worksheet at an
    # inter-story handoff. Use only explicit plan edges and case references
    # in approved policy rows. Never infer business meaning from field names.
    if not headings or plan.assumptions or plan.open_questions:
        return index
    lines = content.splitlines()
    tables = defaultdict(set)
    policies = {}
    for alias, (section, number) in headings.items():
        line = lines[number - 1].removeprefix("- **Supported:** ")
        if case := WORKSHEET_CASE.match(line):
            tables[section].add(case[1])
        else:
            policies[alias] = (section, line)
    _cross_references(plan, policies, index)
    if not tables:
        return index
    stories = {s.requirement_id: s for s in plan.stories}
    ids = set().union(*tables.values())
    pattern = re.compile(
        r"(?<![\w-])(?:" + "|".join(map(re.escape, sorted(ids))) + r")(?![\w-])"
    )
    cited = {uid: set(pattern.findall(line)) for uid, (_, line) in policies.items()}
    assigned = {key: set(pattern.findall(s.outcome)) for key, s in stories.items()}
    for key, row in stories.items():
        for peer in row.related_story_ids or ():
            if (key, peer) in explicit or peer not in stories:
                continue
            for cases in tables.values():
                left, right = cases & assigned[key], cases & assigned[peer]
                if not left or not right or left == right:
                    continue
                # A case ID can also occur in unrelated reports, dashboards
                # and handover instructions. Only follow rules of this pair.
                sections = set(row.context_sections) | set(
                    stories[peer].context_sections
                )
                routes = {
                    uid
                    for uid, refs in cited.items()
                    if refs & (left | right) and policies[uid][0] in sections
                }
                if not routes:
                    continue
                # Preserve the qualifying conditions of the upstream decision
                # even when only the downstream rules name concrete examples.
                upstream = stories[peer]
                rules = routes | {
                    uid
                    for uid, (section, _) in policies.items()
                    if section in upstream.context_sections
                    and (
                        not upstream.context_statement_ids
                        or uid in upstream.context_statement_ids
                    )
                }
                for target, other in ((key, peer), (peer, key)):
                    index[target].cases.update(left | right)
                    index[target].rules.update(rules)
                    index[target].peers.add(other)
    return index
