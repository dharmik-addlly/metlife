"""Serve exact, read-only Build evidence from the assessed source snapshot.

Index the candidate and seed relevant excerpts. Resolve additional evidence requests
before the existing diagnosis and review validators accept a final decision.
"""

import ast
import hashlib
import json
import re
from collections.abc import Awaitable, Callable, Collection, Iterable
from contextlib import suppress
from dataclasses import replace
from functools import lru_cache
from pathlib import Path, PurePosixPath

from pydantic import BaseModel, Field, ValidationError, create_model

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.coding_contracts import (
    EvidenceRead,
    SourceRead,
    SourceSearch,
)
from core.v1.services.build.coding_tools import (
    _crop_source,
    read_evidence,
    read_source,
    search_source,
)
from core.v1.services.build.prompt_context import stable_build_prefix
from core.v1.services.build.runtime_seeds import (
    host_preserved_file,
    numbered_files,
    prompt_project,
)
from core.v1.services.build.schemas import (
    BuildBundle,
    BuildDiagnosis,
    BuildModel,
    BuildProject,
    ProjectFile,
)
from core.v1.services.build.structured_generation import generate_checked
from core.v1.services.build.validation import files_hash

# Bound the entire numbered snapshot, including paths and task metadata.
INLINE_SOURCE_BUDGET = 96_000
MAX_SOURCE_READS = 12


def _shared_fixture_rows(data: dict, cases: set[str]) -> dict | None:
    """Keep exact case inputs visible and expose other shared rows by offset."""
    coverage = data["scenario_coverage"]
    modes = {c.get("seed_mode") for c in coverage}
    if (
        {c["test_id"] for c in coverage} != cases
        or "shared" not in modes
        or not modes <= {"shared", "isolated"}
        or any(not c.get("rows") for c in coverage)
    ):
        return None
    tables = {t["entity_id"]: t for t in data["tables"]}
    rows = {}
    for case in coverage:
        # Shared counts depend on every row of the counted table. Never
        # infer their values from just the explicitly referenced records.
        if case["seed_mode"] == "shared":
            for check in case.get("count_checks", []):
                entity = check["entity_id"]
                table = tables[entity]
                rows[entity] = {
                    "columns": table["columns"],
                    "rows": dict(enumerate(table["rows"], 1)),
                }
        for ref in case["rows"]:
            entity, number = ref["entity_id"], ref["row"]
            table = tables[entity]
            if type(number) is not int or not 1 <= number <= len(table["rows"]):
                return None
            row = table["rows"][number - 1]
            if not isinstance(row, list) or len(row) != len(table["columns"]):
                return None
            rows.setdefault(entity, {"columns": table["columns"], "rows": {}})["rows"][
                number
            ] = row
    return {
        "scenario_coverage": coverage,
        "referenced_rows": rows,
        "table_sizes": {k: len(v["rows"]) for k, v in tables.items()},
        "row_scope": "One-based rows across selected cases, including complete "
        "shared count tables. Isolated cases load only their own references. "
        "Read full shared tables by offset before inferring absence, totals, "
        "uniqueness, filter matches or related records.",
    }


def _fixture_index(content: str, cases: set[str] | None = None) -> dict | None:
    """Point directly into the selected fixture text without reordering rows."""
    try:
        data = json.loads(content)
        offsets = {}
        for group, field in (("tables", "entity_id"), ("scenario_coverage", "test_id")):
            start = 0
            for item in data[group]:
                key = item[field]
                if not isinstance(key, str) or not key or key in offsets:
                    return None
                encoded = json.dumps(item, ensure_ascii=False, separators=(",", ":"))
                offset = content.index(encoded, start)
                offsets[key] = offset
                start = offset + len(encoded)
        examples = _shared_fixture_rows(data, cases) if cases else {}
    except TypeError, KeyError, ValueError:
        return None
    if not offsets or examples is None:
        return None
    return {"offsets": offsets, "limitations": data.get("limitations", []), **examples}


