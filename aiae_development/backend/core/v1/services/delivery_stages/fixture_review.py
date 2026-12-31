"""Review bounded sets of cases against the records their tests can load.

Each batch checks the same dataset. Combine its findings with the other
batches before requesting a correction.
"""

import asyncio
import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from functools import partial
from itertools import pairwise
from math import ceil
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
    request_digest,
)
from core.v1.services.agents.runtime.evidence_scope import repair_sources
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
    ReviewEvidenceScope,
    review_artifact,
)
from core.v1.services.delivery_stages.fixture_repair import (
    fixture_review_targets,
    format_fixture_feedback,
    row_consumers,
)
from core.v1.services.delivery_stages.schemas import (
    CaseFixture,
    FixtureValue,
    SyntheticDataset,
)
from core.v1.services.requirements.case_baseline import case_sections
from core.v1.storage.artifact_storage import ArtifactStorage
from utils.v1.errors import ProviderUnavailableError

# Limit the number of cited verdicts the reviewer must return in one response.
REVIEW_BATCH_SIZE = 24


def _boundary_inputs(
    baseline: AISource, sections: dict[str, str]
) -> tuple[AISource, ...]:
    """Distinguish prescribed starting values from normal production history.

    This is supplemental catalog evidence. Each case reviewer still receives
    the complete assigned tests. Never split a precondition or its qualifiers.
    """
    rows = {}
    for key, section in sections.items():
        header, marker, body = section.partition("- **Preconditions:**")
        if not marker or "- **Category:** boundary" not in header.splitlines():
            continue
        setup = body.partition("\n- **")[0].strip()
        if setup:
            rows[key] = setup
    if not rows:
        return ()
    content = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    if len(content.encode()) > 8192:
        return ()
    return (
        replace(
            baseline,
            category="fixture_boundary_inputs",
            display_name="approved-boundary-inputs.json",
            media_type="application/json",
            content=content,
            cacheable=False,
        ),
    )


