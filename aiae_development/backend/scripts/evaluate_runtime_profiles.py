"""Exercise real native toolchains; these fixtures do not measure AI build accuracy."""

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config.v1.build_config import BuildConfig
from core.v1.services.build import BuildBundle, BuildReader
from core.v1.services.build.runner import DockerBuildRunner, image_identity
from tests.mixed_build_fixture import mixed_profile, mixed_project, mixed_verification
from tests.native_build_fixture import (
    native_profile,
    native_project,
    native_verification,
)


async def main() -> None:
    """Save real setup, dependency, build and native test results for each stack."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    reports = []
    for kind in ("python", "node", "mixed"):
        folder = args.output.resolve() / kind
        folder.mkdir(parents=True, exist_ok=False)
        profile = mixed_profile() if kind == "mixed" else native_profile(kind)
        project = mixed_project() if kind == "mixed" else native_project(kind)
        verification = (
            mixed_verification() if kind == "mixed" else native_verification(kind)
        )
        settings = BuildConfig(AIAE_BUILD_TIMEOUT_SECONDS=120)
        image = await image_identity(settings, profile.image)
        result = await DockerBuildRunner(settings, image, profile).check(
            project, verification, folder, 0
        )
        bundle = BuildBundle(
            prompt_version="hand-authored-toolchain-smoke-v1",
            inputs=[],
            status="checks_passed" if result.passed else "checks_failed",
            project=project,
            verification=verification,
            checks=[result],
            reviews=[],
            model_calls=0,
            latency_ms=result.latency_ms,
            workspace_key=kind,
            runtime=profile,
        )
        (folder / "build.json").write_text(bundle.model_dump_json(indent=2))
        (folder / "source.zip").write_bytes(BuildReader.source_zip(bundle))
        (folder / "qa.zip").write_bytes(BuildReader.qa_zip(bundle))
        report = dict(
            profile=profile.id,
            passed=result.passed,
            tests=result.tests_run,
            failures=result.failures,
            errors=result.errors,
            latency_seconds=round(result.latency_ms / 1000, 2),
            image_id=image,
            evidence_type="hand-authored toolchain smoke; no AI/UAT accuracy claim",
        )
        reports.append(report)
        print(json.dumps(report), flush=True)
    (args.output / "report.json").write_text(json.dumps(reports, indent=2) + "\n")
    if not all(report["passed"] for report in reports):
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