def page_design_sources(
    request: AIRequest,
    *,
    include_prototype: bool = False,
    failing_cases: set[str] | None = None,
) -> tuple[AIRequest, dict[str, str]]:
    """Keep approved obligations inline and expose supplementary designs by ID."""
    categories = {
        "context_package",
        "architecture_design",
        "entity_relationship_design",
        "repository_baseline",
    }
    if include_prototype:
        categories.add("html_prototype")
    scoped = any(s.category == "build_task_scope" for s in request.sources)
    if failing_cases or (scoped and not include_prototype):
        categories.add("synthetic_dataset")
    artifacts = {}
    sources = []
    for source in request.sources:
        content = source.content
        if (
            source.category in categories
            and isinstance(content, str)
            and len(content) > 6000
        ):
            key = str(source.artifact_id)
            index = {
                "artifact_id": key,
                "category": source.category,
                "characters": len(content),
                "sha256": hashlib.sha256(content.encode()).hexdigest(),
                "read_with": "source_requests.evidence_reads",
            }
            if source.category == "synthetic_dataset":
                if not (fixtures := _fixture_index(content, failing_cases)):
                    # Legacy narrative fixtures cannot be indexed reliably.
                    sources.append(source)
                    continue
                index.update(fixtures)
            packed = json.dumps(index, ensure_ascii=False, separators=(",", ":"))
            if len(packed) < len(content):
                artifacts[key] = content
                source = replace(source, content=packed)
        sources.append(source)
    return replace(request, sources=tuple(sources)), artifacts


class SourceRequests(BuildModel):
    """Request missing evidence before submitting a diagnosis or review."""

    reads: list[SourceRead] = Field(default_factory=list, max_length=MAX_SOURCE_READS)
    searches: list[SourceSearch] = Field(default_factory=list, max_length=5)
    evidence_reads: list[EvidenceRead] = Field(default_factory=list, max_length=4)


def _directory_search(
    search: SourceSearch, scoped: BuildProject, inventory: Collection[str]
) -> SourceSearch | None:
    """Resolve literal directory prefixes within the assessment's searchable files."""
    paths: set[str] = set()
    for path in search.paths:
        # Explicit file reads can name files outside the directory scope.
        if path in inventory:
            paths.add(path)
            continue
        directory = path.removesuffix("/")
        if any(part in {"", ".", ".."} for part in directory.split("/")):
            return None
        prefix = directory + "/"
        matches = {f.path for f in scoped.files if f.path.startswith(prefix)}
        if not matches:
            # An empty path list would search the whole candidate.
            return None
        paths.update(matches)
    try:
        # Apply the same path cap after resolving and deduplicating names.
        return SourceSearch(text=search.text, paths=sorted(paths))
    except ValidationError:
        return None


class _ReadPlan(BuildModel):
    """Lookup parameters only. Never persist source text or provisional decisions."""

    batches: list[SourceRequests] = Field(default_factory=list, max_length=4)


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


_TSC = re.compile(
    r"(?m)^(?P<path>[^\n()]+\.tsx?)\((?P<line>\d{1,8}),\d+\): "
    r"error TS\d+: (?P<detail>.*)$"
)


_ESLINT = re.compile(
    r"(?m)^(?P<path>[^\n]+?\.[jt]sx?)\r?\n[ \t]+(?P<line>\d{1,8}):\d+\s+error\b"
)


def _compiler_locations(
    files: list[ProjectFile], diagnostics: str
) -> list[tuple[str, int]]:
    """Resolve working-directory-relative TS locations and the named type definition."""
    locations = []
    for match in (*_TSC.finditer(diagnostics), *_ESLINT.finditer(diagnostics)):
        path = match["path"].strip().removeprefix("./")
        path = path.removeprefix("/work/project/")
        candidates = [f for f in files if f.path == path or f.path.endswith("/" + path)]
        if len(candidates) != 1:
            continue
        file = candidates[0]
        locations.append((file.path, int(match["line"])))
        for name in re.findall(
            r"\btype '([A-Za-z_$][\w$]*)'", match.groupdict().get("detail", "")
        ):
            declaration = re.compile(
                r"\b(?:type|interface)\s+" + re.escape(name) + r"\b"
            )
            for index, line in enumerate(file.content.splitlines(), 1):
                if declaration.search(line):
                    locations.append((file.path, index))
                    break
    return locations


