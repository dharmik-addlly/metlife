"""Bind inspection tools to the already approved inputs of one coding turn.

The registry only sees the exact project and evidence supplied by the caller.
It has no host filesystem, database, process or credential lookup capability.
"""

import asyncio
from collections.abc import Sequence

from pydantic import BaseModel, Field

from core.v1.services.agents.runtime.tools import (
    Action,
    Contract,
    Policy,
    Tool,
    ToolSession,
)
from core.v1.services.build.coding_contracts import (
    EvidenceRead,
    SourceRead,
    SourceSearch,
)
from core.v1.services.build.coding_tools import (
    SourceIndex,
    read_evidence,
    read_source,
    search_source,
)
from core.v1.services.build.schemas import BuildProject


class EvidencePage(Contract):
    """A bounded page with a cursor into the original approved evidence."""

    artifact_id: str
    section: str | None
    offset: int
    text: str = Field(max_length=6000)
    next_offset: int | None


class Match(Contract):
    """A numbered candidate line matching the requested literal."""

    path: str
    line: int = Field(ge=1)
    text: str = Field(max_length=800)


class SearchResult(Contract):
    """Keep the match limit and completeness flag explicit."""

    matches: list[Match] = Field(max_length=40)
    truncated: bool


class SourcePage(Contract):
    """A numbered, source-bound page with an optional continuation."""

    path: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    start_line: int = Field(ge=1)
    total_lines: int = Field(ge=0)
    text: str = Field(max_length=18000)
    truncated: bool
    partial_line: bool | None = None
    next_start_line: int | None = None


async def inspect_batch(
    scope: BuildProject | SourceIndex | dict, requests: Sequence[BaseModel]
) -> list[dict]:
    """Preflight all source or evidence operations against one approved snapshot."""
    if not requests:
        return []
    if isinstance(scope, (BuildProject, SourceIndex)):
        index = scope if isinstance(scope, SourceIndex) else SourceIndex(scope)
        small = (
            len(index.files) <= 32
            and sum(len(f.content) for f in index.files.values()) <= 16_384
        )

        async def inspect(item: SourceSearch | SourceRead) -> dict:
            """Keep large file hashing and indexing off the event loop."""
            operation = read_source if isinstance(item, SourceRead) else search_source
            if small:
                return operation(index, item)
            return await asyncio.to_thread(operation, index, item)

        tools = [
            Tool(
                Policy(
                    name="search",
                    description="Find literal text in candidate files",
                    permission="source.read",
                    risk="read",
                ),
                SourceSearch,
                SearchResult,
                inspect,
                lambda item: frozenset(item.paths),
            ),
            Tool(
                Policy(
                    name="read",
                    description="Inspect numbered candidate lines",
                    permission="source.read",
                    risk="read",
                ),
                SourceRead,
                SourcePage,
                inspect,
                lambda item: frozenset({item.path}),
            ),
        ]
    else:

        async def evidence(item: EvidenceRead) -> dict:
            """Slice resident text directly and offload JSON materialization."""
            if isinstance(scope.get(item.artifact_id), str):
                return read_evidence(scope, item)
            return await asyncio.to_thread(read_evidence, scope, item)

        tools = [
            Tool(
                Policy(
                    name="evidence",
                    description="Read approved evidence by ID",
                    permission="evidence.read",
                    risk="read",
                ),
                EvidenceRead,
                EvidencePage,
                evidence,
                lambda item: frozenset({item.artifact_id}),
            )
        ]
    names = {tool.inputs: tool.policy.name for tool in tools}
    if any(type(item) not in names for item in requests):
        raise PermissionError("Inspection is outside this snapshot")
    session = ToolSession(tools, frozenset(t.policy.permission for t in tools))
    results = await session.run(
        [
            Action(name=names[type(item)], arguments=item.model_dump(mode="json"))
            for item in requests
        ]
    )
    return [item.output for item in results]
