"""Let the model inspect, patch and check a candidate with bounded tools.

Keep model-selected actions, compact task memory and source-bound developer outcomes
inside one resumable coding loop. Independent acceptance remains outside this loop.
"""

import asyncio
import hashlib
import json
from collections.abc import Awaitable, Callable
from dataclasses import replace
from pathlib import Path
from time import perf_counter

from config.v1.build_config import BuildConfig
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.coding_contracts import (
    CodingObservation,
    CodingSession,
    CodingTurn,
)
from core.v1.services.build.coding_tools import (
    check_changed_python,
    read_source,
    replace_source_lines,
    search_source,
    source_inventory,
    tool_context,
)
from core.v1.services.build.coding_workspace import CodingWorkspace
from core.v1.services.build.editing import ProjectRepair, apply_repair
from core.v1.services.build.model_generation import generate_checked
from core.v1.services.build.schemas import BuildProject
from core.v1.services.build.validation import (
    executor_identity,
    files_hash,
    validate_files,
)
from core.v1.services.build.verification_generation import coding_context
from model.api.v1.build_runtime import BuildRuntimeProfile
from utils.v1.errors import ConflictError


class CodingStalled(ConflictError):
    """The tool loop stopped making source or check progress."""


def coding_progress(session: CodingSession) -> list[bool]:
    """Count committed source changes and new check outcomes, never read requests."""
    sources, checks, progress = set(), set(), []
    for observation in session.observations:
        result = json.loads(observation.observations_json)
        source = observation.source_sha256
        changed = bool(
            source not in sources and (result.get("draft") or result.get("patch"))
        )
        sources.add(source)
        execution = result.get("execution", {})
        outcomes = {
            (source, "command", command["index"], command["exit_code"])
            for command in execution.get("commands", [])
        }
        progress.append(changed or bool(outcomes - checks))
        checks.update(outcomes)
    return progress


def stalled_turns(session: CodingSession) -> int:
    """Count consecutive turns without a new source or check outcome."""
    progress = coding_progress(session)[session.progress_epoch_start :]
    return next(
        (i for i, changed in enumerate(reversed(progress)) if changed), len(progress)
    )


def rejected_edit_feedback(journal_path: Path) -> str:
    """Recover recent patch rejection details from the original coding window."""
    if not journal_path.is_file():
        return ""
    saved = CodingSession.model_validate_json(journal_path.read_text())
    errors = []
    for observation in reversed(saved.observations[saved.progress_epoch_start :]):
        result = json.loads(observation.observations_json)
        if result.get("draft") or result.get("patch"):
            break
        if result.get("tool_error") and not result.get("inspection_rejected"):
            errors.append(result["tool_error"][:4000])
            if len(errors) == 2:
                break
    return "\n\n".join(reversed(errors))


def inspection_streak(session: CodingSession, source_sha256: str | None) -> int:
    """Count consecutive source inspections without an edit or executable check."""
    count = 0
    for observation in reversed(session.observations[session.progress_epoch_start :]):
        if observation.source_sha256 != source_sha256:
            break
        result = json.loads(observation.observations_json)
        if result.get("draft") or result.get("patch") or result.get("execution"):
            break
        if not (
            result.get("reads")
            or result.get("searches")
            or result.get("inspection_rejected")
        ):
            break
        count += 1
    return count


def _coding_request(request: AIRequest) -> AIRequest:
    """Apply the coding contract and expose repository bytes through tools only."""
    request = coding_context(request)
    return replace(
        request,
        sources=tuple(
            replace(
                source,
                content="Pinned repository files are available through "
                "the source inventory, reads and searches; inspect relevant files.",
            )
            if source.category == "repository_baseline"
            else source
            for source in request.sources
        ),
        response_schema=CodingTurn,
        system_instruction=request.system_instruction
        + "\n\n"
        + load_agent_prompt(AgentPromptName.BUILD_CODING_TOOLS),
        prompt_version=request.prompt_version + "-tools-v2",
    )


