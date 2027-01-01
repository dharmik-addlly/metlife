"""Group identical citations while drafting a long Context package.

Restore individual statements before any checks, repairs, reviews or persistence.
Only the first provider request uses the grouped schema.
"""

import hashlib
import json
import re
from dataclasses import replace
from typing import Literal, Self

from pydantic import Field, StrictInt, ValidationError, model_validator

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import render_prompt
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
    ContextPermission,
    SourceInventoryItem,
    StructuredOutput,
)
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.context.package_passages import number_passages
from core.v1.services.context.provisional_cases import CaseTable, result_tables
from core.v1.services.context.source_extractors import UNTRUSTED_SOURCE_NOTICE
from core.v1.services.context.source_inventory import PreparedSource, owning_paths
from utils.v1.errors import ProviderUnavailableError


class StatementGroup(StructuredOutput):
    """Statements within one section that share authority and evidence status."""

    classification: Literal["supported", "assumption", "open_item"]
    source_references: list[str]
    facts: list[str]
    permissions: list[ContextPermission]

    @model_validator(mode="after")
    def validate_group(self) -> Self:
        """Reject empty groups and grants without supporting evidence."""
        if not self.facts and not self.permissions:
            raise ValueError("A group needs at least one fact or permission.")
        if self.permissions and (
            self.classification != "supported" or not self.source_references
        ):
            raise ValueError("A permission needs a source and supported status.")
        return self


class DraftSection(StructuredOutput):
    """Keep each group inside its original business topic."""

    heading: str = Field(min_length=1, max_length=120)
    retain: list[StrictInt] = Field(default_factory=list)
    blocks: list[StatementGroup]

    @model_validator(mode="after")
    def require_content(self) -> Self:
        """A topic can consist entirely of model-selected source paragraphs."""
        if not self.blocks and not self.retain:
            raise ValueError("Select source passages or draft statements.")
        return self


class PackageDraft(StructuredOutput):
    """Represent the provider response before expanding its evidence keys."""

    sections: list[DraftSection] = Field(min_length=1)
    source_inventory: list[SourceInventoryItem] = Field(default_factory=list)

    def expand(
        self,
        keys: dict[str, str],
        passages: dict[int, tuple[str, str]] | None = None,
    ) -> ContextPackageOutput:
        """Restore IDs before validation, persistence and independent review."""
        sections = []
        used = set()
        for section in self.sections:
            rows = []
            for key in section.retain:
                if not passages or key not in passages or key in used:
                    raise ValueError("Select a supplied passage at most once.")
                used.add(key)
                ref, text = passages[key]
                rows.append(
                    dict(text=text, classification="supported", source_references=[ref])
                )
            for group in section.blocks:
                common = {
                    "source_references": [
                        keys.get(ref, ref) for ref in group.source_references
                    ],
                    "classification": group.classification,
                }
                rows.extend(dict(text=text, **common) for text in group.facts)
                rows.extend(
                    dict(text="Permission", permission=grant, **common)
                    for grant in group.permissions
                )
            sections.append(dict(heading=section.heading, statements=rows))
        return ContextPackageOutput.model_validate(
            {
                "sections": sections,
                "source_inventory": [
                    item.model_copy(
                        update={
                            "source_reference": keys.get(
                                item.source_reference, item.source_reference
                            )
                        }
                    )
                    for item in self.source_inventory
                ],
            }
        )


class WorkbookDraft(PackageDraft):
    """Select exact examples even when a provisional draft was unavailable."""

    case_tables: list[CaseTable]


class WorkbookRecovery(ContextPackageOutput):
    """Use ordinary statement rows on retry while preserving worksheet selection."""

    case_tables: list[CaseTable]


class ScopeCorrection(StructuredOutput):
    """Identify one rejected grant without rewriting its role, action or evidence."""

    index: StrictInt
    scope: str = Field(min_length=1, max_length=240, pattern=r"^[^·\r\n]+$")


class ScopeCorrections(StructuredOutput):
    """Return only replacements for the rejected permission scopes."""

    scopes: list[ScopeCorrection] = Field(min_length=1, max_length=8)


