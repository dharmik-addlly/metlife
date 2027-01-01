"""Estimate model behavior from comparable requests within one project version.

Use recent provider timings and token usage to calibrate streaming timeouts
and output budgets. Exclude cached responses and undispatched requests.
"""

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from math import ceil, sqrt
from statistics import median

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.budget import charged_output

# Use the same minimum history and window as the workflow latency estimator.
MIN_SAMPLES = 5
_WINDOW = 64
_SIZE_KEYS = ("source_bytes", "message_bytes", "instruction_bytes")
type Measurement = Mapping[str, object]


def comparable(history: Iterable[Measurement], target: dict) -> Iterator[Measurement]:
    """Keep recent physical sends with matching policy, work and input size."""
    size = sum(target[key] for key in _SIZE_KEYS)
    count = 0
    for prior in history:
        if prior.get("dispatched") is False or prior.get("provider") in {
            "reviewed-cache",
            "saved-draft",
        }:
            continue
        if any(
            prior.get(key) != target.get(key)
            for key in (
                "model",
                "stage",
                "step",
                "thinking_level",
                "review_timing_group",
            )
        ):
            continue
        if any(
            prior.get(key) and target.get(key) and prior[key] != target[key]
            for key in ("prompt_version", "node", "route")
        ):
            continue
        previous = sum(prior[k] for k in _SIZE_KEYS if type(prior.get(k)) is int)
        if previous / 2 <= size <= previous * 2:
            yield prior
            count += 1
            if count >= _WINDOW:
                break


def calibrate_stream(
    history: Iterable[Measurement], row: dict, ceiling: float
) -> list[int]:
    """Estimate opening and idle windows independently of total response time."""
    samples, first_frames, gaps = [], [], []
    stalls = {}
    reset_latency = False
    for prior in comparable(history, row):
        if prior.get("error_code") == "provider_timeout":
            reset_latency = True
            stalls.setdefault(prior.get("timeout_origin"), prior)
            continue
        if prior.get("status") != "completed":
            continue
        elapsed = prior.get("latency_ms")
        if not reset_latency and type(elapsed) is int and elapsed > 0:
            samples.append(elapsed)
        # Different proportions of evidence and conversation can change the
        # opening latency even for two prompts of the same total size.
        if not all(
            type(prior.get(key)) is int
            and 0.8 * row[key] <= prior[key] <= 1.25 * row[key]
            for key in ("source_bytes", "message_bytes")
        ):
            continue
        if (
            "first_frame" not in stalls
            and type(first := prior.get("first_frame_ms")) is int
        ):
            first_frames.append(first)
        if "idle" not in stalls and type(gap := prior.get("max_frame_gap_ms")) is int:
            gaps.append(gap)

    # A timeout is a lower bound. Split the remaining headroom on a
    # multiplicative scale until the new measurements establish a tail.
    for origin, observed, field, limit in (
        (
            "first_frame",
            first_frames,
            "expected_first_frame_ms",
            "first_response_limit_ms",
        ),
        ("idle", gaps, "expected_frame_gap_ms", "idle_limit_ms"),
    ):
        if len(observed) >= MIN_SAMPLES:
            slow = sorted(observed)[ceil(len(observed) * 0.95) - 1]
            row[field] = min(int(ceiling * 1000), ceil(slow * 1.25))
        elif (
            type(bound := stalls.get(origin, {}).get(limit)) is int
            and 0 < bound < ceiling * 1000
        ):
            row[field] = int(sqrt(bound * ceiling * 1000))
    return samples


@dataclass(frozen=True)
class ExecutionProfile:
    """Use measured resource consumption per schema-valid response."""

    samples: int = 0
    accepted: int = 0
    elapsed_ms: int = 0
    bytes_per_token: float | None = None
    output_tokens: int | None = None
    cost: float | None = None
    rejected_route: bool = False

    def improves_on(self, current: ExecutionProfile) -> bool:
        """Require support for both options and preserve validation reliability."""
        if min(self.samples, current.samples) < MIN_SAMPLES or not self.accepted:
            return False
        if self.accepted * current.samples < current.accepted * self.samples:
            return False
        if (
            self.cost is not None
            and current.cost is not None
            and self.cost * current.accepted > current.cost * self.accepted
        ):
            return False
        return self.elapsed_ms * current.accepted < current.elapsed_ms * self.accepted


def summarize(history: Iterable[Measurement], target: dict) -> ExecutionProfile:
    """Count failed attempts in time and cost without learning their output size."""
    rows = list(comparable(history, target))
    if not rows:
        return ExecutionProfile()
    density, outputs = [], []
    elapsed = successes = 0
    rates = gemini_config.AIAE_TOKEN_RATES_USD_PER_MILLION.get(target["model"])
    cost = 0.0 if rates else None
    for row in rows:
        elapsed += row.get("latency_ms") or 0
        incoming, outgoing = row.get("input_tokens"), row.get("output_tokens")
        cached = row.get("cached_input_tokens")
        if rates and cost is not None:
            if (
                all(type(n) is int for n in (incoming, outgoing, cached))
                and 0 <= cached <= incoming
            ):
                cost += (
                    (incoming - cached) * rates.input
                    + cached * rates.cached_input
                    + charged_output(row, incoming, outgoing) * rates.output
                ) / 1_000_000
            else:
                cost = None
        if row.get("status") != "completed":
            continue
        successes += 1
        size = row.get("request_bytes")
        if (
            type(incoming) is int
            and incoming > 0
            and type(size) is int
            and size > 0
            and row.get("input_size_band") != "binary"
        ):
            density.append(size / incoming)
        if type(outgoing) is int and outgoing > 0:
            outputs.append(outgoing)
    return ExecutionProfile(
        samples=len(rows),
        accepted=successes,
        elapsed_ms=elapsed,
        cost=cost,
        bytes_per_token=median(density) if len(density) >= MIN_SAMPLES else None,
        output_tokens=ceil(median(outputs)) if len(outputs) >= MIN_SAMPLES else None,
        rejected_route=rows[0].get("error_code") == "provider_invalid_request",
    )
