"""Repair specific context statements without regenerating unrelated evidence.

Preserve unaffected claims and citations, reject stale anchors, and validate the
assembled package before its independent evidence review.
"""

import hashlib
import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import replace
from time import perf_counter

from pydantic import Field, ValidationError

from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
)
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
    StructuredOutput,
)
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from utils.v1.errors import ProviderUnavailableError

_MAX_EDITS = 40
CASE_REPAIR_BATCH_SIZE = 16
_CASE_ID = re.compile(r"[A-Z][A-Z0-9_]*(?:-[A-Z0-9]+)*[0-9]+")
_CASE_PREFIX = re.compile(r"^([A-Z][A-Z0-9_]*(?:-[A-Z0-9]+)*[0-9]+)(?=$|[\s:.)])")
_CASE_AND_RULE = re.compile(r"^([A-Z]+-?\d+)[A-Z][A-Z0-9_]*-\d")
_RULE_REFERENCE = re.compile(r"[A-Z][A-Z0-9_]*-\d+(?:/\d+)*")
_CASE_HEADERS = {
    "acceptance case",
    "acceptance case id",
    "acceptance criterion id",
    "acceptance criteria id",
    "case id",
    "case and rule",
    "scenario id",
    "test case id",
    "test id",
}


def acceptance_cases(sources: tuple[AISource, ...]) -> dict[str, str]:
    """Read individually named cases from explicit source tables."""
    cases = {}
    for source in sources:
        if not isinstance(source.content, str):
            continue
        header = None
        pending_id = None
        fence = None
        for line in source.content.splitlines():
            row = line.strip()
            if row.startswith(("```", "~~~")):
                marker = row[:3]
                fence = None if fence == marker else marker if fence is None else fence
                header = None
                pending_id = None
                continue
            if fence:
                continue
            separator = "\t" if "\t" in row else "|"
            cells = [
                part.strip().strip("`") for part in row.strip("|").split(separator)
            ]
            if len(cells) < 2:
                if header == "case and rule" and _CASE_ID.fullmatch(row):
                    # A DOCX cell can place the case ID above its linked rule.
                    pending_id = row
                else:
                    header = None
                    pending_id = None
                continue
            if all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
                continue
            if cells[0].casefold() in _CASE_HEADERS:
                header = cells[0].casefold()
                pending_id = None
                continue
            if not header or not any(cells[1:]):
                continue
            identifier = cells[0]
            if pending_id is not None:
                pending, pending_id = pending_id, None
                if _RULE_REFERENCE.fullmatch(identifier):
                    identifier = pending
                    row = f"{pending} {row}"
            elif header == "case and rule" and (
                match := _CASE_AND_RULE.match(identifier)
            ):
                identifier = match[1]
            if _CASE_ID.fullmatch(identifier):
                cases.setdefault(identifier, row)
    return cases


def present_case_ids(package: ContextPackageOutput) -> set[str]:
    """Only an independently addressable statement satisfies one case ID."""
    return {
        match[1]
        for section in package.sections
        for statement in section.statements
        if statement.classification == "supported"
        if (match := _CASE_PREFIX.match(statement.text.strip()))
    }


def validate_case_append(
    before: ContextPackageOutput,
    after: ContextPackageOutput,
    ids: tuple[str, ...],
) -> None:
    """Require exactly the assigned additions and preserve existing statements."""
    uncovered = set(ids) - present_case_ids(after)
    if uncovered:
        raise ValueError(
            "Give each assigned case its own supported statement: "
            + ", ".join(sorted(uncovered))
        )
    sections = {section.heading: section for section in after.sections}
    if any(
        section.heading not in sections
        or sections[section.heading].statements[: len(section.statements)]
        != section.statements
        for section in before.sections
    ):
        raise ValueError("Append only assigned cases and retain existing text.")
    added = sum(len(s.statements) for s in after.sections) - sum(
        len(s.statements) for s in before.sections
    )
    if added != len(ids):
        raise ValueError("Append exactly one statement per assigned case.")


_BULLET = re.compile(r"- \*\*(Supported|Assumption|Open item):\*\* (.+)")
_CITATION = re.compile(r" \[(?:[^\[\]\\]|\\.)+ \| ([0-9a-f-]{36})\]$")


