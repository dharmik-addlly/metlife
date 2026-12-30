"""Optional cumulative foreground limits for explicitly selected benchmark versions.

Count active execution intervals across commands, excluding gaps for human
review. A native step owns the timer and cancels its own work on expiry.
"""

import asyncio
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from contextvars import ContextVar
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.agent_run_config import agent_run_config
from core.v1.services.agents.budget_store import StageInterval, stage_intervals
from utils.v1.errors import ProviderUnavailableError

_STAGES = frozenset(
    {
        "context_clarification",
        "context_package",
        "requirement_baseline",
        "data_source_catalog",
        "data_mapping_feasibility",
        "data_flow_design",
        "entity_relationship_design",
        "architecture_design",
        "test_case_baseline",
        "html_prototype",
        "synthetic_dataset",
        "implementation_plan",
    }
)
_clock: ContextVar[asyncio.Timeout | None] = ContextVar("stage_clock", default=None)


def _expired() -> ProviderUnavailableError:
    """Pause further attempts while preserving the existing stage checkpoints."""
    return ProviderUnavailableError(
        "stage_recovery_budget_exhausted",
        message="The stage reached its active time limit. Completed checkpoints "
        "are retained. Review the benchmark budget before resuming.",
    )


@asynccontextmanager
async def stage_clock() -> AsyncIterator[None]:
    """Interrupt the owning step, including waits for a privately prepared draft."""
    if not agent_run_config.AIAE_BENCHMARK_STAGE_SECONDS:
        yield
        return
    timer = asyncio.timeout(None)
    try:
        async with timer:
            with _clock.set(timer):
                yield
    except TimeoutError as exc:
        if timer.expired():
            raise _expired() from exc
        raise


def _decision_owner(step: str | None) -> str | None:
    """Recover the actual reviewed artifact, independent of subsequent navigation."""
    if step and step.startswith("context.chat.decision."):
        kind = step.removeprefix("context.chat.decision.")
        if kind in _STAGES:
            return kind
    return None


def _usage(
    rows: Iterable[StageInterval],
    run_type: str,
) -> tuple[str | None, float]:
    """Charge the union of execution intervals, excluding review and queue gaps."""
    latest = None
    spans = []
    for kind, prompt, start, end, step in rows:
        if kind in _STAGES:
            latest = kind
        elif kind == "context_chat" and "-decision-v" in (prompt or ""):
            # Legacy rows have no recorded review target.
            kind = _decision_owner(step) or latest
        else:
            continue
        if kind and end and end > start:
            spans.append((kind, start, end))
    stage = latest if run_type == "context_chat" else run_type
    total = 0.0
    through = None
    for kind, start, end in spans:
        if kind != stage:
            continue
        start = max(start, through) if through else start
        if start < end:
            total += (end - start).total_seconds()
            through = end
    return stage, total


async def bind_stage_clock(
    session: AsyncSession,
    system: UUID,
    version: UUID,
    run_type: str,
    prompt: str,
    step: str | None = None,
) -> None:
    """Read the ledger once before generation. Never hold a lock while generating."""
    timer = _clock.get()
    limit = agent_run_config.AIAE_BENCHMARK_STAGE_SECONDS.get(version)
    if (
        not timer
        or not limit
        or (
            run_type not in _STAGES
            and not (run_type == "context_chat" and "-decision-v" in (prompt or ""))
        )
    ):
        return
    start = asyncio.get_running_loop().time()
    history = await stage_intervals(
        session, system, version, _STAGES | {"context_chat"}
    )
    owner = _decision_owner(step) if run_type == "context_chat" else None
    stage, used = _usage(history, owner or run_type)
    if stage is None:
        return
    end = start + limit - used
    if end <= asyncio.get_running_loop().time():
        raise _expired()
    timer.reschedule(min(end, timer.when() or end))


def stage_remaining_ms() -> int | None:
    """Measure the native step's remaining allowance after waiting for a slot."""
    timer = _clock.get()
    if timer is None or (end := timer.when()) is None:
        return None
    return max(0, int((end - asyncio.get_running_loop().time()) * 1000))


def finish_stage_clock() -> None:
    """Do not interrupt publication or subsequent transitions after generation."""
    timer = _clock.get()
    if timer and not timer.expired() and timer.when() is not None:
        timer.reschedule(None)
