"""Review ER entities in parallel.

Combine local checks with a separate review of relationships and workflow consistency.
"""

import json
from dataclasses import replace
from functools import partial
from itertools import batched

from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import AIProvider, AIRequest, AIResult
from core.v1.services.agents.runtime.quality_review import (
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.data_design.evidence import (
    compact_flow_sources,
    scope_flow_baseline,
)
from core.v1.services.data_design.mapping_repair import mapping_scope
from core.v1.services.data_design.schemas import (
    EntityRelationshipDesign,
    MappingFeasibilityDesign,
)
from core.v1.storage.artifact_storage import ArtifactStorage


async def review_model(
    provider: AIProvider,
    request: AIRequest,
    output: EntityRelationshipDesign,
    *,
    mapping: MappingFeasibilityDesign,
    **options: str | bool | set[str] | ArtifactStorage | None,
) -> AIResult:
    """Keep the complete graph review independent from the local entity verdicts."""
    required = options["required_coverage_ids"]
    groups = list(batched(range(len(output.entities)), 4, strict=False))

    async def audit(indices: tuple[int, ...] | None) -> AIResult | QualityReviewError:
        """Check one entity group or review relationships across the whole model."""
        scoped = request
        candidate = output
        settings = options.copy()
        if indices is not None:
            # Preserve original pointers without presenting trailing null
            # entities or a list of masked relationships as missing records.
            candidate = output.model_copy(
                update={
                    "entities": output.entities[: indices[-1] + 1],
                    "relationships": [],
                }
            )
            ids = {output.entities[i].entity_id for i in indices}
            bindings = [m for m in mapping.mappings if m.target_entity_id in ids]
            owners = {key for m in bindings for key in m.requirement_ids}
            _, sources = mapping_scope(
                request.sources, owners, required, propagate=False
            )
            sources = tuple(
                replace(
                    s, content=scope_flow_baseline(s.content, owners), cacheable=False
                )
                if s.category == "requirement_baseline"
                and isinstance(s.content, str)
                and owners
                else s
                for s in sources
            )
            evidence = {
                "target_entities": [
                    e.model_dump()
                    for e in mapping.target_entities
                    if e.entity_id in ids
                ],
                "mappings": [m.model_dump() for m in bindings],
            }
            sources = tuple(
                replace(
                    s, content=json.dumps(evidence, ensure_ascii=False), cacheable=False
                )
                if s.category == "data_mapping_feasibility"
                else s
                for s in sources
                if s.category
                in {
                    "requirement_baseline",
                    "context_package",
                    "data_mapping_feasibility",
                }
            )
            scoped = replace(
                request,
                sources=compact_flow_sources(sources, index_citations=True),
                prompt_version=request.prompt_version + "-entity-review",
            )
            settings.update(
                required_coverage_ids=set(),
                focus=None,
                review_rows={"entities": set(indices), "relationships": set()},
                coverage_subjects={
                    output.entities[i].entity_id: (
                        f"/entities/{i}/purpose",
                        output.entities[i].purpose,
                    )
                    for i in indices
                },
                review_instruction=load_agent_prompt(
                    AgentPromptName.SHARED_EVIDENCE_CONTRACT
                )
                + "\n\n"
                + render_prompt(
                    "data_design/generation_messages",
                    "model_entity_review",
                    inventory=json.dumps([e.entity_id for e in output.entities]),
                ),
            )
        else:
            settings["focus"] = (
                options["focus"]
                + "\n"
                + render_prompt(
                    "data_design/generation_messages", "model_consistency_review"
                )
            )
        try:
            return await review_artifact(provider, scoped, candidate, **settings)
        except QualityReviewError as error:
            return error

    results = await run_independent(partial(audit, group) for group in [None, *groups])
    reviews = [
        r.review if isinstance(r, QualityReviewError) else r.output for r in results
    ]
    combined = ArtifactQualityReview(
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
        raise QualityReviewError(combined)
    return replace(results[0], output=combined)