def saved_package(markdown: str) -> ContextPackageOutput | None:
    """Read generated bullets only. Never silently omit unfamiliar content."""
    body, register, entries = markdown.partition("\n## Source register\n")
    if not register or not body.startswith("# Context Package\n\n## "):
        return None
    aliases = {}
    for line in entries.splitlines():
        if match := re.match(
            r"^- (?:Source|Formal answer|Project note): (\[source \d+\]) ", line
        ):
            if match[1] in aliases or not (citation := _CITATION.search(line)):
                return None
            aliases[match[1]] = citation[1]
    sections = []
    for block in body.split("\n\n## ")[1:]:
        heading, separator, lines = block.partition("\n\n")
        if not separator or not heading or len(heading) > 120:
            return None
        statements = []
        for line in lines.rstrip().splitlines():
            match = _BULLET.fullmatch(line)
            if not match:
                return None
            text = match[2].rstrip()
            refs = []
            while True:
                if citation := _CITATION.search(text):
                    refs.append(citation[1])
                elif citation := re.search(r" (\[source \d+\])$", text):
                    if citation[1] not in aliases:
                        return None
                    refs.append(aliases[citation[1]])
                else:
                    break
                text = text[: citation.start()]
            if not text.strip() or (not refs and match[1] != "Open item"):
                return None
            statements.append(
                ContextPackageStatementOutput(
                    text=text,
                    classification=match[1].lower().replace(" ", "_"),
                    source_references=refs[::-1],
                )
            )
        if not statements:
            return None
        sections.append(
            ContextPackageSectionOutput(heading=heading, statements=statements)
        )
    return ContextPackageOutput(sections=sections)


class StatementEdit(StructuredOutput):
    """Append, replace or retract one exact statement under a named topic."""

    heading: str
    old_text: str | None
    statement: ContextPackageStatementOutput | None


class PackageRevision(StructuredOutput):
    """Let the model choose the minimal evidence-backed corrections."""

    edits: list[StatementEdit] = Field(min_length=1, max_length=_MAX_EDITS)


class PackageRefresh(PackageRevision):
    """A refresh can confirm that the approved package already captures the change."""

    edits: list[StatementEdit] = Field(max_length=_MAX_EDITS)


def apply_revision(
    package: ContextPackageOutput, revision: PackageRevision
) -> ContextPackageOutput:
    """Reject uncertain anchors; retain all sections and untouched statements."""
    candidate = package.model_copy(deep=True)
    for edit in revision.edits:
        sections = [s for s in candidate.sections if s.heading == edit.heading]
        if not sections and edit.old_text is None and edit.statement is not None:
            candidate.sections.append(
                ContextPackageSectionOutput(
                    heading=edit.heading, statements=[edit.statement]
                )
            )
            continue
        if len(sections) != 1:
            raise ValueError("Choose an exact existing section heading.")
        statements = sections[0].statements
        if edit.old_text is None:
            if edit.statement is None:
                raise ValueError("Appending requires a statement.")
            if edit.statement.text in {s.text for s in statements}:
                raise ValueError("Do not append an existing statement.")
            statements.append(edit.statement)
        else:
            matches = [i for i, s in enumerate(statements) if s.text == edit.old_text]
            if len(matches) != 1:
                raise ValueError("old_text must uniquely match an existing statement.")
            if edit.statement is None:
                del statements[matches[0]]
            else:
                statements[matches[0]] = edit.statement
    if candidate == package:
        raise ValueError("Revision must correct the observed finding.")
    return candidate


def _apply_oversized_revision(
    package: ContextPackageOutput, error: StructuredResponseError
) -> ContextPackageOutput:
    """Apply a complete, schema-valid edit list in bounded groups."""
    issues = error.diagnostics["issues"]
    if (
        error.diagnostics["schema"] != PackageRevision.__name__
        or [(issue["path"], issue["issue"]) for issue in issues]
        != [(["edits"], "too_long")]
        or error.raw_response is None
    ):
        raise error
    data = json.loads(error.raw_response)
    if not isinstance(data, dict) or data.keys() != {"edits"}:
        raise error
    edits = data["edits"]
    if not isinstance(edits, list) or not _MAX_EDITS < len(edits) <= 3 * _MAX_EDITS:
        raise error
    for offset in range(0, len(edits), _MAX_EDITS):
        revision = PackageRevision.model_validate(
            {"edits": edits[offset : offset + _MAX_EDITS]}, strict=True
        )
        package = apply_revision(package, revision)
    return package


