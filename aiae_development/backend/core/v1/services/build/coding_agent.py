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
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AISource,
)
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.coding_contracts import (
    CodingObservation,
    CodingSession,
    CodingTurn,
)
from core.v1.services.build.coding_tools import (
    check_changed_python,
    read_evidence,
    read_source,
    replace_source_lines,
    search_source,
    source_inventory,
    tool_context,
)
from core.v1.services.build.coding_workspace import CodingWorkspace
from core.v1.services.build.editing import (
    ProjectRepair,
    SourceAnchorMismatch,
    apply_repair,
)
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
    """Count source changes, new check outcomes, and newly retrieved evidence."""
    sources, checks, evidence_pages, progress = set(), set(), set(), []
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
        pages = {
            (page["artifact_id"], page["section"], page["offset"], page["text"])
            for page in result.get("evidence_reads", [])
            if page["text"]
        }
        progress.append(
            changed or bool(outcomes - checks) or bool(pages - evidence_pages)
        )
        checks.update(outcomes)
        evidence_pages.update(pages)
    return progress


def stalled_turns(session: CodingSession) -> int:
    """Count consecutive turns without a new source or check outcome."""
    progress = coding_progress(session)[session.progress_epoch_start :]
    return next(
        (i for i, changed in enumerate(reversed(progress)) if changed), len(progress)
    )


def _repeated_source_rejection(session: CodingSession, stalled: int) -> bool:
    """Detect the same file's failed edits before another model call."""
    if stalled < 2:
        return False
    last = session.observations[-1]
    rejected = set(json.loads(last.observations_json).get("rejected_edit_paths", ()))
    return bool(rejected) and any(
        prior.source_sha256 == last.source_sha256
        and not rejected.isdisjoint(
            json.loads(prior.observations_json).get("rejected_edit_paths", ())
        )
        for prior in session.observations[-stalled:-1]
    )


def _repeated_static_failure(
    session: CodingSession, stalled: int, static_commands: set[int]
) -> bool:
    """Detect repeated lint or type-check failures during a no-progress window."""
    if stalled < 2:
        return False
    failures = set()
    for observation in session.observations[-stalled:]:
        execution = json.loads(observation.observations_json).get("execution", {})
        if execution.get("timed_out"):
            continue
        current = {
            (observation.source_sha256, command["index"], command["exit_code"])
            for command in execution.get("commands", [])
            if command["index"] in static_commands and command["exit_code"] > 0
        }
        if current & failures:
            return True
        failures.update(current)
    return False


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
            or "previous_passing_check" in result
        ):
            break
        count += 1
    return count


_ON_DEMAND_EVIDENCE = {
    "data_mapping_feasibility",
    "data_flow_design",
    "entity_relationship_design",
    "synthetic_dataset",
}


def _coding_source(
    source: AISource, evidence: dict[str, str | dict], *, scoped_task: bool
) -> AISource:
    """Preserve full design evidence behind a stable, request-scoped reference."""
    if source.category == "repository_baseline":
        return replace(
            source,
            content="Pinned repository files are available through "
            "the source inventory, reads and searches; inspect relevant files.",
        )
    lazy = source.category in _ON_DEMAND_EVIDENCE or (
        scoped_task and source.category == "implementation_plan"
    )
    if lazy and isinstance(source.content, str):
        try:
            design = json.loads(source.content)
        except json.JSONDecodeError:
            design = source.content
        # A short artifact costs less inline than an extra discovery turn.
        if len(source.content) <= 2000:
            if isinstance(design, dict):
                compact = json.dumps(design, ensure_ascii=False, separators=(",", ":"))
                return (
                    replace(source, content=compact)
                    if len(compact) < len(source.content)
                    else source
                )
            return source
        artifact_id = str(source.artifact_id)
        evidence[artifact_id] = design if isinstance(design, dict) else source.content
        reference = {
            "artifact_id": artifact_id,
            "sha256": hashlib.sha256(source.content.encode()).hexdigest(),
            "sections": list(design) if isinstance(design, dict) else [],
            "retrieve_with": "evidence_reads",
        }
        return replace(source, content=json.dumps(reference, separators=(",", ":")))
    return source


def _coding_request(request: AIRequest, evidence: dict[str, str | dict]) -> AIRequest:
    """Apply the coding contract and expose repository bytes through tools only."""
    request = coding_context(request)
    scoped_task = any(
        source.category == "build_task_scope" for source in request.sources
    )
    return replace(
        request,
        sources=tuple(
            _coding_source(source, evidence, scoped_task=scoped_task)
            for source in request.sources
        ),
        response_schema=CodingTurn,
        system_instruction=request.system_instruction
        + "\n\n"
        + load_agent_prompt(AgentPromptName.BUILD_CODING_TOOLS),
        prompt_version=request.prompt_version + "-tools-v4",
    )


def _source_executions(
    session: CodingSession, source_sha: str, executor_sha: str
) -> list[dict]:
    """Reuse only developer checks recorded against these bytes and tools."""
    return [
        result
        for item in session.observations
        if item.source_sha256 == source_sha
        and item.executor_sha256 == executor_sha
        and (result := json.loads(item.observations_json).get("execution"))
        and result.get("source_sha256") == source_sha
    ]


