"""Bind correction review to an explicit, source-backed obligation catalog.

The model identifies applicable obligations and judges their implementation. The host
preserves every catalog identity and validates exact source citations before acceptance.
"""

import hashlib
import json
import re
from collections import Counter
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import replace
from pathlib import Path
from typing import Literal

from pydantic import ConfigDict, Field, create_model

from config.v1.build_config import BuildConfig
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.schemas import BuildModel, BuildProject
from core.v1.services.build.structured_generation import generate_checked
from model.api.v1.code_change import CodeReviewAssessment, CodeReviewFinding
from utils.v1.errors import ProviderUnavailableError

_CASE_SPAN = r"\bTC-(\d{3,})\b(?:\s*(?:[-–—]|through)\s*(?:TC-)?(\d{3,})\b)?"
_NAMED_CASE = re.compile(_CASE_SPAN)
_CASE_LIST = _CASE_SPAN + r"(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+)" + _CASE_SPAN + r")*"
_FIXTURE_VERB = r"(?:update|fix|correct|repair|revise|modify)\s+(?:the\s+)?"
_FIXTURE_TARGETS = re.compile(
    r"^\s*(?:(?:\d+[.)]|[-*•])\s+)?"
    + _FIXTURE_VERB
    + r"(?:(?:(?:independent|native|frozen|acceptance|test)\s+)*fixtures?"
    + r"|(?:independent|native|frozen)(?:\s+acceptance)?\s+tests?)\s+"
    + r"(?:for\s+)?(?P<targets>"
    + _CASE_LIST
    + r")",
    re.IGNORECASE | re.MULTILINE,
)
_COUNT_WORDS = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
]
_COUNTED_FIXTURES = re.compile(
    _FIXTURE_VERB
    + r"(\d+|"
    + "|".join(_COUNT_WORDS)
    + r")\s+(?:(?:malformed|independent|native|frozen|test)\s+)*fixtures\b",
    re.IGNORECASE,
)


def _named_native_cases(text: str, allowed: set[str]) -> set[str]:
    """Resolve literal case IDs and compact ranges only within the frozen inventory."""
    found = set()
    for first, last in _NAMED_CASE.findall(text):
        if last:
            found.update(
                case
                for case in allowed
                if re.fullmatch(r"TC-\d{3,}", case)
                and int(first) <= int(case[3:]) <= int(last)
            )
        elif f"TC-{first}" in allowed:
            found.add(f"TC-{first}")
    return found


def _counted_fixture_group(quote: str, text: str, targets: set[str]) -> bool:
    """Bind an explicit fixture count to a single corresponding original range/list."""
    count = _COUNTED_FIXTURES.match(quote.strip())
    if not count:
        return False
    word = count[1].lower()
    size = int(word) if word.isdigit() else _COUNT_WORDS.index(word)
    if size != len(targets):
        return False
    groups = [
        match[0]
        for match in re.finditer(_CASE_LIST, text)
        if sum(
            int(last or first) - int(first) + 1
            for first, last in _NAMED_CASE.findall(match[0])
        )
        == size
    ]
    return bool(groups) and all(
        _named_native_cases(g, targets) == targets for g in groups
    )


class CorrectionCriterion(BuildModel):
    """Identify one source-supported corrective acceptance obligation."""

    criterion_id: str = Field(pattern=r"^COR-\d{3,}$")
    feedback_quote: str = Field(min_length=1, max_length=3000)
    obligation: str = Field(min_length=1, max_length=1500)
    verification_case_id: str | None = Field(
        default=None,
        pattern=r"^TC-\d{3,}$",
        description="Named native case to change. Null for an application correction.",
    )


class CorrectionCriteria(BuildModel):
    """Keep applicable corrections distinct from pending task scope."""

    criteria: list[CorrectionCriterion]

    def digest(self) -> str:
        """Bind review assignments to exactly this ordered obligation inventory."""
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()

    def append_obligation(self, quote: str, obligation: str) -> None:
        """Add a signed requirement while preserving all existing review identifiers."""
        number = (
            max((int(row.criterion_id[4:]) for row in self.criteria), default=0) + 1
        )
        self.criteria.append(
            CorrectionCriterion(
                criterion_id=f"COR-{number:03d}",
                feedback_quote=quote,
                obligation=obligation,
            )
        )


