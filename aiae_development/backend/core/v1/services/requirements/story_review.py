"""Check single stories, assembled baselines and proven local changes.

Check story dependencies and shared scenarios before narrowing review.
Return to full review when a change crosses the verified scope.
"""

import hashlib
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
)
from core.v1.services.agents.runtime.quality_review import (
    COVERAGE_ID,
    InvalidReviewResponseError,
    QualityReviewError,
    _candidate_locations,
    candidate_pointer,
    requirement_references,
    review_artifact,
    source_need_inventory,
)
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    CoverageCheck,
    ReviewFinding,
)
from core.v1.services.agents.runtime.schemas import (
    RequirementOutput,
    RequirementsBaselineOutput,
)
from core.v1.services.requirements.story_checks import _story_risks
from core.v1.services.requirements.story_coverage import (
    _case_labels,
    _unchanged_case_proofs,
    case_fields,
)
from core.v1.services.requirements.story_scope import compact_sources
from core.v1.storage.artifact_storage import ArtifactStorage

if TYPE_CHECKING:
    from core.v1.services.requirements.story_generation import PlannedStory, StoryPlan

_LINK = re.compile(r"\b(?:[A-Z][A-Z0-9_]*-\d+(?:-SC-\d+)?|T\d+)\b")


@dataclass(frozen=True)
class StoryCorrections:
    """Proofs from a complete first review and the exact text that changed."""

    retained: dict[str, CoverageCheck]
    edits: dict[str, tuple[str, str]]
    prior_matches: dict[str, str]
    candidate_hash: str
    visible: dict[str, int] | None = None
    challenge_rows: tuple[str, ...] = ()

    def followup_proofs(
        self,
        failure: QualityReviewError,
        candidate: RequirementsBaselineOutput,
        required: set[str],
    ) -> tuple[CoverageCheck, ...]:
        """Keep prior proofs only for a new omission in one corrected rule."""
        review = failure.review
        if (
            not failure.usage
            or len(review.findings) != 1
            or review.decision_checks
            or getattr(failure, "rejected_candidate_hash", None)
            != hashlib.sha256(candidate.model_dump_json().encode()).hexdigest()
        ):
            return ()
        finding = review.findings[0]
        subject = COVERAGE_ID.match(finding.evidence)
        owners = {
            row.requirement_id: f"/requirements/{i}/"
            for i, row in enumerate(candidate.requirements)
        }
        prior_path = self.prior_matches.get(subject[1]) if subject else None
        if (
            not subject
            or not prior_path
            or not (
                prior_path == finding.location
                or prior_path.startswith(finding.location + "/")
            )
            or len(owners) != len(candidate.requirements)
            or finding.item_key not in owners
            or not finding.location.startswith(owners[finding.item_key])
            or not re.fullmatch(
                r"/requirements/\d+/implementation_details(?:/\d+/detail)?",
                finding.location,
            )
        ):
            return ()
        # Include every saved decision, story, source and prior edit exactly
        # once. No stale references, ambiguous IDs or pending edits can carry.
        expected = required | owners.keys() | self.edits.keys()
        fields = _candidate_locations(candidate.model_dump())
        for row in (*review.coverage, *self.retained.values()):
            key = COVERAGE_ID.match(row.evidence)
            if not key or key[1] not in expected:
                return ()
            name = key[1]
            expected.remove(name)
            path = row.candidate_location
            if name == subject[1]:
                if row.status != "missing" or path != finding.location:
                    return ()
            elif (
                row.status != "covered"
                or not row.candidate_quote
                or row.candidate_quote != fields.get(path)
                or (name in self.edits and path != self.edits[name][0])
                or (name in owners and not path.startswith(owners[name]))
            ):
                return ()
        return () if expected else tuple(self.retained.values())

    def guidance(self) -> AIMessage:
        """Describe the edited fields that require fresh proof."""
        return AIMessage(
            "user",
            render_prompt(
                "requirements/story_generation_messages",
                "review_corrected_fields",
                edits=json.dumps(self.edits, ensure_ascii=False),
            ),
        )

    def verified(
        self, result: AIResult, *, required: set[str] | None = None
    ) -> AIResult | None:
        """Only a fresh verdict at each edited field can close this repair."""
        review = result.output
        if review.findings or any(
            c.status != "consistent" for c in review.decision_checks
        ):
            return None
        proven = {}
        retained = self.retained.copy()
        seen = set()
        for row in review.coverage:
            if row.status != "covered":
                return None
            subject = COVERAGE_ID.match(row.evidence)
            if not subject:
                continue
            key = subject[1]
            if required and key in required:
                if key in seen:
                    return None
                seen.add(key)
            if (
                self.visible
                and key in self.visible
                and not row.candidate_location.startswith(
                    f"/requirements/{self.visible[key]}/"
                )
            ):
                return None
            retained.pop(key, None)
            if key in self.edits:
                if key in proven or row.status != "covered":
                    return None
                proven[key] = row.candidate_location
        if required and seen != required:
            return None
        if proven != {key: edit[0] for key, edit in self.edits.items()}:
            return None
        merged = review.model_copy(
            update={"coverage": [*review.coverage, *retained.values()]}
        )
        return replace(
            result,
            output=merged,
            response_hash=hashlib.sha256(merged.model_dump_json().encode()).hexdigest(),
        )


