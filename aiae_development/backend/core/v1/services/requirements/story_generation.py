"""Plan capability coverage, then expand stories and tests independently.

Each model task has one clear outcome. The application checks stable identities and
combines results; business scope and policy remain evidence-grounded model decisions.
"""

import asyncio
import hashlib
import json
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import replace
from time import perf_counter

from pydantic import BaseModel, Field

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import (
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.schemas import (
    RequirementOutput,
    RequirementsBaselineOutput,
    StructuredOutput,
    TestCaseBaselineOutput,
)
from core.v1.services.requirements.baseline_contract import (
    context_has_no_open_items,
    require_no_new_owner_decisions,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from utils.v1.errors import ProviderUnavailableError


class PlannedStory(StructuredOutput):
    """One independently deliverable capability and its unresolved decisions."""

    requirement_id: str = Field(pattern=r"^REQ-[0-9]{3,}$")
    title: str
    outcome: str
    source_references: list[str] = Field(min_length=1)
    unresolved_decisions: list[str]


class StoryPlan(StructuredOutput):
    """Inventory every capability before writing detailed acceptance scenarios."""

    stories: list[PlannedStory] = Field(min_length=1)
    assumptions: list[str]
    open_questions: list[str]


_PLAN_PROMPT = render_prompt("requirements/story_generation_messages", "plan_prompt")


def _combine(results: list[AIResult], output: BaseModel, started: float) -> AIResult:
    """Combine parallel request measurements around one assembled typed output."""
    payload = output.model_dump_json()
    return replace(
        results[-1],
        output=output,
        input_token_count=sum(r.input_token_count or 0 for r in results),
        output_token_count=sum(r.output_token_count or 0 for r in results),
        cached_input_token_count=sum(r.cached_input_token_count or 0 for r in results),
        latency_ms=round((perf_counter() - started) * 1000),
        response_hash=hashlib.sha256(payload.encode()).hexdigest(),
    )


async def _all[T](coroutines: Iterable[Awaitable[T]]) -> list[T]:
    """Await related calls together and cancel siblings after the first failure."""
    tasks = [asyncio.create_task(coroutine) for coroutine in coroutines]
    try:
        return await asyncio.gather(*tasks)
    except BaseException:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise


async def generate_chunk(
    provider: AIProvider,
    request: AIRequest,
    *,
    validate: Callable[[BaseModel], None] | None = None,
) -> AIResult:
    """Retry malformed or incomplete output without repeating other chunks."""
    started = perf_counter()
    results = []
    for attempt in range(3):
        try:
            result = await provider.generate(request)
            results.append(result)
            if validate is not None:
                validate(result.output)
            if len(results) > 1:
                return _combine(results, result.output, started)
            return result
        except ProviderUnavailableError as error:
            if attempt == 2 or error.error_code not in {
                "provider_invalid_response",
                "provider_output_truncated",
            }:
                raise
            request = replace(
                request,
                messages=(
                    *request.messages,
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "requirements/story_generation_messages",
                            "return_the_complete_assigned_chunk_concisely_include",
                            str_error=getattr(error, "detail", str(error)),
                        ),
                    ),
                ),
            )
    raise AssertionError("unreachable")