class _MissingFixtureCases(ValueError):
    """A directly requested native fixture has no independent review assignment."""


def _feedback_prose(text: str) -> list[str]:
    """Read reviewer instructions outside quoted examples and code."""
    if header := re.match(r"^REVIEW COMMENT \[([0-9a-fA-F-]{36})\]\n", text):
        prefix = render_prompt(
            "shared/evidence_service_messages", "review_comment", id=header[1], body=""
        )
        text = text.removeprefix(prefix)
    # Examples in fenced or block-quoted code do not assign fixture work.
    prose = []
    fence = ""
    for line in text.splitlines():
        stripped = line.lstrip()
        marker = re.match(r"(`{3,}|~{3,})(.*)$", stripped)
        if marker:
            token, tail = marker.groups()
            if not fence:
                fence = token
            elif token.startswith(fence) and not tail.strip():
                fence = ""
        elif (
            not fence
            and not stripped.startswith(">")
            and not line.startswith(("    ", "\t"))
        ):
            prose.append(line)
    return prose


def current_task_review(feedback: tuple[AIMessage, ...]) -> tuple[str, str, str] | None:
    """Return the explicit task heading and prose from the latest reviewer note."""
    latest = next(
        (message for message in reversed(feedback) if message.role == "user"), None
    )
    if latest is None:
        return None
    prose = _feedback_prose(latest.text)
    heading = next((line.strip() for line in prose if line.strip()), "")
    match = re.match(r"^(TASK-\d{3,})\b\s*(?:[:—–-]\s+|\s+)(.+)$", heading)
    if match is None or not (
        _DIRECTIVE.match(match[2]) or re.search(r"\b(?:must|shall)\b", heading, re.I)
    ):
        return None
    # A note scoped to several distinct tasks needs normal ownership routing.
    if any(
        (scope := re.match(r"^\s*(?:\d+[.)]\s+)?(TASK-\d{3,})\b", line))
        and scope[1] != match[1]
        for line in prose
    ):
        return None
    return match[1], heading, "\n".join(prose)


# Only explicit imperatives with a named consumer and a conditional outcome
# qualify for deterministic completion. Free-form statements stay model-reviewed.
_DIRECTIVE = re.compile(
    r"^(?:add|allow|apply|assemble|block|change|check|compute|correct|count|create|deliver|"
    r"deny|display|do not|emit|enforce|ensure|expose|generate|hold|implement|"
    r"keep|mount|move|never|pause|persist|preserve|process|record|register|reject|"
    r"replace|require|retain|return|route|run|save|select|send|skip|stop|submit|"
    r"start|test|update|use|validate|verify)\b",
    re.I,
)
_CONDITIONAL_OUTCOME = re.compile(
    r"(?:^|[,;]\s*|\band\s+)(?P<action>(?:block|defer|deny|fail|hold|pause|"
    r"reject|retry|skip|stop)\s+(?:if|when|unless)\s+[^.!?]+)",
    re.I,
)
_CONSUMER_NAME = re.compile(
    r"`([A-Za-z_/][\w./:-]*)`|(?<![\w-])([A-Z]{1,8}\d{1,4})(?![\w-])"
)


_SCOPED_CONSUMER = re.compile(
    r"(?<![\w-])(`[A-Za-z_/][\w./:-]*`|[A-Z]{1,8}\d{1,4}) "
    r"(?:callers?|consumers?|handlers?|workflows?)\b"
)
_PROHIBITED_OUTCOME = re.compile(r";\s*never allow\s+[^.;]+?\s+to\s+[^.;]+", re.I)
_MISSING_OUTCOME = re.compile(
    r"\b(?:with no|without|missing|unavailable|absent|invalid)\b[^.;]*?"
    r"\b(?:holds?|blocks?|stops?|rejects?|defers?|fails? closed)\b",
    re.I,
)


