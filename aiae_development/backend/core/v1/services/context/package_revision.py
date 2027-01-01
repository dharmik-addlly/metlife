"""Repair specific context statements without regenerating unrelated evidence.

Preserve unaffected claims and citations, reject stale anchors, and validate the
assembled package before its independent evidence review.
"""

import hashlib
import json
import logging
import re
from collections.abc import Awaitable, Callable, Collection, Sequence
from dataclasses import replace
from time import perf_counter
from uuid import UUID

from pydantic import Field, ValidationError

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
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
    reported_total,
)
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
    SourceInventoryItem,
    StructuredOutput,
)
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.context.permission_repair import PermissionRepair
from core.v1.services.context.provisional_cases import result_tables
from core.v1.services.context.source_context_builder import SourceContext
from core.v1.services.context.source_inventory import (
    InvalidInventoryEvidence,
    inventory_rows,
    owning_paths,
    restore_table_rows,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from utils.v1.errors import ProviderUnavailableError

logger = logging.getLogger(__name__)
_MAX_EDITS = 40
CASE_REPAIR_BATCH_SIZE = 16


def acceptance_cases(
    sources: tuple[AISource, ...], items: Sequence[SourceInventoryItem] = ()
) -> dict[str, str]:
    """Read identified cases from the same verified inventory used for review."""
    return inventory_rows(sources, items, cases_only=True)


def present_case_ids(
    package: ContextPackageOutput, identifiers: Collection[str]
) -> set[str]:
    """Only an independently addressable statement satisfies one case ID."""
    return set(owning_paths(package, identifiers, cases_only=True))


def validate_case_append(
    before: ContextPackageOutput,
    after: ContextPackageOutput,
    ids: tuple[str, ...],
) -> None:
    """Require exactly the assigned additions and preserve existing statements."""
    uncovered = set(ids) - present_case_ids(after, ids)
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
_CITATION_BODY = r"(?:[^\[\]\\]|\\.)+ \| ([0-9a-f-]{36})"
_CITATION = re.compile(rf" \[{_CITATION_BODY}\]$")
_LITERAL_REFERENCE = re.compile(
    rf"(^| )(\[|&(?:amp;)*#x5B;)((?:source \d+|{_CITATION_BODY})\])"
)


def statement_citations(text: str, *, restore: bool = False) -> str:
    """Keep literal citation suffixes distinct from appended source references."""
    # Markdown displays the entity as an opening bracket. Escape the entity
    # itself by one level so that even pre-encoded labels round-trip exactly.
    end = len(text)
    tail = []
    for match in reversed(list(_LITERAL_REFERENCE.finditer(text))):
        if match.end() != end:
            break
        bracket = match[2]
        if restore:
            bracket = "[" if bracket == "&#x5B;" else bracket.replace("&amp;", "&", 1)
        else:
            bracket = "&#x5B;" if bracket == "[" else bracket.replace("&", "&amp;", 1)
        tail.append(match[1] + bracket + match[3])
        end = match.start()
    return text[:end] + "".join(reversed(tail))


def saved_package(markdown: str) -> ContextPackageOutput | None:
    """Read generated bullets only. Never silently omit unfamiliar content."""
    body, register, entries = markdown.partition("\n## Source register\n")
    # Extra blank lines before headings have no business meaning. Preserve
    # every nonempty line and keep rejecting malformed statements.
    body = re.sub(r"\n{3,}(?=## )", "\n\n", body)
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
                    text=statement_citations(text, restore=True),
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
    source_inventory: list[SourceInventoryItem] = Field(
        default_factory=list, exclude_if=lambda items: not items
    )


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
    if revision.edits and candidate == package:
        raise ValueError("Revision must correct the observed finding.")
    candidate.source_inventory = list(
        dict.fromkeys((*package.source_inventory, *revision.source_inventory))
    )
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
    if (
        not isinstance(data, dict)
        or data.keys() - {"edits", "source_inventory"}
        or "edits" not in data
    ):
        raise error
    edits = data["edits"]
    if not isinstance(edits, list) or not _MAX_EDITS < len(edits) <= 3 * _MAX_EDITS:
        raise error
    for offset in range(0, len(edits), _MAX_EDITS):
        revision = PackageRevision.model_validate(
            {**data, "edits": edits[offset : offset + _MAX_EDITS]}, strict=True
        )
        package = apply_revision(package, revision)
    return package


class RejectedLabel(StructuredOutput):
    """Explain why the selected text is not an independent obligation ID."""

    position: int = Field(ge=0)
    identifier: str = Field(min_length=1, max_length=240)
    reason: str = Field(min_length=1, max_length=600)


class InventoryCorrection(StructuredOutput):
    """Return evidence replacements in the exact requested order."""

    source_inventory: list[SourceInventoryItem]
    non_identifiers: list[RejectedLabel] = Field(default_factory=list)


async def repair_inventory(
    provider: AIProvider,
    request: AIRequest,
    result: AIResult,
    error: InvalidInventoryEvidence,
) -> AIResult:
    """Correct only bad source quotes. The caller revalidates the assembled draft."""
    items = list(result.output.source_inventory)
    if rows := restore_table_rows(request.sources, items, error.positions):
        output = result.output.model_copy(update={"source_inventory": rows})
        return replace(
            result,
            output=output,
            response_hash=hashlib.sha256(output.model_dump_json().encode()).hexdigest(),
        )
    rejected = [items[i] for i in error.positions]
    message = json.dumps([row.model_dump() for row in rejected], ensure_ascii=False)
    if len(message.encode()) > gemini_config.GEMINI_MAX_GROUNDING_BYTES:
        raise error
    repair = await provider.generate(
        replace(
            request,
            system_instruction=render_prompt(
                "context/package_revision_messages", "correct_inventory_quotes"
            ),
            messages=(AIMessage(role="user", text=message),),
            response_schema=InventoryCorrection,
            recovery=True,
        )
    )
    if not isinstance(repair.output, InventoryCorrection):
        raise error
    corrected = repair.output.source_inventory
    dismissed = set()
    for label in repair.output.non_identifiers:
        if (
            label.position >= len(rejected)
            or label.position in dismissed
            or rejected[label.position].identifier != label.identifier
            or not label.reason.strip()
        ):
            raise error
        dismissed.add(label.position)
    positions = [p for i, p in enumerate(error.positions) if i not in dismissed]
    if [(items[p].identifier, items[p].kind) for p in positions] != [
        (r.identifier, r.kind) for r in corrected
    ]:
        raise error
    for position, row in zip(positions, corrected, strict=True):
        items[position] = row
    # Discard only model-retracted inventory labels. Keep the actual claims
    # unchanged for independent comparison against the complete source set.
    for i in sorted(dismissed, reverse=True):
        del items[error.positions[i]]
    output = result.output.model_copy(update={"source_inventory": items})
    return replace(
        result,
        output=output,
        response_hash=hashlib.sha256(output.model_dump_json().encode()).hexdigest(),
    )


async def repair_draft_fields(
    provider: AIProvider, request: AIRequest, error: StructuredResponseError
) -> AIResult:
    """Replace malformed permission rows in place, keeping valid draft rows."""
    if repair := PermissionRepair.from_error(ContextPackageOutput, error):
        return await repair.apply(provider, request)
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
        input_token_count=reported_total(
            (result.input_token_count, error.input_token_count)
        ),
        output_token_count=reported_total(
            (result.output_token_count, error.output_token_count)
        ),
        cached_input_token_count=reported_total(
            (result.cached_input_token_count, error.cached_input_token_count)
        ),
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
    if (
        not isinstance(data, dict)
        or data.keys() - {"edits", "source_inventory"}
        or "edits" not in data
    ):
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
    return PackageRevision.model_validate({**data, "edits": valid}, strict=True)


async def answer_revision_request(
    request: AIRequest,
    package: ContextPackageOutput,
    storage: ArtifactStorage | None,
    context: SourceContext,
    questions: dict[UUID, str],
) -> AIRequest:
    """Avoid sending acceptance rows twice when the provisional draft owns them."""
    if (
        not storage
        or context.sources_skipped
        or request.sources != context.sources
        or not any(s.display_name.lower().endswith(".xlsx") for s in request.sources)
    ):
        return request
    from core.v1.services.context.clarification_follow_up import (
        selected_lines,
        worksheet_excerpt,
    )
    from core.v1.services.context.context_records import read_clarification_record

    record = await read_clarification_record(storage, context)
    if not record or not (selected := selected_lines(record, questions)):
        return request
    tables = result_tables(request.sources)
    statements = {
        row.model_dump_json()
        for section in package.sections
        for row in section.statements
    }
    sources = []
    for source in request.sources:
        ref = str(source.artifact_id)
        original = [table for (key, _), table in tables.items() if key == ref]
        if original and all(
            item in package.source_inventory and row.model_dump_json() in statements
            for table in original
            for item, row in zip(
                table.source_inventory, table.sections[0].statements, strict=True
            )
        ):
            excerpt = worksheet_excerpt(source, selected.get(ref, {}))
            if excerpt and len(excerpt) < len(source.content):
                source = replace(source, content=excerpt, cacheable=False)
        sources.append(source)
    return replace(request, sources=tuple(sources))


def _revision_anchors(package: ContextPackageOutput) -> str:
    """Present every exact edit anchor once, sharing citation lists across rows."""
    original = package.statement_json()
    if len(original) < 12_000:
        return original
    references: dict[tuple[str, ...], int] = {}
    sections = []
    for section in package.sections:
        rows = []
        for row in section.statements:
            key = references.setdefault(tuple(row.source_references), len(references))
            rows.append([row.text, row.classification, key])
        sections.append({"heading": section.heading, "statements": rows})
    compact = json.dumps(
        {
            "columns": ["exact old_text", "classification", "source_list_index"],
            "source_lists": list(references),
            "sections": sections,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return compact if len(compact) < len(original) else original


async def revise_package(
    provider: AIProvider,
    request: AIRequest,
    package: ContextPackageOutput,
    findings: str,
    validate: Callable[[AIResult], object],
    *,
    visible: ContextPackageOutput | None = None,
    allow_unchanged: bool = False,
    single_attempt: bool = False,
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
                        package_model_dump_json=_revision_anchors(view),
                        findings=detail,
                        max_edits=_MAX_EDITS,
                    ),
                ),
            ),
        )

    revision_request = correction(visible or package, findings)
    rejected = set()
    repair_anchors = None
    field_repair = None
    attempts = 1 if single_attempt else agent_run_config.AIAE_CORRECTION_ATTEMPTS
    for attempt in range(attempts):
        result = None
        assembled = None
        incomplete = None
        started = perf_counter()
        try:
            try:
                if field_repair is not None:
                    repair, field_repair = field_repair, None
                    result = await repair.apply(provider, request)
                else:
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
                candidate = apply_revision(package, revision)
            except StructuredResponseError as error:
                if not attempt and attempts > 1 and not on_partial:
                    field_repair = PermissionRepair.from_error(
                        revision_request.response_schema, error
                    )
                    if field_repair:
                        continue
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
            try:
                validate(assembled)
            except InvalidInventoryEvidence as exc:
                if attempt or incomplete is not None:
                    raise
                assembled = await repair_inventory(provider, request, assembled, exc)
                validate(assembled)
            if incomplete is not None:
                raise incomplete
            return assembled
        except (ValueError, ProviderUnavailableError) as error:
            logger.warning(
                "Context package revision rejected: attempt=%d/%d error_type=%s "
                "detail=%s",
                attempt + 1,
                attempts,
                type(error).__name__,
                getattr(error, "detail", str(error))[:400],
            )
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
                    if attempt == attempts - 1:
                        raise
                    continue
            if single_attempt and isinstance(error, ValueError):
                raise ProviderUnavailableError("provider_invalid_response") from error
            if attempt == attempts - 1 or (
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