def _balanced_groups(ordered: list[str]) -> list[list[str]]:
    """Keep shared seeds together. Give the full catalog group the smaller share."""
    if not ordered:
        return []
    count = ceil(len(ordered) / REVIEW_BATCH_SIZE)
    boundaries = [i * len(ordered) // count for i in range(count + 1)]
    return [ordered[start:end] for start, end in pairwise(boundaries)]


def _review_groups(
    ordered: list[str], cases: dict[str, CaseFixture]
) -> list[list[str]]:
    """Keep isolated review evidence independent when a full catalog can be saved."""
    groups = _balanced_groups(ordered)
    # Shared cases sort first. Even one in a batch makes every catalog change
    # invalidate that batch, including the isolated cases that load no such row.
    shared = sum(cases[key].seed_mode == "shared" for key in ordered)
    full = ceil(shared / REVIEW_BATCH_SIZE)
    if full < len(groups) and cases[groups[full][0]].seed_mode == "shared":
        separate = _balanced_groups(ordered[:shared]) + _balanced_groups(
            ordered[shared:]
        )
        if len(separate) == len(groups):
            return separate
    return groups


def _case_map(dataset: SyntheticDataset) -> dict[str, CaseFixture]:
    """Index scenario coverage by test case identifier."""
    return {
        case.test_id: case
        for case in dataset.scenario_coverage
        if isinstance(case, CaseFixture)
    }


def _complex_setup(case: CaseFixture) -> bool:
    """Identify case setups that need the full review budget."""
    return (
        case.seed_mode == "shared"
        or case.disposition != "fixture"
        or bool(case.count_checks)
        or len(case.rows) > 8
    )


def fixture_thinking(
    dataset: SyntheticDataset,
    request: AIRequest,
    selected: set[str],
    *,
    full: bool = True,
) -> Literal["low", "medium", "high"]:
    """Keep the configured review budget for ambiguous or interdependent setups."""
    configured = gemini_config.GEMINI_REVIEW_THINKING_LEVEL
    if (
        configured != "high"
        or (full and dataset.limitations)
        or len(selected) > REVIEW_BATCH_SIZE
        or (full and sum(len(table.rows) for table in dataset.tables) > 64)
        or any(s.category == "fixture_link_evidence" for s in request.sources)
    ):
        return configured
    cases = _case_map(dataset)
    if any(k not in cases or _complex_setup(cases[k]) for k in selected):
        return configured
    return gemini_config.GEMINI_THINKING_LEVEL


def _row_changes(
    before: SyntheticDataset, after: SyntheticDataset
) -> set[tuple[str, int]]:
    """Use JSON equality so true, 1 and 1.0 cannot silently share a verdict."""
    changes = set()
    for old, new in zip(before.tables, after.tables, strict=True):
        for i in range(max(len(old.rows), len(new.rows))):
            if i >= min(len(old.rows), len(new.rows)) or json.dumps(
                old.rows[i]
            ) != json.dumps(new.rows[i]):
                changes.add((new.entity_id, i + 1))
    return changes


@dataclass(frozen=True)
class FixtureReviewScope:
    """Cases and supporting evidence selected for a fixture review."""

    case_ids: set[str]
    catalog_changed: bool


def _reads_changed(
    case: CaseFixture,
    before: SyntheticDataset,
    after: SyntheticDataset,
    changed: set[tuple[str, int]],
) -> bool:
    """A changed row may enter or leave a query without a direct reference."""
    if not changed or case.seed_mode != "shared":
        return False
    if not case.read_scope:
        return True
    for dataset in (before, after):
        tables = {table.entity_id: table for table in dataset.tables}
        for query in [*case.read_scope, *case.count_checks]:
            table = tables.get(query.entity_id)
            if not table:
                return True
            try:
                filters = [(table.columns.index(f.column), f) for f in query.filters]
                for entity, index in changed:
                    if entity != query.entity_id or index > len(table.rows):
                        continue
                    row = table.rows[index - 1]
                    if all(f.matches(row[col]) for col, f in filters):
                        return True
            except TypeError, ValueError, IndexError:
                return True
    return False


def _include_dependents(
    targets: set[str], request: AIRequest, cases: dict[str, CaseFixture]
) -> None:
    """Follow explicit setup references even when cases select different rows."""
    baseline = next(s for s in request.sources if s.category == "test_case_baseline")
    dependents: dict[str, set[str]] = {}
    for key, section in case_sections(str(baseline.content)).items():
        if key not in cases:
            continue
        text = section + "\n" + (cases[key].execution_input or "")
        for link in re.findall(r"\bTC-\d{3,}\b", text):
            if link != key:
                dependents.setdefault(link, set()).add(key)
    pending = list(targets)
    while pending:
        added = dependents.get(pending.pop(), set()) - targets
        targets.update(added)
        pending.extend(added)


def _warning_changes(
    before: AIRequest, after: AIRequest, dataset: SyntheticDataset
) -> set[str] | None:
    """Only derived link diagnostics may vary independently of approved evidence."""
    if before == after:
        return set()

    def split(request: AIRequest) -> tuple[AIRequest, set[str]]:
        """Separate derived fixture warnings from the stable review inputs."""
        links = [s for s in request.sources if s.category == "fixture_link_evidence"]
        stable = replace(
            request, sources=tuple(s for s in request.sources if s not in links)
        )
        return stable, {
            w for source in links for w in json.loads(source.content)["warnings"]
        }

    old, previous = split(before)
    new, current = split(after)
    if old != new:
        return None
    targets = set()
    for warning in previous ^ current:
        if match := re.match(r"^(TC-\d{3,}):", warning):
            targets.add(match[1])
        elif match := re.match(r"^(ENT-\d+) row (\d+) has ", warning):
            targets.update(row_consumers(dataset, {(match[1], int(match[2]))}))
        else:
            return None
    return targets


def _catalog_targets(
    review: ArtifactQualityReview, dataset: SyntheticDataset
) -> set[str]:
    """Reuse isolated case passes only when the catalog alone reported defects."""
    # The merged rejection contains coverage from every failed review. Any
    # case verdict, missing subject or global finding requires normal review.
    subjects = {f"CATALOG-{t.entity_id}": t.entity_id for t in dataset.tables}
    if (
        not review.findings
        or review.decision_checks
        or len(review.coverage) != len(subjects)
        or {row.evidence for row in review.coverage} != subjects.keys()
        or any(f.item_key not in subjects for f in review.findings)
    ):
        return set()
    for row in review.coverage:
        table = subjects[row.evidence]
        if (
            row.status != "covered"
            or row.candidate_location != f"/tables/{table}/columns/0"
        ):
            return set()
    text = review.model_dump_json(include={"findings"}).upper()
    tables = {subjects[f.item_key] for f in review.findings}
    tables.update(re.findall(r"\bENT-\d+\b", text))
    if not tables <= set(subjects.values()):
        return set()
    return set(re.findall(r"\bTC-\d+\b", text)) | {
        key
        for key, case in _case_map(dataset).items()
        if case.seed_mode == "shared"
        or any(
            ref.entity_id in tables
            for ref in (*case.rows, *case.count_checks, *(case.read_scope or ()))
        )
    }


@dataclass(frozen=True)
class FixtureRejection:
    """Carry forward passes bound to the validated dataset and review evidence."""

    request: AIRequest
    dataset: SyntheticDataset
    review: ArtifactQualityReview

    def affected_cases(
        self, request: AIRequest, dataset: SyntheticDataset, required: set[str]
    ) -> FixtureReviewScope | None:
        """Recheck findings and every case whose effective starting state changed."""
        targets = fixture_review_targets(self.review, self.dataset)
        catalog_only = not targets and any(
            source.category == "fixture_storage_schema" for source in request.sources
        )
        if catalog_only:
            targets = _catalog_targets(self.review, self.dataset)
        warnings = _warning_changes(self.request, request, dataset)
        if not targets or warnings is None or not (targets | warnings) <= required:
            return None
        targets.update(warnings)
        before, after = _case_map(self.dataset), _case_map(dataset)
        if before.keys() != required or after.keys() != required:
            return None
        # Schema, global limitations and other dataset-wide changes require a
        # new review. Compare the normalized result, not just requested edits.
        exclude = {"scenario_coverage": True, "tables": {"__all__": {"rows"}}}
        if self.dataset.model_dump(exclude=exclude) != dataset.model_dump(
            exclude=exclude
        ):
            return None
        changed = _row_changes(self.dataset, dataset)
        for key, case in after.items():
            if (
                case.model_dump_json() != before[key].model_dump_json()
                or _reads_changed(case, self.dataset, dataset, changed)
                or any((row.entity_id, row.row) in changed for row in case.rows)
            ):
                targets.add(key)
        _include_dependents(targets, request, after)
        if targets == required:
            return None
        # A catalog finding must be rechecked even if the model only edited
        # a case description or changed which records it selects.
        catalog = (
            catalog_only
            or bool(changed)
            or request != self.request
            or any(
                f.location.lstrip("/").startswith(("tables.", "tables/"))
                for f in self.review.findings
            )
        )
        return FixtureReviewScope(targets, catalog_changed=catalog)


class _Table(BaseModel):
    """Ordered columns and values for the review projection."""

    columns: list[str]
    rows: dict[str, list[FixtureValue]]


class _Batch(BaseModel):
    """A named group of fixture checks for one review request."""

    title: str
    limitations: list[str]
    complete_catalog: bool
    tables: dict[str, _Table]
    scenario_coverage: dict[str, CaseFixture]

    def permits(self, key: str, path: str) -> bool:
        """A case cannot borrow a sibling setup or an unloaded isolated row."""
        case = self.scenario_coverage[key]
        if path.startswith(f"/scenario_coverage/{key}/"):
            return path.rsplit("/", 1)[-1] in {"execution_input", "reason"}
        match = re.fullmatch(
            r"/tables/(ENT-\d+)/(?:columns/\d+|rows/([1-9]\d*)(?:/\d+)?)", path
        )
        if not match:
            return False
        return case.seed_mode == "shared" or any(
            ref.entity_id == match[1] and (not match[2] or str(ref.row) == match[2])
            for ref in case.rows
        )


def _batch(
    dataset: SyntheticDataset, cases: dict[str, CaseFixture], full: bool
) -> _Batch:
    """Retain original one-based row identities including selected parent records."""
    selected = {(r.entity_id, r.row) for case in cases.values() for r in case.rows}
    tables = {}
    for table in dataset.tables:
        rows = {
            str(i): row
            for i, row in enumerate(table.rows, 1)
            if full or (table.entity_id, i) in selected
        }
        if rows or full:
            tables[table.entity_id] = _Table(columns=table.columns, rows=rows)
    return _Batch(
        title=dataset.title,
        limitations=dataset.limitations,
        complete_catalog=full,
        tables=tables,
        scenario_coverage=cases,
    )


def _batch_links(links: tuple[AISource, ...], batch: _Batch) -> tuple[AISource, ...]:
    """Give case warnings to their owner and check all global links at least once."""
    selected = {
        f"{entity} row {number}"
        for entity, table in batch.tables.items()
        for number in table.rows
    }
    result = []
    for source in links:
        warnings = []
        for warning in json.loads(source.content)["warnings"]:
            if warning.startswith("TC-"):
                if warning.partition(":")[0] not in batch.scenario_coverage:
                    continue
            elif (
                not batch.complete_catalog
                and warning.partition(" has ")[0] not in selected
            ):
                continue
            warnings.append(warning)
        if warnings:
            report = json.dumps(
                {"count": len(warnings), "warnings": warnings}, sort_keys=True
            )
            result.append(
                replace(
                    source,
                    artifact_id=uuid5(NAMESPACE_URL, report),
                    content=report,
                    cacheable=False,
                )
            )
    return tuple(result)


class EarlyFixtureReviews:
    """Own provisional checks until the complete, normalized dataset is available."""

    def __init__(
        self,
        provider: AIProvider,
        request: AIRequest,
        storage: ArtifactStorage | None,
        usage: list[AIResult],
        validate: Callable[[SyntheticDataset], Awaitable[tuple[AISource, ...]]],
    ) -> None:
        """Keep each provisional result private to its generating stage."""
        self.provider = provider
        self.request = request
        self.storage = storage
        self.usage = usage
        self.validate = validate
        self.jobs: dict[
            tuple[str, ...],
            asyncio.Task[tuple[str, ArtifactQualityReview | None] | None],
        ] = {}

    def start(
        self,
        dataset: SyntheticDataset,
        ids: tuple[str, ...],
        entries: list[CaseFixture],
        groups: int,
    ) -> None:
        """Use a freed writer slot only while sibling setup writers are outstanding."""
        width = gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY
        limit = getattr(self.provider, "concurrency_limit", width)
        if (
            groups > min(width, limit if isinstance(limit, int) else width)
            or len(self.jobs) >= groups - 1
            or ids in self.jobs
            or any(case.seed_mode != "isolated" for case in entries)
        ):
            return
        snapshot = dataset.model_copy(update={"scenario_coverage": entries}, deep=True)
        self.jobs[ids] = asyncio.create_task(self._preview(snapshot, ids))

    async def _preview(
        self, snapshot: SyntheticDataset, ids: tuple[str, ...]
    ) -> tuple[str, ArtifactQualityReview | None] | None:
        """Check only the frozen batch, never a partially assembled global catalog."""
        try:
            supplemental = await self.validate(snapshot)
            return await review_fixture_batches(
                self.provider,
                replace(self.request, sources=(*self.request.sources, *supplemental)),
                snapshot,
                set(ids),
                self.storage,
                self.usage,
                None,
                preview=ids,
            )
        except ProviderUnavailableError, ValueError:
            # The canonical pass owns defects and transport failures.
            return None

    async def aclose(self) -> None:
        """Drain unused or cancelled previews before leaving the stage."""
        tasks = list(self.jobs.values())
        self.jobs.clear()
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)