async def repair_draft_fields(
    provider: AIProvider, request: AIRequest, error: StructuredResponseError
) -> AIResult:
    """Replace malformed permission rows in place, keeping valid draft rows."""
    if (
        error.diagnostics["schema"] != ContextPackageOutput.__name__
        or error.diagnostics["category"] != "schema"
        or error.raw_response is None
    ):
        raise error
    positions = set()
    for issue in error.diagnostics["issues"]:
        path = issue.get("path", [])
        if (
            len(path) < 4
            or path[0] != "sections"
            or path[2] != "statements"
            or not isinstance(path[1], int)
            or not isinstance(path[3], int)
        ):
            raise error
        positions.add((path[1], path[3]))
    if not positions or len(positions) > 8:
        raise error
    draft = json.loads(error.raw_response)
    selected = {}
    for i, j in sorted(positions):
        section = draft["sections"][i]
        row = section["statements"][j]
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("permission"), dict)
            or not isinstance(section.get("heading"), str)
        ):
            raise error
        selected.setdefault(section["heading"], []).append(row)
    if len(selected) != len({i for i, _ in positions}):
        raise error
    correction = AIMessage(
        role="user",
        text=render_prompt(
            "context/package_revision_messages",
            "invalid_permission_rows",
            rows=json.dumps(selected, ensure_ascii=False),
            issues=error.detail,
        ),
    )
    result = await provider.generate(
        replace(request, messages=(*request.messages, correction), recovery=True)
    )
    repaired = ContextPackageOutput.model_validate(result.output)
    if [section.heading for section in repaired.sections] != list(selected):
        raise error
    replacements = {}
    for section in repaired.sections:
        if len(section.statements) != len(selected[section.heading]) or any(
            row.permission is None for row in section.statements
        ):
            raise error
        replacements[section.heading] = iter(section.statements)
    for i, j in sorted(positions):
        section = draft["sections"][i]
        section["statements"][j] = next(replacements[section["heading"]]).model_dump()
    try:
        assembled = ContextPackageOutput.model_validate(draft, strict=True)
    except ValidationError as exc:
        raise error from exc
    return replace(
        result,
        output=assembled,
        response_hash=hashlib.sha256(assembled.model_dump_json().encode()).hexdigest(),
        input_token_count=(result.input_token_count or 0)
        + (error.input_token_count or 0),
        output_token_count=(result.output_token_count or 0)
        + (error.output_token_count or 0),
        cached_input_token_count=(result.cached_input_token_count or 0)
        + (error.cached_input_token_count or 0),
    )


def _valid_replacements(error: StructuredResponseError) -> PackageRevision:
    """Recover independent replacements when another statement failed its schema."""
    if (
        error.diagnostics["schema"] != PackageRevision.__name__
        or error.diagnostics["category"] != "schema"
        or error.raw_response is None
    ):
        raise error
    data = json.loads(error.raw_response)
    if not isinstance(data, dict) or data.keys() != {"edits"}:
        raise error
    edits = data["edits"]
    if not isinstance(edits, list) or not 1 <= len(edits) <= _MAX_EDITS:
        raise error
    valid = []
    anchors = set()
    for edit in edits:
        if (
            not isinstance(edit, dict)
            or not all(
                isinstance(edit.get(key), str) for key in ("heading", "old_text")
            )
            or not isinstance(edit.get("statement"), dict)
        ):
            raise error
        anchor = edit["heading"], edit["old_text"]
        if anchor in anchors:
            raise error
        anchors.add(anchor)
        try:
            valid.append(StatementEdit.model_validate(edit, strict=True))
        except ValidationError:
            continue
    if not valid or len(valid) == len(edits):
        raise error
    return PackageRevision(edits=valid)