def _connected(
    rows: list[PlannedStory] | list[RequirementOutput],
    roots: set[int],
    rule_owners: tuple[tuple[int, str], ...] = (),
) -> set[int]:
    """Follow shared evidence and incoming and outgoing dependencies to closure."""
    links = []
    owners = defaultdict(set)
    # Rule ownership can connect otherwise independent writers. This survives
    # assembly even when their prose omits the other story's ID.
    by_story = defaultdict(set)
    for line, owner in rule_owners:
        by_story[owner].add(f"source-line:{line}")
    for index, row in enumerate(rows):
        keys = _links(row) | {row.requirement_id}
        keys.update(by_story[row.requirement_id])
        if isinstance(row, RequirementOutput):
            keys.update(row.dependencies)
        else:
            keys.update(row.answer_ids)
            keys.update(row.related_story_ids or ())
            keys.update(f"statement:{n}" for n in row.context_statement_ids)
            for link in row.shared_decisions:
                keys.update(f"statement:{n}" for n in link.rule_ids)
                keys.update(link.readers)
                keys.update(link.example_ids)
            if not row.context_statement_ids:
                keys.update(f"section:{s}" for s in row.context_sections)
        links.append(keys)
        for key in keys:
            owners[key].add(index)
    visible = roots.copy()
    pending = list(roots)
    while pending:
        for key in links[pending.pop()]:
            direct = owners.pop(key, set()) - visible
            visible.update(direct)
            pending.extend(direct)
    return visible


def _correction_scope(
    before: RequirementsBaselineOutput,
    failure: QualityReviewError,
    labelled: AIRequest,
    required: set[str],
    changed: set[str],
    retained: dict[str, CoverageCheck],
    rule_owners: tuple[tuple[int, str], ...],
) -> tuple[dict[str, int], dict[str, CoverageCheck]] | None:
    """Hide only independent rows with both a prior owner and source verdict."""
    rows = before.requirements
    owners = {row.requirement_id: i for i, row in enumerate(rows)}
    if (
        before.assumptions
        or any(f.severity == "blocker" for f in failure.review.findings)
        or any(_story_risks(rows[owners[key]]) for key in changed)
        or not required.issuperset(source_need_inventory(labelled.sources))
        or getattr(failure, "rejected_candidate_hash", None)
        != hashlib.sha256(before.model_dump_json().encode()).hexdigest()
    ):
        return None
    roots = {owners[key] for key in changed}
    # All answers and unretained source obligations need their original
    # owners in view. Incomplete, stale or ambiguous bindings keep all rows.
    locations = _candidate_locations(before.model_dump())
    proofs = {}
    evidenced = set()
    for proof in failure.review.coverage:
        subject = COVERAGE_ID.match(proof.evidence)
        path = proof.candidate_location
        owner = re.match(r"^/requirements/(\d{1,6})/", path)
        if (
            not subject
            or subject[1] in proofs
            or not owner
            or not proof.candidate_quote
            or proof.candidate_quote != locations.get(path)
        ):
            return None
        key, index = subject[1], int(owner[1])
        proofs[key] = proof
        if key in owners:
            if index != owners[key] or proof.status != "covered":
                return None
        elif key in retained:
            evidenced.add(index)
        else:
            roots.add(index)
    if proofs.keys() != required | owners.keys():
        return None
    roots.update(
        i for i, row in enumerate(rows) if i not in evidenced or _story_risks(row)
    )
    visible = _connected(rows, roots, rule_owners)
    if len(visible) == len(rows):
        return None
    return {key: i for key, i in owners.items() if i in visible}, {
        key: proofs[key].model_copy(update={"candidate_reference": None})
        for key, i in owners.items()
        if i not in visible
    }