def _action_locations(
    files: list[ProjectFile], actions: dict[str, int]
) -> list[tuple[str, int]]:
    """Seed real button markup and nearby handlers, never infer an outcome."""
    locations = []
    for action in sorted(actions, key=actions.__getitem__)[:2]:
        for file in files:
            if file.path.startswith("verification/") or not file.path.endswith(
                (".tsx", ".jsx", ".vue", ".svelte")
            ):
                continue
            match = re.search(
                r"""\bdata-action\s*=\s*['"]""" + re.escape(action) + r"""['"]""",
                file.content,
            )
            if not match:
                continue
            locations.append(
                (file.path, file.content.count("\n", 0, match.start()) + 1)
            )
            start = file.content.rfind("<", max(0, match.start() - 500), match.start())
            if start < 0:
                continue
            markup = file.content[start : match.end() + 360].partition("</")[0]
            handler = re.search(
                r"(?:onClick|onSubmit|@click)\s*=\s*[{\"']\s*"
                r"(?:(?:async\s*)?\([^()]*\)\s*=>\s*(?:void\s+)?)?([$\w]+)",
                markup,
            )
            if handler:
                declarations = {
                    m[1]: m.start()
                    for m in re.finditer(
                        r"\b(?:function|const|let)\s+([$\w]+)(?=\s|\(|:|=)",
                        file.content,
                    )
                }
                if (offset := declarations.get(handler[1])) is not None:
                    locations.append(
                        (file.path, file.content.count("\n", 0, offset) + 1)
                    )
                    # Include the refresh path when UI success races a pending read.
                    # Only seed evidence. The assessor still verifies control flow.
                    body = file.content[offset : offset + 2100].partition("\n  }")[0]
                    for callee in reversed(re.findall(r"\bawait\s+([$\w]+)\(", body)):
                        if callee in declarations and callee != handler[1]:
                            locations.append(
                                (
                                    file.path,
                                    file.content.count("\n", 0, declarations[callee])
                                    + 1,
                                )
                            )
                            break
            break
    return locations


def _failure_locations(
    files: list[ProjectFile], sites: list[tuple[str, int]], tests: tuple[str, ...]
) -> tuple[list[SourceRead], list[tuple[str, int]]]:
    """Seed the failing journeys, their local helpers and nearby literal hooks."""
    setup = []
    helpers = []
    terms: dict[str, int] = {}
    actions: dict[str, int] = {}
    for file in files:
        if not file.path.startswith("verification/") or not file.path.endswith(".py"):
            continue
        lines = [n for path, n in sites if path == file.path]
        if not lines:
            continue
        try:
            tree = ast.parse(file.content)
        except SyntaxError, ValueError, RecursionError:
            continue
        functions = {
            node.name: node
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        for name in tests:
            fn = functions.get(name)
            if not fn or fn.end_lineno is None:
                continue
            # Read a bounded prefix even when pytest omitted the call site.
            # The assertion itself is always served before optional setup.
            start = fn.lineno
            end = min(fn.end_lineno, start + 199)
            setup.append(
                SourceRead(path=file.path, start_line=start, line_count=end - start + 1)
            )
            for node in ast.walk(fn):
                lineno = getattr(node, "lineno", 0)
                distance = min((n - lineno for n in lines if n >= lineno), default=11)
                if distance > 10:
                    continue
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and (helper := functions.get(node.func.id))
                ):
                    helpers.append((file.path, helper.lineno))
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    for action in re.findall(
                        r"""\[data-action=['"]([\w.-]{1,100})['"]\]""", node.value
                    ):
                        actions[action] = min(distance, actions.get(action, 11))
                    # Rank literal selectors and fields by proximity to the
                    # assertion. Prefer the endpoint suffix over a mount prefix.
                    route = node.value.partition("?")[0].rstrip("/")
                    if route.startswith("/") and route.count("/") >= 2:
                        terms["/" + "/".join(route.rsplit("/", 2)[-2:])] = 0
                    for token in re.findall(r"[a-zA-Z][\w-]{4,79}", node.value):
                        if ("_" in token or "-" in token) and not token.startswith(
                            "data-"
                        ):
                            terms[token] = min(distance, terms.get(token, 11))
    matches = _action_locations(files, actions)
    for token in sorted(terms, key=terms.__getitem__)[:12]:
        for file in files:
            if file.path.startswith("verification/") or not file.path.endswith(
                (".py", ".ts", ".tsx", ".js", ".jsx", ".vue", ".svelte")
            ):
                continue
            pos = file.content.find(token)
            if pos >= 0:
                line = file.content.count("\n", 0, pos) + 1
                if not any(
                    path == file.path and abs(n - line) < 32 for path, n in matches
                ):
                    matches.append((file.path, line))
                break
    return setup, list(dict.fromkeys([*helpers, *matches]))