async def revise_package(
    provider: AIProvider,
    request: AIRequest,
    package: ContextPackageOutput,
    findings: str,
    validate: Callable[[AIResult], object],
    *,
    visible: ContextPackageOutput | None = None,
    allow_unchanged: bool = False,
    on_partial: Callable[
        [AIResult, ProviderUnavailableError],
        Awaitable[tuple[ContextPackageOutput, str]],
    ]
    | None = None,
) -> AIResult:
    """Repair selected statements; retain full citation validation and review."""
    revision_request = replace(
        request,
        system_instruction=load_agent_prompt(AgentPromptName.CONTEXT_PACKAGE_REPAIR),
        response_schema=PackageRefresh if allow_unchanged else PackageRevision,
        prompt_version=request.prompt_version + "-statement-repair-v6",
        messages=request.messages,
    )

    def correction(view: ContextPackageOutput, detail: str) -> AIRequest:
        """Pair the editable statements with the findings for the current attempt."""
        return replace(
            revision_request,
            messages=(
                *request.messages,
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "context/package_revision_messages",
                        "current_package",
                        package_model_dump_json=view.model_dump_json(),
                        findings=detail,
                        max_edits=_MAX_EDITS,
                    ),
                ),
            ),
        )

    revision_request = correction(visible or package, findings)
    rejected = set()
    repair_anchors = None
    for attempt in range(3):
        result = None
        assembled = None
        incomplete = None
        started = perf_counter()
        try:
            try:
                result = await provider.generate(
                    replace(revision_request, recovery=True)
                )
                revision = revision_request.response_schema.model_validate(
                    result.output
                )
                if on_partial and result.output.model_dump_json() in rejected:
                    raise ValueError("The previous edit was already rejected.")
                if repair_anchors is not None and any(
                    (edit.heading, edit.old_text) not in repair_anchors
                    or edit.statement is None
                    for edit in revision.edits
                ):
                    raise ValueError("Replace only the listed rejected statements.")
                candidate = (
                    package
                    if allow_unchanged and not revision.edits
                    else apply_revision(package, revision)
                )
            except StructuredResponseError as error:
                if on_partial and any(
                    issue.get("path", [])[:1] == ["edits"] and len(issue["path"]) > 1
                    for issue in error.diagnostics["issues"]
                ):
                    candidate = apply_revision(package, _valid_replacements(error))
                    incomplete = error
                else:
                    candidate = _apply_oversized_revision(package, error)
                result = AIResult(
                    candidate,
                    "recovered-edit-batches",
                    request.model,
                    error.input_token_count,
                    error.output_token_count,
                    round((perf_counter() - started) * 1000),
                    "",
                    cached_input_token_count=error.cached_input_token_count,
                )
            assembled = replace(
                result,
                output=candidate,
                response_hash=hashlib.sha256(
                    candidate.model_dump_json().encode()
                ).hexdigest(),
            )
            validate(assembled)
            if incomplete is not None:
                raise incomplete
            return assembled
        except (ValueError, ProviderUnavailableError) as error:
            if on_partial and result is not None:
                signature = result.output.model_dump_json()
                if signature in rejected:
                    raise
                rejected.add(signature)
                if assembled is not None and getattr(
                    error, "validation_locations", None
                ):
                    if incomplete is not None:
                        error.detail += "\n" + incomplete.detail
                    view, detail = await on_partial(assembled, error)
                    repair_anchors = {
                        (section.heading, item.text)
                        for section in view.sections
                        for item in section.statements
                    }
                    package = assembled.output
                    revision_request = correction(view, detail)
                    if attempt == 2:
                        raise
                    continue
            if attempt == 2 or (
                isinstance(error, ProviderUnavailableError)
                and error.error_code != "provider_invalid_response"
            ):
                raise
            revision_request = replace(
                revision_request,
                messages=(
                    *revision_request.messages,
                    *(
                        (
                            AIMessage(
                                role="assistant", text=result.output.model_dump_json()
                            ),
                        )
                        if result is not None
                        else ()
                    ),
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "context/package_revision_messages",
                            "correct_this_rejected_edit",
                            str_error=getattr(error, "detail", str(error)),
                        ),
                    ),
                ),
            )
    raise AssertionError("unreachable")