async def generate_stories(
    provider: AIProvider,
    request: AIRequest,
    progress: ProgressReporter | None = None,
    *,
    storage: ArtifactStorage | None = None,
) -> AIResult:
    """Plan all capabilities and expand their stories concurrently."""
    started = perf_counter()
    request = replace(
        request, messages=tuple(m for m in request.messages if m.role == "user")
    )
    closed_context = context_has_no_open_items(request.sources)

    def validate_plan(output: BaseModel) -> None:
        plan = StoryPlan.model_validate(output)
        require_no_new_owner_decisions(
            has_open_questions=bool(plan.open_questions)
            or any(story.unresolved_decisions for story in plan.stories)
        )

    def validate_story(output: BaseModel) -> None:
        require_no_new_owner_decisions(
            stories=(RequirementOutput.model_validate(output),)
        )

    plan_request = replace(
        request,
        system_instruction=(
            render_prompt(
                "requirements/story_generation_messages",
                "for_this_planning_step",
                request_system_instruction=request.system_instruction,
                plan_prompt=_PLAN_PROMPT,
            )
        ),
        response_schema=StoryPlan,
        prompt_version="story-plan-v4",
        thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
    )
    planning_results = []
    current = plan_request
    for attempt in range(3):
        plan_result = await generate_chunk(
            provider, current, validate=validate_plan if closed_context else None
        )
        planning_results.append(plan_result)
        plan = StoryPlan.model_validate(plan_result.output)
        ids = [story.requirement_id for story in plan.stories]
        if len(ids) != len(set(ids)):
            raise ProviderUnavailableError("provider_invalid_response")
        report_progress(
            progress,
            stage="requirements",
            step="reviewing_scope",
            message="Checking capability completeness before drafting stories",
        )
        try:
            review = await review_artifact(
                provider,
                current,
                plan,
                require_candidate_quotes=True,
                retry_invalid_response=True,
                storage=storage,
                focus=(
                    render_prompt(
                        "requirements/story_generation_messages",
                        "review_capability_inventory_before_story_expansion_compare",
                    )
                ),
            )
        except QualityReviewError as error:
            if attempt == 2:
                raise
            report_progress(
                progress,
                stage="requirements",
                step="refining",
                message="Refining scope and open decisions before drafting stories",
            )
            current = replace(
                current,
                messages=(
                    *current.messages,
                    AIMessage(role="assistant", text=plan.model_dump_json()),
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "requirements/story_generation_messages",
                            "repair_the_capability_inventory_before_expansion_preserve",
                            error_detail=error.detail,
                        ),
                    ),
                ),
            )
        else:
            planning_results.append(review)
            break
    semaphore = asyncio.Semaphore(gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY)

    completed = 0

    async def expand(story: PlannedStory) -> AIResult:
        """Expand one planned capability without changing its assigned identity."""
        nonlocal completed
        async with semaphore:
            result = await generate_chunk(
                provider,
                replace(
                    request,
                    system_instruction=(
                        render_prompt(
                            "requirements/story_generation_messages",
                            "this_call_expands_one_preassigned_story_apply",
                            request_system_instruction=request.system_instruction,
                        )
                    ),
                    messages=(
                        *request.messages,
                        AIMessage(
                            role="user",
                            text=(
                                render_prompt(
                                    "requirements/story_generation_messages",
                                    "expand_only_this_planned_story_into_complete",
                                    story_model_dump_json=story.model_dump_json(),
                                    plan_stories=json.dumps(
                                        {
                                            item.requirement_id: item.title
                                            for item in plan.stories
                                        }
                                    ),
                                )
                            ),
                        ),
                    ),
                    response_schema=RequirementOutput,
                ),
                validate=validate_story if closed_context else None,
            )
            output = RequirementOutput.model_validate(result.output)
            if output.requirement_id != story.requirement_id:
                raise ProviderUnavailableError("provider_invalid_response")
            completed += 1
            report_progress(
                progress,
                stage="requirements",
                step="drafting_stories",
                message=f"Drafted {completed} of {len(plan.stories)} user stories",
            )
            return result

    results = await _all(expand(story) for story in plan.stories)
    output = RequirementsBaselineOutput(
        requirements=[r.output for r in results],
        assumptions=plan.assumptions,
        open_questions=plan.open_questions,
    )
    return _combine([*planning_results, *results], output, started)


async def generate_cases(
    provider: AIProvider,
    request: AIRequest,
    requirement_ids: set[str],
    scenario_ids: set[str],
    progress: ProgressReporter | None = None,
) -> AIResult:
    """Cover every approved story instead of asking for a representative case sample."""
    started = perf_counter()
    request = replace(
        request, messages=tuple(m for m in request.messages if m.role == "user")
    )
    semaphore = asyncio.Semaphore(gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY)

    scenarios_by_requirement: dict[str, set[str]] = {}
    for scenario_id in scenario_ids:
        requirement_id, _, _ = scenario_id.partition("-SC-")
        scenarios_by_requirement.setdefault(requirement_id, set()).add(scenario_id)

    completed = 0

    async def expand(requirement_id: str) -> AIResult:
        """Generate complete test coverage for one approved requirement."""
        nonlocal completed
        expected = scenarios_by_requirement.get(requirement_id, set())

        def validate(output: BaseModel) -> None:
            """Validate each generated test case before saving the baseline."""
            baseline = TestCaseBaselineOutput.model_validate(output)
            actual = {
                scenario for case in baseline.cases for scenario in case.scenario_ids
            }
            wrong_requirement = any(
                set(case.requirement_ids) != {requirement_id} for case in baseline.cases
            )
            if wrong_requirement or actual != expected:
                error = ProviderUnavailableError("provider_invalid_response")
                error.detail = (
                    f"Use only {requirement_id}. "
                    f"Missing approved scenarios: {sorted(expected - actual)}. "
                    f"Unexpected scenarios: {sorted(actual - expected)}."
                )
                raise error

        async with semaphore:
            result = await generate_chunk(
                provider,
                replace(
                    request,
                    messages=(
                        *request.messages,
                        AIMessage(
                            role="user",
                            text=(
                                render_prompt(
                                    "test_cases/story_case_messages",
                                    "draft_assigned_cases",
                                    requirement_id=requirement_id,
                                    scenario_ids=", ".join(sorted(expected)),
                                )
                            ),
                        ),
                    ),
                ),
                validate=validate,
            )
            completed += 1
            report_progress(
                progress,
                stage="test_cases",
                step="drafting_cases",
                message=(
                    f"Prepared test cases for {completed} "
                    f"of {len(requirement_ids)} stories"
                ),
            )
            return result

    results = await _all(expand(req) for req in sorted(requirement_ids))
    cases = [case for result in results for case in result.output.cases]
    output = TestCaseBaselineOutput(
        cases=[
            case.model_copy(update={"case_id": f"TC-{index:03d}"})
            for index, case in enumerate(cases, 1)
        ]
    )
    return _combine(results, output, started)


