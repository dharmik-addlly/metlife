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
    ContextPackageOutput,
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


def _text_values(value: object) -> list[str]:
    """Read field text without inventing evidence from serialized metadata."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [text for item in value.values() for text in _text_values(item)]
    if isinstance(value, list):
        return [text for item in value for text in _text_values(item)]
    return []


_NEED_ID = re.compile(r"\b[A-Z][A-Z0-9_]*-[0-9]+\b")


def source_need_inventory(sources: tuple[AISource, ...]) -> dict[str, str]:
    """Retain explicit Markdown need IDs; never infer business scope from code."""
    inventory = {}
    for source in sources:
        if not isinstance(source.content, str):
            continue
        in_table = False
        fence = None
        for line in source.content.splitlines():
            stripped = line.strip()
            if stripped.startswith(("```", "~~~")):
                marker = stripped[:3]
                fence = None if fence == marker else marker if fence is None else fence
                in_table = False
                continue
            if fence:
                continue
            if source.category.endswith("context_package") and stripped.startswith(
                "- **Supported:**"
            ):
                match = _NEED_ID.match(
                    stripped.removeprefix("- **Supported:**").lstrip()
                )
                if match:
                    inventory.setdefault(match.group(), line)
            cells = [cell.strip().strip("`") for cell in stripped.strip("|").split("|")]
            if len(cells) < 2 or "|" not in stripped:
                in_table = False
                continue
            if cells[0].casefold() in {
                "id",
                "requirement id",
                "capability id",
                "need id",
            }:
                in_table = any(
                    word in cells[1].casefold()
                    for word in ("requirement", "capability", "need", "outcome")
                )
            elif in_table and _NEED_ID.fullmatch(cells[0]):
                inventory.setdefault(cells[0], line)
    return inventory


async def review_artifact(
    provider: AIProvider,
    request: AIRequest,
    output: BaseModel,
    *,
    focus: str | None = None,
    require_candidate_quotes: bool = False,
    required_coverage_ids: set[str] | None = None,
    enforce_source_inventory: bool = True,
    candidate_quote_values: list[str] | None = None,
    coverage_subjects: dict[str, tuple[str, str]] | None = None,
) -> AIResult:
    """Run one complete evidence comparison and identify repairable item findings."""
    started = perf_counter()
    candidate = output.model_dump_json()
    inventory = (
        source_need_inventory(request.sources)
        if require_candidate_quotes and enforce_source_inventory
        else {}
    )
    prompt = load_agent_prompt(AgentPromptName.ARTIFACT_QUALITY_REVIEW)
    if focus:
        prompt += "\n\nAdditional mandatory coverage review:\n" + focus
    review_request = replace(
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
        prompt_version="artifact-quality-review-v13" + ("-focused" if focus else ""),
    )
    required_ids = (
        set(inventory) | (required_coverage_ids or set()) | set(coverage_subjects or {})
    )
    if coverage_subjects:
        review_request = replace(
            review_request,
            messages=(
                *review_request.messages,
                AIMessage(
                    role="user",
                    text="For each subject, independently judge whether its citations "
                    "support its status, responsibility or connection. Return exactly "
                    "one coverage entry with the subject ID followed by a space in "
                    "evidence. Use the subject ID as candidate_location and focus the "
                    "explanation on the citations and claim. Leave candidate_quote "
                    "null for these subjects. Coverage subjects: "
                    + json.dumps(coverage_subjects, ensure_ascii=False),
                ),
            ),
        )
    if required_ids:
        review_request = replace(
            review_request,
            messages=(
                *review_request.messages,
                AIMessage(
                    role="user",
                    text="Provide a distinct coverage.evidence entry for every "
                    "ID below, prefixed by its ID. Check all required prerequisites "
                    "and outcomes for each item; do not replace them with category "
                    "summaries. Required coverage IDs: "
                    + json.dumps(sorted(required_ids)),
                ),
            ),
        )
    review_results = []
    for attempt in range(3):
        result = await provider.generate(review_request)
        review_results.append(result)
        review = ArtifactQualityReview.model_validate(result.output)
        if not require_candidate_quotes and not required_ids:
            break
        candidate_text = (
            candidate_quote_values
            if candidate_quote_values is not None
            else [candidate, *_text_values(output.model_dump())]
        )
        bound_checks = set()
        invalid = []
        if coverage_subjects:
            by_subject = {}
            for index, check in enumerate(review.coverage):
                key = (
                    check.evidence.split(maxsplit=1)[0].rstrip(":").strip("*`")
                    if check.evidence
                    else ""
                )
                if key in coverage_subjects:
                    by_subject.setdefault(key, []).append(index)
            for key, (location, claim) in coverage_subjects.items():
                entries = by_subject.get(key, [])
                if len(entries) != 1:
                    invalid.append(key)
                    continue
                index = entries[0]
                bound_checks.add(index)
                entry = review.coverage[index]
                entry.candidate_location = location
                entry.candidate_quote = claim if entry.status == "covered" else None
        invalid.extend(
            check.evidence
            for index, check in enumerate(review.coverage)
            if require_candidate_quotes
            and index not in bound_checks
            and check.status == "covered"
            and (
                not check.candidate_quote
                or not any(
                    " ".join(check.candidate_quote.split()) in " ".join(text.split())
                    for text in candidate_text
                )
            )
        )
        evidence_text = "\n".join(check.evidence for check in review.coverage)
        reviewed_ids = {
            identifier
            for identifier in required_ids
            if re.search(
                r"(?<![\w-])" + re.escape(identifier) + r"(?![\w-])", evidence_text
            )
        }
        missing_review_ids = sorted(required_ids - reviewed_ids)
        if not invalid and not missing_review_ids:
            break
        if attempt == 2:
            raise ProviderUnavailableError("provider_invalid_response")
        review_request = replace(
            review_request,
            messages=(
                *review_request.messages,
                AIMessage(role="assistant", text=review.model_dump_json()),
                AIMessage(
                    role="user",
                    text="Correct the REVIEW, not the candidate. "
                    + (
                        "Every covered item outside the listed coverage subjects "
                        "needs candidate_quote copied verbatim "
                        "from candidate field text. "
                        if require_candidate_quotes
                        else ""
                    )
                    + "Do not invent a supporting quote or use the source requirement "
                    "as candidate text. Mark missing operations as missing; a generic "
                    "screen/category does not implement its operations. Invalid "
                    "covered evidence items: "
                    + json.dumps(invalid)
                    + ". Explicit source need IDs omitted from coverage.evidence: "
                    + json.dumps(missing_review_ids)
                    + ". Prefix each applicable evidence field with the original "
                    "need ID before its quoted clause; IDs in explanations or "
                    "candidate quotations do not supply that evidence link.",
                ),
            ),
        )
    candidate_ids = (
        {
            match.group()
            for section in output.sections
            for statement in section.statements
            if (match := _NEED_ID.match(statement.text))
        }
        if isinstance(output, ContextPackageOutput)
        else set(_NEED_ID.findall(candidate))
    )
    for identifier in sorted(inventory.keys() - candidate_ids):
        review.findings.append(
            ReviewFinding(
                item_key=identifier,
                location=type(output).__name__,
                issue=f"Source need {identifier} is absent from candidate traceability",
                evidence=inventory[identifier],
                correction="Prefix an owning Context statement with its source need "
                "ID (or retain it in a planned story outcome) "
                "and preserve its required operations, conditions and exceptions.",
                severity="material",
                confidence="high",
            )
        )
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
    return replace(
        result,
        output=review,
        input_token_count=sum(item.input_token_count or 0 for item in review_results),
        output_token_count=sum(item.output_token_count or 0 for item in review_results),
        cached_input_token_count=sum(
            item.cached_input_token_count or 0 for item in review_results
        ),
        latency_ms=round((perf_counter() - started) * 1000),
    )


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