class SourceEvidence:
    """Index one candidate, with frozen test source available only to diagnosis."""

    def __init__(
        self,
        project: BuildProject,
        *,
        verification: Iterable[ProjectFile] = (),
        inline_budget: int = 0,
        artifacts: dict[str, str | dict] | None = None,
        relevant_files: set[str] | None = None,
    ) -> None:
        """Index application files and any explicitly permitted frozen test files."""
        self.project = project
        self.artifacts = artifacts or {}
        self.relevant_files = relevant_files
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

        self.inline_source = ""
        self.selective_review = False
        if (
            inline_budget
            and sum(
                len(file.content)
                for file in self.snapshot.files
                if file.path not in self.preserved
            )
            <= inline_budget
        ):
            numbered = prompt_project(self.snapshot, number_lines=True)
            if len(numbered) <= inline_budget:
                self.inline_source = numbered

    def review_context(
        self, previous: BuildBundle, changed: set[str], owned: set[str]
    ) -> str | None:
        """Seed later reviews with current code and exact earlier citation sites.

        The complete source remains available to reads and searches. Previous
        locations are hints only. Every active outcome needs a new assessment.
        """
        if not self.inline_source or not previous.reviews or not previous.checks:
            return None
        check, review = previous.checks[-1], previous.reviews[-1]
        if (
            previous.status != "checks_passed"
            or not check.passed
            or review.assessment.verdict != "ready"
            or check.attempt != review.attempt
            or check.project_sha256 != review.project_sha256
            or check.project_sha256 != files_hash(previous.project.files)
            or not review.assessment.outcome_checks
        ):
            return None
        old = {f.path: f for f in previous.project.files}
        current = {f.path: f for f in self.project.files}
        included = ((changed | owned) & current.keys()) - self.preserved
        if not included:
            return None
        # Keep direct imports and callers as well as the changed code. This
        # conservative match also catches relative imports and re-exports.
        modules = {
            path: PurePosixPath(path).stem
            for path in current
            if path.endswith((".py", ".ts", ".tsx", ".js", ".jsx"))
            and PurePosixPath(path).stem != "__init__"
        }
        touched = {modules[path] for path in included if path in modules}
        dependencies = set()
        for path in modules:
            imports = re.findall(
                r"(?m)^[ \t]*(?:from|import|export)\b[^\n]+",
                current[path].content,
            )
            names = set(re.findall(r"[\w-]+", "\n".join(imports)))
            if path in included:
                dependencies.update(names)
            elif names & touched:
                included.add(path)
        included.update(path for path, name in modules.items() if name in dependencies)
        lines: dict[str, set[int]] = {}
        for row in review.assessment.outcome_checks:
            path = row.path
            if (
                path in included
                or path in self.preserved
                or path not in current
                or old.get(path) != current[path]
                or row.status != "supported"
                or not row.line_start
            ):
                continue
            end = row.line_end or row.line_start
            if (
                row.line_start <= end <= self.line_counts[path]
                and end - row.line_start < 12
            ):
                lines.setdefault(path, set()).update(range(row.line_start, end + 1))
        files = [file for file in self.project.files if file.path in included]
        snapshot = self.project.model_copy(update={"files": numbered_files(files)})
        sites = {}
        for path, numbers in lines.items():
            source = current[path].content.splitlines()
            sites[path] = [f"{n}: {source[n - 1]}" for n in sorted(numbers)]
        context = json.dumps(
            {
                "file_lines": self.line_counts,
                "current_files": snapshot.model_dump(),
                "previous_citation_lines": sites,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
        if len(context.encode()) >= len(self.inline_source.encode()):
            return None
        self.selective_review = True
        return (
            "Review all outcomes. The selected files include changed code and "
            "related callers. Prior citation locations are hints only. "
            "Use source_requests for omitted code needed to trace behavior.\n" + context
        )

    def initial_context(
        self,
        paths: Iterable[str],
        *,
        diagnostics: str = "",
        failing_tests: Iterable[str] = (),
    ) -> str:
        """Seed cited locations, failed assertions and then task-owned files."""
        if self.inline_source:
            return render_prompt(
                "build/source_evidence_messages",
                "numbered_snapshot",
                source=self.inline_source,
            )
        locations: dict[str, int] = {}
        tests = tuple(failing_tests)
        for file in self.snapshot.files:
            if file.path in self.preserved:
                continue
            if tests and file.path.endswith((".py", ".ts", ".tsx", ".js", ".jsx")):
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
        compiler = _compiler_locations(self.project.files, diagnostics)
        # Pytest reports paths relative to the verification root. Several
        # failures can share a module, so keep every distinct assertion site.
        assertions = []
        if tests:
            for match in re.finditer(
                r"(?m)^(?:QA: )?([^:\n]+\.py):([1-9]\d{0,8}): in (\w+)\b", diagnostics
            ):
                name, number, test = match.groups()
                path = "verification/" + name
                if (
                    test in tests
                    and name not in self.line_counts
                    and int(number) <= self.line_counts.get(path, 0)
                ):
                    assertions.append((path, int(number)))
                    locations.pop(path, None)
        cited = {path for path, _ in compiler + assertions}
        setup, related = (
            _failure_locations(
                self.snapshot.files, [*locations.items(), *assertions], tests
            )
            if tests
            else ([], [])
        )
        selected = dict.fromkeys(
            [
                *compiler,
                *assertions,
                *related,
                *locations.items(),
                *(
                    (path, 1)
                    for path in scoped_paths
                    if path not in locations and path not in cited
                ),
            ]
        )
        excerpts = []
        remaining = 12_000
        for path, line in selected:
            if not self.line_counts.get(path) or path in self.preserved:
                continue
            if remaining <= 0:
                break
            anchor = min(line, self.line_counts[path])
            read = SourceRead(path=path, start_line=max(1, anchor - 10), line_count=48)
            excerpt = self._read(read, min(remaining, 2400))
            excerpts.append(excerpt)
            remaining -= len(excerpt["text"])
        # Do not append setup already present in a site excerpt, or
        # duplicate the assertion when its whole function fits.
        remaining = 24_000

        def covers(a: dict, b: dict) -> bool:
            """Compare numbered excerpts only within the same frozen file."""
            return a["path"] == b["path"] and b["text"] in a["text"]

        for page in setup:
            if remaining < 1500:
                break
            snippet = self._read(page, min(remaining, 12000))

            if any(covers(ex, snippet) for ex in excerpts):
                continue
            excerpts = [ex for ex in excerpts if not covers(snippet, ex)]
            excerpts.append(snippet)
            remaining -= len(snippet["text"])
        context = self.project.model_dump(exclude={"files"})
        context.update(file_lines=self.line_counts, excerpts=excerpts)
        return json.dumps(context, ensure_ascii=False, separators=(",", ":"))

    def _read(self, request: SourceRead, size: int) -> dict:
        """Return numbered source and mark a cropped observation as truncated."""
        result = read_source(self.snapshot, request)
        result.pop("sha256")
        if len(result["text"]) > size:
            # The tighter prompt limit changes the cursor from read_source.
            # Never skip lines between the visible page and the next read.
            result.pop("next_start_line", None)
            _crop_source(result, size)
        return result

    async def generate(
        self,
        provider: AIProvider,
        request: AIRequest,
        check: Callable[[BaseModel], Awaitable[None] | None],
        *,
        retry_request: Callable[[Exception], AIRequest | None] | None = None,
        prefer_targeted_read: bool = False,
        lookup_cache: Path | None = None,
    ) -> BaseModel:
        """Resolve source requests before running the existing decision validators."""
        prefer_targeted_read = prefer_targeted_read or self.selective_review
        schema = _evidence_schema(request.response_schema)
        seen: set[str] = set()
        searchable = self.snapshot.model_copy(
            update={
                "files": [
                    file
                    for file in self.snapshot.files
                    if file.path not in self.preserved
                    and (
                        self.relevant_files is None or file.path in self.relevant_files
                    )
                ]
            }
        )
        source_size = sum(
            len(file.content) + 6 * self.line_counts[file.path]
            for file in searchable.files
        )
        inline = False
        request_size = 0
        replayed = 0
        expanded = False
        last_lookup = False
        plan = _ReadPlan()
        diagnosis = issubclass(request.response_schema, BuildDiagnosis)
        instructions = ""
        # Only messages produced by this lookup loop can be compacted. User
        # evidence and diagnostics may contain similar looking JSON.
        pages: list[tuple[AIMessage, list[dict]]] = []
        full_source: AIMessage | None = None

        def observations_message(rows: list[dict]) -> AIMessage:
            """Render the host's lookup results with the same compact encoding."""
            return AIMessage(
                role="user",
                text=render_prompt(
                    "build/source_evidence_messages",
                    "observations",
                    observations=json.dumps(
                        rows, ensure_ascii=False, separators=(",", ":")
                    ),
                ),
            )

        def in_snapshot(row: dict) -> bool:
            """Identify plain reads fully represented in the numbered snapshot."""
            return (
                "search" not in row
                and "artifact_id" not in row
                and row.get("path") in self.line_counts
                and row["path"] not in self.preserved
                and (self.relevant_files is None or row["path"] in self.relevant_files)
            )

        def compact(message: AIMessage) -> AIMessage:
            """Keep lookup locations, searches and any evidence outside the snapshot."""
            rows = next((items for msg, items in pages if msg is message), None)
            if not rows:
                return message
            result = []
            for row in rows:
                if not in_snapshot(row) or "\n" not in row["text"]:
                    result.append(row)
                    continue
                text = row["text"]
                result.append(
                    {
                        "path": row["path"],
                        "first_line": text.partition("\n")[0][:160],
                        "through_line_in_snapshot": row["start_line"]
                        + text.count("\n"),
                    }
                )
            return observations_message(result)

        def source_turn(value: AIRequest) -> AIRequest:
            """Offer only the final diagnosis once the host has closed reads."""
            guidance = instructions
            if expanded:
                if full_source is not None and any(
                    item is full_source for item in value.messages
                ):
                    value = replace(value, messages=tuple(map(compact, value.messages)))
                # Keep the local tool schema and resolve() guard for an
                # unexpected provider response. Only narrow the wire contract.
                value = replace(value, response_schema=request.response_schema)
                guidance = render_prompt(
                    "build/source_evidence_messages", "final_diagnosis"
                )
            return replace(
                value, system_instruction=f"{value.system_instruction}\n\n{guidance}"
            )

        def with_tools(value: AIRequest) -> AIRequest:
            """Attach the same optional read contract to initial and scoped prompts."""
            nonlocal inline, request_size, instructions
            inline = bool(self.inline_source) and any(
                self.inline_source in message.text for message in value.messages
            )
            instructions = render_prompt(
                "build/source_evidence_messages",
                "snapshot_instructions" if inline else "instructions",
            )
            if self.artifacts and value.sources:
                instructions += (
                    "\nUse source_requests.evidence_reads for the indexed approved "
                    "artifacts. Supply their artifact_id and a character offset. "
                    "Use listed offsets to read a specific test fixture or table. "
                    "Each page includes the next offset when more text is available."
                )
            request_size = (
                len(value.system_instruction)
                + sum(len(message.text) for message in value.messages)
                + sum(
                    len(source.content)
                    for source in value.sources
                    if isinstance(source.content, str)
                )
            )
            if any(s.category == "build_task_scope" for s in value.sources):
                value = stable_build_prefix(value)
            value = replace(value, response_schema=schema)
            return value if diagnosis else source_turn(value)

        def retry(error: Exception) -> AIRequest | None:
            """Retain targeted citation repair and access to the same source."""
            nonlocal expanded, replayed, lookup_cache, last_lookup, full_source
            scoped = retry_request(error) if retry_request else None
            if scoped is None:
                return None
            # The replacement request drops previous source observations.
            lookup_cache = None
            seen.clear()
            pages.clear()
            full_source = None
            expanded = False
            last_lookup = False
            replayed = 0
            return with_tools(scoped)

        def resolve(requests: SourceRequests | None) -> AIMessage | None:
            """Resolve new source queries before accepting a final result."""
            nonlocal expanded, replayed, request_size, last_lookup, full_source
            if requests is None or not (
                requests.reads or requests.searches or requests.evidence_reads
            ):
                return None
            if expanded:
                raise ValueError(
                    "Submit the final assessment using the supplied source."
                )
            observations = []
            for page in requests.evidence_reads:
                if page.artifact_id not in self.artifacts:
                    continue
                key = page.model_dump_json()
                if key not in seen:
                    seen.add(key)
                    observations.append(read_evidence(self.artifacts, page))
            # Honor requested line ranges when possible. Previously the 3,200
            # character cap routinely clipped a 200-line lookup, forcing a
            # second call that could expand to the entire application.
            remaining = 48_000
            complete_reads = 0
            for index, read in enumerate(requests.reads):
                total = self.line_counts.get(read.path, 0)
                if not 1 <= read.start_line <= total:
                    continue
                count = min(read.line_count, total - read.start_line + 1)
                read = read.model_copy(update={"line_count": count})
                key = read.model_dump_json()
                if key not in seen:
                    seen.add(key)
                    reserved = (len(requests.reads) - index - 1) * 3200
                    size = (
                        min(14_000, remaining - reserved)
                        if prefer_targeted_read
                        else 3200
                    )
                    excerpt = self._read(read, size)
                    remaining -= len(excerpt["text"])
                    if not excerpt.get("partial_line") and (
                        not excerpt["truncated"]
                        or excerpt.get("next_start_line") == read.start_line + count
                    ):
                        complete_reads += 1
                    observations.append(excerpt)
            for index, requested in enumerate(requests.searches, 1):
                search = _directory_search(requested, searchable, self.line_counts)
                key = (search or requested).model_dump_json()
                if key in seen:
                    continue
                seen.add(key)
                if search is None or not set(search.paths) <= self.line_counts.keys():
                    observations.append(
                        {
                            "search": index,
                            "error": "Invalid or too many paths. Name inventory files.",
                        }
                    )
                    continue
                result = search_source(
                    self.snapshot if search.paths else searchable, search
                )
                if len(result["matches"]) > 8:
                    result.update(matches=result["matches"][:8], truncated=True)
                observations.append({"search": search.model_dump(), **result})
            message = observations_message(observations)
            observation = message.text
            request_size += len(observation)
            if inline:
                # The full application is already in the first message.
                # Never append it a second time after a design lookup.
                expanded = not self.artifacts or not observations or len(seen) > 8
                return message
            if diagnosis:
                pages.append((message, observations))
            # A diagnostic lookup is often a single assertion or caller. Serve
            # the first valid batch before considering a full source replay.
            if (
                observations
                and not last_lookup
                and (
                    (requests.evidence_reads and len(seen) <= 8)
                    or (
                        prefer_targeted_read
                        and (
                            not replayed
                            or (
                                len(seen) <= MAX_SOURCE_READS
                                and replayed <= source_size
                            )
                        )
                    )
                    or replayed + request_size <= source_size
                )
            ):
                replayed += request_size
                return message
            # A complete new batch isn't repeated context. Bound both the
            # previous prompt and this first delivery to half a snapshot each.
            # Clipped or missing ranges keep the stricter combined limit.
            replay_cost = request_size
            if complete_reads and complete_reads == len(requests.reads):
                replay_cost = max(request_size - len(observation), len(observation))
            if (
                prefer_targeted_read
                and self.relevant_files is not None
                and not last_lookup
                and 2 * replay_cost < source_size
                and any("path" in page for page in observations)
            ):
                last_lookup = True
                return message
            # Include the evidence resent with each request in the comparison.
            # Large fixed context makes several short reads more expensive than
            # one wider source read, even on the first continuation.
            expanded = True
            # The numbered snapshot already answers ordinary file reads. Retain
            # search results and explicit reads of assets omitted from it.
            extra = [item for item in observations if not in_snapshot(item)]
            prefix = observations_message(extra).text if extra else ""
            full_source = AIMessage(
                role="user",
                text=(prefix + "\n\n" if prefix else "")
                + render_prompt(
                    "build/source_evidence_messages",
                    "complete_source",
                    source=prompt_project(searchable, number_lines=True),
                ),
            )
            return full_source

        def observe(output: BaseModel) -> AIMessage | None:
            """Checkpoint resolved lookup parameters before the next model call."""
            observation = resolve(output.source_requests)
            if observation is None:
                output.source_requests = None
            elif lookup_cache and len(plan.batches) < 4:
                plan.batches.append(output.source_requests)
                with suppress(OSError):
                    save_snapshot(lookup_cache, plan)
            return observation

        prepared = with_tools(request)
        # The owning cache key includes the request and source hashes. Execute
        # each saved read again against this snapshot, even on an exact hit.
        if lookup_cache:
            with suppress(OSError, ValueError):
                saved = _ReadPlan.model_validate_json(lookup_cache.read_bytes())
                for batch in saved.batches:
                    if expanded or not (message := resolve(batch)):
                        break
                    plan.batches.append(batch)
                    prepared = replace(prepared, messages=(*prepared.messages, message))
        output = await generate_checked(
            provider,
            prepared,
            check,
            source_observation=observe,
            source_invocation=source_turn if diagnosis else None,
            retry_request=retry if retry_request else None,
        )
        return request.response_schema.model_validate(output.model_dump())
