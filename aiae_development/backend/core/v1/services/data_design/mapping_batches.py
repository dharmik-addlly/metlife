"""Build large mappings against one shared entity model.

Validate field groups independently, assign stable IDs after assembly and assess
feasibility against those IDs. The caller reviews the complete design as one unit.
"""

import asyncio
import hashlib
import json
from collections.abc import Callable, Iterator
from dataclasses import replace
from time import perf_counter

from pydantic import Field

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.data_design.mapping_repair import MappingRepair
from core.v1.services.data_design.rendering import (
    DataDesignRenderer,
    DataDesignValidationError,
)
from core.v1.services.data_design.schemas import (
    DataSourceCatalog,
    FeatureFeasibility,
    FieldMapping,
    MappingFeasibilityDesign,
    TargetEntity,
    UnmappedSourceField,
)
from utils.v1.errors import ProviderUnavailableError

# Bound the number of verbose mapping rows a single response must carry.
_BATCH_SIZE = 64


class MappingPlan(StructuredOutput):
    target_entities: list[TargetEntity]
    design_rationale: str = Field(min_length=1)


class MappingBatch(StructuredOutput):
    mappings: list[FieldMapping]
    unmapped_fields: list[UnmappedSourceField]


class MappingAssessment(StructuredOutput):
    feature_feasibility: list[FeatureFeasibility] = Field(min_length=1)
    unresolved_questions: list[str]


def _groups(catalog: DataSourceCatalog) -> Iterator[DataSourceCatalog]:
    """Preserve source identity and order while partitioning the field list."""
    group = []
    size = 0
    for source in catalog.sources:
        offset = 0
        while offset < len(source.fields):
            fields = source.fields[offset : offset + _BATCH_SIZE - size]
            group.append(source.model_copy(update={"fields": fields}))
            size += len(fields)
            offset += len(fields)
            if size == _BATCH_SIZE:
                yield catalog.model_copy(update={"sources": group})
                group = []
                size = 0
    if group:
        yield catalog.model_copy(update={"sources": group})


