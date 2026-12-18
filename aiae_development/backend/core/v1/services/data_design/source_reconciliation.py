"""Reconcile source identities and evidence before catalog review.

Merge aliases of the same reference table and verify workbook fields against the
uploaded sheets while keeping the current draft's unresolved questions intact.
"""

import json
from collections import defaultdict
from collections.abc import Sequence
from pathlib import PurePosixPath

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.data_design.schemas import DataSource, SourceField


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
        filenames = [
            PurePosixPath(value.replace("\\", "/")).name.casefold()
            for value in (item.name, item.system_name)
            if value.lower().endswith((".xls", ".xlsx"))
        ]
        if item.origin != "existing" or item.source_type != "file" or not filenames:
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