def _consumer_conditions(text: str) -> Iterator[tuple[str, str, str, str]]:
    """Yield a signed condition, its contextual obligation, consumer and outcome."""
    for line in _feedback_prose(text):
        previous = header = inherited = ""
        for raw in re.split(r"(?<=[.!?])\s+", line.strip()):
            statement = re.sub(r"^(?:[-*]|\d+[.)])\s+", "", raw)
            if re.match(r"^TASK-\d{3,}\b", statement):
                named = _SCOPED_CONSUMER.findall(statement)
                header, inherited = (
                    (statement, named[0].strip("`")) if len(named) == 1 else ("", "")
                )
            action = (
                _CONDITIONAL_OUTCOME.search(statement)
                if _DIRECTIVE.match(statement)
                else None
            )
            names = {a or b for a, b in _CONSUMER_NAME.findall(statement)}
            quote = statement
            if action and len(names) == 1:
                name = names.pop()
                if previous.startswith("For "):
                    quote = f"{previous} {statement}"
                obligation = f"{header} {quote}" if inherited == name else quote
            elif inherited and (
                action := _MISSING_OUTCOME.search(statement)
                or _PROHIBITED_OUTCOME.search(statement)
            ):
                name = inherited
                obligation = f"{header} {statement}"
            else:
                previous = statement
                continue
            if len(obligation) <= 1500 and quote in text:
                yield (
                    quote,
                    obligation,
                    name,
                    (
                        action["action"]
                        if "action" in action.groupdict()
                        else action.group(0).strip(" ,;")
                    ),
                )
            previous = statement


def _complete_consumer_conditions(
    catalog: CorrectionCriteria, feedback: tuple[AIMessage, ...]
) -> bool:
    """Retain a signed consumer's conditional obligations on extraction and replay."""
    expanded = False
    for message in feedback:
        if message.role != "user":
            continue
        for quote, obligation, name, action in _consumer_conditions(message.text):
            existing = next(
                (
                    item
                    for item in catalog.criteria
                    if not item.verification_case_id
                    and item.feedback_quote in quote
                    and name in item.obligation
                    and action.casefold() in item.obligation.casefold()
                ),
                None,
            )
            if existing:
                combined = existing.obligation
                if obligation not in combined:
                    combined = (
                        obligation
                        if combined in obligation
                        else f"{combined}\n{obligation}"
                    )
                if len(combined) <= 1500:
                    if (
                        existing.feedback_quote != quote
                        or existing.obligation != combined
                    ):
                        existing.feedback_quote, existing.obligation = quote, combined
                        expanded = True
                    continue
            catalog.append_obligation(quote, obligation)
            expanded = True
    return expanded


def _complete_task_directives(
    catalog: CorrectionCriteria, feedback: tuple[AIMessage, ...]
) -> bool:
    """Preserve explicit signed task directives lost in a model's summary."""
    expanded = False
    for message in feedback:
        if message.role != "user":
            continue
        heading = ""
        message_heading = ""
        first_line = True
        for line in _feedback_prose(message.text):
            if not line.strip():
                heading = message_heading
                continue
            stripped = line.strip()
            numbered = re.match(r"^\d+[.)]\s+", stripped)
            parts = re.split(
                r"(?<=[.!?])\s+", stripped[numbered.end() :] if numbered else stripped
            )
            if numbered:
                message_heading = ""
                heading = ""
                if re.match(r"^TASK-\d{3,}\b", parts[0]):
                    heading, *parts = parts
            elif task_prefix := re.match(
                r"^(?:[-*]\s+)?(TASK-\d{3,})\b[\s:,.—–-]*", parts[0]
            ):
                heading = task_prefix[1]
                parts[0] = parts[0][task_prefix.end() :]
                if first_line or message_heading:
                    message_heading = heading
            first_line = False
            if not heading:
                continue
            for statement in parts:
                if not (
                    _DIRECTIVE.match(statement)
                    or re.search(r"\b(?:must|shall|remains?|stays?)\b", statement, re.I)
                    or re.match(r"^only\b.+?\bmay\b", statement, re.I)
                ):
                    continue
                if re.search(r"\bTC-\d+\b", statement, re.I):
                    # Explicit native cases retain their separate fixture ownership.
                    continue
                obligation = f"{heading} {statement}"
                if len(obligation) > 1500 or any(
                    statement.casefold() in row.obligation.casefold()
                    and (heading in row.obligation or heading in row.feedback_quote)
                    for row in catalog.criteria
                ):
                    continue
                catalog.append_obligation(statement, obligation)
                expanded = True
    return expanded


