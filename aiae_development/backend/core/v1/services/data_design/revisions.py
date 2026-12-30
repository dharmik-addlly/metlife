"""Edit the saved catalog or mapping and validate the assembled design.

Only explicitly removed IDs are deleted.
All other rows remain available for cross-reference checks.
"""

from pydantic import Field

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.data_design.rendering import DataDesignValidationError
from core.v1.services.data_design.schemas import (
    DataSource,
    DataSourceCatalog,
    FeatureFeasibility,
    FieldMapping,
    MappingFeasibilityDesign,
    NonDataRequirement,
    TargetEntity,
    UnmappedSourceField,
)
from core.v1.services.lifecycle.revision_items import merge_items


class SourceCatalogRevision(StructuredOutput):
    """Specify source changes, explicit removals and optional catalog notes."""

    sources: list[DataSource] = Field(default_factory=list)
    remove_source_ids: list[str] = Field(default_factory=list)
    non_data_requirements: list[NonDataRequirement] | None = None
    unresolved_questions: list[str] | None = None


class MappingRevision(StructuredOutput):
    """Specify target, binding and feasibility changes by stable ID."""

    target_entities: list[TargetEntity] = Field(default_factory=list)
    remove_entity_ids: list[str] = Field(default_factory=list)
    mappings: list[FieldMapping] = Field(default_factory=list)
    remove_mapping_ids: list[str] = Field(default_factory=list)
    feature_feasibility: list[FeatureFeasibility] = Field(default_factory=list)
    remove_requirement_ids: list[str] = Field(default_factory=list)
    design_rationale: str | None = None
    unmapped_fields: list[UnmappedSourceField] | None = None
    unresolved_questions: list[str] | None = None

    def require_selected_row(self, base: MappingFeasibilityDesign, target: str) -> None:
        """Permit updates, splits and removal of the selected binding."""
        original = {m.mapping_id: m for m in base.mappings}
        if (
            target not in original
            or set(self.remove_mapping_ids) - {target}
            or any(
                m.mapping_id in original
                and m.mapping_id != target
                and m != original[m.mapping_id]
                for m in self.mappings
            )
        ):
            raise DataDesignValidationError("Keep other existing mappings unchanged.")
        owners = set(original[target].requirement_ids)
        owners.update(k for m in self.mappings for k in m.requirement_ids)
        owners.update(
            f.requirement_id
            for f in base.feature_feasibility
            if target in f.mapping_ids
        )
        if any(f.requirement_id not in owners for f in self.feature_feasibility):
            raise DataDesignValidationError(
                "Only update feasibility for the selected binding."
            )


class UnchangedInventoryError(DataDesignValidationError):
    """Keep writer feedback private and name the failed inventory in the workflow."""

    def __init__(self, base: DataSourceCatalog | MappingFeasibilityDesign) -> None:
        """Locate invalid inventory edits in the relevant design stage."""
        catalog = isinstance(base, DataSourceCatalog)
        stage = "Data Sources" if catalog else "Field Mapping"
        self.validation_locations = (
            "data_source_catalog" if catalog else "data_mapping_feasibility",
        )
        super().__init__(
            render_prompt(
                "data_design/generation_messages",
                "unchanged_catalog" if catalog else "unchanged_mapping",
            ),
            message=f"{stage} received a correction that made no changes. "
            "The draft has not passed review. Retry this step.",
        )


def apply_inventory_revision(
    base: DataSourceCatalog | MappingFeasibilityDesign,
    edit: SourceCatalogRevision | MappingRevision,
) -> DataSourceCatalog | MappingFeasibilityDesign:
    """Merge named edits and reject a mismatched, invalid or unchanged inventory."""
    if isinstance(base, DataSourceCatalog) and isinstance(edit, SourceCatalogRevision):
        sections = {"sources": ("source_id", "remove_source_ids")}
    elif isinstance(base, MappingFeasibilityDesign) and isinstance(
        edit, MappingRevision
    ):
        sections = {
            "target_entities": ("entity_id", "remove_entity_ids"),
            "mappings": ("mapping_id", "remove_mapping_ids"),
            "feature_feasibility": ("requirement_id", "remove_requirement_ids"),
        }
    else:
        raise DataDesignValidationError("Use the revision schema for this artifact.")
    values = base.model_dump()
    try:
        for section, (key, removals) in sections.items():
            values[section] = merge_items(
                getattr(base, section),
                getattr(edit, section),
                getattr(edit, removals),
                key,
            )
        for name in type(edit).model_fields:
            if (
                name in values
                and name not in sections
                and getattr(edit, name) is not None
            ):
                values[name] = getattr(edit, name)
        merged = type(base).model_validate(values)
    except ValueError as exc:
        raise DataDesignValidationError(str(exc)) from exc
    if merged == base:
        raise UnchangedInventoryError(base)
    return merged
