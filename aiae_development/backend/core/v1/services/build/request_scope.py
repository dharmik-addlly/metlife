"""Select task-local coding evidence and retain exact origins for subsequent reads.

The project allowlist applies to one authorized Build invocation and its child tasks.
All evidence pages are held only for the lifetime of the current coding session.
"""

import hashlib
import json
import re
from contextvars import ContextVar
from dataclasses import replace
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import ValidationError

from core.v1.services.agents.runtime.budget import request_payload_bytes
from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.build.coding_contracts import CodingSession, SourceRead
from core.v1.services.build.coding_tools import read_source
from core.v1.services.build.schemas import (
    BuildProject,
    TaskBuildExecution,
    VerificationSuite,
)

targeted_requests: ContextVar[bool] = ContextVar(
    "targeted_build_requests", default=False
)
POLICY = "targeted_v1"


def repair_prefix(request: AIRequest, evidence: dict, target: int) -> AIRequest:
    """Page bulky design references while repairing measured developer failures."""
    excess = request_payload_bytes(request) - target
    if excess <= 0:
        return request
    sources = list(request.sources)
    # Preserve the public contract, active requirements, cases, fixtures and
    # review instructions. Existing paged references stay reachable as well.
    for i, source in sorted(
        enumerate(sources), key=lambda item: len(item[1].content), reverse=True
    ):
        if source.category not in {"html_prototype", "architecture_design"}:
            continue
        body = source.content
        if not isinstance(body, str) or len(body) <= 2000:
            continue
        digest = hashlib.sha256(body.encode()).hexdigest()
        key = str(uuid5(NAMESPACE_URL, f"repair:{source.artifact_id}:{digest}"))
        pointer = json.dumps(
            {
                "artifact_id": key,
                "source_artifact_id": str(source.artifact_id),
                "sha256": digest,
                "retrieve_with": "evidence_reads",
                "length": len(body),
            },
            separators=(",", ":"),
        )
        evidence[key] = body
        sources[i] = replace(source, content=pointer)
        excess -= len(body.encode()) - len(pointer)
        if excess <= 0:
            break
    return replace(request, sources=tuple(sources))


def checkpoint_policy() -> dict[str, str]:
    """Use a distinct identity for candidates created by the trial policy."""
    return {"request_policy": POLICY} if targeted_requests.get() else {}


def check_binding(
    version: UUID, fingerprint: str, suite: VerificationSuite
) -> str | None:
    """Bind the trial receipt to the project version, fixtures and frozen tests."""
    if not targeted_requests.get():
        return None
    return hashlib.sha256(
        version.bytes + fingerprint.encode() + suite.model_dump_json().encode()
    ).hexdigest()


def active_scope(request: AIRequest) -> TaskBuildExecution | None:
    """Require a single valid host-issued scope before narrowing a request."""
    candidates = [s for s in request.sources if s.category == "build_task_scope"]
    if len(candidates) != 1:
        return None
    try:
        return TaskBuildExecution.model_validate_json(candidates[0].content)
    except ValidationError:
        return None


def _diagnostic_excerpt(message: str) -> str:
    """Keep the first error site when a long command log pushes it out of both ends."""
    if len(message) <= 1600:
        return message
    match = _ERROR_SITE.search(message, 450, len(message) - 700)
    excerpt = (
        ""
        if match is None
        else message[max(450, match.start() - 160) : match.end() + 220] + "\n…\n"
    )
    return message[:450] + "\n…\n" + excerpt + message[-700:]


_ERROR_SITE = re.compile(
    r"(?i)assertionerror|traceback|exception|\berror\b|\bfailed\b|\bfailure\b"
)


