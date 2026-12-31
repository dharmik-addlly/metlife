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
from core.v1.services.data_design.evidence import compact_mapping_sources
from core.v1.services.data_design.prompt_scope import design_writer_context
from core.v1.services.data_design.rendering import (
    DataDesignRenderer,
    DataDesignValidationError,
)
from core.v1.services.data_design.schemas import DataSource, DataSourceCatalog
from core.v1.services.data_design.tabular_evidence import (
    catalog_sample,
    compact_csv_sample,
)
from core.v1.services.requirements.baseline_contract import pack_review_scenarios

_LABEL = "@artifact-"
_BARE_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)


class AuthorityUpdate(StructuredOutput):
    """Identify the artifact and quote authorizing one source's creation."""

    source_id: str
    creation_authority: str = Field(min_length=20, max_length=1000)
    artifact_id: UUID


class ReferenceUpdate(StructuredOutput):
    """Replace one invalid bare artifact ID without editing the associated claim."""

    number: int = Field(ge=1)
    artifact_id: UUID


class AuthorityRevision(StructuredOutput):
    """Supply corrected quotes and any independently flagged artifact IDs."""

    updates: list[AuthorityUpdate] = Field(min_length=1)
    references: list[ReferenceUpdate] = Field(default_factory=list)


class CatalogRevision(StructuredOutput):
    """Return complete source rows for replacement or addition."""

    sources: list[DataSource] = Field(min_length=1)


class CatalogPreflightError(DataDesignValidationError):
    """Carry only the affected source IDs and explicitly requested additions."""

    def __init__(self, issues: list[str], targets: set[str], append: bool) -> None:
        """Store preflight validation errors along with editable source targets."""
        super().__init__("\n".join(issues))
        self.targets = targets
        self.append = append


def _catalog_obligations(sources: tuple[AISource, ...]) -> dict[str, str]:
    """Locate explicit operational inputs in approved rules, excluding example text."""
    baselines = [s.content for s in sources if s.category == "requirement_baseline"]
    if len(baselines) != 1 or not isinstance(baselines[0], str):
        return {}
    baseline = baselines[0]
    if not baseline.startswith("# Requirement Story Baseline\n"):
        return {}
    obligations = {}
    for section in re.split(r"(?m)^## (?=REQ-\d+ · )", baseline)[1:]:
        owner = section.partition(" · ")[0]
        for rule in re.findall(
            r"(?m)^- \*\*(?:Business Rule|Data|Identity Security) "
            r"\(specified\):\*\* (.+)$",
            section.partition("### Acceptance scenarios")[0],
        ):
            if re.search(
                r"\b(?:fill|load|read|select|retrieve|use) (?:an? |the )?"
                r"approved (?:email |wording )?templates?\b",
                rule,
                re.I,
            ):
                obligations.setdefault("template", owner)
            if re.search(
                r"\breviews?\b.*\bseparately authori[sz]ed and assigned\b",
                rule,
                re.I,
            ):
                obligations.setdefault("authorization", owner)
            if re.search(r"\b(?:users?|roles?)\b", rule, re.I) and re.search(
                r"\b(?:global|pilot|shared) test settings\b", rule, re.I
            ):
                obligations.setdefault("settings", owner)
    return obligations


def _source_terms(source: DataSource) -> str:
    """Use only the record identity and field names to classify its scope."""
    names = [source.name, source.object_name or "", *(f.name for f in source.fields)]
    return re.sub(r"[_-]+", " ", " ".join(names)).casefold()


def _has_review_authority(source: DataSource) -> bool:
    """Require the decision and its authority on the same field or gap."""
    for text in [
        source.name,
        *source.gaps,
        *(f"{field.name} {field.business_meaning}" for field in source.fields),
    ]:
        text = re.sub(r"[_-]+", " ", text).casefold()
        if re.search(r"\b(?:review\w*|decid\w*|decision)\b", text) and re.search(
            r"\b(?:authori[sz]\w*|permissions?|grants?|entitlements?)\b", text
        ):
            return True
    return False


