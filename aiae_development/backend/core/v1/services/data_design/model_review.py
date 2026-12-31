"""Review ER entities in parallel.

Combine local checks with a separate review of relationships and workflow consistency.
"""

import json
import re
from dataclasses import replace
from functools import partial
from itertools import batched

from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
)
from core.v1.services.agents.runtime.quality_review import (
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.data_design.evidence import (
    compact_flow_sources,
    scope_flow_baseline,
)
from core.v1.services.data_design.flow_scope import pack_request_routes
from core.v1.services.data_design.group_receipts import record_review
from core.v1.services.data_design.mapping_repair import mapping_scope
from core.v1.services.data_design.prompt_scope import scope_context
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    EntityRelationshipDesign,
    MappingBlocker,
    MappingFeasibilityDesign,
)
from core.v1.storage.artifact_storage import ArtifactStorage


def _written_entity_sources(
    sources: tuple[AISource, ...],
    originals: tuple[AISource, ...],
    flow: DataFlowDesign,
    fields: dict[str, set[str]],
    required: set[str],
) -> tuple[AISource, ...]:
    """Give application-created tables their explicit writer evidence and rules."""
    steps = [
        s
        for s in flow.steps
        if fields.keys() & set(s.input_ids + s.output_ids)
        or any(w.entity_id in fields for w in s.record_writes)
    ]
    owners = {key for step in steps for key in step.requirement_ids}
    writes = [
        w
        for s in steps
        for w in s.record_writes
        if w.entity_id in fields and w.operation == "create"
    ]
    docs = [s for s in originals if s.category == "data_flow_design"]
    if (
        len(docs) != 1
        or flow.unresolved_questions
        or not owners <= required
        or any(not s.requirement_ids for s in steps)
        or {w.entity_id for w in writes} != fields.keys()
        or any(set(w.fields) != fields[w.entity_id] for w in writes)
    ):
        return sources
    linked = {s.step_id for s in steps}
    unrelated = {
        case.scenario_id
        for case in flow.scenario_paths
        if case.scenario_id.partition("-SC-")[0] in required - owners
        and not any(
            linked.intersection(
                [run.trigger_step_id, *run.required_step_ids, *run.result_step_ids]
            )
            for run in case.runs()
        )
    }
    # Keep every rule, heading, exclusion and sensitive control. Only omit a
    # routine scenario's packed details when its approved route is unrelated.
    compact = []
    for source in sources:
        if source.category == "requirement_baseline" and isinstance(
            source.content, str
        ):
            text = re.sub(
                r"^(### (REQ-\d+-SC-\d+) · (?:Positive|Negative|Boundary|Edge) · "
                r'[^\n]+\n)\["specified",[^\n]+\]$',
                lambda m: m[1] if m[2] in unrelated else m[0],
                source.content,
                flags=re.M,
            )
            source = replace(source, content=text, cacheable=False)
        compact.append(source)
    content = json.dumps(
        {"steps": [s.model_dump(mode="json") for s in steps]},
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return (*compact, replace(docs[0], content=content, cacheable=False))


def _blocker_sources(
    originals: tuple[AISource, ...],
    flow: DataFlowDesign,
    blockers: list[MappingBlocker],
    entities: set[str],
) -> tuple[AISource, ...]:
    """Show the affected entity reviewers the cited writes and scenario order."""
    docs = [s for s in originals if s.category == "data_flow_design"]
    if len(docs) != 1:
        return ()
    writers = {
        step.step_id
        for step in flow.steps
        if any(w.entity_id in entities for w in step.record_writes)
    }
    relevant = [
        b
        for b in blockers
        if b.flow_step_id in writers
        or entities.intersection(re.findall(r"\bENT-\d{3}\b", b.reason))
    ]
    if not relevant:
        return ()
    reasons = " ".join(b.reason for b in relevant)
    steps = {b.flow_step_id for b in relevant} | set(
        re.findall(r"\bSTEP-\d{3}\b", reasons)
    )
    cases = set(re.findall(r"\bREQ-\d+-SC-\d+\b", reasons))
    content = json.dumps(
        {
            "steps": [
                s.model_dump(mode="json") for s in flow.steps if s.step_id in steps
            ],
            "scenario_paths": [
                p.model_dump(mode="json")
                for p in flow.scenario_paths
                if p.scenario_id in cases
            ],
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return (replace(docs[0], content=content, cacheable=False),)


async def review_model(
    provider: AIProvider,
    request: AIRequest,
    output: EntityRelationshipDesign,
    *,
    mapping: MappingFeasibilityDesign,
    flow: DataFlowDesign | None = None,
    group_history: list[dict] | None = None,
    **options: str | bool | set[str] | ArtifactStorage | None,
) -> AIResult:
    """Keep the complete graph review independent from the local entity verdicts."""
    required = options["required_coverage_ids"]
    baselines = [s for s in request.sources if s.category == "requirement_baseline"]
    cache_baseline = len(baselines) == 1 and baselines[0].cacheable
    groups = list(batched(range(len(output.entities)), 4, strict=False))
    entity_ids = {entity.entity_id for entity in output.entities}
    recovery_ids = {row.entity_id for row in output.recovery_records}
    scoped_recovery = (
        len(groups) > 1
        and len(entity_ids) == len(output.entities)
        and len(recovery_ids) == len(output.recovery_records)
        and recovery_ids <= entity_ids
        and not output.mapping_blockers
        and not output.unresolved_questions
    )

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
            rows = {"entities": set(indices), "relationships": set()}
            if scoped_recovery and recovery_ids:
                # Preserve original citation positions. Each entity reviewer
                # checks its records while the global pass sees all recovery rules.
                rows["recovery_records"] = {
                    i
                    for i, row in enumerate(output.recovery_records)
                    if row.entity_id in ids
                }
            bindings = [m for m in mapping.mappings if m.target_entity_id in ids]
            owners = {key for m in bindings for key in m.requirement_ids}
            _, sources = mapping_scope(
                request.sources, owners, required, propagate=False
            )
            sources = tuple(
                replace(
                    s,
                    content=scope_flow_baseline(s.content, owners),
                    cacheable=cache_baseline,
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
                    s,
                    content=json.dumps(
                        evidence, ensure_ascii=False, separators=(",", ":")
                    ),
                    cacheable=False,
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
            if flow is not None and output.mapping_blockers:
                sources += _blocker_sources(
                    request.sources, flow, output.mapping_blockers, ids
                )
            elif flow is not None and not bindings:
                fields = {
                    output.entities[i].entity_id: {
                        f.name for f in output.entities[i].fields
                    }
                    for i in indices
                }
                sources = _written_entity_sources(
                    sources, request.sources, flow, fields, required
                )
            if (
                owners
                and owners <= required
                and not output.mapping_blockers
                and not output.unresolved_questions
            ):
                references = set()
                if flow is not None:
                    contexts = {
                        s.artifact_id
                        for s in sources
                        if s.category == "context_package"
                    }
                    references.update(
                        ref.locator
                        for step in flow.steps
                        if ids.intersection(step.input_ids + step.output_ids)
                        or any(write.entity_id in ids for write in step.record_writes)
                        for ref in step.evidence
                        if ref.artifact_id in contexts
                    )
                sources = scope_context(sources, owners=owners, references=references)
            # Entity groups often share the same approved rules. The provider
            # keys prefixes on exact bytes and authority. Keep each group's
            # changing mapping and writer excerpts outside that prefix.
            sources = tuple(sorted(sources, key=lambda s: not s.cacheable))
            scoped = replace(
                request,
                sources=compact_flow_sources(sources, index_citations=True),
                prompt_version=request.prompt_version + "-entity-review",
            )
            settings.update(
                required_coverage_ids=set(),
                focus="Entity inventory: "
                + json.dumps(
                    [e.entity_id for e in output.entities], separators=(",", ":")
                ),
                review_rows=rows,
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
                    inventory="supplied in focus below",
                ),
            )
        else:
            scoped = pack_request_routes(request)
            settings["focus"] = (
                options["focus"]
                + "\n"
                + render_prompt(
                    "data_design/generation_messages", "model_consistency_review"
                )
            )
        try:
            result = await review_artifact(provider, scoped, candidate, **settings)
            record_review(
                group_history,
                scoped,
                result,
                {output.entities[i].entity_id for i in indices}
                if indices is not None
                else required,
            )
            return result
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