def scenario_addition_target(
    finding: ReviewFinding, coverage: list[CoverageCheck]
) -> str | None:
    """A missing example may cite the rule it proves as its evidence location."""
    rule = re.fullmatch(
        r"(/requirements/\d{1,6})/implementation_details/\d{1,6}(?:/detail)?",
        finding.location,
    )
    if (
        not rule
        or not finding.item_key
        or finding.severity == "blocker"
        or finding.confidence != "high"
        or not any(
            check.status == "missing"
            and check.evidence == finding.evidence
            and check.candidate_location == finding.location
            for check in coverage
        )
    ):
        return None
    collection = f"{rule[1]}/acceptance_scenarios"
    correction = finding.correction.replace(r"\/", "/")
    # An explicit choice between extending an example and adding one lets us
    # preserve the existing example. Reject additional or foreign edit paths.
    match = re.match(
        rf"(?:extend {collection}/\d+ or )?(?:add|append|create) "
        rf"(?:an? )?(?:acceptance )?scenario (?:to|in) {collection}(?![\w/-])",
        correction,
        re.I,
    )
    if not match or re.search(r"(?<![\w/])/?requirements/", correction[match.end() :]):
        return None
    return collection


def scenario_recheck_rows(
    before: RequirementsBaselineOutput,
    after: RequirementsBaselineOutput,
    failure: QualityReviewError,
) -> tuple[str, ...]:
    """Revisit every edited and disputed example after a completed challenge."""
    if (
        failure.rejected_candidate_hash
        != hashlib.sha256(before.model_dump_json().encode()).hexdigest()
        or not failure.review.findings
        or failure.review.decision_checks
        or before.open_questions
        or before.assumptions
        or before.model_dump(exclude={"requirements"})
        != after.model_dump(exclude={"requirements"})
        or len(before.requirements) != len(after.requirements)
    ):
        return ()
    changed = set()
    owners = {}
    additions = Counter()
    for i, (old, new) in enumerate(
        zip(before.requirements, after.requirements, strict=True)
    ):
        # Any change to rules, dependencies or assignments merits a fresh search.
        count = len(old.acceptance_scenarios)
        if old != new:
            existing = new.model_copy(
                update={"acceptance_scenarios": new.acceptance_scenarios[:count]}
            )
            if (
                old.model_copy(
                    update={"acceptance_scenarios": new.acceptance_scenarios}
                )
                != new
                or not _stable(old, existing)
                or len({s.scenario_id for s in new.acceptance_scenarios})
                != len(new.acceptance_scenarios)
            ):
                return ()
        for j, scenario in enumerate(new.acceptance_scenarios):
            path = f"/requirements/{i}/acceptance_scenarios/{j}"
            if scenario.coverage_status == "specified":
                owners[path] = new.requirement_id
            if j >= count:
                if not scenario.scenario_id.startswith(new.requirement_id + "-SC-"):
                    return ()
                additions[new.requirement_id, path.rpartition("/")[0]] += 1
            elif scenario == old.acceptance_scenarios[j]:
                continue
            if path not in owners:
                return ()
            changed.add(path)
    if not changed:
        return ()
    # A writer can leave a finding untouched. It still needs a fresh verdict.
    for finding in failure.review.findings:
        collection = scenario_addition_target(finding, failure.review.coverage)
        if collection:
            additions[finding.item_key, collection] -= 1
            continue
        row, _, field = finding.location.rpartition("/")
        if (
            not finding.item_key
            or owners.get(row) != finding.item_key
            or field not in {"given", "when", "then", "coverage_rationale"}
        ):
            return ()
        changed.add(row)
    return () if any(additions.values()) else tuple(sorted(changed))


