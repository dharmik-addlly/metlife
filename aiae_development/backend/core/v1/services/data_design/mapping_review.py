"""Check mapping coverage and feasibility.

Use verified evidence per group and retain a separate check for shared dependencies.
"""

import json
from dataclasses import replace
from functools import partial
from itertools import batched

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
)
from core.v1.services.agents.runtime.evidence_scope import draft_sources
from core.v1.services.agents.runtime.quality_review import (
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.data_design.evidence import compact_flow_sources
from core.v1.services.data_design.mapping_repair import (
    mapping_group_sources,
    mapping_scope,
    slice_fields,
)
from core.v1.services.data_design.schemas import (
    DataSourceCatalog,
    MappingFeasibilityDesign,
)
from core.v1.storage.artifact_storage import ArtifactStorage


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
        replace(s, content=source.model_dump_json(), cacheable=False)
        if s.category == "data_source_catalog"
        else s
        for s in request.sources
    )
    sources = draft_sources(
        sources,
        {"context_package", "data_source_catalog"},
        originals=sources,
        require_context_citation=True,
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
        return await review_artifact(provider, request, output, **options)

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
            return await review_artifact(provider, evidence, candidate, **scope)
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
