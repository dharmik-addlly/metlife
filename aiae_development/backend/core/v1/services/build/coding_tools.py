"""Read and search exact candidate text without access to credentials or frozen QA.

Expose source identities and bounded text observations. These tools neither execute
generated code nor expand the set of files the coding agent may change.
"""

import hashlib
import json

from core.v1.services.build.coding_contracts import SourceRead, SourceSearch
from core.v1.services.build.schemas import BuildProject


def tool_context(observations_json: str) -> str:
    """Bound model context while retaining the complete journal outside the prompt."""
    if len(observations_json) <= 20000:
        return observations_json
    data = json.loads(observations_json)
    for read in data.get("reads", []):
        if len(read["text"]) > 2000:
            read["text"] = read["text"][:2000]
            read["truncated"] = True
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
    data["context_note"] = (
        "Large tool bodies were cropped for this prompt. Request narrower source "
        "ranges/searches for omitted evidence. Complete observations remain in QA."
    )
    return json.dumps(data)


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
        "start_line": request.start_line,
        "total_lines": len(lines),
        "text": text[:18000],
        "truncated": end < len(lines) or len(text) > 18000,
    }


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