async def review_fixture_batches(
    provider: AIProvider,
    request: AIRequest,
    dataset: SyntheticDataset,
    required: set[str],
    storage: ArtifactStorage | None,
    usage: list[AIResult],
    progress: ProgressReporter | None,
    *,
    affected: FixtureReviewScope | None = None,
    previous: FixtureRejection | None = None,
    early: EarlyFixtureReviews | None = None,
    preview: tuple[str, ...] | None = None,
) -> tuple[str, ArtifactQualityReview | None] | None:
    """Use the existing exact-evidence review cache independently for each batch."""
    baseline = next(s for s in request.sources if s.category == "test_case_baseline")
    sections = case_sections(str(baseline.content))
    cases = _case_map(dataset)
    selected = required if affected is None else affected.case_ids
    if (
        (
            sections.keys() != required
            if preview is None
            else not required <= sections.keys()
        )
        or cases.keys() != required
        or len(dataset.scenario_coverage) != len(required)
        or not selected
        or not selected <= required
    ):
        raise ValueError("Fixture review requires the complete validated set of cases.")
    # Keep the catalog verdict independent from case setup checks.
    # Unchanged tables need only the selected rows for isolated setup edits.
    check_catalog = affected is None or affected.catalog_changed
    separate_catalog = any(
        s.category == "fixture_storage_schema" for s in request.sources
    )
    review_catalog = bool(check_catalog and separate_catalog and dataset.tables)
    ordered = sorted(
        (k for k in sections if k in selected),
        key=lambda k: (cases[k].seed_mode != "shared", not _complex_setup(cases[k])),
    )
    groups = _review_groups(ordered, cases)
    if early and early.jobs and affected is None and previous is None:
        # Preserve the exact owner boundaries of completed setup groups when
        # doing so does not add a call or mix shared and isolated snapshots.
        planned = _balanced_groups(list(sections))
        if all(c.seed_mode == "isolated" for c in cases.values()) and len(
            planned
        ) == len(groups):
            groups = planned
    if affected is not None:
        report_progress(
            progress,
            stage="synthetic_data",
            step="reviewing",
            message=f"Rechecking {len(selected)} affected test cases",
            revision_task_ids=sorted(selected),
        )
    stable = tuple(
        s
        for s in request.sources
        if s is not baseline
        and s.category != "fixture_link_evidence"
        and not s.category.startswith("prior_")
    )
    links = tuple(s for s in request.sources if s.category == "fixture_link_evidence")
    instruction = (
        request.system_instruction
        + "\n\n"
        + render_prompt("synthetic_test_data/fixture_messages", "batch_review")
    )
    completed = 0
    pending = previous.review if previous else None

    def evidence(batch: _Batch) -> tuple[AISource, ...]:
        """Attach the batch's case descriptions and warnings to shared evidence."""
        text = "".join(sections[k] for k in batch.scenario_coverage)
        local = replace(baseline, content=text, cacheable=False)
        return (*stable, local, *_batch_links(links, batch))

    def patch_sources(keys: set[str]) -> tuple[AISource, ...]:
        """Recheck only the disputed cases against the data each can load."""
        assigned = {k: cases[k] for k in sorted(keys)}
        full = any(c.seed_mode == "shared" for c in assigned.values())
        batch = _batch(dataset, assigned, full)
        content = batch.model_dump_json()
        candidate = AISource(
            uuid5(NAMESPACE_URL, content),
            "candidate-for-review.json",
            "candidate_for_review",
            "application/json",
            content,
            cacheable=False,
        )
        # Existing verdicts need exact fixture proof. Missing verdicts use
        # the original review request with all approved documents.
        return (*repair_sources(evidence(batch), set()), candidate)

    def patch_guidance(keys: set[str]) -> str:
        """Give each disputed case its own row choices, even in a mixed batch."""
        choices = {}
        for key in sorted(keys):
            case = cases[key]
            if case.seed_mode == "shared":
                choices[key] = "all rows in the catalog"
            else:
                choices[key] = [
                    f"/tables/{r.entity_id}/rows/{r.row}" for r in case.rows
                ]
        return render_prompt(
            "synthetic_test_data/fixture_messages",
            "case_citations",
            choices=json.dumps(choices, separators=(",", ":")),
        )

    async def check(
        index: int, ids: list[str]
    ) -> ArtifactQualityReview | tuple[str, ArtifactQualityReview | None] | None:
        """Review a fixture batch and update completed work."""
        assigned = {k: cases[k] for k in ids}
        full = (check_catalog and not separate_catalog and index == 0) or any(
            c.seed_mode == "shared" for c in assigned.values()
        )
        batch = _batch(dataset, assigned, full)
        scoped = replace(
            request,
            sources=evidence(batch),
            prompt_version=request.prompt_version + "-batch-v3",
            fixture_case_ids=tuple(ids),
            # Count each revised review round once, on the catalog or first
            # batch. Repeated inputs and citation retries still count separately.
            recovery=request.recovery and not review_catalog and index == 0,
        )
        if pending:
            # A passing row must explicitly resolve the earlier defect for the
            # same case. A different reviewer cannot silently omit that issue.
            prior = [
                f
                for f in pending.findings
                if f.item_key in assigned
                or f.item_key is None
                and any(key in f.evidence or key in f.issue for key in assigned)
            ]
            unresolved = [
                c
                for c in pending.coverage
                if c.status != "covered"
                and (match := re.match(r"^TC-\d+\b", c.evidence))
                and match[0] in assigned
            ]
            if prior or unresolved:
                local = pending.model_copy(
                    update={
                        "findings": prior,
                        "coverage": unresolved,
                        "decision_checks": [],
                    }
                )
                scoped = replace(
                    scoped,
                    messages=(
                        *scoped.messages,
                        AIMessage(
                            "user",
                            render_prompt(
                                "synthetic_test_data/fixture_messages",
                                "verify_prior",
                                findings=format_fixture_feedback(
                                    local, review_only=True
                                ),
                            ),
                        ),
                    ),
                )

        async def run_batch() -> ArtifactQualityReview | None:
            """Run the identical proof contract for provisional and final checks."""
            rejection = None
            try:
                result = await review_artifact(
                    provider,
                    scoped,
                    batch,
                    review_instruction=instruction,
                    required_coverage_ids=set(ids),
                    require_candidate_quotes=True,
                    enforce_source_inventory=False,
                    include_generation_contract=False,
                    resume_coverage=True,
                    evidence_scope=ReviewEvidenceScope(
                        re.compile(
                            r"/scenario_coverage/TC-\d+/(?:execution_input|reason)"
                        ),
                        batch.permits,
                        patch_sources,
                        patch_guidance,
                    ),
                    thinking_level=level,
                    storage=storage,
                )
            except QualityReviewError as exc:
                usage.extend(exc.usage)
                rejection = exc.review
            else:
                usage.append(result)
            return rejection

        def complete(
            rejection: ArtifactQualityReview | None,
        ) -> ArtifactQualityReview | None:
            """Update progress only for the final, validated candidate."""
            nonlocal completed
            completed += len(ids)
            action = "Rechecked" if affected is not None else "Reviewed fixtures for"
            total = len(selected) if affected is not None else len(required)
            noun = (
                ("affected test case" if total == 1 else "affected test cases")
                if affected is not None
                else ("test case" if total == 1 else "test cases")
            )
            report_progress(
                progress,
                stage="synthetic_data",
                step="reviewing",
                chunks_completed=completed,
                chunks_total=total,
                message=f"{action} {completed} of {total} {noun}",
            )
            return rejection

        level = fixture_thinking(dataset, scoped, set(ids), full=full)
        if preview is not None or (early and tuple(ids) in early.jobs):
            identity = request_digest(
                scoped,
                provider,
                candidate=batch.model_dump_json(),
                instruction=instruction,
                reviewer=gemini_config.GEMINI_REVIEW_MODEL,
                thinking=level,
                recovery=scoped.recovery,
            )
            if preview is not None:
                return identity, await run_batch()
            task = early.jobs.pop(tuple(ids))
            prior_result = None if task.cancelled() else await task
            if prior_result is not None and prior_result[0] == identity:
                return complete(prior_result[1])
        return complete(await run_batch())

    async def catalog() -> ArtifactQualityReview | None:
        """Check shared records once, independently of the first case group."""
        batch = _batch(dataset, {}, True)
        scoped = replace(
            request,
            sources=(*stable, *links, *_boundary_inputs(baseline, sections)),
            prompt_version=request.prompt_version + "-catalog",
        )
        if pending:
            subjects = {f"CATALOG-{key}" for key in batch.tables}
            catalog_findings = [
                f
                for f in pending.findings
                if f.item_key in subjects
                or f.item_key is None
                and f.location.lstrip("/").startswith(("tables.", "tables/"))
            ]
            if catalog_findings:
                scoped = replace(
                    scoped,
                    messages=(
                        *scoped.messages,
                        AIMessage(
                            "user",
                            render_prompt(
                                "synthetic_test_data/fixture_messages",
                                "verify_prior",
                                findings=json.dumps(
                                    [
                                        {
                                            k: v
                                            for k, v in f.model_dump().items()
                                            if k
                                            in {
                                                "item_key",
                                                "location",
                                                "issue",
                                                "evidence",
                                                "correction",
                                            }
                                        }
                                        for f in catalog_findings
                                    ],
                                    ensure_ascii=False,
                                    separators=(",", ":"),
                                ),
                            ),
                        ),
                    ),
                )
        try:
            result = await review_artifact(
                provider,
                scoped,
                batch,
                review_instruction=render_prompt(
                    "synthetic_test_data/fixture_messages", "catalog_review"
                ),
                coverage_subjects={
                    f"CATALOG-{key}": (f"/tables/{key}/columns/0", table.columns[0])
                    for key, table in batch.tables.items()
                },
                resume_coverage=True,
                thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
                enforce_source_inventory=False,
                include_generation_contract=False,
                require_candidate_quotes=True,
                storage=storage,
            )
        except QualityReviewError as exc:
            usage.extend(exc.usage)
            return exc.review
        usage.append(result)
        return None

    checks = [partial(check, i, ids) for i, ids in enumerate(groups)]
    if preview is not None:
        return await check(0, list(preview))
    if review_catalog:
        checks.insert(0, catalog)
    QualityReviewError.raise_for_failures(await run_independent(checks))
    return None
