"""Select explicit verdicts after a local plan repair.

The independent reviewer always receives the complete candidate and evidence.
Only a complete prior set of verdicts can justify omitting unchanged rows.
"""

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, replace

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.quality_review import COVERAGE_ID
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.context.package_revision import saved_package
from core.v1.services.planning.schemas import TaskPlan
from core.v1.services.planning.validation import requirement_sections

type Subjects = dict[str, tuple[str, str]]
_OWNER = re.compile(
    r"tasks\[(\d+)\]\.source_criteria\[\d+\]\.(?:criterion_indexes|acceptance_criteria)\[\d+\]"
)
_REFERENCE = re.compile(r"\b(?:TASK|REQ|TC|SCR|OBL)-\d+\b", re.IGNORECASE)
_LOCAL = {"description", "acceptance_criteria", "source_criteria", "ui_intent"}


def _planning_quote_ids(stories: str, ledger: str | bytes) -> dict[str, str]:
    """Index single-owner quotes with one exact source and one ledger outcome."""
    rows = json.loads(ledger)
    counts = Counter(row["source_quote"] for row in rows)
    sections = requirement_sections(stories)
    return {
        quote: next(iter(row["outcomes"]))
        for row in rows
        if counts[quote := row["source_quote"]] == 1
        and len(row["outcomes"]) == 1
        and quote in sections.get(row["requirement_id"], "")
    }


def link_planning_rules(sources: tuple[AISource, ...]) -> tuple[AISource, ...]:
    """Link exact ledger quotes while keeping each rule's section and citations."""
    packages = [item for item in sources if item.category == "context_package"]
    ledgers = [item for item in sources if item.category == "planning_obligations"]
    baselines = [item for item in sources if item.category == "requirement_baseline"]
    if len(packages) != 1 or len(ledgers) != 1 or len(baselines) != 1:
        return sources
    source = packages[0]
    if not isinstance(source.content, str) or not isinstance(baselines[0].content, str):
        return sources
    try:
        package = saved_package(source.content)
        quotes = _planning_quote_ids(baselines[0].content, ledgers[0].content)
    except ValueError, TypeError, KeyError, StopIteration:
        return sources
    if not package:
        return sources
    body, separator, register = source.content.partition("\n## Source register\n")
    supported = iter(
        row.text
        for section in package.sections
        for row in section.statements
        if row.classification == "supported"
    )
    lines = []
    prefix = "- **Supported:** "
    for line in body.splitlines(keepends=True):
        if line.startswith(prefix):
            quote = next(supported, "")
            ref = quotes.get(quote)
            if (
                isinstance(ref, str)
                and re.fullmatch(r"OBL-\d+", ref)
                and line.startswith(prefix + quote + " [")
            ):
                line = prefix + ref + line[len(prefix) + len(quote) :]
        lines.append(line)
    shortened = "".join(lines) + separator + register
    if len(shortened) >= len(source.content):
        return sources
    linked = replace(source, content=shortened, cacheable=False, evidence_index=None)
    return tuple(
        sorted(
            (linked if item is source else item for item in sources),
            key=lambda s: not s.cacheable,
        )
    )


@dataclass(frozen=True)
class PlanReview:
    """Remember one rejected, fully validated plan during its own repair loop."""

    plan: TaskPlan
    subjects: Subjects
    supplemental: tuple[AISource, ...]
    verdict: ArtifactQualityReview

    def pending(
        self,
        after: TaskPlan,
        subjects: Subjects,
        supplemental: tuple[AISource, ...],
        evidence: tuple[AISource, ...],
    ) -> Subjects:
        """Include connected owners, every failed row and all test prerequisites."""
        if (
            supplemental != self.supplemental
            or self.subjects != subjects
            or len(self.plan.tasks) != len(after.tasks)
            or self.plan.model_dump(exclude={"tasks"})
            != after.model_dump(exclude={"tasks"})
            or after.open_decisions
            or any(d.status != "consistent" for d in self.verdict.decision_checks)
        ):
            return subjects

        verdicts = {}
        for row in self.verdict.coverage:
            match = COVERAGE_ID.match(row.evidence)
            if not match or match[1] in verdicts:
                return subjects
            verdicts[match[1]] = row.status
        if verdicts.keys() != subjects.keys():
            return subjects

        baselines = [
            s.content for s in evidence if s.category == "requirement_baseline"
        ]
        if len(baselines) != 1 or not isinstance(baselines[0], str):
            return subjects
        sections = requirement_sections(baselines[0])
        affected = set()
        connections = defaultdict(set)
        for i, (old, new) in enumerate(zip(self.plan.tasks, after.tasks, strict=True)):
            if new.open_decisions or new.blockers:
                return subjects
            if old != new:
                if old.model_dump(exclude=_LOCAL) != new.model_dump(exclude=_LOCAL):
                    return subjects
                affected.add(i)
            # Inspect both texts so removing a reference invalidates its former peers.
            references = set(_REFERENCE.findall(old.model_dump_json()))
            for owner in new.requirement_ids:
                if owner not in sections:
                    return subjects
                references.update(_REFERENCE.findall(sections[owner]))
            if old != new:
                references.update(_REFERENCE.findall(new.model_dump_json()))
            for key in (
                *references,
                new.task_id,
                *new.depends_on,
                *new.requirement_ids,
                *new.test_ids,
                *new.data_references,
            ):
                connections[key.strip().casefold()].add(i)
            for key in new.write_keys:
                connections[key].add(i)
        if not affected:
            return subjects

        owners = {}
        required = set()
        for key, (path, _) in subjects.items():
            if key.startswith("TC-"):
                required.add(key)
                if verdicts[key] != "covered":
                    return subjects
                continue
            if not re.fullmatch(r"OBL-\d+", key):
                return subjects
            indices = set()
            for part in path.split(", "):
                match = _OWNER.fullmatch(part)
                if not match or int(match[1]) >= len(after.tasks):
                    return subjects
                indices.add(int(match[1]))
            connections[key.casefold()].update(indices)
            owners[key] = indices
            if verdicts[key] != "covered":
                affected.update(indices)
        for finding in self.verdict.findings:
            match = re.match(r"tasks\[(\d+)\](?:\.|$)", finding.location)
            if not match or int(match[1]) >= len(after.tasks):
                return subjects
            affected.add(int(match[1]))
            for key in _REFERENCE.findall(finding.model_dump_json()):
                if key.casefold() not in connections:
                    return subjects
                affected.update(connections[key.casefold()])

        # Traverse the bipartite graph once, including transitive prerequisites.
        groups = defaultdict(list)
        for name, peers in connections.items():
            if len(peers) > 1:
                for index in peers:
                    groups[index].append(name)
        todo = list(affected)
        while todo:
            for name in groups[todo.pop()]:
                peers = connections.pop(name, set())
                todo.extend(peers - affected)
                affected.update(peers)
        required.update(key for key, indices in owners.items() if indices & affected)
        return {k: v for k, v in subjects.items() if k in required} or subjects
