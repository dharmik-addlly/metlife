"""Bind evidence corrections to the rejected rows of a single Context draft.

Select sources by index first and request complete replacements only for
unresolved statements. Keep row identity and authorized evidence local.
"""

import json
from collections import Counter
from dataclasses import replace

from pydantic import StrictInt

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageStatementOutput,
    SourceInventoryItem,
    StructuredOutput,
)
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    recover_corrections,
)
from core.v1.services.context.prompt_budget import require_message_budget
from core.v1.services.context.source_inventory import (
    InvalidInventoryEvidence,
    validate_inventory,
)


class CitationCorrection(StructuredOutput):
    """Select only the evidence for one rejected statement."""

    path: str
    sources: list[StrictInt]


class CitationCorrections(StructuredOutput):
    """Citations for the subset of claims supported by the supplied evidence."""

    corrections: list[CitationCorrection]


class StatementCorrection(StructuredOutput):
    """Reconsider a claim or its rule binding at its original location."""

    path: str
    statement: ContextPackageStatementOutput
    need: SourceInventoryItem | None = None


class StatementCorrections(StructuredOutput):
    """Scoped replacements when changing references alone is insufficient."""

    corrections: list[StatementCorrection]


def repair_request(
    request: AIRequest,
    package: ContextPackageOutput,
    targets: dict[str, tuple[int, int]],
    evidence: list[str],
    *,
    statements: bool,
    findings: str,
) -> AIRequest:
    """Keep paths stable even when the retry contains just one remaining row."""
    rows = {
        path: dict(
            heading=package.sections[i].heading,
            **package.sections[i].statements[j].model_dump(exclude={"permission"}),
        )
        for path, (i, j) in targets.items()
    }
    payload = json.dumps(
        dict(evidence=evidence, rows=rows), ensure_ascii=False, separators=(",", ":")
    )
    messages = (*request.messages, AIMessage("user", payload + "\n" + findings))
    require_message_budget(messages, gemini_config.GEMINI_MAX_GROUNDING_BYTES)
    instruction = (
        render_prompt("context/package_revision_messages", "repair_statements")
        if statements
        else render_prompt("context/package_revision_messages", "repair_citations")
    )
    return replace(
        request,
        messages=messages,
        system_instruction=load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT)
        + "\n\n"
        + instruction,
        response_schema=StatementCorrections if statements else CitationCorrections,
        prompt_version=request.prompt_version
        + ("-statement-fields-v1" if statements else "-citation-fields-v1"),
        recovery=True,
    )


def partial_corrections(
    error: StructuredResponseError,
    schema: type[CitationCorrections] | type[StatementCorrections],
) -> list[CitationCorrection | StatementCorrection]:
    """Share strict recovery and duplicate checks with artifact review."""
    partial = recover_corrections(error, schema, "path")
    return partial.corrections if partial else []


def apply_corrections(
    package: ContextPackageOutput,
    targets: dict[str, tuple[int, int]],
    evidence: list[str],
    edits: list[CitationCorrection | StatementCorrection],
    request: AIRequest,
) -> ContextPackageOutput:
    """Never bind a duplicate path, an unknown source or a different row's proof."""
    candidate = package.model_copy(deep=True)
    counts = Counter(edit.path for edit in edits)
    for edit in edits:
        if edit.path not in targets or counts[edit.path] != 1:
            continue
        i, j = targets[edit.path]
        rows = candidate.sections[i].statements
        if isinstance(edit, CitationCorrection):
            if not edit.sources or any(
                k < 0 or k >= len(evidence) for k in edit.sources
            ):
                continue
            rows[j].source_references = [
                evidence[k] for k in dict.fromkeys(edit.sources)
            ]
            continue
        if need := edit.need:
            grant = edit.statement.permission
            if (
                not grant
                or need.kind != "need"
                or need.identifier != grant.rule_id
                or need.source_reference not in edit.statement.source_references
            ):
                continue
            try:
                validate_inventory(request.sources, [need])
            except InvalidInventoryEvidence:
                continue
            if need not in candidate.source_inventory:
                candidate.source_inventory.append(need)
        rows[j] = edit.statement
    return candidate
