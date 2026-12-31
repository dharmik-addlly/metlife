"""Prepare reusable workbook profiles while leaving narrative sheets intact.

The model identifies record tables from a preview. Python reads every row to measure
columns; it never chooses business meaning, joins, consent rules or feasibility.
Ambiguous sheets remain full source evidence. Profiles are scoped to immutable uploads.
"""

import asyncio
import csv
import hashlib
import json
import re
from collections import Counter
from dataclasses import replace
from functools import partial
from io import BytesIO, StringIO
from pathlib import PurePath

from openpyxl import load_workbook
from pydantic import Field, StrictBool
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AISource,
)
from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.context.sample_profiles import (
    SampleScan,
    TableObservation,
)
from core.v1.services.context.sample_profiles import (
    cell_type as _type,
)
from core.v1.services.context.sample_profiles import (
    table_headers as _headers,
)
from core.v1.services.context.source_context_builder import SourceContext
from core.v1.services.context.source_extractors import label_untrusted_text
from core.v1.services.data_design.schemas import (
    DataSourceCatalog,
    MappingFeasibilityDesign,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from model.database.v1 import ArtifactObject
from utils.v1.errors import ProviderUnavailableError

_LAYOUT_PROMPT = render_prompt("data_design/tabular_evidence_messages", "layout_prompt")


class SheetLayout(StructuredOutput):
    """Locate a record table without assigning business meaning."""

    sheet: str
    header_row: int | None = Field(default=None, ge=1)


class WorkbookLayout(StructuredOutput):
    """Classify the visible worksheets in one upload."""

    sheets: list[SheetLayout]


class DocumentLayout(WorkbookLayout):
    """Require an explicit decision before dropping narrative cell values."""

    profile_sufficient: StrictBool


def _csv_rows(source: AISource) -> list[list[str]] | None:
    """Accept only a complete, single-header rectangular sample."""
    if (
        source.category != "data_sample"
        or not source.display_name.lower().endswith(".csv")
        or not isinstance(source.content, str)
    ):
        return None
    _, marker, body = source.content.partition("BEGIN SOURCE DATA\n")
    body = body.removesuffix("\nEND SOURCE DATA")
    if not marker or label_untrusted_text(body) != source.content:
        return None
    lines = body.split("\n")
    try:
        rows = list(csv.reader(lines, strict=True))
    except csv.Error:
        return None
    if len(rows) < 3 or len(rows) != len(lines) or not _headers(rows[0]):
        return None
    if any(len(row) != len(rows[0]) for row in rows):
        return None
    return rows


def catalog_sample(source: AISource, approved: tuple[str, ...]) -> AISource:
    """Use observations only for a known sample with every column in approved rules."""
    rows = _csv_rows(source)
    return _sample_profile(source, approved, rows) if rows else source


def _sample_profile(
    source: AISource, approved: tuple[str, ...], rows: list[list[str]]
) -> AISource:
    """Summarize an observed table while preserving unrecognized input verbatim."""
    if any(
        not re.search(rf"(?<!\w){re.escape(column)}(?!\w)", text)
        for text in approved
        for column in rows[0]
    ):
        return source
    scan = SampleScan()
    for number, row in enumerate(rows, 1):
        scan.add(None, number, row)
    tables = scan.observations()
    if len(tables) != 1 or tables[0].preserve_document:
        return source
    table = tables[0]
    if table.candidate_header_row != 1 or len(table.data_rows) != len(rows) - 1:
        return source
    profile = {
        "sample_only": True,
        "data_rows": len(table.data_rows),
        "columns": [
            c.model_dump(exclude={"candidate_identifier"}) for c in table.columns
        ],
        "example_row_2": rows[1],
    }
    content = label_untrusted_text(
        json.dumps(profile, ensure_ascii=False, separators=(",", ":"))
    )
    if len(content.encode()) >= len(source.content.encode()):
        return source
    return replace(source, content=content, cacheable=False)


def mapped_samples(
    sources: tuple[AISource, ...], originals: tuple[AISource, ...]
) -> tuple[AISource, ...]:
    """Use a sample profile only when the approved mapping accounts for every column."""
    if not any(s.category == "data_sample" for s in sources):
        return sources
    inputs = {
        kind: [s.content for s in originals if s.category == kind]
        for kind in (
            "context_package",
            "requirement_baseline",
            "data_source_catalog",
            "data_mapping_feasibility",
        )
    }
    if any(
        len(items) != 1 or not isinstance(items[0], str) for items in inputs.values()
    ):
        return sources
    context = inputs["context_package"][0]
    baseline = inputs["requirement_baseline"][0]
    if "**Open item:**" in context or "decision_required" in baseline:
        return sources
    try:
        catalog = DataSourceCatalog.model_validate_json(
            inputs["data_source_catalog"][0]
        )
        mapping = MappingFeasibilityDesign.model_validate_json(
            inputs["data_mapping_feasibility"][0]
        )
    except ValueError:
        return sources
    if mapping.unresolved_questions or mapping.unmapped_fields:
        return sources

    def project(source: AISource) -> AISource:
        """Check this sample against its own catalog entry and field bindings."""
        if source.category != "data_sample":
            return source
        matches = [
            item
            for item in catalog.sources
            if str(source.artifact_id) in item.source_references
            and item.object_name == source.display_name
        ]
        if len(matches) != 1 or matches[0].gaps:
            return source
        item = matches[0]
        bindings = [m for m in mapping.mappings if m.source_id == item.source_id]
        if any(m.status != "confirmed" for m in bindings):
            return source
        rows = _csv_rows(source)
        if (
            not rows
            or rows[0] != [field.name for field in item.fields]
            or any(field.availability != "verified" for field in item.fields)
            or set(rows[0]) != {m.source_field for m in bindings}
        ):
            return source
        return _sample_profile(source, (context, baseline), rows)

    return tuple(project(source) for source in sources)


def compact_csv_sample(source: AISource) -> AISource:
    """Factor constant sample columns out of the draft without losing any cells."""
    rows = _csv_rows(source)
    if not rows:
        return source
    header = rows.pop(0)
    constants = {
        name: rows[0][i]
        for i, name in enumerate(header)
        if all(row[i] == rows[0][i] for row in rows)
    }
    if not constants or len(constants) == len(header):
        return source
    profile = json.dumps(
        {"columns": header, "constant_values": constants, "data_rows": len(rows)},
        ensure_ascii=False,
        separators=(",", ":"),
    )
    variable = [i for i, name in enumerate(header) if name not in constants]
    output = StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(header[i] for i in variable)
    writer.writerows([row[i] for i in variable] for row in rows)
    content = label_untrusted_text(
        profile + "\n" + output.getvalue().removesuffix("\n")
    )
    if len(content.encode()) >= len(source.content.encode()):
        return source
    return replace(source, content=content)


def _preview(data: bytes) -> list[dict] | None:
    """Keep the full upload if a visible sheet already rules out a valid profile."""
    workbook = load_workbook(BytesIO(data), read_only=True, data_only=False)
    try:
        previews = []
        for sheet in workbook.worksheets:
            if sheet.sheet_state != "visible":
                continue
            rows = []
            for number, row in enumerate(sheet.values, 1):
                if any(value is not None for value in row):
                    rows.append({"row": number, "cells": list(row)})
                if len(rows) == 8:
                    break
            # _profile disallows every nonempty preamble. No later row can
            # rescue an invalid first row or a value beyond its final column.
            headers = _headers(rows[0]["cells"]) if rows else None
            if headers is None or any(
                value is not None
                for row in rows[1:]
                for value in row["cells"][len(headers) :]
            ):
                return None
            previews.append({"sheet": sheet.title, "preview_rows": rows})
        return previews
    finally:
        workbook.close()


def _profile(data: bytes, layout: WorkbookLayout) -> dict | None:
    """Scan all records; reject uncertain shapes instead of dropping cells."""
    workbook = load_workbook(BytesIO(data), read_only=True, data_only=False)
    try:
        sheets = [
            sheet for sheet in workbook.worksheets if sheet.sheet_state == "visible"
        ]
        by_name = {item.sheet: item.header_row for item in layout.sheets}
        if len(by_name) != len(layout.sheets) or set(by_name) != {
            s.title for s in sheets
        }:
            return None
        profiles = []
        for sheet in sheets:
            header_row = by_name[sheet.title]
            if header_row is None:
                return (
                    None  # Preserve the complete workbook when any sheet is narrative.
                )
            headers = None
            count = 0
            missing = Counter()
            types = []
            formats = []
            for number, cells in enumerate(sheet.iter_rows(), 1):
                row = [c.value for c in cells]
                if number < header_row:
                    if any(value is not None for value in row):
                        return None  # A preamble may contain rules; do not discard it.
                    continue
                if number == header_row:
                    headers = _headers(row)
                    if headers is None:
                        return None
                    types = [Counter() for _ in headers]
                    formats = [set() for _ in headers]
                    continue
                if not any(value is not None for value in row):
                    continue
                if headers is None or any(
                    value is not None for value in row[len(headers) :]
                ):
                    return None
                count += 1
                for index in range(len(headers)):
                    value = row[index] if index < len(row) else None
                    if value is None or value == "":
                        missing[index] += 1
                    else:
                        types[index][_type(value)] += 1
                        if (code := cells[index].number_format) and code != "General":
                            formats[index].add(code)
            if headers is None:
                return None
            profiles.append(
                {
                    "worksheet": sheet.title,
                    "header_row": header_row,
                    "data_rows": count,
                    "columns": [
                        {
                            "name": name,
                            "column": index + 1,
                            "nonempty": count - missing[index],
                            "empty": missing[index],
                            "observed_types": dict(types[index]),
                            **(
                                {"number_formats": sorted(formats[index])}
                                if formats[index]
                                else {}
                            ),
                        }
                        for index, name in enumerate(headers)
                    ],
                }
            )
        return _workbook_evidence(profiles)
    finally:
        workbook.close()


def _workbook_evidence(profiles: list[dict]) -> dict:
    """Keep private observations out of the provider-facing profile."""
    return {
        "worksheets": profiles,
        "evidence_status": (
            "Exact headers and counts from all visible records "
            "in an uploaded sample. "
            "Types describe observed cell storage only. "
            "No cell values are included. "
            "Business definitions, production access, identity joins, uniqueness, "
            "consent meaning and permitted use are not established by this profile."
        ),
    }


def _from_observations(
    tables: list[TableObservation], layout: WorkbookLayout
) -> dict | None:
    """Reuse exact counts only when the classifier confirms every sheet header."""
    expected = [(s.sheet, s.header_row) for s in layout.sheets]
    if expected != [(s.sheet, s.candidate_header_row) for s in tables]:
        return None
    profiles = []
    for table in tables:
        if table.preserve_document or not table.columns:
            return None
        profiles.append(
            {
                "worksheet": table.sheet,
                "header_row": table.candidate_header_row,
                "data_rows": len(table.data_rows),
                "columns": [
                    {
                        "name": c.name,
                        "column": index,
                        "nonempty": len(table.data_rows) - c.empty,
                        "empty": c.empty,
                        "observed_types": c.observed_types,
                        **(
                            {"number_formats": c.number_formats}
                            if c.number_formats
                            else {}
                        ),
                    }
                    for index, c in enumerate(table.columns, 1)
                ],
            }
        )
    return _workbook_evidence(profiles)


async def prepare_workbooks(
    context: SourceContext,
    session: AsyncSession,
    storage: ArtifactStorage,
    provider: AIProvider,
) -> SourceContext:
    """Reuse a verified profile or classify and profile one immutable workbook."""
    identities = {item.artifact_id: item for item in context.object_identities}
    version = hashlib.sha256(
        (
            _LAYOUT_PROMPT
            + gemini_config.GEMINI_MODEL
            + gemini_config.GEMINI_THINKING_LEVEL
            + ":profile-v3"
        ).encode()
    ).hexdigest()
    session_lock = asyncio.Lock()

    async def prepare(source: AISource) -> AISource:
        """Read workbook metadata for the sources included in this run."""
        if PurePath(source.display_name).suffix.lower() != ".xlsx":
            return source
        identity = identities[source.artifact_id]
        sample = source.category == "data_sample"
        tables = (
            context.sample_profiles.get(str(source.artifact_id)) if sample else None
        )
        if tables and any(t.preserve_document for t in tables):
            # The original scan found a preamble, malformed header or overflow.
            # Preserve the entire workbook, including all narrative rows.
            return source
        instruction = _LAYOUT_PROMPT
        if not sample:
            instruction += "\n\n" + render_prompt(
                "data_design/tabular_evidence_messages", "document_purpose"
            )
        # Both the upload category and the filename inform layout classification.
        layout_key = hashlib.sha256(
            json.dumps(
                (
                    version if sample else instruction + version,
                    source.category,
                    source.display_name,
                )
            ).encode()
        ).hexdigest()
        key = (
            f"evidence/{source.artifact_id}/"
            f"{identity.checksum_sha256}-{layout_key}.table.json"
        )
        cached = await read_json(storage, key, 25_000_000)
        if (
            cached
            and "profile" in cached
            and cached.get("checksum") == identity.checksum_sha256
            and cached.get("profile_sha256")
            == hashlib.sha256(
                json.dumps(cached["profile"], sort_keys=True).encode()
            ).hexdigest()
        ):
            profile = cached.get("profile")
        else:
            # Only immutable reads, parsing and model calls may overlap.
            async with session_lock:
                obj = await session.get(ArtifactObject, identity.object_id)
                if obj is None:
                    raise ProviderUnavailableError("source_evidence_incomplete")
                object_key = obj.object_key
                await session.commit()
            data = b"".join([part async for part in storage.stream(object_key)])
            if hashlib.sha256(data).hexdigest() != identity.checksum_sha256:
                raise ProviderUnavailableError("source_evidence_incomplete")
            preview = await asyncio.to_thread(_preview, data)
            profile = None
            if preview is not None:
                result = await provider.generate(
                    AIRequest(
                        system_instruction=instruction,
                        messages=(
                            AIMessage(
                                role="user",
                                text=render_prompt(
                                    "data_design/tabular_evidence_messages",
                                    "identify_record_table_headers",
                                ),
                            ),
                        ),
                        sources=(
                            replace(
                                source,
                                content=json.dumps(
                                    preview, default=str, separators=(",", ":")
                                ),
                            ),
                        ),
                        response_schema=WorkbookLayout if sample else DocumentLayout,
                        model=gemini_config.GEMINI_MODEL,
                        prompt_version="workbook-layout-v3"
                        if sample
                        else "workbook-purpose-v2",
                        thinking_level="low",
                    )
                )
                layout = WorkbookLayout.model_validate(result.output)
                # A real header alone cannot establish whether a document's
                # individual cell values can safely be omitted.
                if tables:
                    profile = _from_observations(tables, layout)
                elif sample or (
                    isinstance(layout, DocumentLayout) and layout.profile_sufficient
                ):
                    profile = await asyncio.to_thread(_profile, data, layout)
            await save_json(
                storage,
                key,
                {
                    "checksum": identity.checksum_sha256,
                    "profile": profile,
                    "profile_sha256": hashlib.sha256(
                        json.dumps(profile, sort_keys=True).encode()
                    ).hexdigest(),
                },
            )
        return (
            replace(
                source,
                category="tabular_profile",
                content=json.dumps(
                    profile, ensure_ascii=False, separators=(",", ":")
                ),
            )
            if profile is not None
            else source
        )

    # Each open workbook also retains its decompressed preview in memory.
    prepared = await run_independent(
        (partial(prepare, source) for source in context.sources),
        limit=min(3, gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY),
    )
    return replace(context, sources=tuple(prepared))