async def code_with_tools(
    provider: AIProvider,
    request: AIRequest,
    project: BuildProject | None,
    profile: BuildRuntimeProfile,
    workspace: CodingWorkspace,
    settings: BuildConfig,
    journal_path: Path,
    normalize: Callable[[BuildProject], Awaitable[BuildProject]],
    validate: Callable[[BuildProject], Awaitable[None]],
    commit: Callable[[BuildProject, dict | None], None],
    *,
    allowed_tasks: dict[str, set[str]],
    protected_paths: frozenset[str],
    recover_edits: bool = False,
) -> BuildProject:
    """Choose actions dynamically; finish only after real current-source checks."""
    session = (
        CodingSession.model_validate_json(journal_path.read_text())
        if journal_path.exists()
        else CodingSession()
    )
    request = _coding_request(request)
    if recover_edits:
        request = replace(
            request,
            system_instruction=request.system_instruction
            + "\n\n"
            + render_prompt("build/coding_tools_messages", "recover_edits"),
        )
    epoch = hashlib.sha256(
        json.dumps(
            {
                "prompt": request.system_instruction,
                "model": request.model,
                "thinking": request.thinking_level,
                "messages": [(m.role, m.text) for m in request.messages],
                "sources": [
                    (
                        str(s.artifact_id),
                        s.category,
                        hashlib.sha256(
                            s.content
                            if isinstance(s.content, bytes)
                            else s.content.encode()
                        ).hexdigest(),
                    )
                    for s in request.sources
                ],
                "executor": executor_identity(),
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()
    if session.progress_epoch_sha256 != epoch:
        session.progress_epoch_sha256 = epoch
        session.progress_epoch_start = len(session.observations)
        save_snapshot(journal_path, session)
    catalog = [
        {"index": i, **c.model_dump()}
        for i, c in enumerate(profile.commands)
        if c.stage != "acceptance"
    ]
    required_commands = {
        i
        for i, command in enumerate(profile.commands)
        if command.stage not in {"setup", "install", "acceptance"}
    }
    executor_sha = executor_identity()
    inspection_limit = max(2, min(6, settings.AIAE_BUILD_AGENT_STALL_TURNS // 2))
    while True:
        async with asyncio.timeout(settings.AIAE_BUILD_AGENT_SECONDS):
            sequence = len(session.observations)
            started = perf_counter()
            deadline = started + settings.AIAE_BUILD_AGENT_SECONDS
            stalled = stalled_turns(session)
            if stalled >= settings.AIAE_BUILD_AGENT_STALL_TURNS:
                raise CodingStalled(
                    f"Coding agent stalled for {stalled} turns without progress: "
                    "no committed source change or new check outcome. "
                    "Source and observations retained; revise the diagnosis or task."
                )
            streak = inspection_streak(
                session, files_hash(project.files) if project else None
            )
            recent = []
            used = 0
            for observation in reversed(session.observations):
                compact = tool_context(observation.observations_json)
                if used + len(compact) > 40000 and recent:
                    break
                recent.append(observation.model_dump() | {"observations_json": compact})
                used += len(compact)
            recent.reverse()
            context = {
                "inventory": source_inventory(project),
                "task_mappings": [t.model_dump() for t in project.tasks]
                if project
                else [],
                "memory": session.memory,
                "recent_tool_results": recent,
                "developer_commands": catalog,
                "required_finish_commands": sorted(required_commands),
                "turns_without_progress": stalled,
                "stall_limit": settings.AIAE_BUILD_AGENT_STALL_TURNS,
            }
            if streak >= inspection_limit:
                context["inspection_guidance"] = (
                    f"Read-only inspection is exhausted after {streak} turns "
                    "on unchanged source. Use the gathered evidence to edit, run "
                    "a targeted check, or give a concrete blocker. Include any "
                    "essential remaining source reads with an edit or check."
                )
            current = replace(
                request,
                messages=(
                    *request.messages,
                    AIMessage(role="user", text=json.dumps(context)),
                ),
            )
            model_started = perf_counter()
            turn = await generate_checked(provider, current, lambda _: None)
            model_latency_ms = int((perf_counter() - model_started) * 1000)
            if turn.decision == "blocked":
                raise ConflictError("Coding agent blocked: " + turn.rationale)
            observed: dict = {}
            try:
                if (
                    streak >= inspection_limit
                    and (turn.reads or turn.searches)
                    and not (
                        turn.draft
                        or turn.patch
                        or turn.line_edits
                        or turn.commands
                        or turn.diagnostics
                    )
                ):
                    observed["inspection_rejected"] = True
                    raise ValueError(
                        "Repeated inspection of unchanged source is exhausted; "
                        "patch, run a targeted check, or explain a concrete blocker."
                    )
                if turn.draft is not None:
                    if project is not None:
                        raise ValueError(
                            "Existing source requires a patch, not a new draft."
                        )
                    if {t.task_id for t in turn.draft.tasks} - allowed_tasks.keys():
                        raise ValueError(
                            "Draft names a task outside the approved scope."
                        )
                    validate_files(turn.draft.files)
                    check_changed_python(turn.draft)
                    project = await normalize(turn.draft)
                    validate_files(project.files)
                    commit(project, None)
                    observed["draft"] = "saved"
                if turn.patch is not None or turn.line_edits:
                    if project is None:
                        raise ValueError("Create the first draft before patching.")
                    patch = turn.patch or ProjectRepair()
                    if recover_edits and (
                        patch.edits or patch.delete_files or patch.rename_files
                    ):
                        raise ValueError(
                            "Recovery requires snapshot-bound line_edits for "
                            "existing files. Read current lines and their SHA-256."
                        )
                    if patch.replace_files:
                        raise ValueError(
                            "Use exact anchored edits for existing files, not "
                            "replace_files. Read current source first; preserve "
                            "working business rules, interfaces and persistence. "
                            "Use new_files only for new paths. A necessary full "
                            "rewrite must anchor the exact current complete text."
                        )
                    if turn.line_edits:
                        patch = patch.model_copy(
                            update={
                                "replace_files": replace_source_lines(
                                    project, turn.line_edits
                                )
                            }
                        )
                    candidate = apply_repair(
                        project,
                        patch,
                        allowed_tasks=allowed_tasks,
                        protected_paths=protected_paths,
                    )
                    validate_files(candidate.files)
                    check_changed_python(candidate, project)
                    project = candidate
                    commit(project, None)
                    observed["patch"] = "saved"
                if turn.reads or turn.searches or turn.commands or turn.diagnostics:
                    if project is None:
                        raise ValueError(
                            "No source exists yet; create the first draft."
                        )
                    if turn.commands or turn.diagnostics:
                        # Checks may normalize source. Observations must describe
                        # the bytes actually retained and checked, not stale text.
                        project = await normalize(project)
                        commit(project, None)
                    observed["reads"] = [read_source(project, r) for r in turn.reads]
                    observed["searches"] = [
                        search_source(project, s) for s in turn.searches
                    ]
                if turn.commands or turn.diagnostics:
                    timeout = min(
                        settings.AIAE_BUILD_TIMEOUT_SECONDS,
                        max(0.01, deadline - perf_counter()),
                    )
                    if turn.diagnostics:
                        observed["execution"] = await workspace.execute(
                            project,
                            turn.commands,
                            timeout,
                            diagnostics=turn.diagnostics,
                        )
                    else:
                        observed["execution"] = await workspace.execute(
                            project, turn.commands, timeout
                        )
                if turn.decision == "finish":
                    if project is None:
                        raise ValueError("No implemented source to finish.")
                    await validate(project)
                    sha = files_hash(project.files)
                    executions = [
                        json.loads(o.observations_json).get("execution")
                        for o in session.observations
                        if o.source_sha256 == sha and o.executor_sha256 == executor_sha
                    ]
                    executions.append(observed.get("execution"))
                    executions = [
                        e for e in executions if e and e.get("source_sha256") == sha
                    ]
                    latest = {
                        c["index"]: c["exit_code"]
                        for e in executions
                        if e and e.get("source_sha256") == sha
                        for c in e["commands"]
                        if profile.commands[c["index"]].stage
                        not in {"setup", "install"}
                    }
                    missing = sorted(required_commands - latest.keys())
                    if (
                        not required_commands
                        or missing
                        or any(latest.values())
                        or any(
                            e.get("exit_code") or e.get("timed_out")
                            for e in executions[-1:]
                            if e
                        )
                    ):
                        raise ValueError(
                            "Finish requires successful developer checks on current "
                            "source; repair observed failures first. "
                            f"Missing command indices: {missing}."
                        )
                    observed["finish"] = "Independent acceptance remains required."
            except ValueError as error:
                observed["tool_error"] = str(error)
            session.memory = turn.memory or session.memory
            execution = observed.get("execution", {})
            progress_key = {
                "source": files_hash(project.files) if project else None,
                "reads": [read.model_dump() for read in turn.reads],
                "searches": [search.model_dump() for search in turn.searches],
                "commands": turn.commands,
                "diagnostics": [command.model_dump() for command in turn.diagnostics],
                "tool_error": observed.get("tool_error"),
                "exit_code": execution.get("exit_code"),
                "timed_out": execution.get("timed_out"),
                "results": [
                    (command["index"], command["exit_code"])
                    for command in execution.get("commands", [])
                ],
                "diagnostic_results": [
                    (command["offset"], command["exit_code"])
                    for command in execution.get("diagnostics", [])
                ],
            }
            result = CodingObservation(
                sequence=sequence,
                source_sha256=files_hash(project.files) if project else None,
                decision=turn.decision,
                observations_json=json.dumps(observed),
                latency_ms=int((perf_counter() - started) * 1000),
                model_latency_ms=model_latency_ms,
                rationale=turn.rationale,
                progress_sha256=hashlib.sha256(
                    json.dumps(progress_key, sort_keys=True).encode()
                ).hexdigest(),
                executor_sha256=executor_sha,
            )
            session.observations.append(result)
            save_snapshot(journal_path, session)
            if project is not None:
                commit(project, result.model_dump())
            if observed.get("finish"):
                return project
            if (
                len(session.observations) - session.progress_epoch_start >= 3
                and len(
                    {
                        o.progress_sha256 or (o.source_sha256, o.observations_json)
                        for o in session.observations[
                            max(
                                session.progress_epoch_start,
                                len(session.observations) - 3,
                            ) :
                        ]
                    }
                )
                == 1
            ):
                raise CodingStalled(
                    "Coding agent repeated an unchanged action without progress."
                )