def counterexample_corrections(
    before: RequirementsBaselineOutput,
    after: RequirementsBaselineOutput,
    failure: QualityReviewError,
    required: set[str],
    *,
    labelled: AIRequest | None = None,
    rule_owners: tuple[tuple[int, str], ...] = (),
) -> StoryCorrections | None:
    """Reuse exact primary proofs after a bound rule or example repair.

    The changed stories and every decision still require fresh primary proof.
    A changed rule always requires a full independent counterexample pass.
    """
    primary = getattr(failure, "verified_primary", None)
    if (
        not isinstance(primary, ArtifactQualityReview)
        or primary.findings
        or primary.decision_checks
        or not failure.review.findings
        or getattr(failure, "rejected_candidate_hash", None)
        != hashlib.sha256(before.model_dump_json().encode()).hexdigest()
        or before.open_questions
        or before.assumptions
        or before.model_dump(exclude={"requirements"})
        != after.model_dump(exclude={"requirements"})
        or len(before.requirements) != len(after.requirements)
    ):
        return None
    owners = {r.requirement_id: i for i, r in enumerate(before.requirements)}
    if len(owners) != len(before.requirements):
        return None
    changed = set()
    edits = {}
    rule_changed = False
    changed_rows = scenario_recheck_rows(before, after, failure)
    # Only the independent scenario challenge can cover the effect of an
    # example change on other stories. Keep the policy and ownership proofs
    # when those fields are identical, even across connected stories.
    scenario_only = bool(changed_rows and getattr(failure, "challenge_scope", None))
    for i, (old, new) in enumerate(
        zip(before.requirements, after.requirements, strict=True)
    ):
        if old == new:
            continue
        if (
            old.model_dump(exclude={"acceptance_scenarios", "implementation_details"})
            != new.model_dump(
                exclude={"acceptance_scenarios", "implementation_details"}
            )
            or len(old.implementation_details) != len(new.implementation_details)
            or len(old.acceptance_scenarios) > len(new.acceptance_scenarios)
            or len({s.scenario_id for s in new.acceptance_scenarios})
            != len(new.acceptance_scenarios)
            or _links(old) != _links(new)
        ):
            return None
        changed.add(old.requirement_id)
        for j, (prior, current) in enumerate(
            zip(old.implementation_details, new.implementation_details, strict=True)
        ):
            if prior == current:
                continue
            path = f"/requirements/{i}/implementation_details/{j}/detail"
            if (
                prior.status != "specified"
                or prior.model_dump(exclude={"detail"})
                != current.model_dump(exclude={"detail"})
                or not any(
                    f.item_key == old.requirement_id and f.location == path
                    for f in failure.review.findings
                )
            ):
                return None
            rule_changed = True
            edits[f"EDIT-{len(edits) + 1}"] = (path, prior.detail)
        for j, scenario in enumerate(new.acceptance_scenarios):
            if j >= len(old.acceptance_scenarios):
                if (
                    scenario.coverage_status != "specified"
                    or not scenario.scenario_id.startswith(old.requirement_id + "-SC-")
                    or scenario.scenario_id in required
                    or scenario.scenario_id in edits
                ):
                    return None
                edits[scenario.scenario_id] = (
                    f"/requirements/{i}/acceptance_scenarios/{j}/then",
                    "",
                )
                continue
            prior = old.acceptance_scenarios[j]
            if prior == scenario:
                continue
            editable = ("given", "when", "then", "coverage_rationale")
            if prior.model_dump(exclude=set(editable)) != scenario.model_dump(
                exclude=set(editable)
            ):
                return None
            for field in editable:
                old_value = getattr(prior, field)
                if old_value != getattr(scenario, field):
                    edits[f"EDIT-{len(edits) + 1}"] = (
                        f"/requirements/{i}/acceptance_scenarios/{j}/{field}",
                        old_value,
                    )
    if not edits or changed != {f.item_key for f in failure.review.findings}:
        return None
    fields = _candidate_locations(before.model_dump())
    if any(
        not (scenario_only and scenario_addition_target(f, failure.review.coverage))
        and (
            not re.fullmatch(
                rf"/requirements/{owners[f.item_key]}/(?:implementation_details/\d+/detail|acceptance_scenarios(?:/\d+/(?:given|when|then|coverage_rationale))?)",
                f.location,
            )
            or f.severity == "blocker"
            or f.location not in fields
        )
        for f in failure.review.findings
    ):
        return None
    expected = required | owners.keys()
    retained = {}
    prior_edits = set()
    affected = {owners[key] for key in changed}
    if labelled:
        # Reopen dependent stories and shared business IDs. A worksheet
        # reviewer may still reuse an identical, independently bound example.
        affected = _connected(before.requirements, affected, rule_owners)
    for row in primary.coverage:
        key = COVERAGE_ID.fullmatch(row.evidence)
        path = re.match(r"^/requirements/(\d+)/", row.candidate_location)
        if (
            not key
            or not path
            or row.status != "covered"
            or not row.candidate_quote
            or row.candidate_quote != fields.get(row.candidate_location)
        ):
            return None
        if key[1] not in expected:
            # A previous focused review may have proven individual edits.
            # Their aliases are local to that pass. Verify the original
            # field, but never count an old edit as a new obligation.
            if key[1] in prior_edits or not _prior_edit_proof(
                before, key[1], row.candidate_location
            ):
                return None
            prior_edits.add(key[1])
            continue
        expected.remove(key[1])
        if key[1] in owners and owners[key[1]] != int(path[1]):
            return None
        if not key[1].startswith("CHECK_"):
            continue
        if scenario_only:
            if "/acceptance_scenarios/" in row.candidate_location:
                continue
        elif int(path[1]) in affected:
            continue
        retained[key[1]] = row.model_copy(update={"candidate_reference": None})
    if expected:
        return None
    if labelled and len(labelled.sources) == 1:
        source = labelled.sources[0]
        if (
            not rule_changed
            and source.category == "context_package"
            and isinstance(source.content, str)
        ):
            # A changed example does not invalidate the other named examples
            # of its owner. Reuse only complete, unchanged worksheet rows.
            lines = source.content.splitlines()
            inventory = source_need_inventory(labelled.sources)
            worksheets = {}
            for n, line in enumerate(lines, 1):
                if not case_fields(line):
                    continue
                name = line.removeprefix("- **Supported:** ").partition(": ")[0]
                keys = {name, *_case_labels(line)}
                if inventory.get(name) == line and keys <= required:
                    worksheets[n] = keys
            for rows in _unchanged_case_proofs(
                (labelled, primary),
                labelled,
                before,
                after,
                worksheets,
                lines,
                required,
            ).values():
                retained.update(
                    (row.evidence, row.model_copy(update={"candidate_reference": None}))
                    for row in rows
                )
    if len(retained) <= len(edits):
        return None
    # Include earlier disputes even when a different row of the same story
    # changed. A rule finding needs a full challenge regardless of the repair.
    changed_rows = set(changed_rows)
    if not rule_changed and all(
        "/acceptance_scenarios" in f.location for f in failure.review.findings
    ):
        changed_rows.update(path.rpartition("/")[0] for path, _ in edits.values())
        changed_rows.update(
            finding.location.rpartition("/")[0]
            for finding in failure.review.findings
            if not finding.location.endswith("/acceptance_scenarios")
        )
    return StoryCorrections(
        retained,
        edits,
        {},
        hashlib.sha256(after.model_dump_json().encode()).hexdigest(),
        challenge_rows=tuple(sorted(changed_rows)),
    )


