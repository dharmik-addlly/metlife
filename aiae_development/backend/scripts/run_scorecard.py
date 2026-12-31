"""Print latency, token, retry, and model scorecard metrics from PostgreSQL.

Usage:
    uv run python -m scripts.run_scorecard [system_id]
"""

from __future__ import annotations

import asyncio
import sys
from collections import defaultdict
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from config.v1.database_config import db_config


async def _print_scorecard(system_id: str | None) -> None:
    """Query recent runs and per-stage execution metrics for one or latest system."""
    engine = create_async_engine(db_config.get_database_url())
    try:
        async with engine.connect() as conn:
            if system_id is None:
                row = (
                    await conn.execute(
                        text(
                            "SELECT system_id FROM agent_runs "
                            "ORDER BY created_at DESC LIMIT 1"
                        )
                    )
                ).first()
                if row is None:
                    print("No agent runs found.")
                    return
                system_id = str(row[0])
            UUID(system_id)
            print(f"System: {system_id}")
            print("\n=== Recent Agent Runs ===")
            runs = (
                (
                    await conn.execute(
                        text(
                            "SELECT id, action, current_stage, status, "
                            "attempt_count, error_code, "
                            "EXTRACT(EPOCH FROM (completed_at - started_at)) AS sec "
                            "FROM agent_runs WHERE system_id = :sid "
                            "ORDER BY created_at DESC LIMIT 20"
                        ),
                        {"sid": system_id},
                    )
                )
                .mappings()
                .all()
            )
            for run in runs:
                sec = f"{run['sec']:.1f}s" if run["sec"] is not None else "running"
                err = run["error_code"] or "-"
                print(
                    f"  {run['action']:20s} stage={str(run['current_stage']):18s} "
                    f"status={run['status']:10s} time={sec:>8s} "
                    f"attempts={run['attempt_count']} err={err}"
                )

            rows = (
                (
                    await conn.execute(
                        text(
                            "SELECT agent_key, step_key, status, model_name, "
                            "input_token_count, output_token_count, "
                            "latency_ms, retry_count "
                            "FROM executions WHERE system_id = :sid"
                        ),
                        {"sid": system_id},
                    )
                )
                .mappings()
                .all()
            )
            if not rows:
                print("\nNo executions recorded.")
                return
            grouped: dict[str, dict[str, int | set[str]]] = defaultdict(
                lambda: {
                    "calls": 0,
                    "retries": 0,
                    "failures": 0,
                    "in_tok": 0,
                    "out_tok": 0,
                    "latency_ms": 0,
                    "models": set(),
                }
            )
            for row in rows:
                key = str(row["agent_key"] or row["step_key"] or "unknown")
                bucket = grouped[key]
                bucket["calls"] = int(bucket["calls"]) + 1
                bucket["retries"] = int(bucket["retries"]) + int(
                    row["retry_count"] or 0
                )
                if row["status"] not in {"completed", "succeeded"}:
                    bucket["failures"] = int(bucket["failures"]) + 1
                bucket["in_tok"] = int(bucket["in_tok"]) + int(
                    row["input_token_count"] or 0
                )
                bucket["out_tok"] = int(bucket["out_tok"]) + int(
                    row["output_token_count"] or 0
                )
                bucket["latency_ms"] = int(bucket["latency_ms"]) + int(
                    row["latency_ms"] or 0
                )
                if row["model_name"]:
                    models = bucket["models"]
                    assert isinstance(models, set)
                    models.add(str(row["model_name"]))

            print("\n=== Execution Scorecard by Agent ===")
            header = (
                f"{'agent_key':28s} {'calls':>5s} {'fail':>5s} {'retry':>5s} "
                f"{'time_s':>8s} {'in_tok':>10s} {'out_tok':>9s}  models"
            )
            print(header)
            print("-" * len(header))
            for key, bucket in sorted(
                grouped.items(),
                key=lambda item: int(item[1]["latency_ms"]),
                reverse=True,
            ):
                models = bucket["models"]
                assert isinstance(models, set)
                print(
                    f"{key:28s} {bucket['calls']:5d} {bucket['failures']:5d} "
                    f"{bucket['retries']:5d} {int(bucket['latency_ms']) / 1000:8.1f} "
                    f"{bucket['in_tok']:10d} {bucket['out_tok']:9d}  "
                    f"{','.join(sorted(models))}"
                )
    finally:
        await engine.dispose()


def main() -> None:
    """Run the scorecard CLI for an optional system UUID."""
    target = sys.argv[1] if len(sys.argv) > 1 else None
    asyncio.run(_print_scorecard(target))


if __name__ == "__main__":
    main()
