"""Enforce time limits independently of transport, schema and model vendor.

Each request has a hard ceiling. Its progress estimate, connection limit and
stream inactivity timer have different purposes and independent diagnostics.
"""

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from math import ceil

from config.v1.agent_run_config import agent_run_config as settings
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIRequest, request_metrics
from utils.v1.errors import ProviderUnavailableError


def connect_seconds() -> float:
    """Return the connection timeout shared by model transports."""
    return settings.AIAE_MODEL_CONNECT_SECONDS


def request_limit(request: AIRequest) -> float:
    """Always respect shorter explicit deadlines and remaining project budgets."""
    limit = settings.AIAE_MODEL_TIMEOUT_SECONDS or (
        gemini_config.GEMINI_REQUEST_TIMEOUT_SECONDS
    )
    if request.timeout_seconds is not None:
        limit = min(limit, request.timeout_seconds)
    return limit


def record_retry_after(value: str | None) -> None:
    """Retain only a delay, never the original provider headers."""
    metrics = request_metrics.get()
    if metrics is None or not value:
        return
    try:
        if value.isdecimal():
            seconds = int(value)
        else:
            remaining = parsedate_to_datetime(value) - datetime.now(UTC)
            seconds = ceil(remaining.total_seconds())
    except ValueError, TypeError, OverflowError:
        return
    if seconds > 0:
        # No admission can wait longer than this without exhausting the request.
        metrics["retry_after_seconds"] = min(seconds, 1800)


@asynccontextmanager
async def stream_watch(request: AIRequest) -> AsyncIterator[Callable[[], None]]:
    """Bound opening and silence between frames, including hidden reasoning."""
    metrics = request_metrics.get()
    loop = asyncio.get_running_loop()
    started = loop.time()
    last = None
    first = settings.AIAE_MODEL_FIRST_RESPONSE_SECONDS
    idle = settings.AIAE_MODEL_IDLE_SECONDS
    # Let measured slow starts extend the first-frame allowance. Never shorten
    # it after a run of small requests. The outer request cap remains absolute.
    if metrics is not None:
        first = max(first, int(metrics.get("expected_first_frame_ms", 0)) / 1000)
        metrics["first_response_limit_ms"] = round(first * 1000)
        metrics["idle_limit_ms"] = round(idle * 1000)
    timer = asyncio.timeout(first)

    def check_peers() -> None:
        """Shorten only a silent opening with enough comparable completed work."""
        if last is not None or request.peer_first_frame_ms is None:
            return
        estimate = request.peer_first_frame_ms()
        if estimate is None:
            return
        # The estimate includes the journal's margin. Leave twice that much
        # time for an outlier and never shorten a known slow opening.
        limit = max(45, 2 * estimate / 1000)
        if limit < first:
            timer.reschedule(started + limit)
            if metrics is not None:
                metrics["first_response_limit_ms"] = round(limit * 1000)
                metrics["expected_first_frame_ms"] = estimate

    peer_check = (
        loop.call_later(45, check_peers)
        if request.peer_first_frame_ms and first > 45
        else None
    )

    def progress() -> None:
        """Record frame timing and renew the stream idle deadline."""
        nonlocal last
        now = loop.time()
        if metrics is not None:
            if last is None:
                metrics.setdefault("first_frame_ms", round((now - started) * 1000))
            else:
                metrics["max_frame_gap_ms"] = max(
                    int(metrics.get("max_frame_gap_ms", 0)), round((now - last) * 1000)
                )
            metrics["stream_frames"] = int(metrics.get("stream_frames", 0)) + 1
        last = now
        timer.reschedule(now + idle)

    try:
        async with timer:
            yield progress
    except TimeoutError as exc:
        if not timer.expired():
            raise
        if metrics is not None:
            metrics["timeout_origin"] = "first_frame" if last is None else "idle"
        failure = ProviderUnavailableError("provider_timeout")
        failure.first_frame_timeout = last is None
        raise failure from exc
    finally:
        if peer_check is not None:
            peer_check.cancel()


@asynccontextmanager
async def request_watch(
    request: AIRequest, soft: float | None = None
) -> AsyncIterator[None]:
    """Observe the expected latency and cancel only at the hard deadline."""
    loop = asyncio.get_running_loop()
    metrics = request_metrics.get()
    limit = request_limit(request)
    timer = asyncio.timeout(limit)

    def check_progress() -> None:
        """Record a missed latency target without cancelling generation."""
        if metrics is not None:
            metrics["soft_deadline_exceeded"] = True
            metrics["frames_at_soft_deadline"] = int(metrics.get("stream_frames", 0))

    check = loop.call_later(soft, check_progress) if soft and soft < limit else None
    try:
        async with timer:
            yield
    except TimeoutError as exc:
        if not timer.expired():
            raise
        if metrics is not None:
            metrics["timeout_origin"] = "hard"
        raise ProviderUnavailableError("provider_timeout") from exc
    finally:
        if check:
            check.cancel()