async def repair_baseline(
    provider: AIProvider,
    request: AIRequest,
    prior: AIResult,
    findings: dict[str, BaseModel],
) -> AIResult:
    """Repair only stories flagged by their scoped review, preserving other output."""
    started = perf_counter()
    baseline = prior.output
    stories = isinstance(baseline, RequirementsBaselineOutput)
    items = (
        {item.requirement_id: item for item in baseline.requirements}
        if stories
        else {
            key: TestCaseBaselineOutput(
                cases=[case for case in baseline.cases if case.requirement_ids == [key]]
            )
            for key in {case.requirement_ids[0] for case in baseline.cases}
        }
    )
    semaphore = asyncio.Semaphore(gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY)

    async def repair(key: str, review: BaseModel) -> tuple[str, AIResult]:
        """Repair one failed story or test group and preserve its stable key."""

        def validate(output: BaseModel) -> None:
            """Keep every repaired output under its original requirement."""
            if stories:
                expected_scope = (
                    RequirementOutput.model_validate(output).requirement_id == key
                )
            else:
                cases = TestCaseBaselineOutput.model_validate(output).cases
                expected_scope = all(case.requirement_ids == [key] for case in cases)
            if not expected_scope:
                error = ProviderUnavailableError("provider_invalid_response")
                error.detail = (
                    f"Use only {key} as the owning requirement for this repair."
                )
                raise error

        async with semaphore:
            result = await generate_chunk(
                provider,
                replace(
                    request,
                    system_instruction=render_prompt(
                        "requirements/story_generation_messages",
                        "instruction",
                        request_system_instruction=request.system_instruction,
                        optional_detail=render_prompt(
                            "requirements/story_generation_messages",
                            "optional_detail_when",
                        ),
                    )
                    if stories
                    else request.system_instruction,
                    messages=(
                        *(
                            message
                            for message in request.messages
                            if message.role == "user"
                        ),
                        AIMessage(
                            role="user",
                            text=(
                                render_prompt(
                                    "requirements/story_generation_messages",
                                    "repair_only",
                                    key=f"{key}",
                                    key_model_dump_json=items[key].model_dump_json(),
                                    review_model_dump_json=review.model_dump_json(),
                                )
                            ),
                        ),
                    ),
                    response_schema=RequirementOutput
                    if stories
                    else TestCaseBaselineOutput,
                ),
                validate=validate,
            )
            return key, result

    repaired = await _all(repair(key, review) for key, review in findings.items())
    items.update({key: result.output for key, result in repaired})
    if stories:
        output = baseline.model_copy(
            update={
                "requirements": [
                    items[item.requirement_id] for item in baseline.requirements
                ]
            }
        )
    else:
        previous = {case.case_id: case for case in baseline.cases}
        next_id = max(int(key.removeprefix("TC-")) for key in previous) + 1
        cases = []
        kept_ids = set()
        for key in sorted(items):
            for case in items[key].cases:
                original = previous.get(case.case_id)
                if (
                    original is not None
                    and original.requirement_ids == case.requirement_ids
                    and set(original.scenario_ids) == set(case.scenario_ids)
                    and case.case_id not in kept_ids
                ):
                    kept_ids.add(case.case_id)
                else:
                    case = case.model_copy(update={"case_id": f"TC-{next_id:03d}"})
                    next_id += 1
                cases.append(case)
        output = TestCaseBaselineOutput(cases=cases)
    result = _combine([prior, *(result for _, result in repaired)], output, started)
    return replace(result, latency_ms=result.latency_ms + prior.latency_ms)