async def generate_mapping(
    provider: AIProvider,
    request: AIRequest,
    requirement_ids: set[str],
    progress: ProgressReporter | None,
    validate: Callable[[MappingFeasibilityDesign], object],
    evidence_sources: tuple[AISource, ...],
    *,
    repair: MappingRepair | None = None,
) -> AIResult:
    """Repair individual groups before spending an attempt on full quality review."""
    catalog_source = next(
        s for s in request.sources if s.category == "data_source_catalog"
    )
    catalog = DataSourceCatalog.model_validate_json(catalog_source.content)
    if sum(len(s.fields) for s in catalog.sources) <= _BATCH_SIZE:
        return await provider.generate(request)

    started = perf_counter()
    calls: list[AIResult] = []
    groups = list(_groups(repair.catalog_slice(catalog) if repair else catalog))
    semaphore = asyncio.Semaphore(gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY)

    async def checked[T: StructuredOutput, R](
        schema: type[T],
        prompt: str,
        sources: tuple[AISource, ...],
        check: Callable[[T], R],
    ) -> R:
        # Only the plan needs the entire previous design. Keep recorded answers
        # and review feedback for each scoped call.
        messages = tuple(
            m for m in request.messages if m.role == "user" or schema is MappingPlan
        )
        base = replace(
            request,
            response_schema=schema,
            sources=sources,
            system_instruction=request.system_instruction
            + "\n\n"
            + render_prompt("data_design/mapping_batch_messages", "task"),
            messages=messages + (AIMessage(role="user", text=prompt),),
            prompt_version=f"{request.prompt_version}-{schema.__name__}",
        )
        current = base
        for attempt in range(3):
            result = None
            try:
                async with semaphore:
                    result = await provider.generate(current)
                calls.append(result)
                return check(result.output)
            except ProviderUnavailableError as error:
                if attempt == 2 or error.error_code != "provider_invalid_response":
                    raise
                previous = (
                    (AIMessage(role="assistant", text=result.output.model_dump_json()),)
                    if result
                    else ()
                )
                current = replace(
                    base,
                    messages=(
                        *base.messages,
                        *previous,
                        AIMessage(
                            role="user",
                            text=render_prompt(
                                "data_design/mapping_batch_messages",
                                "repair",
                                issue=getattr(error, "detail", error.message),
                            ),
                        ),
                    ),
                )
        raise AssertionError("Unreachable mapping repair")

    def check_plan(plan: MappingPlan) -> MappingPlan:
        if len({e.entity_id for e in plan.target_entities}) != len(
            plan.target_entities
        ):
            raise DataDesignValidationError("Use distinct target entity IDs.")
        for entity in plan.target_entities:
            if len({f.name for f in entity.fields}) != len(entity.fields):
                raise DataDesignValidationError(
                    f"Use distinct field names in {entity.entity_id}."
                )
        return plan

    if repair:
        plan = MappingPlan(
            target_entities=repair.draft.target_entities,
            design_rationale=repair.draft.design_rationale,
        )
        report_progress(
            progress,
            stage="data_mapping",
            step="repairing_mapping",
            message=(
                f"Revising {len(repair.fields)} source fields"
                if repair.fields
                else "Revising the feasibility assessment"
            ),
        )
    else:
        plan = await checked(
            MappingPlan,
            render_prompt("data_design/mapping_batch_messages", "plan"),
            request.sources,
            check_plan,
        )
    # Keep approved context and stories together with a slice of the catalog.
    # The complete original evidence remains available at planning and review.
    common = tuple(
        s
        for s in request.sources
        if s.category in {"context_package", "requirement_baseline"}
    )
    completed = 0

    async def map_group(group: DataSourceCatalog) -> MappingBatch:
        nonlocal completed
        fields = {s.source_id: {f.name for f in s.fields} for s in group.sources}

        def check_group(batch: MappingBatch) -> MappingBatch:
            DataDesignRenderer.mapping_fields(
                plan.target_entities,
                batch.mappings,
                batch.unmapped_fields,
                fields,
                requirement_ids,
            )
            DataDesignRenderer.reference_ids(batch, evidence_sources)
            return batch

        scoped = replace(catalog_source, content=group.model_dump_json())
        prompt = render_prompt(
            "data_design/mapping_batch_messages",
            "fields",
            plan=plan.model_dump_json(),
        )
        if repair:
            prior = MappingBatch(
                mappings=[
                    m
                    for m in repair.draft.mappings
                    if m.source_field in fields.get(m.source_id, ())
                ],
                unmapped_fields=[
                    m
                    for m in repair.draft.unmapped_fields
                    if m.source_field in fields.get(m.source_id, ())
                ],
            )
            prompt += "\n" + render_prompt(
                "data_design/mapping_batch_messages",
                "reviewed_fields",
                prior=prior.model_dump_json(),
            )
        batch = await checked(
            MappingBatch,
            prompt,
            (*common, scoped),
            check_group,
        )
        completed += 1
        report_progress(
            progress,
            stage="data_mapping",
            step="drafting",
            message=f"Mapped field group {completed} of {len(groups)}",
            chunks_completed=completed,
            chunks_total=len(groups),
        )
        return batch

    tasks = [asyncio.create_task(map_group(group)) for group in groups]
    try:
        batches = await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    if repair:
        batches.append(
            MappingBatch(
                mappings=[
                    m
                    for m in repair.draft.mappings
                    if (m.source_id, m.source_field) not in repair.fields
                ],
                unmapped_fields=[
                    m
                    for m in repair.draft.unmapped_fields
                    if (m.source_id, m.source_field) not in repair.fields
                ],
            )
        )

    # Assign final IDs in catalog order only after all groups validate.
    order = {
        (source.source_id, field.name): (source_index, index)
        for source_index, source in enumerate(catalog.sources)
        for index, field in enumerate(source.fields)
    }
    rows = sorted(
        (row for batch in batches for row in batch.mappings),
        key=lambda row: (
            order[row.source_id, row.source_field],
            row.target_entity_id,
            row.target_field,
        ),
    )
    if len(rows) > 999:
        raise DataDesignValidationError(
            "The mapping exceeds the 999 supported mapping IDs."
        )
    mappings = [
        row.model_copy(update={"mapping_id": f"MAP-{i:03}"})
        for i, row in enumerate(rows, 1)
    ]
    excluded = [row for batch in batches for row in batch.unmapped_fields]
    # A table may span groups. Catch conflicting copies before asking for
    # feasibility, which cannot change the bindings.
    DataDesignRenderer.mapping_fields(
        plan.target_entities,
        mappings,
        excluded,
        {s.source_id: {f.name for f in s.fields} for s in catalog.sources},
        requirement_ids,
    )

    def assemble(assessment: MappingAssessment) -> MappingFeasibilityDesign:
        output = MappingFeasibilityDesign(
            target_entities=plan.target_entities,
            design_rationale=plan.design_rationale,
            mappings=mappings,
            unmapped_fields=excluded,
            feature_feasibility=assessment.feature_feasibility,
            unresolved_questions=assessment.unresolved_questions,
        )
        validate(output)
        return output

    index = [m.model_dump(exclude={"source_references"}) for m in mappings]
    design = await checked(
        MappingAssessment,
        render_prompt(
            "data_design/mapping_batch_messages",
            "assessment",
            mappings=json.dumps(index, ensure_ascii=False),
            plan=plan.model_dump_json(),
            excluded=json.dumps(
                [row.model_dump() for row in excluded], ensure_ascii=False
            ),
            required_ids=json.dumps(sorted(requirement_ids)),
        ),
        (*common, catalog_source),
        assemble,
    )
    return replace(
        calls[-1],
        output=design,
        input_token_count=sum(r.input_token_count or 0 for r in calls),
        output_token_count=sum(r.output_token_count or 0 for r in calls),
        cached_input_token_count=sum(r.cached_input_token_count or 0 for r in calls),
        latency_ms=int((perf_counter() - started) * 1000),
        response_hash=hashlib.sha256(design.model_dump_json().encode()).hexdigest(),
    )