def _complete_signed_criteria(
    catalog: CorrectionCriteria, feedback: tuple[AIMessage, ...]
) -> bool:
    """Complete the consumer conditions first so task directives retain that scope."""
    consumers_added = _complete_consumer_conditions(catalog, feedback)
    return _complete_task_directives(catalog, feedback) or consumers_added


def _complete_fixture_assignments(
    catalog: CorrectionCriteria, feedback: tuple[AIMessage, ...], allowed: set[str]
) -> bool:
    """Bind a grouped fixture request to each named case without adding product work."""
    if not allowed:
        return False
    sources = []
    for message in feedback:
        prose = _feedback_prose(message.text)
        directives = [
            (_named_native_cases(match["targets"], allowed), " ".join(line.split()))
            for line in prose
            if (match := _FIXTURE_TARGETS.match(line))
        ]
        sources.append(("\n".join(prose), " ".join(message.text.split()), directives))
    existing = {
        (item.feedback_quote, item.obligation, item.verification_case_id)
        for item in catalog.criteria
    }
    next_id = max((int(c.criterion_id[4:]) for c in catalog.criteria), default=0)
    extra = []
    for item in catalog.criteria:
        match = _FIXTURE_TARGETS.match(item.obligation)
        if not item.verification_case_id or not match:
            continue
        named = _named_native_cases(match["targets"], allowed)
        if len(named) < 2:
            continue
        quote = " ".join(item.feedback_quote.split())
        if item.verification_case_id not in named or not any(
            quote in original
            and (
                any(
                    named == ids and (quote in line or line in quote)
                    for ids, line in directives
                )
                or _counted_fixture_group(quote, text, named)
            )
            for text, original, directives in sources
        ):
            raise _MissingFixtureCases(
                "Bind each fixture to the cases requested by the original reviewer."
            )
        for case in sorted(named):
            identity = (item.feedback_quote, item.obligation, case)
            if identity not in existing:
                next_id += 1
                extra.append(
                    item.model_copy(
                        update={
                            "criterion_id": f"COR-{next_id:03d}",
                            "verification_case_id": case,
                        }
                    )
                )
                existing.add(identity)
    for _, original, directives in sources:
        scoped = [
            (case, " ".join(quote.split()))
            for quote, _, case in existing
            if " ".join(quote.split()) in original
        ]
        for requested, line in directives:
            assigned = {
                case for case, quote in scoped if quote in line or line in quote
            }
            if len(requested) > 1 and (missing := requested - assigned):
                raise _MissingFixtureCases(
                    "Return a separate fixture correction for each requested case. "
                    "Missing: " + ", ".join(sorted(missing))
                )
    catalog.criteria.extend(extra)
    return bool(extra)


class CorrectionSourceChoice(BuildModel):
    """Select original source text or report that an obligation lacks support."""

    criterion_id: str
    source_number: int | None = Field(strict=True)


class CorrectionSourceChoices(BuildModel):
    """Return bindings only for the unresolved catalog rows."""

    choices: list[CorrectionSourceChoice]


