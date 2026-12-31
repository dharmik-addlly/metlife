"""Check mapping coverage and feasibility.

Use verified evidence per group and retain a separate check for shared dependencies.
"""

import hashlib
import json
import logging
import re
from dataclasses import replace
from functools import partial
from itertools import batched
from uuid import UUID

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.prompts.loader import artifact_review_prompt
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    request_digest,
)
from core.v1.services.agents.runtime.evidence_scope import draft_sources
from core.v1.services.agents.runtime.quality_review import (
    ARTIFACT_REVIEW_VERSION,
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.data_design.evidence import (
    DataDesignEvidence,
    EvidenceItem,
    compact_flow_sources,
)
from core.v1.services.data_design.group_receipts import record_review
from core.v1.services.data_design.mapping_repair import (
    mapping_group_sources,
    mapping_review_rows,
    mapping_scope,
    slice_fields,
)
from core.v1.services.data_design.schemas import (
    DataSourceCatalog,
    MappingFeasibilityDesign,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json

logger = logging.getLogger(__name__)


def mapping_review_binding(
    request: AIRequest,
    evidence: DataDesignEvidence,
    provider: AIProvider,
    required: set[str],
) -> str:
    """Identify the immutable evidence and independent review contract."""
    sources = tuple(
        s
        for s in request.sources
        if not evidence.prior or s.artifact_id != evidence.prior.artifact_id
    )
    objects = [
        *evidence.inputs,
        *(evidence.raw_context.object_identities if evidence.raw_context else ()),
    ]
    return request_digest(
        replace(
            request,
            sources=sources,
            messages=evidence.decision_messages,
            # The prior output has its own receipt; hash only governing inputs here.
            evidence_selection=None,
            revision_binding=None,
            owner_patch_target=None,
            response_schema=ArtifactQualityReview,
        ),
        provider,
        policy=("field-mapping-review-v1", ARTIFACT_REVIEW_VERSION),
        system_version=str(evidence.system_version_id),
        objects=[
            (str(i.artifact_id), str(i.object_id), i.checksum_sha256) for i in objects
        ],
        answers=evidence.catalog_answers,
        requirements=sorted(required),
        review_model=gemini_config.GEMINI_REVIEW_MODEL,
        review_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        candidate_schema=MappingFeasibilityDesign.model_json_schema(),
        review_prompts=[
            artifact_review_prompt("MappingFeasibilityDesign"),
            render_prompt(
                "data_design/generation_messages", "data_mapping_review_focus"
            ),
            render_prompt(
                "data_design/generation_messages", "mapping_patch_review", owners=""
            ),
            render_prompt("data_design/generation_messages", "mapping_consistency"),
            render_prompt(
                "data_design/generation_messages", "mapping_inventory", inventory=""
            ),
            render_prompt(
                "shared/quality_review_messages", "resolve_candidate_sources"
            ),
            render_prompt("shared/quality_review_messages", "candidate_locations"),
        ],
    )


async def verified_mapping(
    storage: ArtifactStorage, prior: EvidenceItem, binding: str
) -> bool:
    """Only trust a completed review of the exact object loaded for editing."""
    content = prior.source.content
    if (
        not isinstance(content, str)
        or hashlib.sha256(content.encode()).hexdigest() != prior.checksum_sha256
    ):
        return False
    try:
        receipt = await read_json(
            storage, f"data-design/mapping-review/{prior.artifact_id}.json", 1024
        )
    except Exception:
        logger.warning("Could not load the prior field mapping review", exc_info=True)
        return False
    return receipt == {"context": binding, "checksum": prior.checksum_sha256}


async def record_mapping_review(
    storage: ArtifactStorage, artifact_id: UUID, binding: str, checksum: str
) -> None:
    """Save a completed review against its mapping revision and evidence binding."""
    try:
        await save_json(
            storage,
            f"data-design/mapping-review/{artifact_id}.json",
            {"context": binding, "checksum": checksum},
        )
    except Exception:
        logger.warning(
            "Could not retain the completed field mapping review", exc_info=True
        )


def _binding_consumers(prior: MappingFeasibilityDesign, target: str) -> set[str] | None:
    """Follow explicit mapping references and shared source or target fields."""
    ids = {r.mapping_id for r in prior.mappings}
    if len(ids) != len(prior.mappings):
        return None
    shared = {}
    links = {}
    for row in prior.mappings:
        rules = f"{row.transformation} {row.null_handling}"
        refs = set(re.findall(r"\bMAP-[0-9]{3}\b", rules))
        if refs - ids or (
            not refs and re.search(r"\b(join|joins|lookup|look up)\b", rules, re.I)
        ):
            return None
        keys = [
            ("source", row.source_id, row.source_field),
            ("target", row.target_entity_id, row.target_field),
        ]
        for key in keys:
            refs.add(shared.setdefault(key, row.mapping_id))
        for owner in refs - {row.mapping_id}:
            links.setdefault(owner, set()).add(row.mapping_id)
            links.setdefault(row.mapping_id, set()).add(owner)
    affected = {target}
    pending = [target]
    while pending:
        neighbors = links.get(pending.pop(), set()) - affected
        affected.update(neighbors)
        pending.extend(neighbors)
    return affected


def selected_mapping_scope(
    prior: MappingFeasibilityDesign,
    target: str,
    request: AIRequest,
    catalog: DataSourceCatalog,
    required: set[str],
) -> tuple[AIRequest, set[str], dict[str, set[int]]] | None:
    """Retain all consumers of an isolated binding and their prerequisite stories."""
    row = next((m for m in prior.mappings if m.mapping_id == target), None)
    if (
        not row
        or prior.unmapped_fields
        or any(not m.requirement_ids for m in prior.mappings)
    ):
        return None
    affected = _binding_consumers(prior, target)
    if affected is None:
        return None
    owners = {
        req
        for m in prior.mappings
        if m.mapping_id in affected
        for req in m.requirement_ids
    }
    owners.update(
        f.requirement_id
        for f in prior.feature_feasibility
        if affected.intersection(f.mapping_ids)
    )
    if not owners <= required:
        return None
    owners, sources = mapping_scope(request.sources, owners, required)
    if not owners < required:
        return None
    rows = mapping_review_rows(prior, owners)
    projected = scoped_request(replace(request, sources=sources), catalog, prior, rows)
    return projected, owners, rows


def local_mapping_edit(
    prior: MappingFeasibilityDesign, current: MappingFeasibilityDesign, target: str
) -> bool:
    """Allow only the selected transformation or null rule to use prior verdicts."""
    changed = next((m for m in current.mappings if m.mapping_id == target), None)
    if not changed or current == prior:
        return False
    if _binding_consumers(prior, target) != _binding_consumers(current, target):
        return False
    expected = [
        m.model_copy(
            update={
                "transformation": changed.transformation,
                "null_handling": changed.null_handling,
            }
        )
        if m.mapping_id == target
        else m
        for m in prior.mappings
    ]
    return prior.model_copy(update={"mappings": expected}) == current


def review_groups(
    output: MappingFeasibilityDesign, required: set[str]
) -> list[set[str]]:
    """Assign each verdict once, keeping requirements on the same entity together."""
    remaining = set(required)
    groups = []
    for entity in output.target_entities:
        linked = {
            key
            for row in output.mappings
            if row.target_entity_id == entity.entity_id
            for key in row.requirement_ids
        } & remaining
        if linked:
            groups.extend(
                set(chunk) for chunk in batched(sorted(linked), 4, strict=False)
            )
            remaining -= linked
    if remaining:
        groups.append(remaining)
    return groups


def can_review_groups(
    request: AIRequest,
    catalog: DataSourceCatalog,
    output: MappingFeasibilityDesign,
    required: set[str],
) -> bool:
    """Mixed inputs need complete binding ownership before a local verdict is safe."""
    if all(s.origin == "application_created" for s in catalog.sources):
        return True
    if (
        catalog.unresolved_questions
        or output.unresolved_questions
        or output.unmapped_fields
        or any(not s.fields for s in catalog.sources)
        or any(not row.requirement_ids for row in output.mappings)
    ):
        return False
    fields = {(s.source_id, f.name) for s in catalog.sources for f in s.fields}
    bindings = {(m.source_id, m.source_field) for m in output.mappings}
    owners = {key for row in output.mappings for key in row.requirement_ids}
    if (
        fields != bindings
        or owners != required
        or any(not row.mapping_ids for row in output.feature_feasibility)
    ):
        return False
    # Replaying the same stories in every local review adds requests and input
    # without reducing the critical path. Keep a single complete review instead.
    for group in review_groups(output, required):
        _, sources = mapping_scope(request.sources, group, required, propagate=False)
        if sources is request.sources:
            return False
        baseline = next(s for s in sources if s.category == "requirement_baseline")
        if any(key in baseline.content for key in required - group):
            return False
    return True


def scoped_request(
    request: AIRequest,
    catalog: DataSourceCatalog,
    output: MappingFeasibilityDesign,
    rows: dict[str, set[int]],
) -> AIRequest:
    """Limit the catalog to the cited fields, retaining shared context and decisions."""
    selected = [output.mappings[i] for i in rows["mappings"]]
    if output.unmapped_fields:
        return request
    fields = frozenset((m.source_id, m.source_field) for m in selected)
    if not fields:
        return request
    source = slice_fields(catalog, fields)
    sources = tuple(
        sorted(
            (
                replace(s, content=source.model_dump_json(), cacheable=False)
                if s.category == "data_source_catalog"
                else s
                for s in request.sources
            ),
            key=lambda s: not s.cacheable,
        )
    )
    sources = draft_sources(
        sources,
        {"context_package", "data_source_catalog"},
        originals=sources,
    )
    # The rationale describes the whole design. A masked entity must not be
    # mistaken for a missing one, or its fields used as evidence for this group.
    inventory = {
        "catalog": [[s.source_id, s.name] for s in catalog.sources],
        "entities": [[e.entity_id, e.name] for e in output.target_entities],
    }
    # Slicing by the candidate's own links can hide the field whose link is
    # missing. Offer names only, never sample values or unreviewed bindings.
    # Leave large catalogs to the shared pass with the full evidence.
    omitted = [
        [src.source_id, names]
        for src in catalog.sources
        if (
            names := [
                field.name
                for field in src.fields
                if (src.source_id, field.name) not in fields
            ]
        )
    ]
    if omitted and len(json.dumps(omitted, ensure_ascii=False).encode()) <= 4096:
        inventory["other_source_fields"] = omitted
    message = render_prompt(
        "data_design/generation_messages",
        "mapping_inventory",
        inventory=json.dumps(inventory, ensure_ascii=False, separators=(",", ":")),
    )
    return replace(
        request,
        sources=compact_flow_sources(sources, index_citations=True),
        messages=(*request.messages, AIMessage("user", message)),
    )


async def review_mapping(
    provider: AIProvider,
    request: AIRequest,
    output: MappingFeasibilityDesign,
    *,
    catalog: DataSourceCatalog,
    group_history: list[dict] | None = None,
    **options: str | bool | set[str] | ArtifactStorage | None,
) -> AIResult:
    """Gate publication on every local verdict and a separate consistency pass."""
    required = options["required_coverage_ids"]
    groups = review_groups(output, required)
    if (
        len(groups) < 2
        or output.unmapped_fields
        or any(not m.requirement_ids for m in output.mappings)
    ):
        result = await review_artifact(provider, request, output, **options)
        record_review(group_history, request, result, required)
        return result

    async def check(owners: set[str] | None) -> AIResult | QualityReviewError:
        """Review one requirement group or check consistency across all mappings."""
        scope = options.copy()
        evidence = request
        candidate = output
        if owners is None:
            scope.update(
                required_coverage_ids=set(),
                focus=render_prompt(
                    "data_design/generation_messages", "mapping_consistency"
                ),
            )
        else:
            rows = {
                "mappings": {
                    i
                    for i, m in enumerate(output.mappings)
                    if owners.intersection(m.requirement_ids)
                },
                "feature_feasibility": {
                    i
                    for i, f in enumerate(output.feature_feasibility)
                    if f.requirement_id in owners
                },
            }
            targets = {output.mappings[i].target_entity_id for i in rows["mappings"]}
            rows["target_entities"] = {
                i
                for i, e in enumerate(output.target_entities)
                if e.entity_id in targets
            }
            fields = frozenset(
                (output.mappings[i].source_id, output.mappings[i].source_field)
                for i in rows["mappings"]
            )
            sources = mapping_group_sources(
                request.sources, owners, required, slice_fields(catalog, fields)
            )
            # The shared consistency check accounts for the revised review
            # round. Each changed group gets one initial assessment. Repeated
            # request digests and citation retries still consume retry budget.
            evidence = scoped_request(
                replace(request, sources=sources, recovery=False), catalog, output, rows
            )
            # Unselected rows are masked with nulls by the reviewer. Keep the
            # original positions for citations, but omit trailing placeholders
            # so appends in other groups leave this exact request unchanged.
            candidate = output.model_copy(
                update={
                    name: getattr(output, name)[: max(positions, default=-1) + 1]
                    for name, positions in rows.items()
                }
            )
            scope.update(
                required_coverage_ids=owners,
                review_rows=rows,
                focus=options["focus"]
                + "\n"
                + render_prompt(
                    "data_design/generation_messages",
                    "mapping_patch_review",
                    owners=sorted(owners),
                ),
            )
        try:
            result = await review_artifact(provider, evidence, candidate, **scope)
            record_review(group_history, evidence, result, owners or required)
            return result
        except QualityReviewError as error:
            return error

    # The shared check reads the full design. Let it overlap the first
    # owner checks and preserve the original merge order for diagnostics.
    shared, *results = await run_independent(
        partial(check, group) for group in [None, *groups]
    )
    results.append(shared)
    reviews = [
        r.review if isinstance(r, QualityReviewError) else r.output for r in results
    ]
    merged = ArtifactQualityReview(
        coverage=[row for review in reviews for row in review.coverage],
        decision_checks=list(
            {
                row.model_dump_json(): row
                for review in reviews
                for row in review.decision_checks
            }.values()
        ),
        findings=list(
            {
                row.model_dump_json(): row
                for review in reviews
                for row in review.findings
            }.values()
        ),
    )
    if any(isinstance(r, QualityReviewError) for r in results):
        raise QualityReviewError(merged)
    return replace(results[0], output=merged)
