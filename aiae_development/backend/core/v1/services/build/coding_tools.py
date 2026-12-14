"""Read and search exact candidate text without access to credentials or frozen QA.

Expose source identities and bounded text observations. These tools neither execute
generated code nor expand the set of files the coding agent may change.
"""

import hashlib
import json
from collections import defaultdict

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.build.coding_contracts import (
    EvidenceRead,
    SourceLineEdit,
    SourceRead,
    SourceSearch,
)
from core.v1.services.build.editing import SourceAnchorMismatch
from core.v1.services.build.schemas import BuildProject, ProjectFile


def tool_context(observations_json: str) -> str:
    """Bound model context while retaining the complete journal outside the prompt."""
    if len(observations_json) <= 20000:
        return observations_json
    data = json.loads(observations_json)
    for reads in (data.get("reads", []), data.get("evidence_reads", [])):
        for read in reads:
            if len(read["text"]) > 2000:
                read["text"] = read["text"][:2000]
                read["truncated"] = True
                if "offset" in read:
                    read["next_offset"] = read["offset"] + len(read["text"])
    for search in data.get("searches", []):
        if len(search["matches"]) > 3:
            search["matches"] = search["matches"][:3]
            search["truncated"] = True
    execution = data.get("execution")
    if execution and len(execution.get("output", "")) > 4000:
        output = execution["output"]
        execution["output"] = output[:1800] + "\n[context cropped]\n" + output[-2000:]
        execution["output_truncated"] = True
    if len(data.get("tool_error", "")) > 4000:
        data["tool_error"] = data["tool_error"][:4000]
    data["context_note"] = render_prompt(
        "build/coding_tools_messages", "cropped_tool_context"
    )
    return json.dumps(data)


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


def source_inventory(project: BuildProject | None) -> list[dict]:
    """Expose identities and sizes; the model requests bodies only when needed."""
    return (
        [
            {
                "path": file.path,
                "lines": len(file.content.splitlines()),
                "bytes": len(file.content.encode()),
                "sha256": hashlib.sha256(file.content.encode()).hexdigest(),
            }
            for file in project.files
        ]
        if project
        else []
    )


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


def read_source(project: BuildProject, request: SourceRead) -> dict:
    """Return numbered, bounded lines and explicit truncation information."""
    file = next((f for f in project.files if f.path == request.path), None)
    if file is None:
        raise ValueError("Read requires an existing source path: " + request.path)
    lines = file.content.splitlines()
    start, end = request.start_line - 1, request.start_line - 1 + request.line_count
    text = "\n".join(f"{i + 1}: {lines[i]}" for i in range(start, min(end, len(lines))))
    return {
        "path": file.path,
        "sha256": hashlib.sha256(file.content.encode()).hexdigest(),
        "start_line": request.start_line,
        "total_lines": len(lines),
        "text": text[:18000],
        "truncated": end < len(lines) or len(text) > 18000,
    }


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


def search_source(project: BuildProject, request: SourceSearch) -> dict:
    """Literal search is bounded and never claims exhaustive dependency discovery."""
    paths = {file.path for file in project.files}
    if not set(request.paths) <= paths:
        raise ValueError("Search names a path outside the candidate inventory.")
    matches = []
    for file in project.files:
        if request.paths and file.path not in request.paths:
            continue
        for number, line in enumerate(file.content.splitlines(), 1):
            if request.text in line:
                matches.append({"path": file.path, "line": number, "text": line[:800]})
                if len(matches) == 41:
                    return {"matches": matches[:40], "truncated": True}
    return {"matches": matches, "truncated": False}
