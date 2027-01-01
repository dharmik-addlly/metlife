"""Review task ownership independently of test placement and merge the evidence.

A group verifies only the outcomes assigned to its tasks. The shared review
owns the dependency graph, final test placements and project-wide decisions.
"""

import re
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from itertools import batched

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import AIProvider, AIRequest, AIResult
from core.v1.services.agents.runtime.quality_review import (
    COVERAGE_ID,
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.planning.schemas import TaskPlan
from core.v1.services.requirements.baseline_contract import scope_scenarios
from core.v1.storage.artifact_storage import ArtifactStorage

GROUP = render_prompt("implementation_plan/drafting_messages", "review_task_group")
SHARED = render_prompt("implementation_plan/drafting_messages", "review_task_graph")


def review_capacity(provider: AIProvider) -> int:
    """Use the current admission limit, including provider throttling."""
    configured = gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY
    live = getattr(provider, "concurrency_limit", None)
    return min(configured, live) if isinstance(live, int) else configured


async def _review(
    call: Callable, usage: list[AIResult]
) -> tuple[ArtifactQualityReview, bool]:
    """Keep the failed verdict so the host can patch all reported problems together."""
    try:
        result = await call()
    except QualityReviewError as error:
        usage.extend(error.usage)
        return error.review, False
    usage.append(result)
    return result.output, True


def group_review_jobs(
    provider: AIProvider,
    request: AIRequest,
    plan: TaskPlan,
    subjects: dict[str, tuple[str, str]],
    usage: list[AIResult],
    storage: ArtifactStorage | None,
) -> list[Callable]:
    """Keep original task indices and all owners for each multi-task outcome."""
    # Tasks with blockers or open decisions stay with the full shared graph review,
    # while independent clean tasks still review their obligations in parallel.
    blocked = {
        i
        for i, task in enumerate(plan.tasks)
        if task.blockers or task.open_decisions
    }
    jobs = []
    positions = {
        key: {int(i) for i in re.findall(r"tasks\[(\d+)\]", path)}
        for key, (path, _) in subjects.items()
        if key.startswith("OBL-")
    }
    if any(not ids or max(ids) >= len(plan.tasks) for ids in positions.values()):
        return []
    eligible = {key for key, ids in positions.items() if not (ids & blocked)}
    for group in batched(range(len(plan.tasks)), 2, strict=False):
        keys = {key for key in eligible if min(positions[key]) in group}
        if not keys:
            continue
        indices = set().union(*(positions[key] for key in keys))
        owners = {r for i in indices for r in plan.tasks[i].requirement_ids}
        sources = tuple(
            s
            for s in request.sources
            if s.category
            in {
                "requirement_baseline",
                "context_package",
            }
        )
        scoped = replace(
            request,
            sources=tuple(
                sorted(scope_scenarios(sources, owners), key=lambda s: not s.cacheable)
            ),
        )
        call = partial(
            review_artifact,
            provider,
            scoped,
            plan,
            review_instruction=GROUP,
            include_generation_contract=False,
            enforce_source_inventory=False,
            storage=storage,
            coverage_subjects={key: subjects[key] for key in sorted(keys)},
            review_rows={
                "tasks": indices,
                "coverage": {
                    i
                    for i, row in enumerate(plan.coverage)
                    if row.requirement_id in owners
                },
            },
        )
        job = partial(_review, call, usage)
        job.coverage_keys = frozenset(keys)
        jobs.append(job)
    return jobs


async def finish_review(
    groups: list[tuple[ArtifactQualityReview, bool]],
    cross_review: Callable,
    subjects: dict[str, tuple[str, str]],
    usage: list[AIResult],
    *,
    pending: list[Callable],
    capacity: int | None = None,
) -> None:
    """Require every group plus the final shared graph and placement check."""
    if not groups and not pending:
        usage.append(await cross_review())
        return
    delegated = {
        key
        for job in pending
        for key in getattr(job, "coverage_keys", ())
    }
    for review, _ in groups:
        for row in review.coverage:
            if (match := COVERAGE_ID.match(row.evidence)) and match[1] in subjects:
                delegated.add(match[1])
    remaining = {k: v for k, v in subjects.items() if k not in delegated}
    # The complete graph still needs an independent check when all named
    # subjects are obligations. Do not ask for their verdicts a second time.
    if subjects:
        cross_review = partial(
            cross_review, focus=SHARED, coverage_subjects=remaining or None
        )
    # Start the graph check first so it shares the same concurrency limit as
    # refreshed groups. A scoped correction with only obligations still needs it.
    if pending:
        shared, *fresh = await run_independent(
            [partial(_review, cross_review, usage), *pending], limit=capacity
        )
        groups.extend(fresh)
    else:
        shared = await _review(cross_review, usage)
    results = [*groups, shared]
    if all(passed for _, passed in results):
        return
    # Report a failed group in this round, then discard it before a graph-only
    # retry. The exact review cache can still serve unchanged passing groups.
    if any(not passed for _, passed in groups):
        groups.clear()
    reviews = [r for r, _ in results]
    raise QualityReviewError(
        ArtifactQualityReview(
            coverage=[row for r in reviews for row in r.coverage],
            findings=list(
                {f.model_dump_json(): f for r in reviews for f in r.findings}.values()
            ),
            decision_checks=list(
                {
                    d.model_dump_json(): d for r in reviews for d in r.decision_checks
                }.values()
            ),
        )
    )
