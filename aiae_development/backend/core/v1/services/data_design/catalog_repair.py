"""Scoped corrections to an unapproved source inventory before full validation.

Resolve invalid authority quotes and apply edits to identified sources
before sending the assembled catalog for independent review.
"""

import hashlib
import json
import re
from dataclasses import dataclass, replace
from uuid import UUID

from pydantic import Field, ValidationError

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
)
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.data_design.rendering import (
    DataDesignRenderer,
    DataDesignValidationError,
)
from core.v1.services.data_design.schemas import DataSource, DataSourceCatalog


class AuthorityUpdate(StructuredOutput):
    """Identify the artifact and quote authorizing one source's creation."""

    source_id: str
    creation_authority: str = Field(min_length=20, max_length=1000)
    artifact_id: UUID


class AuthorityRevision(StructuredOutput):
    """Supply corrected quotes for the sources flagged by validation."""

    updates: list[AuthorityUpdate] = Field(min_length=1)


class CatalogRevision(StructuredOutput):
    """Return complete source rows for replacement or addition."""

    sources: list[DataSource] = Field(min_length=1)


def _merged(
    result: AIResult, catalog: DataSourceCatalog, sources: list[DataSource]
) -> AIResult:
    """Attach the assembled catalog and its content hash to the model response."""
    output = catalog.model_copy(update={"sources": sources})
    return replace(
        result,
        output=output,
        response_hash=hashlib.sha256(output.model_dump_json().encode()).hexdigest(),
    )


async def repair_authorities(
    provider: AIProvider,
    request: AIRequest,
    result: AIResult,
    evidence: tuple[AISource, ...],
) -> AIResult:
    """Keep bad quotes out of the expensive quality review and any saved draft."""
    catalog = result.output
    issues = DataDesignRenderer.invalid_authorities(catalog, evidence)
    if not issues:
        return result
    rows = [
        dict(source_id=s.source_id, name=s.name, fields=[f.name for f in s.fields])
        for s in catalog.sources
        if s.source_id in issues
    ]
    prompt = render_prompt(
        "data_design/generation_messages",
        "catalog_authority",
        rows=json.dumps(rows, ensure_ascii=False),
    )
    response = await provider.generate(
        replace(
            request,
            system_instruction=load_agent_prompt(
                AgentPromptName.SHARED_EVIDENCE_CONTRACT
            ),
            messages=(*request.messages, AIMessage(role="user", text=prompt)),
            response_schema=AuthorityRevision,
            recovery=True,
            thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
        )
    )
    try:
        updates = AuthorityRevision.model_validate(response.output).updates
    except ValidationError as exc:
        raise DataDesignValidationError(
            "Return valid creation quotes and artifact IDs."
        ) from exc
    by_id = {u.source_id: u for u in updates}
    if len(by_id) != len(updates) or by_id.keys() != issues.keys():
        raise DataDesignValidationError(
            "Correct each flagged creation quote exactly once."
        )
    sources = []
    for row in catalog.sources:
        update = by_id.get(row.source_id)
        if update:
            quote = " ".join(update.creation_authority.split())
            if not quote or not any(
                s.artifact_id == update.artifact_id
                and isinstance(s.content, str)
                and quote in " ".join(s.content.split())
                for s in request.sources
            ):
                raise DataDesignValidationError(issues[row.source_id])
            refs = list(row.source_references)
            if not any(str(update.artifact_id) in ref for ref in refs):
                refs.append(str(update.artifact_id))
            row = row.model_copy(
                update=dict(
                    creation_authority=update.creation_authority, source_references=refs
                )
            )
        sources.append(row)
    return _merged(response, catalog, sources)


