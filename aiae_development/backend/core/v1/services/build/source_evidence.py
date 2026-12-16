"""Serve exact, read-only Build evidence from the assessed source snapshot.

Index the candidate and seed relevant excerpts. Resolve additional evidence requests
before the existing diagnosis and review validators accept a final decision.
"""

import json
import re
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import replace
from functools import lru_cache

from pydantic import BaseModel, Field, create_model

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.build.coding_contracts import SourceRead, SourceSearch
from core.v1.services.build.coding_tools import read_source, search_source
from core.v1.services.build.runtime_seeds import host_preserved_file, prompt_project
from core.v1.services.build.schemas import BuildModel, BuildProject, ProjectFile
from core.v1.services.build.structured_generation import generate_checked


class SourceRequests(BuildModel):
    """Request missing evidence before submitting a diagnosis or review."""

    reads: list[SourceRead] = Field(default_factory=list, max_length=8)
    searches: list[SourceSearch] = Field(default_factory=list, max_length=5)


@lru_cache(maxsize=32)
def _evidence_schema(assessment: type[BaseModel]) -> type[BaseModel]:
    """Reuse the optional source request contract for stable assessment schemas."""
    return create_model(
        assessment.__name__,
        __base__=assessment,
        source_requests=(
            SourceRequests | None,
            Field(default=None, exclude_if=lambda value: value is None),
        ),
    )


