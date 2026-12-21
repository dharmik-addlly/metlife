"""Review generated artifacts against their evidence before human approval.

Business completeness and semantics remain model judgments. The application only
requires actionable, cited findings and prevents an unresolved review from passing.
"""

import ast
import hashlib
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
from core.v1.services.agents.runtime.decision_evidence import (
    answered_question_keys,
    question_key,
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
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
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
        self.review = review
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


def _check_repeated_open_questions(request: AIRequest, output: BaseModel) -> None:
    """Require an existing reply to be applied or narrowed to the unresolved detail."""
    answered = answered_question_keys(request.messages)
    if not answered:
        return
    repeated = {}
    for path, value in _candidate_locations(output.model_dump()).items():
        if not path.startswith("/"):
            continue
        field = path.rsplit("/", 1)[-1]
        if field in {
            "blockers",
            "open_questions",
            "open_decisions",
            "unresolved_decisions",
            "unresolved_questions",
            "unresolved_inputs",
        } and isinstance(value, list):
            repeated.update(
                (f"{path}/{index}", item)
                for index, item in enumerate(value)
                if isinstance(item, str) and question_key(item) in answered
            )
        elif isinstance(value, dict) and value.get("classification") == "open_item":
            item = value.get("text")
            if isinstance(item, str) and question_key(item) in answered:
                repeated[f"{path}/text"] = item
    if repeated:
        raise QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence=f"Recorded project reply to {question}",
                        candidate_location=location,
                        status="conflict",
                        explanation="The candidate repeats the original question.",
                    )
                    for location, question in repeated.items()
                ],
                decision_checks=[],
                findings=[
                    ReviewFinding(
                        location=location,
                        evidence=question,
                        issue="A saved reply exists for this repeated question.",
                        correction=(
                            "Apply the supported answer. If a detail is still missing "
                            "or conflicts with evidence, ask for that detail only."
                        ),
                        severity="material",
                        confidence="high",
                    )
                    for location, question in repeated.items()
                ],
            )
        )


def _candidate_pointer(location: str) -> str:
    """Normalize pointer fragments and simple indexed paths to JSON Pointer."""
    if location.startswith("candidate-for-review.json#/"):
        location = location.removeprefix("candidate-for-review.json")
    if location.startswith("#/"):
        return location[1:]
    path = (
        "$." + location
        if "[" in location and re.match(r"^[A-Za-z_]", location)
        else location
    )
    if not re.fullmatch(r"\$(?:\.[A-Za-z_][A-Za-z0-9_]*|\[(?:0|[1-9][0-9]*)\])+", path):
        return location
    parts = re.findall(r"\.([A-Za-z_][A-Za-z0-9_]*)|\[([0-9]+)\]", path)
    return "/" + "/".join(field or index for field, index in parts)


_ITEM_SELECTOR = re.compile(
    r"""\$\.(?P<array>cases|stories|requirements)\[\?\(@\.(?P<field>case_id|requirement_id)"""
    r"""\s*==\s*(?P<quote>['"])(?P<item_id>(?:TC|REQ)-[0-9]+)(?P=quote)\)\]"""
    r"(?P<tail>(?:\.[A-Za-z_][A-Za-z0-9_]*|\[(?:0|[1-9][0-9]*)\])*)"
)


def _quote_location(
    location: str,
    quote: str,
    locations: dict[str, object],
    context_statements: dict[str, str] | None,
) -> str | None:
    """Bind each quote to its claimed field or an unambiguous Context statement."""
    needle = " ".join(quote.split())
    if not needle:
        return None
    if selector := _ITEM_SELECTOR.fullmatch(location):
        array = selector["array"]
        field, prefix = (
            ("case_id", "TC-") if array == "cases" else ("requirement_id", "REQ-")
        )
        if selector["field"] != field or not selector["item_id"].startswith(prefix):
            return None
        items = locations.get(f"/{array}")
        indices = [
            index
            for index, item in enumerate(items if isinstance(items, list) else [])
            if isinstance(item, dict) and item.get(field) == selector["item_id"]
        ]
        if len(indices) != 1:
            return None
        location = _candidate_pointer(f"$.{array}[{indices[0]}]{selector['tail']}")
    if location not in locations and (
        alias := re.fullmatch(r"((?:REQ|TC)-[0-9]+(?:-SC-[0-9]+)?)([./].+)", location)
    ):
        item = locations.get(alias[1])
        if isinstance(item, dict):
            suffix = alias[2]
            pointer = (
                _candidate_pointer(f"${suffix}") if suffix.startswith(".") else suffix
            )
            root = next(
                (
                    path
                    for path, value in locations.items()
                    if path.startswith("/") and value is item
                ),
                None,
            )
            if root is not None and pointer.startswith("/"):
                location = root + pointer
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
COVERAGE_ID = re.compile(r"^\s*(?:\*\*|`)?([\w-]+)(?=[\s:`*]|$)")