def _source_id(location: str, catalog: DataSourceCatalog) -> str | None:
    """Resolve a source ID or a row position in the reviewed catalog."""
    path = location.removeprefix("$.")
    match = re.match(
        r"^(?:/sources/(\d{1,6})|sources\[(\d{1,6})\]|sources\[source_id=(SRC-\d{3})\]|(SRC-\d{3}))(?=$|[./])",
        path,
    )
    if not match:
        return None
    pointer, index, key, direct = match.groups()
    if key or direct:
        return key or direct
    number = int(pointer or index)
    return catalog.sources[number].source_id if number < len(catalog.sources) else None


@dataclass
class CatalogRepair:
    """Limit catalog edits to named sources and explicitly missing rows."""

    draft: DataSourceCatalog
    targets: set[str]
    append: bool

    @classmethod
    def with_invalid_references(
        cls, error: Exception, output: object, evidence: tuple[AISource, ...]
    ) -> CatalogRepair | None:
        """Combine bad citations and missing rows without relaxing either check."""
        if not isinstance(output, DataSourceCatalog):
            return None
        patch = cls.from_failure(error, output)
        if patch is None and isinstance(error, QualityReviewError):
            return None
        invalid = set()
        for source in output.sources:
            single = output.model_copy(update={"sources": [source]})
            try:
                DataDesignRenderer.reference_ids(single, evidence)
            except DataDesignValidationError:
                invalid.add(source.source_id)
        if not invalid:
            return None
        if patch is None:
            return cls(output, invalid, False)
        return replace(patch, targets=patch.targets | invalid)

    @classmethod
    def from_failure(cls, error: Exception, output: object) -> CatalogRepair | None:
        """Scope a repair only when all findings resolve and decisions agree."""
        if not isinstance(error, QualityReviewError) or not isinstance(
            output, DataSourceCatalog
        ):
            return None
        review = error.review
        if any(c.status != "consistent" for c in review.decision_checks):
            return None
        failed = [c for c in review.coverage if c.status != "covered"]
        additions = {
            c.candidate_location
            for c in failed
            if c.status == "missing" and c.candidate_location in {"sources", "/sources"}
        }
        locations = {f.location for f in review.findings} | {
            c.candidate_location for c in failed
        }
        if not locations or any(
            c.status != "missing" and c.candidate_location in additions for c in failed
        ):
            return None
        targets = set()
        existing = {s.source_id for s in output.sources}
        for loc in locations - ({"sources", "/sources"} if additions else set()):
            key = _source_id(loc, output)
            if (
                key is None
                or key not in existing
                or set(re.findall(r"\bSRC-\d{3}\b", loc)) - {key}
            ):
                return None
            targets.add(key)
        return cls(output, targets, bool(additions))

    async def revise(
        self, provider: AIProvider, request: AIRequest, detail: str
    ) -> AIResult:
        """Reject duplicate, unrelated or unchanged edits before merging source rows."""
        existing = {s.source_id: s for s in self.draft.sources}
        prompt = render_prompt(
            "data_design/generation_messages",
            "catalog_patch",
            existing=json.dumps(
                {k: s.name for k, s in existing.items()}, ensure_ascii=False
            ),
            append=str(self.append),
            rows=json.dumps(
                [s.model_dump() for k, s in existing.items() if k in self.targets],
                ensure_ascii=False,
            ),
            detail=detail,
        )
        response = await provider.generate(
            replace(
                request,
                response_schema=CatalogRevision,
                recovery=True,
                messages=(*request.messages, AIMessage(role="user", text=prompt)),
            )
        )
        try:
            rows = CatalogRevision.model_validate(response.output).sources
        except ValidationError as exc:
            raise DataDesignValidationError(
                "Return complete updated source rows."
            ) from exc
        edits = {s.source_id: s for s in rows}
        if (
            len(edits) != len(rows)
            or edits.keys() & existing.keys() != self.targets
            or bool(edits.keys() - existing.keys()) != self.append
            or existing | edits == existing
        ):
            raise DataDesignValidationError(
                "Only correct the requested sources and approved additions."
            )
        return _merged(response, self.draft, list((existing | edits).values()))