def _prior_edit_proof(
    baseline: RequirementsBaselineOutput, key: str, location: str
) -> bool:
    """Recognize only a field edit or the exact outcome of an appended case."""
    if re.fullmatch(r"EDIT-[1-9]\d*", key):
        return bool(
            re.fullmatch(
                r"/requirements/\d+/(?:implementation_details/\d+/detail|acceptance_scenarios/\d+/(?:given|when|then|coverage_rationale))",
                location,
            )
        )
    match = re.fullmatch(
        r"/requirements/(\d+)/acceptance_scenarios/(\d+)/then", location
    )
    if match is None:
        return False
    # The caller has already verified the field and its exact quoted value.
    index, row = map(int, match.groups())
    story = baseline.requirements[index]
    return (
        key.startswith(story.requirement_id + "-SC-")
        and story.acceptance_scenarios[row].scenario_id == key
    )


def story_corrections(
    before: RequirementsBaselineOutput,
    after: RequirementsBaselineOutput,
    failure: QualityReviewError,
    required: set[str],
    *,
    labelled: AIRequest | None = None,
    carried: tuple[CoverageCheck, ...] = (),
    resumed: bool = False,
    rule_owners: tuple[tuple[int, str], ...] = (),
) -> StoryCorrections | None:
    """Reuse unchanged owners' exact source proofs for the same approved inputs.

    Every edit, answer and unresolved proof needs fresh evidence. Keep the
    complete candidate for structural changes or uncertain dependencies.
    """
    if getattr(failure, "verified_primary", None) is not None:
        return counterexample_corrections(
            before, after, failure, required, labelled=labelled, rule_owners=rule_owners
        )
    if resumed:
        return None
    old, rows = before.requirements, after.requirements
    review = failure.review
    if (
        not required
        or len(rows) < 3
        or len(rows) != len(old)
        or before.open_questions
        or after.open_questions
        or before.assumptions != after.assumptions
        or review.decision_checks
        or not failure.usage
        or not review.findings
        or len({r.requirement_id for r in rows}) != len(rows)
    ):
        return None
    changed = {r.requirement_id for i, r in enumerate(rows) if old[i] != r}
    if not changed or changed != {f.item_key for f in review.findings}:
        return None
    if labelled and any(
        key not in required
        for message in labelled.messages
        for key, _, _ in message.decision_records
    ):
        return None
    # Restoring a source citation needs fresh proof for that clause and all
    # owners that cite it. A new story link or an unknown ID is never local.
    added = set().union(
        *(_links(b) - _links(a) for a, b in zip(old, rows, strict=True) if a != b)
    )
    recheck = {
        key
        for finding in review.findings
        for key in re.findall(r"\bCHECK_\d+\b", finding.evidence)
    }
    if added:
        if not labelled or len(labelled.sources) != 1:
            return None
        source = labelled.sources[0]
        if source.category != "context_package" or not isinstance(source.content, str):
            return None
        found = set()
        for line in source.content.splitlines():
            key = re.search(r" \[(CHECK_\d+)\]$", line)
            if key and key[1] in required and line.startswith("- **Supported:** "):
                refs = added.intersection(_LINK.findall(line))
                if refs:
                    found.update(refs)
                    recheck.add(key[1])
        if found != added or any(k.startswith(("REQ-", "TC-")) for k in added):
            return None
        changed.update(r.requirement_id for r in rows if added.intersection(_links(r)))
    fields = {}
    edits = {}
    for i, row in enumerate(rows):
        prior = old[i]
        count = len(prior.acceptance_scenarios)
        appended = row.acceptance_scenarios[count:]
        detail_count = len(prior.implementation_details)
        new_details = row.implementation_details[detail_count:]
        existing = row.model_copy(
            update={
                "acceptance_scenarios": row.acceptance_scenarios[:count],
                "implementation_details": row.implementation_details[:detail_count],
            }
        )
        if new_details and (
            not labelled
            or getattr(failure, "rejected_candidate_hash", None)
            != hashlib.sha256(before.model_dump_json().encode()).hexdigest()
            or not any(
                finding.item_key == row.requirement_id
                and finding.location == f"/requirements/{i}/implementation_details"
                for finding in review.findings
            )
            or any(not detail.detail.strip() for detail in new_details)
        ):
            return None
        if not _stable(prior, existing, citations=added) or prior.title != row.title:
            return None
        root = f"/requirements/{i}"
        fields[f"{root}/description"] = (row.requirement_id, row.description)
        for j, detail in enumerate(row.implementation_details):
            fields[f"{root}/implementation_details/{j}/detail"] = (
                row.requirement_id,
                detail.detail,
            )
        if row == prior:
            continue
        if (
            prior.description != row.description
            or (
                appended
                and (
                    not labelled
                    or carried
                    or _story_risks(row)
                    or _story_risks(prior)
                    or getattr(failure, "rejected_candidate_hash", None)
                    != hashlib.sha256(before.model_dump_json().encode()).hexdigest()
                )
            )
            or any(d.status != "specified" for d in row.implementation_details)
            or any(s.coverage_status != "specified" for s in row.acceptance_scenarios)
        ):
            return None
        for j, _ in enumerate(new_details, detail_count):
            edits[f"EDIT-{len(edits) + 1}"] = (
                f"{root}/implementation_details/{j}/detail",
                "",
            )
        for j, scenario in enumerate(appended, count):
            if scenario.scenario_id in required or scenario.scenario_id in edits:
                return None
            edits[scenario.scenario_id] = (f"{root}/acceptance_scenarios/{j}/then", "")
        for name, editable in (
            ("implementation_details", ("detail",)),
            ("acceptance_scenarios", ("given", "when", "then", "coverage_rationale")),
        ):
            for j, (a, b) in enumerate(
                zip(getattr(prior, name), getattr(existing, name), strict=True)
            ):
                if a == b:
                    continue
                if a.model_dump(exclude=set(editable)) != b.model_dump(
                    exclude=set(editable)
                ):
                    return None
                for field in editable:
                    if (value := getattr(a, field)) != getattr(b, field):
                        edits[f"EDIT-{len(edits) + 1}"] = (
                            f"{root}/{name}/{j}/{field}",
                            value,
                        )
    seen = set()
    retained = {}
    prior_matches = {}
    edited_fields = set(edits.values())
    for proof in (*review.coverage, *carried):
        subject = COVERAGE_ID.match(proof.evidence)
        if not subject or subject[1] not in required:
            continue
        key = subject[1]
        if key in seen:
            return None
        seen.add(key)
        if not key.startswith("CHECK_"):
            # A disputed formal decision needs a full policy comparison.
            if proof.status != "covered":
                return None
            continue
        if key in recheck or proof.status != "covered":
            continue
        field = fields.get(proof.candidate_location)
        if (proof.candidate_location, proof.candidate_quote) in edited_fields or (
            field
            and field[0] in changed
            and proof.candidate_quote == field[1]
            and "/implementation_details/" in proof.candidate_location
        ):
            prior_matches[key] = proof.candidate_location
        if field and field[0] not in changed and proof.candidate_quote == field[1]:
            retained[key] = proof.model_copy(update={"candidate_reference": None})
    if seen != required or not edits:
        return None
    visible = None
    if labelled and not carried and not added:
        scope = _correction_scope(
            before, failure, labelled, required, changed, retained, rule_owners
        )
        if scope:
            visible, owners = scope
            # The graph includes transitive dependants and all owners of
            # saved answers. Recheck their source clauses even when the
            # quoted description did not change alongside a scenario.
            retained = {
                key: proof
                for key, proof in retained.items()
                if fields[proof.candidate_location][0] not in visible
            }
            retained.update(owners)
    if visible is None and any(key.startswith("REQ-") for key in edits):
        # An appended scenario can interact with every other story. Without
        # provably independent owners, require a complete comparison.
        return None
    if visible is None and len(retained) <= len(edits):
        return None
    return StoryCorrections(
        retained,
        edits,
        prior_matches,
        hashlib.sha256(after.model_dump_json().encode()).hexdigest(),
        visible,
    )


