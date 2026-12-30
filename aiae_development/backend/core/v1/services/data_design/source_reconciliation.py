"""Reconcile source identities and evidence before catalog review.

Merge aliases of the same reference table and verify workbook fields against the
uploaded sheets while keeping the current draft's unresolved questions intact.
"""

import json
import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.data_design.rendering import DataDesignValidationError
from core.v1.services.data_design.schemas import (
    DataSource,
    DataSourceCatalog,
    SourceField,
    SourceNameRevision,
)


def catalog_source_key(source: DataSource) -> tuple[str, ...]:
    """Identify the physical interface independently of generated row IDs."""
    # Distinct files from one system can use identical worksheet or object names.
    filename = ""
    if source.source_type == "file" and source.object_name:
        path = PurePosixPath(source.name.replace("\\", "/"))
        if path.suffix:
            filename = path.name.casefold()
    return (
        source.system_name.strip().casefold(),
        (source.object_name or source.name).strip().casefold(),
        source.direction,
        source.origin,
        source.source_type,
        filename,
    )


def _workbook_names(item: DataSource) -> list[str]:
    """Find physical workbook names eligible for sheet-level qualification."""
    if item.origin != "existing" or item.source_type != "file":
        return []
    return [
        PurePosixPath(value.replace("\\", "/")).name.casefold()
        for value in (item.name, item.system_name)
        if value.lower().endswith((".xls", ".xlsx"))
    ]


class CatalogInventoryError(DataDesignValidationError):
    """Retain the exact repairable catalog rows for an inventory mismatch."""

    def __init__(self, issues: list[str], targets: set[str] | None) -> None:
        """Attach the affected catalog entries to the validation diagnostic."""
        super().__init__("\n".join(issues))
        self.targets = targets


def validate_catalog_inventory(
    catalog: DataSourceCatalog,
    reviewed_sources: Sequence[DataSource],
    *,
    workbook_profiles_checked: bool = False,
) -> None:
    """Check a reconciled catalog against the evidence for each interface."""
    reviewed = defaultdict(list)
    candidates = defaultdict(list)
    for row in reviewed_sources:
        reviewed[catalog_source_key(row)].append(row)
    for row in catalog.sources:
        candidates[catalog_source_key(row)].append(row)

    issues = []
    targets = set()
    all_located = True
    for key in sorted(reviewed.keys() | candidates.keys()):
        evidence = reviewed[key]
        rows = candidates[key]
        verified = {
            field.name.casefold(): field.name
            for source in evidence
            for field in source.fields
            if field.availability == "verified"
        }
        present = {field.name.casefold() for row in rows for field in row.fields}
        missing = sorted(verified[name] for name in verified.keys() - present)
        if missing:
            if len(rows) == 1:
                location = rows[0].source_id
                targets.add(location)
            else:
                location = " / ".join(part for part in key if part)
                all_located = False
            issues.append(
                render_prompt(
                    "data_design/generation_messages",
                    "retry_missing_source_fields",
                    location=location,
                    field_names=json.dumps(missing, ensure_ascii=False),
                )
            )
        for row in rows:
            # Workbook qualification already checked every positive status and
            # field against the exact sheet. That direct evidence can include
            # headers omitted by the model when it summarized the inventory.
            if workbook_profiles_checked and _workbook_names(row):
                continue
            unsupported = sorted(
                field.name
                for field in row.fields
                if field.availability == "verified"
                and field.name.casefold() not in verified
            )
            if unsupported:
                targets.add(row.source_id)
                issues.append(
                    render_prompt(
                        "data_design/generation_messages",
                        "inventory_unverified_fields",
                        location=row.source_id,
                        field_names=json.dumps(unsupported, ensure_ascii=False),
                    )
                )
            for label, state in (
                ("existence", "verified"),
                ("access", "available"),
                ("sample_data", "available"),
            ):
                if getattr(row, label) == state and not any(
                    getattr(source, label) == state for source in evidence
                ):
                    targets.add(row.source_id)
                    issues.append(
                        render_prompt(
                            "data_design/generation_messages",
                            "inventory_unsupported_status",
                            location=row.source_id,
                            label=label,
                            state=state,
                        )
                    )
    if issues:
        raise CatalogInventoryError(issues, targets if all_located else None)


