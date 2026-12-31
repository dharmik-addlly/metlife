"""Identify cross-record fixture links that need a business evidence check.

The ER model establishes joins. The independent reviewer decides whether a mismatch
is intentional for an approved scenario, such as a case that compares unrelated rows.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence

from core.v1.services.data_design.schemas import EntityRelationshipDesign
from core.v1.services.delivery_stages.schemas import (
    CaseFixture,
    FixtureValue,
    SyntheticDataset,
)


def fixture_link_warnings(
    dataset: SyntheticDataset,
    model: EntityRelationshipDesign,
    *,
    catalog_positions: Mapping[str, Sequence[int]] | None = None,
) -> list[str]:
    """Find mismatched selected rows and conflicting paths to the same identifier."""

    def position_of(entity: str, index: int) -> int:
        """Keep diagnostics addressable when a case loads a subset of each table."""
        return (
            index if catalog_positions is None else catalog_positions[entity][index - 1]
        )

    records = {
        table.entity_id: [
            dict(zip(table.columns, row, strict=True)) for row in table.rows
        ]
        for table in dataset.tables
    }
    columns = {table.entity_id: set(table.columns) for table in dataset.tables}
    links = [
        link
        for link in model.relationships
        if link.status == "supported"
        and link.cardinality in {"one_to_one", "one_to_many"}
        and link.from_field in columns.get(link.from_entity_id, ())
        and link.to_field in columns.get(link.to_entity_id, ())
    ]
    warnings = []
    for case in dataset.scenario_coverage:
        if not isinstance(case, CaseFixture) or case.disposition != "fixture":
            continue
        selected = defaultdict(list)
        for row in case.rows:
            selected[row.entity_id].append(row.row)
        for link in links:
            parent_id, child_id = link.from_entity_id, link.to_entity_id
            if (
                parent_id == child_id
                or len(selected[parent_id]) != 1
                or len(selected[child_id]) != 1
            ):
                continue
            parent_row, child_row = selected[parent_id][0], selected[child_id][0]
            parent_key = records[parent_id][parent_row - 1][link.from_field]
            child_key = records[child_id][child_row - 1][link.to_field]
            if child_key is not None and child_key != parent_key:
                warnings.append(
                    f"{case.test_id}: selected {child_id} row "
                    f"{position_of(child_id, child_row)} "
                    f"{link.to_field}={child_key!r} does not point to selected "
                    f"{parent_id} row {position_of(parent_id, parent_row)} "
                    f"{link.from_field}={parent_key!r}."
                )

    incoming = defaultdict(list)
    for link in links:
        incoming[link.to_entity_id].append(link)
    for link in links:
        parent_id, child_id = link.from_entity_id, link.to_entity_id
        for via in incoming[parent_id]:
            for direct in incoming[child_id]:
                if (
                    len({parent_id, child_id, via.from_entity_id}) != 3
                    or direct.from_entity_id != via.from_entity_id
                    or direct.from_field != via.from_field
                    or direct.to_field != via.to_field
                    or direct.to_field == link.to_field
                ):
                    continue
                values: dict[FixtureValue, set[FixtureValue]] = defaultdict(set)
                for row in records[parent_id]:
                    values[row[link.from_field]].add(row[via.to_field])
                for position, row in enumerate(records[child_id], 1):
                    value = row[direct.to_field]
                    related = values.get(row[link.to_field], set())
                    if (
                        value is not None
                        and len(related) == 1
                        and None not in related
                        and value not in related
                    ):
                        expected = next(iter(related))
                        warnings.append(
                            f"{child_id} row {position_of(child_id, position)} "
                            f"has {direct.to_field}="
                            f"{value!r} while linked {parent_id} has {via.to_field}="
                            f"{expected!r}."
                        )
    return list(dict.fromkeys(warnings))
