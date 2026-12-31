"""Audit the paired request experiments offline before making a rollout decision.

Read raw rows, including failed attempts. Refuse incomplete or incomparable pairs.
All timing and token results refer to the specific fixture used by their producers.
"""

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import median


def paired(rows: list[dict], policy: str, arms: tuple) -> list[tuple[dict, dict]]:
    """Reject duplicates, one-sided comparisons, and undersampled workloads."""
    pairs = defaultdict(dict)
    for row in rows:
        key, arm = row["pair"], row[policy]
        if arm not in arms or arm in pairs[key]:
            raise ValueError(f"Unexpected or duplicate {arm} in pair {key}")
        pairs[key][arm] = row
    if len(pairs) < 3 or any(len(p) != 2 for p in pairs.values()):
        raise ValueError("Need at least three complete pairs")
    return [(pair[arms[0]], pair[arms[1]]) for pair in pairs.values()]


def timings(pairs: list[tuple[dict, dict]]) -> dict:
    """Show paired timing changes as well as median and nearest-rank p95."""
    before, after = (
        sorted(r["wall_ms"] for r in arm) for arm in zip(*pairs, strict=True)
    )
    index = math.ceil(0.95 * len(pairs)) - 1
    changes = [b["wall_ms"] - a["wall_ms"] for a, b in pairs]
    return dict(
        pairs=len(pairs),
        median_ms=[median(before), median(after)],
        p95_ms=[before[index], after[index]],
        paired_delta_ms=changes,
        latency_improved=median(before) > median(after)
        and before[index] >= after[index],
    )


def usage(rows: tuple[dict, ...]) -> dict:
    """Keep unclassified input separate from the explicitly measured cache split."""
    sends = sum(row["http_sends"] for row in rows)
    calls = [c for r in rows for c in r["calls"]]
    if any(c["generation_http_attempts"] is None for c in calls):
        raise ValueError("Missing physical send count")
    measured = sum(c["generation_http_attempts"] for c in calls)
    if sends != measured:
        raise ValueError("Physical sends do not reconcile with transport counters")
    cached = uncached = unknown = known_reports = 0
    for call in calls:
        incoming = call["input_tokens"]
        cached_count = call["cached_input_tokens"]
        if incoming is None:
            continue
        if cached_count is None:
            unknown += incoming
        elif 0 <= cached_count <= incoming:
            known_reports += 1
            cached += cached_count
            uncached += incoming - cached_count
        else:
            raise ValueError("Invalid cache report")
    incomplete = sum(
        not c["usage_complete"]
        or c["input_tokens"] is None
        or c["output_tokens"] is None
        or c["provider_total_tokens"] is None
        for c in calls
    )
    outputs = [c["output_tokens"] for c in calls]
    return dict(
        sends=sends,
        cached=cached if known_reports or not calls else None,
        uncached=uncached if known_reports or not calls else None,
        input_split_unknown=unknown,
        missing_cache=sum(c["cached_input_tokens"] is None for c in calls),
        missing_usage=incomplete,
        output_reported=sum(outputs) if None not in outputs else None,
        tokens=sum(c["provider_total_tokens"] for c in calls)
        if not incomplete
        else None,
    )


def verified(row: dict) -> bool:
    """Match the recorded decision to the fixture and require its execution evidence."""
    if not row["passed"]:
        return False
    if row["fixture"] == "scan" and row["enabled"] and row["reason"] == "local":
        return not row["calls"] and row["http_sends"] == 0
    expected = {
        "brief": "allow",
        "exception": "deny",
        "conflict": "unresolved",
        "scan": "remote",
        "coding": "exact_edit",
    }
    return (
        row["reason"] == expected[row["fixture"]]
        and row["http_sends"] > 0
        and any(
            c["status"] == "completed" and c["output_validation"] == "accepted"
            for c in row["calls"]
        )
    )


def live(trials: list[dict]) -> dict:
    """Require a complete replacement cohort for each invalidated experiment."""
    groups = defaultdict(list)
    sent = excluded = 0
    for trial in trials:
        if sum(r["http_sends"] for r in trial["runs"]) != trial["sends"]:
            raise ValueError("Trial and run request counts disagree")
        sent += trial["sends"]
        for row in trial["runs"]:
            if row["fixture"] in trial.get("excluded_workloads", {}):
                excluded += row["http_sends"]
                continue
            groups[row["fixture"]].append(row)
    if set(groups) != {"brief", "exception", "conflict", "coding", "scan"}:
        raise ValueError("Missing or unknown workload")
    results = {}
    for name, rows in sorted(groups.items()):
        pairs = paired(rows, "enabled", (False, True))
        policies = {
            (c["model"], c["prompt_version"], c["thinking_level"])
            for row in rows
            for c in row["calls"]
        }
        if len(policies) != 1:
            raise ValueError(f"Model settings differ in {name}")
        a, b = (usage(arm) for arm in zip(*pairs, strict=True))
        eligible = all(verified(r) for r in rows) and all(
            u["tokens"] is not None and not u["missing_usage"] for u in (a, b)
        )
        elapsed = timings(pairs)
        results[name] = dict(
            **elapsed,
            control=a,
            pilot=b,
            verified=sum(verified(r) for r in rows),
            tokens_improved=eligible and a["tokens"] > b["tokens"],
            comparison_complete=eligible,
        )
        if not eligible:
            results[name]["latency_improved"] = False
    return dict(total_sends=sent, excluded_sends=excluded, workloads=results)


def native(trials: list[dict]) -> list[dict]:
    """Check the interrupted path against the same native software and assertions."""
    identities = set()
    results = []
    for trial in trials:
        pairs = paired(trial["runs"], "policy", ("observe", "targeted_v1"))
        for row in trial["runs"]:
            identities.add(
                (trial["image_id"], row["source_sha256"], row["suite_sha256"])
            )
            if (
                row["native_final_runs"] != 1
                or row["regenerated_edits"]
                or row["interruptions"] != 1
                or sorted(row["verified_test_ids"]) != ["TC-001", "TC-002"]
            ):
                raise ValueError(
                    "Interruption recovery or final regression is incomplete"
                )
        results.append(
            dict(
                **timings(pairs),
                **{
                    field: [
                        median(r[field] for r in arm)
                        for arm in zip(*pairs, strict=True)
                    ]
                    for field in (
                        "serialized_input_bytes",
                        "logical_coding_requests",
                        "final_regression_ms",
                    )
                },
            )
        )
    if len(identities) != 1:
        raise ValueError("Native verification identities differ")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-results", nargs="+", type=Path, required=True)
    parser.add_argument("--native-results", nargs="+", type=Path, required=True)
    args = parser.parse_args()
    print(
        json.dumps(
            {
                "live": live([json.loads(p.read_text()) for p in args.live_results]),
                "native": native(
                    [json.loads(p.read_text()) for p in args.native_results]
                ),
            },
            indent=2,
        )
    )
