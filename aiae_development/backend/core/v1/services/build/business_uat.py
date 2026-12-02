"""Classify business journeys for handover.

Technical acceptance evidence remains complete and business results remain unexecuted.
"""

import hashlib
import re
from contextlib import aclosing
from dataclasses import replace
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from config.v1.build_config import BuildConfig
from config.v1.metiq_config import gemini_config
from core.v1.integrations.gemini.dependency import get_ai_provider
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.agents.runtime.quality_review import review_artifact
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.model_generation import generate_checked
from core.v1.services.build.schemas import BuildModel


class UATCaseScope(BuildModel):
    """Record eligibility and its evidence without changing case content."""

    test_id: str = Field(pattern=r"^TC-\d{3,}$")
    audience: Literal["business", "technical"]
    workflow: str | None
    reason: str = Field(min_length=1)
    business_scenario: str | None = None
    business_steps: list[str] | None = None
    business_expected_result: str | None = None

    @model_validator(mode="after")
    def workflow_matches_audience(self) -> UATCaseScope:
        """Require a business workflow only for a business case."""
        if self.audience == "business" and not (self.workflow or "").strip():
            raise ValueError("Business cases require a workflow name.")
        if self.audience == "technical" and self.workflow is not None:
            raise ValueError("Technical cases cannot appear in a business workflow.")
        if self.business_scenario is not None and (
            self.audience != "business" or not self.business_scenario.strip()
        ):
            raise ValueError("Only business cases can have a business scenario title.")
        if (self.business_steps is None) != (self.business_expected_result is None):
            raise ValueError(
                "Business steps and expected result must be supplied together."
            )
        if self.business_steps is not None and (
            self.audience != "business"
            or not self.business_steps
            or not all(step.strip() for step in self.business_steps)
            or not (self.business_expected_result or "").strip()
        ):
            raise ValueError("Only business cases can have a nonempty business view.")
        return self


class UATScope(BuildModel):
    """Classify the entire baseline so no case silently disappears."""

    cases: list[UATCaseScope]

    def validate_ids(self, expected: set[str]) -> None:
        """Reject dropped, invented and duplicated case IDs."""
        ids = [case.test_id for case in self.cases]
        if len(ids) != len(set(ids)) or set(ids) != expected:
            raise ValueError("Classify every original case exactly once; preserve IDs.")


def baseline_details(baseline: str) -> dict[str, tuple[str, str]]:
    """Read original rendered case text without rewriting approved scenarios."""
    blocks = re.split(r"(?m)^## (TC-\d{3,}) · ([^\n]+)\n", baseline)
    ids = blocks[1::3]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate case IDs in the approved baseline.")
    return {blocks[i]: (blocks[i + 1], blocks[i + 2]) for i in range(1, len(blocks), 3)}


async def business_uat_scope(
    baseline: str,
    *,
    provider: AIProvider | None = None,
    cache_root: Path | None = None,
) -> UATScope:
    """Preserve approved audiences and review a business-readable projection."""
    details = baseline_details(baseline)
    classified = []
    for test_id, (_, body) in details.items():
        audience = re.search(r"(?m)^- \*\*Audience:\*\* (business|technical)\s*$", body)
        workflow = re.search(r"(?m)^- \*\*Business workflow:\*\* ([^\n]+)", body)
        if audience:
            classified.append(
                UATCaseScope(
                    test_id=test_id,
                    audience=audience[1],
                    workflow=workflow[1].strip() if workflow else None,
                    reason="Classification recorded in the approved test baseline.",
                )
            )
    if len(classified) == len(details) and all(
        case.audience == "technical" for case in classified
    ):
        return UATScope(cases=classified)
    prompt = load_agent_prompt(AgentPromptName.BUSINESS_UAT_SCOPE)
    key = hashlib.sha256(
        ("reviewed-business-uat-v3\n" + prompt + "\n" + baseline).encode()
    ).hexdigest()
    cache = (cache_root or BuildConfig().AIAE_BUILD_ROOT / "uat-scope") / (
        key + ".json"
    )
    if cache.is_file():
        scope = UATScope.model_validate_json(cache.read_text())
        scope.validate_ids(set(details))
        return scope
    if provider is None:
        async with aclosing(get_ai_provider()) as stream:
            return await business_uat_scope(
                baseline, provider=await anext(stream), cache_root=cache.parent
            )
    request = AIRequest(
        system_instruction=prompt,
        messages=(AIMessage(role="user", text=baseline),),
        sources=(),
        response_schema=UATScope,
        model=gemini_config.GEMINI_MODEL,
        prompt_version="business-uat-v2",
        max_output_tokens=12_000,
        thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
    )

    async def validate(value: UATScope) -> None:
        """Validate the complete audience projection against the approved baseline."""
        value.validate_ids(set(details))
        if any(
            case.audience == "business"
            and (case.business_steps is None or not case.business_scenario)
            for case in value.cases
        ):
            raise ValueError(
                "Supply business-readable scenario titles, user-executable steps "
                "and expected results, including for cases with approved audiences."
            )
        actual = {case.test_id: case for case in value.cases}
        if any(
            (actual[case.test_id].audience, actual[case.test_id].workflow)
            != (case.audience, case.workflow)
            for case in classified
        ):
            raise ValueError(
                "Preserve classifications already approved in the baseline."
            )

        await review_artifact(
            provider,
            replace(
                request,
                max_output_tokens=gemini_config.GEMINI_BUILD_MAX_OUTPUT_TOKENS,
            ),
            value,
            focus=(
                "Audit every business_scenario, business_steps and "
                "business_expected_result. Audience labels alone do not remove "
                "technical clauses from a mixed case. "
                "A business tester must use ordinary product actions only. "
                "Requiring React inspection, direct API work, mocked responses "
                "or asking the business tester to simulate a server failure "
                "violates this scope. For supported failure journeys require "
                "an already prepared test condition and visible user actions. "
                "Preserve original IDs and full technical evidence."
            ),
        )

    scope = await generate_checked(provider, request, validate)
    save_snapshot(cache, scope)
    return scope
