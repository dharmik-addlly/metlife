"""Index approved scenarios and route possible authority conflicts to the planner.

Names and verb overlap are retrieval hints only. The planner must verify the
operation, subject, outcome and grant against original evidence. Neither a match
nor an absent match establishes access.
"""

import json
import re
from dataclasses import dataclass

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.schemas import (
    ContextPermission,
    RequirementsBaselineOutput,
)
from core.v1.services.context.package_revision import saved_package
from core.v1.services.requirements.baseline_contract import scenario_conditions


@dataclass(frozen=True, slots=True)
class ScenarioEvidence:
    """Keep exact outcomes, including denials, separately from the trigger."""

    scenario_id: str
    given: str
    trigger: str
    outcome: str
    actors: tuple[str, ...]
    other_grants: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class AuthorityIndex:
    """Ordinal grant IDs are local to the exact approved Context version."""

    grants: dict[int, ContextPermission]
    cases: dict[str, ScenarioEvidence]

    def candidates(self, selected: set[str]) -> dict[str, tuple[int, ...]]:
        """Return only cases needing a role comparison in this prompt."""
        return {
            key: case.other_grants
            for key, case in self.cases.items()
            if case.other_grants and key in selected
        }

    def evidence(self, cases: dict[str, tuple[int, ...]]) -> str:
        """Keep grant scope verbatim and never repeat already supplied case text."""
        keys = sorted({k for group in cases.values() for k in group})
        return json.dumps(
            {
                "cases": cases,
                "grants": {k: self.grants[k].as_text() for k in keys},
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )


def _actions(action: str) -> set[str]:
    """Recognize common conjugations of the lead verb of each listed action."""
    words = set()
    for clause in re.split(r"[,;/]|\band\b", action.casefold()):
        if match := re.match(r"\s*(\w{3,})\b", clause):
            root = match[1]
            words.update((root, root + "s", root + "es"))
            if root.endswith("y"):
                words.add(root[:-1] + "ies")
    return words


def authority_index(
    sources: tuple[AISource, ...], draft: RequirementsBaselineOutput | None = None
) -> AuthorityIndex:
    """Only index unambiguous generated artifacts. Legacy text keeps full review."""
    docs: dict[str, list[str]] = {"context_package": [], "requirement_baseline": []}
    for source in sources:
        if source.category in docs and isinstance(source.content, str):
            docs[source.category].append(source.content)
    if len(docs["context_package"]) != 1 or (
        draft is None and len(docs["requirement_baseline"]) != 1
    ):
        return AuthorityIndex({}, {})
    try:
        package = saved_package(docs["context_package"][0])
    except ValueError:
        return AuthorityIndex({}, {})
    if not package:
        return AuthorityIndex({}, {})
    grants = dict(
        enumerate(
            (
                row.permission
                for section in package.sections
                for row in section.statements
                if row.permission is not None
            ),
            1,
        )
    )
    roles = {
        grant.role: re.compile(r"(?<!\w)" + re.escape(grant.role) + r"(?!\w)", re.I)
        for grant in grants.values()
    }
    actions = {key: _actions(g.action) for key, g in grants.items()}
    cases = {}
    rows = (
        (
            (case.scenario_id, case.given, case.when, case.then)
            for story in draft.requirements
            for case in story.acceptance_scenarios
        )
        if draft is not None
        else scenario_conditions(docs["requirement_baseline"][0])
    )
    for key, given, trigger, outcome in rows:
        if key in cases:
            return AuthorityIndex({}, {})
        actors = tuple(
            role for role, pattern in roles.items() if pattern.search(trigger)
        )
        tokens = set(re.findall(r"\w+", trigger.casefold()))
        matched = [i for i, words in actions.items() if words & tokens]
        others = tuple(
            i
            for i in matched
            if actors
            and grants[i].role not in actors
            and not any(
                grants[j].role in actors and actions[j] & actions[i] & tokens
                for j in matched
            )
        )
        cases[key] = ScenarioEvidence(key, given, trigger, outcome, actors, others)
    return AuthorityIndex(grants, cases)