async def _bind_unsupported_quotes(
    provider: AIProvider,
    request: AIRequest,
    feedback: tuple[AIMessage, ...],
    missing: list[CorrectionCriterion],
) -> list[str]:
    """Bind uncertain quotes to original feedback without changing valid rows."""
    # A selection never spans messages. Even a long single-line machine diagnostic
    # remains addressable within the catalog's existing 3000-character quote size.
    segments = []
    for message_number, message in enumerate(feedback, 1):
        for line_number, line in enumerate(message.text.splitlines(), 1):
            for start in range(0, len(line), 3000):
                text = line[start : start + 3000]
                if text.strip():
                    segments.append(
                        {
                            "source_number": len(segments) + 1,
                            "message": message_number,
                            "line": line_number,
                            "start": start,
                            "text": text,
                        }
                    )
    ids = {item.criterion_id for item in missing}

    def validate(value: CorrectionSourceChoices) -> None:
        """Require exactly one in-range or explicitly unsupported selection per row."""
        if Counter(row.criterion_id for row in value.choices) != Counter(ids):
            raise ValueError(
                "Return one source choice for each of: " + ", ".join(sorted(ids))
            )
        if any(
            row.source_number is not None
            and not 1 <= row.source_number <= len(segments)
            for row in value.choices
        ):
            raise ValueError(
                f"Use an original feedback source from 1 to {len(segments)}, or null."
            )

    result = await generate_checked(
        provider,
        replace(
            request,
            system_instruction=render_prompt(
                "build/model_generation_messages", "select_correction_sources"
            ),
            messages=(
                AIMessage(
                    role="user",
                    text=json.dumps(
                        {
                            "unresolved_obligations": [
                                {
                                    "criterion_id": item.criterion_id,
                                    "obligation": item.obligation,
                                }
                                for item in missing
                            ],
                            "original_feedback": segments,
                        },
                        ensure_ascii=False,
                    ),
                ),
            ),
            sources=tuple(
                s for s in request.sources if s.category == "build_task_scope"
            ),
            response_schema=CorrectionSourceChoices,
            prompt_version="build-correction-source-selection-v1",
            thinking_level=gemini_config.GEMINI_ROUTING_THINKING_LEVEL,
        ),
        validate,
        max_attempts=1,
    )
    choices = {row.criterion_id: row.source_number for row in result.choices}
    if unsupported := [key for key, number in choices.items() if number is None]:
        return unsupported
    for item in missing:
        number = choices[item.criterion_id]
        assert number is not None
        item.feedback_quote = segments[number - 1]["text"]
    return []


class CorrectionEvidence(BuildModel):
    """Quote actual candidate source supporting a correction judgment."""

    path: str
    quote: str | None = Field(default=None, min_length=1, max_length=1000)
    line_start: int | None = Field(default=None, ge=1)
    line_end: int | None = Field(default=None, ge=1)


class CorrectionCheck(BuildModel):
    """Record closure or an open defect for exactly one catalog item."""

    criterion_id: str
    status: Literal["resolved", "open"]
    rationale: str = Field(min_length=1, max_length=1200)
    evidence: list[CorrectionEvidence] = Field(min_length=1, max_length=4)


class CorrectiveReview(CodeReviewAssessment):
    """Require source evidence beyond a general ready summary."""

    correction_checks: list[CorrectionCheck]


def corrective_review_schema(criteria: CorrectionCriteria) -> type[CorrectiveReview]:
    """Show the provider the exact inventory while retaining host-side diagnostics."""
    ids = [item.criterion_id for item in criteria.criteria]
    if not ids:
        return CorrectiveReview
    check_type = create_model(
        "CatalogCorrectionCheck",
        __base__=CorrectionCheck,
        __config__=ConfigDict(from_attributes=True),
        criterion_id=(str, Field(json_schema_extra={"enum": ids})),
    )
    # Vertex can reject a large nested array with a catalog-sized minItems.
    # reconcile_corrections checks the exact inventory after generation.
    return create_model(
        "CorrectiveReview",
        __base__=CorrectiveReview,
        __config__=ConfigDict(from_attributes=True),
        correction_checks=(list[check_type], ...),
    )


async def revision_catalog(
    provider: AIProvider,
    request: AIRequest,
    feedback: tuple[AIMessage, ...],
    case_ids: set[str],
    root: Path | None,
) -> CorrectionCriteria:
    """Use one whole-application inventory for routing and integrated review."""
    return await correction_criteria(
        provider,
        replace(
            request,
            model=gemini_config.GEMINI_REVIEW_MODEL or request.model,
            sources=tuple(
                s for s in request.sources if s.category != "build_task_scope"
            ),
        ),
        feedback,
        native_case_ids=case_ids,
        root=root,
    )


