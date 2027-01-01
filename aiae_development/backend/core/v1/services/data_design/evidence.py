"""Assemble exact evidence for Data Design generation.

The service binds every generation to approved lifecycle artifacts, the generated
source inventory, immutable uploaded objects, review feedback and an input fingerprint.
"""

import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass, replace
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AISource
from core.v1.services.agents.runtime.decision_evidence import (
    answered_question_keys,
    question_key,
)
from core.v1.services.agents.runtime.progress import ProgressReporter
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceContextBuilder,
    SourceFingerprintState,
)
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.data_design.model_integrity import GeneratedCreationField
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    EntityRelationshipDesign,
    FeatureFeasibility,
    FieldMapping,
    MappingFeasibilityDesign,
)
from core.v1.services.lifecycle.decision_context import load_decision_messages
from core.v1.services.lifecycle.evidence_index import index_inputs
from core.v1.services.lifecycle.evidence_queries import (
    latest_artifact_object,
    require_approved_artifacts,
)
from core.v1.services.lifecycle.evidence_service import (
    ArtifactEvidenceService,
    comments_since_artifact,
)
from core.v1.services.lifecycle.execution_service import ExecutionService
from core.v1.services.lifecycle.review_draft import (
    FLOW_REVIEW_PENDING,
    RECHECK_FLOW,
    review_metadata,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.data_design import DataDesignStep
from model.api.v1.revision_scope import message_selection
from model.database.v1 import (
    Approval,
    ApprovalInput,
    Artifact,
    ArtifactObject,
    Conversation,
    Execution,
    Message,
    System,
)
from utils.v1.enum import (
    ArtifactClassification,
    ArtifactStorageStatus,
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
)
from utils.v1.errors import ConflictError


def entity_projection(
    model: EntityRelationshipDesign, entities: set[str]
) -> EntityRelationshipDesign:
    """Retain every relationship endpoint and every uniqueness and recovery key."""
    known = {e.entity_id for e in model.entities}
    if len(known) != len(model.entities) or not entities <= known:
        raise ValueError("Unknown entity")
    keys = {(r.from_entity_id, r.from_field) for r in model.relationships}
    keys.update((r.to_entity_id, r.to_field) for r in model.relationships)
    full = entities | {r.entity_id for r in model.recovery_records}
    available = {(e.entity_id, f.name) for e in model.entities for f in e.fields}
    if not keys <= available or not full <= known:
        raise ValueError("Unknown entity or relationship endpoint")
    selected = []
    for entity in model.entities:
        if entity.entity_id in full or entity.unique_rules:
            selected.append(entity)
            continue
        fields = [
            f
            for f in entity.fields
            if f.primary_key
            or f.unique
            or (entity.entity_id, f.name) in keys
            or f.evidence_status != "approved"
        ]
        selected.append(
            entity.model_copy(update={"fields": fields}) if fields else entity
        )
    return model.model_copy(update={"entities": selected})


def _open_questions_only(source: AISource, answered: set[str]) -> AISource:
    """Project recorded replies onto prompt copies, preserving approved history."""
    if source.category not in {
        "data_source_catalog",
        "data_mapping_feasibility",
        "data_flow_design",
        "entity_relationship_design",
    } or not isinstance(source.content, str):
        return source
    try:
        data = json.loads(source.content)
    except ValueError, RecursionError:
        return source
    questions = data.get("unresolved_questions") if isinstance(data, dict) else None
    if not isinstance(questions, list) or not all(
        isinstance(q, str) for q in questions
    ):
        return source
    pending = [q for q in questions if question_key(q) not in answered]
    if pending == questions:
        return source
    data["unresolved_questions"] = pending
    return replace(
        source, content=json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    )


_CONTEXT_CITATION = re.compile(
    r"\[[^\[\]\n]{1,255} \| [0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\](?=\s*$)", re.M
)


def _context_references(text: str, *, heading: str = "") -> str:
    """Store repeated trailing document citations once, keeping every claim inline."""
    if "[cite-" in text:
        return text
    counts = Counter(_CONTEXT_CITATION.findall(text))
    refs = {key: f"[cite-{i}]" for i, (key, n) in enumerate(counts.items(), 1) if n > 1}
    if not refs:
        return text
    compact = _CONTEXT_CITATION.sub(lambda m: refs.get(m[0], m[0]), text)
    compact += (
        "\n\n" + heading + "\n".join(f"{tag} = {key}" for key, tag in refs.items())
    )
    return compact if len(compact) < len(text) else text


def compact_prompt_flow(
    source: AISource, *, index_citations: bool = True
) -> AISource:
    """Compact canonical data_flow_design JSON for outbound LLM prompts only."""
    if (
        source.category != "data_flow_design"
        or source.media_type != "application/json"
        or not isinstance(source.content, str)
    ):
        return source
    from core.v1.services.data_design.flow_scope import pack_scenario_routes

    candidate = source
    if index_citations:
        try:
            original = json.loads(source.content)
            graph = DataFlowDesign.model_validate(original)
        except ValueError, RecursionError:
            return source
        if graph.model_dump(mode="json") != original:
            return source
        candidate = replace(
            source, content=indexed_flow_prompt(graph, tables=True)
        )
    else:
        candidate = compact_flow_sources((source,), include_flow=True)[0]
    candidate = pack_scenario_routes(candidate)
    if len(candidate.content.encode()) < len(source.content.encode()):
        return candidate
    return source


def design_prompt_sources(
    sources: tuple[AISource, ...],
    messages: tuple[AIMessage, ...] = (),
    *,
    preserve_case_views: bool = False,
) -> tuple[AISource, ...]:
    """Compact the graph and tables for prompts only."""
    answered = answered_question_keys(messages)
    result = []
    for source in sources:
        if answered:
            source = _open_questions_only(source, answered)
        if source.category == "data_flow_design" and isinstance(source.content, str):
            try:
                original = json.loads(source.content)
                graph = DataFlowDesign.model_validate(original)
            except ValueError, RecursionError:
                pass  # Unrecognized prior formats must keep their original evidence.
            else:
                if graph.model_dump(mode="json") == original:
                    target_graph = (
                        graph
                        if preserve_case_views
                        and any(v.scenario_ids for v in graph.workflows or ())
                        else graph.business_flow()
                    )
                    source = replace(
                        source,
                        content=indexed_flow_prompt(target_graph, tables=True),
                    )
        result.append(source)
    packed = compact_flow_sources(tuple(result), include_er=True)
    # Keep the citation register local to each prompt copy.
    return tuple(
        _index_table_citations(s)
        if s.category == "entity_relationship_design"
        else compact_review_mapping(s)
        for s in compact_mapping_sources(packed)
    )


# The renderer appends story-level exclusions directly after the last scenario.
# Stop before that list as well as before the next Markdown section.
FLOW_SCENARIO_SECTIONS = re.compile(
    r"^### (REQ-\d+-SC-\d+)\b[^\n]*(?:\n(?!#{2,} |- \*\*Exclusions:\*\*)[^\n]*)*\n?",
    re.M,
)


def scope_flow_baseline(baseline: str, keys: set[str]) -> str:
    """Keep the approved stories and acceptance cases needed for a local review."""
    return scope_flow_baselines(baseline, [keys])[0]


def verified_flow_baseline(baseline: str, keys: set[str]) -> str | None:
    """Distinguish a complete dependency closure from an unsafe scope fallback."""
    return _flow_baseline_scopes(baseline, [keys])[0]


_FLOW_RULE_ID = re.compile(r"\bREQ-\d+(?:-SC-\d+)?\b")


def _flow_dependencies(
    sections: list[tuple[str | None, str]],
) -> tuple[dict[str, set[str]], dict[str, set[str]], set[str]] | None:
    """Index each link under its owner and reject ambiguous identities."""
    dependencies: dict[str, set[str]] = {}
    children: dict[str, set[str]] = {}
    shared: set[str] = set()
    for owner, text in sections:
        if owner is None:
            if FLOW_SCENARIO_SECTIONS.search(text):
                return None
            shared.update(_FLOW_RULE_ID.findall(text))
            continue
        if owner in dependencies:
            return None
        body = FLOW_SCENARIO_SECTIONS.sub("", text)
        dependencies[owner] = set(_FLOW_RULE_ID.findall(body)) - {owner}
        children[owner] = set()
        if re.search(r"(?m)^- \*\*Type:\*\* (?!functional$|business$)\S", body):
            shared.add(owner)
        for case in FLOW_SCENARIO_SECTIONS.finditer(text):
            key = case[1]
            if key in dependencies or key.partition("-SC-")[0] != owner:
                return None
            children[owner].add(key)
            dependencies[key] = set(_FLOW_RULE_ID.findall(case[0])) - {key, owner}
    return dependencies, children, shared


def _flow_evidence_ids(
    keys: set[str],
    shared: set[str],
    dependencies: dict[str, set[str]],
    children: dict[str, set[str]],
) -> set[str] | None:
    """Follow dependencies transitively and retain all cases of a linked story."""
    if not keys or keys - dependencies.keys():
        return None
    pending = list(keys | shared)
    for owner in shared:
        pending.extend(children.get(owner, ()))
    visible = set()
    while pending:
        key = pending.pop()
        if key in visible:
            continue
        if key not in dependencies:
            return None
        visible.add(key)
        if "-SC-" in key:
            pending.append(key.partition("-SC-")[0])
        for link in dependencies[key]:
            pending.append(link)
            pending.extend(children.get(link, ()))
    return visible


def scope_flow_baselines(baseline: str, groups: list[set[str]]) -> list[str]:
    """Index approved stories once across batches and preserve shared sections."""
    return [
        baseline if scoped is None else scoped
        for scoped in _flow_baseline_scopes(baseline, groups)
    ]


def _flow_baseline_scopes(baseline: str, groups: list[set[str]]) -> list[str | None]:
    """Return no projection for unknown owners, ambiguous IDs or dangling links."""
    if not groups:
        return []
    sections = []
    for section in re.split(r"(?m)(?=^## )", baseline):
        match = re.match(r"## (REQ-\d+)\b", section)
        sections.append((match[1] if match else None, section))
    index = _flow_dependencies(sections)
    if index is None:
        return [None] * len(groups)
    dependencies, children, shared = index
    result = []
    for keys in groups:
        visible = _flow_evidence_ids(keys, shared, dependencies, children)
        if visible is None:
            result.append(None)
            continue
        scoped = "".join(
            s for owner, s in sections if owner is None or owner in visible
        )
        result.append(
            FLOW_SCENARIO_SECTIONS.sub(
                lambda m, keep=visible: m[0] if m[1] in keep else "", scoped
            )
        )
    return result


def indexed_flow_prompt(
    graph: DataFlowDesign, *, tables: bool = False, editing: bool = False
) -> str:
    """Index repeated citation IDs without omitting locators or branch conditions."""
    text = graph.prompt_json()
    data = json.loads(text)
    ids = {}
    for step in data["steps"]:
        step["evidence"] = [
            [ids.setdefault(ref["artifact_id"], len(ids) + 1), ref["locator"]]
            for ref in step["evidence"]
        ]
    data["evidence_key"] = {
        "columns": ["source_number", "locator"],
        "artifact_ids": {number: key for key, number in ids.items()},
    }
    if editing:
        # A list of unique IDs would still require copying every UUID.
        if len(ids) == sum(len(step.evidence) for step in graph.steps):
            return flow_table_prompt(text) if tables else text
        data["evidence_key"]["output"] = (
            "Source numbers apply only to this input. Return each artifact_id "
            "as the original full UUID and include its exact locator."
        )
        if tables:
            return _packed_flow_table(data, text)
    compact = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    result = compact if len(compact.encode()) < len(text.encode()) else text
    return flow_table_prompt(result) if tables else result


def flow_table_prompt(text: str) -> str:
    """Share column names in a complete graph or a scoped scenario excerpt."""
    return _packed_flow_table(json.loads(text), text)


def _packed_flow_table(data: dict, text: str) -> str:
    """Pack a private prompt copy without another encode and decode cycle."""
    # These typed arrays are omitted only when empty. Restore their defaults
    # on this private copy so rows with writes and extra runs share columns.
    for group, fields in (
        ("steps", ("record_writes",)),
        ("scenario_paths", ("required_step_ids", "additional_runs")),
    ):
        rows = data.get(group, [])
        for field in fields:
            if any(field in row for row in rows):
                for row in rows:
                    row.setdefault(field, [])
    packed = packed_evidence(data)
    return packed if len(packed.encode()) < len(text.encode()) else text


def _flow_references(source: AISource, data: dict) -> tuple[AISource, dict]:
    """Only replace repeated workflow branches when every saved field survives."""
    if not data.get("workflows") or "branch_key" in data:
        return source, data
    try:
        graph = DataFlowDesign.model_validate(data)
    except ValidationError:
        return source, data
    if graph.model_dump(mode="json") != data:
        return source, data
    text = graph.prompt_json()
    if len(text.encode()) >= len(str(source.content).encode()):
        return source, data
    return replace(source, content=text), json.loads(text)


def pack_rows(value: object) -> object:
    """Write repeated object keys once and keep values in column order."""
    if isinstance(value, dict):
        return {key: pack_rows(item) for key, item in value.items()}
    if not isinstance(value, list):
        return value
    if len(value) > 1 and isinstance(value[0], dict) and value[0]:
        columns = list(value[0])
        if all(
            isinstance(row, dict) and row.keys() == value[0].keys() for row in value
        ):
            return {
                "columns": columns,
                "rows": [[pack_rows(row[key]) for key in columns] for row in value],
            }
    return [pack_rows(item) for item in value]


def packed_evidence(data: object) -> str:
    """Share column labels without changing the order of records or values."""
    return json.dumps(
        {
            "format": "Read each row in the order of the listed columns.",
            "evidence": pack_rows(data),
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )


def compact_mapping_sources(sources: tuple[AISource, ...]) -> tuple[AISource, ...]:
    """Share repeated citations without altering the catalog used for field grouping."""
    return tuple(
        replace(
            s,
            content=_context_references(
                s.content,
                heading="## Citation key\n"
                if s.category == "requirement_baseline"
                else "",
            ),
        )
        if s.category in {"context_package", "requirement_baseline"}
        and isinstance(s.content, str)
        else s
        for s in sources
    )


def _index_citations(source: AISource) -> AISource:
    """Share repeated source references inside packed tables for flow prompts."""
    if source.category not in {
        "data_source_catalog",
        "data_mapping_feasibility",
    }:
        return source
    return _index_table_citations(source)


def _index_table_citations(source: AISource) -> AISource:
    """Share repeated table citations within a single evidence document."""
    if not isinstance(source.content, str):
        return source
    # Legacy ER rationales and ungrouped fields can carry their own aliases.
    if source.category == "entity_relationship_design" and "[ref-" in source.content:
        return source
    try:
        data = json.loads(source.content)
    except ValueError, RecursionError:
        return source
    if (
        not isinstance(data, dict)
        or set(data) != {"format", "evidence"}
        or not isinstance(data["format"], str)
    ):
        return source
    cells = []
    pending = [data["evidence"]]
    while pending:
        value = pending.pop()
        if isinstance(value, list):
            pending.extend(value)
        if not isinstance(value, dict):
            continue
        pending.extend(value.values())
        columns = value.get("columns")
        if (
            not isinstance(columns, list)
            or "source_references" not in columns
            or not isinstance(value.get("rows"), list)
        ):
            continue
        column = columns.index("source_references")
        for row in value["rows"]:
            if (
                not isinstance(row, list)
                or len(row) != len(columns)
                or not isinstance(row[column], list)
                or not all(isinstance(ref, str) for ref in row[column])
            ):
                return source
            cells.append(row[column])
    counts = Counter(ref for cell in cells for ref in cell)
    if not cells or any(ref.startswith("[ref-") for ref in counts):
        return source
    refs = {
        ref: f"[ref-{i}]"
        for i, (ref, count) in enumerate(counts.items(), 1)
        if count > 1 and len(ref) > 24
    }
    if not refs:
        return source
    for cell in cells:
        cell[:] = [refs.get(ref, ref) for ref in cell]
    data["citation_key"] = {label: ref for ref, label in refs.items()}
    data["format"] += " Resolve [ref-N] in source_references using citation_key."
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return (
        replace(source, content=text)
        if len(text.encode()) < len(source.content.encode())
        else source
    )


def flow_mapping_evidence(
    sources: tuple[AISource, ...],
    originals: tuple[AISource, ...],
    dependencies: set[str],
) -> tuple[AISource, ...]:
    """Scope a patch to relevant mappings, retaining the complete entity contracts."""
    category = "data_mapping_feasibility"
    if not any(s.category == category for s in sources):
        return sources
    original = [s for s in originals if s.category == category]
    if len(original) != 1 or not isinstance(original[0].content, str):
        return sources
    try:
        design = MappingFeasibilityDesign.model_validate_json(original[0].content)
    except ValidationError:
        return sources
    owners = {key for key in dependencies if key.startswith("REQ-")}
    features = [f for f in design.feature_feasibility if f.requirement_id in owners]
    if not owners or owners != {f.requirement_id for f in features}:
        return sources
    required = {key for f in features for key in f.mapping_ids} | {
        key for key in dependencies if key.startswith("MAP-")
    }
    mappings = [
        m
        for m in design.mappings
        if not m.requirement_ids
        or owners.intersection(m.requirement_ids)
        or m.mapping_id in required
        or m.target_entity_id in dependencies
        or m.source_id in dependencies
    ]
    if not required.issubset(m.mapping_id for m in mappings):
        return sources
    patch = design.model_copy(
        update={"mappings": mappings, "feature_feasibility": features}
    )
    source = replace(original[0], content=patch.model_dump_json(), cacheable=False)
    (packed,) = compact_flow_sources((source,), index_citations=True)
    return tuple(
        packed
        if s.artifact_id == source.artifact_id and len(packed.content) < len(s.content)
        else s
        for s in sources
    )


def compact_review_mapping(source: AISource) -> AISource:
    """Share identical mapping context without dropping exceptions or changing order."""
    if source.category != "data_mapping_feasibility" or not isinstance(
        source.content, str
    ):
        return source
    try:
        data = json.loads(source.content)
        table = data["evidence"]["mappings"]
        if (
            not isinstance(data["format"], str)
            or set(table) != {"columns", "rows"}
            or table["columns"] != list(FieldMapping.model_fields)
            or not isinstance(table["rows"], list)
            or not all(isinstance(row, list) for row in table["rows"])
        ):
            return source
        rows = [dict(zip(table["columns"], row, strict=True)) for row in table["rows"]]
        if len(rows) < 2:
            return source
        for row in rows:
            FieldMapping.model_validate(row, strict=True)
        data["format"] += (
            " In mappings, shared values apply to every row of their group."
        )
        if all(row["source_field"] == row["target_field"] for row in rows):
            data["format"] += " Every mapping's target_field equals its source_field."
            for row in rows:
                del row["target_field"]
        features = data["evidence"]["feature_feasibility"]
        if (
            isinstance(features, dict)
            and set(features) == {"columns", "rows"}
            and features["columns"] == list(FeatureFeasibility.model_fields)
            and isinstance(features["rows"], list)
        ):
            columns = features["columns"]
            owner = columns.index("requirement_id")
            links = columns.index("mapping_ids")
            by_owner: dict[str, list[str]] = {}
            for row in rows:
                for key in set(row["requirement_ids"]):
                    by_owner.setdefault(key, []).append(row["mapping_id"])
            if all(
                isinstance(row, list)
                and len(row) == len(columns)
                and row[links] == by_owner.get(row[owner], [])
                for row in features["rows"]
            ):
                data["format"] += (
                    " Each feature's mapping_ids are all mapping IDs, in row order,"
                    " whose requirement_ids include that feature's requirement_id."
                )
                columns.pop(links)
                for row in features["rows"]:
                    row.pop(links)
        groups = []
        for row in rows:
            shared = {
                key: row.pop(key)
                for key in (
                    "source_id",
                    "target_entity_id",
                    "status",
                    "source_references",
                )
            }
            if not groups or shared != groups[-1]["shared"]:
                groups.append({"shared": shared, "rows": []})
            groups[-1]["rows"].append(list(row.values()))
        data["evidence"]["mappings"] = {"columns": list(rows[0]), "groups": groups}
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    except ValueError, TypeError, KeyError, IndexError, RecursionError:
        return source
    return (
        replace(source, content=text)
        if len(text.encode()) < len(source.content.encode())
        else source
    )


def flow_prompt_sources(sources: tuple[AISource, ...]) -> tuple[AISource, ...]:
    """Compact provider inputs only, preserving artifact and checkpoint identities."""
    return tuple(_index_citations(s) for s in compact_mapping_sources(sources))


def compact_flow_sources(
    sources: tuple[AISource, ...],
    *,
    include_flow: bool = False,
    include_er: bool = False,
    index_citations: bool = False,
) -> tuple[AISource, ...]:
    """Pack approved design evidence for the provider without changing saved values."""

    categories = {
        "data_source_catalog",
        "data_mapping_feasibility",
        "architecture_design",
    }
    if include_flow:
        categories.add("data_flow_design")
    if include_er:
        categories.add("entity_relationship_design")
    compact = []
    for source in sources:
        if (
            source.category in categories
            and source.media_type == "application/json"
            and isinstance(source.content, str)
        ):
            try:
                original = json.loads(source.content)
                if isinstance(original, dict) and set(original) in (
                    {"format", "evidence"},
                    {"format", "evidence", "citation_key"},
                ):
                    compact.append(source)
                    continue
                if source.category == "data_flow_design" and isinstance(original, dict):
                    source, original = _flow_references(source, original)
                encoded = packed_evidence(original)
                unpacked = json.dumps(
                    original, ensure_ascii=False, separators=(",", ":")
                )
            except ValueError, RecursionError:
                pass
            else:
                if len(encoded.encode()) < len(unpacked.encode()):
                    source = replace(source, content=encoded)
        compact.append(source)
    # Downstream design consumers can share the same compact source register
    # as ER review. Keep raw catalogs intact for field-level assignment.
    if include_er or index_citations:
        return tuple(map(_index_citations, compact))
    return tuple(compact)


@dataclass(frozen=True, slots=True)
class EvidenceItem:
    """Identify and expose one immutable artifact used for generation."""

    artifact_id: UUID
    object_id: UUID
    checksum_sha256: str
    source: AISource


@dataclass(frozen=True, slots=True)
class DataDesignEvidence:
    """Hold exact artifacts, uploaded sources and reviewer feedback."""

    system_version_id: UUID
    classification: ArtifactClassification
    fingerprint: str
    inputs: tuple[EvidenceItem, ...]
    raw_context: SourceContext | None
    review_messages: tuple[AIMessage, ...]
    prior: EvidenceItem | None
    source_artifact_ids: list[UUID] | None = None
    decision_messages: tuple[AIMessage, ...] = ()
    previous_mapping: AISource | None = None
    catalog_answers: tuple[tuple[str, str], ...] = ()
    prior_reviewed: bool = False
    output_artifact_id: UUID | None = None
    flow_repair_messages: tuple[AIMessage, ...] = ()
    generated_write: GeneratedCreationField | None = None

    @property
    def generated_write_messages(self) -> tuple[AIMessage, ...]:
        """Give writers and independent reviewers the same verified ER proposal."""
        if self.generated_write is None:
            return ()
        return (
            AIMessage(
                "user",
                render_prompt(
                    "data_design/evidence_messages",
                    "verified_flow_write",
                    binding=self.generated_write.model_dump_json(),
                ),
            ),
        )

    @property
    def generation_messages(self) -> tuple[AIMessage, ...]:
        """Supply prior decisions separately from feedback on this artifact."""
        return (
            *self.decision_messages,
            *self.review_messages,
            *self.flow_repair_messages,
            *self.generated_write_messages,
        )


async def _same_design_inputs(
    session: AsyncSession,
    conversation: Conversation,
    prior: EvidenceItem,
    inputs: tuple[EvidenceItem, ...],
    raw_context: SourceContext | None,
    gate_key: str,
) -> bool:
    """Only reuse a published design reviewed against the identical objects."""
    rows = await session.execute(
        select(
            ApprovalInput.artifact_id,
            ApprovalInput.artifact_object_id,
            ApprovalInput.input_hash,
        )
        .join(Approval, Approval.id == ApprovalInput.approval_id)
        .join(Execution, Execution.output_artifact_id == Approval.subject_id)
        .where(
            Approval.subject_id == prior.artifact_id,
            Approval.gate_key == gate_key,
            Approval.scope_text.is_distinct_from(FLOW_REVIEW_PENDING),
            Approval.system_version_id == conversation.system_version_id,
            Execution.thread_id == str(conversation.id),
            Execution.status.in_(("succeeded", "completed")),
        )
    )
    expected = {(i.artifact_id, i.object_id, i.checksum_sha256) for i in inputs}
    if raw_context:
        expected.update(
            (i.artifact_id, i.object_id, i.checksum_sha256)
            for i in raw_context.object_identities
        )
    return bool(expected) and set(rows) == expected


async def _prior_mapping(
    session: AsyncSession, system_id: UUID, flow: Artifact, mapping: Artifact
) -> tuple[Artifact, ArtifactObject] | None:
    """Look up only the exact mapping pinned to this flow's earlier approval."""
    rows = (
        (
            await session.execute(
                select(Artifact, ArtifactObject)
                .join(ApprovalInput, ApprovalInput.artifact_id == Artifact.id)
                .join(Approval, Approval.id == ApprovalInput.approval_id)
                .join(
                    ArtifactObject,
                    ArtifactObject.id == ApprovalInput.artifact_object_id,
                )
                .where(
                    Approval.system_id == system_id,
                    Approval.system_version_id == flow.introduced_in_version_id,
                    Approval.subject_id == flow.id,
                    # A new mapping invalidates the previous flow. Its old input
                    # identifies cited rows only and never supplies approval.
                    Approval.status.in_(("approved", "invalidated")),
                    ApprovalInput.system_id == system_id,
                    ApprovalInput.input_role == mapping.kind,
                    ApprovalInput.input_hash == ArtifactObject.checksum_sha256,
                    Artifact.system_id == system_id,
                    Artifact.kind == mapping.kind,
                    ArtifactObject.artifact_id == Artifact.id,
                    ArtifactObject.storage_status == ArtifactStorageStatus.AVAILABLE,
                )
            )
        )
        .unique()
        .all()
    )
    if len(rows) != 1 or rows[0][0].id == mapping.id:
        return None
    return rows[0][0], rows[0][1]


class DataDesignEvidenceService:
    """Load and fingerprint the complete evidence for one Data Design step."""

    @staticmethod
    async def load(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        storage: ArtifactStorage,
        *,
        step: DataDesignStep,
        input_kinds: tuple[str, ...],
        output_kind: str,
        progress: ProgressReporter | None = None,
        source_artifact_ids: list[UUID] | None = None,
        check_reviewed_parent: bool = False,
    ) -> DataDesignEvidence:
        """Load stage inputs and original documents for a generation attempt."""
        scope = await ConversationScopeService.load_visible(
            session, principal, system_id, conversation_id=conversation_id
        )
        conversation = scope.conversation
        assert conversation is not None
        DataDesignEvidenceService.require_current(scope.system, conversation)
        from core.v1.services.data_design.specs import SPECS

        order = tuple(SPECS)
        prior_kinds = tuple(
            dict.fromkeys(
                kind
                for prior_step in order[: order.index(step)]
                for kind in (*SPECS[prior_step].input_kinds, SPECS[prior_step].kind)
            )
        )
        required_kinds = tuple(dict.fromkeys((*prior_kinds, *input_kinds)))
        rows_by_kind = await DataDesignEvidenceService._input_rows(
            session,
            system_id,
            conversation.system_version_id,
            conversation_id,
            required_kinds,
        )
        await DataDesignEvidenceService._require_lineage_fresh(
            session,
            system_id,
            conversation.system_version_id,
            conversation_id,
            step,
            rows_by_kind,
        )
        rows = [rows_by_kind[kind] for kind in input_kinds]
        comments = await DataDesignEvidenceService._comments(
            session, conversation_id, step
        )
        prior_row = await latest_artifact_object(
            session, system_id, conversation.system_version_id, output_kind
        )
        previous = None
        if step is DataDesignStep.FLOW and prior_row and not comments:
            previous = await _prior_mapping(
                session,
                system_id,
                prior_row[0],
                rows_by_kind["data_mapping_feasibility"][0],
            )
        catalog = (
            prior_row
            if step is DataDesignStep.SOURCES
            else rows_by_kind.get("data_source_catalog")
        )
        if source_artifact_ids is None and catalog is not None:
            source_artifact_ids = await DataDesignEvidenceService.selected_source_ids(
                session, system_id, conversation.system_version_id, catalog[0].id
            )
        # Snapshot answers for this run without invalidating prior approval lineage.
        included: list[tuple[str, str]] = []
        decision_messages = await load_decision_messages(
            session,
            system_id,
            conversation.system_version_id,
            included_answers=included,
        )
        await session.commit()
        raw_context = await SourceContextBuilder().build(
            session,
            principal,
            system_id,
            conversation.system_version_id,
            storage,
            source_artifact_ids,
            large_corpus=True,
            reuse_clarification=True,
            include_message_sources=False,
            progress=progress,
            progress_stage="data_mapping"
            if step is DataDesignStep.SOURCES
            else f"data_{step.value}",
        )
        approved = rows if prior_row is None else [*rows, prior_row]
        if previous:
            approved.append(previous)
        texts = await ArtifactEvidenceService.read_texts(
            storage, [obj for _, obj in approved]
        )
        items = [
            DataDesignEvidenceService._item(*row, text)
            for row, text in zip(approved, texts, strict=True)
        ]
        previous_mapping = items.pop().source if previous else None
        prior = items.pop() if prior_row is not None else None
        inputs = await index_inputs(
            storage, conversation.system_version_id, tuple(items)
        )
        classification = ArtifactClassification.most_restrictive(
            *(ArtifactClassification(row[0].classification) for row in rows),
            *((raw_context.classification,) if raw_context is not None else ()),
        )
        fingerprint = DataDesignEvidenceService._fingerprint(
            conversation.system_version_id,
            step,
            inputs,
            raw_context,
            comments,
        )
        if prior is not None:
            comments = await comments_since_artifact(
                session, conversation_id, prior.artifact_id, comments
            )
        repair_notes = ()
        if prior and comments and step is DataDesignStep.FLOW:
            summary = await session.scalar(
                select(Execution.result_summary).where(
                    Execution.system_id == system_id,
                    Execution.system_version_id == conversation.system_version_id,
                    Execution.output_artifact_id == prior.artifact_id,
                    Execution.status == "succeeded",
                )
            )
            pending = review_metadata(summary)
            if pending:
                # Keep the UI command out of the evidence. A missing verdict
                # only needs a recheck. Preserve other comments and the fingerprint.
                comments = tuple(
                    c
                    for c in comments
                    if c.body != f"[data_design:flow] {RECHECK_FLOW}"
                )
            if pending and not pending["review_incomplete"]:
                repair_notes = (
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "data_design/evidence_messages",
                            "pending_flow_review",
                            findings=json.dumps(
                                pending["review_findings"], ensure_ascii=False
                            ),
                        ),
                    ),
                )
        return DataDesignEvidence(
            system_version_id=conversation.system_version_id,
            classification=classification,
            fingerprint=fingerprint,
            inputs=inputs,
            raw_context=raw_context,
            flow_repair_messages=repair_notes,
            review_messages=tuple(
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "data_design/evidence_messages",
                        "review_comment",
                        id=f"{item.id}",
                        body=f"{item.body}",
                    ),
                    **message_selection(
                        item.revision_scope, prior.artifact_id if prior else None
                    ),
                )
                for item in comments
            ),
            prior=prior,
            previous_mapping=previous_mapping,
            source_artifact_ids=source_artifact_ids,
            decision_messages=decision_messages,
            catalog_answers=tuple(included),
            prior_reviewed=bool(
                prior
                and step in {DataDesignStep.MAPPING, DataDesignStep.FLOW}
                and (comments or check_reviewed_parent)
                and await _same_design_inputs(
                    session,
                    conversation,
                    prior,
                    inputs,
                    raw_context,
                    SPECS[step].gate_key,
                )
            ),
        )

    @staticmethod
    async def selected_source_ids(
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
        catalog_id: UUID,
    ) -> list[UUID] | None:
        """Read the selection used by the exact saved source inventory."""
        selection = await session.scalar(
            select(Execution.source_selection_text).where(
                Execution.system_id == system_id,
                Execution.system_version_id == version_id,
                Execution.output_artifact_id == catalog_id,
                Execution.run_type == "data_source_catalog",
                Execution.status == "succeeded",
            )
        )
        # Older inventory runs recorded a comma-separated list of all evidence.
        if selection is None or "," in selection:
            return None
        return ExecutionService.decode_source_selection(selection)

    @staticmethod
    async def current_fingerprint(
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
        conversation_id: UUID,
        *,
        step: DataDesignStep,
        input_kinds: tuple[str, ...],
        rows_by_kind: dict[str, tuple[Artifact, ArtifactObject]] | None = None,
        source_state: SourceFingerprintState | None = None,
        source_artifact_ids: list[UUID] | None = None,
        accepted_feedback: tuple[UUID, str, dict | None] | None = None,
    ) -> str:
        """Recalculate the fingerprint while persistence holds the version lock."""
        if rows_by_kind is None:
            rows_by_kind = await DataDesignEvidenceService._input_rows(
                session, system_id, version_id, conversation_id, input_kinds
            )
        rows = [rows_by_kind[kind] for kind in input_kinds]
        inputs = tuple(
            EvidenceItem(
                artifact_id=artifact.id,
                object_id=obj.id,
                checksum_sha256=obj.checksum_sha256,
                source=AISource(
                    artifact_id=artifact.id,
                    display_name="fingerprint-only",
                    category=kind,
                    media_type="application/octet-stream",
                    content="",
                ),
            )
            for kind, (artifact, obj) in zip(input_kinds, rows, strict=True)
        )
        comments = await DataDesignEvidenceService._comments(
            session, conversation_id, step
        )
        if accepted_feedback is not None:
            if (
                not comments
                or (
                    comments[-1].sender_id,
                    comments[-1].body,
                    comments[-1].revision_scope,
                )
                != accepted_feedback
            ):
                raise ConflictError(
                    "The feedback for this Data Design revision has changed."
                )
            # Compare the decision's original fingerprint. Only its own last
            # message may be added; every preceding ID and body is hashed.
            comments = comments[:-1]
        if source_state is None:
            if source_artifact_ids is None and step is not DataDesignStep.SOURCES:
                catalog = rows_by_kind.get(
                    "data_source_catalog"
                ) or await latest_artifact_object(
                    session, system_id, version_id, "data_source_catalog"
                )
                if catalog is not None:
                    source_artifact_ids = (
                        await DataDesignEvidenceService.selected_source_ids(
                            session, system_id, version_id, catalog[0].id
                        )
                    )
            source_state = await SourceContextBuilder().load_fingerprint_state(
                session,
                system_id,
                version_id,
                source_artifact_ids,
                include_message_sources=False,
            )
        raw_context = SourceContext(
            system_version_id=version_id,
            state_hash=source_state.state_hash,
            selected_artifact_ids=source_state.selected_artifact_ids,
            sources=(),
            sources_used=(),
            sources_skipped=(),
            classification=ArtifactClassification.INTERNAL,
            object_identities=(),
        )
        return DataDesignEvidenceService._fingerprint(
            version_id, step, inputs, raw_context, comments
        )

    @staticmethod
    def _item(
        artifact: Artifact,
        artifact_object: ArtifactObject,
        text: str,
    ) -> EvidenceItem:
        """Bind verified content to its exact approved artifact."""
        return EvidenceItem(
            artifact_id=artifact.id,
            object_id=artifact_object.id,
            checksum_sha256=artifact_object.checksum_sha256,
            source=AISource(
                artifact_id=artifact.id,
                display_name=artifact.original_filename or f"artifact-{artifact.id}",
                category=artifact.kind,
                media_type=artifact.media_type or "application/octet-stream",
                content=text,
            ),
        )

    @staticmethod
    async def _input_rows(
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
        conversation_id: UUID,
        kinds: tuple[str, ...],
    ) -> dict[str, tuple[Artifact, ArtifactObject]]:
        """Fetch latest exact-version inputs and approvals in bounded queries."""
        if not kinds:
            return {}
        latest_object_id = (
            select(ArtifactObject.id)
            .where(ArtifactObject.artifact_id == Artifact.id)
            .order_by(ArtifactObject.created_at.desc(), ArtifactObject.id.desc())
            .limit(1)
            .correlate(Artifact)
            .scalar_subquery()
        )
        ranked = (
            select(
                Artifact.id.label("artifact_id"),
                ArtifactObject.id.label("object_id"),
                func.row_number()
                .over(
                    partition_by=Artifact.kind,
                    order_by=(Artifact.artifact_revision.desc(), Artifact.id.desc()),
                )
                .label("rank"),
            )
            .join(ArtifactObject, ArtifactObject.id == latest_object_id)
            .where(
                Artifact.system_id == system_id,
                Artifact.introduced_in_version_id == version_id,
                Artifact.kind.in_(kinds),
            )
            .subquery()
        )
        rows = {
            artifact.kind: (artifact, obj)
            for artifact, obj in (
                await session.execute(
                    select(Artifact, ArtifactObject)
                    .join(ranked, ranked.c.artifact_id == Artifact.id)
                    .join(ArtifactObject, ArtifactObject.id == ranked.c.object_id)
                    .where(ranked.c.rank == 1)
                )
            )
        }
        for kind in kinds:
            if kind not in rows:
                raise ConflictError(f"No {kind.replace('_', ' ')} is available.")
        await require_approved_artifacts(
            session,
            system_id,
            version_id,
            [
                artifact
                for kind, (artifact, _) in rows.items()
                if kind != "data_source_catalog"
            ],
            hashes={a.id: obj.checksum_sha256 for a, obj in rows.values()},
        )
        for kind, (artifact, _) in rows.items():
            if kind == "data_source_catalog":
                execution = await session.scalar(
                    select(Execution.id).where(
                        Execution.system_id == system_id,
                        Execution.system_version_id == version_id,
                        Execution.thread_id == str(conversation_id),
                        Execution.run_type == kind,
                        Execution.output_artifact_id == artifact.id,
                        Execution.status == "succeeded",
                    )
                )
                if execution is None:
                    raise ConflictError(
                        "The source catalog is not a completed generation."
                    )
        return rows

    @staticmethod
    async def _comments(
        session: AsyncSession,
        conversation_id: UUID,
        step: DataDesignStep,
    ) -> tuple[Message, ...]:
        """Load only review feedback addressed to the current Data Design step."""
        prefix = f"[data_design:{step.value}] "
        return tuple(
            await session.scalars(
                select(Message)
                .where(
                    Message.conversation_id == conversation_id,
                    Message.sender_type == MessageSenderType.USER,
                    Message.message_kind == MessageKind.COMMENT,
                    Message.body.startswith(prefix),
                )
                .order_by(Message.sequence_no)
            )
        )

    @staticmethod
    async def _require_lineage_fresh(
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
        conversation_id: UUID,
        current_step: DataDesignStep,
        rows_by_kind: dict[str, tuple[Artifact, ArtifactObject]],
    ) -> None:
        """Reject any stale approved Data Design input in the dependency chain."""
        from core.v1.services.data_design.specs import SPECS

        order = (
            DataDesignStep.SOURCES,
            DataDesignStep.MAPPING,
            DataDesignStep.FLOW,
            DataDesignStep.MODEL,
        )
        prior_steps = order[: order.index(current_step)]
        source_state = None
        if prior_steps:
            catalog = rows_by_kind["data_source_catalog"][0]
            selected_ids = await DataDesignEvidenceService.selected_source_ids(
                session, system_id, version_id, catalog.id
            )
            source_state = await SourceContextBuilder().load_fingerprint_state(
                session,
                system_id,
                version_id,
                selected_ids,
                include_message_sources=False,
            )
        for prior_step in prior_steps:
            spec = SPECS[prior_step]
            artifact, _ = rows_by_kind[spec.kind]
            if prior_step is DataDesignStep.SOURCES:
                stored = set(
                    await session.scalars(
                        select(Execution.input_hash).where(
                            Execution.system_id == system_id,
                            Execution.system_version_id == version_id,
                            Execution.thread_id == str(conversation_id),
                            Execution.run_type == spec.kind,
                            Execution.output_artifact_id == artifact.id,
                            Execution.status == "succeeded",
                        )
                    )
                )
            else:
                stored = set(
                    await session.scalars(
                        select(Approval.input_fingerprint).where(
                            Approval.system_id == system_id,
                            Approval.system_version_id == version_id,
                            Approval.subject_id == artifact.id,
                            Approval.status == "approved",
                            Approval.invalidated_at.is_(None),
                            Approval.superseded_by_id.is_(None),
                        )
                    )
                )
            current = await DataDesignEvidenceService.current_fingerprint(
                session,
                system_id,
                version_id,
                conversation_id,
                step=prior_step,
                input_kinds=spec.input_kinds,
                rows_by_kind=rows_by_kind,
                source_state=source_state,
            )
            if stored != {current}:
                raise ConflictError(
                    f"{spec.progress_name.title()} inputs have changed."
                )

    @staticmethod
    def _fingerprint(
        version_id: UUID,
        step: DataDesignStep,
        inputs: tuple[EvidenceItem, ...],
        raw_context: SourceContext | None,
        comments: tuple[Message, ...],
    ) -> str:
        """Hash all exact artifact, source and feedback identities deterministically."""
        digest = hashlib.sha256(f"data-design-v1:{version_id}:{step.value}".encode())
        for item in inputs:
            digest.update(f":{item.object_id}:{item.checksum_sha256}".encode())
        if raw_context is not None:
            digest.update(f":sources:{raw_context.state_hash}".encode())
        for item in comments:
            digest.update(
                f":{item.id}:{hashlib.sha256(item.body.encode()).hexdigest()}".encode()
            )
        return digest.hexdigest()

    @staticmethod
    def require_current(system: System, conversation: Conversation) -> None:
        """Reject stale versions, stages and resolved Data Design conversations."""
        if (
            system.working_version_id != conversation.system_version_id
            or LifecycleStage(system.current_stage) is not LifecycleStage.DATA_DESIGN
            or LifecycleStage(conversation.stage_key) is not LifecycleStage.DATA_DESIGN
            or ConversationStatus(conversation.status) is not ConversationStatus.OPEN
        ):
            raise ConflictError("Data Design work is no longer current.")


__all__ = ["DataDesignEvidence", "DataDesignEvidenceService", "EvidenceItem"]
