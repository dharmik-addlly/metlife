"""Keep original CSV snapshots independent of normalized fixture values.

Read the approved source bytes and bind each matching generated row to its
original input before running fixture validation and independent review.
"""

import asyncio
import csv
import json
from collections.abc import Iterator
from io import StringIO

from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceContextBuilder,
)
from core.v1.services.context.source_extractors import SourceExtractionError
from core.v1.services.data_design.schemas import EntityRelationshipDesign
from core.v1.services.delivery_stages.schemas import SyntheticDataset
from core.v1.storage.artifact_storage import ArtifactStorage
from utils.v1.errors import ConflictError


def _csv_rows(raw: bytes) -> Iterator[list[str]]:
    """Read raw cells without stripping whitespace or collapsing quoted newlines."""
    try:
        yield from csv.reader(
            StringIO(raw.decode("utf-8-sig"), newline=""), strict=True
        )
    except (UnicodeDecodeError, csv.Error) as error:
        raise ConflictError(
            "The approved CSV cannot be read without losing values."
        ) from error


async def approved_csv_snapshots(
    context: SourceContext | None,
    model: EntityRelationshipDesign,
    storage: ArtifactStorage,
) -> dict[str, tuple[str, dict[str, str]]]:
    """Index only unambiguous matches to an approved single-column primary key."""
    if context is None:
        return {}
    keys = {}
    for entity in model.entities:
        names = {field.name for field in entity.fields}
        primary = [field.name for field in entity.fields if field.primary_key]
        if "original_row" in names and len(primary) == 1:
            keys[entity.entity_id] = primary[0]
    if not keys:
        return {}

    samples = {
        source.artifact_id
        for source in context.sources
        if source.category == "data_sample"
        and source.display_name.lower().endswith(".csv")
    }
    targets = [
        identity
        for identity in context.object_identities
        if identity.artifact_id in samples
    ]
    if not targets:
        return {}

    async def read_csv(identity: object) -> bytes:
        """Read and checksum-verify one approved CSV source object."""
        # Prompt extraction can normalize whitespace or replace the CSV with a digest.
        try:
            return await SourceContextBuilder.verified_bytes(identity, storage)
        except SourceExtractionError as error:
            raise ConflictError(
                "The approved CSV no longer matches its stored source."
            ) from error

    payloads = await asyncio.gather(*(read_csv(identity) for identity in targets))
    snapshots: dict[str, tuple[str, dict[str, str]]] = {}
    for _identity, raw in zip(targets, payloads, strict=True):
        rows = _csv_rows(raw)
        header = next(rows, [])
        matches = [(entity, key) for entity, key in keys.items() if key in header]
        if len(matches) != 1:
            continue
        if len(set(header)) != len(header) or "" in header:
            raise ConflictError("The source CSV needs distinct, nonempty column names.")
        entity, key = matches[0]
        values = snapshots.setdefault(entity, (key, {}))[1]
        for row in rows:
            if not row:
                continue
            if len(row) != len(header):
                raise ConflictError("The source CSV row does not match its header.")
            data = dict(zip(header, row, strict=True))
            if not data[key]:
                continue
            snapshot = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
            if values.setdefault(data[key], snapshot) != snapshot:
                raise ConflictError("Different source rows share the same fixture key.")
    return snapshots


def restore_csv_snapshots(
    dataset: SyntheticDataset, snapshots: dict[str, tuple[str, dict[str, str]]]
) -> None:
    """Restore each matched snapshot before local checks and independent review."""
    if dataset.origin != "generated":
        return
    for table in dataset.tables:
        if table.entity_id not in snapshots:
            continue
        key, values = snapshots[table.entity_id]
        if key not in table.columns or "original_row" not in table.columns:
            continue
        identity = table.columns.index(key)
        original = table.columns.index("original_row")
        for row in table.rows:
            if len(row) == len(table.columns) and isinstance(row[identity], str):
                snapshot = values.get(row[identity])
                if snapshot is not None:
                    row[original] = snapshot