async def correction_criteria(
    provider: AIProvider,
    request: AIRequest,
    feedback: tuple[AIMessage, ...],
    *,
    root: Path | None = None,
    native_case_ids: set[str] | None = None,
) -> CorrectionCriteria:
    """Extract once per exact feedback, task scope, instruction and model."""
    prompt = load_agent_prompt(AgentPromptName.BUILD_CORRECTION_CRITERIA)
    scope = tuple(s for s in request.sources if s.category == "build_task_scope")
    comments = "\n".join(message.text for message in feedback)
    identity = json.dumps(
        {
            "prompt": prompt,
            "model": request.model,
            "thinking": gemini_config.GEMINI_ROUTING_THINKING_LEVEL,
            "feedback": comments,
            "scope": [str(s.content) for s in scope],
            "native_cases": sorted(native_case_ids)
            if native_case_ids is not None
            else None,
        },
        sort_keys=True,
    )
    path = (root or BuildConfig().AIAE_BUILD_ROOT / "correction-criteria") / (
        hashlib.sha256(identity.encode()).hexdigest() + ".json"
    )

    def unsupported_quotes(value: CorrectionCriteria) -> list[CorrectionCriterion]:
        """Preserve literal source matches and identify unsupported quotations."""
        ids = [item.criterion_id for item in value.criteria]
        unsupported = []
        normalized = " ".join(comments.split())
        for item in value.criteria:
            if " ".join(item.feedback_quote.split()) in normalized:
                continue
            # Machine feedback may embed an exact quoted value inside JSON. Bind
            # its literal serialization back to the source; never fuzzy-match it.
            representations = [
                json.dumps(item.feedback_quote, ensure_ascii=ascii_only)[1:-1]
                for ascii_only in (True, False)
            ]
            literal = next(
                (
                    s
                    for s in representations
                    if len(s) <= 3000 and " ".join(s.split()) in normalized
                ),
                None,
            )
            if literal is None:
                unsupported.append(item)
            else:
                item.feedback_quote = literal
        for item in value.criteria:
            if (
                native_case_ids is not None
                and item.verification_case_id
                and item.verification_case_id not in native_case_ids
            ):
                raise ValueError(
                    f"{item.verification_case_id} is outside this native case scope. "
                    "Use an original applicable native ID for a fixture correction."
                )
            if (
                item.verification_case_id
                and not any(
                    " ".join(item.feedback_quote.split())
                    in " ".join(message.text.split())
                    and item.verification_case_id
                    in _named_native_cases(message.text, {item.verification_case_id})
                    for message in feedback
                )
                and item not in unsupported
            ):
                raise ValueError(
                    "Bind the fixture target to its case in the same feedback message."
                )
        if len(ids) != len(set(ids)):
            raise ValueError("Use a unique ID for each distinct correction.")
        return unsupported

    if path.is_file():
        value = CorrectionCriteria.model_validate_json(path.read_text())
        if unsupported_quotes(value):
            raise ValueError(
                "Cached correction quotation has no support in the exact feedback."
            )
        try:
            expanded = _complete_fixture_assignments(
                value, feedback, native_case_ids or set()
            )
        except _MissingFixtureCases:
            # Keep the previous file until a validated replacement can be saved.
            pass
        else:
            if _complete_signed_criteria(value, feedback) or expanded:
                save_snapshot(path, value)
            return value
    pending = path.with_suffix(".unbound")

    async def bind(value: CorrectionCriteria) -> None:
        """Keep the complete unapproved proposal across a targeted source selection."""
        if missing := unsupported_quotes(value):
            save_snapshot(pending, value)
            if unsupported := await _bind_unsupported_quotes(
                provider, request, feedback, missing
            ):
                # A proposal without source support must not pin all future runs
                # to the same invented obligation. The next extraction starts clean.
                with suppress(OSError):
                    pending.unlink(missing_ok=True)
                raise ProviderUnavailableError(
                    "provider_invalid_response",
                    message="A correction lacked supporting reviewer feedback: "
                    + ", ".join(sorted(unsupported)),
                )
            unsupported_quotes(
                value
            )  # Recheck case ownership after binding source text.
        if native_case_ids:
            _complete_fixture_assignments(value, feedback, native_case_ids)
        _complete_signed_criteria(value, feedback)

    value = None
    if pending.is_file():
        value = CorrectionCriteria.model_validate_json(pending.read_bytes())
        try:
            await bind(value)
        except _MissingFixtureCases:
            value = None
    if value is None:
        value = await generate_checked(
            provider,
            replace(
                request,
                system_instruction=prompt,
                sources=scope,
                messages=feedback,
                response_schema=CorrectionCriteria,
                prompt_version="build-corrections-v2",
                thinking_level=gemini_config.GEMINI_ROUTING_THINKING_LEVEL,
            ),
            bind,
        )
    value = CorrectionCriteria(
        criteria=[
            item.model_copy(update={"criterion_id": f"COR-{index:03d}"})
            for index, item in enumerate(value.criteria, 1)
        ]
    )
    save_snapshot(path, value)
    with suppress(OSError):
        pending.unlink(missing_ok=True)
    return value