class SourceEvidence:
    """Index one candidate, with frozen test source available only to diagnosis."""

    def __init__(
        self, project: BuildProject, *, verification: Iterable[ProjectFile] = ()
    ) -> None:
        """Index application files and any explicitly permitted frozen test files."""
        self.project = project
        self.snapshot = project.model_copy(
            update={
                "files": [
                    *project.files,
                    *(
                        file.model_copy(update={"path": "verification/" + file.path})
                        for file in verification
                    ),
                ]
            }
        )
        self.line_counts = {
            file.path: len(file.content.splitlines()) for file in self.snapshot.files
        }
        self.preserved = {
            file.path for file in self.snapshot.files if host_preserved_file(file)
        }

    def initial_context(
        self,
        paths: Iterable[str],
        *,
        diagnostics: str = "",
        failing_tests: Iterable[str] = (),
    ) -> str:
        """Seed cited locations, failed assertions and then task-owned files."""
        locations: dict[str, int] = {}
        tests = tuple(failing_tests)
        for file in self.snapshot.files:
            if file.path in self.preserved:
                continue
            if file.path.startswith("verification/") and tests:
                for number, line in enumerate(file.content.splitlines(), 1):
                    if any(name in line for name in tests):
                        locations[file.path] = number
                        break
            if diagnostics:
                match = re.search(
                    r"(?<![\w.-])" + re.escape(file.path) + r"(?=$|[^\w./-])"
                    r"(?:[(:](\d+)|[\"\'], line (\d+))?",
                    diagnostics,
                )
                if match:
                    location = match[1] or match[2]
                    if location and len(location) <= 9:
                        locations[file.path] = int(location)
                    else:
                        locations.setdefault(file.path, 1)
        scoped_paths = tuple(paths) or tuple(
            path for task in self.project.tasks for path in task.paths
        )
        selected = dict.fromkeys((*locations, *scoped_paths))
        excerpts = []
        remaining = 12_000
        for path in selected:
            if not self.line_counts.get(path) or path in self.preserved:
                continue
            if remaining <= 0:
                break
            anchor = min(locations.get(path, 1), self.line_counts[path])
            read = SourceRead(path=path, start_line=max(1, anchor - 10), line_count=48)
            excerpt = self._read(read, min(remaining, 2400))
            excerpts.append(excerpt)
            remaining -= len(excerpt["text"])
        context = self.project.model_dump(exclude={"files"})
        context.update(file_lines=self.line_counts, excerpts=excerpts)
        return json.dumps(context, ensure_ascii=False, separators=(",", ":"))

    def _read(self, request: SourceRead, size: int) -> dict:
        """Return numbered source and mark a cropped observation as truncated."""
        result = read_source(self.snapshot, request)
        result.pop("sha256")
        if len(result["text"]) > size:
            result["text"] = result["text"][:size]
            result["truncated"] = True
        return result

    async def generate(
        self,
        provider: AIProvider,
        request: AIRequest,
        check: Callable[[BaseModel], Awaitable[None] | None],
        *,
        retry_request: Callable[[Exception], AIRequest | None] | None = None,
    ) -> BaseModel:
        """Resolve source requests before running the existing decision validators."""
        schema = _evidence_schema(request.response_schema)
        instructions = render_prompt("build/source_evidence_messages", "instructions")
        seen: set[str] = set()
        searchable = self.snapshot.model_copy(
            update={
                "files": [
                    file
                    for file in self.snapshot.files
                    if file.path not in self.preserved
                ]
            }
        )
        source_size = sum(
            len(file.content) + 6 * self.line_counts[file.path]
            for file in searchable.files
        )
        fixed_context_size = (
            len(request.system_instruction)
            + sum(len(message.text) for message in request.messages)
            + sum(
                len(source.content)
                for source in request.sources
                if isinstance(source.content, str)
            )
        )
        request_size = fixed_context_size
        replayed = 0
        expanded = False

        def with_tools(value: AIRequest) -> AIRequest:
            """Attach the same optional read contract to initial and scoped prompts."""
            return replace(
                value,
                response_schema=schema,
                system_instruction=value.system_instruction + "\n\n" + instructions,
            )

        def retry(error: Exception) -> AIRequest | None:
            """Retain targeted citation repair and access to the same source."""
            scoped = retry_request(error) if retry_request else None
            return with_tools(scoped) if scoped else None

        def observe(output: BaseModel) -> AIMessage | None:
            """Resolve new source queries before accepting a final result."""
            nonlocal expanded, replayed, request_size
            requests = output.source_requests
            if requests is None or not (requests.reads or requests.searches):
                output.source_requests = None
                return None
            if expanded:
                raise ValueError(
                    "Submit the final assessment using the supplied source."
                )
            observations = []
            for read in requests.reads:
                total = self.line_counts.get(read.path, 0)
                if not 1 <= read.start_line <= total:
                    continue
                count = min(read.line_count, total - read.start_line + 1)
                read = read.model_copy(update={"line_count": count})
                key = read.model_dump_json()
                if key not in seen:
                    seen.add(key)
                    observations.append(self._read(read, 3200))
            for search in requests.searches:
                if not set(search.paths) <= self.line_counts.keys():
                    continue
                search = search.model_copy(update={"paths": sorted(set(search.paths))})
                key = search.model_dump_json()
                if key not in seen:
                    seen.add(key)
                    result = search_source(
                        self.snapshot if search.paths else searchable, search
                    )
                    if len(result["matches"]) > 8:
                        result.update(matches=result["matches"][:8], truncated=True)
                    observations.append({"search": search.model_dump(), **result})
            observation = render_prompt(
                "build/source_evidence_messages",
                "observations",
                observations=json.dumps(observations, ensure_ascii=False),
            )
            request_size += len(observation)
            if observations and replayed + request_size <= source_size:
                replayed += request_size
                return AIMessage(role="user", text=observation)
            # Include the evidence resent with each request in the comparison.
            # Large fixed context makes several short reads more expensive than
            # one wider source read, even on the first continuation.
            expanded = True
            return AIMessage(
                role="user",
                text=(observation + "\n\n" if observations else "")
                + render_prompt(
                    "build/source_evidence_messages",
                    "complete_source",
                    source=prompt_project(self.snapshot, number_lines=True),
                ),
            )

        output = await generate_checked(
            provider,
            with_tools(request),
            check,
            source_observation=observe,
            retry_request=retry if retry_request else None,
        )
        return request.response_schema.model_validate(output.model_dump())
