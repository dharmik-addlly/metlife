"""Build large mappings against one shared entity model.

Validate field groups independently, assign stable IDs after assembly and assess
feasibility against those IDs. All merged designs pass global integrity checks.
"""

import asyncio
import hashlib
import json
import logging
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from dataclasses import field as dataclass_field
from functools import partial
from itertools import batched
from math import ceil
from time import perf_counter
from uuid import uuid5

from pydantic import Field, ValidationError

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
    request_digest,
)
from core.v1.services.agents.runtime.evidence_scope import SUPPLEMENTAL_DOCUMENTS
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.agents.runtime.structured_response import schema_digest
from core.v1.services.data_design.evidence import (
    compact_flow_sources,
    compact_mapping_sources,
    pack_rows,
)
from core.v1.services.data_design.mapping_repair import (
    MappingRepair,
    TargetFieldsPatch,
    mapping_scope,
    slice_fields,
)
from core.v1.services.data_design.rendering import (
    DataDesignRenderer,
    DataDesignValidationError,
    MappingValidationError,
)
from core.v1.services.data_design.schemas import (
    DataSource,
    DataSourceCatalog,
    FeatureFeasibility,
    FieldMapping,
    MappingFeasibilityDesign,
    TargetEntity,
    UnmappedSourceField,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from utils.v1.constant import DEFAULT_MAX_ARTIFACT_SIZE_BYTES
from utils.v1.errors import DomainError, ProviderUnavailableError

logger = logging.getLogger(__name__)

# Bound the number of verbose mapping rows a single response must carry.
_BATCH_SIZE = 64
_COMBINED_FIELDS = 16
_MAX_SPLIT_DEPTH = 2


class MappingPlan(StructuredOutput):
    """Declare the target entities and mapping scope shared by field groups."""

    target_entities: list[TargetEntity]
    design_rationale: str = Field(min_length=1)


class FieldRoute(StructuredOutput):
    """Freeze the binding identity and its consumers before starting writers."""

    source_id: str
    source_field: str
    target_entity_id: str
    target_field: str
    requirement_ids: list[str] = Field(min_length=1)

    @property
    def binding(self) -> tuple[str, str, str, str]:
        """Identify a route by its source field and destination field."""
        return (
            self.source_id,
            self.source_field,
            self.target_entity_id,
            self.target_field,
        )


class EntityMappingPlan(MappingPlan):
    """Assign source fields to target entities before parallel mapping begins."""

    routes: list[FieldRoute]
    unmapped_fields: list[UnmappedSourceField] = Field(default_factory=list)


class PlanPatch(StructuredOutput):
    """Only changed input routes and target definitions may be returned."""

    routes: list[FieldRoute]
    unmapped_fields: list[UnmappedSourceField] = Field(default_factory=list)
    target_entities: list[TargetEntity]
    remove_entity_ids: list[str] = Field(default_factory=list)


def _group_sources(
    catalog: DataSourceCatalog,
    owners: dict[tuple[str, str], str],
    *,
    excluded: set[tuple[str, str]] | None = None,
) -> dict[str, list[DataSource]]:
    """Split a source only between distinct input fields."""
    groups: dict[str, list[DataSource]] = {}
    for source in catalog.sources:
        fields = {}
        for field in source.fields:
            if excluded and (source.source_id, field.name) in excluded:
                continue
            entity = owners[source.source_id, field.name]
            fields.setdefault(entity, []).append(field)
        for entity, selected in fields.items():
            groups.setdefault(entity, []).append(
                source.model_copy(update={"fields": selected})
            )
    return groups


def _repair_groups(
    catalog: DataSourceCatalog, repair: MappingRepair
) -> list[DataSourceCatalog]:
    """Keep multi-destination inputs together and serialize edits to shared entities."""
    owners: dict[tuple[str, str], str] = {}
    components: dict[str, set[str]] = {}
    for row in repair.draft.mappings:
        key = (row.source_id, row.source_field)
        if key in repair.fields:
            first = owners.setdefault(key, row.target_entity_id)
            linked = components.get(first, {first}) | components.get(
                row.target_entity_id, {row.target_entity_id}
            )
            for entity in linked:
                components[entity] = linked
    owners = {key: min(components[entity]) for key, entity in owners.items()}
    for key in repair.fields:
        owners.setdefault(key, "")
    return [
        part
        for sources in _group_sources(catalog, owners).values()
        for part in _balanced_groups(catalog.model_copy(update={"sources": sources}))
    ]


def _entity_batches(sizes: Counter[str]) -> dict[str, str]:
    """Pack whole entities, preferring catalog order if it costs no extra calls."""
    sequential = {}
    current = ""
    size = 0
    for entity, count in sizes.items():
        if not current or size + count > _COMBINED_FIELDS:
            current = entity
            size = 0
        sequential[entity] = current
        size += count

    # Fill gaps around larger entities before duplicating the shared baseline.
    # As in the sequential grouping, entities over 16 fields keep their own
    # request, subject to the normal hard limit and truncation handling.
    packed = {}
    loads: Counter[str] = Counter()
    for entity, count in sizes.most_common():
        group = next(
            (k for k, n in loads.items() if n + count <= _COMBINED_FIELDS), entity
        )
        loads[group] += count
        packed[entity] = group
    return packed if len(loads) < len(set(sequential.values())) else sequential


def _entity_groups(
    catalog: DataSourceCatalog,
    plan: EntityMappingPlan,
    required: set[str],
) -> list[DataSourceCatalog]:
    """Keep all destinations of an input together and reject incomplete plans."""
    owners: dict[tuple[str, str], str] = {}
    targets = {(e.entity_id, f.name) for e in plan.target_entities for f in e.fields}
    bindings = set()
    for route in plan.routes:
        key = (route.source_id, route.source_field)
        if (
            route.binding in bindings
            or route.binding[2:] not in targets
            or not set(route.requirement_ids) <= required
            or len(set(route.requirement_ids)) != len(route.requirement_ids)
        ):
            raise DataDesignValidationError(
                f"Check the target and requirements for {key}."
            )
        owners.setdefault(key, route.target_entity_id)
        bindings.add(route.binding)
    excluded = {(r.source_id, r.source_field) for r in plan.unmapped_fields}
    if (
        len(excluded) != len(plan.unmapped_fields)
        or excluded & owners.keys()
        or any(not row.reason.strip() for row in plan.unmapped_fields)
    ):
        raise DataDesignValidationError(
            "Exclude a field only once, with a reason and no route."
        )
    fields = [(s.source_id, f.name) for s in catalog.sources for f in s.fields]
    if owners.keys() | excluded != set(fields):
        raise DataDesignValidationError(
            "Give each catalog field a route or a justified exclusion."
        )
    batches = _entity_batches(Counter(owners[k] for k in fields if k not in excluded))
    assigned = {key: batches[entity] for key, entity in owners.items()}
    groups = _group_sources(catalog, assigned, excluded=excluded)
    return [
        part
        for sources in groups.values()
        for part in _balanced_groups(catalog.model_copy(update={"sources": sources}))
    ]


class MappingBatch(StructuredOutput):
    """Return mappings for the source fields assigned to one group."""

    mappings: list[FieldMapping]
    unmapped_fields: list[UnmappedSourceField]


class MappingAssessment(StructuredOutput):
    """Return requirement feasibility decisions and any remaining blockers."""

    feature_feasibility: list[FeatureFeasibility] = Field(min_length=1)
    unresolved_questions: list[str]


class AssessmentRevision(StructuredOutput):
    """Confirm unchanged verdicts by ID and return only revised decisions."""

    unchanged_ids: list[str]
    feature_feasibility: list[FeatureFeasibility]
    unresolved_questions: list[str]

    def expand(self, reusable: dict[str, FeatureFeasibility]) -> MappingAssessment:
        """Reject stale, repeated or conflicting approvals before full validation."""
        kept = set(self.unchanged_ids)
        edits = {row.requirement_id for row in self.feature_feasibility}
        if (
            len(kept) != len(self.unchanged_ids)
            or len(edits) != len(self.feature_feasibility)
            or not kept <= reusable.keys()
            or kept & edits
            or not (kept or edits)
        ):
            raise DataDesignValidationError(
                "Confirm only eligible IDs. Give each requested ID exactly one verdict."
            )
        return MappingAssessment(
            feature_feasibility=[
                *self.feature_feasibility,
                *(reusable[k] for k in self.unchanged_ids),
            ],
            unresolved_questions=self.unresolved_questions,
        )


def _balanced_groups(catalog: DataSourceCatalog) -> list[DataSourceCatalog]:
    """Prefer whole sources while keeping the minimum number of bounded calls."""
    remaining = sum(len(source.fields) for source in catalog.sources)
    count = max(1, ceil(remaining / _BATCH_SIZE))
    target = max(1, ceil(remaining / count))
    groups = []
    start = 0
    size = 0
    for i, source in enumerate(catalog.sources):
        width = len(source.fields)
        if size and (size + width > _BATCH_SIZE or size + width / 2 > target):
            groups.append(
                catalog.model_copy(update={"sources": catalog.sources[start:i]})
            )
            start, size = i, 0
        size += width
    if size:
        groups.append(catalog.model_copy(update={"sources": catalog.sources[start:]}))
    if len(groups) > count or any(len(s.fields) > _BATCH_SIZE for s in catalog.sources):
        return list(_groups(catalog, target))
    return groups


def _groups(
    catalog: DataSourceCatalog, size_limit: int = _BATCH_SIZE
) -> Iterator[DataSourceCatalog]:
    """Preserve source identity and order while partitioning the field list."""
    group = []
    size = 0
    for source in catalog.sources:
        offset = 0
        while offset < len(source.fields):
            fields = source.fields[offset : offset + size_limit - size]
            group.append(source.model_copy(update={"fields": fields}))
            size += len(fields)
            offset += len(fields)
            if size == size_limit:
                yield catalog.model_copy(update={"sources": group})
                group = []
                size = 0
    if group:
        yield catalog.model_copy(update={"sources": group})


def _assessment_instruction(instruction: str) -> str:
    """Drop target planning and field generation rules for a fixed mapping index."""
    mapping = load_agent_prompt(AgentPromptName.DATA_MAPPING)
    suffix = instruction.removeprefix(mapping)
    if suffix and suffix != "\n" + render_prompt(
        "data_design/generation_messages", "mapping_answer_contract"
    ):
        return instruction
    _, heading, rules = mapping.partition("## Feasibility rules")
    if not heading:
        return instruction
    contract = load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT)
    return f"{contract}\n\n{heading}{rules.partition('## Final audit')[0]}{suffix}"


