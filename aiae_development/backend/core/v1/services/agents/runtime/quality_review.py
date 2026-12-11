"""Review generated artifacts against their evidence before human approval.

Business completeness and semantics remain model judgments. The application only
requires actionable, cited findings and prevents an unresolved review from passing.
"""

import json
import logging
import re
from dataclasses import replace
from time import perf_counter
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel, ValidationError

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.prompts.loader import artifact_review_prompt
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

logger = logging.getLogger(__name__)


class InvalidReviewResponseError(ProviderUnavailableError):
    """The reviewer returned no usable verdict, so there is no finding to repair."""

    recoverable_response = True

    def __init__(self, *, diagnostics: dict | None = None) -> None:
        """Keep structural validation diagnostics separate from provider content."""
        self.diagnostics = diagnostics or {}
        super().__init__(
            "provider_invalid_response",
            message="The automated reviewer could not verify this version.",
        )


class QualityReviewError(ProviderUnavailableError):
    """Carry concrete review findings into the existing bounded repair loop."""

    def __init__(self, review: ArtifactQualityReview) -> None:
        """Expose structured review details to the bounded repair loop."""
        keys = sorted(
            {
                finding.item_key
                for finding in review.findings
                if finding.item_key
                and re.fullmatch(r"(?:REQ|TC)-[0-9]{3,6}", finding.item_key)
            }
        )
        scope = f" for {', '.join(keys[:5])}" if keys else ""
        super().__init__(
            "provider_invalid_response",
            message=f"The generated content did not pass the evidence checks{scope}.",
        )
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


def _candidate_locations(value: object) -> dict[str, object]:
    """Index exact JSON pointers and stable item IDs for covered evidence."""
    locations = {}
    aliases = {}

    def index(item: object, path: str) -> None:
        """Record the structural path for a field that supports review findings."""
        locations[path] = item
        if isinstance(item, dict):
            for key in ("case_id", "scenario_id", "requirement_id", "heading", "path"):
                label = item.get(key)
                if isinstance(label, str):
                    aliases.setdefault(label, []).append(item)
            for key, child in item.items():
                escaped = key.replace("~", "~0").replace("/", "~1")
                index(child, f"{path}/{escaped}")
        elif isinstance(item, list):
            for position, child in enumerate(item):
                index(child, f"{path}/{position}")

    index(value, "")
    locations.update(
        {key: values[0] for key, values in aliases.items() if len(values) == 1}
    )
    if isinstance(value, dict):
        locations.update(value)
    return locations


def _candidate_pointer(location: str) -> str:
    """Normalize simple, unambiguous JSONPath fields and indexes to JSON Pointer."""
    if not re.fullmatch(
        r"\$(?:\.[A-Za-z_][A-Za-z0-9_]*|\[(?:0|[1-9][0-9]*)\])+", location
    ):
        return location
    parts = re.findall(r"\.([A-Za-z_][A-Za-z0-9_]*)|\[([0-9]+)\]", location)
    return "/" + "/".join(field or index for field, index in parts)


def _quote_location(
    location: str,
    quote: str,
    locations: dict[str, object],
    context_statements: dict[str, str] | None,
) -> str | None:
    """Bind Context quotes to actual statements even if the label is informal."""
    needle = " ".join(quote.split())
    if not needle:
        return None
    claimed = locations.get(location)
    quoted_at_claim = any(
        needle in " ".join(text.split()) for text in _text_values(claimed)
    )
    if context_statements is None:
        return location if quoted_at_claim else None
    if claimed is not None and not quoted_at_claim:
        return None
    if location in context_statements:
        return location if needle in context_statements[location] else None
    matches = [
        path for path, statement in context_statements.items() if needle in statement
    ]
    return matches[0] if len(matches) == 1 else None