def story_review_instruction(*, single: bool) -> str:
    """Give each reviewer its actual scope and the same business checks."""
    return "\n\n".join(
        (
            load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT),
            render_prompt(
                "requirements/story_generation_messages",
                "review_one_story" if single else "review_consistency",
            ),
            render_prompt("shared/artifact_review_messages", "stories"),
            render_prompt("requirements/story_generation_messages", "story_verdicts"),
        )
    )


def story_review_request(request: AIRequest) -> AIRequest:
    """Bind cached checks to the writer contract without sending its text again."""
    contract = f"{request.prompt_version}\0{request.system_instruction}".encode()
    return replace(
        request, prompt_version=f"story-check-v1-{hashlib.sha256(contract).hexdigest()}"
    )


def _links(row: PlannedStory | RequirementOutput) -> set[str]:
    """Include dependencies, business IDs and shared acceptance cases."""
    return {key.partition("-SC-")[0] for key in _LINK.findall(row.model_dump_json())}


def _stable(
    old: PlannedStory | RequirementOutput,
    new: PlannedStory | RequirementOutput,
    *,
    citations: frozenset[str] | set[str] = frozenset(),
) -> bool:
    """Reject changes to scope, ownership, decision status and scenario identity."""
    prior, current = _links(old), _links(new)
    if prior - current or not current - prior <= citations:
        return False
    if isinstance(old, RequirementOutput):
        editable = {
            "title",
            "description",
            "implementation_details",
            "acceptance_scenarios",
        }
        # A new boundary example can close a local finding. Require its own
        # outcome proof below, and retain every prior scenario in order.
        existing = len(old.acceptance_scenarios)
        appended = new.acceptance_scenarios[existing:]
        if len(appended) > 1 or any(
            item.scenario_type != "boundary"
            or item.coverage_status != "specified"
            or not item.scenario_id.startswith(old.requirement_id + "-SC-")
            or any(item.scenario_id == s.scenario_id for s in old.acceptance_scenarios)
            for item in appended
        ):
            return False
        if [
            (s.scenario_id, s.scenario_type, s.coverage_status)
            for s in old.acceptance_scenarios
        ] != [
            (s.scenario_id, s.scenario_type, s.coverage_status)
            for s in new.acceptance_scenarios[:existing]
        ] or [(d.area, d.status) for d in old.implementation_details] != [
            (d.area, d.status) for d in new.implementation_details
        ]:
            return False
    else:
        editable = {"title", "outcome"}
    return old.model_dump(exclude=editable) == new.model_dump(exclude=editable)