def can_plan_entities(catalog: DataSourceCatalog) -> bool:
    """Select large catalogs with multiple application-created sources."""
    return (
        len(catalog.sources) > 1
        and sum(len(s.fields) for s in catalog.sources) > 24
        and all(s.origin == "application_created" for s in catalog.sources)
    )


def _validate_plan(
    plan: MappingPlan, catalog: DataSourceCatalog, requirement_ids: set[str]
) -> MappingPlan:
    """Require a consistent target inventory before mapping source fields."""
    if len({e.entity_id for e in plan.target_entities}) != len(plan.target_entities):
        raise DataDesignValidationError("Use distinct target entity IDs.")
    for entity in plan.target_entities:
        if len({f.name for f in entity.fields}) != len(entity.fields):
            raise DataDesignValidationError(
                f"Use distinct field names in {entity.entity_id}."
            )
    if isinstance(plan, EntityMappingPlan):
        _entity_groups(catalog, plan, requirement_ids)
    return plan


def _target_request(request: AIRequest, catalog: DataSourceCatalog) -> AIRequest:
    """Use the same immutable inputs for speculative and approved target planning."""
    baseline = next(s for s in request.sources if s.category == "requirement_baseline")
    source = AISource(
        uuid5(baseline.artifact_id, "draft-catalog"),
        "data-source-catalog.json",
        "data_source_catalog",
        "application/json",
        catalog.model_dump_json(),
    )
    shared = tuple(
        s
        for s in request.sources
        if s.category in {"context_package", "requirement_baseline"}
    )
    prompt = (
        render_prompt("data_design/mapping_batch_messages", "plan")
        + "\n"
        + render_prompt("data_design/mapping_batch_messages", "routes")
    )
    if sum(len(s.fields) for s in catalog.sources) > _BATCH_SIZE:
        # Downstream writers must preserve these bindings. Check indirect
        # consumers here while the full catalog and all requirements are visible.
        prompt += "\n" + render_prompt(
            "data_design/mapping_batch_messages", "shared_routes"
        )
        if request.thinking_level == "low":
            request = replace(
                request, thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL
            )
    return replace(
        request,
        response_schema=EntityMappingPlan,
        sources=compact_flow_sources((*compact_mapping_sources(shared), source)),
        system_instruction=load_agent_prompt(AgentPromptName.DATA_MAPPING)
        + "\n\n"
        + render_prompt("data_design/mapping_batch_messages", "task"),
        messages=tuple(m for m in request.messages if m.decision_records)
        + (AIMessage("user", prompt),),
        prompt_version=gemini_config.GEMINI_DATA_MAPPING_PROMPT_VERSION
        + "-EntityMappingPlan",
    )


