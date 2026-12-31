"""Check approved examples against executable scenarios and split owned reviews.

Keep source coverage complete across domain reviewers and verify that each
worksheet citation points to behavior in the associated acceptance scenario.
"""

import asyncio
import json
import re
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import replace
from itertools import combinations
from time import perf_counter
from typing import Any

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.concurrency import gather_ordered
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIRequest,
    AIResult,
    combine_results,
)
from core.v1.services.agents.runtime.quality_review import (
    COVERAGE_ID,
    InvalidReviewResponseError,
    QualityReviewError,
    _candidate_locations,
    _group_item_findings,
    _item_key,
    check_source_inventory,
    merge_group_reviews,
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
from utils.v1.errors import ProviderUnavailableError

_LABEL = re.compile(r"(?: \[CHECK_\d+_\d+[^\]]*\])? \[(CHECK_\d+)\]$")
_CLOCK = re.compile(r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?(?!\d)")


def _times(text: str) -> set[tuple[int, int, int]]:
    """Normalize equivalent clock values without rounding fractional minutes."""
    return {
        (int(hour), int(minute), int(second or 0))
        for hour, minute, second in _CLOCK.findall(text)
    }


def case_fields(line: str) -> list[str]:
    """Recognize a rendered worksheet row, preserving separators inside cells."""
    ident, sep, body = line.removeprefix("- **Supported:** ").partition(": ")
    if not sep or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*\d", ident):
        return []
    fields = re.split(r" · (?=[^:·\n]+: )", body)
    if len(fields) < 2 or any(": " not in field for field in fields):
        return []
    return fields


def verify_cases(request: AIRequest, candidate: object, result: AIResult) -> None:
    """Require executable proof in a scenario naming the case and its timed steps."""
    if not isinstance(candidate, RequirementsBaselineOutput):
        return
    inventory = source_need_inventory(request.sources)
    findings = []
    gaps = []
    failed = set()
    cells = {}
    for line in inventory.values():
        if (label := _LABEL.search(line)) and (fields := case_fields(line)):
            ident = line.removeprefix("- **Supported:** ").partition(": ")[0]
            cells[label[1]] = ident
            for index, _ in enumerate(fields, 1):
                cells[f"{label[1]}_{index}"] = ident
    for proof in result.output.coverage:
        key = COVERAGE_ID.match(proof.evidence)
        if not key or proof.status != "covered":
            continue
        case = cells.get(key[1], key[1])
        if case not in inventory or case in failed:
            continue
        line = inventory[case]
        if not case_fields(line):
            continue
        path = re.fullmatch(
            r"/requirements/(\d+)/acceptance_scenarios/(\d+)/(given|when|then)",
            proof.candidate_location,
        )
        owner = re.match(r"/requirements/(\d+)/", proof.candidate_location)
        if not owner:
            raise InvalidReviewResponseError()
        story = candidate.requirements[int(owner[1])]
        if path:
            scenario = story.acceptance_scenarios[int(path[2])]
            behavior = " ".join((scenario.given, scenario.when, scenario.then))
            named = re.search(
                rf"(?<![\w-]){re.escape(case)}(?![\w-])", scenario.model_dump_json()
            )
            if named and _times(line) <= _times(behavior):
                continue
        failed.add(case)
        issue = f"{case} needs executable evidence including all required times."
        location = f"/requirements/{owner[1]}/acceptance_scenarios"
        findings.append(
            ReviewFinding(
                item_key=story.requirement_id,
                location=location,
                issue=issue,
                evidence=line,
                correction="Include the complete case setup, action and "
                "expected result in a scenario naming the case. Preserve each clock "
                "time and replay condition.",
                severity="material",
                confidence="high",
            )
        )
        gaps.append(
            CoverageCheck(
                evidence=case,
                status="missing",
                explanation=issue,
                candidate_location=location,
            )
        )
    if findings:
        error = QualityReviewError(
            ArtifactQualityReview(coverage=gaps, findings=findings, decision_checks=[])
        )
        error.usage = (result,)
        error.item_reviews = _group_item_findings(error.review, candidate, [])
        raise error


async def verify_worksheet_review(
    review: Callable[..., Awaitable[AIResult]],
    request: AIRequest,
    candidate: object,
    result: AIResult,
) -> AIResult:
    """Check worksheet proofs and isolate citation errors before story repair."""
    if isinstance(candidate, RequirementsBaselineOutput):
        try:
            verify_cases(request, candidate, result)
        except QualityReviewError as error:
            return await recheck_case_citations(
                review, request, candidate, result, error
            )
    return result


async def recheck_case_citations(
    review: Callable[..., Awaitable[AIResult]],
    request: AIRequest,
    candidate: RequirementsBaselineOutput,
    result: AIResult,
    failure: QualityReviewError,
) -> AIResult:
    """Recheck misplaced citations against named examples before rewriting stories."""
    started = perf_counter() - result.latency_ms / 1000
    inventory = source_need_inventory(request.sources)
    cases = {row.evidence for row in failure.review.coverage}
    if (
        len(request.sources) != 1
        or len(candidate.requirements) < 2
        or not cases
        or not cases <= inventory.keys()
        or result.output.decision_checks
        or result.output.findings
        or any(row.status != "covered" for row in result.output.coverage)
    ):
        raise failure
    bindings = {}
    positions = set()
    for case in sorted(cases):
        line = inventory[case]
        name = re.compile(rf"(?<![\w-]){re.escape(case)}(?![\w-])")
        examples = [
            (i, scenario)
            for i, story in enumerate(candidate.requirements)
            for scenario in story.acceptance_scenarios
            if name.search(scenario.model_dump_json())
        ]
        if not examples or not _LABEL.search(line):
            raise failure
        # Where several stories name one case, expose each candidate to the
        # reviewer. The selected field must still pass the exact time check.
        if not any(
            scenario.coverage_status == "specified"
            and _times(line)
            <= _times(" ".join((scenario.given, scenario.when, scenario.then)))
            for _, scenario in examples
        ):
            raise failure
        positions.update(i for i, _ in examples)
        bindings.update(dict.fromkeys((case, *_case_labels(line)), case))
    # The independent reviewer still checks the complete row and every cell.
    # Only replace positive citations that belong to the exact failed cases.
    keys = set(bindings)
    retained = []
    seen = set()
    for row in result.output.coverage:
        key = COVERAGE_ID.match(row.evidence)
        if key and key[1] in keys:
            if key[1] in seen:
                raise failure
            seen.add(key[1])
        else:
            retained.append(row)
    if seen != keys:
        raise failure
    source = request.sources[0]
    rows = {inventory[case] for case in cases}
    excerpt = "\n".join(
        line
        for line in source.content.splitlines()
        if not line.startswith("- **Supported:** ")
        or line in rows
        or "Permission · " in line
    )
    scoped = replace(
        request,
        sources=(replace(source, content=excerpt, cacheable=False),),
        context_rules=(),
        recovery=True,
        recovery_task="story-worksheet-citations",
    )
    try:
        checked = await review(
            scoped,
            candidate,
            required_coverage_ids=keys,
            review_rows={"requirements": positions},
            enforce_source_inventory=False,
            include_generation_contract=False,
            story_partition=True,
            story_case_keys=bindings,
            review_instruction=render_prompt(
                "requirements/story_generation_messages", "domain_instruction"
            ),
        )
    except QualityReviewError as error:
        error.usage = (result, *error.usage)
        raise
    if (
        len(checked.output.coverage) != len(keys)
        or {row.evidence for row in checked.output.coverage} != keys
        or checked.output.findings
        or checked.output.decision_checks
        or any(row.status != "covered" for row in checked.output.coverage)
    ):
        raise InvalidReviewResponseError()
    verify_cases(request, candidate, checked)
    merged = result.output.model_copy(
        update={"coverage": [*retained, *checked.output.coverage]}
    )
    return combine_results([result, checked], merged, started)


def _balanced_batches(
    rows: dict[int, set[str]], capacity: int, lines: list[str]
) -> list[dict[int, set[str]]]:
    """Balance the expected verdict volume and the size of the underlying rules."""
    batches = [{} for _ in range(min(capacity, len(rows)))]
    weights = [0] * len(batches)
    costs = {
        number: 160 * len(keys) + len(lines[number - 1].encode())
        for number, keys in rows.items()
    }
    for number in sorted(rows, key=costs.get, reverse=True):
        index = weights.index(min(weights))
        batches[index][number] = rows[number]
        weights[index] += costs[number]
    return batches


def _domain_batches(
    rows: dict[int, set[str]],
    capacity: int,
    lines: list[str],
    readers: dict[int, set[int]],
    sizes: list[int],
) -> list[tuple[dict[int, set[str]], set[int]]]:
    """Keep a rule's readers together and charge for each visible story once."""
    groups = defaultdict(dict)
    for number, keys in rows.items():
        groups[frozenset(readers[number])][number] = keys
    batches = [({}, set()) for _ in range(min(capacity, len(groups)))]
    weights = [0] * len(batches)
    for owners, group in sorted(
        groups.items(), key=lambda item: -sum(sizes[i] for i in item[0])
    ):
        cost = sum(
            len(lines[n - 1].encode()) + len(keys) * 160 for n, keys in group.items()
        )
        scores = [
            weights[i] + cost + sum(sizes[j] for j in owners - visible)
            for i, (_, visible) in enumerate(batches)
        ]
        index = scores.index(min(scores))
        weights[index] = scores[index]
        batches[index][0].update(group)
        batches[index][1].update(owners)
    return batches


def _merge_overlapping_domains(
    partitions: list[tuple[dict[int, set[str]], set[int]]],
    lines: list[str],
    stories: list[str],
) -> None:
    """Share repeated readers without turning a local review into a global one."""
    sizes = [len(row.encode()) for row in stories]
    options = []
    for i, j in combinations(range(len(partitions)), 2):
        left, a = partitions[i]
        right, b = partitions[j]
        shared = sum(sizes[k] for k in a & b)
        if not shared or len(a | b) == len(stories):
            continue
        rows = left | right
        if sum(map(len, rows.values())) > 64:
            continue
        # Bound the visible stories and assigned rules before adding the
        # shared evidence and source register to both projections.
        size = sum(sizes[k] for k in a | b) + sum(
            len(lines[n - 1].encode()) for n in rows
        )
        if size <= 2 * gemini_config.GEMINI_EVIDENCE_CHUNK_BYTES:
            options.append((shared, i, j))
    if options:
        _, i, j = max(options)
        right, readers = partitions.pop(j)
        partitions[i][0].update(right)
        partitions[i][1].update(readers)


def _exact_scalar(text: str, name: str, value: str) -> bool:
    """Recognize one literal field in a line or a sequence of labelled sentences."""
    if not re.fullmatch(r"(?:[A-Z][A-Z0-9_-]*|\d+(?:\.\d+)?)", value):
        return False
    marker = name + ": "
    if text.count(marker) != 1:
        return False
    start, _, end = text.partition(marker)
    separators = ("\n", ". ", " · ", " | ")
    if start and not start.endswith(separators):
        return False
    if not end.startswith(value):
        return False
    suffix = end[len(value) :]
    return not suffix or suffix == "." or suffix.startswith(separators)


def _worksheet_checks(
    candidate: RequirementsBaselineOutput,
    cases: dict[str, str],
    inventory: dict[str, str],
) -> dict[str, tuple[str, str, str]]:
    """Bind literal outcome fields to a named scenario and a whole-row gate.

    Free prose, competing assertions and multi-case scenarios retain their full
    semantic checks. A scalar match never substitutes for a behavioral verdict.
    """
    derived = {}
    # Build the index once, including references to cases owned elsewhere.
    named = re.compile(
        r"(?<![\w-])(?:" + "|".join(map(re.escape, sorted(inventory))) + r")(?![\w-])"
    )
    anchors = defaultdict(list)
    for i, story in enumerate(candidate.requirements):
        for j, scenario in enumerate(story.acceptance_scenarios):
            # Include every scenario naming the case, even in titles or outcomes.
            selected = set(named.findall(scenario.model_dump_json()))
            for case in selected:
                anchors[case].append((i, j, scenario, len(selected)))
    for case in set(cases.values()):
        line = inventory[case]
        label = _LABEL.search(line)
        if not label or label[1] not in cases:
            continue
        whole = label[1]
        fields = case_fields(_LABEL.sub("", line))
        choices = anchors[case]
        exact_row = len(choices) > 1
        if exact_row:
            # A fixture can recur in later steps. Only a unique verbatim
            # rendering of the entire row can distinguish the original proof.
            cells = fields.copy()
            cells[-1] = re.sub(r"(?: \[source \d+\])+$", "", cells[-1])
            choices = [
                row
                for row in choices
                if row[2].then.split(" | ") == cells
                and case in named.findall(row[2].given)
            ]
        if len(choices) != 1:
            continue
        i, j, scenario, count = choices[0]
        if (
            scenario.coverage_status != "specified"
            or count != 1
            or case not in named.findall(scenario.given)
        ):
            continue
        root = f"/requirements/{i}/acceptance_scenarios/{j}/"
        derived[case] = (whole, root + "given", scenario.given)
        for n, field in enumerate(fields, 1):
            key = f"{whole}_{n}"
            name, _, value = field.partition(": ")
            if key in cases and (
                exact_row or _exact_scalar(scenario.then, name, value)
            ):
                derived[key] = (whole, root + "then", scenario.then)
    return derived


def _restore_checks(
    review: ArtifactQualityReview, derived: dict[str, tuple[str, str, str]]
) -> None:
    """Derive literal citations only from a verified row verdict."""
    proofs = {
        key[1]: row
        for row in review.coverage
        if (key := COVERAGE_ID.match(row.evidence))
    }
    for key, (whole, path, quote) in derived.items():
        proof = proofs[whole]
        if path.endswith("/given"):
            proof = next(
                (
                    row
                    for name, row in proofs.items()
                    if name.startswith(whole + "_") and row.status != "covered"
                ),
                proof,
            )
        same = proof.candidate_location.rpartition("/")[0] == path.rpartition("/")[0]
        if proof.status == "covered" and same:
            review.coverage.append(
                CoverageCheck(
                    evidence=key,
                    status="covered",
                    candidate_location=path,
                    candidate_quote=quote,
                    explanation=f"Exact field verified with {whole}.",
                )
            )
        elif proof.status != "covered":
            review.coverage.append(proof.model_copy(update={"evidence": key}))
        else:
            raise InvalidReviewResponseError()


def _same_review_inputs(initial: AIRequest, current: AIRequest) -> bool:
    """Only a single service-generated repair note may differ from approval."""
    if initial == current:
        return True
    messages = current.messages
    if len(messages) < 2:
        return False
    note = messages[-2]
    return (
        note.role == "user"
        and not note.decision_records
        and not note.questions_with_replies
        and note.text.startswith("Recheck each prior finding")
        and replace(current, messages=(*messages[:-2], messages[-1])) == initial
    )


def _unchanged_case_proofs(
    previous: tuple[AIRequest, ArtifactQualityReview] | None,
    request: AIRequest,
    before: RequirementsBaselineOutput | None,
    candidate: RequirementsBaselineOutput,
    worksheets: dict[int, set[str]],
    lines: list[str],
    passed: set[str],
    *,
    readers: dict[int, set[int]] | None = None,
) -> dict[int, list[CoverageCheck]]:
    """Retain unchanged worksheet proofs within their original reader scope."""
    if (
        not previous
        or not before
        or not _same_review_inputs(previous[0], request)
        or previous[1].decision_checks
        or before.assumptions != candidate.assumptions
        or before.open_questions != candidate.open_questions
        or len(before.requirements) != len(candidate.requirements)
    ):
        return {}
    proofs = {row.evidence: row for row in previous[1].coverage}
    if len(proofs) != len(previous[1].coverage):
        return {}
    # The independent reviewer still sees all stories and all rules. A local
    # worksheet reviewer sees only its assigned readers and the shared grants.
    cases = {
        number: lines[number - 1].removeprefix("- **Supported:** ").partition(": ")[0]
        for number in worksheets
    }
    if not cases:
        return {}
    named = re.compile(
        r"(?<![\w-])(?:" + "|".join(map(re.escape, cases.values())) + r")(?![\w-])"
    )
    anchors = defaultdict(list)
    uncertain_owners = set()
    changed_rules = set()
    for i, (old, new) in enumerate(
        zip(before.requirements, candidate.requirements, strict=True)
    ):
        if len(old.acceptance_scenarios) > len(new.acceptance_scenarios):
            return {}
        if old.model_dump(exclude={"acceptance_scenarios"}) != new.model_dump(
            exclude={"acceptance_scenarios"}
        ):
            # Only a detail edit can be local. Changes to identity, ownership,
            # source references or dependencies invalidate the allocation.
            fields = {"implementation_details", "acceptance_scenarios"}
            if readers is None or old.model_dump(exclude=fields) != new.model_dump(
                exclude=fields
            ):
                return {}
            changed_rules.add(i)
        # A new example has no prior proof. It invalidates only the worksheet
        # rows it names. The independent reviewer still checks the full story.
        appended = new.acceptance_scenarios[len(old.acceptance_scenarios) :]
        for example in appended:
            for case in set(named.findall(example.model_dump_json())):
                anchors[case].append((i, -1, None, example))
        for j, (a, b) in enumerate(
            zip(old.acceptance_scenarios, new.acceptance_scenarios, strict=False)
        ):
            labels = set(named.findall(a.model_dump_json()))
            if labels != set(named.findall(b.model_dump_json())):
                return {}
            if a != b and len(labels) != 1:
                # An unrelated edit without a worksheet ID cannot invalidate
                # a different owner's identical, individually named example.
                # A shared or unnamed edit still reopens its entire owner.
                uncertain_owners.add(i)
            for case in labels:
                anchors[case].append((i, j, a, b))
    retained = {}
    for number, keys in worksheets.items():
        rows = anchors[cases[number]]
        if not rows or not keys <= passed or not keys <= proofs.keys():
            continue
        if changed_rules and (
            not readers or not readers.get(number) or readers[number] & changed_rules
        ):
            continue
        if any(i in uncertain_owners or old != new for i, _, old, new in rows):
            continue
        fields = {
            f"/requirements/{i}/acceptance_scenarios/{j}/{field}": getattr(new, field)
            for i, j, _, new in rows
            for field in ("given", "when", "then")
        }
        checks = [proofs[key] for key in sorted(keys)]
        if all(
            row.candidate_location in fields
            and row.candidate_quote == fields[row.candidate_location]
            for row in checks
        ):
            retained[number] = checks
    return retained


def _global_gaps(
    request: AIRequest, previous: tuple[AIRequest, ArtifactQualityReview] | None
) -> set[str]:
    """Keep unassigned gaps in the complete candidate view across retries."""
    if previous:
        return {row.evidence for row in previous[1].findings if not row.item_key}
    if len(request.messages) < 2:
        return set()
    note = request.messages[-2]
    if note.role != "user" or not note.text.startswith("Recheck each prior finding"):
        return set()
    try:
        rows = json.loads(note.text.partition("\n")[2])["findings"]
        return {row["evidence"] for row in rows if not row["item_key"]}
    except ValueError, TypeError, KeyError:
        return set()


def _resume_messages(
    messages: tuple[AIMessage, ...],
    keys: set[str],
    all_keys: set[str],
    derived: dict[str, tuple[str, str, str]] | None = None,
) -> tuple[AIMessage, ...]:
    """Route saved findings to their owning partition, preserving unknown contracts."""
    if len(messages) < 2:
        return messages
    note = messages[-2]
    prefix, _, payload = note.text.partition("\n")
    if not prefix.startswith("Recheck each prior finding") or note.role != "user":
        return messages
    try:
        feedback = json.loads(payload)
        if (
            set(feedback) != {"coverage", "findings", "decision_checks"}
            or feedback["decision_checks"]
        ):
            return messages
        # Independent counterexamples describe the failed behavior in prose.
        # Route them by their explicit owner to the complete candidate review.
        # Keep the original evidence in the note and never convert it to proof.
        owners = defaultdict(set)
        for finding in feedback["findings"]:
            if finding["evidence"] not in all_keys:
                owners[finding["evidence"]].add(finding["item_key"])
        if any(len(ids) != 1 or not ids <= all_keys for ids in owners.values()):
            return messages
        for kind in ("coverage", "findings"):
            selected = []
            for row in feedback[kind]:
                evidence = row["evidence"]
                if evidence not in all_keys and evidence not in owners:
                    return messages
                if derived and evidence in derived:
                    row["evidence"] = derived[evidence][0]
                if row["evidence"] in keys or owners.get(evidence, set()) & keys:
                    selected.append(row)
            feedback[kind] = selected
    except ValueError, KeyError, TypeError:
        return messages
    if not feedback["coverage"] and not feedback["findings"]:
        return (*messages[:-2], messages[-1])
    detail = json.dumps(feedback, ensure_ascii=False, separators=(",", ":"))
    return (*messages[:-2], replace(note, text=prefix + "\n" + detail), messages[-1])


def _review_messages(
    request: AIRequest,
    previous: tuple[AIRequest, ArtifactQualityReview] | None,
    keys: set[str],
    passed: set[str],
    all_keys: set[str] | None = None,
    derived: dict[str, tuple[str, str, str]] | None = None,
) -> tuple[AIMessage, ...]:
    """Keep the exact original inputs and only the findings this batch can verify."""
    if not previous:
        return _resume_messages(request.messages, keys, all_keys or set(), derived)
    initial, review = previous
    if not _same_review_inputs(initial, request):
        return request.messages
    if keys <= passed:
        return initial.messages
    # Only the service's own repair message can be narrowed. Any other
    # additional instruction or unbound finding requires the complete request.
    if (
        not initial.messages
        or review.decision_checks
        or initial.messages == request.messages
    ):
        return request.messages
    gaps = [proof for proof in review.coverage if proof.status != "covered"]
    if not all_keys or any(
        row.evidence not in all_keys and not row.item_key for row in review.findings
    ):
        return request.messages
    detail = ArtifactQualityReview(
        coverage=gaps, findings=review.findings, decision_checks=[]
    ).model_dump_json()
    message = AIMessage(
        "user",
        render_prompt(
            "requirements/generation_service_messages",
            "verify_these_prior_findings_against_the_current",
            exc_detail=detail,
        ),
    )
    messages = (*initial.messages[:-1], message, initial.messages[-1])
    return _resume_messages(messages, keys, all_keys, derived)


def _verified_gap_review(
    result: AIResult | QualityReviewError,
    candidate: RequirementsBaselineOutput,
    disputed: set[str],
) -> bool:
    """Require an exact positive field or a fresh, owned repair for every key."""
    review = result.review if isinstance(result, QualityReviewError) else result.output
    rows = review.coverage
    if (
        review.decision_checks
        or len(rows) != len(disputed)
        or {row.evidence for row in rows} != disputed
    ):
        return False
    fields = _candidate_locations(candidate.model_dump())
    missing = set()
    for row in rows:
        if row.status == "covered":
            if not row.candidate_quote or row.candidate_quote != fields.get(
                row.candidate_location
            ):
                return False
        elif row.status == "missing":
            missing.add(row.evidence)
        else:
            return False
    if not missing:
        return isinstance(result, AIResult) and not review.findings
    return (
        isinstance(result, QualityReviewError)
        and {finding.evidence for finding in review.findings} == missing
        and all(
            finding.item_key
            and finding.severity in {"blocker", "material"}
            and finding.confidence in {"medium", "high"}
            and finding.location in fields
            and _item_key(finding.location, candidate) == finding.item_key
            for finding in review.findings
        )
    )


async def _resolve_unowned_gaps(
    review: Callable[..., Awaitable[AIResult]],
    request: AIRequest,
    candidate: RequirementsBaselineOutput,
    results: list[AIResult | QualityReviewError],
    domain_keys: set[str],
    started: float,
) -> list[AIResult | QualityReviewError]:
    """Recheck ambiguous ownership once before sending an unchanged draft to repair."""
    disputed = set()
    affected = {}
    for result in results:
        if (
            not isinstance(result, QualityReviewError)
            or result.review.decision_checks
            or not result.usage
        ):
            continue
        findings = defaultdict(list)
        for finding in result.review.findings:
            findings[finding.evidence].append(finding)
        keys = {
            row.evidence
            for row in result.review.coverage
            if row.status == "missing"
            and row.evidence in domain_keys
            and len(findings[row.evidence]) == 1
            and findings[row.evidence][0].item_key is None
            and findings[row.evidence][0].severity == "material"
        }
        if keys:
            affected[result] = keys
            disputed.update(keys)
    if not disputed:
        return results
    # Keep the entire approved evidence and all candidate stories. The review
    # checks only disputed obligations and must provide fresh field references.
    source = request.sources[0]
    text = "".join(
        line if set(_case_labels(line)) & disputed else _LABEL.sub("", line)
        for line in source.content.splitlines(keepends=True)
    )
    full = replace(
        request,
        context_rules=(),
        sources=(replace(source, content=text, cacheable=False),),
        messages=_resume_messages(request.messages, disputed, disputed),
    )
    try:
        proof = await review(
            full,
            candidate,
            required_coverage_ids=disputed,
            review_rows=None,
            enforce_source_inventory=False,
            story_partition=True,
            story_case_keys=None,
            review_instruction=render_prompt(
                "requirements/story_generation_messages", "domain_instruction"
            ),
        )
    except QualityReviewError as error:
        proof = error
    if not _verified_gap_review(proof, candidate, disputed):
        if isinstance(proof, QualityReviewError):
            return [*results, proof]
        return results
    accepted = []
    for result in results:
        if isinstance(result, QualityReviewError) and result in affected:
            keys = affected[result]
            remaining = result.review.model_copy(
                update={
                    "findings": [
                        row
                        for row in result.review.findings
                        if row.evidence not in keys
                    ],
                    "coverage": [
                        row
                        for row in result.review.coverage
                        if row.evidence not in keys
                    ],
                }
            )
            if remaining.findings or any(
                row.status != "covered" for row in remaining.coverage
            ):
                rejected = QualityReviewError(remaining)
                rejected.usage = result.usage
                accepted.append(rejected)
            elif remaining.coverage:
                accepted.append(combine_results(list(result.usage), remaining, started))
            else:
                # All obligations were disputed. Charge the original calls
                # against the replacement without adding an empty review.
                if isinstance(proof, QualityReviewError):
                    proof.usage = (*result.usage, *proof.usage)
                else:
                    proof = combine_results(
                        [*result.usage, proof], proof.output, started
                    )
        else:
            accepted.append(result)
    return [*accepted, proof]


def _domain_layout(
    request: AIRequest,
    candidate: RequirementsBaselineOutput,
    owners: tuple[tuple[int, str], ...],
    ids: tuple[str, ...],
    previous: tuple[AIRequest, ArtifactQualityReview] | None,
    stable: bool,
) -> tuple[Any, ...] | None:
    """Group readers by approved ownership before the last writer finishes."""
    source = request.sources[0]
    lines = source.content.splitlines(keepends=True)
    inventory = source_need_inventory(request.sources)
    positions = {key: i for i, key in enumerate(ids)}
    readers = defaultdict(set)
    for line, story in owners:
        if story in positions:
            readers[line].add(positions[story])
    domains = {}
    worksheets = {}
    # The original writer allocation is a hint. A global finding cannot be
    # resolved by looking at the same subset that produced it.
    global_keys = _global_gaps(request, previous)
    stories = [story.model_dump_json() for story in candidate.requirements]
    for number, line in enumerate(lines, 1):
        if not _LABEL.search(line) or "Permission · " in line:
            continue
        keys = set(_case_labels(line))
        keys.update(key for key, text in inventory.items() if text == line.rstrip())
        if keys & global_keys:
            continue
        if case_fields(line):
            case = line.removeprefix("- **Supported:** ").partition(": ")[0]
            if inventory.get(case) != line.rstrip():
                continue
            named = re.compile(rf"(?<![\w-]){re.escape(case)}(?![\w-])")
            readers[number].update(
                i for i, text in enumerate(stories) if named.search(text)
            )
            if readers[number]:
                worksheets[number] = keys
        elif readers[number]:
            domains[number] = keys
    if len(worksheets) + len(domains) < 16:
        return None
    capacity = min(6, gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY - 2)
    if capacity == 1 and domains and worksheets:
        return None
    width = min(3, len(domains), capacity - bool(worksheets))
    weights = [8000] * len(ids) if stable else [len(row.encode()) for row in stories]
    partitions = [
        (batch, visible)
        for batch, visible in _domain_batches(domains, width, lines, readers, weights)
        if len(visible) < len(ids)
    ]
    # Whole-baseline assignments already have an appropriate reviewer. Keep
    # those rules with the global pass, avoiding a second full projection.
    domains = {
        number: keys for batch, _ in partitions for number, keys in batch.items()
    }
    assigned = domains.keys() | worksheets.keys()
    if not assigned:
        return None
    width = len(partitions)
    if not stable:
        _merge_overlapping_domains(partitions, lines, stories)
    return (
        lines,
        inventory,
        readers,
        stories,
        domains,
        worksheets,
        partitions,
        capacity - width,
    )


def _project_domains(
    request: AIRequest, layout: tuple[Any, ...]
) -> Any:
    """Keep the evidence and story coordinates identical for early and final checks."""
    lines, inventory, readers, stories, domains, worksheets, partitions, _ = layout
    assigned = domains.keys() | worksheets.keys()
    source = request.sources[0]
    for rows, owners_in_batch in partitions:
        selected = set(rows)
        keys = set().union(*rows.values())
        case_only = not owners_in_batch
        if not case_only and max(owners_in_batch) >= len(stories):
            continue
        if case_only:
            visible = set().union(*(readers[n] for n in selected))
            relevant = selected
        else:
            # The global and counterexample reviews retain the complete candidate.
            visible = owners_in_batch
            # Keep shared policy and prerequisite evidence explicitly named
            # by the rules or stories in this partition.
            references = {
                key
                for key in inventory
                if any(key in stories[i] for i in visible)
                or any(key in lines[n - 1] for n in selected)
            }
            relevant = {
                n for n in domains if readers[n] & visible or domains[n] & references
            }
            # A rule can prevent a case owned by a different writer from ever
            # reaching its promised outcome. Include the exact contrasting rows
            # for the visible stories as evidence, without a second verdict.
            relevant.update(n for n in worksheets if worksheets[n] & references)
        excerpt = "".join(
            line if n in selected else _LABEL.sub("", line)
            for n, line in enumerate(lines, 1)
            if n not in assigned or n in relevant
            if not case_only
            or n in selected
            or not line.startswith("- **Supported:** ")
            or "Permission · " in line
        )
        scoped = replace(
            request,
            context_rules=(),
            sources=(replace(source, content=excerpt, cacheable=False),),
        )
        case_keys = {}
        if case_only:
            for number in selected:
                line = lines[number - 1].rstrip()
                case = line.removeprefix("- **Supported:** ").partition(": ")[0]
                case_keys.update(dict.fromkeys((case, *_case_labels(line)), case))
        yield scoped, keys, {"requirements": visible}, case_keys


class EarlyDomainReviews:
    """Review completed groups and match their final inputs before reuse."""

    def __init__(
        self,
        review: Callable[..., Awaitable[AIResult]],
        request: AIRequest,
        required: set[str],
    ) -> None:
        """Initialize the speculative domain-review runner for shared evidence."""
        self.review = review
        self.request = request
        self.required = required
        self.jobs: dict[tuple, asyncio.Task] = {}

    def offer(
        self,
        ids: tuple[str, ...],
        owners: tuple[tuple[int, str], ...],
        ready: dict[str, RequirementOutput],
    ) -> None:
        """Keep original row coordinates. Only complete groups can enter a review."""
        if not owners or len(self.required) < 64 or len(ready) < 2:
            return
        prefix = []
        for key in ids:
            if key not in ready:
                break
            prefix.append(ready[key])
        if len(prefix) < 2:
            return
        candidate = RequirementsBaselineOutput(requirements=prefix)
        layout = _domain_layout(self.request, candidate, owners, ids, None, True)
        if layout is None:
            return
        for job in _project_domains(self.request, layout):
            part, keys, rows, _ = job
            part = replace(part, split_on_first_frame_timeout=len(keys) > 16)
            key = self.key(part, keys, rows, candidate)
            if key not in self.jobs:
                self.jobs[key] = asyncio.create_task(
                    self._run(part, keys, rows, candidate)
                )

    @staticmethod
    def key(
        part: AIRequest,
        keys: set[str],
        rows: dict,
        candidate: RequirementsBaselineOutput,
    ) -> tuple:
        """Bind the exact source projection and the full text of every visible story."""
        return (
            part.work_key(),
            frozenset(keys),
            tuple(
                (i, candidate.requirements[i].model_dump_json())
                for i in sorted(rows["requirements"])
            ),
        )

    async def _run(
        self,
        part: AIRequest,
        keys: set[str],
        rows: dict[str, set[int]],
        candidate: RequirementsBaselineOutput,
    ) -> AIResult | ProviderUnavailableError:
        """Execute one speculative domain review and capture provider failures."""
        try:
            return await _domain_review(self.review, part, candidate, keys, rows, None)
        except ProviderUnavailableError as error:
            return error

    async def aclose(self) -> None:
        """Drain unused work on cancellation, error or a different final scope."""
        tasks = list(self.jobs.values())
        self.jobs.clear()
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)


async def _domain_review(
    review: Callable[..., Awaitable[AIResult]],
    part: AIRequest,
    candidate: RequirementsBaselineOutput,
    keys: set[str],
    rows: dict[str, set[int]],
    cases: dict[str, str] | None,
) -> AIResult:
    """Run one scoped domain review with the shared domain instruction prompt."""
    return await review(
        part,
        candidate,
        required_coverage_ids=keys,
        review_rows=rows,
        enforce_source_inventory=False,
        story_partition=True,
        story_case_keys=cases,
        review_instruction=render_prompt(
            "requirements/story_generation_messages", "domain_instruction"
        ),
    )


async def review_domains(
    review: Callable[..., Awaitable[AIResult]],
    request: AIRequest,
    candidate: RequirementsBaselineOutput,
    required: set[str],
    owners: tuple[tuple[int, str], ...],
    *,
    previous: tuple[AIRequest, ArtifactQualityReview] | None = None,
    before: RequirementsBaselineOutput | None = None,
    early: EarlyDomainReviews | None = None,
) -> AIResult:
    """Partition assigned evidence. Keep unresolved ownership in the global pass."""
    if (
        len(request.sources) != 1
        or len(required) < 64
        or candidate.assumptions
        or candidate.open_questions
        or gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY < 3
        or not isinstance(request.sources[0].content, str)
    ):
        return await review(request, candidate)
    if len({r.requirement_id for r in candidate.requirements}) != len(
        candidate.requirements
    ):
        return await review(request, candidate)
    ids = tuple(r.requirement_id for r in candidate.requirements)
    layout = _domain_layout(
        request, candidate, owners, ids, previous, early is not None
    )
    if layout is None:
        return await review(request, candidate)
    lines, inventory, readers, _stories, domains, worksheets, partitions, case_slots = (
        layout
    )
    source = request.sources[0]
    check_source_inventory(candidate, candidate.model_dump_json(), inventory)
    assigned = domains.keys() | worksheets.keys()
    positions = set(ids)
    all_keys = required | set(inventory) | set(positions)
    remaining = all_keys.copy()
    passed = set()
    if previous:
        # Only a clean partition can reuse its original prompt. The review
        # cache still checks the complete projected evidence and candidate.
        passed = {
            match[1]
            for proof in previous[1].coverage
            if proof.status == "covered"
            and (match := COVERAGE_ID.match(proof.evidence))
        }
        passed.difference_update(
            match[1]
            for finding in previous[1].findings
            if (match := COVERAGE_ID.match(finding.evidence))
        )
    reusable = _unchanged_case_proofs(
        previous, request, before, candidate, worksheets, lines, passed, readers=readers
    )
    jobs = []
    case_bindings = {
        key: lines[n - 1].removeprefix("- **Supported:** ").partition(": ")[0]
        for n, keys in worksheets.items()
        for key in keys
    }
    exact = (
        _worksheet_checks(candidate, case_bindings, inventory)
        if len(candidate.requirements) > 1
        else {}
    )
    # Count actual obligations after retaining proofs and deriving literal
    # fields. Never move a cell away from its required whole-row verdict.
    remaining_rows = {n: keys for n, keys in worksheets.items() if n not in reusable}
    for n in reusable:
        remaining.difference_update(worksheets[n])
    batches = _balanced_batches(remaining_rows, case_slots, lines)
    if exact and len(batches) > 1:
        smaller = _balanced_batches(remaining_rows, len(batches) - 1, lines)
        if all(
            sum(len(keys - exact.keys()) for keys in batch.values()) <= 96
            for batch in smaller
        ):
            batches = smaller
    partitions.extend((batch, set()) for batch in batches if batch)
    for job in _project_domains(request, layout):
        keys = job[1]
        if not keys <= remaining:
            return await review(request, candidate)
        remaining -= keys
        jobs.append(job)
    # The global reviewer owns the formal answer IDs. Keep every claim citing
    # those answers even when a domain owns the claim's CHECK label.
    answer_citations = re.findall(
        r"(?m)^- Formal answer: (\[source \d+\]) ", source.content
    )
    answer_citations.append("[Conversation answer | ")
    global_source = "".join(
        line if n not in assigned else _LABEL.sub("", line)
        for n, line in enumerate(lines, 1)
        if n not in assigned or any(citation in line for citation in answer_citations)
    )
    global_request = replace(
        request,
        context_rules=(),
        sources=(replace(source, content=global_source),),
    )
    jobs.append((global_request, remaining, None, None))
    started = perf_counter()

    async def run(
        part: AIRequest, keys: set[str], rows: dict | None, cases: dict[str, str] | None
    ) -> AIResult | QualityReviewError | InvalidReviewResponseError:
        """Return material defects for merging while propagating invalid responses."""
        # Compact worksheet pointers are available only for multi-story reviews.
        derived = {key: exact[key] for key in cases or () if key in exact}
        if derived:
            keys = keys - derived.keys()
            cases = {k: v for k, v in cases.items() if k in keys}
        messages = _review_messages(request, previous, keys, passed, all_keys, derived)
        # A domain or global review can split its checklist while keeping
        # all visible stories. Worksheet cells need their original grouping.
        split = bool(not cases and len(keys) > 16 and not part.recovery)
        try:
            part = replace(part, messages=messages, split_on_first_frame_timeout=split)
            task = None
            if early and rows and not cases:
                task = early.jobs.pop(early.key(part, keys, rows, candidate), None)
            if task:
                result = await task
                if isinstance(result, ProviderUnavailableError):
                    raise result
            else:
                result = await _domain_review(
                    review, part, candidate, keys, rows, cases
                )
        except QualityReviewError as error:
            result = error
        except InvalidReviewResponseError as error:
            # A rejected response has no usable verdict. Finish the other
            # admitted checks so their verified caches survive a worker retry.
            if not error.recoverable_response:
                raise
            return error
        except ProviderUnavailableError as error:
            if (
                not split
                or not error.first_frame_timeout
                or not error.retry_locally
                or error.retry_stopped
                or error.retry_after_seconds > 5
                or part.timeout_seconds is not None
            ):
                raise
            # Keep the same approved source and story projection. Each child
            # must prove its own IDs. An invalid child cannot pass the merge.
            ordered = sorted(keys)
            mid = len(ordered) // 2
            retry = replace(part, recovery=True)
            halves = await gather_ordered(
                run(retry, set(group), rows, cases)
                for group in (ordered[:mid], ordered[mid:])
            )
            for child in halves:
                if isinstance(child, InvalidReviewResponseError):
                    return child
            try:
                return merge_group_reviews(
                    halves, candidate, started, include_first_coverage=True
                )
            except QualityReviewError as rejected:
                return rejected
        output = (
            result.review if isinstance(result, QualityReviewError) else result.output
        )
        proofs = [
            key[1]
            for row in output.coverage
            if (key := COVERAGE_ID.match(row.evidence))
        ]
        if len(output.coverage) != len(keys) or set(proofs) != keys:
            invalid = InvalidReviewResponseError(
                diagnostics={
                    "code": "partition_coverage_mismatch",
                    "expected": len(keys),
                    "received": len(output.coverage),
                    "missing": len(keys - set(proofs)),
                    "unexpected": len(set(proofs) - keys),
                }
            )
            invalid.usage = (result,) if isinstance(result, AIResult) else result.usage
            return invalid
        if derived:
            _restore_checks(output, derived)
        return result

    results = await gather_ordered(run(*job) for job in jobs)
    for outcome in results:
        if isinstance(outcome, InvalidReviewResponseError):
            outcome.usage = tuple(
                used
                for item in results
                for used in ((item,) if isinstance(item, AIResult) else item.usage)
            )
            raise outcome
    results = await _resolve_unowned_gaps(
        review, request, candidate, results, set().union(*domains.values()), started
    )
    if reusable:
        # Preserve local proofs in the merged audit even when another batch fails.
        saved = ArtifactQualityReview(
            coverage=[row for checks in reusable.values() for row in checks],
            findings=[],
            decision_checks=[],
        )
        results.append(AIResult(saved, "reviewed-cache", request.model, 0, 0, 0, ""))
    return merge_group_reviews(results, candidate, started, include_first_coverage=True)


def _case_labels(line: str) -> list[str]:
    """Bind only the generated worksheet labels at the end of the source row."""
    label = _LABEL.search(line)
    if not label:
        return []
    return re.findall(rf"\b{label[1]}(?:_\d+)?\b", label[0])
