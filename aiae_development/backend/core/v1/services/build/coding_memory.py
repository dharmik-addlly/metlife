"""Keep advisory knowledge within a build's artifact lineage.

Bind every handoff to its source files. Track local work against actual tool effects
independently of the task delivery and approval records.
"""

import json
from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache

from core.v1.services.build.coding_contracts import CodingSession, CodingStep
from core.v1.services.build.coding_tools import tool_context
from core.v1.services.build.schemas import BuildBundle, BuildProject, TaskKnowledge
from core.v1.services.build.validation import files_hash


def _file_keys(project: BuildProject | None) -> dict[str, str]:
    """Fingerprint each file independently for step tracking."""
    return {f.path: files_hash([f]) for f in project.files} if project else {}


def update_plan(
    session: CodingSession,
    plan: list[CodingStep],
    before: BuildProject | None,
    after: BuildProject | None,
    observed: dict,
) -> None:
    """Track actual tool effects. Planning alone never counts as coding progress."""
    if plan and plan != session.plan:
        session.plan = plan
        session.inspected.clear()
        session.edited.clear()
    if not session.plan:
        return
    current = _file_keys(after)
    if observed.get("patch") or observed.get("draft"):
        previous = _file_keys(before)
        for path in previous.keys() | current.keys():
            if previous.get(path) != current.get(path):
                session.edited[path] = current.get(path, "deleted")
    for page in observed.get("reads", []):
        path = page.get("path")
        if path in current and page.get("text"):
            session.inspected[path] = current[path]


def plan_progress(
    session: CodingSession, project: BuildProject | None, successful: list[int]
) -> list[dict]:
    """A changed file or invalidated check reopens its related step."""
    if not session.plan:
        return []
    current = _file_keys(project)
    rows = []
    for step in session.plan:
        if step.action == "check":
            done = bool(step.commands) and set(step.commands) <= set(successful)
        else:
            records = session.inspected if step.action == "inspect" else session.edited
            done = bool(step.paths) and all(
                records.get(path) == current.get(path, "deleted") for path in step.paths
            )
        rows.append({**step.model_dump(), "observed": done})
    return rows


def current_notes(
    notes: list[TaskKnowledge], project: BuildProject
) -> list[TaskKnowledge]:
    """Discard stale decisions after edits, branch integration and task removal."""
    files = {file.path: file for file in project.files}
    tasks = {task.task_id: task for task in project.tasks}
    return [
        note
        for note in notes
        if note.task_id in tasks
        and set(note.paths) == set(tasks[note.task_id].paths)
        and files.keys() >= set(note.paths)
        and note.source_sha256 == files_hash([files[path] for path in note.paths])
    ]


def _learning(bundle: BuildBundle) -> tuple[str, list[int]]:
    """Keep a final handoff and recovered check indices, never raw command logs."""
    failed: set[int] = set()
    corrected: set[int] = set()
    handoff = ""
    final = bundle.checks[-1].project_sha256
    for row in bundle.coding_observations:
        try:
            data = json.loads(row.get("observations_json") or "{}")
        except TypeError, ValueError:
            continue
        if not isinstance(data, dict):
            continue
        execution = data.get("execution") or {}
        for command in execution.get("commands", []):
            index = command.get("index")
            if not isinstance(index, int):
                continue
            if command.get("exit_code"):
                failed.add(index)
                corrected.discard(index)
            elif index in failed and execution.get("source_sha256") == final:
                corrected.add(index)
        if data.get("finish") and row.get("source_sha256") == final:
            handoff = data.get("handoff", "")
    return handoff, sorted(corrected)


def integrated_memory(
    previous: BuildBundle | None, bundle: BuildBundle
) -> list[TaskKnowledge]:
    """Publish only checked decisions. Historical bundles may predate this field."""
    inherited = previous.project_memory if previous else []
    check = bundle.checks[-1]
    if (
        bundle.status != "checks_passed"
        or not check.passed
        or check.project_sha256 != files_hash(bundle.project.files)
    ):
        return inherited
    notes = {n.task_id: n for n in current_notes(inherited, bundle.project)}
    files = {file.path: file for file in bundle.project.files}
    active = bundle.task_execution.task_id if bundle.task_execution else None
    handoff, corrected = _learning(bundle)
    for task in bundle.project.tasks:
        if active and task.task_id != active:
            continue
        paths = sorted(set(task.paths))
        if not files.keys() >= set(paths):
            continue
        notes[task.task_id] = TaskKnowledge(
            task_id=task.task_id,
            summary=(handoff if active and handoff else task.explanation)[:600],
            paths=paths,
            source_sha256=files_hash([files[path] for path in paths]),
            corrected_commands=corrected if active else [],
        )
    return list(notes.values())