def _plan_key(request: AIRequest, provider: AIProvider, required: set[str]) -> str:
    """Key a mapping plan by its request, provider and required coverage."""
    digest = request_digest(request, provider, required=sorted(required))
    return f"evidence/mapping/{digest}.json"


def _catalog_delta(
    prior: DataSourceCatalog, catalog: DataSourceCatalog
) -> set[tuple[str, str]] | None:
    """Return exact changed fields or require a fresh plan for shared policy changes."""
    if (
        prior.non_data_requirements != catalog.non_data_requirements
        or prior.unresolved_questions != catalog.unresolved_questions
    ):
        return None
    old = {s.source_id: s for s in prior.sources}
    new = {s.source_id: s for s in catalog.sources}
    changed = set()
    for key in old.keys() | new.keys():
        left, right = old.get(key), new.get(key)
        before = {f.name: f for f in left.fields} if left else {}
        after = {f.name: f for f in right.fields} if right else {}
        if (
            left
            and right
            and left.model_dump(exclude={"fields"})
            != right.model_dump(exclude={"fields"})
        ):
            changed.update((key, name) for name in before.keys() | after.keys())
        else:
            changed.update(
                (key, name)
                for name in before.keys() | after.keys()
                if before.get(name) != after.get(name)
            )
    return changed


def _merge_plan(
    prior: EntityMappingPlan,
    patch: PlanPatch,
    changed: set[tuple[str, str]],
    catalog: DataSourceCatalog,
    required: set[str],
) -> EntityMappingPlan:
    """Merge one patch into the frozen plan, then validate the complete inventory."""
    retained = [r for r in prior.routes if (r.source_id, r.source_field) not in changed]
    retained_exclusions = [
        r for r in prior.unmapped_fields if (r.source_id, r.source_field) not in changed
    ]
    if any(
        (r.source_id, r.source_field) not in changed
        for r in (*patch.routes, *patch.unmapped_fields)
    ):
        raise DataDesignValidationError("Keep all unaffected input routes unchanged.")
    protected = {r.binding[2:] for r in retained}
    touched = {
        r.binding[2:] for r in prior.routes if (r.source_id, r.source_field) in changed
    }
    original = {e.entity_id: e for e in prior.target_entities}
    entities = original.copy()
    edits = {e.entity_id: e for e in patch.target_entities}
    removed = set(patch.remove_entity_ids)
    if (
        len(edits) != len(patch.target_entities)
        or removed & edits.keys()
        or not removed <= original.keys()
    ):
        raise DataDesignValidationError(
            "Use distinct existing IDs for removals and edits."
        )
    for entity_id in removed:
        if any(key[0] == entity_id for key in protected) or not any(
            key[0] == entity_id for key in touched
        ):
            raise DataDesignValidationError(
                "Cannot remove a target used by unaffected inputs."
            )
        del entities[entity_id]
    new_targets = {r.binding[2:] for r in patch.routes}
    for key, entity in edits.items():
        if key in original:
            previous = original[key]
            if previous.model_dump(exclude={"fields"}) != entity.model_dump(
                exclude={"fields"}
            ):
                raise DataDesignValidationError(
                    "Preserve the identity and purpose of existing targets."
                )
            fields = {f.name: f for f in entity.fields}
            for field in previous.fields:
                binding = (key, field.name)
                if fields.get(field.name) != field and (
                    binding in protected or binding not in touched
                ):
                    raise DataDesignValidationError(
                        "Keep unrelated and shared fields unchanged."
                    )
            previous_names = {f.name for f in previous.fields}
            if any(
                (key, name) not in new_targets
                for name in fields.keys() - previous_names
            ):
                raise DataDesignValidationError(
                    "New fields must belong to changed input routes."
                )
        if not any(r.target_entity_id == key for r in patch.routes) and not any(
            k[0] == key for k in touched
        ):
            raise DataDesignValidationError(
                "Edit only targets affected by the catalog change."
            )
        entities[key] = entity
    merged = prior.model_copy(
        update={
            "routes": [*retained, *patch.routes],
            "unmapped_fields": [*retained_exclusions, *patch.unmapped_fields],
            "target_entities": list(entities.values()),
        }
    )
    _validate_plan(merged, catalog, required)
    return merged


