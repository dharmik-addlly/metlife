"""Classify business journeys for handover.

Technical acceptance evidence remains complete and business results remain unexecuted.
"""

import hashlib
import re
from contextlib import aclosing, suppress
from dataclasses import replace
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError, model_validator

from config.v1.build_config import BuildConfig
from config.v1.metiq_config import gemini_config
from core.v1.integrations.gemini.dependency import get_ai_provider
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.agents.runtime.quality_review import review_artifact
from core.v1.services.agents.runtime.schemas import BusinessUATView
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.model_generation import generate_checked
from core.v1.services.build.schemas import BuildModel
from core.v1.services.requirements.case_baseline import case_sections
from utils.v1.errors import ConflictError, ProviderUnavailableError


class BusinessUATPreparationRequired(ConflictError):
    """A legacy baseline needs an explicit preparation action before export."""

    def __init__(self) -> None:
        """Explain how to prepare a missing business acceptance sheet."""
        super().__init__(
            "Prepare the business UAT sheet before opening this handover package."
        )


class _MissingApprovedBusinessProof(ValueError):
    """Attach approved case IDs to an incomplete UAT projection retry."""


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
    details = {}
    for key, section in case_sections(baseline).items():
        heading, _, body = section.partition("\n")
        title = heading.split(key, 1)[1].lstrip(" ·:\t")
        details[key] = (title, body)
    return details


def _baseline_scope(details: dict[str, tuple[str, str]]) -> list[UATCaseScope]:
    """Collect approved scenarios that the business acceptance sheet may cover."""
    classified = []
    for test_id, (_, body) in details.items():
        audience = re.search(r"(?m)^- \*\*Audience:\*\* (business|technical)\s*$", body)
        workflow = re.search(r"(?m)^- \*\*Business workflow:\*\* ([^\n]+)", body)
        view = re.search(r"(?m)^- \*\*Business UAT:\*\* ([^\n]+)", body)
        if audience:
            data = {}
            if view and audience[1] == "business":
                # Incomplete legacy projections still need preparation.
                with suppress(ValidationError):
                    data = BusinessUATView.model_validate_json(view[1]).model_dump()
            classified.append(
                UATCaseScope(
                    test_id=test_id,
                    audience=audience[1],
                    workflow=workflow[1].strip() if workflow else None,
                    reason="Classification recorded in the approved test baseline.",
                    business_scenario=data.get("scenario"),
                    business_steps=data.get("steps"),
                    business_expected_result=data.get("expected_result"),
                )
            )
    return classified


def _scope_cache(baseline: str, cache_root: Path | None = None) -> Path:
    """Key reusable scope by its prompt and the approved test baseline."""
    prompt = load_agent_prompt(AgentPromptName.BUSINESS_UAT_SCOPE)
    key = hashlib.sha256(
        ("reviewed-business-uat-v3\n" + prompt + "\n" + baseline).encode()
    ).hexdigest()
    return (cache_root or BuildConfig().AIAE_BUILD_ROOT / "uat-scope") / (key + ".json")


def read_business_uat_scope(
    baseline: str, cache_root: Path | None = None
) -> UATScope | None:
    """Read approved business steps or a reviewed snapshot without using AI."""
    details = baseline_details(baseline)
    classified = _baseline_scope(details)
    if len(classified) == len(details) and all(
        case.audience == "technical" or (case.business_steps and case.business_scenario)
        for case in classified
    ):
        return UATScope(cases=classified)
    cache = _scope_cache(baseline, cache_root)
    if cache.is_file():
        scope = UATScope.model_validate_json(cache.read_text())
        scope.validate_ids(set(details))
        return scope
    return None


async def business_uat_scope(
    baseline: str,
    *,
    provider: AIProvider | None = None,
    cache_root: Path | None = None,
) -> UATScope:
    """Prepare and cache a reviewed projection for legacy test baselines."""
    if (scope := read_business_uat_scope(baseline, cache_root)) is not None:
        return scope
    cache = _scope_cache(baseline, cache_root)
    if provider is None:
        async with aclosing(get_ai_provider()) as stream:
            return await business_uat_scope(
                baseline, provider=await anext(stream), cache_root=cache.parent
            )
    details = baseline_details(baseline)
    classified = _baseline_scope(details)
    request = AIRequest(
        system_instruction=load_agent_prompt(AgentPromptName.BUSINESS_UAT_SCOPE),
        messages=(AIMessage(role="user", text=baseline),),
        sources=(),
        response_schema=UATScope,
        model=gemini_config.GEMINI_MODEL,
        prompt_version="business-uat-v3",
        max_output_tokens=12_000,
        thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
    )

    async def validate(value: UATScope) -> None:
        """Validate the complete audience projection against the approved baseline."""
        value.validate_ids(set(details))
        actual = {case.test_id: case for case in value.cases}
        if any(
            (actual[case.test_id].audience, actual[case.test_id].workflow)
            != (case.audience, case.workflow)
            for case in classified
        ):
            raise ValueError(
                "Preserve classifications already approved in the baseline."
            )
        missing = {
            case.test_id
            for case in value.cases
            if case.audience == "business"
            and (case.business_steps is None or not case.business_scenario)
        }
        approved_missing = sorted(
            case.test_id
            for case in classified
            if case.audience == "business" and case.test_id in missing
        )
        if approved_missing:
            raise _MissingApprovedBusinessProof(
                f"Could not prepare a user-observable business UAT view for "
                f"{', '.join(approved_missing)}. Check that the approved cases "
                "specify product actions and visible outcomes. Do not invent "
                "results or change the approved audience."
            )
        if missing:
            raise ValueError(
                "Supply business scenario titles, product steps and visible results "
                f"for {', '.join(sorted(missing))}."
            )

        await review_artifact(
            provider,
            replace(
                request,
                max_output_tokens=gemini_config.GEMINI_BUILD_MAX_OUTPUT_TOKENS,
            ),
            value,
            include_generation_contract=False,
            focus=(
                render_prompt(
                    "application_testing/business_uat_messages",
                    "audit_every_business_scenario_business_steps_and",
                )
            ),
        )

    try:
        scope = await generate_checked(provider, request, validate)
    except ProviderUnavailableError as error:
        if isinstance(error.__cause__, _MissingApprovedBusinessProof):
            raise ConflictError(str(error.__cause__)) from error
        raise
    save_snapshot(cache, scope)
    return scope