def relevant_notes(
    notes: list[TaskKnowledge], project: BuildProject | None, related: set[str]
) -> list[dict]:
    """Prefer direct dependencies, then the most recent valid handoffs."""
    if not project or not notes:
        return []
    valid = reversed(current_notes(notes, project))
    selected = sorted(valid, key=lambda note: note.task_id not in related)[:5]
    return [note.model_dump(exclude={"source_sha256", "paths"}) for note in selected]


@dataclass(frozen=True, slots=True)
class _Excerpt:
    """Cache only content-derived fields, never the judgment that a file is current."""

    text: str
    body: dict
    size: int
    identities: dict[tuple[str, int], str]


def _without_install_log(raw: str) -> str:
    """Trim verified setup chatter on the prompt copy, retaining check output."""
    if "AIAE_CODING_COMMAND=" not in raw:
        return raw
    body = json.loads(raw)
    execution = body.get("execution") or {}
    log = execution.get("output", "")
    # Only the leading successful setup commands qualify. Never skip a failure,
    # developer check or diagnostic even if later text resembles an install.
    cut = 0
    for command in execution.get("commands", []):
        if (
            command.get("stage") not in {"setup", "install"}
            or command.get("exit_code") != 0
        ):
            break
        marker = "AIAE_CODING_COMMAND=" + json.dumps(command) + "\n"
        pos = log.find(marker, cut)
        if pos < 0:  # A bounded transcript may begin partway through installation.
            continue
        if (pos and log[pos - 1] != "\n") or "AIAE_CODING_" in log[cut:pos]:
            break
        cut = pos + len(marker)
    if cut < 512:
        return raw
    execution["output"] = "[successful setup output omitted]\n" + log[cut:]
    execution["output_truncated"] = True
    return json.dumps(body, ensure_ascii=False, separators=(",", ":"))


def _excerpt(raw: str, limit: int) -> _Excerpt:
    """Prepare immutable lookup data before applying source or recency filters."""
    raw = _without_install_log(raw)
    if "AIAE_CODING_COMMAND=" in raw:
        data = json.loads(raw)
        check = data.get("execution") or {}
        commands = check.get("commands", [])
        failed = [c for c in commands if c.get("exit_code")]
        # Diagnostic commands and test output can contain unique evidence.
        # Keep the raw transcript in the durable journal in every case.
        if (
            commands
            and not check.get("diagnostics")
            and not check.get("timed_out")
            and check.get("exit_code") is not None
            and bool(failed) == bool(check["exit_code"])
            and all(c.get("stage") not in {"install", "setup"} for c in failed)
            and all(c.get("output_excerpt") or c.get("test_failures") for c in failed)
            and "AIAE_CODING_TEST_FAILURE=" not in check.get("output", "")
        ):
            check.pop("output", None)
            raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    text = tool_context(raw, limit=limit) if limit else raw
    body = json.loads(text)
    identities = {
        (kind, index): json.dumps(page, sort_keys=True)
        for kind in ("reads", "evidence_reads")
        for index, page in enumerate(body.get(kind, []))
        if len(page.get("text", "")) >= 128
    }
    size = len(json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode())
    return _Excerpt(text, body, size, identities)


class ToolHistory:
    """Reuse the last 64 decoded observations inside one coding invocation."""

    def __init__(self) -> None:
        """Keep source bytes out of shared process or application caches."""
        self._decode = lru_cache(maxsize=64)(_excerpt)

    def read(self, raw: str, budget: int) -> tuple[str, dict, int, dict]:
        """Share uncropped results across budget changes and isolate mutable pages."""
        limit = 0 if len(raw.encode()) <= budget else budget
        entry = self._decode(raw, limit)
        return entry.text, deepcopy(entry.body), entry.size, entry.identities