async def _patch_plan(
    provider: AIProvider,
    base: AIRequest,
    snapshot: dict,
    catalog: DataSourceCatalog,
    required: set[str],
    storage: ArtifactStorage,
) -> EntityMappingPlan | None:
    """Reuse valid routes and patch changed fields when the scope is clear."""
    previous = DataSourceCatalog.model_validate(snapshot["catalog"])
    prior = EntityMappingPlan.model_validate(snapshot["plan"])
    _validate_plan(prior, previous, required)
    changed = _catalog_delta(previous, catalog)
    if changed is None:
        return None
    if not changed:
        return prior
    # A patch larger than a batch on a more than doubled inventory would
    # reconstruct most of the plan without seeing the full target definitions.
    if len(changed) > _BATCH_SIZE and sum(
        len(s.fields) for s in catalog.sources
    ) > 2 * sum(len(s.fields) for s in previous.sources):
        return None
    old_routes = [r for r in prior.routes if (r.source_id, r.source_field) in changed]
    owners = {key for r in old_routes for key in r.requirement_ids}
    sources = base.sources[:-1]
    if owners and changed <= {(r.source_id, r.source_field) for r in old_routes}:
        _, sources = mapping_scope(sources, owners, required, propagate=False)
    scoped = replace(
        base.sources[-1],
        content=slice_fields(catalog, frozenset(changed)).model_dump_json(),
    )
    prompt = render_prompt(
        "data_design/mapping_batch_messages",
        "plan_patch",
        changed=json.dumps(sorted(changed)),
        routes=json.dumps(
            [
                r.model_dump()
                for r in (*old_routes, *prior.unmapped_fields)
                if (r.source_id, r.source_field) in changed
            ]
        ),
        targets=json.dumps(
            pack_rows(
                [
                    e.model_dump()
                    if e.entity_id in {r.target_entity_id for r in old_routes}
                    else e.model_dump(include={"entity_id", "name", "purpose"})
                    for e in prior.target_entities
                ]
            )
        ),
    )
    request = replace(
        base,
        response_schema=PlanPatch,
        sources=(*sources, scoped),
        messages=(*base.messages[:-1], AIMessage("user", prompt)),
        prompt_version=base.prompt_version + "-patch",
    )
    digest = request_digest(
        request, provider, plan_key=_plan_key(base, provider, required), prior=snapshot
    )
    rejected = f"evidence/mapping/rejected-{digest}.json"
    if await read_json(storage, rejected, DEFAULT_MAX_ARTIFACT_SIZE_BYTES) == {
        "invalid": True
    }:
        return None
    result = await provider.generate(request)
    try:
        return _merge_plan(
            prior, PlanPatch.model_validate(result.output), changed, catalog, required
        )
    except ValidationError, DataDesignValidationError:
        # A speculative review can finish just before foreground planning.
        # Never send it the same rejected patch or cache transport failures.
        await save_json(storage, rejected, {"invalid": True})
        raise


def _plan_family(base: AIRequest, provider: AIProvider, required: set[str]) -> str:
    """Group plans with the same shared inputs across catalog revisions."""
    return _plan_key(replace(base, sources=base.sources[:-1]), provider, required)


async def _store_plan(
    storage: ArtifactStorage,
    key: str,
    family: str,
    catalog: DataSourceCatalog,
    plan: EntityMappingPlan,
) -> None:
    """Save the exact plan and a catalog snapshot for future revisions."""
    output = plan.model_dump(mode="json")
    await save_json(storage, key, {"output": output})
    await save_json(
        storage, family, {"catalog": catalog.model_dump(mode="json"), "plan": output}
    )


async def _cached_plan(
    provider: AIProvider,
    base: AIRequest,
    catalog: DataSourceCatalog,
    required: set[str],
    storage: ArtifactStorage,
) -> EntityMappingPlan | None:
    """Reuse an exact plan or patch it under identical shared inputs."""
    key = _plan_key(base, provider, required)
    saved = await read_json(storage, key, DEFAULT_MAX_ARTIFACT_SIZE_BYTES)
    if saved and "output" in saved:
        try:
            plan = EntityMappingPlan.model_validate(saved["output"])
            _validate_plan(plan, catalog, required)
            return plan
        except ValidationError, DataDesignValidationError:
            pass
    family = _plan_family(base, provider, required)
    snapshot = await read_json(storage, family, DEFAULT_MAX_ARTIFACT_SIZE_BYTES)
    if not snapshot or not {"catalog", "plan"} <= snapshot.keys():
        return None
    plan = await _patch_plan(provider, base, snapshot, catalog, required, storage)
    if plan is not None:
        await _store_plan(storage, key, family, catalog, plan)
    return plan


async def prepare_plan(
    provider: AIProvider,
    request: AIRequest,
    catalog: DataSourceCatalog,
    requirement_ids: set[str],
    storage: ArtifactStorage,
) -> None:
    """Checkpoint a provisional plan without granting catalog approval."""
    base = _target_request(request, catalog)
    try:
        if await _cached_plan(provider, base, catalog, requirement_ids, storage):
            return
        result = await provider.generate(base)
        plan = EntityMappingPlan.model_validate(result.output)
        _validate_plan(plan, catalog, requirement_ids)
        await _store_plan(
            storage,
            _plan_key(base, provider, requirement_ids),
            _plan_family(base, provider, requirement_ids),
            catalog,
            plan,
        )
    except DomainError, OSError, ValidationError:
        logger.info("Target planning will resume after catalog approval.")


type _AssessmentPatch = Callable[
    [AIRequest, MappingAssessment, MappingValidationError],
    tuple[AIRequest, Callable[[MappingAssessment], MappingAssessment]] | None,
]