def _story_field_owner(
    path: str, owners: dict[str, int], rows: list[RequirementOutput]
) -> int | None:
    """Recognize a keyed field only when its exact story and position exist."""
    if "/" in path:
        match = re.fullmatch(
            r"(REQ-\d+)/(implementation_details|acceptance_scenarios)/(\d{1,6})/(\w+)",
            path,
        )
        if not match or (index := owners.get(match[1])) is None:
            return None
        items = getattr(rows[index], match[2])
        offset = int(match[3])
        if offset >= len(items) or match[4] not in type(items[offset]).model_fields:
            return None
        return index
    match = re.fullmatch(
        r"(REQ-\d+)\.(?:(title|description)|(implementation_details|acceptance_scenarios)\[(\d{1,6})\])",
        path,
    )
    if not match or (index := owners.get(match[1])) is None:
        return None
    if match[3] and int(match[4]) >= len(getattr(rows[index], match[3])):
        return None
    return index


def _scope(
    before: StoryPlan | RequirementsBaselineOutput,
    after: StoryPlan | RequirementsBaselineOutput,
    failure: QualityReviewError,
) -> tuple[str, set[int], dict[str, int]] | None:
    """Return absolute candidate positions and one required proof per prior finding."""
    review = failure.review
    if (
        type(before) is not type(after)
        or not failure.usage
        or before.open_questions != after.open_questions
        or before.assumptions != after.assumptions
        or any(c.status != "consistent" for c in review.decision_checks)
        or any(c.status == "conflict" for c in review.coverage)
    ):
        return None
    field = (
        "requirements" if isinstance(after, RequirementsBaselineOutput) else "stories"
    )
    old, rows = getattr(before, field), getattr(after, field)
    if len(old) != len(rows) or len(rows) < 3:
        return None
    changed = {i for i, row in enumerate(rows) if row != old[i]}
    if not changed or any(not _stable(old[i], rows[i]) for i in changed):
        return None
    owners = {row.requirement_id: i for i, row in enumerate(rows)}
    if len(owners) != len(rows):
        return None
    checks = {}
    for n, finding in enumerate(review.findings, 1):
        # An advisory comment on unchanged text cannot invalidate an otherwise
        # complete review. Every edited row still needs a material finding.
        if finding.severity == "minor" and all(
            c.status == "covered" for c in review.coverage
        ):
            continue
        path = candidate_pointer(finding.location, type(after).__name__)
        if path.startswith("ref:") and isinstance(before, RequirementsBaselineOutput):
            # Accept only a checked handle and same-owner scenario collection.
            scoped = re.fullmatch(
                r"ref:(R[a-f0-9]{10}-\d+) \(((/requirements/\d+)/[^)]+)\)"
                r"; \3/acceptance_scenarios",
                path,
            )
            if not scoped or requirement_references(before).get(scoped[1]) != scoped[2]:
                return None
            path = scoped[2]
        match = re.match(rf"^/{field}/(\d{{1,6}})(?:/|$)", path)
        index = int(match[1]) if match else owners.get(path.strip("/"))
        if index is None and isinstance(after, RequirementsBaselineOutput):
            index = _story_field_owner(path, owners, after.requirements)
        if (
            finding.severity != "material"
            or index not in changed
            or (finding.item_key and owners.get(finding.item_key) != index)
        ):
            return None
        checks[f"FIX-{n}"] = index
    if set(checks.values()) != changed:
        return None
    visible = _connected(rows, changed)
    # A single stable story change can touch a shared rule. Keep all linked
    # stories visible and require proof for each, even on a fully linked graph.
    if len(visible) == len(rows) and (
        len(changed) != 1 or not isinstance(after, RequirementsBaselineOutput)
    ):
        return None
    checks.update({rows[i].requirement_id: i for i in sorted(visible)})
    return field, visible, checks