class TurnEvidence:
    """Keep task mappings, current file anchors and the most recent diagnostic."""

    def __init__(self, request: AIRequest, dependencies: tuple[str, ...]) -> None:
        """Bind the selector to one authorized request and its declared dependencies."""
        self.scope = active_scope(request)
        self.dependencies = frozenset(dependencies)
        self.processed = 0
        self.diagnostic: dict = {}
        self._diagnostic_kind: str | None = None
        self._diagnostic_commands: set[int] = set()

    def apply(
        self,
        context: dict,
        session: CodingSession,
        project: BuildProject | None,
        evidence: dict[str, str | dict],
    ) -> None:
        """Fill the outgoing prompt from current files and durable tool observations."""
        for observation in session.observations[self.processed :]:
            data = json.loads(observation.observations_json)
            execution = data.get("execution") or {}
            failed = execution.get("exit_code") or execution.get("timed_out")
            tool_error = data.get("tool_error")
            message = tool_error or (execution.get("output") if failed else None)
            if failed and not message:
                message = (
                    "Developer check timed out."
                    if execution.get("timed_out")
                    else f"Developer check exited with code {execution['exit_code']}."
                )
            if message:
                digest = hashlib.sha256(message.encode()).hexdigest()
                key = str(uuid5(NAMESPACE_URL, "build-diagnostic:" + digest))
                evidence[key] = message
                failed_cmds = [
                    c for c in execution.get("commands", []) if c.get("exit_code")
                ]
                self._diagnostic_kind = "tool_error" if tool_error else "command"
                self._diagnostic_commands = {
                    c["index"] for c in failed_cmds if isinstance(c.get("index"), int)
                }
                self.diagnostic = {
                    "sequence": observation.sequence,
                    "source_sha256": observation.source_sha256,
                    "sha256": digest,
                    "artifact_id": key,
                    "retrieve_with": "evidence_reads",
                    "failed_commands": [
                        {
                            "index": c.get("index"),
                            "exit_code": c["exit_code"],
                            "output_excerpt": (c.get("output_excerpt") or "")[:700],
                        }
                        for c in failed_cmds
                    ],
                    "detail": _diagnostic_excerpt(message),
                }
            elif self.diagnostic:
                if self._diagnostic_kind == "tool_error" and (
                    observation.source_sha256 != self.diagnostic.get("source_sha256")
                    or not execution
                ):
                    self.diagnostic = {}
                    self._diagnostic_kind = None
                    self._diagnostic_commands.clear()
                elif self._diagnostic_kind == "command" and execution:
                    passed = {
                        c["index"]
                        for c in execution.get("commands", [])
                        if c.get("exit_code") == 0 and isinstance(c.get("index"), int)
                    }
                    self._diagnostic_commands -= passed
                    if self._diagnostic_commands == set() and not failed:
                        self.diagnostic = {}
                        self._diagnostic_kind = None
        self.processed = len(session.observations)
        if self.diagnostic:
            context["latest_diagnostic"] = self.diagnostic
        if self.scope is None or project is None:
            return
        owners = {self.scope.task_id, *self.dependencies}
        selected = [task for task in project.tasks if task.task_id in owners]
        if {task.task_id for task in selected} != owners:
            return
        paths = {path for task in selected for path in task.paths}
        visible = [
            row
            for row in context["task_mappings"]
            if row["task_id"] in owners or paths.intersection(row["paths"])
        ]
        if len(visible) < len(context["task_mappings"]):
            all_rows = {task.task_id: task.model_dump() for task in project.tasks}
            if len(all_rows) == len(project.tasks):
                digest = hashlib.sha256(
                    json.dumps(all_rows, sort_keys=True, separators=(",", ":")).encode()
                ).hexdigest()
                key = str(uuid5(NAMESPACE_URL, "build-task-mappings:" + digest))
                evidence[key] = all_rows
                context["task_mappings"] = visible
                context["other_task_mappings"] = {
                    "artifact_id": key,
                    "sha256": digest,
                    "source_sha256": context["source_sha256"],
                    "sections": list(all_rows),
                    "retrieve_with": "evidence_reads",
                }
        if self.processed == session.progress_epoch_start and len(paths) <= 3:
            small = {f.path for f in project.files if len(f.content) <= 65536}
            pages = []
            for path in sorted(paths & small):
                page = read_source(project, SourceRead(path=path, line_count=36))
                if len(page["text"].encode()) <= 4500:
                    pages.append(page)
            if pages:
                context["current_task_files"] = pages