@dataclass
class _MappingRun:
    """Share a provider limit and usage ledger across one draft's checked calls."""

    provider: AIProvider
    request: AIRequest
    catalog: DataSourceCatalog
    requirement_ids: set[str]
    repair: MappingRepair | None
    storage: ArtifactStorage | None
    checkpoint_scope: str | None
    calls: list[AIResult] = dataclass_field(default_factory=list, init=False)
    semaphore: asyncio.Semaphore = dataclass_field(
        default_factory=lambda: asyncio.Semaphore(
            gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY
        ),
        init=False,
    )

    def batch_request(
        self, schema: type[StructuredOutput], prompt: str, sources: tuple[AISource, ...]
    ) -> AIRequest:
        """Keep recorded answers and review feedback in each scoped request."""
        request = self.request
        messages = tuple(
            m for m in request.messages if m.role == "user" or schema is MappingPlan
        )
        assessment = schema in (MappingAssessment, AssessmentRevision)
        return replace(
            request,
            response_schema=schema,
            sources=sources,
            system_instruction=(
                _assessment_instruction(request.system_instruction)
                if assessment
                else request.system_instruction
            )
            + "\n\n"
            + render_prompt("data_design/mapping_batch_messages", "task"),
            messages=messages + (AIMessage(role="user", text=prompt),),
            prompt_version=f"{request.prompt_version}-{schema.__name__}",
        )

    async def checked[T: StructuredOutput, R](
        self,
        base: AIRequest,
        check: Callable[[T], R],
        *,
        can_split: bool = False,
        assessment_rows: tuple[list[FieldMapping], list[FeatureFeasibility]]
        | None = None,
        assessment_patch: _AssessmentPatch | None = None,
    ) -> R:
        """Validate a generated mapping output and reuse it for identical inputs."""
        schema = base.response_schema
        provider, storage = self.provider, self.storage
        catalog, requirement_ids = self.catalog, self.requirement_ids
        key = None
        if schema is EntityMappingPlan:
            if storage is not None:
                cached = await _cached_plan(
                    provider, base, catalog, requirement_ids, storage
                )
                if cached is not None:
                    return check(cached)
                key = _plan_key(base, provider, requirement_ids)
        elif storage is not None and self.checkpoint_scope is not None:
            # The assessment prompt omits references and unaffected rows.
            identity = repr((self.checkpoint_scope, schema_digest(schema), base))
            if assessment_rows is not None:
                identity += repr(assessment_rows)
            elif schema is TargetFieldsPatch:
                identity += repr(self.repair.draft.mappings)
            digest = hashlib.sha256(identity.encode()).hexdigest()
            key = f"evidence/mapping/{digest}.json"
            saved = await read_json(storage, key, DEFAULT_MAX_ARTIFACT_SIZE_BYTES)
            if saved is not None:
                if can_split and saved.get("split") is True:
                    raise ProviderUnavailableError("provider_output_truncated")
                if "output" in saved:
                    try:
                        return check(schema.model_validate(saved["output"]))
                    except ValidationError, ProviderUnavailableError:
                        pass

        async def checkpoint(value: dict) -> None:
            """Save a validated mapping result under its request fingerprint."""
            if storage is not None and key is not None:
                try:
                    if schema is EntityMappingPlan and "output" in value:
                        await _store_plan(
                            storage,
                            key,
                            _plan_family(base, provider, requirement_ids),
                            catalog,
                            EntityMappingPlan.model_validate(value["output"]),
                        )
                    else:
                        await save_json(storage, key, value)
                except DomainError, OSError:
                    logger.warning("Could not save a mapping generation checkpoint.")

        current = base
        merge = None
        for attempt in range(3):
            result = None
            try:
                async with self.semaphore:
                    result = await provider.generate(
                        replace(
                            current,
                            recovery=self.repair is not None or attempt > 0,
                            thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL
                            if attempt
                            else current.thinking_level,
                        )
                    )
                self.calls.append(result)
                candidate = merge(result.output) if merge else result.output
                approved = check(candidate)
                if key is not None:
                    await checkpoint({"output": candidate.model_dump(mode="json")})
                return approved
            except ProviderUnavailableError as error:
                if can_split and error.error_code == "provider_output_truncated":
                    await checkpoint({"split": True})
                    raise
                if attempt == 2 or error.error_code != "provider_invalid_response":
                    raise
                if (
                    attempt == 0
                    and assessment_patch is not None
                    and isinstance(error, MappingValidationError)
                    and result
                    and isinstance(result.output, MappingAssessment)
                    and gemini_config.AIAE_MAPPING_SCOPED_REPAIR_ENABLED
                ):
                    patch = assessment_patch(base, result.output, error)
                    if patch:
                        current, merge = patch
                        continue
                previous = (
                    (AIMessage(role="assistant", text=result.output.model_dump_json()),)
                    if result and not merge
                    else ()
                )
                merge = None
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


def _assign_mapping_ids(
    rows: list[FieldMapping], prior: list[FieldMapping]
) -> list[FieldMapping]:
    """Preserve unchanged consumers first when a shared binding splits or merges."""

    def binding(row: FieldMapping) -> tuple[str, ...]:
        """Identify a source and destination independently of their consumers."""
        return row.source_id, row.source_field, row.target_entity_id, row.target_field

    exact = {(binding(m), frozenset(m.requirement_ids)): m.mapping_id for m in prior}
    ids = [exact.get((binding(m), frozenset(m.requirement_ids))) for m in rows]
    used = set(ids)
    remaining: dict[tuple[str, ...], list[str]] = {}
    for m in prior:
        if m.mapping_id not in used:
            remaining.setdefault(binding(m), []).append(m.mapping_id)
    for i, row in enumerate(rows):
        if ids[i] is None and (matches := remaining.get(binding(row))):
            ids[i] = matches.pop(0)
            used.add(ids[i])
    available = (f"MAP-{i:03}" for i in range(1, 1000) if f"MAP-{i:03}" not in used)
    return [
        row.model_copy(update={"mapping_id": key or next(available)})
        for row, key in zip(rows, ids, strict=True)
    ]