async def review_story_patch(
    provider: AIProvider,
    request: AIRequest,
    before: StoryPlan | RequirementsBaselineOutput,
    after: StoryPlan | RequirementsBaselineOutput,
    failure: QualityReviewError,
    storage: ArtifactStorage | None,
) -> AIResult | None:
    """Fall back to whole-candidate review on uncertain scope or unverifiable proof."""
    if isinstance(after, RequirementsBaselineOutput) and any(
        message.decision_records for message in request.messages
    ):
        # Answered baselines use story_corrections. A FIX verdict alone
        # cannot replace the mandatory decision and source checklist.
        return None
    scope = _scope(before, after, failure)
    if scope is None:
        return None
    field, visible, checks = scope
    rows = getattr(before, field)
    current = getattr(after, field)
    changed = sorted({i for key, i in checks.items() if key.startswith("FIX-")})
    outcomes = {}
    if field == "requirements":
        for i in changed:
            previous = len(rows[i].acceptance_scenarios)
            for j, scenario in enumerate(
                current[i].acceptance_scenarios[previous:], previous
            ):
                outcomes[scenario.scenario_id] = (
                    f"/{field}/{i}/acceptance_scenarios/{j}/then"
                )
                checks[scenario.scenario_id] = i
    data = {
        "checks": {
            key: outcomes.get(key, f"/{field}/{i}") for key, i in checks.items()
        },
        "findings": [f.model_dump() for f in failure.review.findings],
        "before": {
            rows[i].requirement_id: rows[i].model_dump(
                include={
                    name
                    for name, value in rows[i]
                    if value != getattr(current[i], name)
                }
            )
            for i in changed
        },
    }
    scoped = replace(
        request,
        recovery=True,
        sources=compact_sources(request.sources),
        prompt_version="story-patch-review-v1",
        messages=(
            *request.messages,
            AIMessage("user", json.dumps(data, ensure_ascii=False)),
        ),
    )
    try:
        result = await review_artifact(
            provider,
            scoped,
            after,
            storage=storage,
            require_candidate_quotes=True,
            review_instruction=render_prompt(
                "requirements/story_generation_messages", "review_patch"
            ),
            include_generation_contract=False,
            review_rows={field: visible},
            required_coverage_ids=set(checks),
            enforce_source_inventory=False,
            thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
            resume_coverage=True,
        )
    except InvalidReviewResponseError:
        return None
    verified = {
        key[1]
        for proof in result.output.coverage
        if (key := COVERAGE_ID.match(proof.evidence))
        and key[1] in checks
        and proof.status == "covered"
        and proof.candidate_location.startswith(f"/{field}/{checks[key[1]]}/")
        and (key[1] not in outcomes or proof.candidate_location == outcomes[key[1]])
    }
    return result if verified == checks.keys() else None