def validate_catalog_preflight(
    catalog: DataSourceCatalog, evidence: tuple[AISource, ...]
) -> None:
    """Route recognizable missing inputs into one scoped edit before review."""
    obligations = _catalog_obligations(evidence)
    if not obligations:
        return
    issues = []
    targets = set()
    append = False
    terms = {s.source_id: _source_terms(s) for s in catalog.sources}
    if "template" in obligations:
        gaps = [
            *catalog.unresolved_questions,
            *(g for s in catalog.sources for g in s.gaps),
        ]
        if not any(
            re.search(r"\btemplates?\b", text, re.I)
            for text in [
                *gaps,
                *(
                    terms[s.source_id]
                    for s in catalog.sources
                    if s.direction == "reference"
                ),
            ]
        ):
            issues.append(
                f"{obligations['template']} reads approved templates. Identify the "
                "reference source or record its missing content and access as a gap. "
                "Check the supplied evidence before claiming availability."
            )
            append = True
    # Only narrow an edit to a single recognizable application-owned staff store.
    staff = [
        s
        for s in catalog.sources
        if s.origin == "application_created"
        and re.search(r"\b(?:staff|user|users|account|accounts)\b", terms[s.source_id])
        and re.search(r"\broles?\b", terms[s.source_id])
    ]
    if len(staff) == 1:
        row = staff[0]
        if "settings" in obligations and re.search(
            r"\btest (?:settings?|mode|clock)\b", terms[row.source_id]
        ):
            issues.append(
                f"{obligations['settings']} distinguishes shared test settings from "
                f"user access. Check {row.source_id} and separate the two record "
                "scopes unless a supplied schema combines them."
            )
            targets.add(row.source_id)
            append = True
        if "authorization" in obligations and not any(
            _has_review_authority(s) for s in catalog.sources
        ):
            issues.append(
                f"{obligations['authorization']} requires separate authorization "
                f"and assignment. Identify the review authorization input for "
                f"{row.source_id} or record the evidenced gap."
            )
            targets.add(row.source_id)
    if issues:
        raise CatalogPreflightError(issues, targets, append)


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


def compact_catalog_sources(
    sources: tuple[AISource, ...], *, profile_samples: bool = False
) -> tuple[AISource, ...]:
    """Share repeated labels and use profiles only on eligible initial drafts."""
    approved = [
        s for s in sources if s.category in {"context_package", "requirement_baseline"}
    ]
    if (
        profile_samples
        and len(approved) == 2
        and approved[0].category != approved[1].category
        and all(
            isinstance(s.content, str)
            and s.content
            and "decision_required" not in s.content
            and "**Open item:**" not in s.content
            for s in approved
        )
    ):
        evidence = tuple(s.content for s in approved)
        sources = tuple(catalog_sample(s, evidence) for s in sources)
    return tuple(
        pack_review_scenarios(compact_csv_sample(source))
        for source in compact_mapping_sources(sources)
    )


def _citation_key(request: AIRequest) -> tuple[dict[str, str], AIMessage | None]:
    """Bind short references to the exact ordered artifact IDs in this request."""
    # Uploaded text and recorded decisions can contain literal marker strings.
    # Keep full citations when a label could change their meaning.
    if any(
        _LABEL in s.display_name or isinstance(s.content, str) and _LABEL in s.content
        for s in request.sources
    ) or any(m.decision_records and _LABEL in m.text for m in request.messages):
        return {}, None
    labels = {
        f"{_LABEL}{index}": str(source.artifact_id)
        for index, source in enumerate(request.sources, 1)
    }
    prompt = render_prompt(
        "data_design/generation_messages",
        "catalog_citations",
        labels=json.dumps(labels, separators=(",", ":")),
    )
    return labels, AIMessage(role="user", text=prompt)


