"""Validate and render structured Data Design drafts for human review.

The renderer performs only integrity checks that prevent broken traceability or graphs,
then creates concise Markdown while preserving the provider output as canonical JSON.
"""

import json
import logging
import re
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING
from uuid import UUID

from pydantic import BaseModel

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    DataFlowStep,
    DataSourceCatalog,
    Entity,
    EntityField,
    EntityRelationshipDesign,
    FieldMapping,
    FlowViewTarget,
    MappingFeasibilityDesign,
    ScenarioPath,
    TargetEntity,
    UnmappedSourceField,
)
from utils.v1.errors import ProviderUnavailableError

if TYPE_CHECKING:
    from core.v1.services.data_design.flow_draft import PlannedStep

logger = logging.getLogger(__name__)

_PLANNED_STORE_NOTICE = (
    "Application-created store does not yet exist; "
    "schema and implementation are pending engineering delivery."
)


def separate_store_notice(catalog: DataSourceCatalog) -> tuple[DataSourceCatalog, bool]:
    """Move the common lifecycle notice out of individual source gaps."""
    stores = [
        source
        for source in catalog.sources
        if source.origin == "application_created" and source.existence == "missing"
    ]
    if len(stores) < 2:
        return catalog, False
    sources = [
        source.model_copy(
            update={
                "gaps": [
                    gap
                    for gap in source.gaps
                    if gap.strip().casefold() != _PLANNED_STORE_NOTICE.casefold()
                ]
            }
        )
        if source in stores
        else source
        for source in catalog.sources
    ]
    return catalog.model_copy(update={"sources": sources}), True


_MERMAID_LABEL_ESCAPES = str.maketrans(
    {character: f"#{ord(character)};" for character in '"%#\\`|<>'}
)


@dataclass(frozen=True, slots=True)
class RenderedDataDesign:
    """Hold canonical structured content and the Markdown review presentation."""

    structured_json: str
    markdown: str
    mapping_review_binding: str | None = None


class DataDesignValidationError(ProviderUnavailableError):
    """Keep an internal correction hint while exposing the normal provider error."""

    def __init__(self, detail: str, *, message: str | None = None) -> None:
        """Create a provider-compatible error with an actionable repair detail."""
        super().__init__("provider_invalid_response", message=message)
        self.detail = detail


class ModelValidationError(DataDesignValidationError):
    """Identify the tables involved in a local ER validation failure."""

    def __init__(self, detail: str, entities: set[str]) -> None:
        """Record the affected entities alongside the structural defect."""
        super().__init__(detail)
        self.entities = entities


class FieldContractError(ModelValidationError):
    """A proposed change to an approved field may need an upstream decision."""


def field_contract_changes(
    model: EntityRelationshipDesign,
    approved: dict[tuple[str, str], tuple[str, bool]],
) -> list[tuple[str, EntityField]]:
    """Identify all type and requiredness changes to existing mapped fields."""
    changes = []
    for entity in model.entities:
        for field in entity.fields:
            original = approved.get((entity.entity_id, field.name))
            if original is not None and (
                field.data_type.casefold() != original[0].casefold()
                or field.required != original[1]
            ):
                changes.append((entity.entity_id, field))
    return changes


class MappingValidationError(DataDesignValidationError):
    """Carry exact catalog keys or story IDs, without parsing model-facing text."""

    def __init__(
        self,
        detail: str,
        *,
        section: str,
        fields: set[tuple[str, str]] | None = None,
        requirements: set[str] | None = None,
        rules: set[str] | None = None,
    ) -> None:
        """Keep repair targets private and limit public feedback to requirement IDs."""
        public_ids = sorted(
            key for key in requirements or () if re.fullmatch(r"REQ-\d{3,6}", key)
        )
        message = None
        if section == "feasibility" and public_ids:
            message = (
                f"Feasibility check failed for {', '.join(public_ids[:6])}. "
                "The previous version is unchanged."
            )
        super().__init__(detail, message=message)
        self.section = section
        self.fields = frozenset(fields or ())
        self.requirements = frozenset(requirements or ())
        self.rules = frozenset(rules or ())


class WorkflowValidationError(DataDesignValidationError):
    """A workflow view must be repaired against the canonical graph."""

    def __init__(self, detail: str) -> None:
        # Model feedback can contain document text. Show only bounded IDs.
        """Record the workflow validation details for the repair request."""
        ids = dict.fromkeys(
            re.findall(r"\b(?:REQ-\d{3,6}(?:-SC-\d{2,6})?|STEP-\d{3})\b", detail)
        )
        affected = f" for {', '.join(list(ids)[:6])}" if ids else ""
        super().__init__(
            detail,
            message=f"Data Flow could not validate the workflow paths{affected}. "
            "The draft has not passed review.",
        )


def _validate_unique_rules(entity: Entity) -> None:
    """Reject duplicate rules and invalid or unresolved field combinations."""
    available = {field.name: field for field in entity.fields}
    seen = set()
    for rule in entity.unique_rules:
        names = frozenset(rule.fields)
        identity = names, rule.condition
        if (
            identity in seen
            or len(names) != len(rule.fields)
            or not names <= available.keys()
            or any(available[name].evidence_status == "unresolved" for name in names)
            or (len(names) == 1 and not rule.condition)
        ):
            raise ModelValidationError(
                f"{entity.entity_id}: use distinct, resolved fields in composite or "
                "conditional rules. Use unique for one unconditional field.",
                {entity.entity_id},
            )
        seen.add(identity)