def reconcile_corrections(
    value: CorrectiveReview,
    criteria: CorrectionCriteria,
    project: BuildProject,
) -> CodeReviewAssessment:
    """Require every catalog item and exact source evidence; open items block ready."""
    expected = [item.criterion_id for item in criteria.criteria]
    received = Counter(item.criterion_id for item in value.correction_checks)
    missing = [key for key in expected if not received[key]]
    unknown = [key for key in received if key not in expected]
    duplicate = [key for key, count in received.items() if count > 1]
    if missing or unknown or duplicate:
        raise ValueError(
            f"Assess every exact correction criterion once (expected {len(expected)}, "
            f"received {received.total()}). "
            f"missing: {', '.join(missing) or 'none'}; "
            f"unknown: {', '.join(unknown) or 'none'}; "
            f"duplicate: {', '.join(duplicate) or 'none'}. "
            "Copy the catalog IDs exactly, including zeros, and retain source evidence "
            "for every item."
        )
    files = {file.path: file.content for file in project.files}
    invalid = []
    for check in value.correction_checks:
        for evidence in check.evidence:
            source = files.get(evidence.path, "")
            if evidence.line_start is not None:
                start = evidence.line_start
                end = evidence.line_end or start
                lines = source.splitlines(keepends=True)
                selection = (
                    "".join(lines[start - 1 : end]).strip()
                    if 1 <= start <= end <= len(lines) and end - start < 12
                    else ""
                )
                evidence.quote = selection if 0 < len(selection) <= 1000 else None
            elif evidence.quote and evidence.quote not in source:
                # Citations may omit display indentation. Anchor consecutive full
                # lines and retain the actual source bytes; edits stay byte-exact.
                quoted = evidence.quote.splitlines()
                lines = source.splitlines()
                if len(quoted) > 1:
                    for start in range(len(lines) - len(quoted) + 1):
                        actual = lines[start : start + len(quoted)]
                        if [s.strip() for s in actual] == [s.strip() for s in quoted]:
                            evidence.quote = "\n".join(actual)
                            break
            if (
                evidence.path not in files
                or not evidence.quote
                or evidence.quote not in source
            ):
                invalid.append(
                    check.criterion_id
                    + " in "
                    + evidence.path
                    + ": "
                    + repr((evidence.quote or "")[:180])
                )
    if invalid:
        raise ValueError(
            "Correction evidence must quote exact current source bytes. "
            "Use a valid printed line range of 1–12 lines or recopy a short "
            "exact current-source quote for each invalid citation; "
            "do not join lines or infer text: " + "; ".join(invalid)
        )
    assessment = CodeReviewAssessment.model_validate(
        value.model_dump(exclude={"correction_checks"})
    )
    obligations = {item.criterion_id: item for item in criteria.criteria}
    for check in value.correction_checks:
        obligation = obligations[check.criterion_id]
        if check.status == "resolved" and not obligation.verification_case_id:
            for quote, _, name, _ in _consumer_conditions(obligation.obligation):
                if quote not in obligation.feedback_quote:
                    continue
                marker = re.compile(
                    r"(?<![a-z0-9])" + re.escape(name) + r"(?![a-z0-9])", re.I
                )
                if not any(
                    marker.search(item.path) or marker.search(item.quote or "")
                    for item in check.evidence
                ) and any(
                    marker.search(file.path) or marker.search(file.content)
                    for file in project.files
                ):
                    check.status = "open"
                    check.rationale = (
                        f"The evidence does not establish the condition at {name}. "
                        "Cite the consumer's decision or an exercised test of this "
                        "path, alongside any shared implementation."
                    )
                    break
        if check.status == "open":
            assessment.verdict = "needs_attention"
            if len(assessment.findings) < 12:
                assessment.findings.append(
                    CodeReviewFinding(
                        severity="medium",
                        path=check.evidence[0].path,
                        evidence=(
                            check.criterion_id + ": " + (check.evidence[0].quote or "")
                        )[:1200],
                        recommendation=check.rationale,
                    )
                )
    return assessment
