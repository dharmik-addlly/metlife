"""Run a fresh local Japan lead-management POC evaluation with production engines.

This is an offline evaluation: it creates no governed approvals or external sends.
"""

import argparse
import asyncio
import shutil
from pathlib import Path

from scripts.evaluate_authentication import run

BRIEF = (
    Path(__file__).resolve().parents[1]
    / "docs/evaluations/japan-lead-management-20261129"
)
NOTICE = (
    "Local Japan lead-management POC parity evaluation. The supplied evaluation "
    "brief defines test-only rules, not production or human approval. Implement all "
    "supported S1-S7 journeys and G1-G5 review gates. Use synthetic records only. "
    "No live Adobe, CRM, email or AI service is available in the isolated runtime; "
    "never claim external delivery or model output. Preserve the stated POC behavior "
    "and disclose unavailable integrations without inventing production policy."
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument(
        "--brief",
        type=Path,
        default=BRIEF,
        help="Brief directory with requirements.md and uat-oracle.md for a fresh run.",
    )
    parser.add_argument(
        "--from-stage",
        choices=(
            "context",
            "requirements",
            "data",
            "architecture",
            "test_cases",
            "prototype",
            "synthetic_data",
            "planning",
            "build",
            "final_tests",
        ),
    )
    parser.add_argument(
        "--through-stage",
        choices=(
            "context",
            "requirements",
            "data",
            "architecture",
            "test_cases",
            "prototype",
            "synthetic_data",
            "planning",
            "build",
            "final_tests",
        ),
    )
    parser.add_argument("--capture-model-responses", action="store_true")
    parser.add_argument("--runtime-profiles", type=Path)
    parser.add_argument(
        "--data-kind",
        choices=(
            "data_source_catalog",
            "data_mapping_feasibility",
            "data_flow_design",
            "entity_relationship_design",
        ),
        help="When resuming Data Design, regenerate only this artifact.",
    )
    args = parser.parse_args()
    if args.data_kind and args.from_stage != "data":
        parser.error("--data-kind requires --from-stage data")
    output = args.output.resolve()
    if args.from_stage:
        if not (output / "generation-report.json").is_file():
            parser.error("--from-stage requires saved evaluation evidence")
    else:
        if output.exists() and any(output.iterdir()):
            parser.error("fresh evaluation output must be empty")
        output.mkdir(parents=True, exist_ok=True)
        for name in ("requirements.md", "uat-oracle.md"):
            source = args.brief.resolve() / name
            if not source.is_file():
                parser.error(f"brief is missing {name}")
        shutil.copyfile(args.brief / "requirements.md", output / "requirements.md")
        shutil.copyfile(args.brief / "uat-oracle.md", output / "uat-oracle.md")
    asyncio.run(
        run(
            output,
            args.from_stage,
            through_stage=args.through_stage,
            capture_responses=args.capture_model_responses,
            notice=NOTICE
            if args.brief.resolve() == BRIEF.resolve()
            else (
                "Local Japan reference-parity evaluation. The supplied brief is the "
                "scope authority for this evaluation, including configured "
                "integration paths and offline substitutes it explicitly requests. "
                "Preserve its complete capabilities. Synthetic data and simulated "
                "effects only; no production approval, live delivery or "
                "conversion claims."
            ),
            identity="japan-lead-management-poc-20261129",
            preview_notice="Local Japan lead-management POC — simulated effects",
            data_kind=args.data_kind,
            runtime_profiles=args.runtime_profiles,
        )
    )


if __name__ == "__main__":
    main()