def catalog_draft_request(request: AIRequest) -> AIRequest:
    """Offer a compact citation key only while drafting a new catalog."""
    if not request.sources:
        return request
    _, key = _citation_key(request)
    if key is None or key in request.messages:
        return request
    sources = compact_catalog_sources(
        request.sources, profile_samples=not request.recovery
    )
    if not request.recovery:
        sources = design_writer_context(request.sources, sources, stage="sources")
    return replace(
        request,
        sources=sources,
        messages=(*request.messages, key),
    )


def restore_catalog_references(result: AIResult, request: AIRequest) -> AIResult:
    """Expand only complete labels from the current key before validation and review."""
    catalog = result.output
    if (
        not isinstance(catalog, DataSourceCatalog)
        or _LABEL not in catalog.model_dump_json()
    ):
        return result
    labels, key = _citation_key(request)
    if key is None:
        return result
    if key not in request.messages:
        raise DataDesignValidationError("Cite only the supplied artifact IDs.")
    output = catalog.model_copy(deep=True)
    for source in output.sources:
        for item in (source, *source.fields):
            item.source_references = [
                labels.get(ref, ref) for ref in item.source_references
            ]
    if _LABEL in output.model_dump_json():
        raise DataDesignValidationError(
            "Use only complete supplied citation labels in source_references."
        )
    return _merged(result, catalog, output.sources)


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
    # Fix bare IDs during an already necessary quote repair. Compound citations
    # and filename mismatches need the normal, jointly reviewed catalog patch.
    catalog = catalog.model_copy(deep=True)
    supplied = {s.artifact_id for s in request.sources}
    known = {str(s.artifact_id) for s in evidence}
    targets = []
    references = []
    for source in catalog.sources:
        for item in (source, *source.fields):
            for index, ref in enumerate(item.source_references):
                if ref.lower() in known or not _BARE_ID.fullmatch(ref):
                    continue
                targets.append((item.source_references, index))
                references.append(
                    dict(
                        number=len(targets),
                        source_id=source.source_id,
                        source=source.name,
                        field=None if item is source else item.name,
                        invalid_id=ref,
                    )
                )
    rows = [
        dict(source_id=s.source_id, name=s.name, fields=[f.name for f in s.fields])
        for s in catalog.sources
        if s.source_id in issues
    ]
    prompt = render_prompt(
        "data_design/generation_messages",
        "catalog_authority",
        rows=json.dumps(rows, ensure_ascii=False, separators=(",", ":")),
        references=json.dumps(references, ensure_ascii=False, separators=(",", ":")),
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
        revision = AuthorityRevision.model_validate(response.output)
    except ValidationError as exc:
        raise DataDesignValidationError(
            "Return valid creation quotes and artifact IDs."
        ) from exc
    by_id = {u.source_id: u for u in revision.updates}
    if len(by_id) != len(revision.updates) or by_id.keys() != issues.keys():
        raise DataDesignValidationError(
            "Correct each flagged creation quote exactly once."
        )
    replacements = {r.number: r.artifact_id for r in revision.references}
    # Keep the invalid IDs for the ordinary validation path on incomplete,
    # duplicate, out-of-scope or ungrounded edits. Never accept a partial patch.
    if (
        len(replacements) == len(revision.references) == len(targets)
        and replacements.keys() == set(range(1, len(targets) + 1))
        and all(key in supplied and str(key) in known for key in replacements.values())
    ):
        for number, (refs, index) in enumerate(targets, 1):
            refs[index] = str(replacements[number])
    sources = []
    for row in catalog.sources:
        update = by_id.get(row.source_id)
        if update:
            quote = " ".join(update.creation_authority.split())
            if (
                not quote
                or update.artifact_id not in supplied
                or not any(
                    s.artifact_id == update.artifact_id
                    and isinstance(s.content, str)
                    and quote in " ".join(s.content.split())
                    for s in evidence
                )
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
        if isinstance(error, CatalogPreflightError) and isinstance(
            output, DataSourceCatalog
        ):
            return cls(output, error.targets, error.append)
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
