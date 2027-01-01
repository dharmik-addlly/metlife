"""Time a live, synthetic Build correction and check it in a disposable sandbox."""

import argparse
import asyncio
import json
from contextlib import aclosing
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from config.v1.build_config import BuildConfig
from config.v1.metiq_config import gemini_config
from core.v1.integrations.gemini.dependency import get_ai_provider
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest
from core.v1.services.build.editing import (
    FileEdit,
    ProjectRepair,
    _generate_local_edit,
    apply_repair,
)
from core.v1.services.build.runner import DockerBuildRunner, image_identity
from core.v1.services.build.structured_generation import BuildProvider
from scripts.benchmark_build_requests import fixture
from tests.build_runtime_fixture import build_test_profile


async def main() -> None:
    """Include model cold start, then separately measure both native assertions."""
    settings = BuildConfig(_env_file=None, AIAE_BUILD_AUTO_BUILD_IMAGES=False)
    profile = build_test_profile()
    image = await image_identity(settings, profile.image)
    project, qa, _ = fixture()
    source = project.files[0]
    request = AIRequest(
        system_instruction=(
            "Return one exact replacement in app.py. Change only the public HTTP "
            "status from 500 to 200. Preserve everything else including denial."
        ),
        messages=(AIMessage("user", source.model_dump_json()),),
        sources=(),
        response_schema=FileEdit,
        model=gemini_config.GEMINI_BUILD_MODEL or gemini_config.GEMINI_MODEL,
        thinking_level="medium",
        prompt_version="build-benchmark-anchor",
        timeout_seconds=60,
        max_output_tokens=1024,
    )
    frames = []
    async with aclosing(get_ai_provider()) as providers:
        provider = BuildProvider(
            await anext(providers), [], progress=lambda _: frames.append(perf_counter())
        )
        start = perf_counter()
        result = await _generate_local_edit(provider, request)
        generated = perf_counter()
    candidate = apply_repair(project, ProjectRepair(edits=[result.output]))
    expected = project.model_copy(deep=True)
    expected.files[0].content = source.content.replace("500 OK", "200 OK")
    if candidate != expected:
        raise ValueError("The response changed more than the synthetic status.")
    with TemporaryDirectory() as root:
        verifying = perf_counter()
        check = await DockerBuildRunner(settings, image, profile).check(
            candidate, qa, Path(root), 0
        )
        finished = perf_counter()
    if not check.passed:
        raise ValueError("Native checks rejected the synthetic correction.")
    print(
        json.dumps(
            {
                "model": result.model,
                "requests": len(provider.calls),
                "first_visible_ms": round((frames[0] - start) * 1000)
                if frames
                else None,
                "generation_ms": round((generated - start) * 1000),
                "native_checks_ms": round((finished - verifying) * 1000),
                "total_ms": round((finished - start) * 1000),
                "passed": check.passed,
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live",
        action="store_true",
        required=True,
        help="Send one synthetic edit to the configured model route.",
    )
    parser.parse_args()
    asyncio.run(main())