async def generate_mapping(
    provider: AIProvider,
    request: AIRequest,
    requirement_ids: set[str],
    progress: ProgressReporter | None,
    validate: Callable[[MappingFeasibilityDesign], object],
    evidence_sources: tuple[AISource, ...],
    *,
    repair: MappingRepair | None = None,
    storage: ArtifactStorage | None = None,
    checkpoint_scope: str | None = None,
) -> AIResult:
    """Repair individual groups before spending an attempt on full quality review."""
    catalog_source = next(
        s for s in request.sources if s.category == "data_source_catalog"
    )
    catalog = DataSourceCatalog.model_validate_json(catalog_source.content)
    edited_targets: frozenset[tuple[str, str]] = frozenset()
    size = sum(len(s.fields) for s in catalog.sources)
    by_entity = (
        repair is None
        and can_plan_entities(catalog)
        and any(s.category == "requirement_baseline" for s in request.sources)
    )
    if size <= _BATCH_SIZE and repair is None and not by_entity:
        return await provider.generate(
            replace(request, sources=compact_flow_sources(request.sources))
        )

    started = perf_counter()
    run = _MappingRun(
        provider, request, catalog, requirement_ids, repair, storage, checkpoint_scope
    )

    def check_plan(plan: MappingPlan) -> MappingPlan:
        """Validate target definitions and routes against this catalog."""
        return _validate_plan(plan, catalog, requirement_ids)

    if repair:
        entities = repair.draft.target_entities
        if repair.target_fields:
            scope = sorted(
                repair.target_fields, key=lambda pair: (pair[0], pair[1] or "")
            )
            ids = {entity_id for entity_id, _ in scope}
            report_progress(
                progress,
                stage="data_mapping",
                step="repairing_mapping",
                message=f"Revising field definitions in {len(ids)} target entities",
            )
            entities, fields, edited_targets = await run.checked(
                run.batch_request(
                    TargetFieldsPatch,
                    render_prompt(
                        "data_design/mapping_batch_messages",
                        "target_field_patch",
                        scope=json.dumps(scope),
                        entities=json.dumps(
                            [
                                entity.model_dump()
                                for entity in entities
                                if entity.entity_id in ids
                            ],
                            ensure_ascii=False,
                        ),
                    ),
                    compact_flow_sources(request.sources),
                ),
                lambda patch: repair.apply_target_patch(patch, catalog),
            )
            repair = replace(repair, fields=fields)
        plan = MappingPlan(
            target_entities=entities,
            design_rationale=repair.draft.design_rationale,
        )
        if repair.fields or not edited_targets:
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
        planning = (
            _target_request(request, catalog)
            if by_entity
            else run.batch_request(
                MappingPlan,
                render_prompt("data_design/mapping_batch_messages", "plan"),
                compact_flow_sources(request.sources),
            )
        )
        plan = await run.checked(planning, check_plan)
    selection = repair.catalog_slice(catalog) if repair else catalog
    groups = (
        _entity_groups(selection, plan, requirement_ids)
        if isinstance(plan, EntityMappingPlan)
        else _repair_groups(selection, repair)
        if repair
        else _balanced_groups(selection)
    )
    # Keep approved context and stories together with a slice of the catalog.
    # The complete original evidence remains available at planning and review.
    common = tuple(
        s
        for s in request.sources
        if s.category in {"context_package", "requirement_baseline"}
        or (repair is not None and s.category in SUPPLEMENTAL_DOCUMENTS)
    )
    # Share the target vocabulary with the stable evidence prefix. Each changing
    # catalog slice and its repair instructions stay outside the provider cache.
    plan_json = json.dumps(
        pack_rows(plan.model_dump(mode="json", exclude={"routes", "unmapped_fields"})),
        ensure_ascii=False,
        separators=(",", ":"),
    )
    shared_plan = AISource(
        uuid5(catalog_source.artifact_id, plan_json),
        "mapping-target-plan.json",
        "mapping_target_plan",
        "application/json",
        plan_json,
    )
    completed = 0

    async def map_part(group: DataSourceCatalog, depth: int = 0) -> list[MappingBatch]:
        """Map the assigned fields against the shared mapping plan."""
        fields: dict[str, set[str]] = {}
        for source in group.sources:
            fields.setdefault(source.source_id, set()).update(
                f.name for f in source.fields
            )

        routes = (
            [r for r in plan.routes if r.source_field in fields.get(r.source_id, ())]
            if isinstance(plan, EntityMappingPlan)
            else []
        )

        def check_group(batch: MappingBatch) -> MappingBatch:
            """Require the returned mappings to cover the assigned fields."""
            DataDesignRenderer.mapping_fields(
                plan.target_entities,
                batch.mappings,
                batch.unmapped_fields,
                fields,
                requirement_ids,
            )
            if routes:
                expected = {r.binding: set(r.requirement_ids) for r in routes}
                actual = {
                    (
                        m.source_id,
                        m.source_field,
                        m.target_entity_id,
                        m.target_field,
                    ): set(m.requirement_ids)
                    for m in batch.mappings
                }
                if len(actual) != len(batch.mappings) or actual != expected:
                    raise DataDesignValidationError(
                        "Keep every supplied binding and its requirement IDs unchanged."
                    )
            DataDesignRenderer.reference_ids(batch, evidence_sources)
            return batch

        scoped = replace(
            catalog_source, content=group.model_dump_json(), cacheable=False
        )
        prompt = render_prompt("data_design/mapping_batch_messages", "fields")
        context = common
        target_plan = shared_plan
        if routes:
            ids = {key for r in routes for key in r.requirement_ids}
            _, context = mapping_scope(common, ids, requirement_ids, propagate=False)
            entities = {r.target_entity_id for r in routes}
            target_plan = replace(
                shared_plan,
                content=json.dumps(
                    pack_rows(
                        {
                            "target_entities": [
                                e.model_dump()
                                for e in plan.target_entities
                                if e.entity_id in entities
                            ],
                        }
                    ),
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
            )
            prompt += "\n" + render_prompt(
                "data_design/mapping_batch_messages",
                "bindings",
                routes=json.dumps([r.model_dump() for r in routes], ensure_ascii=False),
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
            owners = {key for m in prior.mappings for key in m.requirement_ids}
            # A missing consumer cannot be found by following the old binding.
            # Include the disputed stories and retain full context when the
            # review could not localize a dependency.
            if (
                owners
                and not repair.whole_assessment
                and all(m.requirement_ids for m in prior.mappings)
            ):
                _, context = mapping_scope(
                    common,
                    owners | set(repair.feasibility_ids),
                    requirement_ids,
                    propagate=False,
                )
            if prior.mappings and len(groups) > 1:
                targets = {m.target_entity_id for m in prior.mappings}
                target_plan = replace(
                    shared_plan,
                    content=json.dumps(
                        pack_rows(
                            {
                                "target_entities": [
                                    e.model_dump()
                                    for e in plan.target_entities
                                    if e.entity_id in targets
                                ]
                            }
                        ),
                        ensure_ascii=False,
                        separators=(",", ":"),
                    ),
                )
            prompt += "\n" + render_prompt(
                "data_design/mapping_batch_messages",
                "reviewed_fields",
                prior=prior.model_dump_json(),
            )
        size = sum(len(source.fields) for source in group.sources)
        can_split = size > 1 and depth < _MAX_SPLIT_DEPTH
        try:
            return [
                await run.checked(
                    run.batch_request(
                        MappingBatch, prompt, (*context, target_plan, scoped)
                    ),
                    check_group,
                    can_split=can_split,
                )
            ]
        except ProviderUnavailableError as error:
            if not can_split or error.error_code != "provider_output_truncated":
                raise
            report_progress(
                progress,
                stage="data_mapping",
                step="drafting",
                message=f"Response cut short. Splitting the group of {size} fields",
            )
            # The parent has released its provider slot. Reuse the same limit
            # across recursive splits and the other still-running groups.
            parts = await run_independent(
                partial(map_part, part, depth + 1)
                for part in _groups(group, (size + 1) // 2)
            )
            return [batch for part in parts for batch in part]

    async def map_group(group: DataSourceCatalog) -> list[MappingBatch]:
        """Map one field group and report progress after validation."""
        nonlocal completed
        batches = await map_part(group)
        completed += 1
        report_progress(
            progress,
            stage="data_mapping",
            step="drafting",
            message=f"Mapped field group {completed} of {len(groups)}",
            chunks_completed=completed,
            chunks_total=len(groups),
        )
        return batches

    mapped = await run_independent(partial(map_group, group) for group in groups)
    batches = [batch for group in mapped for batch in group]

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
    mappings = _assign_mapping_ids(rows, repair.draft.mappings if repair else [])
    excluded = [row for batch in batches for row in batch.unmapped_fields]
    if isinstance(plan, EntityMappingPlan):
        excluded.extend(plan.unmapped_fields)
    # A table may span groups. Catch conflicting copies before asking for
    # feasibility, which cannot change the bindings.
    DataDesignRenderer.mapping_fields(
        plan.target_entities,
        mappings,
        excluded,
        {s.source_id: {f.name for f in s.fields} for s in catalog.sources},
        requirement_ids,
    )

    assessment_ids = (
        repair.affected_requirements(plan.target_entities, mappings, excluded)
        if repair and not repair.whole_assessment
        else requirement_ids
    )
    assessment_ids, assessment_sources = mapping_scope(
        (*common, catalog_source), assessment_ids, requirement_ids
    )
    retained_feasibility = (
        [
            row
            for row in repair.draft.feature_feasibility
            if row.requirement_id not in assessment_ids
        ]
        if repair
        else []
    )

    # Questions have no requirement IDs. Only a full assessment can retire one.
    retained_questions = (
        repair.draft.unresolved_questions if repair and retained_feasibility else []
    )

    reusable = (
        repair.reusable_assessments(assessment_ids, mappings, excluded)
        if repair
        else {}
    )

    def assemble(
        assessment: MappingAssessment | AssessmentRevision,
    ) -> MappingFeasibilityDesign:
        """Combine the validated plan, mappings, and feasibility decisions."""
        if isinstance(assessment, AssessmentRevision):
            assessment = assessment.expand(reusable)
        supplied = {row.requirement_id for row in assessment.feature_feasibility}
        if supplied != assessment_ids:
            missing = assessment_ids - supplied
            extra = supplied - assessment_ids
            raise MappingValidationError(
                "Return feasibility exactly for the requested requirement IDs. "
                f"Missing {sorted(missing)}, unexpected {sorted(extra)}.",
                section="feasibility",
                requirements=assessment_ids if extra else missing,
            )
        feasibility = [*retained_feasibility, *assessment.feature_feasibility]
        if repair is not None and (retained_feasibility or reusable):
            order = {
                row.requirement_id: i
                for i, row in enumerate(repair.draft.feature_feasibility)
            }
            feasibility.sort(
                key=lambda row: (
                    order.get(row.requirement_id, len(order)),
                    row.requirement_id,
                )
            )
        output = MappingFeasibilityDesign(
            target_entities=plan.target_entities,
            design_rationale=plan.design_rationale,
            mappings=mappings,
            unmapped_fields=excluded,
            feature_feasibility=feasibility,
            unresolved_questions=list(
                dict.fromkeys([*retained_questions, *assessment.unresolved_questions])
            ),
        )
        validate(output)
        return output

    def assessment_prompt(
        owners: set[str],
        prior: MappingAssessment | None = None,
        *,
        target_json: str | None = None,
    ) -> str:
        """Build a feasibility prompt from selected requirements and prior answers."""
        index = [
            m.model_dump(exclude={"source_references"})
            | (
                {"source_references": refs}
                if (
                    refs := [
                        ref
                        for ref in m.source_references
                        if ref.startswith("Recorded answer: ")
                    ]
                )
                else {}
            )
            for m in mappings
            if owners == requirement_ids or owners.intersection(m.requirement_ids)
        ]
        prompt = render_prompt(
            "data_design/mapping_batch_messages",
            "assessment",
            mappings=json.dumps(
                pack_rows(index), ensure_ascii=False, separators=(",", ":")
            ),
            plan=target_json or plan_json,
            excluded=json.dumps(
                [row.model_dump() for row in excluded], ensure_ascii=False
            ),
            required_ids=json.dumps(sorted(owners)),
        )
        previous = prior or (repair.draft if repair else None)
        if previous:
            rows = [
                row.model_dump()
                for row in previous.feature_feasibility
                if row.requirement_id in owners
            ]
            held = list(
                dict.fromkeys(
                    [
                        *retained_questions,
                        *(prior.unresolved_questions if prior else []),
                    ]
                )
            )
            prompt += "\n" + render_prompt(
                "data_design/mapping_batch_messages",
                "previous_assessment",
                previous=json.dumps(rows, ensure_ascii=False, separators=(",", ":")),
                questions=json.dumps(
                    [] if held else previous.unresolved_questions, ensure_ascii=False
                ),
            )
            if held:
                prompt += "\n" + render_prompt(
                    "data_design/mapping_batch_messages",
                    "retained_questions",
                    questions=json.dumps(held, ensure_ascii=False),
                )
        return prompt

    def assessment_patch(
        base: AIRequest, prior: MappingAssessment, error: MappingValidationError
    ) -> tuple[AIRequest, Callable[[MappingAssessment], MappingAssessment]] | None:
        """Retry local integrity failures before the first independent review."""
        if (
            error.section != "feasibility"
            or not error.requirements
            or not error.requirements < assessment_ids
        ):
            return None
        ids, sources = mapping_scope(
            (*common, catalog_source), set(error.requirements), requirement_ids
        )
        if not ids < assessment_ids:
            return None
        prompt = (
            assessment_prompt(ids, prior)
            + "\n"
            + render_prompt(
                "data_design/mapping_batch_messages", "repair", issue=error.detail
            )
        )
        scoped = replace(
            base,
            sources=compact_flow_sources(sources, index_citations=True),
            messages=(*base.messages[:-1], AIMessage(role="user", text=prompt)),
        )

        def merge(update: MappingAssessment) -> MappingAssessment:
            """Replace exactly the requested assessments and preserve open questions."""
            edits = {r.requirement_id: r for r in update.feature_feasibility}
            if edits.keys() != ids or len(edits) != len(update.feature_feasibility):
                raise DataDesignValidationError(
                    "Correct each requested requirement exactly once."
                )
            by_id = {r.requirement_id: r for r in prior.feature_feasibility}
            return MappingAssessment(
                feature_feasibility=list((by_id | edits).values()),
                unresolved_questions=list(
                    dict.fromkeys(
                        [*prior.unresolved_questions, *update.unresolved_questions]
                    )
                ),
            )

        return scoped, merge

    async def assess(owners: set[str]) -> MappingAssessment:
        """Read only the final, validated bindings for the assigned requirements."""
        selected = [m for m in mappings if owners.intersection(m.requirement_ids)]
        fields = frozenset((m.source_id, m.source_field) for m in selected)
        sliced = replace(
            catalog_source, content=slice_fields(catalog, fields).model_dump_json()
        )
        _, sources = mapping_scope(
            (*common, sliced), owners, requirement_ids, propagate=False
        )
        targets = {m.target_entity_id for m in selected}
        target_json = json.dumps(
            pack_rows(
                {
                    "target_entities": [
                        e.model_dump()
                        for e in plan.target_entities
                        if e.entity_id in targets
                    ]
                }
            ),
            ensure_ascii=False,
            separators=(",", ":"),
        )

        def check(part: MappingAssessment) -> MappingAssessment:
            """Require one verdict per assigned requirement and verify its mappings."""
            ids = [f.requirement_id for f in part.feature_feasibility]
            if set(ids) != owners or len(ids) != len(owners):
                raise DataDesignValidationError(
                    "Return exactly one verdict per assigned requirement."
                )
            for row in part.feature_feasibility:
                allowed = {
                    m.mapping_id
                    for m in selected
                    if row.requirement_id in m.requirement_ids
                }
                if not set(row.mapping_ids) <= allowed or (
                    row.status == "fully_feasible"
                    and (row.additional_data_needed or set(row.mapping_ids) != allowed)
                ):
                    raise DataDesignValidationError(
                        f"Check evidence and decisions for {row.requirement_id}."
                    )
            return part

        return await run.checked(
            run.batch_request(
                MappingAssessment,
                assessment_prompt(owners, target_json=target_json),
                compact_flow_sources(sources, index_citations=True),
            ),
            check,
            assessment_rows=(mappings, retained_feasibility),
            assessment_patch=assessment_patch,
        )

    if by_entity and len(assessment_ids) > 3:
        groups_by_owner = [
            set(ids) for ids in batched(sorted(assessment_ids), 3, strict=False)
        ]
        parts = await run_independent(
            partial(assess, group) for group in groups_by_owner
        )
        design = assemble(
            MappingAssessment(
                feature_feasibility=[
                    f for part in parts for f in part.feature_feasibility
                ],
                unresolved_questions=[
                    q for part in parts for q in part.unresolved_questions
                ],
            )
        )
    else:
        prompt = assessment_prompt(assessment_ids)
        if reusable:
            prompt += "\n" + render_prompt(
                "data_design/mapping_batch_messages",
                "assessment_revision",
                eligible=json.dumps(sorted(reusable)),
            )
        design = await run.checked(
            run.batch_request(
                AssessmentRevision if reusable else MappingAssessment,
                prompt,
                compact_flow_sources(assessment_sources, index_citations=True),
            ),
            assemble,
            assessment_rows=(mappings, retained_feasibility),
            assessment_patch=assessment_patch,
        )
    calls = run.calls
    return replace(
        calls[-1]
        if calls
        else AIResult(design, "saved-draft", request.model, 0, 0, 0, ""),
        output=design,
        input_token_count=sum(r.input_token_count or 0 for r in calls),
        output_token_count=sum(r.output_token_count or 0 for r in calls),
        cached_input_token_count=sum(r.cached_input_token_count or 0 for r in calls),
        latency_ms=int((perf_counter() - started) * 1000),
        response_hash=hashlib.sha256(design.model_dump_json().encode()).hexdigest(),
    )
