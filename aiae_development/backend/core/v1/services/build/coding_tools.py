"""Read and search exact candidate text without access to credentials or frozen QA.

Expose source identities and bounded text observations. These tools neither execute
generated code nor expand the set of files the coding agent may change.
"""

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from functools import cached_property

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.build.coding_contracts import (
    EvidenceRead,
    SourceLineEdit,
    SourceRead,
    SourceSearch,
)
from core.v1.services.build.editing import SourceAnchorMismatch
from core.v1.services.build.schemas import BuildProject, ProjectFile


def _crop_source(page: dict, limit: int) -> None:
    """Keep numbered source lines intact so the next page starts at a real line."""
    text = page["text"]
    if len(text) > limit:
        end = text.rfind("\n", 0, limit + 1)
        page["text"] = text[:end] if end > 0 else text[:limit]
        page["truncated"] = True
        if end <= 0:
            page["partial_line"] = True
            return
    if page.get("truncated") and "start_line" in page:
        page["next_start_line"] = page["start_line"] + len(page["text"].splitlines())


def tool_context(observations_json: str, *, limit: int = 20000) -> str:
    """Bound model context while retaining the complete journal outside the prompt."""
    if len(observations_json.encode()) <= limit:
        return observations_json
    data = json.loads(observations_json)
    pages = [*data.get("reads", []), *data.get("evidence_reads", [])]
    for search in data.get("searches", []):
        if len(search["matches"]) > 3:
            search["matches"] = search["matches"][:3]
            search["truncated"] = True
    crop_limit = max(4000, limit // 2)
    execution = data.get("execution")
    if execution and len(execution.get("output", "")) > crop_limit:
        output = execution["output"]
        head = (crop_limit - 200) // 2
        tail = crop_limit - 200 - head
        execution["output"] = output[:head] + "\n[context cropped]\n" + output[-tail:]
        execution["output_truncated"] = True
    if len(data.get("tool_error", "")) > crop_limit:
        data["tool_error"] = data["tool_error"][:crop_limit]
    data["context_note"] = render_prompt(
        "build/coding_tools_messages", "cropped_tool_context"
    )
    # Search results, diagnostic excerpts and JSON escaping share the page budget.
    # Recompute actual UTF-8 cost so large logs cannot crowd out the entire history.
    # Keep more complete lines when only metadata pushed pages over the limit.
    for size in (
        limit,
        3 * limit // 4,
        limit // 2,
        limit // 4,
        limit // 8,
        limit // 16,
        limit // 32,
    ):
        _trim_results(data, pages, size)
        compact = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        if len(compact.encode()) <= limit:
            return compact
    # Metadata alone may exceed a small budget. Retain the check verdict and
    # cursors for the pages we can include. All originals remain in the journal.
    for key in ("searches", "evidence_reads", "reads"):
        while data.get(key):
            data[key].pop()
            compact = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
            if len(compact.encode()) <= limit:
                return compact
    return compact


def _trim_results(data: dict, pages: list[dict], size: int) -> None:
    """Shorten displayed tool results while retaining command outcomes."""
    cap = max(1, size // max(1, len(pages)))
    for page in pages:
        text = page["text"]
        if "offset" not in page:
            _crop_source(page, cap)
        elif len(text) > cap:
            page["text"] = text[:cap]
            page["truncated"] = True
            page["next_offset"] = page["offset"] + cap
    for search in data.get("searches", []):
        for match in search["matches"]:
            if len(match["text"]) > size // 8:
                match["text"] = match["text"][: size // 8]
                search["truncated"] = True
    if error := data.get("tool_error"):
        data["tool_error"] = error[:size]
    if execution := data.get("execution"):
        output = execution.get("output", "")
        if len(output) > size:
            execution["output"] = output[: size // 2] + "\n…\n" + output[-size // 2 :]
            execution["output_truncated"] = True
        excerpt_limit = max(1, size // 4)
        for cmd in [*execution.get("commands", []), *execution.get("diagnostics", [])]:
            excerpt = cmd.get("output_excerpt", "")
            if len(excerpt) > excerpt_limit:
                # Keep the first failing location as well as the final diagnosis
                # so the next coding turn can act without rerunning the command.
                head = (excerpt_limit - 3) // 2
                cmd["output_excerpt"] = (
                    excerpt[:head] + "\n…\n" + excerpt[-(excerpt_limit - head - 3) :]
                    if head > 0
                    else excerpt[-excerpt_limit:]
                )
            if failures := cmd.get("test_failures"):
                per_failure = max(200, size // max(2, len(failures) * 2))
                cmd["test_failures"] = [
                    {
                        k: v[:per_failure] if isinstance(v, str) else v
                        for k, v in item.items()
                    }
                    if isinstance(item, dict)
                    else item
                    for item in failures[:4]
                ]


def read_evidence(artifacts: dict[str, str | dict], request: EvidenceRead) -> dict:
    """Return approved text or lossless JSON from the request's own evidence set."""
    if request.artifact_id not in artifacts:
        raise ValueError("Choose an approved artifact ID from the coding context.")
    content = artifacts[request.artifact_id]
    if request.section is not None:
        if not isinstance(content, dict) or request.section not in content:
            raise ValueError("Choose a section from this artifact's listed sections.")
        content = content[request.section]
    text = (
        content
        if isinstance(content, str)
        else json.dumps(content, ensure_ascii=False, separators=(",", ":"))
    )
    if request.offset > len(text):
        raise ValueError("The approved evidence offset is past the end of the text.")
    end = min(request.offset + 6000, len(text))
    return {
        "artifact_id": request.artifact_id,
        "section": request.section,
        "offset": request.offset,
        "text": text[request.offset : end],
        "next_offset": end if end < len(text) else None,
    }


@dataclass(frozen=True)
class _SourceText:
    """Retain immutable bytes as text even if the project is edited in place."""

    content: str

    @cached_property
    def lines(self) -> list[str]:
        """Split this source snapshot once for repeated line reads."""
        return self.content.splitlines()

    @cached_property
    def digest(self) -> str:
        """Identify the exact file content used for an edit."""
        return hashlib.sha256(self.content.encode()).hexdigest()


class SourceIndex:
    """Share line tables and digests only within one coding session."""

    def __init__(
        self, project: BuildProject, previous: SourceIndex | None = None
    ) -> None:
        """Reuse cached line tables only for files whose contents match."""
        self.files: dict[str, _SourceText] = {}
        for file in project.files:
            prior = previous.files.get(file.path) if previous else None
            self.files[file.path] = (
                prior
                if prior and prior.content == file.content
                else _SourceText(file.content)
            )

    def inventory(self) -> dict[str, int]:
        """Preserve project order when exposing the current paths."""
        return {path: len(file.lines) for path, file in self.files.items()}


def check_changed_python(
    candidate: BuildProject, previous: BuildProject | None = None
) -> None:
    """Reject invalid Python edits without executing source or starting a runner."""
    originals = {file.path: file.content for file in previous.files} if previous else {}
    errors = []
    for file in candidate.files:
        if not file.path.endswith(".py") or originals.get(file.path) == file.content:
            continue
        try:
            compile(file.content, file.path, "exec", dont_inherit=True)
        except SyntaxError as error:
            errors.append(f"{file.path}:{error.lineno or 1}: {error.msg}")
    if errors:
        raise ValueError("Source not saved. Fix Python syntax:\n" + "\n".join(errors))


def read_source(project: BuildProject | SourceIndex, request: SourceRead) -> dict:
    """Return numbered, bounded lines and explicit truncation information."""
    if isinstance(project, SourceIndex):
        file = project.files.get(request.path)
    else:
        file = next(
            (_SourceText(f.content) for f in project.files if f.path == request.path),
            None,
        )
    if file is None:
        raise ValueError("Read requires an existing source path: " + request.path)
    lines = file.lines
    start, end = request.start_line - 1, request.start_line - 1 + request.line_count
    text = "\n".join(f"{i + 1}: {lines[i]}" for i in range(start, min(end, len(lines))))
    page = {
        "path": request.path,
        "sha256": file.digest,
        "start_line": request.start_line,
        "total_lines": len(lines),
        "text": text,
        "truncated": end < len(lines),
    }
    _crop_source(page, 18000)
    return page


def replace_source_lines(
    project: BuildProject, edits: list[SourceLineEdit]
) -> list[ProjectFile]:
    """Resolve snapshot-bound line edits into the regular atomic patch."""
    grouped = defaultdict(list)
    for edit in edits:
        grouped[edit.path].append(edit)
    files = {file.path: file for file in project.files}
    replacements = []
    for path, file_edits in grouped.items():
        if path not in files:
            raise ValueError(f"Line edit requires an existing source path: {path}")
        file = files[path]
        digest = hashlib.sha256(file.content.encode()).hexdigest()
        lines = file.content.splitlines(keepends=True)
        boundary = len(lines) + 1
        for edit in sorted(file_edits, key=lambda item: item.start_line, reverse=True):
            if edit.sha256 != digest:
                raise SourceAnchorMismatch(
                    f"Source changed in {path}. Read its current lines and SHA.",
                    (path,),
                )
            if not edit.start_line <= edit.end_line < boundary:
                raise ValueError(
                    f"Line edits must be in bounds and disjoint in {path}."
                )
            replacement = edit.replacement
            last_line = lines[edit.end_line - 1]
            if replacement and not replacement.endswith(("\n", "\r")):
                replacement += last_line[len(last_line.rstrip("\r\n")) :]
            lines[edit.start_line - 1 : edit.end_line] = [replacement]
            boundary = edit.start_line
        content = "".join(lines)
        if content == file.content:
            raise ValueError(f"Line edit left {path} unchanged.")
        replacements.append(file.model_copy(update={"content": content}))
    return replacements


def search_source(project: BuildProject | SourceIndex, request: SourceSearch) -> dict:
    """Literal search is bounded and never claims exhaustive dependency discovery."""
    index = project if isinstance(project, SourceIndex) else SourceIndex(project)
    if not set(request.paths) <= index.files.keys():
        raise ValueError("Search names a path outside the candidate inventory.")
    matches = []
    for path, file in index.files.items():
        if request.paths and path not in request.paths:
            continue
        if request.text not in file.content:
            continue
        for number, line in enumerate(file.lines, 1):
            if request.text in line:
                matches.append({"path": path, "line": number, "text": line[:800]})
                if len(matches) == 41:
                    return {"matches": matches[:40], "truncated": True}
    return {"matches": matches, "truncated": False}