def source_need_inventory(
    sources: tuple[AISource, ...], *, include_context_tables: bool = False
) -> dict[str, str]:
    """Find explicit needs, including extracted acceptance tables for Context."""
    inventory = {}
    for source in sources:
        if not isinstance(source.content, str):
            continue
        table_separator = None
        fence = None
        for line in source.content.splitlines():
            stripped = line.strip()
            if stripped.startswith(("```", "~~~")):
                marker = stripped[:3]
                fence = None if fence == marker else marker if fence is None else fence
                table_separator = None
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
            separator = (
                "\t"
                if include_context_tables
                and "\t" in stripped
                and (table_separator == "\t" or "|" not in stripped)
                else "|"
            )
            cells = [
                cell.strip().strip("`") for cell in stripped.strip("|").split(separator)
            ]
            if len(cells) < 2 or separator not in stripped:
                table_separator = None
                continue
            id_heading, need_heading = (
                " ".join(cell.casefold().split()) for cell in cells[:2]
            )
            ordinary_id_header = id_heading in {
                "id",
                "requirement id",
                "capability id",
                "need id",
            }
            acceptance_id_header = include_context_tables and id_heading in {
                "acceptance criterion id",
                "acceptance criteria id",
            }
            if ordinary_id_header or acceptance_id_header:
                is_need_table = any(
                    word in need_heading
                    for word in ("requirement", "capability", "need", "outcome")
                )
                is_acceptance_table = include_context_tables and need_heading in {
                    "acceptance criterion",
                    "acceptance criteria",
                }
                table_separator = (
                    separator if is_need_table or is_acceptance_table else None
                )
            elif table_separator == separator and _NEED_ID.fullmatch(cells[0]):
                inventory.setdefault(cells[0], line)
    return inventory