@dataclass
class SourceNameRepair:
    """Hold an unapproved catalog in memory while repairing its origin labels."""

    draft: dict
    targets: dict[str, dict]

    @classmethod
    def from_failure(cls, error: Exception, output: object) -> SourceNameRepair | None:
        """Recover a repair scope when the source name failure is identifiable."""
        if isinstance(error, StructuredResponseError):
            info = error.diagnostics
            if (
                info["category"] != "schema"
                or info["schema"] != "DataSourceCatalog"
                or not error.raw_response
                # Diagnostics are capped at 20. A full list may hide other defects.
                or not 0 < len(info["issues"]) < 20
            ):
                return None
            indices = set()
            for issue in info["issues"]:
                match issue["path"]:
                    case ["sources", int(index), "system_name"] if (
                        issue["issue"] == "string_too_long"
                    ):
                        indices.add(index)
                    case _:
                        return None
            # The provider already checked JSON syntax. The patched result must
            # still pass the original schema before it can reach review or storage.
            draft = json.loads(error.raw_response)
            if not isinstance(draft, dict) or not isinstance(
                draft.get("sources"), list
            ):
                return None
        elif isinstance(error, QualityReviewError) and isinstance(
            output, DataSourceCatalog
        ):
            if not error.review.findings or any(
                "system_name" not in row.location for row in error.review.findings
            ):
                return None
            draft = output.model_dump(mode="json")
            locations = " ".join(row.location for row in error.review.findings)
            indices = {
                int(i)
                for i in re.findall(r"sources(?:\[|/)(\d{1,5})(?:\]|/)", locations)
            }
            ids = set(re.findall(r"\bSRC-\d{3}\b", locations))
            named = {i for i, src in enumerate(output.sources) if src.source_id in ids}
            if len(named) != len(ids) or (named and indices and named != indices):
                return None
            indices.update(named)
        else:
            return None
        rows = draft["sources"]
        if (
            not indices
            or min(indices) < 0
            or max(indices) >= len(rows)
            or any(
                not isinstance(row, dict)
                or not isinstance(row.get("source_id"), str)
                or not isinstance(row.get("gaps"), list)
                for row in rows
            )
            or len({r["source_id"] for r in rows}) != len(rows)
        ):
            return None
        return cls(draft, {rows[i]["source_id"]: rows[i] for i in sorted(indices)})

    def apply(self, revision: SourceNameRevision) -> DataSourceCatalog:
        """Keep the original sources, fields, ownership and evidence intact."""
        updates = {row.source_id: row for row in revision.updates}
        if (
            len(updates) != len(revision.updates)
            or updates.keys() != self.targets.keys()
        ):
            raise DataDesignValidationError(
                "Correct each requested source name exactly once."
            )
        rows = []
        for row in self.draft["sources"]:
            if change := updates.get(row["source_id"]):
                row = dict(
                    row,
                    system_name=change.system_name,
                    gaps=list(dict.fromkeys([*row["gaps"], *change.gaps])),
                )
            rows.append(row)
        if rows == self.draft["sources"]:
            raise DataDesignValidationError(
                "The source revision did not change the catalog."
            )
        return DataSourceCatalog.model_validate(
            dict(self.draft, sources=rows), strict=True
        )


def _combine(primary: DataSource, supporting: DataSource) -> DataSource:
    """Preserve both citations and all fields for one physical table."""
    fields = {field.name: field for field in primary.fields}
    for field in supporting.fields:
        prior = fields.get(field.name)
        fields[field.name] = (
            prior.model_copy(
                update={
                    "source_references": list(
                        dict.fromkeys(prior.source_references + field.source_references)
                    )
                }
            )
            if prior
            else field
        )
    return primary.model_copy(
        update={
            "fields": list(fields.values()),
            "source_references": list(
                dict.fromkeys(primary.source_references + supporting.source_references)
            ),
        }
    )


def _is_unqualified(source: DataSource) -> bool:
    """Detect an object name repeated in place of its database identity."""
    return (
        source.system_name.strip().casefold()
        == (source.object_name or "").strip().casefold()
    )


