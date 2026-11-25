"""Review generated artifacts against their evidence before human approval.

Business completeness and semantics remain model judgments. The application only
requires actionable, cited findings and prevents an unresolved review from passing.
"""

import json
import re
from dataclasses import replace
from time import perf_counter
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts.loader import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
)
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    ReviewFinding,
    ScopedRepairReview,
)
from core.v1.services.agents.runtime.schemas import (
    RequirementsBaselineOutput,
    TestCaseBaselineOutput,
)
from utils.v1.errors import ProviderUnavailableError


class QualityReviewError(ProviderUnavailableError):
    """Carry concrete review findings into the existing bounded repair loop."""

    def __init__(self, review: ArtifactQualityReview) -> None:
        """Expose structured review details to the bounded repair loop."""
        super().__init__("provider_invalid_response")
        self.detail = review.model_dump_json()
        self.item_reviews: dict[str, ScopedRepairReview] = {}


async def review_artifact(
    provider: AIProvider,
    request: AIRequest,
    output: BaseModel,
    *,
    focus: str | None = None,
) -> AIResult:
    """Run one complete evidence comparison and identify repairable item findings."""
    started = perf_counter()
    candidate = output.model_dump_json()
    prompt = load_agent_prompt(AgentPromptName.ARTIFACT_QUALITY_REVIEW)
    if focus:
        prompt += "\n\nAdditional mandatory coverage review:\n" + focus
    result = await provider.generate(
        replace(
            request,
            system_instruction=prompt,
            thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
            model=gemini_config.GEMINI_REVIEW_MODEL or request.model,
            messages=(
                *(message for message in request.messages if message.role == "user"),
                AIMessage(
                    role="user",
                    text=(
                        "Review this candidate against the evidence and "
                        "this generation contract:\n" + request.system_instruction
                    ),
                ),
            ),
            sources=(
                *(
                    source
                    for source in request.sources
                    if not source.category.startswith("prior_")
                ),
                AISource(
                    artifact_id=uuid5(NAMESPACE_URL, type(output).__name__),
                    display_name="candidate-contract.json",
                    category="candidate_contract",
                    media_type="application/json",
                    content=json.dumps(
                        {
                            "candidate_type": type(output).__name__,
                            "schema": type(output).model_json_schema(),
                        }
                    ),
                ),
                AISource(
                    artifact_id=uuid5(NAMESPACE_URL, candidate),
                    display_name="candidate-for-review.json",
                    category="candidate_for_review",
                    media_type="application/json",
                    content=candidate,
                ),
            ),
            response_schema=ArtifactQualityReview,
            prompt_version="artifact-quality-review-v11"
            + ("-focused" if focus else ""),
        )
    )
    review = ArtifactQualityReview.model_validate(result.output)
    for check in review.coverage:
        if check.status != "covered":
            review.findings.append(
                ReviewFinding(
                    item_key=_item_key(check.candidate_location, output),
                    location=check.candidate_location,
                    issue=check.explanation,
                    evidence=check.evidence,
                    correction=(
                        f"Resolve the {check.status} coverage item "
                        "without inventing policy."
                    ),
                    severity="material",
                    confidence="high",
                )
            )
    for check in review.decision_checks:
        if check.status != "consistent":
            review.findings.append(
                ReviewFinding(
                    item_key=_item_key(check.candidate_location, output),
                    location=check.candidate_location,
                    issue=check.explanation,
                    evidence=check.pending_decision,
                    correction=(
                        "Make this behavior conditional on the unresolved decision: "
                        + check.candidate_assertion
                    ),
                    severity="material",
                    confidence="high",
                )
            )
    blocking_findings = [
        finding
        for finding in review.findings
        if finding.severity in {"blocker", "material"}
        and finding.confidence in {"high", "medium"}
    ]
    if blocking_findings:
        blocking_review = review.model_copy(update={"findings": blocking_findings})
        error = QualityReviewError(blocking_review)
        error.item_reviews = _group_item_findings(blocking_review, output)
        raise error
    return replace(result, latency_ms=round((perf_counter() - started) * 1000))


_ITEM_KEY = re.compile(r"\b(?:REQ|TC)-[0-9]{3,}\b")


def _item_key(location: str, output: BaseModel) -> str | None:
    """Resolve a repair key only when it identifies one known requirement."""
    match = _ITEM_KEY.search(location)
    if match is None:
        return None
    value = match.group(0)
    if isinstance(output, RequirementsBaselineOutput):
        valid = {item.requirement_id for item in output.requirements}
        return value if value in valid else None
    if isinstance(output, TestCaseBaselineOutput):
        valid = {key for case in output.cases for key in case.requirement_ids}
        if value in valid:
            return value
        case = next((case for case in output.cases if case.case_id == value), None)
        if case is not None and len(case.requirement_ids) == 1:
            return case.requirement_ids[0]
    return None


def _group_item_findings(
    review: ArtifactQualityReview,
    output: BaseModel,
) -> dict[str, ScopedRepairReview]:
    """Group findings for local repair when every defect has one valid item key."""
    if not isinstance(output, (RequirementsBaselineOutput, TestCaseBaselineOutput)):
        return {}
    grouped: dict[str, list[ReviewFinding]] = {}
    for finding in review.findings:
        key = finding.item_key or _item_key(finding.location, output)
        key = _item_key(key or "", output)
        if key is None:
            return {}
        grouped.setdefault(key, []).append(finding)
    return {
        key: ScopedRepairReview(
            coverage=[
                check
                for check in review.coverage
                if _item_key(check.candidate_location, output) == key
            ],
            decision_checks=[
                check
                for check in review.decision_checks
                if _item_key(check.candidate_location, output) == key
            ],
            findings=findings,
        )
        for key, findings in grouped.items()
    }