def _latest_command_outcomes(
    executions: list[dict], required: set[int]
) -> dict[int, int]:
    """A later failure supersedes a successful result on the same source."""
    return {
        command["index"]: command["exit_code"]
        for execution in executions
        for command in execution["commands"]
        if command["index"] in required
    }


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
    evidence: dict[str, str | dict] = {}
    request = _coding_request(request, evidence)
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
    static_commands = {
        i
        for i, command in enumerate(profile.commands)
        if command.stage in {"lint", "typecheck"}
    }
    executor_sha = executor_identity()
    inspection_limit = max(2, min(6, settings.AIAE_BUILD_AGENT_STALL_TURNS // 2))
    # Only the live repair workspace can reuse its immediately preceding check.
    # A new invocation gets fresh evidence even when its journal is restored.
    previous_passing_check: tuple[str, tuple[int, ...], int] | None = None
    while True:
        async with asyncio.timeout(settings.AIAE_BUILD_AGENT_SECONDS):
            sequence = len(session.observations)
            started = perf_counter()
            deadline = started + settings.AIAE_BUILD_AGENT_SECONDS
            stalled = stalled_turns(session)
            if _repeated_source_rejection(session, stalled):
                raise CodingStalled(
                    "Coding agent repeated rejected edits to the same file on "
                    "unchanged source. Recover using the saved snapshot."
                )
            if _repeated_static_failure(session, stalled, static_commands):
                raise CodingStalled(
                    "Coding agent repeated static check failures on unchanged source. "
                    "Recover using the saved source and check results."
                )
            if stalled >= 2 and all(
                json.loads(row.observations_json).get("inspection_rejected")
                for row in session.observations[-2:]
            ):
                raise CodingStalled(
                    "Coding agent repeated rejected inspections on unchanged source. "
                    "Resume from the saved source and check results."
                )
            if stalled >= settings.AIAE_BUILD_AGENT_STALL_TURNS:
                raise CodingStalled(
                    f"Coding agent stalled for {stalled} turns without progress: "
                    "no committed source change or new check outcome. "
                    "Source and observations retained; revise the diagnosis or task."
                )
            source_sha = files_hash(project.files) if project else None
            streak = inspection_streak(session, source_sha)
            executions = (
                _source_executions(session, source_sha, executor_sha)
                if source_sha
                else []
            )
            recent = []
            used = 0
            seen = set()
            for observation in reversed(session.observations):
                compact = tool_context(observation.observations_json)
                key = (observation.source_sha256, compact)
                if key in seen:
                    continue
                if used + len(compact) > 24000 and recent:
                    break
                seen.add(key)
                recent.append(
                    {
                        "sequence": observation.sequence,
                        "source_sha256": observation.source_sha256,
                        "observations": json.loads(compact),
                    }
                )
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
                "successful_developer_commands": sorted(
                    index
                    for index, code in _latest_command_outcomes(
                        executions, required_commands
                    ).items()
                    if code == 0
                ),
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
                    AIMessage(
                        role="user",
                        text=json.dumps(
                            context, ensure_ascii=False, separators=(",", ":")
                        ),
                    ),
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
                    and (turn.reads or turn.searches or turn.evidence_reads)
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
                if turn.evidence_reads:
                    observed["evidence_reads"] = [
                        read_evidence(evidence, item) for item in turn.evidence_reads
                    ]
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
                        observed["rejected_edit_paths"] = sorted(
                            {edit.path for edit in patch.edits}
                            | set(patch.delete_files)
                            | patch.rename_files.keys()
                        )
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
                    previous_passing_check = None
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
                    batch = (files_hash(project.files), tuple(turn.commands))
                    if turn.diagnostics:
                        previous_passing_check = None
                        observed["execution"] = await workspace.execute(
                            project,
                            turn.commands,
                            timeout,
                            diagnostics=turn.diagnostics,
                        )
                    elif (
                        previous_passing_check is not None
                        and previous_passing_check[:2] == batch
                        and turn.decision == "continue"
                    ):
                        observed["previous_passing_check"] = previous_passing_check[2]
                    else:
                        previous_passing_check = None
                        check = await workspace.execute(project, turn.commands, timeout)
                        observed["execution"] = check
                        if (
                            recover_edits
                            and set(turn.commands) <= required_commands
                            and check.get("source_sha256") == batch[0]
                            and check["exit_code"] == 0
                            and check.get("timed_out") is False
                            and set(turn.commands)
                            <= {
                                command["index"]
                                for command in check["commands"]
                                if command["exit_code"] == 0
                            }
                        ):
                            previous_passing_check = (*batch, sequence)
                if turn.decision == "finish":
                    if project is None:
                        raise ValueError("No implemented source to finish.")
                    await validate(project)
                    sha = files_hash(project.files)
                    if sha != source_sha:
                        executions = _source_executions(session, sha, executor_sha)
                    if (current_check := observed.get("execution")) and (
                        current_check.get("source_sha256") == sha
                    ):
                        executions.append(current_check)
                    latest = _latest_command_outcomes(executions, required_commands)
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
                if isinstance(error, SourceAnchorMismatch):
                    observed["rejected_edit_paths"] = error.paths
            session.memory = turn.memory or session.memory
            execution = observed.get("execution", {})
            progress_key = {
                "source": files_hash(project.files) if project else None,
                "reads": [read.model_dump() for read in turn.reads],
                "searches": [search.model_dump() for search in turn.searches],
                "evidence_reads": [item.model_dump() for item in turn.evidence_reads],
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
                observations_json=json.dumps(
                    observed, ensure_ascii=False, separators=(",", ":")
                ),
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