def reconcile_database_references(
    sources: Sequence[DataSource], inventory: Sequence[DataSource] = ()
) -> list[DataSource]:
    """Resolve unqualified table references when a single reference store owns them.

    A named database or application-created source is a separate identity. An
    inferred direction on an unqualified mention does not define a new interface.
    """
    tables: dict[str, list[DataSource]] = defaultdict(list)
    anchors: dict[str, list[DataSource]] = defaultdict(list)
    for item in sources:
        if (
            item.origin == "existing"
            and item.source_type == "database"
            and item.object_name
        ):
            tables[item.object_name].append(item)
    for item in inventory:
        if (
            item.origin == "existing"
            and item.source_type == "database"
            and item.object_name
        ):
            anchors[item.object_name].append(item)

    replacements = {}
    removed = set()
    for name, entries in tables.items():
        described = anchors[name] + entries
        named = [item for item in described if not _is_unqualified(item)]
        identities = {(item.system_name, item.direction) for item in named}
        if len(identities) != 1 or named[0].direction != "reference":
            continue
        # Only fold aliases back into an evidenced reference store. Independently
        # named interfaces and unrelated candidates with the same name stay separate.
        if all(not _is_unqualified(entry) for entry in described) and not anchors[name]:
            continue
        primary = next(
            (entry for entry in entries if not _is_unqualified(entry)), entries[0]
        )
        supporting_entries = [entry for entry in described if entry is not primary]
        if not supporting_entries:
            continue
        owners = {item.owner for item in described if item.owner}
        if len(owners) > 1:
            continue
        # The inventory predates project answers. Merge gaps only among peers
        # in this draft, so a corrected catalog stays corrected on every retry.
        gaps = list(dict.fromkeys(gap for entry in entries for gap in entry.gaps))
        resolved = primary.model_copy(
            update={
                "system_name": named[0].system_name,
                "direction": "reference",
                "gaps": gaps,
            }
        )
        for entry in supporting_entries:
            resolved = _combine(resolved, entry)
        if not primary.owner and owners:
            resolved = resolved.model_copy(update={"owner": next(iter(owners))})
        replacements[id(primary)] = resolved
        removed.update(id(entry) for entry in entries if entry is not primary)
    return [
        replacements.get(id(item), item) for item in sources if id(item) not in removed
    ]


def qualify_catalog_evidence(
    sources: Sequence[DataSource], profiles: Sequence[AISource]
) -> list[DataSource]:
    """Use profiled workbook headers as evidence for physical Excel inputs."""
    sheets = [
        (profile, sheet)
        for profile in profiles
        for sheet in json.loads(profile.content)["worksheets"]
    ]
    qualified = []
    for item in sources:
        filenames = _workbook_names(item)
        if not filenames:
            qualified.append(item)
            continue
        matches = [
            (profile, sheet)
            for profile, sheet in sheets
            if profile.display_name.casefold() in filenames
            and sheet["worksheet"] == item.object_name
        ]
        cited = [
            (profile, sheet)
            for profile, sheet in matches
            if any(str(profile.artifact_id) in ref for ref in item.source_references)
        ]
        matches = cited or matches
        observed = matches[0] if len(matches) == 1 else None
        changes = {}
        headers = set()
        if observed:
            profile, sheet = observed
            headers = {column["name"] for column in sheet["columns"]}
            changes = {
                "name": profile.display_name,
                "existence": "verified",
                "access": "available",
                "sample_data": "available" if sheet["data_rows"] else "missing",
                "source_references": list(
                    dict.fromkeys([*item.source_references, profile.display_name])
                ),
            }
        else:
            changes = {
                "existence": "described"
                if item.existence == "verified"
                else item.existence,
                "access": "unknown" if item.access == "available" else item.access,
                "sample_data": "unknown"
                if item.sample_data == "available"
                else item.sample_data,
            }
        fields: list[SourceField] = []
        for field in item.fields:
            if observed and field.name in headers:
                field = field.model_copy(
                    update={
                        "availability": "verified",
                        "source_references": list(
                            dict.fromkeys(
                                [*field.source_references, profile.display_name]
                            )
                        ),
                    }
                )
            elif field.availability == "verified":
                field = field.model_copy(update={"availability": "described"})
            fields.append(field)
        qualified.append(item.model_copy(update={**changes, "fields": fields}))
    return qualified
