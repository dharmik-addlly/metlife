"""Group identical citations while drafting a multi-document Context package.

Restore individual statements before any checks, repairs, reviews or persistence.
Only the first provider request uses the grouped schema.
"""

import hashlib
import json
from dataclasses import replace
from typing import Literal, Self

from pydantic import Field, ValidationError, model_validator

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIProvider, AIRequest, AIResult
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPermission,
    StructuredOutput,
)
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
    blocks: list[StatementGroup] = Field(min_length=1)


class PackageDraft(StructuredOutput):
    """Represent the provider response before expanding its evidence keys."""

    sections: list[DraftSection] = Field(min_length=1)

    def expand(self, keys: dict[str, str]) -> ContextPackageOutput:
        """Restore IDs before validation, persistence and independent review."""
        sections = []
        for section in self.sections:
            rows = []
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
        return ContextPackageOutput.model_validate({"sections": sections})


async def generate_draft(
    provider: AIProvider, request: AIRequest, conversation_ids: tuple[str, ...]
) -> AIResult:
    """Only group large multi-document first drafts. Keep the ordinary retry schema."""
    if (
        request.response_schema is not ContextPackageOutput
        or request.recovery
        or len(request.sources) < 2
        or any(not isinstance(s.content, str) for s in request.sources)
        or sum(len(s.content) for s in request.sources) <= 12_000
    ):
        return await provider.generate(request)
    ids = [str(s.artifact_id) for s in request.sources] + list(conversation_ids)
    keys = {f"S{i}": ref for i, ref in enumerate(dict.fromkeys(ids), 1)}
    instruction = render_prompt(
        "context/context_package_service_messages",
        "grouped_draft",
        source_keys=json.dumps(keys),
    )
    result = await provider.generate(
        replace(
            request,
            response_schema=PackageDraft,
            system_instruction=request.system_instruction + "\n\n" + instruction,
        )
    )
    if not isinstance(result.output, PackageDraft):
        return result
    try:
        output = result.output.expand(keys)
    except ValidationError as error:
        raise ProviderUnavailableError("provider_invalid_response") from error
    return replace(
        result,
        output=output,
        response_hash=hashlib.sha256(output.model_dump_json().encode()).hexdigest(),
    )
