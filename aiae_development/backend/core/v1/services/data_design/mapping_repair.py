"""Resolve reviewer locations against the exact mapping draft under review.

Only unambiguous row references can drive a partial retry. The caller still
checks every binding and reviews the entire design before saving it.
"""

import re
from dataclasses import dataclass

from core.v1.services.agents.runtime.quality_review_models import ReviewFinding
from core.v1.services.data_design.schemas import (
    DataSourceCatalog,
    MappingFeasibilityDesign,
)

FieldKey = tuple[str, str]


@dataclass(frozen=True)
class MappingRepair:
    """Revisit all bindings of a cited input, including one-to-many mappings."""

    draft: MappingFeasibilityDesign
    fields: frozenset[FieldKey]

    @classmethod
    def from_findings(
        cls, draft: MappingFeasibilityDesign, findings: list[ReviewFinding]
    ) -> MappingRepair | None:
        """Fall back to full planning on stale, inconsistent or broad locations."""
        if not findings:
            return None
        by_id = {m.mapping_id: m for m in draft.mappings}
        fields = set()
        for finding in findings:
            location = finding.location.removeprefix("$.")
            if re.fullmatch(
                r"(?:mappings\s*->\s*)?MAP-\d{3}(?: and MAP-\d{3})*", location
            ):
                for identifier in re.findall(r"MAP-\d{3}", location):
                    row = by_id.get(identifier)
                    if row is None:
                        return None
                    fields.add((row.source_id, row.source_field))
                continue
            match = re.fullmatch(
                r"(mappings|unmapped_fields|feature_feasibility|unresolved_questions)"
                r"(?:\[([0-9]{1,6})\]|/([0-9]{1,6}))(?:[./]([a-z_]+))?"
                r"(?: \((MAP-[0-9]{3})\))?",
                location.removeprefix("#").removeprefix("/"),
            )
            if match is None:
                return None
            section, indexed, pointed, attribute, mapping_id = match.groups()
            index = int(indexed or pointed)
            rows = getattr(draft, section)
            if index >= len(rows):
                return None
            row = rows[index]
            if attribute and attribute not in getattr(type(row), "model_fields", {}):
                return None
            if mapping_id and mapping_id != getattr(row, "mapping_id", None):
                return None
            if section in {"mappings", "unmapped_fields"}:
                fields.add((row.source_id, row.source_field))
        return cls(draft, frozenset(fields))

    def catalog_slice(self, catalog: DataSourceCatalog) -> DataSourceCatalog:
        """Supply only the input fields being replaced, with original provenance."""
        sources = []
        for source in catalog.sources:
            selected = [
                f for f in source.fields if (source.source_id, f.name) in self.fields
            ]
            if selected:
                sources.append(source.model_copy(update={"fields": selected}))
        return catalog.model_copy(update={"sources": sources})
