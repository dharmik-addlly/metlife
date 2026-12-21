"""Validate and render structured Data Design drafts for human review.

The renderer performs only integrity checks that prevent broken traceability or graphs,
then creates concise Markdown while preserving the provider output as canonical JSON.
"""

import json
import logging
import re
from collections import defaultdict
from dataclasses import dataclass
from uuid import UUID

from pydantic import BaseModel

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    DataSourceCatalog,
    EntityRelationshipDesign,
    FieldMapping,
    MappingFeasibilityDesign,
    TargetEntity,
    UnmappedSourceField,
)
from utils.v1.errors import ProviderUnavailableError

logger = logging.getLogger(__name__)

_MERMAID_LABEL_ESCAPES = str.maketrans(
    {character: f"#{ord(character)};" for character in '"%#\\`|<>'}
)


@dataclass(frozen=True, slots=True)
class RenderedDataDesign:
    """Hold canonical structured content and the Markdown review presentation."""

    structured_json: str
    markdown: str


class DataDesignValidationError(ProviderUnavailableError):
    """Keep an internal correction hint while exposing the normal provider error."""

    def __init__(self, detail: str) -> None:
        """Create a provider-compatible error with an actionable repair detail."""
        super().__init__("provider_invalid_response")
        self.detail = detail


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
    def reference_ids(output: BaseModel, sources: tuple[AISource, ...]) -> None:
        """Reject invented immutable IDs and filename/ID mismatches in citations."""
        by_id = {str(source.artifact_id): source.display_name for source in sources}
        if isinstance(output, DataFlowDesign):
            allowed: dict[UUID, list[AISource]] = {}
            for source in sources:
                if source.category != "data_flow_design":
                    allowed.setdefault(source.artifact_id, []).append(source)
            for step in output.steps:
                for cite in step.evidence:
                    if cite.artifact_id not in allowed:
                        DataDesignRenderer._invalid(
                            f"{step.step_id} cites unavailable evidence "
                            f"{cite.artifact_id}. Use a supplied supporting artifact, "
                            "not a previous flow draft."
                        )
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
                                DataDesignRenderer._invalid(
                                    f"{step.step_id} cites {anchor}, which is absent "
                                    "from the cited artifact. Use its exact locator."
                                )
        if isinstance(output, DataSourceCatalog):
            authority_issues = []
            for item in output.sources:
                if item.origin != "application_created":
                    continue
                quote = item.creation_authority
                if not quote or not any(
                    isinstance(source.content, str)
                    and " ".join(quote.split()) in " ".join(source.content.split())
                    and any(
                        str(source.artifact_id) in reference
                        for reference in item.source_references
                    )
                    for source in sources
                ):
                    authority_issues.append(
                        f"{item.source_id} ({item.name}): creation_authority must "
                        "copy an exact creation-authority quote from an artifact "
                        "named in this source's source_references. Current quote: "
                        + repr((quote or "")[:500])
                    )
            if authority_issues:
                DataDesignRenderer._invalid(
                    "Application-created sources require an exact creation "
                    "authority quote and a reference to its supplied artifact.\n"
                    + "\n".join(authority_issues)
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

        visit(output.model_dump(mode="json"))

    @staticmethod
    def sources(
        output: BaseModel, requirement_ids: set[str] | None = None
    ) -> RenderedDataDesign:
        """Render a source catalog after checking stable source identities."""
        value = DataSourceCatalog.model_validate(output)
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
        lines = ["# Data Sources", ""]
        DataDesignRenderer._list(
            lines,
            "Requirements Without Data Dependencies",
            [
                f"{item.requirement_id}: {item.reason}"
                for item in value.non_data_requirements
            ],
        )
        for source in value.sources:
            lines.extend(
                [
                    f"## {source.source_id}: {source.name}",
                    "",
                    f"- System: {source.system_name}",
                    f"- Type: {source.source_type}",
                    f"- Direction: {source.direction}",
                    f"- Exists: {source.existence}",
                    f"- Access: {source.access}",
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
    ) -> None:
        """Validate one field group or the complete set against its exact scope."""
        targets = {
            entity.entity_id: {f.name for f in entity.fields} for entity in entities
        }
        DataDesignRenderer._unique([item.entity_id for item in entities], "entity")
        DataDesignRenderer._unique([item.mapping_id for item in mappings], "mapping")
        issues = []
        copies = defaultdict(set)
        for item in mappings:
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
        for (source, _, entity, target), names in copies.items():
            if len(names) > 1:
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
                active.append(f"{item.source_id}.{item.source_field}")
            if item.source_field not in source_fields.get(item.source_id, set()):
                issues.append(
                    f"Unknown unmapped field {item.source_id}.{item.source_field} "
                    "in this scope."
                )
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
            DataDesignRenderer._invalid("\n".join(issues))

    @staticmethod
    def mapping(
        output: BaseModel,
        source_fields: dict[str, set[str]],
        requirement_ids: set[str],
        ready_sources: set[str] | None = None,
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
        )
        mapping_ids = {item.mapping_id for item in value.mappings}
        covered = {item.requirement_id for item in value.feature_feasibility}
        if covered != requirement_ids:
            DataDesignRenderer._invalid(
                "Feasibility must include every approved requirement exactly once."
            )
        DataDesignRenderer._unique(
            [item.requirement_id for item in value.feature_feasibility], "feasibility"
        )
        issues = []
        for item in value.feature_feasibility:
            if unknown := set(item.mapping_ids) - mapping_ids:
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
                issues.append(
                    f"{item.requirement_id} references mappings that do not support it."
                )
            no_data = item.data_dependency == "none"
            if (
                item.status == "partially_feasible"
                and not no_data
                and not selected_mappings
            ):
                issues.append(
                    f"{item.requirement_id} needs an evidenced field mapping "
                    "for its implementable subset; otherwise use needs_information."
                )
            if no_data and (
                not item.data_dependency_rationale.strip() or selected_mappings
            ):
                issues.append(
                    f"{item.requirement_id}: no data dependency needs a reason "
                    "and no mappings."
                )
            if item.data_dependency == "unknown" and item.status == "fully_feasible":
                issues.append(
                    f"{item.requirement_id}: unknown data dependency cannot "
                    "be fully feasible."
                )
            if item.status == "fully_feasible" and item.additional_data_needed:
                issues.append(
                    f"{item.requirement_id} cannot be fully feasible while it still "
                    "needs additional data or a business decision."
                )
            if (
                item.status == "fully_feasible"
                and not no_data
                and (
                    not selected_mappings
                    or any(
                        mapping.status != "confirmed" for mapping in selected_mappings
                    )
                    or (
                        ready_sources is not None
                        and any(
                            mapping.source_id not in ready_sources
                            for mapping in selected_mappings
                        )
                    )
                )
            ):
                issues.append(
                    f"{item.requirement_id} needs confirmed mappings from verified, "
                    "accessible sources or explicitly authorized new data contracts."
                )
            if item.status != "fully_feasible" and not item.additional_data_needed:
                issues.append(
                    f"{item.requirement_id} must name the additional data needed."
                )
        if issues:
            DataDesignRenderer._invalid("\n".join(issues))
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
    def flow(
        output: BaseModel,
        requirement_ids: set[str],
        data_ids: set[str],
    ) -> RenderedDataDesign:
        """Render a flow after checking its shape, traceability, and reachable exits."""
        value = DataFlowDesign.model_validate(output)
        step_ids = {item.step_id for item in value.steps}
        DataDesignRenderer._unique([item.step_id for item in value.steps], "flow step")
        if value.steps:
            DataDesignRenderer._subset({value.start_step_id}, step_ids, "start step")
        elif value.start_step_id is not None:
            DataDesignRenderer._invalid("An empty flow must have start_step_id=null.")
        lineage_ids = data_ids | step_ids
        outgoing: dict[str, list[str]] = {}
        incoming: dict[str, list[str]] = {step_id: [] for step_id in step_ids}
        outcomes = []
        for item in value.steps:
            for direction, references in (
                ("input", item.input_ids),
                ("output", item.output_ids),
            ):
                unknown = sorted(set(references) - lineage_ids)
                if unknown:
                    DataDesignRenderer._invalid(
                        f"{item.step_id} has unknown {direction} references: "
                        + ", ".join(unknown)
                        + ". Use approved source, mapping or entity IDs, "
                        "or an existing flow step ID."
                    )
            targets = [edge.to_step_id for edge in item.transitions]
            DataDesignRenderer._subset(set(targets), step_ids, "next step")
            outgoing[item.step_id] = targets
            for target in targets:
                incoming[target].append(item.step_id)
            count = len(targets)
            if (
                (item.kind == "outcome" and count)
                or (item.kind == "action" and count != 1)
                or (item.kind in {"router", "decision"} and count < 2)
            ):
                DataDesignRenderer._invalid(
                    f"{item.step_id} is a {item.kind} with {count} transitions. "
                    "Use zero for an outcome, one for an action, and at least "
                    "two for a router or decision."
                )
            if item.kind == "outcome":
                outcomes.append(item.step_id)
            if item.kind == "router" and (item.input_ids or item.output_ids):
                DataDesignRenderer._invalid(
                    f"{item.step_id} is a router and cannot consume or produce data."
                )
            conditions = [
                " ".join(edge.condition.casefold().split()).rstrip(".!?")
                for edge in item.transitions
            ]
            if len(set(conditions)) != count:
                DataDesignRenderer._invalid(
                    f"{item.step_id} has duplicate branch conditions. "
                    "Give each distinct route a distinct condition."
                )
            if count > 1 and set(conditions) & {"always", "continue", "next", "then"}:
                DataDesignRenderer._invalid(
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
                DataDesignRenderer._invalid(
                    f"{item.step_id} uses Yes or No without exactly one of each. "
                    "Use Yes and No together for a binary decision, or name the cases."
                )
            DataDesignRenderer._subset(
                set(item.requirement_ids), requirement_ids, "requirement"
            )
        non_data_ids = {item.requirement_id for item in value.non_data_requirements}
        DataDesignRenderer._unique(
            [item.requirement_id for item in value.non_data_requirements],
            "non-data requirement",
        )
        DataDesignRenderer._subset(non_data_ids, requirement_ids, "requirement")
        starts = [value.start_step_id] if value.start_step_id is not None else []
        if DataDesignRenderer._reachable(starts, outgoing) != step_ids:
            DataDesignRenderer._invalid(
                "Every data flow step must be reachable from the start."
            )
        trapped = step_ids - DataDesignRenderer._reachable(outcomes, incoming)
        if trapped:
            DataDesignRenderer._invalid(
                "No outcome is reachable from these steps: "
                + ", ".join(sorted(trapped))
                + ". Model an evidenced end state for the path or retry."
            )
        covered = {req for item in value.steps for req in item.requirement_ids}
        if covered & non_data_ids:
            DataDesignRenderer._invalid(
                "A requirement cannot be both data-relevant and non-data."
            )
        if covered | non_data_ids != requirement_ids:
            DataDesignRenderer._invalid(
                "Classify every approved requirement as flow-covered or non-data."
            )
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
            DataDesignRenderer._invalid(
                "The final model must preserve every approved canonical entity."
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
                    DataDesignRenderer._invalid(
                        f"Preserve approved fields for {entity_id}: "
                        f"{sorted(expected_fields - fields[entity_id])}"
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
        for entity in value.entities:
            for field in entity.fields:
                if field.evidence_status in {"observed", "approved"} and not (
                    field.source_references or field.mapping_ids
                ):
                    DataDesignRenderer._invalid(
                        f"{entity.entity_id}.{field.name} is {field.evidence_status} "
                        "but has no evidence reference or approved mapping."
                    )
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
            primary = [field for field in entity.fields if field.primary_key]
            for field in entity.fields:
                if field.unique or (field.primary_key and len(primary) == 1):
                    unique_endpoints.add((entity.entity_id, field.name))
        key_issues = []
        for relation in value.relationships:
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
                DataDesignRenderer._invalid(
                    f"{endpoints}: each endpoint must exist in its entity."
                )
            from_field = field_details[relation.from_entity_id][relation.from_field]
            to_field = field_details[relation.to_entity_id][relation.to_field]
            if (
                relation.status == "supported"
                and relation.cardinality in {"one_to_one", "one_to_many"}
                and relation.from_minimum == 1
                and to_field.required is False
            ):
                DataDesignRenderer._invalid(
                    f"{endpoints}: from_minimum=1 requires every "
                    f"{relation.to_entity_id} row to have a parent, but "
                    f"{relation.to_field} is explicitly nullable. Set "
                    "from_minimum=0 when the child can exist before the association, "
                    "or document the evidence requiring a non-null foreign key."
                )
            if from_field.data_type.casefold() != to_field.data_type.casefold():
                DataDesignRenderer._invalid(
                    f"{endpoints}: types {from_field.data_type} and "
                    f"{to_field.data_type} differ."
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
                    key_issues.append(f"{endpoints} requires a unique parent field.")
                if (relation.to_entity_id, relation.to_field) in unique_endpoints:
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
                key_issues.append(f"{endpoints} requires unique fields on both sides.")
        if key_issues:
            DataDesignRenderer._invalid(
                "\n".join(key_issues)
                + "\nAlign the keys, direction, and cardinality with the evidence. "
                "If uniqueness or a composite join remains unconfirmed, mark the "
                "link proposed and explain its basis."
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
            for record in value.recovery_records:
                lines.append(
                    f"- {record.entity_id} ({', '.join(record.identity_fields)}): "
                    f"{record.resume_trigger} {record.recovery_rule}"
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
            structured_json=value.model_dump_json(indent=2),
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
