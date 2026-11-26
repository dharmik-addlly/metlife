"""Run repeatable live-model prompt regressions with saved evidence and latency.

Run from the backend: uv run python -m scripts.evaluate_prompt_quality --output PATH.
This does not modify approvals, generated applications or customer repositories.
"""

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
from time import perf_counter
from uuid import NAMESPACE_URL, uuid5

from config.v1.metiq_config import gemini_config
from core.v1.integrations.gemini.provider import GeminiAIProvider
from core.v1.services.agents.prompts import load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from scripts.prompt_evaluation_cases import PromptCase, cases


async def evaluate(
    output: Path, repetitions: int, names: list[str] | None = None
) -> dict:
    """Save each outcome as it completes; provider failures are failed observations."""
    output.mkdir(parents=True, exist_ok=False)
    provider = GeminiAIProvider(gemini_config)
    semaphore = asyncio.Semaphore(2)
    rows = []
    started = perf_counter()

    async def trial(case: PromptCase, repeat: int) -> None:
        """Use production prompt/schema and independent fixture assertions once."""
        instruction = load_agent_prompt(case.prompt)
        name = f"{case.name}-{repeat:02d}"
        request = AIRequest(
            system_instruction=instruction,
            messages=(
                AIMessage(
                    role="user",
                    text="Assess this synthetic evaluation input "
                    "using the actual response contract. Do not award a score.",
                ),
            ),
            sources=(
                AISource(
                    uuid5(NAMESPACE_URL, case.evidence),
                    "evaluation-evidence.md",
                    "evaluation_evidence",
                    "text/markdown",
                    case.evidence,
                ),
            ),
            response_schema=case.schema,
            model=gemini_config.GEMINI_MODEL,
            prompt_version="prompt-regression-v1",
            max_output_tokens=6000,
            thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        )
        row = dict(
            case=case.name,
            repeat=repeat,
            model=request.model,
            prompt_sha256=hashlib.sha256(instruction.encode()).hexdigest(),
            evidence_sha256=hashlib.sha256(case.evidence.encode()).hexdigest(),
            passed=False,
            error=None,
        )
        result = None
        async with semaphore:
            trial_started = perf_counter()
            try:
                async with asyncio.timeout(120):
                    result = await provider.generate(request)
                case.check(result.output)
                row["passed"] = True
            except Exception as error:
                row["error"] = (
                    f"{type(error).__name__}: {getattr(error, 'detail', str(error))}"[
                        :1500
                    ]
                )
            row["wall_latency_ms"] = round((perf_counter() - trial_started) * 1000)
        if result:
            row.update(
                model_latency_ms=result.latency_ms,
                input_tokens=result.input_token_count,
                output_tokens=result.output_token_count,
            )
        (output / f"{name}.json").write_text(
            json.dumps(
                {
                    **row,
                    "evidence": case.evidence,
                    "response": result.output.model_dump(mode="json")
                    if result
                    else None,
                },
                indent=2,
            )
        )
        rows.append(row)
        (output / "report.json").write_text(json.dumps(report(), indent=2))
        print(name, "PASS" if row["passed"] else "FAIL", flush=True)

    def report() -> dict:
        """Summarize observed named regressions without claiming general accuracy."""
        latency = sorted(row["wall_latency_ms"] for row in rows)
        return dict(
            scope="Targeted synthetic regression assertions; not a general "
            "accuracy benchmark. "
            "Full semantic fidelity still requires independent human review.",
            repetitions=repetitions,
            observations=len(rows),
            passed=sum(row["passed"] for row in rows),
            elapsed_seconds=round(perf_counter() - started, 2),
            median_latency_ms=latency[len(latency) // 2] if latency else None,
            rows=sorted(rows, key=lambda row: (row["case"], row["repeat"])),
        )

    try:
        await asyncio.gather(
            *(
                trial(case, repeat)
                for case in cases()
                if not names or case.name in names
                for repeat in range(1, repetitions + 1)
            )
        )
        return report()
    finally:
        await provider.aclose()


def main() -> None:
    """Expose bounded repeated evaluations with an explicit output directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--repetitions", type=int, choices=range(1, 11), default=3)
    parser.add_argument(
        "--case", action="append", choices=[case.name for case in cases()]
    )
    args = parser.parse_args()
    result = asyncio.run(evaluate(args.output, args.repetitions, args.case))
    print(
        json.dumps(
            {key: value for key, value in result.items() if key != "rows"}, indent=2
        )
    )
    raise SystemExit(0 if result["passed"] == result["observations"] else 1)


if __name__ == "__main__":
    main()