_NEED_ID = re.compile(r"\b[A-Z][A-Z0-9_]*-[0-9]+\b")
_COVERAGE_ID = re.compile(r"^\s*(?:\*\*|`)?([\w-]+)(?=[\s:`*]|$)")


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
    review_instruction: str | None = None,
    include_generation_contract: bool = True,
    require_candidate_quotes: bool = False,
    required_coverage_ids: set[str] | None = None,
    enforce_source_inventory: bool = True,
    coverage_subjects: dict[str, tuple[str, str]] | None = None,
    coverage_citations: dict[str, tuple[str, str]] | None = None,
    retry_invalid_response: bool = True,
) -> AIResult:
    """Run one complete evidence comparison and identify repairable item findings."""
    started = perf_counter()
    candidate = output.model_dump_json()
    inventory = (
        source_need_inventory(request.sources)
        if require_candidate_quotes and enforce_source_inventory
        else {}
    )
    prompt = review_instruction or artifact_review_prompt(type(output).__name__)
    if require_candidate_quotes:
        prompt += "\n\n" + (
            render_prompt(
                "shared/quality_review_messages", "context_candidate_locations"
            )
            if isinstance(output, ContextPackageOutput)
            else render_prompt("shared/quality_review_messages", "candidate_locations")
        )
    if focus:
        prompt += render_prompt("shared/quality_review_messages", "prompt", focus=focus)
    generation_contract = request.system_instruction
    if include_generation_contract:
        shared = load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT) + "\n\n"
        if prompt.startswith(shared):
            generation_contract = generation_contract.removeprefix(shared)
    review_message = (
        render_prompt(
            "shared/quality_review_messages",
            "review_this_candidate_against_the_evidence_and",
            request_system_instruction=generation_contract,
        )
        if include_generation_contract
        else render_prompt(
            "shared/quality_review_messages", "review_candidate_against_evidence"
        )
    )
    review_request = replace(
        request,
        system_instruction=prompt,
        thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        model=gemini_config.GEMINI_REVIEW_MODEL or request.model,
        messages=(
            *(message for message in request.messages if message.role == "user"),
            AIMessage(role="user", text=review_message),
        ),
        sources=(
            *(
                source
                for source in request.sources
                if not source.category.startswith("prior_")
            ),
            *(
                (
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
                )
                if review_instruction is None
                else ()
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
        prompt_version=request.prompt_version
        if review_instruction is not None
        else (
            "artifact-quality-review-v16"
            + ("-focused" if focus else "")
            + ("-independent" if not include_generation_contract else "")
        ),
    )
    required_ids = (set(inventory) | (required_coverage_ids or set())) - set(
        coverage_subjects or ()
    )
    if coverage_subjects:
        review_request = replace(
            review_request,
            messages=(
                *review_request.messages,
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "shared/quality_review_messages",
                        "for_each_subject_independently_judge_whether_its",
                        ensure_ascii_false=json.dumps(
                            coverage_subjects, ensure_ascii=False
                        ),
                    ),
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
                    text=render_prompt(
                        "shared/quality_review_messages",
                        "provide_a_distinct_coverage_evidence_entry_for",
                        sorted_required_ids=json.dumps(sorted(required_ids)),
                    ),
                ),
            ),
        )
    locations = (
        _candidate_locations(output.model_dump()) if require_candidate_quotes else {}
    )
    context_statements = (
        {
            f"/sections/{i}/statements/{j}/text": " ".join(statement.text.split())
            for i, section in enumerate(output.sections)
            for j, statement in enumerate(section.statements)
        }
        if isinstance(output, ContextPackageOutput)
        else None
    )
    original_messages = review_request.messages
    citation_messages = original_messages
    review_results = []
    diagnostics = {"candidate_type": type(output).__name__, "attempts": []}
    for attempt in range(3):
        try:
            result = await provider.generate(review_request)
            review_results.append(result)
            review = ArtifactQualityReview.model_validate(result.output)
        except (ProviderUnavailableError, ValidationError) as exc:
            if not retry_invalid_response or (
                isinstance(exc, ProviderUnavailableError)
                and exc.error_code != "provider_invalid_response"
            ):
                raise
            if isinstance(exc, ValidationError):
                detail = "; ".join(
                    f"{'.'.join(map(str, error['loc'])) or 'review'}: {error['type']}"
                    for error in exc.errors(include_input=False, include_url=False)[:12]
                )
            else:
                detail = getattr(exc, "detail", "")
            schema_issues = (
                [
                    {
                        "code": error["type"],
                        "location": ".".join(map(str, error["loc"]))[:160],
                    }
                    for error in exc.errors(include_input=False, include_url=False)[:12]
                ]
                if isinstance(exc, ValidationError)
                else [{"code": "provider_invalid_response"}]
            )
            diagnostic = {"attempt": attempt + 1, "issues": schema_issues}
            diagnostics["attempts"].append(diagnostic)
            logger.warning(
                "Artifact review validation failed: candidate_type=%s diagnostic=%s",
                type(output).__name__,
                json.dumps(diagnostic),
            )
            if attempt == 2:
                raise InvalidReviewResponseError(diagnostics=diagnostics) from exc
            if detail:
                review_request = replace(
                    review_request,
                    messages=(
                        *citation_messages,
                        AIMessage(
                            role="user",
                            text=render_prompt(
                                "shared/quality_review_messages",
                                "repair_review_schema",
                                issues=detail[:1500],
                            ),
                        ),
                    ),
                )
            continue
        if not (
            require_candidate_quotes
            or required_ids
            or coverage_subjects
            or coverage_citations
        ):
            break
        bound_checks = set()
        invalid = []
        issues = []
        by_subject = {}
        for index, check in enumerate(review.coverage):
            check.candidate_location = _candidate_pointer(check.candidate_location)
            if match := _COVERAGE_ID.match(check.evidence):
                by_subject.setdefault(match[1], []).append(index)
        if coverage_subjects or coverage_citations:
            for key, (location, claim) in (coverage_subjects or {}).items():
                entries = by_subject.get(key, [])
                if len(entries) != 1:
                    invalid.append(key)
                    issues.append(
                        {
                            "code": "coverage_entry_count",
                            "subject_id": key[:160],
                            "count": len(entries),
                        }
                    )
                    continue
                index = entries[0]
                bound_checks.add(index)
                entry = review.coverage[index]
                entry.candidate_location = location
                entry.candidate_quote = claim if entry.status == "covered" else None
            for key, (path, source) in (coverage_citations or {}).items():
                entries = by_subject.get(key, [])
                if len(entries) != 1:
                    invalid.append(key)
                    issues.append(
                        {
                            "code": "coverage_entry_count",
                            "subject_id": key[:160],
                            "count": len(entries),
                        }
                    )
                    continue
                index = entries[0]
                bound_checks.add(index)
                entry = review.coverage[index]
                quote = " ".join((entry.candidate_quote or "").split())
                if entry.status == "covered" and (
                    entry.candidate_location != path
                    or not quote
                    or quote not in " ".join(source.split())
                ):
                    invalid.append(
                        f"{key}: cite executable evidence from its own case in {path}"
                    )
                    issues.append(
                        {
                            "code": "scoped_citation_mismatch",
                            "coverage_index": index,
                            "candidate_location": entry.candidate_location[:160],
                            "expected_location": path[:160],
                        }
                    )
        for index, check in enumerate(review.coverage):
            if (
                not require_candidate_quotes
                or index in bound_checks
                or check.status != "covered"
            ):
                continue
            location = _quote_location(
                check.candidate_location,
                check.candidate_quote or "",
                locations,
                context_statements,
            )
            if location is None:
                invalid.append(
                    f"{check.evidence}: cite an exact quote from its candidate location"
                )
                quote = " ".join((check.candidate_quote or "").split())
                issues.append(
                    {
                        "code": "candidate_quote_mismatch",
                        "coverage_index": index,
                        "candidate_location": check.candidate_location[:160],
                        "location_exists": check.candidate_location in locations,
                        "quote_length": len(quote),
                        "matching_locations": [
                            path[:160]
                            for path, value in locations.items()
                            if quote
                            and isinstance(value, str)
                            and quote in " ".join(value.split())
                        ][:5],
                    }
                )
            else:
                check.candidate_location = location
        missing_review_ids = sorted(required_ids - by_subject.keys())
        if not invalid and not missing_review_ids:
            break
        diagnostic = {
            "attempt": attempt + 1,
            "issues": issues[:40],
            "missing_required_ids": missing_review_ids[:40],
            "coverage_count": len(review.coverage),
        }
        diagnostics["attempts"].append(diagnostic)
        logger.warning(
            "Artifact review validation failed: candidate_type=%s diagnostic=%s",
            type(output).__name__,
            json.dumps(diagnostic),
        )
        if attempt == 2:
            raise InvalidReviewResponseError(diagnostics=diagnostics)
        review_request = replace(
            review_request,
            messages=(
                *original_messages,
                AIMessage(role="assistant", text=review.model_dump_json()),
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "shared/quality_review_messages",
                        "correct_the_review_not_the_candidate",
                        optional_detail=(
                            render_prompt(
                                "shared/quality_review_messages", "optional_detail_when"
                            )
                            if require_candidate_quotes
                            else ""
                        ),
                        dumps_invalid=json.dumps(invalid),
                        dumps_missing_review_ids=json.dumps(missing_review_ids),
                    ),
                ),
            ),
        )
        citation_messages = review_request.messages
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