async def _repair_grouped_scopes(
    provider: AIProvider,
    request: AIRequest,
    schema: type[PackageDraft],
    error: StructuredResponseError,
) -> AIResult:
    """Correct only long scopes in a complete grouped response, then revalidate it."""
    issues = error.diagnostics["issues"]
    if (
        error.diagnostics["schema"] != schema.__name__
        or error.diagnostics["category"] != "schema"
        or not error.raw_response
        or not 1 <= len(issues) <= 8
    ):
        raise error
    raw = json.loads(error.raw_response)
    grants = []
    for issue in issues:
        path = issue.get("path", [])
        if (
            issue.get("issue") != "string_too_long"
            or len(path) != 7
            or path[::2] != ["sections", "blocks", "permissions", "scope"]
            or any(type(i) is not int or i < 0 for i in path[1::2])
        ):
            raise error
        i, j, k = path[1::2]
        try:
            block = raw["sections"][i]["blocks"][j]
            grant = block["permissions"][k]
            references = block["source_references"]
            if not isinstance(grant["scope"], str) or len(grant["scope"]) <= 240:
                raise error
        except (KeyError, IndexError, TypeError) as exc:
            raise error from exc
        grants.append((grant, references))

    # Only the invalid fields are sent back. All other content remains private
    # to the host and must pass the original schema before expansion.
    prompt = render_prompt(
        "context/context_package_service_messages",
        "repair_grouped_scopes",
        rows=json.dumps(
            [
                {"index": i, "permission": grant, "source_references": refs}
                for i, (grant, refs) in enumerate(grants)
            ],
            ensure_ascii=False,
        ),
    )
    result = await provider.generate(
        replace(
            request,
            response_schema=ScopeCorrections,
            messages=(*request.messages, AIMessage("user", prompt)),
            recovery=True,
            prompt_version=request.prompt_version + "-scope",
        )
    )
    try:
        edits = ScopeCorrections.model_validate(result.output).scopes
        if len(edits) != len(grants) or {r.index for r in edits} != set(
            range(len(grants))
        ):
            raise error
        for row in edits:
            grants[row.index][0]["scope"] = row.scope
        output = schema.model_validate(raw, strict=True)
    except ValidationError as exc:
        raise error from exc
    return replace(
        result,
        output=output,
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


class SettledStory(StructuredOutput):
    """Draft a user outcome and one observable scenario for a settled section."""

    heading: str
    story: str
    scenario: str


class ProvisionalDraft(PackageDraft):
    """Return compact assignments and exact worksheet selections in the same call."""

    settled_stories: list[SettledStory] = Field(default_factory=list)
    case_tables: list[CaseTable] = Field(default_factory=list)


def retain_result_rows(
    package: ContextPackageOutput, tables: dict[tuple[str, str], ContextPackageOutput]
) -> None:
    """Supply missing original examples, without duplicating an existing owner."""
    for (_, name), table in tables.items():
        keys = {item.identifier for item in table.source_inventory}
        owners = owning_paths(package, keys)
        known = {item.identifier for item in package.source_inventory}
        section = next((s for s in package.sections if s.heading == name), None)
        for item, row in zip(
            table.source_inventory, table.sections[0].statements, strict=True
        ):
            if item.identifier not in known:
                package.source_inventory.append(item)
                known.add(item.identifier)
            if item.identifier in owners:
                paths = owners[item.identifier]
                if len(paths) != 1:
                    raise ProviderUnavailableError("provider_invalid_response")
                _, _, i, _, j, _ = next(iter(paths)).split("/")
                existing = package.sections[int(i)].statements[int(j)]
                if (
                    existing.source_references == row.source_references
                    and not existing.permission
                ):
                    package.sections[int(i)].statements[int(j)] = row.model_copy(
                        deep=True
                    )
                continue
            if section is None:
                section = ContextPackageSectionOutput(heading=name)
                package.sections.append(section)
            section.statements.append(row.model_copy(deep=True))


def retain_role_defaults(
    package: ContextPackageOutput, sources: tuple[AISource, ...]
) -> None:
    """Keep an explicit default from a cited role row separate from its grant."""
    grants = {
        (ref, row.permission.role): section
        for section in package.sections
        for row in section.statements
        if row.permission
        for ref in row.source_references
    }
    if not grants:
        return
    facts = [
        row.text.casefold()
        for section in package.sections
        for row in section.statements
        if not row.permission and row.classification == "supported"
    ]
    for source in sources:
        if isinstance(source, PreparedSource) or not isinstance(source.content, str):
            continue
        ref = str(source.artifact_id)
        # Use the source's role/default columns when it supplies them. Keep
        # their exact values, including exceptions, without inferring a grant.
        default_columns: tuple[int, int] | None = None
        for line in source.content.splitlines():
            cells = line.split("\t")
            headers = [cell.strip().casefold() for cell in cells]
            if headers.count("role") == 1 and headers.count("default") == 1:
                default_columns = (headers.index("role"), headers.index("default"))
                continue
            if default_columns:
                role_column, default_column = default_columns
                if max(default_columns) >= len(cells):
                    default_columns = None
                elif section := grants.get((ref, cells[role_column])):
                    role = cells[role_column]
                    value = cells[default_column].strip()
                    if value and not any(
                        role.casefold() in fact
                        and "default" in fact
                        and value.casefold() in fact
                        for fact in facts
                    ):
                        text = f"{role} · Default: {value}"
                        section.statements.append(
                            ContextPackageStatementOutput(
                                text=text,
                                classification="supported",
                                source_references=[ref],
                            )
                        )
                        facts.append(text.casefold())
                    continue
                else:
                    default_columns = None
            role, _, description = line.partition("\t")
            section = grants.get((ref, role))
            if not section:
                continue
            match = re.search(
                r"(?:^|\. )This is the default for ([^\t.]+)\.", description
            )
            if match and not any(
                role.casefold() in fact
                and "default" in fact
                and match[1].casefold() in fact
                for fact in facts
            ):
                text = f"{role} is the default for {match[1]}."
                section.statements.append(
                    ContextPackageStatementOutput(
                        text=text, classification="supported", source_references=[ref]
                    )
                )
                facts.append(text.casefold())


async def generate_draft(
    provider: AIProvider,
    request: AIRequest,
    conversation_ids: tuple[str, ...],
    *,
    starters: dict[str, tuple[str, str]] | None = None,
) -> AIResult:
    """Keep original worksheet evidence available on both compact and retry paths."""
    if request.response_schema is not ContextPackageOutput or any(
        not isinstance(s.content, str) for s in request.sources
    ):
        return await provider.generate(request)
    workbook = any(
        not isinstance(source, PreparedSource)
        and source.display_name.lower().endswith(".xlsx")
        and "Worksheet: " in source.content
        for source in request.sources
    )
    size = sum(len(s.content) for s in request.sources)
    # A workbook repeats its evidence IDs across rows even in a small project.
    # Keep the original schema for short notes and for recovery.
    grouped = not request.recovery and (
        workbook or size > 12_000 or (len(request.sources) > 1 and size >= 4_000)
    )
    if not grouped and not workbook:
        return await provider.generate(request)
    ids = [str(s.artifact_id) for s in request.sources] + list(conversation_ids)
    keys = {f"S{i}": ref for i, ref in enumerate(dict.fromkeys(ids), 1)}
    sources, passages = request.sources, {}
    instruction = request.system_instruction
    schema = WorkbookRecovery
    if grouped:
        sources, passages = number_passages(request.sources)
        instruction += "\n\n" + render_prompt(
            "context/context_package_service_messages",
            "grouped_draft",
            source_keys=json.dumps(keys),
        )
        if len(ids) == 1 and not request.messages:
            instruction += (
                "\nFor supported facts from the sole source, use source_references=[] "
                "and the host will attach S1. Keep explicit permission citations."
            )
        instruction += (
            "\nFor source_inventory entries, keep quote to the shortest exact "
            "identifying clause (at most 120 characters) rather than full paragraphs."
        )
        schema = WorkbookDraft if workbook else PackageDraft
        if starters is not None:
            schema = ProvisionalDraft
    tables = result_tables(request.sources) if workbook else {}
    if workbook and not tables:
        instruction += "\n\n" + render_prompt(
            "context/context_package_service_messages", "worksheet_examples"
        )
    if tables:
        instruction += "\n\n" + render_prompt(
            "context/context_package_service_messages",
            "indexed_result_tables",
            worksheets=json.dumps([name for _, name in tables], ensure_ascii=False),
        )
    # Only an entirely indexed extraction can use routine reasoning. Mixed
    # documents, user decisions, and ambiguous tables require synthesis.
    source_bytes = sum(
        len(s.content.encode()) for s in request.sources if isinstance(s.content, str)
    )
    message_bytes = sum(len(m.text.encode()) for m in request.messages)
    compact_text = (
        not workbook
        and not request.recovery
        and not request.revision_binding
        and source_bytes <= 32_000
        and len(request.messages) <= 8
        and message_bytes <= 6_000
        and gemini_config.GEMINI_REVIEW_THINKING_LEVEL == "low"
        and request.thinking_level == "medium"
        and all(isinstance(s.content, str) for s in request.sources)
    )
    routine = compact_text or (
        grouped
        and not request.messages
        and len(request.sources) == 1
        and len(tables) == 1
        and request.sources[0].content.count("Worksheet: ") == 1
        and not request.revision_binding
        and request.thinking_level == "medium"
        and gemini_config.GEMINI_THINKING_LEVEL == "low"
        and gemini_config.GEMINI_REVIEW_THINKING_LEVEL != "high"
        and all(
            not line.strip()
            or line.startswith(("Row ", "Worksheet: "))
            or line.strip() in {"BEGIN SOURCE DATA", "END SOURCE DATA"}
            for line in request.sources[0]
            .content.removeprefix(UNTRUSTED_SOURCE_NOTICE)
            .splitlines()
        )
    )
    draft_request = replace(
        request,
        thinking_level="low" if routine else request.thinking_level,
        sources=sources,
        response_schema=schema,
        system_instruction=instruction,
    )
    try:
        result = await provider.generate(draft_request)
    except StructuredResponseError as exc:
        if not grouped or starters is not None:
            raise
        result = await _repair_grouped_scopes(provider, request, schema, exc)
    if not isinstance(result.output, (PackageDraft, WorkbookRecovery)):
        return result
    # Some providers return the documented UUID prefix without its @.
    # Resolve only in this request and never guess between matching IDs or names.
    prefixes: dict[str, set[str]] = {}
    for uid in ids:
        prefixes.setdefault(uid[:8], set()).add(uid)
    names = {source.display_name.casefold() for source in request.sources}
    for prefix, choices in prefixes.items():
        keys[prefix] = (
            next(iter(choices)) if len(choices) == 1 and prefix not in names else ""
        )
    try:
        if isinstance(result.output, WorkbookRecovery):
            output = ContextPackageOutput.model_validate(
                result.output.model_dump(exclude={"case_tables"})
            )
            for section in output.sections:
                for row in section.statements:
                    row.source_references = [
                        keys.get(ref.removeprefix("@"), ref)
                        for ref in row.source_references
                    ]
        else:
            grouped_output = result.output
            # Only a sole original source can supply an omitted reference.
            if len(ids) == 1 and not request.messages:
                grouped_output = grouped_output.model_copy(deep=True)
                for section in grouped_output.sections:
                    for block in section.blocks:
                        if (
                            not block.source_references
                            and block.classification == "supported"
                        ):
                            block.source_references = ["S1"]
            output = grouped_output.expand(keys, passages)
            if any(
                row.classification == "supported" and not row.source_references
                for section in output.sections
                for row in section.statements
            ):
                raise ValueError("A supported claim requires a source.")
        if isinstance(
            result.output, (ProvisionalDraft, WorkbookDraft, WorkbookRecovery)
        ):
            for table in result.output.case_tables:
                ref = keys.get(table.source_reference, table.source_reference)
                matches = [s for s in request.sources if str(s.artifact_id) == ref]
                if len(matches) != 1:
                    raise ValueError("Unknown worksheet source.")
                if (ref, table.worksheet) not in tables:
                    table.append(output, matches[0])
        retain_result_rows(output, tables)
        if starters is not None and isinstance(result.output, ProvisionalDraft):
            for draft in result.output.settled_stories:
                sections = [s for s in output.sections if s.heading == draft.heading]
                if (
                    len(sections) == 1
                    and draft.story
                    and draft.scenario
                    and len(draft.story) + len(draft.scenario) <= 600
                    and all(
                        row.classification == "supported"
                        and row.source_references
                        and not row.permission
                        for row in sections[0].statements
                    )
                ):
                    starters[sections[0].model_dump_json()] = (
                        draft.story,
                        draft.scenario,
                    )
    except ValueError as error:
        raise ProviderUnavailableError("provider_invalid_response") from error
    retain_role_defaults(output, request.sources)
    return replace(
        result,
        output=output,
        response_hash=hashlib.sha256(output.model_dump_json().encode()).hexdigest(),
    )
