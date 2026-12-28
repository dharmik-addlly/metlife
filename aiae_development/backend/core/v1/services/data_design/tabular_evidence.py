"""Prepare reusable workbook profiles while leaving narrative sheets intact.

The model identifies record tables from a preview. Python reads every row to measure
columns; it never chooses business meaning, joins, consent rules or feasibility.
Ambiguous sheets remain full source evidence. Profiles are scoped to immutable uploads.
"""

import asyncio
import hashlib
import json
import re
from collections import Counter
from dataclasses import replace
from datetime import date, datetime, time
from functools import partial
from io import BytesIO
from pathlib import PurePath

from openpyxl import load_workbook
from pydantic import Field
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
from core.v1.services.context.source_context_builder import SourceContext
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


def _preview(data: bytes) -> list[dict]:
    """Return bounded visible worksheet rows for model layout classification."""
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
            previews.append({"sheet": sheet.title, "preview_rows": rows})
        return previews
    finally:
        workbook.close()


def _type(value: object) -> str:
    """Describe the observed storage type without assigning business meaning."""
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, datetime):
        return "datetime"
    if isinstance(value, date):
        return "date"
    if isinstance(value, time):
        return "time"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str) and value.startswith("="):
        return "formula (not evaluated)"
    return "text"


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
            for number, row in enumerate(sheet.values, 1):
                if number < header_row:
                    if any(value is not None for value in row):
                        return None  # A preamble may contain rules; do not discard it.
                    continue
                if number == header_row:
                    headers = list(row)
                    while headers and headers[-1] is None:
                        headers.pop()
                    if not headers or any(
                        not isinstance(h, str) or not h.strip() for h in headers
                    ):
                        return None
                    if len(set(headers)) != len(headers):
                        return None
                    types = [Counter() for _ in headers]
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
                        }
                        for index, name in enumerate(headers)
                    ],
                }
            )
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
    finally:
        workbook.close()


def _has_test_cases(filename: str, profile: dict) -> bool:
    """Recognize test documentation even when every sheet is rectangular."""
    for sheet in profile["worksheets"]:
        columns = {
            " ".join(column["name"].casefold().replace("_", " ").split())
            for column in sheet["columns"]
        }
        if not {"expected result", "actual result"} <= columns:
            continue
        if columns & {"test case", "test case id", "test scenario", "test steps"}:
            return True
        title = f"{filename} {sheet['worksheet']}".casefold().replace("_", " ")
        if "scenario" in columns and re.search(r"\b(?:uat|tests?|testing)\b", title):
            return True
    return False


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
            + ":profile-v2"
        ).encode()
    ).hexdigest()
    session_lock = asyncio.Lock()

    async def prepare(source: AISource) -> AISource:
        """Read workbook metadata for the sources included in this run."""
        if PurePath(source.display_name).suffix.lower() != ".xlsx":
            return source
        identity = identities[source.artifact_id]
        # Both the upload category and the filename inform layout classification.
        layout_key = hashlib.sha256(
            json.dumps((version, source.category, source.display_name)).encode()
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
            result = await provider.generate(
                AIRequest(
                    system_instruction=_LAYOUT_PROMPT,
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
                        replace(source, content=json.dumps(preview, default=str)),
                    ),
                    response_schema=WorkbookLayout,
                    model=gemini_config.GEMINI_MODEL,
                    prompt_version="workbook-layout-v2",
                    thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
                )
            )
            layout = WorkbookLayout.model_validate(result.output)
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
        # Apply this after cache lookup too. A layout identifies header rows,
        # while test plans need their original cases, settings and outcomes.
        if (
            profile is not None
            and source.category != "data_sample"
            and _has_test_cases(source.display_name, profile)
        ):
            profile = None
        return (
            replace(
                source,
                category="tabular_profile",
                content=json.dumps(profile, ensure_ascii=False),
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