class DataDesignRenderer:
    """Check cross references and render one typed Data Design deliverable."""

    @staticmethod
    def source_profiles(output: BaseModel, profiles: tuple[AISource, ...]) -> None:
        """Keep exact observed fields attached to their own file and worksheet."""
        value = DataSourceCatalog.model_validate(output)
        for profile_source in profiles:
            profile = json.loads(profile_source.content)
            for number, sheet in enumerate(profile["worksheets"], 1):
                matching = [
                    source
                    for source in value.sources
                    if source.object_name == sheet["worksheet"]
                    and any(
                        str(profile_source.artifact_id) in reference
                        or profile_source.display_name in reference
                        for reference in source.source_references
                    )
                ]
                expected = {column["name"] for column in sheet["columns"]}
                present = {field.name for source in matching for field in source.fields}
                extra_verified = {
                    field.name
                    for source in matching
                    for field in source.fields
                    if field.availability == "verified"
                } - expected
                missing = expected - present
                if missing or extra_verified:
                    logger.warning(
                        "Workbook column mismatch: artifact_id=%s worksheet_number=%d "
                        "missing_columns=%d unobserved_verified_columns=%d",
                        profile_source.artifact_id,
                        number,
                        len(missing),
                        len(extra_verified),
                    )
                    DataDesignRenderer._invalid(
                        f"Exact columns for {profile_source.display_name} / "
                        f"{sheet['worksheet']}: missing={sorted(missing)}, "
                        f"unobserved verified={sorted(extra_verified)}. "
                        "Keep each worksheet in its own source "
                        "with the exact object_name "
                        "and its supplied file reference; "
                        "never promote row values to fields."
                    )

    @staticmethod
    def invalid_authorities(
        output: DataSourceCatalog, sources: tuple[AISource, ...]
    ) -> dict[str, str]:
        """Identify only the generated stores lacking a grounded creation quote."""
        texts = [
            (str(source.artifact_id), " ".join(source.content.split()))
            for source in sources
            if isinstance(source.content, str)
        ]
        issues = {}
        for item in output.sources:
            if item.origin != "application_created":
                continue
            quote = " ".join((item.creation_authority or "").split())
            if not quote or not any(
                quote in text and any(key in ref for ref in item.source_references)
                for key, text in texts
            ):
                issues[item.source_id] = (
                    f"{item.source_id} ({item.name}): creation_authority must "
                    "copy an exact creation-authority quote from an artifact "
                    "named in this source's source_references. Current quote: "
                    + repr((item.creation_authority or "")[:500])
                )
        return issues

    @staticmethod
    def reference_ids(output: BaseModel, sources: tuple[AISource, ...]) -> None:
        """Reject invented immutable IDs and filename/ID mismatches in citations."""
        by_id = {str(source.artifact_id): source.display_name for source in sources}
        if isinstance(output, DataFlowDesign):
            issues = []
            allowed: dict[UUID, list[AISource]] = {}
            for source in sources:
                if source.category != "data_flow_design":
                    allowed.setdefault(source.artifact_id, []).append(source)
            for step in output.steps:
                for cite in step.evidence:
                    if cite.artifact_id not in allowed:
                        issues.append(
                            f"{step.step_id} cites unavailable evidence "
                            f"{cite.artifact_id}. Use a supplied supporting artifact, "
                            "not a previous flow draft."
                        )
                        continue
                    anchor = cite.locator.rsplit("#", 1)[-1].strip()
                    if re.fullmatch(r"(?:REQ|ENT|MAP|SRC|TC)-[0-9]{3}", anchor):
                        supplied = allowed[cite.artifact_id]
                        texts = [
                            s.content for s in supplied if isinstance(s.content, str)
                        ]
                        if texts and all(
                            s.media_type.startswith("text/")
                            or s.media_type == "application/json"
                            for s in supplied
                        ):
                            exact = rf"(?<![\w-]){re.escape(anchor)}(?![\w-])"
                            if not any(re.search(exact, text) for text in texts):
                                issues.append(
                                    f"{step.step_id} cites {anchor}, which is absent "
                                    "from the cited artifact. Use its exact locator."
                                )
            if issues:
                raise DataDesignValidationError("\n".join(issues))
            return
        if isinstance(output, DataSourceCatalog):
            authority_issues = DataDesignRenderer.invalid_authorities(output, sources)
            if authority_issues:
                DataDesignRenderer._invalid(
                    "Application-created sources require an exact creation "
                    "authority quote and a reference to its supplied artifact.\n"
                    + "\n".join(authority_issues.values())
                )

        def visit(value: object) -> None:
            """Walk serialized output and validate every source reference."""
            if isinstance(value, dict):
                for key, child in value.items():
                    if key == "source_references" and isinstance(child, list):
                        for reference in child:
                            for source_id in re.findall(
                                r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}",
                                reference,
                            ):
                                source_id = source_id.lower()
                                if source_id not in by_id:
                                    DataDesignRenderer._invalid(
                                        f"Unknown evidence artifact {source_id}; "
                                        "cite a supplied source."
                                    )
                                if "|" in reference:
                                    declared = reference.split("|", 1)[0].strip(" []")
                                    if (
                                        declared in by_id.values()
                                        and declared != by_id[source_id]
                                    ):
                                        DataDesignRenderer._invalid(
                                            f"Citation pairs {declared} "
                                            "with another source's ID. "
                                            "Copy the exact filename | artifact_id "
                                            "from the source label."
                                        )
                    else:
                        visit(child)
            elif isinstance(value, list):
                for child in value:
                    visit(child)

        if isinstance(output, MappingFeasibilityDesign):
            invalid = set()
            issues = []
            for row in output.mappings:
                try:
                    visit(row.model_dump(mode="json"))
                except DataDesignValidationError as exc:
                    invalid.add((row.source_id, row.source_field))
                    issues.append(f"{row.mapping_id}: {exc.detail}")
            if issues:
                raise MappingValidationError(
                    "\n".join(issues), section="citations", fields=invalid
                )
            return
        visit(output.model_dump(mode="json"))

    @staticmethod
    def source_structure(
        value: DataSourceCatalog, requirement_ids: set[str] | None = None
    ) -> None:
        """Reject unusable catalog shapes before sending them to a reviewer."""
        DataDesignRenderer._unique([item.source_id for item in value.sources], "source")
        non_data = [item.requirement_id for item in value.non_data_requirements]
        DataDesignRenderer._unique(non_data, "non-data requirement")
        if requirement_ids is not None:
            DataDesignRenderer._subset(set(non_data), requirement_ids, "requirement")
        if not value.sources and (
            not non_data
            or (requirement_ids is not None and set(non_data) != requirement_ids)
        ):
            DataDesignRenderer._invalid(
                "An empty catalog must explain every non-data requirement."
            )

    @staticmethod
    def sources(
        output: BaseModel, requirement_ids: set[str] | None = None
    ) -> RenderedDataDesign:
        """Render a source catalog after checking stable source identities."""
        value = DataSourceCatalog.model_validate(output)
        DataDesignRenderer.source_structure(value, requirement_ids)
        lines = ["# Data Sources", ""]
        display, planned = separate_store_notice(value)
        if planned:
            lines.extend(
                [
                    "Planned stores will be created during implementation.",
                    "",
                ]
            )
        DataDesignRenderer._list(
            lines,
            "Requirements Without Data Dependencies",
            [
                f"{item.requirement_id}: {item.reason}"
                for item in value.non_data_requirements
            ],
        )
        for source in display.sources:
            lines.extend(
                [
                    f"## {source.source_id}: {source.name}",
                    "",
                    f"- System: {source.system_name}",
                    f"- Type: {source.source_type}",
                    f"- Direction: {source.direction}",
                    *(
                        ["- Planned application store"]
                        if planned
                        and source.origin == "application_created"
                        and source.existence == "missing"
                        and source.access == "missing"
                        else [
                            f"- Exists: {source.existence}",
                            f"- Access: {source.access}",
                        ]
                    ),
                    f"- Sample data: {source.sample_data}",
                    "",
                    "| Field | Meaning | Type | Availability |",
                    "|---|---|---|---|",
                    *[
                        f"| {field.name} | {field.business_meaning} | "
                        f"{field.data_type} | {field.availability} |"
                        for field in source.fields
                    ],
                    "",
                ]
            )
            DataDesignRenderer._list(lines, "Gaps", source.gaps)
        DataDesignRenderer._list(
            lines, "Questions to Resolve", value.unresolved_questions
        )
        return DataDesignRenderer._finish(value, lines)

    @staticmethod
    def mapping_fields(
        entities: list[TargetEntity],
        mappings: list[FieldMapping],
        unmapped_fields: list[UnmappedSourceField],
        source_fields: dict[str, set[str]],
        requirement_ids: set[str],
        source_types: dict[tuple[str, str], str] | None = None,
    ) -> None:
        """Validate one field group or the complete set against its exact scope."""
        targets = {
            entity.entity_id: {f.name for f in entity.fields} for entity in entities
        }
        DataDesignRenderer._unique([item.entity_id for item in entities], "entity")
        DataDesignRenderer._unique([item.mapping_id for item in mappings], "mapping")
        issues = []
        seen_bindings = {}
        target_types = {
            (e.entity_id, f.name): f.data_type for e in entities for f in e.fields
        }
        copies = defaultdict(set)
        invalid = set()
        for item in mappings:
            before = len(issues)
            identity = (
                item.source_id,
                item.source_field,
                item.target_entity_id,
                item.target_field,
                item.transformation.strip(),
                item.null_handling.strip(),
                item.status,
                frozenset(item.requirement_ids),
            )
            if identity in seen_bindings:
                issues.append(
                    f"{item.mapping_id} duplicates {seen_bindings[identity]}. "
                    "Keep one binding with the evidence from both."
                )
            else:
                seen_bindings[identity] = item.mapping_id
            if source_types and item.transformation.strip().casefold().rstrip(".") in {
                "direct copy",
                "copy unchanged",
                "copy as is",
                "identity",
                "no transformation",
            }:
                source_type = source_types.get(
                    (item.source_id, item.source_field), ""
                ).casefold()
                target_type = target_types.get(
                    (item.target_entity_id, item.target_field), ""
                ).casefold()
                # Use only unambiguous, disjoint primitive storage classes. Other
                # conversions and natural-language type names need independent review.
                exact = {"boolean", "integer", "date", "datetime", "string"}
                if (
                    source_type in exact
                    and target_type in exact
                    and source_type != target_type
                ):
                    issues.append(
                        f"{item.mapping_id}: direct copy from {source_type} to "
                        f"{target_type} needs an explicit conversion."
                    )
            prefix, _, field = item.source_field.rpartition(".")
            if field.casefold() in {"password", "passwd", "password_hash"} and (
                item.target_field.casefold()
                in {"email", "email_address", "user_id", "username"}
            ):
                issues.append(
                    f"{item.mapping_id}: {item.source_field} cannot populate "
                    f"{item.target_entity_id}.{item.target_field}. Use a separate "
                    "credential verification input and never store a plaintext secret."
                )
            # A direct copy has one input within a record. Conditional fallbacks
            # and derived values still need semantic review.
            rule = item.transformation.casefold()
            if rule.startswith("copy ") and not re.search(
                r"\b(if|when|unless|otherwise|fallback|combine|append)\b", rule
            ):
                key = (item.source_id, prefix, item.target_entity_id, item.target_field)
                copies[key].add(item.source_field)
            if item.source_field not in source_fields.get(item.source_id, set()):
                issues.append(
                    f"{item.mapping_id}: unknown source field "
                    f"{item.source_id}.{item.source_field} in this scope."
                )
            if item.target_entity_id not in targets:
                issues.append(
                    f"{item.mapping_id}: unknown target entity {item.target_entity_id}."
                )
            elif item.target_field not in targets[item.target_entity_id]:
                issues.append(
                    f"{item.mapping_id}: unknown target field "
                    f"{item.target_entity_id}.{item.target_field} for "
                    f"{item.source_id}.{item.source_field}."
                )
            if unknown := set(item.requirement_ids) - requirement_ids:
                issues.append(
                    f"{item.mapping_id}: unknown requirement IDs {sorted(unknown)}."
                )
            if len(issues) > before:
                invalid.add((item.source_id, item.source_field))
        for (source, _, entity, target), names in copies.items():
            if len(names) > 1:
                invalid.update((source, name) for name in names)
                issues.append(
                    f"{source} fields {sorted(names)} all copy into {entity}.{target}. "
                    "Use distinct targets or explain the evidenced combination rule."
                )
        active = []
        for item in unmapped_fields:
            if re.search(
                r"(?<!not )\b(?:managed by|mapped (?:to|via|by)|stored (?:in|by))"
                r"\s+ENT-\d{3}\b",
                item.reason,
                re.IGNORECASE,
            ):
                invalid.add((item.source_id, item.source_field))
                active.append(f"{item.source_id}.{item.source_field}")
            if item.source_field not in source_fields.get(item.source_id, set()):
                issues.append(
                    f"Unknown unmapped field {item.source_id}.{item.source_field} "
                    "in this scope."
                )
                invalid.add((item.source_id, item.source_field))
        if active:
            issues.append(
                "Fields described as managed by a target entity need an explicit "
                "mapping or an evidenced exclusion: " + ", ".join(active)
            )
        mapped = {(item.source_id, item.source_field) for item in mappings}
        omitted = {(item.source_id, item.source_field) for item in unmapped_fields}
        expected = {
            (source, field)
            for source, fields in source_fields.items()
            for field in fields
        }
        if mapped & omitted:
            issues.append(
                f"Fields both mapped and excluded: {sorted(mapped & omitted)}"
            )
        if expected - mapped - omitted:
            issues.append(
                "Map or explicitly explain these source fields in unmapped_fields: "
                + str(sorted(expected - mapped - omitted))
            )

        if issues:
            invalid.update(mapped & omitted)
            invalid.update(expected - mapped - omitted)
            raise MappingValidationError(
                "\n".join(issues), section="bindings", fields=invalid
            )

    @staticmethod
    def mapping(
        output: BaseModel,
        source_fields: dict[str, set[str]],
        requirement_ids: set[str],
        ready_sources: set[str] | None = None,
        unknown_fields: set[tuple[str, str]] | None = None,
        source_types: dict[tuple[str, str], str] | None = None,
    ) -> RenderedDataDesign:
        """Render mappings and require one feasibility result per requirement."""
        value = MappingFeasibilityDesign.model_validate(output)
        if not value.target_entities and not value.design_rationale.strip():
            DataDesignRenderer._invalid("Explain why no target entities are required.")
        DataDesignRenderer.mapping_fields(
            value.target_entities,
            value.mappings,
            value.unmapped_fields,
            source_fields,
            requirement_ids,
            source_types,
        )
        mapping_ids = {item.mapping_id for item in value.mappings}
        counts = Counter(item.requirement_id for item in value.feature_feasibility)
        invalid = {key for key in requirement_ids if counts[key] != 1}
        if counts.keys() - requirement_ids:
            # An invented story cannot safely be retained in a partial assessment.
            invalid = set(requirement_ids)
        issues = []
        rules = set()
        if invalid or counts.keys() - requirement_ids:
            rules.add("assessment_coverage")
            issues.append(
                "Feasibility must include every approved requirement exactly once."
            )
        for item in value.feature_feasibility:
            before = len(issues)
            if unknown := set(item.mapping_ids) - mapping_ids:
                if "ALL" in unknown:
                    rules.add("invalid_all_selection")
                if unknown - {"ALL"}:
                    rules.add("unknown_mapping")
                issues.append(
                    f"{item.requirement_id}: unknown mapping IDs {sorted(unknown)}."
                )
            selected_mappings = [
                mapping
                for mapping in value.mappings
                if mapping.mapping_id in item.mapping_ids
            ]
            if any(
                item.requirement_id not in mapping.requirement_ids
                for mapping in selected_mappings
            ):
                rules.add("mapping_owner")
                issues.append(
                    f"{item.requirement_id} references mappings that do not support it."
                )
            no_data = item.data_dependency == "none"
            if (
                item.status == "partially_feasible"
                and not no_data
                and not selected_mappings
            ):
                rules.add("partial_without_mapping")
                issues.append(
                    f"{item.requirement_id} needs an evidenced field mapping "
                    "for its implementable subset; otherwise use needs_information."
                )
            if no_data and (
                not item.data_dependency_rationale.strip() or selected_mappings
            ):
                rules.add("no_data_dependency")
                issues.append(
                    f"{item.requirement_id}: no data dependency needs a reason "
                    "and no mappings."
                )
            if item.data_dependency == "unknown" and item.status == "fully_feasible":
                rules.add("unknown_dependency")
                issues.append(
                    f"{item.requirement_id}: unknown data dependency cannot "
                    "be fully feasible."
                )
            if item.status == "fully_feasible" and item.additional_data_needed:
                rules.add("unresolved_data")
                issues.append(
                    f"{item.requirement_id} cannot be fully feasible while it still "
                    "needs additional data or a business decision."
                )
            if item.status == "fully_feasible" and not no_data:
                blocked = [
                    row.mapping_id
                    for row in selected_mappings
                    if row.status != "confirmed"
                    or (
                        ready_sources is not None and row.source_id not in ready_sources
                    )
                    or (row.source_id, row.source_field) in (unknown_fields or ())
                ]
                if not selected_mappings or blocked:
                    rules.add("unavailable_binding")
                    issues.append(
                        f"{item.requirement_id} needs confirmed mappings from "
                        "verified, accessible sources or explicitly authorized "
                        "new data contracts. "
                        f"Unconfirmed or unavailable bindings: {blocked}. "
                        "Keep required bindings and report the supported scope."
                    )
            if item.status != "fully_feasible" and not item.additional_data_needed:
                rules.add("missing_data_gap")
                issues.append(
                    f"{item.requirement_id} must name the additional data needed."
                )
            if len(issues) > before and item.requirement_id in requirement_ids:
                invalid.add(item.requirement_id)
        if issues:
            raise MappingValidationError(
                "\n".join(issues),
                section="feasibility",
                requirements=invalid,
                rules=rules,
            )
        lines = [
            "# Field Mapping and Feasibility",
            "",
            value.design_rationale,
            "",
            "## Field Mapping",
            "",
        ]
        lines.extend(
            [
                "| Mapping | Source | Target | Status | Transformation |",
                "|---|---|---|---|---|",
                *[
                    f"| {item.mapping_id} | {item.source_id}.{item.source_field} | "
                    f"{item.target_entity_id}.{item.target_field} | {item.status} | "
                    f"{item.transformation} |"
                    for item in value.mappings
                ],
                "",
                "## Feature Feasibility",
                "",
            ]
        )
        if value.unmapped_fields:
            DataDesignRenderer._list(
                lines,
                "Fields Not Mapped",
                [
                    f"{item.source_id}.{item.source_field}: {item.reason}"
                    for item in value.unmapped_fields
                ],
            )
        for item in value.feature_feasibility:
            lines.extend(
                [
                    f"### {item.requirement_id}: {item.feature}",
                    "",
                    f"**Status:** {item.status.replace('_', ' ').title()}",
                    "",
                    item.feasible_scope,
                    item.data_dependency_rationale,
                    "",
                ]
            )
            DataDesignRenderer._list(lines, "Limitations", item.limitations)
            DataDesignRenderer._list(
                lines, "Additional Data Needed", item.additional_data_needed
            )
        DataDesignRenderer._list(
            lines, "Questions to Resolve", value.unresolved_questions
        )
        return DataDesignRenderer._finish(value, lines)

    @staticmethod
    def flow_topology(
        steps: Sequence[DataFlowStep | PlannedStep], start_step_id: str | None
    ) -> list[str]:
        """Validate routes before drafting details and again on the merged graph."""
        issues = []
        step_ids = {step.step_id for step in steps}
        outgoing: dict[str, list[str]] = {}
        incoming: dict[str, list[str]] = {step_id: [] for step_id in step_ids}
        outcomes = []
        for item in steps:
            targets = [edge.to_step_id for edge in item.transitions]
            if missing := set(targets) - step_ids:
                issues.append(
                    f"{item.step_id} has unknown next steps {sorted(missing)}."
                )
            outgoing[item.step_id] = [
                target for target in targets if target in step_ids
            ]
            for target in outgoing[item.step_id]:
                incoming[target].append(item.step_id)
            count = len(targets)
            if (
                (item.kind == "outcome" and count)
                or (item.kind == "action" and count != 1)
                or (item.kind in {"router", "decision"} and count < 2)
            ):
                issues.append(
                    f"{item.step_id} is a {item.kind} with {count} transitions. "
                    "Use zero for an outcome, one for an action, and at least "
                    "two for a router or decision."
                )
            if item.kind == "outcome":
                outcomes.append(item.step_id)
            conditions = [
                " ".join(edge.condition.casefold().split()).rstrip(".!?")
                for edge in item.transitions
            ]
            if len(set(conditions)) != count:
                issues.append(
                    f"{item.step_id} has duplicate branch conditions. "
                    "Give each distinct route a distinct condition."
                )
            if count > 1 and set(conditions) & {"always", "continue", "next", "then"}:
                issues.append(
                    f"{item.step_id} mixes an unconditional transition with "
                    "other branches. State when each route applies."
                )
            answers = [
                match[1]
                for condition in conditions
                if (match := re.match(r"^(yes|no)(?:$|\s*[:—–,-])", condition))
            ]
            if answers and (
                item.kind != "decision" or count != 2 or set(answers) != {"yes", "no"}
            ):
                issues.append(
                    f"{item.step_id} uses Yes or No without exactly one of each. "
                    "Use Yes and No together for a binary decision, or name the cases."
                )
        if start_step_id in step_ids:
            disconnected = step_ids - DataDesignRenderer._reachable(
                [start_step_id], outgoing
            )
            if disconnected:
                issues.append(
                    "Every data flow step must be reachable from the start. "
                    f"Disconnected: {sorted(disconnected)}."
                )
        trapped = step_ids - DataDesignRenderer._reachable(outcomes, incoming)
        if trapped:
            issues.append(
                "No outcome is reachable from these steps: "
                + ", ".join(sorted(trapped))
                + ". Model an evidenced end state for the path or retry."
            )
        return issues

    @staticmethod
    def flow_access_issues(
        steps: Sequence[DataFlowStep], data_ids: set[str], step_ids: set[str]
    ) -> list[str]:
        """Validate a section or complete graph against the same approved references."""
        issues = []
        lineage_ids = data_ids | step_ids
        for item in steps:
            for write in item.record_writes:
                if (
                    write.entity_id not in item.output_ids
                    or write.entity_id not in data_ids
                ):
                    issues.append(
                        f"{item.step_id}: include {write.entity_id} in outputs."
                    )
                if len(write.fields) != len(set(write.fields)) or (
                    write.operation in {"create", "update"} and not write.fields
                ):
                    issues.append(
                        f"{item.step_id}: list each field for {write.operation} once."
                    )
            for direction, references in (
                ("input", item.input_ids),
                ("output", item.output_ids),
            ):
                unknown = sorted(set(references) - lineage_ids)
                if unknown:
                    issues.append(
                        f"{item.step_id} has unknown {direction} references: "
                        + ", ".join(unknown)
                        + ". Use approved source, mapping or entity IDs, "
                        "or an existing flow step ID."
                    )
            if item.kind == "router" and (item.input_ids or item.output_ids):
                issues.append(
                    f"{item.step_id} is a router and cannot consume or produce data."
                )
        return issues

    @staticmethod
    def flow(
        output: BaseModel,
        requirement_ids: set[str],
        data_ids: set[str],
        *,
        scenario_ids: set[str] | None = None,
        sources: tuple[AISource, ...] | None = None,
        missing_roles: list[str] | None = None,
    ) -> RenderedDataDesign:
        """Render a flow after checking its shape, traceability, and reachable exits."""
        value = DataFlowDesign.model_validate(output)
        step_ids = {item.step_id for item in value.steps}
        issues = []
        if sources is not None:
            try:
                DataDesignRenderer.reference_ids(value, sources)
            except DataDesignValidationError as exc:
                issues.append(exc.detail)
        if missing_roles:
            issues.append(
                f"Show the read or write of {', '.join(missing_roles)} "
                "in step inputs or outputs."
            )
        if len(step_ids) != len(value.steps):
            issues.append("Every flow step identifier must be unique.")
        if value.steps and value.start_step_id not in step_ids:
            issues.append(f"Unknown start step {value.start_step_id}.")
        elif not value.steps and value.start_step_id is not None:
            issues.append("An empty flow must have start_step_id=null.")
        issues.extend(
            DataDesignRenderer.flow_topology(value.steps, value.start_step_id)
        )
        issues.extend(
            DataDesignRenderer.flow_access_issues(value.steps, data_ids, step_ids)
        )
        issues.extend(
            f"{item.step_id} cites unknown requirements {sorted(unknown_ids)}."
            for item in value.steps
            if (unknown_ids := set(item.requirement_ids) - requirement_ids)
        )
        non_data_ids = {item.requirement_id for item in value.non_data_requirements}
        if len(non_data_ids) != len(value.non_data_requirements):
            issues.append("Every non-data requirement identifier must be unique.")
        if extra := non_data_ids - requirement_ids:
            issues.append(f"Unknown non-data requirements {sorted(extra)}.")
        covered = {req for item in value.steps for req in item.requirement_ids}
        if overlap := covered & non_data_ids:
            issues.append(
                f"Requirements classified as both flow and non-data: {sorted(overlap)}."
            )
        if missing := requirement_ids - covered - non_data_ids:
            issues.append(
                "Classify every approved requirement as flow-covered or non-data. "
                f"Missing: {sorted(missing)}."
            )
        try:
            DataDesignRenderer._validate_workflows(value, scenario_ids)
        except WorkflowValidationError as exc:
            if not issues:
                raise
            issues.append(exc.detail)
        if issues:
            raise DataDesignValidationError("\n".join(issues))
        lines = ["# End-to-End Data Flow", ""]
        if value.steps:
            lines.extend(["```mermaid", "flowchart TD"])
        for item in value.steps:
            lines.append(
                f'    {item.step_id}["{DataDesignRenderer._escape(item.name)}"]'
            )
            for edge in item.transitions:
                condition = DataDesignRenderer._escape(edge.condition)
                lines.append(f'    {item.step_id} -->|"{condition}"| {edge.to_step_id}')
        if value.steps:
            lines.extend(["```", ""])
        for item in value.steps:
            lines.extend([f"## {item.step_id}: {item.name}", ""])
            if item.actor:
                lines.extend([f"**Actor:** {item.actor}", ""])
            lines.extend([item.description, ""])
            DataDesignRenderer._list(
                lines,
                "Evidence",
                [f"{cite.artifact_id} · {cite.locator}" for cite in item.evidence],
            )
            DataDesignRenderer._list(lines, "Inputs", item.input_ids)
            DataDesignRenderer._list(lines, "Outputs", item.output_ids)
            DataDesignRenderer._list(lines, "Rules", item.rules)
            DataDesignRenderer._list(lines, "Failure Handling", item.failure_handling)
        DataDesignRenderer._list(
            lines,
            "Workflow Views",
            [
                f"{workflow.label} ({workflow.entry_step_id})"
                for workflow in value.workflows or []
                if not workflow.scenario_ids
            ],
        )
        DataDesignRenderer._list(
            lines,
            "Scenarios Without an Application Path",
            [f"{item.scenario_id}: {item.reason}" for item in value.non_flow_scenarios],
        )
        if value.non_data_requirements:
            DataDesignRenderer._list(
                lines,
                "Requirements Without Data Flow",
                [
                    f"{item.requirement_id}: {item.reason}"
                    for item in value.non_data_requirements
                ],
            )
        DataDesignRenderer._list(
            lines, "Questions to Resolve", value.unresolved_questions
        )
        return DataDesignRenderer._finish(value, lines)

    @staticmethod
    def _missing_landmarks(
        path: ScenarioPath,
        outgoing: dict[str, list[str]],
        incoming: dict[str, list[str]],
    ) -> set[str]:
        """A result on an unrelated branch cannot complete this journey."""
        trigger = path.trigger_step_id
        results = set(path.result_step_ids)
        required = {trigger, *path.required_step_ids}
        if missing := (required | results) - outgoing.keys():
            return missing
        forward = DataDesignRenderer._reachable(
            [trigger], outgoing | {key: [] for key in results}
        )
        backward = DataDesignRenderer._reachable(path.result_step_ids, incoming)
        return (results - forward) | (required - (forward & backward))

    @staticmethod
    def ambiguous_journeys(views: Sequence[FlowViewTarget]) -> set[str]:
        """Identify every journey missing a distinct branch selection."""
        groups = defaultdict(list)
        for view in views:
            if view.kind == "journey":
                signature = frozenset(
                    (b.from_step_id, b.condition) for b in view.required_branches
                )
                groups[signature].append(view.label)
        return {
            label
            for signature, labels in groups.items()
            if not signature or len(labels) > 1
            for label in labels
        }

    @staticmethod
    def _validate_workflows(
        value: DataFlowDesign, scenario_ids: set[str] | None
    ) -> None:
        """Validate workflow views against the graph and approved scenario IDs."""
        issues = []
        workflows = value.workflows or []
        if scenario_ids is not None and value.steps and not workflows:
            issues.append(
                "Return selectable workflows with branches from the complete flow."
            )
        labels = [workflow.label.casefold() for workflow in workflows]
        if len(labels) != len(set(labels)):
            issues.append("Every workflow label must be unique.")
        canonical = {
            step.step_id: {edge.condition: edge.to_step_id for edge in step.transitions}
            for step in value.steps
        }
        overview_targets = {target.label: target for target in value.required_views}
        journeys = value.journey_paths()
        paths = {path.scenario_id: path for path in value.scenario_paths}
        if len(paths) != len(value.scenario_paths):
            issues.append(
                "Use one path per scenario ID with additional_runs for other starts."
            )
        if len({k.casefold() for k in overview_targets}) != len(value.required_views):
            issues.append("Give each required overview a distinct title.")
        ambiguous = DataDesignRenderer.ambiguous_journeys(value.required_views)
        for title, target in overview_targets.items():
            if missing_steps := set(target.required_step_ids) - canonical.keys():
                issues.append(f"{title} needs unknown steps {sorted(missing_steps)}.")
            issues.extend(
                f"{title} needs a missing branch at {branch.from_step_id}: "
                f"{branch.condition}. Update required_views.required_branches "
                "to reference the exact intended transition condition."
                for branch in target.required_branches
                if branch.condition not in canonical.get(branch.from_step_id, {})
            )
            if title in ambiguous:
                issues.append(f"Give {title} a distinct journey selection branch.")
        if scenario_ids is not None:
            shown = {v.label for v in workflows if not v.scenario_ids}
            if absent := overview_targets.keys() - shown:
                issues.append(f"Missing required overview views: {sorted(absent)}.")
        requirements = {step.step_id: step.requirement_ids for step in value.steps}
        covered_scenarios = set()
        for workflow in workflows:
            if scenario_ids is not None and (
                len(workflow.scenario_ids) > 1
                or covered_scenarios.intersection(workflow.scenario_ids)
            ):
                issues.append(
                    "Give each scenario one distinct selectable path. "
                    f"Check {workflow.label}."
                )
            covered_scenarios.update(workflow.scenario_ids)
            label = workflow.label
            if workflow.entry_step_id not in canonical:
                issues.append(
                    f"Workflow {label} has an unknown entry step "
                    f"{workflow.entry_step_id}."
                )
                continue
            if not workflow.branches and canonical[workflow.entry_step_id]:
                issues.append(f"Select at least one branch for {label}.")
            if label.casefold() == "complete flow":
                issues.append("Use a distinct name from Complete flow.")
            outgoing: dict[str, list[str]] = {workflow.entry_step_id: []}
            seen_branches = set()
            for branch in workflow.branches:
                key = (branch.from_step_id, branch.condition)
                target = canonical.get(branch.from_step_id, {}).get(branch.condition)
                if target not in canonical or key in seen_branches:
                    issues.append(
                        f"Workflow {label} repeats or references a missing branch "
                        f"from {branch.from_step_id}: {branch.condition}."
                    )
                    continue
                seen_branches.add(key)
                outgoing.setdefault(branch.from_step_id, []).append(target)
                outgoing.setdefault(target, [])
            if DataDesignRenderer._reachable([workflow.entry_step_id], outgoing) != set(
                outgoing
            ):
                issues.append(
                    f"Every branch in {label} must be reachable from its entry."
                )
            incoming: dict[str, list[str]] = {step: [] for step in outgoing}
            for source, targets in outgoing.items():
                for target in targets:
                    incoming[target].append(source)
            exits = [step for step, targets in outgoing.items() if not targets]
            if not workflow.scenario_ids and (target := overview_targets.get(label)):
                issues.extend(
                    f"{label} must show {path.scenario_id} from "
                    f"{path.trigger_step_id} through {sorted(gaps)} "
                    f"to {path.result_step_ids} before handoff."
                    for path in journeys.get(label, ())
                    if (
                        gaps := DataDesignRenderer._missing_landmarks(
                            path, outgoing, incoming
                        )
                    )
                )
                missing_steps = set(target.required_step_ids) - outgoing.keys()
                missing_choices = [
                    (b.from_step_id, b.condition)
                    for b in target.required_branches
                    if (b.from_step_id, b.condition) not in seen_branches
                ]
                if missing_steps or missing_choices:
                    issues.append(
                        f"{label} omits steps {sorted(missing_steps)} "
                        f"or choices {missing_choices}."
                    )
            for case in workflow.scenario_ids:
                path = paths.get(case)
                if path is None:
                    continue
                if path.additional_runs:
                    issues.append(
                        f"{case} has multiple starts. Use named workflows "
                        "instead of a single legacy case view."
                    )
                    continue
                if missing := [
                    key for key in path.required_step_ids if not outgoing.get(key)
                ]:
                    issues.append(
                        f"{case} must continue through {missing} before its results."
                    )
                if workflow.entry_step_id != path.trigger_step_id or set(exits) != set(
                    path.result_step_ids
                ):
                    issues.append(
                        f"{case} must start at {path.trigger_step_id} and reach "
                        f"{path.result_step_ids}. Selected endpoints: {exits}."
                    )
            if DataDesignRenderer._reachable(exits, incoming) != set(outgoing):
                issues.append(f"Workflow {label} contains a path with no exit.")
            handoffs = {step for step in exits if canonical[step]}
            if handoffs != set(workflow.handoff_step_ids):
                issues.append(
                    f"Finish each path in {label} or explicitly list the continuing "
                    f"steps in handoff_step_ids: {sorted(handoffs)}."
                )
            cited = {req for step in outgoing for req in requirements[step]}
            unrelated = [
                case
                for case in workflow.scenario_ids
                if "-SC-" in case and case.partition("-SC-")[0] not in cited
            ]
            if unrelated or (
                workflow.scenario_ids and not workflow.branches and len(canonical) > 1
            ):
                issues.append(
                    f"Show the actual path and cite the owning requirement in {label} "
                    f"for {unrelated or workflow.scenario_ids}."
                )
        excluded = {item.scenario_id for item in value.non_flow_scenarios}
        if len(excluded) != len(value.non_flow_scenarios):
            issues.append("List each non-flow scenario once.")
        if overlap := covered_scenarios.intersection(excluded):
            issues.append(
                "Scenarios cannot be both shown and excluded: "
                + ", ".join(sorted(overlap))
            )
        if scenario_ids is not None:
            # Legacy artifacts carry separate selectable routes. New versions
            # verify the approved cases against landmarks in the shared graph.
            classified = (covered_scenarios or set(paths)) | excluded
            if paths and set(paths) != scenario_ids - excluded:
                issues.append(
                    "Match scenario_paths to all application scenarios exactly."
                )
            missing = sorted(scenario_ids - classified)
            unknown = sorted(classified - scenario_ids)
            if missing or unknown:
                issues.append(
                    "Reconcile approved scenario IDs in the shared flow. "
                    f"Missing: {missing}. "
                    f"Unknown: {unknown}."
                )
        if issues:
            raise WorkflowValidationError("\n".join(issues))

    @staticmethod
    def check_application_writes(
        model: EntityRelationshipDesign, catalog: dict, mapping: dict, flow: dict
    ) -> None:
        """Check ER-local additions without changing any approved source or mapping."""
        stores = {
            source["source_id"]: {field["name"] for field in source["fields"]}
            for source in catalog["sources"]
            if source.get("origin") == "application_created"
            and source.get("creation_authority")
        }
        approved = {
            (target["entity_id"], field["name"])
            for target in mapping["target_entities"]
            for field in target["fields"]
        }
        owners = defaultdict(set)
        for row in mapping["mappings"]:
            if row["status"] == "confirmed":
                owners[row["target_entity_id"], row["source_id"]].add(row["mapping_id"])
        uses = {
            step["step_id"]: set(step["input_ids"]) | set(step["output_ids"])
            for step in flow["steps"]
        }
        issues = []
        affected = set()
        for entity in model.entities:
            for field in entity.fields:
                write = field.generated_by
                if not write:
                    continue
                name = f"{entity.entity_id}.{field.name}"
                bindings = owners[entity.entity_id, write.source_id]
                if (
                    not bindings
                    or write.source_id not in stores
                    or field.name in stores[write.source_id]
                    or (entity.entity_id, field.name) in approved
                    or field.mapping_ids
                    or field.evidence_status != "proposed"
                ):
                    affected.add(entity.entity_id)
                    issues.append(
                        f"{name}: generated_by requires a new proposed field without "
                        "mapping IDs on an existing application-owned store."
                    )
                for step in write.step_ids:
                    if not uses.get(step, set()).intersection(
                        bindings | {entity.entity_id}
                    ):
                        affected.add(entity.entity_id)
                        issues.append(
                            f"{name}: {step} must use the entity or its mappings."
                        )
        if issues:
            raise ModelValidationError("\n".join(issues), affected)

    @staticmethod
    def check_field_contract(
        output: EntityRelationshipDesign, targets: list[dict]
    ) -> None:
        """Return all field contract differences together for a single model patch."""
        approved = {
            (entity["entity_id"], field["name"]): (
                field["data_type"],
                field["required"],
            )
            for entity in targets
            for field in entity["fields"]
        }
        issues = []
        affected = set()
        for entity_id, field in field_contract_changes(output, approved):
            data_type, required = approved[entity_id, field.name]
            affected.add(entity_id)
            issues.append(
                f"{entity_id}.{field.name} must keep {data_type}, required={required}."
            )
        if issues:
            raise FieldContractError(
                "Restore approved fields or identify a necessary mapping change "
                "with its flow step in mapping_blockers.\n" + "\n".join(issues),
                affected,
            )

    @staticmethod
    def model(
        output: BaseModel,
        approved_entity_ids: set[str],
        mapping_targets: dict[str, tuple[str, str]],
        approved_fields: dict[str, set[str]] | None = None,
        *,
        state_roles: dict[str, str] | None = None,
    ) -> RenderedDataDesign:
        """Render a logical ER diagram and reject invalid relationship references."""
        value = EntityRelationshipDesign.model_validate(output)
        if not value.design_rationale.strip():
            DataDesignRenderer._invalid(
                "Give an evidence-backed rationale for the approved data design."
            )
        entity_ids = {item.entity_id for item in value.entities}
        DataDesignRenderer._unique(
            [item.entity_id for item in value.entities], "entity"
        )
        if entity_ids != approved_entity_ids:
            added = sorted(entity_ids - approved_entity_ids)
            removed = sorted(approved_entity_ids - entity_ids)
            parts = []
            if added:
                parts.append(f"added {added}")
            if removed:
                parts.append(f"removed {removed}")
            detail = f" ({'; '.join(parts)})" if parts else ""
            DataDesignRenderer._invalid(
                "The final model must preserve every approved canonical entity"
                f"{detail}. Refresh Data Sources and Field Mapping (and Data Flow) "
                "first to add, split, or remove entities."
            )
        fields = {
            item.entity_id: {field.name for field in item.fields}
            for item in value.entities
        }
        recovery_ids = [record.entity_id for record in value.recovery_records]
        DataDesignRenderer._unique(recovery_ids, "workflow recovery entity")
        for entity_id, role in (state_roles or {}).items():
            if entity_id not in recovery_ids:
                DataDesignRenderer._invalid(
                    f"Describe recovery for {entity_id}, the approved {role} record."
                )
        for record in value.recovery_records:
            available = fields.get(record.entity_id, set())
            missing = set(record.identity_fields) - available
            if missing:
                DataDesignRenderer._invalid(
                    f"Recovery for {record.entity_id} references missing fields "
                    f"{sorted(missing)}."
                )
        field_details = {
            item.entity_id: {field.name: field for field in item.fields}
            for item in value.entities
        }
        if approved_fields is not None:
            for entity_id, expected_fields in approved_fields.items():
                if expected_fields - fields[entity_id]:
                    raise ModelValidationError(
                        f"Preserve approved fields for {entity_id}: "
                        f"{sorted(expected_fields - fields[entity_id])}",
                        {entity_id},
                    )
        retained_mappings = {
            mid
            for entity in value.entities
            for field in entity.fields
            for mid in field.mapping_ids
        }
        if missing_mappings := mapping_targets.keys() - retained_mappings:
            DataDesignRenderer._invalid(
                "Preserve approved mapping IDs: "
                + ", ".join(
                    f"{mid} on {'.'.join(mapping_targets[mid])}"
                    for mid in sorted(missing_mappings)
                )
            )
        missing_evidence = [
            (entity.entity_id, field.name, field.evidence_status)
            for entity in value.entities
            for field in entity.fields
            if field.evidence_status in {"observed", "approved"}
            and not (field.source_references or field.mapping_ids)
        ]
        if missing_evidence:
            raise ModelValidationError(
                "Each listed field has no evidence reference or approved mapping. "
                "Cite the supporting source or correct the evidence status for all: "
                + ", ".join(
                    f"{eid}.{name} ({status})" for eid, name, status in missing_evidence
                ),
                {eid for eid, _, _ in missing_evidence},
            )
        for entity in value.entities:
            for field in entity.fields:
                if field.evidence_status == "unresolved" and (
                    field.primary_key or field.unique
                ):
                    DataDesignRenderer._invalid(
                        f"{entity.entity_id}.{field.name} cannot assert a key or "
                        "uniqueness while its evidence status is unresolved."
                    )
            DataDesignRenderer._unique(
                [field.name for field in entity.fields], "entity field"
            )
            for field in entity.fields:
                actual = (entity.entity_id, field.name)
                for mid in field.mapping_ids:
                    expected = mapping_targets.get(mid)
                    if expected is None:
                        DataDesignRenderer._invalid(
                            f"{'.'.join(actual)} references unknown mapping {mid}."
                        )
                    elif actual != expected:
                        DataDesignRenderer._invalid(
                            f"{mid} belongs on {'.'.join(expected)}, "
                            f"not {'.'.join(actual)}."
                        )
        DataDesignRenderer._unique(
            [item.relationship_id for item in value.relationships], "relationship"
        )
        unique_endpoints = set()
        for entity in value.entities:
            _validate_unique_rules(entity)
            primary = [field for field in entity.fields if field.primary_key]
            for field in entity.fields:
                if field.unique or (field.primary_key and len(primary) == 1):
                    unique_endpoints.add((entity.entity_id, field.name))
        key_issues = []
        affected = set()
        for relation in value.relationships:
            pair = {relation.from_entity_id, relation.to_entity_id}
            endpoints = (
                f"{relation.relationship_id}: "
                f"{relation.from_entity_id}.{relation.from_field}"
                f" -> {relation.to_entity_id}.{relation.to_field}"
            )
            DataDesignRenderer._subset(
                {relation.from_entity_id, relation.to_entity_id}, entity_ids, "entity"
            )
            if (
                relation.from_field not in fields[relation.from_entity_id]
                or relation.to_field not in fields[relation.to_entity_id]
            ):
                raise ModelValidationError(
                    f"{endpoints}: each endpoint must exist in its entity.", pair
                )
            from_field = field_details[relation.from_entity_id][relation.from_field]
            to_field = field_details[relation.to_entity_id][relation.to_field]
            if (
                relation.status == "supported"
                and relation.cardinality in {"one_to_one", "one_to_many"}
                and relation.from_minimum == 1
                and to_field.required is False
            ):
                raise ModelValidationError(
                    f"{endpoints}: from_minimum=1 requires every "
                    f"{relation.to_entity_id} row to have a parent, but "
                    f"{relation.to_field} is explicitly nullable. Set "
                    "from_minimum=0 when the child can exist before the association, "
                    "or document the evidence requiring a non-null foreign key.",
                    pair,
                )
            if from_field.data_type.casefold() != to_field.data_type.casefold():
                raise ModelValidationError(
                    f"{endpoints}: types {from_field.data_type} and "
                    f"{to_field.data_type} differ.",
                    pair,
                )
            if relation.status == "proposed" and not relation.rationale.strip():
                DataDesignRenderer._invalid(
                    "Proposed relationships need their unresolved decision in "
                    "rationale."
                )
            if relation.status == "supported" and relation.cardinality == "unknown":
                DataDesignRenderer._invalid(
                    "A relationship with unknown maximum cardinality must be proposed."
                )
            if relation.status == "supported" and relation.cardinality == "one_to_many":
                parent_key = (relation.from_entity_id, relation.from_field)
                if parent_key not in unique_endpoints:
                    affected.update(pair)
                    key_issues.append(f"{endpoints} requires a unique parent field.")
                if (relation.to_entity_id, relation.to_field) in unique_endpoints:
                    affected.update(pair)
                    key_issues.append(
                        f"{endpoints}: the child field cannot be unique on its own "
                        "when the parent supports multiple child records."
                    )
            if (
                relation.status == "supported"
                and relation.cardinality == "one_to_one"
                and not (
                    (relation.from_entity_id, relation.from_field) in unique_endpoints
                    and (relation.to_entity_id, relation.to_field) in unique_endpoints
                )
            ):
                affected.update(pair)
                key_issues.append(f"{endpoints} requires unique fields on both sides.")
        if key_issues:
            raise ModelValidationError(
                "\n".join(key_issues)
                + "\nAlign the keys, direction, and cardinality with the evidence. "
                "If uniqueness or a composite join remains unconfirmed, mark the "
                "link proposed and explain its basis.",
                affected,
            )
        lines = ["# Entity Relationship Diagram", "", value.design_rationale, ""]
        if value.entities:
            lines.extend(["```mermaid", "erDiagram"])
        by_id = {
            item.entity_id: item.entity_id.replace("-", "_") for item in value.entities
        }
        for entity in value.entities:
            alias = DataDesignRenderer._escape(entity.name)
            lines.append(f'    {by_id[entity.entity_id]}["{alias}"] {{')
            for field in entity.fields:
                suffix = " PK" if field.primary_key else " UK" if field.unique else ""
                lines.append(
                    "        "
                    f"{DataDesignRenderer._name(field.data_type)} "
                    f"{DataDesignRenderer._name(field.name)}{suffix}"
                )
            lines.append("    }")
        for relation in value.relationships:
            if (
                relation.cardinality == "unknown"
                or relation.from_minimum is None
                or relation.to_minimum is None
            ):
                continue
            left_max = "}" if relation.cardinality == "many_to_many" else "|"
            right_max = "|" if relation.cardinality == "one_to_one" else "{"
            left_min = "|" if relation.from_minimum else "o"
            right_min = "|" if relation.to_minimum else "o"
            lines.append(
                f"    {by_id[relation.from_entity_id]} "
                f"{left_max}{left_min}--{right_min}{right_max} "
                f"{by_id[relation.to_entity_id]} : "
                f'"{relation.relationship_id} ({relation.status})"'
            )
        if value.entities:
            lines.extend(["```", ""])
        for entity in value.entities:
            lines.extend(
                [
                    f"## {entity.entity_id}: {entity.name}",
                    "",
                    "| Field | Type | Required | Key | Mappings | "
                    "Evidence status | Rationale |",
                    "|---|---|---|---|---|---|---|",
                ]
            )
            for field in entity.fields:
                key = "PK" if field.primary_key else "UK" if field.unique else "—"
                cells = (
                    field.name,
                    field.data_type,
                    {True: "Yes", False: "No", None: "Unknown"}[field.required],
                    key,
                    ", ".join(field.mapping_ids) or "—",
                    field.evidence_status,
                    field.rationale,
                )
                row = " | ".join(DataDesignRenderer._table_cell(cell) for cell in cells)
                lines.append(f"| {row} |")
            lines.append("")
        if value.recovery_records:
            lines.extend(["## Workflow recovery", ""])
            lines.extend(
                f"- {record.entity_id} ({', '.join(record.identity_fields)}): "
                f"{record.resume_trigger} {record.recovery_rule}"
                for record in value.recovery_records
            )
            lines.append("")
        for relation in value.relationships:
            left = f"{relation.from_entity_id}.{relation.from_field}"
            right = f"{relation.to_entity_id}.{relation.to_field}"
            from_max = "many" if relation.cardinality == "many_to_many" else "1"
            to_max = "1" if relation.cardinality == "one_to_one" else "many"
            if relation.cardinality == "unknown":
                from_max = to_max = "unknown"
            from_min = (
                "unknown" if relation.from_minimum is None else relation.from_minimum
            )
            to_min = "unknown" if relation.to_minimum is None else relation.to_minimum
            lines.extend(
                [
                    f"### {relation.relationship_id} ({relation.status})",
                    "",
                    f"- {left} per {right}: {from_min} to {from_max}",
                    f"- {right} per {left}: {to_min} to {to_max}",
                    "",
                ]
            )
            if (
                relation.cardinality == "unknown"
                or relation.from_minimum is None
                or relation.to_minimum is None
            ):
                lines.extend(
                    ["The diagram omits this connector while a bound is unknown.", ""]
                )
            if relation.rationale:
                lines.extend([relation.rationale, ""])
        DataDesignRenderer._list(lines, "Data Controls", value.data_controls)
        DataDesignRenderer._list(
            lines, "Questions to Resolve", value.unresolved_questions
        )
        return DataDesignRenderer._finish(value, lines)

    @staticmethod
    def _reachable(starts: list[str], next_by_id: dict[str, list[str]]) -> set[str]:
        """Visit all reachable nodes in a forward or reversed flow graph."""
        pending = starts.copy()
        visited: set[str] = set()
        while pending:
            current = pending.pop()
            if current not in visited:
                visited.add(current)
                pending.extend(next_by_id[current])
        return visited

    @staticmethod
    def _finish(value: BaseModel, lines: list[str]) -> RenderedDataDesign:
        """Normalize the review Markdown and serialize canonical JSON."""
        return RenderedDataDesign(
            structured_json=value.model_dump_json(),
            markdown="\n".join(lines).rstrip() + "\n",
        )

    @staticmethod
    def _list(lines: list[str], heading: str, values: list[str]) -> None:
        """Append a Markdown list only when the section has values."""
        if values:
            lines.extend(
                [f"### {heading}", "", *[f"- {value}" for value in values], ""]
            )

    @staticmethod
    def _unique(values: list[str], label: str) -> None:
        """Reject duplicated stable identifiers."""
        if len(values) != len(set(values)):
            DataDesignRenderer._invalid(f"Every {label} identifier must be unique.")

    @staticmethod
    def _subset(values: set[str], allowed: set[str], label: str) -> None:
        """Reject references to identifiers outside the approved inputs."""
        if not values.issubset(allowed):
            DataDesignRenderer._invalid(
                f"The output contains an unknown {label} reference."
            )

    @staticmethod
    def _invalid(message: str) -> None:
        """Convert integrity failures into the provider retry contract."""
        raise DataDesignValidationError(message)

    @staticmethod
    def _escape(value: str) -> str:
        """Escape text used in a quoted Mermaid node or edge label."""
        return " ".join(value.splitlines()).translate(_MERMAID_LABEL_ESCAPES)

    @staticmethod
    def _table_cell(value: str) -> str:
        """Keep review text inside a single Markdown table cell."""
        return " ".join(value.splitlines()).replace("|", r"\|")

    @staticmethod
    def _name(value: str) -> str:
        """Format a logical field name or type for a Mermaid attribute."""
        name = re.sub(r"[^A-Za-z0-9_\u00C0-\uFFFF]", "_", value).strip("_") or "field"
        if name[0].isdigit() or name in {"PK", "FK", "UK"}:
            return f"_{name}"
        return name


__all__ = ["DataDesignRenderer", "DataDesignValidationError", "RenderedDataDesign"]
