"""Group identical citations while drafting a long Context package.

Restore individual statements before any checks, repairs, reviews or persistence.
Only the first provider request uses the grouped schema.
"""

import hashlib
import json
import re
from dataclasses import replace
from typing import Literal, Self

from pydantic import Field, StrictInt, model_validator

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import (
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
)
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
    ContextPermission,
    SourceInventoryItem,
    StructuredOutput,
)
from core.v1.services.agents.runtime.structured_response import (
    OutputRule,
    StructuredResponseError,
)
from core.v1.services.context.package_passages import number_passages
from core.v1.services.context.permission_repair import PermissionRepair
from core.v1.services.context.provisional_cases import CaseTable, result_tables
from core.v1.services.context.source_extractors import UNTRUSTED_SOURCE_NOTICE
from core.v1.services.context.source_inventory import PreparedSource, owning_paths
from core.v1.services.telemetry.observations import select_adaptive_request
from utils.v1.errors import ProviderUnavailableError


class StatementGroup(StructuredOutput):
    """Statements within one section that share authority and evidence status."""

    classification: Literal["supported", "assumption", "open_item"]
    source_references: list[str]
    facts: list[str]
    permissions: list[ContextPermission] = Field(
        description=OutputRule.permission_evidence.value
    )

    @model_validator(mode="after")
    def validate_group(self) -> Self:
        """Reject empty groups and grants without supporting evidence."""
        if not self.facts and not self.permissions:
            raise OutputRule.empty_group.error()
        if self.permissions and (
            self.classification != "supported" or not self.source_references
        ):
            raise OutputRule.permission_evidence.error()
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
            raise OutputRule.empty_section.error()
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


def _compact_request(
    provider: AIProvider, request: AIRequest, *, workbook: bool
) -> AIRequest:
    """Compare eligible reasoning levels on the actual outgoing draft schema."""
    mode = gemini_config.GEMINI_CONTEXT_COMPACT_THINKING_LEVEL
    if mode == "inherit":
        return request
    low = replace(request, thinking_level="low")
    if mode == "low":
        return low
    if workbook or gemini_config.GEMINI_REVIEW_THINKING_LEVEL == "low":
        return select_adaptive_request(provider, low, request)
    return select_adaptive_request(provider, request, low)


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
        workbook
        or size > agent_run_config.AIAE_CONTEXT_GROUP_CHARS
        or (
            len(request.sources) > 1
            and size >= agent_run_config.AIAE_CONTEXT_MULTI_GROUP_CHARS
        )
    )
    # Short notes use the full statement schema, but qualify for the same
    # compact first pass as grouped text. Recovery retains design reasoning.
    compact_text = (
        not workbook
        and not request.recovery
        and not request.revision_binding
        and request.thinking_level == "medium"
        and gemini_config.GEMINI_REVIEW_THINKING_LEVEL != "high"
        and len(request.messages) <= agent_run_config.AIAE_CONTEXT_COMPACT_MESSAGES
        and sum(len(m.text.encode()) for m in request.messages)
        <= agent_run_config.AIAE_CONTEXT_COMPACT_MESSAGE_BYTES
        and sum(len(s.content.encode()) for s in request.sources)
        <= agent_run_config.AIAE_CONTEXT_COMPACT_SOURCE_BYTES
    )
    if not grouped and not workbook:
        return await provider.generate(
            _compact_request(provider, request, workbook=False)
            if compact_text
            else request
        )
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
    # Workbooks qualify only for an entirely indexed extraction.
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
        sources=sources,
        response_schema=schema,
        system_instruction=instruction,
    )
    if routine:
        draft_request = _compact_request(provider, draft_request, workbook=workbook)
    try:
        result = await provider.generate(draft_request)
    except StructuredResponseError as exc:
        if not grouped or starters is not None:
            raise
        repair = PermissionRepair.from_error(schema, exc)
        if repair is None:
            raise
        result = await repair.apply(provider, request, aliases=keys)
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