def _matches_scoped_quote(path: str, quote: str, source: str) -> bool:
    """Bind code evidence to its case while tolerating Python formatting changes."""
    if not quote.strip():
        return False
    if quote.strip() in source:
        return True
    if not path.endswith(".py"):
        return " ".join(quote.split()) in " ".join(source.split())

    def parse_statements(content: str) -> list[ast.stmt]:
        """Parse an indented test body without changing multiline string values."""
        try:
            return ast.parse(content).body
        except IndentationError:
            wrapper = ast.parse("def _citation_scope():\n" + content)
            return wrapper.body[0].body

    try:
        quoted = parse_statements(quote)
        original = ast.Module(body=parse_statements(source), type_ignores=[])
    except SyntaxError, ValueError:
        return False
    if not quoted:
        return False
    expected = [ast.dump(statement) for statement in quoted]
    for node in ast.walk(original):
        for _, value in ast.iter_fields(node):
            if (
                not isinstance(value, list)
                or not value
                or not all(isinstance(statement, ast.stmt) for statement in value)
            ):
                continue
            statements = [ast.dump(statement) for statement in value]
            if any(
                statements[index : index + len(expected)] == expected
                for index in range(len(statements) - len(expected) + 1)
            ):
                return True
    return False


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
    coverage_case_names: dict[str, str] | None = None,
    coverage_references: dict[str, dict[str, tuple[str, str]]] | None = None,
    retry_invalid_response: bool = True,
    storage: ArtifactStorage | None = None,
) -> AIResult:
    """Run one complete evidence comparison and identify repairable item findings."""
    _check_repeated_open_questions(request, output)
    started = perf_counter()
    candidate = output.model_dump_json()
    inventory = (
        source_need_inventory(
            request.sources,
            include_context_tables=isinstance(output, ContextPackageOutput),
        )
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
    if require_candidate_quotes and isinstance(output, TestCaseBaselineOutput):
        case_index = {case.case_id: case.scenario_ids for case in output.cases}
        review_request = replace(
            review_request,
            messages=(
                *review_request.messages,
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "shared/quality_review_messages",
                        "test_case_locations",
                        case_index=json.dumps(case_index),
                    ),
                ),
            ),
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
    review_key = (
        "review-cache/"
        + hashlib.sha256(
            json.dumps(
                {
                    "contract": "artifact-review-v3",
                    "prompt": review_request.system_instruction,
                    "version": review_request.prompt_version,
                    "model": review_request.model,
                    "thinking": review_request.thinking_level,
                    "messages": [(m.role, m.text) for m in review_request.messages],
                    "sources": [
                        (
                            str(s.artifact_id),
                            s.category,
                            s.display_name,
                            s.media_type,
                            hashlib.sha256(
                                s.content
                                if isinstance(s.content, bytes)
                                else s.content.encode()
                            ).hexdigest(),
                        )
                        for s in review_request.sources
                    ],
                    "candidate_schema": output.model_json_schema(),
                    "review_schema": ArtifactQualityReview.model_json_schema(),
                    "quotes": require_candidate_quotes,
                    "inventory": enforce_source_inventory,
                    "required_ids": sorted(required_ids),
                    "subjects": coverage_subjects,
                    "citations": coverage_citations,
                    "references": coverage_references,
                },
                sort_keys=True,
            ).encode()
        ).hexdigest()
        + ".json"
    )
    cached = (
        await read_json(storage, review_key, 5_000_000) if storage is not None else None
    )
    original_messages = review_request.messages
    citation_messages = original_messages
    review_results = []
    diagnostics = {"candidate_type": type(output).__name__, "attempts": []}
    for attempt in range(3):
        try:
            if cached is not None:
                result = AIResult(
                    output=cached,
                    provider="reviewed-cache",
                    model=review_request.model,
                    input_token_count=0,
                    output_token_count=0,
                    latency_ms=0,
                    response_hash=hashlib.sha256(
                        json.dumps(cached, sort_keys=True).encode()
                    ).hexdigest(),
                )
                cached = None
            else:
                result = await provider.generate(review_request)
            review_results.append(result)
            review = ArtifactQualityReview.model_validate(result.output).model_copy(
                deep=True
            )
        except (ProviderUnavailableError, ValidationError) as exc:
            if not retry_invalid_response or (
                isinstance(exc, ProviderUnavailableError)
                and exc.error_code
                not in {"provider_invalid_response", "provider_output_truncated"}
            ):
                raise
            if isinstance(exc, ValidationError):
                detail = "; ".join(
                    f"{'.'.join(map(str, error['loc'])) or 'review'}: {error['type']}"
                    for error in exc.errors(include_input=False, include_url=False)[:12]
                )
            else:
                detail = getattr(exc, "detail", "")
                if exc.error_code == "provider_output_truncated":
                    detail = render_prompt(
                        "shared/quality_review_messages", "complete_truncated_review"
                    )
            schema_issues = (
                [
                    {
                        "code": error["type"],
                        "location": ".".join(map(str, error["loc"]))[:160],
                    }
                    for error in exc.errors(include_input=False, include_url=False)[:12]
                ]
                if isinstance(exc, ValidationError)
                else [{"code": exc.error_code}]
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
        citation_repairs = {}
        by_subject = {}
        for index, check in enumerate(review.coverage):
            check.candidate_location = _candidate_pointer(check.candidate_location)
            if match := COVERAGE_ID.match(check.evidence):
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
                if entry.status == "covered" and entry.candidate_reference is not None:
                    reference = (
                        (coverage_references or {})
                        .get(key, {})
                        .get(entry.candidate_reference)
                    )
                    if (
                        reference is None
                        or reference[0] != path
                        or not _matches_scoped_quote(path, reference[1], source)
                    ):
                        invalid.append(
                            f"{key}: select a source reference supplied "
                            "for this exact case"
                        )
                        issues.append(
                            {"code": "scoped_reference_mismatch", "subject_id": key}
                        )
                        citation_repairs[key] = {
                            "path": path,
                            "case_body": source,
                            "references": (coverage_references or {}).get(key, {}),
                        }
                        continue
                    entry.candidate_location, entry.candidate_quote = reference
                quote = entry.candidate_quote or ""
                quote_matches = entry.status == "covered" and _matches_scoped_quote(
                    path, quote, source
                )
                case_name = (coverage_case_names or {}).get(key)
                if (
                    quote_matches
                    and case_name
                    and entry.candidate_location == f"{path}:{case_name}"
                ):
                    entry.candidate_location = path
                if entry.status == "covered" and (
                    entry.candidate_location != path or not quote_matches
                ):
                    invalid.append(
                        f"{key}: cite executable evidence from its own case in {path}"
                    )
                    issues.append(
                        {
                            "code": "scoped_citation_mismatch",
                            "subject_id": key,
                            "coverage_index": index,
                            "candidate_location": entry.candidate_location[:160],
                            "expected_location": path[:160],
                            "quote_present": bool(quote.strip()),
                            "quote_matches_case": quote_matches,
                        }
                    )
                    citation_repairs[key] = {
                        "path": path,
                        "case_body": source,
                        "references": (coverage_references or {}).get(key, {}),
                    }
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
                    )
                    + (
                        "\n\n"
                        + render_prompt(
                            "shared/quality_review_messages",
                            "scoped_citation_repair",
                            citations=json.dumps(citation_repairs, ensure_ascii=False),
                        )
                        if citation_repairs
                        else ""
                    ),
                ),
            ),
        )
        citation_messages = review_request.messages
    if storage is not None:
        await save_json(storage, review_key, review.model_dump(mode="json"))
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
                        "Use the recorded answer when available. Keep behavior "
                        "conditional while a required decision is open. Revise: "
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
