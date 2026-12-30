"""Reconcile successful complete versions against stored execution observations.

Local, aggregate-only and read-only. Never emit project IDs, prompts or source data.
"""

import argparse
import asyncio
import json
from datetime import datetime
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from config.v1.database_config import db_config

ROOTS = (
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
    "build_candidate",
    "final_test_report",
)
SQL = """
with selected as (
 select system_version_id, min(completed_at) filter(where
    run_type='final_test_report' and status='succeeded') cutoff
 from executions where started_at between cast(:asof as timestamptz)-interval '30
    days' and :asof
 group by 1
), root as (
 select e.*,s.cutoff from executions e join selected s using(system_version_id)
 where e.run_type=any(:roots) and e.started_at <= s.cutoff
 and e.started_at>=cast(:asof as timestamptz)-interval '30 days'
), cohort as (
 select system_version_id,cutoff,min(started_at) as first_start,
 count(*) filter(where status='failed') as failed,
 range_agg(tstzrange(started_at,least(completed_at,cutoff),'[)')) as work
 from root where completed_at is not null
 group by 1,2 having count(distinct run_type) filter(where status='succeeded')=14
), measured as (
 select
    e.system_version_id,e.input_token_count,e.output_token_count,cast(e.result_summary
    as jsonb) as r
 from executions e join cohort c using (system_version_id)
 where e.run_type='workflow_observation' and e.started_at between c.first_start and
    c.cutoff
 and cast(e.result_summary as jsonb)->>'kind'='model_request'
 and coalesce(cast(e.result_summary as jsonb)->>'stage','') not like '%chat%'
), unique_rows as (
 select distinct on (system_version_id,r->>'id') * from measured
 order by system_version_id,r->>'id',r->>'completed_at' desc nulls last
), versions as (
 select system_version_id,
 count(*) attempts,
 count(*) filter(where r->>'recovery'='true') recovery,
 count(*) filter(where r->>'background'='true') background, count(r->>'background')
    background_reports,
 count(*) filter(where r->>'generation_http_attempts' is null) unknown_sends,
 sum((r->>'generation_http_attempts')::int) measured_sends,
 count(*) filter(where r->>'input_tokens' is null or r->>'output_tokens' is null)
    unknown_usage,
 count(*) filter(where r->>'cached_input_tokens' is null) unknown_cache,
 count(*) filter(where input_token_count is distinct from (r->>'input_tokens')::int
    or output_token_count is distinct from (r->>'output_tokens')::int) mismatches,
 sum((r->>'cached_input_tokens')::int) cached,
 sum((r->>'input_tokens')::int-(r->>'cached_input_tokens')::int) known_uncached,
 sum((r->>'input_tokens')::int) incoming,
 sum((r->>'output_tokens')::int) outgoing,
 sum((r->>'input_tokens')::int) filter(where r->>'cached_input_tokens' is null)
    unknown_split
 from unique_rows group by 1
)
select count(*) versions,(select count(*) from measured) rows_before_dedup,
sum(attempts) model_attempts,sum(recovery) recovery_attempts, sum(background)
    background_attempts, sum(background_reports) background_reports,
sum(measured_sends) measured_sends,sum(unknown_sends) missing_send_counts,
sum(unknown_usage) missing_usage,sum(unknown_cache) missing_cache,
sum(cached) cached_input,sum(known_uncached) confirmed_uncached,sum(unknown_split)
    input_cache_unknown,
sum(incoming) input_tokens,sum(outgoing) output_tokens,sum(mismatches)
    column_mismatches,
sum(failed) failed_roots,
percentile_cont(0.5) within group(order by incoming+outgoing) median_reported_tokens,
percentile_cont(0.5) within group(order by (select sum(extract(epoch from
    upper(span)-lower(span))) from unnest(work) span)) median_active_root_seconds
from versions join cohort using(system_version_id)
"""


async def reconcile(asof: datetime) -> dict:
    """Count stored model IDs once and use the interval union for processing time."""
    if (
        db_config.POSTGRES_HOST not in ("localhost", "127.0.0.1", "::1")
        or not asof.tzinfo
    ):
        raise ValueError("Use a local database and timezone-aware cutoff.")
    args = db_config.asyncpg_connect_args
    args = {
        **args,
        "server_settings": {
            **args.get("server_settings", {}),
            "default_transaction_read_only": "on",
        },
    }
    engine = create_async_engine(db_config.get_database_url(), connect_args=args)
    try:
        async with engine.connect() as connection:
            result = await connection.execute(
                text(SQL), dict(asof=asof, roots=list(ROOTS))
            )
            return dict(
                asof=asof.isoformat(), root_types=ROOTS, **result.mappings().one()
            )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asof", type=datetime.fromisoformat, required=True)
    parser.add_argument("--output", type=Path, required=True)
    opts = parser.parse_args()
    report = asyncio.run(reconcile(opts.asof))
    opts.output.write_text(json.dumps(report, indent=2, default=int) + "\n")
