"""Let the model inspect, patch and check a candidate with bounded tools.

Keep model-selected actions, compact task memory and source-bound developer outcomes
inside one resumable coding loop. Independent acceptance remains outside this loop.
"""

import asyncio
import hashlib
import json
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import replace
from pathlib import Path
from time import perf_counter
from uuid import NAMESPACE_URL, uuid4, uuid5

from pydantic import ValidationError

from config.v1.build_config import BuildConfig
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.budget import request_payload_bytes
from core.v1.services.agents.runtime.build_profile import public_commands
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AISource,
)
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.build.coding_contracts import (
    CodingObservation,
    CodingSession,
    CodingTurn,
    PendingSourceWrite,
    SourceRead,
    SourceSearch,
)
from core.v1.services.build.coding_journal import CodingJournal
from core.v1.services.build.coding_memory import (
    ToolHistory,
    plan_progress,
    relevant_notes,
    update_plan,
)
from core.v1.services.build.coding_tools import (
    SourceIndex,
    check_changed_python,
    read_source,
    replace_source_lines,
    tool_context,
)
from core.v1.services.build.coding_workspace import (
    CodingWorkspace,
    _disk_io,
    lint_locations,
)
from core.v1.services.build.editing import (
    ProjectRepair,
    SourceAnchorMismatch,
    apply_repair,
)
from core.v1.services.build.formatting import FormatAhead
from core.v1.services.build.incremental_checks import DeveloperChecks
from core.v1.services.build.inspection import inspect_batch
from core.v1.services.build.model_generation import generate_checked
from core.v1.services.build.native_contract import profile_hash, source_issues
from core.v1.services.build.request_scope import (
    POLICY,
    TurnEvidence,
    repair_prefix,
    targeted_requests,
)
from core.v1.services.build.schemas import (
    BuildProject,
    TaskBuildExecution,
    TaskKnowledge,
)
from core.v1.services.build.task_scope import coding_task
from core.v1.services.build.turn_history import (
    AppendOnlyTurnHistory,
    summarize_assistant_turn,
)
from core.v1.services.build.validation import (
    executor_identity,
    files_hash,
    validate_files,
)
from core.v1.services.build.verification_generation import coding_context
from core.v1.services.delivery_stages.schemas import ArchitectureDesign
from core.v1.services.planning.schemas import PlanningBundle
from core.v1.services.planning.validation import requirement_sections
from core.v1.services.requirements.baseline_contract import (
    compact_scenario_rows,
    scope_scenarios,
)
from core.v1.services.requirements.case_baseline import (
    case_requirement_links,
    case_sections,
)
from core.v1.services.telemetry.observations import (
    execution_profile,
    select_adaptive_request,
)
from model.api.v1.build_runtime import BuildRuntimeProfile
from utils.v1.errors import ConflictError

_MIN_HISTORY_BYTES = 4096
_READ_HISTORY_TURNS = 12


class CodingStalled(ConflictError):
    """The tool loop stopped making source or check progress."""


def coding_activity(observation: dict) -> str:
    """Describe an executed tool turn without exposing model text or file contents."""
    result = json.loads(observation["observations_json"])
    if result.get("tool_error"):
        label = "Correcting a rejected action"
    elif execution := result.get("execution"):
        if execution.get("timed_out"):
            label = "Developer checks timed out"
        elif execution.get("exit_code") == 0:
            label = "Selected developer checks passed"
        else:
            label = "Developer checks failed"
    elif result.get("reused_lint_steps"):
        label = "Reusing unchanged component lint"
    elif result.get("patch") or result.get("draft"):
        label = "Saved application changes"
    elif result.get("reads") or result.get("searches"):
        label = "Inspecting application files"
    elif result.get("already_visible"):
        label = "Reusing inspected source"
    elif result.get("evidence_reads"):
        label = "Checking approved inputs"
    else:
        label = "Working on the application"
    return f"{label} · Step {observation['sequence'] + 1}"


class CodingProgress:
    """Replay a journal once on resume, then inspect only appended observations."""

    def __init__(
        self, session: CodingSession, *, unchecked_limit: int | None = None
    ) -> None:
        """Reconstruct progress without giving a replacement worker a fresh window."""
        self.sources: set[str | None] = set()
        self.checks: set[tuple[int, bool]] = set()
        self.evidence_pages: set[tuple] = set()
        self.failing_commands: set[int] = set()
        self.unverified_edits = self.stalled = self.unchecked = 0
        self.evidence_resets = 0
        self.unchecked_limit = unchecked_limit
        self.epoch = session.progress_epoch_start
        self.count = 0
        for row in session.observations:
            self.observe(row)
        if self.count == self.epoch:
            self.stalled = self.unchecked = 0

    def observe(self, observation: CodingObservation) -> bool:
        """Track repeated failures and edits since the last successful live check."""
        if self.count == self.epoch:
            self.checks.clear()
            self.failing_commands.clear()
            self.unverified_edits = self.stalled = self.unchecked = 0
            self.evidence_resets = 0
        self.count += 1
        result = json.loads(observation.observations_json)
        source = observation.source_sha256
        changed = bool(
            source not in self.sources and (result.get("draft") or result.get("patch"))
        )
        self.sources.add(source)
        execution = result.get("execution", {})
        outcomes = {
            (command["index"], command["exit_code"] == 0)
            for command in execution.get("commands", [])
            if not execution.get("timed_out")
            and not execution.get("reused")
            and execution.get("source_sha256", source) == source
        }
        pages = {
            (page["artifact_id"], page["section"], page["offset"], page["text"])
            for page in result.get("evidence_reads", [])
            if page["text"]
        }
        # Give a new implementation room to develop. Repeated edits and the
        # same failing command on a new source hash cannot reset the stall clock.
        for command, passed in outcomes:
            if passed:
                self.failing_commands.discard(command)
            else:
                self.failing_commands.add(command)
        if not self.failing_commands or outcomes - self.checks:
            self.unverified_edits = 0
        elif changed:
            self.unverified_edits += 1
        if changed:
            self.unchecked += 1
        if (
            outcomes
            and source
            and execution.get("source_sha256") == source
            and execution.get("timed_out") is False
            and execution.get("exit_code") == 0
            and all(passed for _, passed in outcomes)
        ):
            self.unchecked = 0
        new_pages = bool(pages - self.evidence_pages)
        code_advanced = (
            changed
            and self.unverified_edits <= 3
            and (self.unchecked_limit is None or self.unchecked <= self.unchecked_limit)
        ) or bool(outcomes - self.checks)
        if code_advanced:
            self.evidence_resets = 0
            advanced = True
        elif new_pages and self.evidence_resets < 3:
            self.evidence_resets += 1
            advanced = True
        else:
            advanced = False
        self.checks.update(outcomes)
        self.evidence_pages.update(pages)
        self.stalled = 0 if advanced else self.stalled + 1
        return advanced


def stalled_turns(session: CodingSession, unchecked_limit: int | None = None) -> int:
    """Count consecutive turns without a new source or check outcome."""
    return CodingProgress(session, unchecked_limit=unchecked_limit).stalled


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


def _check_stall(
    session: CodingSession,
    source_sha: str | None,
    stalled: int,
    static_commands: set[int],
    stall_limit: int,
) -> None:
    """Stop before another model call when edits, inspections or checks repeat."""
    if len(session.observations) - session.progress_epoch_start >= 2 and all(
        row.source_sha256 == source_sha
        and json.loads(row.observations_json).get("repeated_inspection")
        for row in session.observations[-2:]
    ):
        raise CodingStalled(
            "Coding agent repeated source inspections without a new range. "
            "Use the saved evidence for a focused repair."
        )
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
    if stalled >= stall_limit:
        raise CodingStalled(
            f"Coding agent stalled for {stalled} turns without progress: "
            "no committed source change or new check outcome. "
            "Source and observations retained; revise the diagnosis or task."
        )


def rejected_edit_feedback(journal_path: Path) -> str:
    """Recover recent patch rejection details from the original coding window."""
    if not journal_path.is_file():
        return ""
    saved = CodingJournal(journal_path).load()
    errors = []
    for observation in reversed(saved.observations[saved.progress_epoch_start :]):
        result = json.loads(observation.observations_json)
        if result.get("draft") or result.get("patch"):
            break
        error = result.get("tool_error")
        if (
            error
            and not result.get("inspection_rejected")
            and result.get("edit_attempted", True)
            # Older journals have no operation marker.
            and not error.startswith(
                (
                    "Search names a path outside the candidate inventory.",
                    "Read requires an existing source path: ",
                )
            )
        ):
            errors.append(error[:4000])
            if len(errors) == 2:
                break
    return "\n\n".join(reversed(errors))


def inspection_streak(session: CodingSession, source_sha256: str | None) -> int:
    """Count inspection turns on these bytes, even across interleaved checks."""
    count = 0
    for observation in reversed(session.observations[session.progress_epoch_start :]):
        if observation.source_sha256 != source_sha256:
            break
        result = json.loads(observation.observations_json)
        if result.get("draft") or result.get("patch"):
            break
        if any(
            result.get(key)
            for key in (
                "reads",
                "searches",
                "already_visible",
                "inspection_rejected",
                "evidence_reads",
            )
        ):
            count += 1
    return count


_ON_DEMAND_EVIDENCE = {
    "build_regression_cases",
    "data_mapping_feasibility",
    "data_flow_design",
    "entity_relationship_design",
    "synthetic_dataset",
}


def _task_architecture(design: dict, owners: frozenset[str]) -> dict:
    """Expose the task's components, both ends of its interfaces and shared controls."""
    if not owners:
        return {}
    try:
        approved = ArchitectureDesign.model_validate(design)
    except ValidationError:
        return {}
    coverage = [row for row in approved.coverage if row.requirement_id in owners]
    if (
        len(coverage) != len(owners)
        or {row.requirement_id for row in coverage} != owners
    ):
        return {}
    focus = {key for row in coverage for key in row.node_ids}
    known = {node.node_id for view in approved.views for node in view.nodes}
    if not focus <= known:
        return {}
    views = []
    for view in approved.views:
        edges = [
            edge for edge in view.edges if edge.source in focus or edge.target in focus
        ]
        visible = focus | {key for edge in edges for key in (edge.source, edge.target)}
        nodes = [
            node.model_dump(exclude={"evidence"}, exclude_none=True)
            for node in view.nodes
            if node.node_id in visible
        ]
        views.append(
            {
                **view.model_dump(exclude={"nodes", "edges"}, exclude_defaults=True),
                "nodes": nodes,
                "edges": [
                    edge.model_dump(exclude={"evidence"}, exclude_none=True)
                    for edge in edges
                ],
            }
        )
    return {
        "task_interfaces": views,
        "task_coverage": [row.model_dump() for row in coverage],
    }


def _coding_source(
    source: AISource,
    evidence: dict[str, str | dict],
    *,
    scoped_task: bool,
    requirements: frozenset[str] = frozenset(),
    existing_app: bool = False,
    task_id: str | None = None,
) -> AISource:
    """Preserve full design evidence behind a stable, request-scoped reference."""
    if source.category == "requirement_baseline":
        return compact_scenario_rows(source)
    if source.category == "repository_baseline":
        return replace(
            source,
            content="Pinned repository files are available through "
            "the source inventory, reads and searches; inspect relevant files.",
        )
    lazy = source.category in _ON_DEMAND_EVIDENCE or (
        scoped_task
        and source.category
        in {
            "implementation_plan",
            "context_package",
            "architecture_design",
            "html_prototype",
        }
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
        inline = {}
        if (
            task_id
            and source.category == "implementation_plan"
            and isinstance(design, dict)
        ):
            tasks = (design.get("plan") or {}).get("tasks", [])
            matches = [
                task
                for task in tasks
                if isinstance(task, dict) and task.get("task_id") == task_id
            ]
            if len(matches) == 1:
                inline["active_task"] = matches[0]
        if source.category == "architecture_design" and isinstance(design, dict):
            inline = {k: v for k, v in design.items() if k not in {"views", "coverage"}}
            design = {k: v for k, v in design.items() if k not in inline}
            inline.update(_task_architecture(inline | design, requirements))
        if source.category == "html_prototype" and isinstance(design, dict):
            # Screen routes, states and visual guidance remain in every coding turn.
            plan = dict(design["plan"])
            inline = {**design, "plan": plan}
            design = {}
            if plan.get("browser_checks"):
                design["browser_checks"] = plan.pop("browser_checks")
            # The initial task establishes styling. Subsequent tasks have
            # the implemented styles and can read the reference when needed.
            if existing_app and len(inline.get("visual_reference_css") or "") > 2000:
                design["visual_reference_css"] = inline.pop("visual_reference_css")
            if requirements and plan.get("coverage"):
                current = [
                    row
                    for row in plan["coverage"]
                    if not row.get("requirement_id")
                    or row["requirement_id"] in requirements
                ]
                if current and len(current) < len(plan["coverage"]):
                    design["coverage"] = plan["coverage"]
                    plan["coverage"] = current
            # Preserve navigation, states and decisions for all screens. Page
            # field and interaction details only for unrelated, identified screens.
            for screen in plan.get("screens", []):
                screen_id = screen.get("screen_id")
                owners = screen.get("requirement_ids")
                if (
                    requirements
                    and owners
                    and requirements.isdisjoint(owners)
                    and screen_id
                    and screen_id not in design
                ):
                    detail = {
                        key: screen.pop(key)
                        for key in ("fields", "interactions")
                        if screen.get(key)
                    }
                    if detail:
                        design[screen_id] = detail
                        screen["details_section"] = screen_id
        if not design:
            return source
        artifact_id = str(source.artifact_id)
        reference = {
            **inline,
            "artifact_id": artifact_id,
            "sha256": hashlib.sha256(source.content.encode()).hexdigest(),
            "sections": list(design) if isinstance(design, dict) else [],
            "retrieve_with": "evidence_reads",
        }
        content = json.dumps(reference, ensure_ascii=False, separators=(",", ":"))
        if len(content) >= len(source.content):
            return source
        evidence[artifact_id] = design if isinstance(design, dict) else source.content
        return replace(source, content=content)
    return source


def _indexed_baseline(
    source: AISource,
    evidence: dict[str, str | dict],
    saved: dict[str, str],
    inline: str,
) -> AISource:
    """Only publish a retrievable index when it saves prompt space."""
    cases = source.category == "test_case_baseline"
    label = "checks by TC ID" if cases else "stories by REQ ID"
    key = str(source.artifact_id)
    index = {
        "artifact_id": key,
        "sha256": hashlib.sha256(source.content.encode()).hexdigest(),
        "retrieve_with": "evidence_reads",
        "sections": {
            k: text.splitlines()[0].removeprefix(f"## {k} · ")
            for k, text in saved.items()
        }
        if cases
        else list(saved),
    }
    content = (
        inline
        + f"\nRegression {label}:\n"
        + json.dumps(index, ensure_ascii=False, separators=(",", ":"))
    )
    if len(content) >= len(source.content):
        return source
    evidence[key] = saved
    return replace(source, content=content)


def _index_regression_scenarios(
    source: AISource,
    evidence: dict[str, str | dict],
    baseline: str,
    current: set[str],
    scope: TaskBuildExecution,
) -> AISource:
    """Page only earlier functional examples. Preserve shared rules and dependencies."""
    if not isinstance(source.content, str):
        return source
    try:
        links = case_requirement_links(baseline)
    except ValueError:
        return source
    keep = set(scope.requirement_ids).union(*(links[key] for key in current))
    prior = set().union(*(links[key] for key in links.keys() - current))
    stories = requirement_sections(source.content)
    # Follow dependencies from this task. scope_scenarios already preserves
    # controls, consent, permission, recovery and unresolved decisions. Using
    # a future control as a root can pull every completed example back in.
    keep.update(
        k for k, story in stories.items() if "\n- **Type:** business\n" in story
    )
    (scoped,) = scope_scenarios((source,), keep)
    if scoped.content == source.content:
        return source
    visible = requirement_sections(scoped.content)
    saved = {k: text for k, text in stories.items() if visible.get(k) != text}
    if not saved or not saved.keys() <= prior - keep:
        return source
    return _indexed_baseline(source, evidence, saved, scoped.content)


def _index_regression_cases(
    request: AIRequest, evidence: dict[str, str | dict]
) -> AIRequest:
    """Keep new checks inline and make completed checks readable by exact TC ID."""
    sources = {source.category: source for source in request.sources}
    try:
        scope = TaskBuildExecution.model_validate_json(
            sources["build_task_scope"].content
        )
        if scope.mode != "implementation" or not scope.completed_task_ids:
            return request
        plan = PlanningBundle.model_validate_json(
            sources["implementation_plan"].content
        )
        baseline = sources["test_case_baseline"]
        tasks = {task.task_id: set(task.test_ids) for task in plan.plan.tasks}
        current = tasks[scope.task_id]
        previous = (
            set().union(*(tasks[key] for key in scope.completed_task_ids)) - current
        )
    except KeyError, ValidationError:
        return request
    sections = case_sections(str(baseline.content))
    if not current or not previous or sections.keys() != current | previous:
        return request
    saved = {key: text for key, text in sections.items() if key in previous}
    content = "\n".join(text for key, text in sections.items() if key in current)
    stories = [s for s in request.sources if s.category == "requirement_baseline"]
    indexed = []
    for source in request.sources:
        if source is baseline:
            source = _indexed_baseline(source, evidence, saved, content)
        elif len(stories) == 1 and source is stories[0]:
            source = _index_regression_scenarios(
                source, evidence, str(baseline.content), current, scope
            )
        indexed.append(source)
    return replace(request, sources=tuple(indexed))


def _coding_request(request: AIRequest, evidence: dict[str, str | dict]) -> AIRequest:
    """Apply the coding contract and expose repository bytes through tools only."""
    request = _index_regression_cases(coding_context(request), evidence)
    scope = next((s for s in request.sources if s.category == "build_task_scope"), None)
    requirements = frozenset()
    existing_app = False
    current_task = None
    if scope:
        try:
            task = TaskBuildExecution.model_validate_json(scope.content)
        except ValidationError:
            pass
        else:
            current_task = task.task_id if targeted_requests.get() else None
            if task.mode == "implementation":
                requirements = frozenset(task.requirement_ids)
                existing_app = bool(task.completed_task_ids)
    frozen = current_task is not None
    if frozen:
        # The planner may store criterion indexes under different JSON keys.
        # Compare the validated task in its canonical coding representation.
        plans = [s for s in request.sources if s.category == "implementation_plan"]
        if len(plans) == 1:
            try:
                plan = PlanningBundle.model_validate_json(plans[0].content)
            except ValidationError:
                pass
            else:
                tasks = [t for t in plan.plan.tasks if t.task_id == current_task]
                if len(tasks) == 1 and any(
                    m.role == "user" and m.text == coding_task(tasks[0])
                    for m in request.messages
                ):
                    current_task = None
    from core.v1.services.build.prompt_context import stable_build_prefix

    return stable_build_prefix(
        replace(
            request,
            sources=tuple(
                _coding_source(
                    source,
                    evidence,
                    scoped_task=scope is not None,
                    requirements=requirements,
                    existing_app=existing_app,
                    task_id=current_task,
                )
                for source in request.sources
            ),
            response_schema=CodingTurn,
            system_instruction=request.system_instruction
            + "\n\n"
            + load_agent_prompt(AgentPromptName.BUILD_CODING_TOOLS),
            prompt_version=request.prompt_version + "-tools-v18",
        ),
        frozen_task=frozen,
    )


def _with_session_config(request: AIRequest, config: dict) -> AIRequest:
    """Attach task-invariant session metadata once in the cacheable prefix."""
    packed = json.dumps(config, sort_keys=True, separators=(",", ":"))
    source = AISource(
        uuid5(NAMESPACE_URL, "coding-session-config:" + packed),
        "coding-session-config.json",
        "coding_session_config",
        "application/json",
        packed,
    )
    task_mutated = {
        "architecture_design",
        "html_prototype",
        "implementation_plan",
        "coding_inventory",
    }
    sources = request.sources
    end = next(
        (
            i
            for i, s in enumerate(sources)
            if not s.cacheable
            or s.category in task_mutated
            or s.category == "candidate_for_review"
        ),
        len(sources),
    )
    return replace(request, sources=(*sources[:end], source, *sources[end:]))


def _inventory_base(
    request: AIRequest, paths: dict[str, int]
) -> tuple[AIRequest, dict[str, int]]:
    """Group large path lists once in the reusable prefix, keeping small ones inline."""
    directories: dict[str, dict[str, int]] = {}
    for path, lines in paths.items():
        folder, _, name = path.rpartition("/")
        directories.setdefault(folder, {})[name] = lines
    packed = json.dumps(directories, separators=(",", ":"))
    # Allow space for the source label and delta keys even on a cache miss.
    if len(packed) + 256 >= len(json.dumps(paths, separators=(",", ":"))):
        return request, {}
    base = AISource(
        uuid5(NAMESPACE_URL, "coding-inventory:" + packed),
        "inventory-by-directory.json",
        "coding_inventory",
        "application/json",
        packed,
    )
    sources = request.sources
    # Append after the initial prefix so Turn 1 -> Turn 2+ keeps sources[0..k]
    # byte-identical for provider implicit prefix caching.
    return replace(request, sources=(*sources, base)), paths


def _inventory_update(base: dict[str, int], paths: dict[str, int]) -> dict:
    """Always describe the current snapshot relative to the same immutable index."""
    if not base:
        return paths
    return {
        "base": "inventory-by-directory.json",
        "upsert": {p: n for p, n in paths.items() if base.get(p) != n},
        "remove": sorted(base.keys() - paths.keys()),
    }


def _inspected_lines(recent: list[dict]) -> dict[str, list[list[int]]]:
    """Report only complete lines visible after compaction and stale-page removal."""
    ranges = {}
    for item in reversed(recent):
        for page in item["observations"].get("reads", []):
            if (
                not page.get("sha256")
                or not page.get("text")
                or page.get("partial_line")
            ):
                continue
            start = page["start_line"]
            interval = [start, start + len(page["text"].splitlines()) - 1]
            seen = ranges.setdefault(page["path"], [])
            if interval not in seen:
                seen.append(interval)
    return ranges


def _pack_coding_plan(
    request: AIRequest, target: int, evidence: dict[str, str | dict] | None = None
) -> AIRequest:
    """Share repeated screen and action keys only when the prefix is over budget."""
    if request_payload_bytes(request) <= target:
        return request
    from core.v1.services.data_design.evidence import pack_rows

    sources = []
    for source in request.sources:
        if source.category == "html_prototype" and isinstance(source.content, str):
            data = json.loads(source.content)
            if isinstance(data, dict) and isinstance(data.get("plan"), dict):
                data["plan"] = pack_rows(data["plan"])
                css = data.get("visual_reference_css")
                if evidence is not None and isinstance(css, str) and len(css) > 4096:
                    digest = hashlib.sha256(css.encode()).hexdigest()
                    key = str(uuid5(NAMESPACE_URL, "build-approved-css:" + digest))
                    evidence[key] = css
                    data["visual_reference_css"] = {
                        "sha256": digest,
                        "source_artifact_id": str(source.artifact_id),
                        "artifact_id": key,
                        "length": len(css),
                        "retrieve_with": "evidence_reads",
                    }
                packed = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
                if len(packed.encode()) < len(source.content.encode()):
                    source = replace(source, content=packed)
        sources.append(source)
    return replace(request, sources=tuple(sources))


def history_budget(
    tokens: int,
    prefix_bytes: int,
    context: dict,
    *,
    output_tokens: int = 2048,
    target_bytes: int | None = None,
) -> int:
    """Use the measured text window when available and reserve the response."""
    fixed = (
        prefix_bytes
        + 64
        + len(json.dumps(context, ensure_ascii=False, separators=(",", ":")).encode())
    )
    # Oversize approved inputs must not crowd out the tool response that
    # the agent needs to make its next edit. Bound this fallback to 16 KiB.
    window = target_bytes if target_bytes is not None else 3 * (tokens - output_tokens)
    return min(32000, max(_MIN_HISTORY_BYTES, min(16384, window // 3), window - fixed))


def _recent_tool_results(
    session: CodingSession,
    project: BuildProject | None = None,
    *,
    budget: int = 24000,
    history: ToolHistory | None = None,
) -> list[dict]:
    """Compact repeated read bodies without changing the stored tool journal."""
    history = history or ToolHistory()
    recent = []
    used = 0
    seen = set()
    pages: dict[tuple[str | None, str, str], tuple[int, int]] = {}
    files = {file.path: file for file in project.files} if project else {}
    hashes = {}
    for observation in reversed(session.observations):
        compact, data, cost, identities = history.read(
            observation.observations_json, budget
        )
        key = (observation.source_sha256, compact)
        if key in seen:
            continue
        seen.add(key)
        changed = False
        if project:
            for index, page in enumerate(data.get("reads", [])):
                path = page.get("path")
                if not path or not page.get("sha256"):
                    continue
                if path in files and path not in hashes:
                    hashes[path] = hashlib.sha256(
                        files[path].content.encode()
                    ).hexdigest()
                if page["sha256"] != hashes.get(path):
                    changed = True
                    data["reads"][index] = {"superseded_read": path}
        # Deduplicate before charging the prompt budget. This keeps older
        # distinct pages visible when the latest read batches overlap.
        for kind in ("reads", "evidence_reads"):
            for index, page in enumerate(data.get(kind, [])):
                if len(page.get("text", "")) < 128:
                    continue
                identity = (
                    page.get("sha256") or observation.source_sha256,
                    kind,
                    identities[kind, index],
                )
                sequence, position = pages.setdefault(
                    identity, (observation.sequence, index)
                )
                if sequence != observation.sequence:
                    changed = True
                    data[kind][index] = {
                        "same_read_as_sequence": sequence,
                        "index": position,
                    }
        if changed:
            cost = len(
                json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
            )
        if recent and used + cost > budget:
            break
        recent.append(
            {
                "sequence": observation.sequence,
                "source_sha256": observation.source_sha256,
                "observations": data,
            }
        )
        used += cost
    recent.reverse()
    return recent


def _restore_inspected_pages(
    recent: list[dict],
    session: CodingSession,
    project: BuildProject | None,
    budget: int,
    *,
    required: bool,
) -> None:
    """Keep verified source anchors when newer command output displaced every read."""
    if not required or not project or _inspected_lines(recent):
        return
    files = {f.path: f for f in project.files}
    for row in reversed(session.observations[-_READ_HISTORY_TURNS:]):
        pages = json.loads(row.observations_json).get("reads", [])
        valid = [
            page
            for page in pages
            if (file := files.get(page.get("path")))
            and page.get("sha256") == hashlib.sha256(file.content.encode()).hexdigest()
            and page.get("text")
            and not page.get("partial_line")
        ]
        if not valid:
            continue
        clipped = tool_context(json.dumps({"reads": valid}), limit=budget)
        restored = {
            "sequence": row.sequence,
            "source_sha256": row.source_sha256,
            "observations": json.loads(clipped),
        }
        if _inspected_lines([restored]):
            recent.insert(0, restored)
            return


def _turn_message(
    context: dict, *, prefix_bytes: int, target_bytes: int, show_lines: bool
) -> AIMessage:
    """Charge the actual serialized tool envelope and displayed line ranges.

    Keep the latest observation and a small working set when approved evidence
    alone exceeds the target. Only the prompt copy changes. Source read reuse
    must inspect the same pages as the model received.
    """
    recent = context["recent_tool_results"]
    while True:
        if show_lines:
            context["inspected_lines"] = _inspected_lines(recent)
        text = json.dumps(context, ensure_ascii=False, separators=(",", ":"))
        size = prefix_bytes + 64 + len(text.encode())
        if size <= target_bytes:
            break
        if (
            len(recent) < 2
            or prefix_bytes >= target_bytes
            or (
                show_lines
                and context["inspected_lines"]
                and not _inspected_lines(recent[1:])
            )
        ):
            logging.getLogger(__name__).info(
                "Build context above working target payload_bytes=%d target_bytes=%d",
                size,
                target_bytes,
            )
            break
        recent.pop(0)
    return AIMessage(role="user", text=text)


def _measured_turn(
    request: AIRequest,
    context: dict,
    session: CodingSession,
    project: BuildProject | None,
    evidence: dict[str, str | dict],
    selector: TurnEvidence,
    *,
    target: int,
    prefix: int,
    projection_delta: int,
    tokens: int,
    output: int,
    history: ToolHistory,
    restore: bool,
    show_lines: bool,
    prepare_started: float,
) -> AIRequest:
    """Measure the full candidate and retain content-free metrics for each send."""
    projected = dict(context)
    selector.apply(projected, session, project, evidence)
    same_projection = not projection_delta and projected == context

    def encode(value: dict, fixed_bytes: int) -> tuple[AIRequest, int]:
        """Allocate history after charging the selected policy's current state."""
        budget = history_budget(
            tokens, fixed_bytes, value, output_tokens=output, target_bytes=target
        )
        recent = _recent_tool_results(session, project, budget=budget, history=history)
        _restore_inspected_pages(recent, session, project, budget, required=restore)
        value["recent_tool_results"] = recent
        if "latest_diagnostic" in value and recent:
            diag_seq = value["latest_diagnostic"].get("sequence")
            if any(
                isinstance(item, dict)
                and item.get("sequence") == diag_seq
                and not item.get("truncated")
                and not item.get("omitted")
                and (
                    item.get("tool_error")
                    or (item.get("execution") or {}).get("output")
                    or any(
                        cmd.get("output_excerpt") or cmd.get("test_failures")
                        for cmd in (item.get("execution") or {}).get("commands", [])
                        if cmd.get("exit_code")
                    )
                )
                for item in recent
            ):
                value = {
                    **value,
                    "latest_diagnostic": {
                        k: value["latest_diagnostic"][k]
                        for k in ("sequence", "artifact_id", "sha256", "retrieve_with")
                        if k in value["latest_diagnostic"]
                    },
                }
        message = _turn_message(
            value, prefix_bytes=fixed_bytes, target_bytes=target, show_lines=show_lines
        )
        return replace(request, messages=(*request.messages, message)), budget

    proposed, budget = encode(projected, prefix + projection_delta)
    proposed_bytes = request_payload_bytes(proposed) + projection_delta
    targeted = targeted_requests.get()
    if targeted or same_projection:
        context.update(projected)
        current, sent_bytes = proposed, proposed_bytes
    else:
        current, budget = encode(context, prefix)
        sent_bytes = request_payload_bytes(current)
    scope = (
        "unscoped"
        if not selector.scope
        else "target_met"
        if sent_bytes <= target
        else "required_evidence_wider"
    )
    trace = {
        "build_policy": POLICY if targeted else "observe",
        "build_scope": scope,
        "build_target_bytes": target,
        "build_projected_bytes": proposed_bytes,
        "build_request_bytes": sent_bytes,
        "build_output_reserve_tokens": output,
        "build_prefix_bytes": prefix,
        "build_history_bytes": len(
            json.dumps(
                context["recent_tool_results"],
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode()
        ),
        "build_history_budget_bytes": budget,
        "build_prepare_ms": int((perf_counter() - prepare_started) * 1000),
        "build_turn": len(session.observations) + 1,
    }
    return replace(current, request_trace=(*request.request_trace, *trace.items()))


_NAVIGATION = re.compile(
    r"""\b(?:navigate|router\.(?:push|replace))\s*\(\s*["'](/[^"']*)["']"""
)


def _route_typechecks(
    before: BuildProject, after: BuildProject, profile: BuildRuntimeProfile
) -> list[int]:
    """Check new typed navigation targets with the application's provisioned tsc."""
    old = {f.path: f.content for f in before.files}
    paths = [
        f.path
        for f in after.files
        if f.path.endswith((".ts", ".tsx"))
        and old.get(f.path) != f.content
        and set(_NAVIGATION.findall(f.content))
        - set(_NAVIGATION.findall(old.get(f.path, "")))
    ]
    return [
        i
        for i, command in enumerate(profile.commands)
        if command.stage == "typecheck"
        and any(arg.rsplit("/", 1)[-1] in {"tsc", "tsc.js"} for arg in command.argv)
        and any(
            command.cwd == "." or path.startswith(command.cwd + "/") for path in paths
        )
    ]


async def _read_batch(
    project: BuildProject,
    reads: list[SourceRead],
    recent: list[dict],
    observed: dict,
    searches: tuple[SourceSearch, ...] = (),
    index: SourceIndex | None = None,
) -> None:
    """Reuse only requested lines still in the prompt for this exact file."""
    if not reads and not searches:
        return
    index = SourceIndex(project, index)
    snapshot = None
    visible = []
    for row in recent:
        for page in row["observations"].get("reads", []):
            path = page.get("path")
            if path not in index.files or page.get("partial_line"):
                continue
            if page.get("sha256"):
                if page["sha256"] != index.files[path].digest:
                    continue
            else:
                snapshot = snapshot or files_hash(project.files)
                if row["source_sha256"] != snapshot:
                    continue
            start = page["start_line"]
            visible.append(
                (
                    path,
                    start,
                    start + len(page["text"].splitlines()),
                    page["total_lines"],
                )
            )
    missing, reused = [], []
    for read in reads:
        if any(
            read.path == path
            and start <= read.start_line <= total
            and min(read.start_line + read.line_count, total + 1) <= end
            for path, start, end, total in visible
        ):
            reused.append(read.path)
        else:
            missing.append(read)
    pages = await inspect_batch(index, [*missing, *searches])
    observed["reads"] = pages[: len(missing)]
    observed["searches"] = pages[len(missing) :]
    if reused:
        observed["already_visible"] = reused


def _read_lines(page: dict, snapshot: str | None) -> set[tuple]:
    """Identify reads even when the agent shifts or splits the same ranges."""
    identity = (page["path"], page.get("sha256") or snapshot)
    return {
        (*identity, line, text)
        for line, text in enumerate(page["text"].splitlines(), page["start_line"])
    }


def _remember_delivered_reads(
    delivered: dict[int, set[tuple]], recent: list[dict], sequence: int
) -> None:
    """Track only complete lines left in the final, compacted model message."""
    cutoff = sequence - _READ_HISTORY_TURNS
    for number in list(delivered):
        if number < cutoff:
            del delivered[number]
    for row in recent:
        if row["sequence"] < cutoff:
            continue
        shown = delivered.setdefault(row["sequence"], set())
        for page in row["observations"].get("reads", []):
            if page.get("text") and not page.get("partial_line"):
                shown.update(_read_lines(page, row["source_sha256"]))


def _restored_read_lines(snapshot: str | None, payload: str) -> set[tuple]:
    """Use the smallest history window when a prior prompt was not retained."""
    compact = tool_context(payload, limit=_MIN_HISTORY_BYTES)
    lines = set()
    for page in json.loads(compact).get("reads", []):
        if page.get("text") and not page.get("partial_line"):
            lines.update(_read_lines(page, snapshot))
    return lines


def _repeated_batch(
    snapshot: str,
    observed: dict,
    prior: tuple[dict, ...],
    session: CodingSession,
    *,
    delivered: dict[int, set[tuple]] | None = None,
) -> bool:
    """Detect alternating batches of unchanged pages across repair attempts."""
    if any(observed.get(k) for k in ("patch", "draft", "searches", "evidence_reads")):
        return False
    if not observed.get("reads"):
        return bool(observed.get("already_visible"))
    wanted = [_read_lines(page, snapshot) for page in observed["reads"] if page["text"]]
    if not wanted:
        return False
    remaining = set().union(*wanted)
    for row in session.observations[-_READ_HISTORY_TURNS:]:
        remaining.difference_update(
            delivered.get(row.sequence, ())
            if delivered is not None
            else _restored_read_lines(row.source_sha256, row.observations_json)
        )
    for previous in reversed(prior):
        if not remaining:
            break
        remaining.difference_update(
            _restored_read_lines(
                previous["source_sha256"], previous["observations_json"]
            )
        )
    unseen = [lines for lines in wanted if not lines.isdisjoint(remaining)]
    # A single new page in a large batch must not restart inspection forever.
    # Return all fresh ranges and allow an edit before switching to focused repair.
    total = len(wanted) + len(observed.get("already_visible", []))
    return 5 * len(unseen) <= total or (total >= 4 and len(unseen) * 2 < total)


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


def _formatter_excerpt(project: BuildProject, error: str) -> dict | None:
    """Give the coder the exact rejected JSX or TS lines in the same turn."""
    match = re.search(
        r"Frontend formatting failed: (frontend/[\w./-]+\.[jt]sx?): "
        r"[^\n]*?\(([1-9]\d{0,7}):\d+\)\s*$",
        error,
    )
    if not match:
        return None
    path, line = match[1], int(match[2])
    if not any(file.path == path for file in project.files):
        return None
    page = read_source(
        project, SourceRead(path=path, start_line=max(1, line - 12), line_count=25)
    )
    if line <= page["total_lines"] and len(page["text"]) <= 6000:
        return page
    return None


def _lint_context(
    project: BuildProject | SourceIndex,
    executions: list[dict],
    preflight: tuple[str, ...] = (),
) -> dict:
    """Group current failures by exact file, sharing numbered edit anchors."""
    latest = {cmd["index"]: cmd for check in executions for cmd in check["commands"]}
    files = (
        project if isinstance(project, SourceIndex) else SourceIndex(project)
    ).files
    sites = lint_locations(list(preflight))
    commands = {}
    for index, command in latest.items():
        if command["exit_code"]:
            for path, numbers in command.get("lint_locations", {}).items():
                sites.setdefault(path, []).extend(numbers)
                commands.setdefault(path, []).append(index)
    snippets = {}
    budget = 6000
    # Give each affected file its error lines before filling nearby context.
    for delta in (0, -1, 1, -2, 2):
        for path, numbers in sites.items():
            if path not in files:
                continue
            file = files[path]
            for number in numbers:
                n = number + delta
                if not (1 <= number <= len(file.lines) and 1 <= n <= len(file.lines)):
                    continue
                if path not in snippets:
                    entry = {
                        "sha256": file.digest,
                        "commands": commands.get(path, []),
                        "lines": {},
                    }
                    cost = len(json.dumps({path: entry}).encode())
                    if cost >= budget:
                        continue
                    budget -= cost
                    snippets[path] = entry
                sample = snippets[path]["lines"]
                if n in sample:
                    continue
                line = file.lines[n - 1]
                cost = len(json.dumps({n: line}).encode())
                if cost <= budget:
                    sample[n] = line
                    budget -= cost
    for entry in snippets.values():
        entry["lines"] = dict(sorted(entry["lines"].items()))
    return snippets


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


def _record_write(
    session: CodingSession,
    path: Path | CodingJournal,
    project: BuildProject,
    turn: CodingTurn,
) -> None:
    """Persist a small write intent before saving source or launching checks."""
    session.pending_write = PendingSourceWrite(
        sequence=len(session.observations),
        action="draft" if turn.draft else "patch",
        project_sha256=hashlib.sha256(project.model_dump_json().encode()).hexdigest(),
    )
    (CodingJournal(path) if isinstance(path, Path) else path).save(session)


def _reconcile_write(session: CodingSession, project: BuildProject | None) -> None:
    """Recover only a confirmed write. No interrupted command earns a pass."""
    pending = session.pending_write
    session.pending_write = None
    if (
        not pending
        or not project
        or pending.sequence != len(session.observations)
        or pending.project_sha256
        != hashlib.sha256(project.model_dump_json().encode()).hexdigest()
    ):
        return
    session.observations.append(
        CodingObservation(
            sequence=pending.sequence,
            source_sha256=files_hash(project.files),
            decision="continue",
            observations_json=json.dumps(
                {
                    pending.action: "saved",
                    "interrupted": "Source saved. Recheck outstanding work.",
                }
            ),
            latency_ms=0,
        )
    )


async def _commit_source(
    commit: Callable[[BuildProject, dict | None], Awaitable[None] | None],
    project: BuildProject,
    observation: dict | None,
) -> None:
    """Join asynchronous checkpoint writes before advancing to the next tool."""
    pending = commit(project, observation)
    if pending is not None:
        await pending


def _working_prefix(
    original: AIRequest,
    evidence: dict[str, str | dict],
    target: int,
    recover_edits: bool,
) -> tuple[AIRequest, int]:
    """Prepare the chosen prefix and measure the alternate without retaining it."""

    def build(pages: dict[str, str | dict]) -> AIRequest:
        """Apply the same production projections to a request-local evidence store."""
        candidate = _coding_request(original, pages)
        if recover_edits:
            candidate = replace(
                candidate,
                system_instruction=candidate.system_instruction
                + "\n\n"
                + render_prompt("build/coding_tools_messages", "recover_edits"),
            )
        return _pack_coding_plan(
            candidate, target, pages if targeted_requests.get() else None
        )

    current = build(evidence)
    if targeted_requests.get():
        return current, 0
    with targeted_requests.set(True):
        proposed_bytes = request_payload_bytes(build({}))
    return current, proposed_bytes - request_payload_bytes(current)


def _session_identity(
    request: AIRequest,
    profile: BuildRuntimeProfile,
    workspace: CodingWorkspace,
    check_inputs_sha256: str | None = None,
) -> tuple[str, str]:
    """Bind the epoch and reusable checks to their execution inputs."""
    executor_sha = executor_identity()
    if targeted_requests.get():
        binding = check_inputs_sha256 or uuid4().hex
        executor_sha = hashlib.sha256(
            f"{POLICY}:{executor_sha}:{workspace.image_id}:{profile_hash(profile)}:{binding}".encode()
        ).hexdigest()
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
                "executor": executor_sha,
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()
    return epoch, epoch if targeted_requests.get() else executor_sha


async def _normalize_if_changed(
    project: BuildProject,
    normalized_sha: str | None,
    normalize: Callable[[BuildProject], Awaitable[BuildProject]],
    observed: dict,
    session: CodingSession,
    journal: CodingJournal,
    turn: CodingTurn,
    commit: Callable[[BuildProject, object | None], Awaitable[None]],
) -> tuple[BuildProject, str]:
    """Skip cold Docker formatting when current project bytes are unchanged."""
    current_sha = files_hash(project.files)
    if current_sha == normalized_sha:
        return project, current_sha
    try:
        normalized = await normalize(project)
    except ValueError as error:
        if excerpt := _formatter_excerpt(project, str(error)):
            observed["reads"] = [excerpt]
        raise
    new_sha = files_hash(normalized.files)
    if normalized != project:
        project = normalized
        if session.pending_write:
            await _disk_io(_record_write, session, journal, project, turn)
        await _commit_source(commit, project, None)
    return project, new_sha


def _next_turn_request(
    provider: AIProvider,
    request: AIRequest,
    session: CodingSession,
    progress: CodingProgress,
) -> AIRequest:
    """Use the coder's assessment only within this task and approved effort range."""
    if (
        gemini_config.GEMINI_BUILD_THINKING_LEVEL != "adaptive"
        or request.thinking_level == "high"
        or len(session.observations) <= session.progress_epoch_start
    ):
        return request
    previous = session.observations[-1]
    observed = json.loads(previous.observations_json or "{}")
    execution = observed.get("execution") or {}
    # A useful source read still counts against the no-edit stall budget.
    inspected = any(observed.get(k) for k in ("reads", "searches", "evidence_reads"))
    if (
        previous.next_step_complex
        or (progress.stalled and not inspected)
        or observed.get("repeated_inspection")
        or observed.get("tool_error")
        or execution.get("timed_out")
        or (
            progress.failing_commands
            and previous.next_step_complex is not False
            and not inspected
        )
    ):
        if request.thinking_level == "low":
            return replace(
                request, thinking_level=gemini_config.GEMINI_COMPLEX_THINKING_LEVEL
            )
        return request
    if previous.next_step_complex is False or inspected:
        return select_adaptive_request(
            provider, replace(request, thinking_level="low"), request
        )
    return request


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
    commit: Callable[[BuildProject, dict | None], Awaitable[None] | None],
    *,
    allowed_tasks: dict[str, set[str]],
    protected_paths: frozenset[str],
    recover_edits: bool = False,
    check_inputs_sha256: str | None = None,
    repair_turn_limit: int | None = None,
    prior_observations: tuple[dict, ...] = (),
    project_memory: list[TaskKnowledge] | None = None,
    dependencies: tuple[str, ...] = (),
    prepared_draft: asyncio.Task[BuildProject | None] | None = None,
    parallel_expand: Callable[[BuildProject], Awaitable[BuildProject | None]]
    | None = None,
) -> BuildProject:
    """Choose actions dynamically; finish only after real current-source checks."""
    journal = CodingJournal(journal_path)
    session = await asyncio.to_thread(journal.load)
    preparing = perf_counter()
    evidence: dict[str, str | dict] = {}
    selector = TurnEvidence(request, dependencies)
    output_tokens = request.max_output_tokens or 2048
    target_bytes = max(
        1, 3 * (settings.AIAE_BUILD_AGENT_CONTEXT_TOKENS - output_tokens)
    )
    request, projection_delta = _working_prefix(
        request, evidence, target_bytes, recover_edits
    )
    epoch, executor_sha = _session_identity(
        request, profile, workspace, check_inputs_sha256
    )
    if session.pending_write:
        _reconcile_write(session, project)
        await _disk_io(journal.save, session)
    if session.progress_epoch_sha256 != epoch:
        session.progress_epoch_sha256 = epoch
        session.progress_epoch_start = len(session.observations)
        await _disk_io(journal.save, session)
    inventory_base = None
    source_index = None
    preflight_sha = None
    preflight = ()
    reduced_request = None
    normalized_sha: str | None = None
    prefix_bytes = request_payload_bytes(request)
    catalog = [
        {"index": i, **c}
        for i, c in enumerate(public_commands(profile))
        if c["stage"] != "acceptance"
    ]
    checks_session = DeveloperChecks(profile)
    history = ToolHistory()
    # The newest observation is first delivered in the next request.
    delivered = {
        row.sequence: _restored_read_lines(row.source_sha256, row.observations_json)
        for row in session.observations[-_READ_HISTORY_TURNS:-1]
    }
    progress = CodingProgress(
        session, unchecked_limit=settings.AIAE_BUILD_AGENT_STALL_TURNS
    )
    required_commands = checks_session.required
    static_commands = {
        i
        for i, command in enumerate(profile.commands)
        if command.stage in {"lint", "typecheck"}
    }
    # Cap consecutive read-only turns so the agent batches reads and edits
    # sooner instead of spending 6 sequential LLM round-trips inspecting files.
    inspection_limit = max(2, min(3, settings.AIAE_BUILD_AGENT_STALL_TURNS // 2))
    scoped = any(source.category == "build_task_scope" for source in request.sources)
    if scoped:
        inspection_limit = min(inspection_limit, 3)
    request = _with_session_config(
        request,
        {
            "developer_commands": catalog,
            "diagnostic_executables": (
                profile.allowed_executables if profile.allow_project_commands else []
            ),
            "required_finish_commands": sorted(required_commands),
            "stall_limit": settings.AIAE_BUILD_AGENT_STALL_TURNS,
        },
    )
    prefix_bytes = request_payload_bytes(request)
    turn_history = AppendOnlyTurnHistory(prefix_messages=request.messages)
    truncation_retries = 0
    task_deadline = perf_counter() + settings.AIAE_BUILD_AGENT_SECONDS
    while True:
        remaining_task = task_deadline - perf_counter()
        if remaining_task <= 0:
            raise TimeoutError("Coding agent exceeded its task time budget.")
        async with asyncio.timeout(remaining_task):
            sequence = len(session.observations)
            if (
                repair_turn_limit is not None
                and sequence - session.progress_epoch_start >= repair_turn_limit
            ):
                raise CodingStalled(
                    "Reached the repair budget. Check saved edits or patch the source."
                )
            started = perf_counter()
            prepare_started = preparing or started
            preparing = None
            deadline = started + settings.AIAE_BUILD_AGENT_SECONDS
            stalled = progress.stalled
            source_sha = files_hash(project.files) if project else None
            _check_stall(
                session,
                source_sha,
                stalled,
                static_commands,
                settings.AIAE_BUILD_AGENT_STALL_TURNS,
            )
            streak = inspection_streak(session, source_sha)
            executions = (
                _source_executions(session, source_sha, executor_sha)
                if source_sha
                else []
            )
            source_index = SourceIndex(project, source_index) if project else None
            paths = source_index.inventory() if source_index else {}
            if inventory_base is None and paths:
                request, inventory_base = _inventory_base(request, paths)
                prefix_bytes = request_payload_bytes(request)
            latest_commands = _latest_command_outcomes(executions, required_commands)
            context = {
                "source_sha256": source_sha,
                "inventory": _inventory_update(inventory_base or {}, paths),
                "task_mappings": [
                    t.model_dump(exclude={"explanation"} if project_memory else set())
                    for t in project.tasks
                ]
                if project
                else [],
                "memory": session.memory,
                "successful_developer_commands": sorted(
                    index for index, code in latest_commands.items() if code == 0
                ),
                "turns_without_progress": stalled,
                "unchecked_edits": progress.unchecked,
            }
            if project and source_sha != preflight_sha:
                preflight = tuple(source_issues(project, profile)[:8])
                preflight_sha = source_sha
            if preflight:
                context["preflight_issues"] = preflight
            if source_index and (
                sites := _lint_context(source_index, executions, preflight)
            ):
                context["lint_sites"] = sites
            if repair_turn_limit is not None:
                context["repair_turns_remaining"] = repair_turn_limit - (
                    sequence - session.progress_epoch_start
                )
            if stalled >= 2:
                context["repair_guidance"] = (
                    "Compare the latest failed checks with the previous result. "
                    "Verify the first unmet prerequisite and try a different repair "
                    "strategy. Patch known static errors before repeating their checks."
                )
            repeated = (
                scoped
                and streak
                and json.loads(session.observations[-1].observations_json).get(
                    "repeated_inspection"
                )
            )
            remaining = (
                0
                if repeated
                else max(0, (1 if project is None else inspection_limit) - streak)
            )
            context["inspection_only_turns_remaining"] = remaining
            # Alternating successful commands must not buy unlimited inspection
            # of a previously verified task. Actual edits and finish still run
            # against fresh source, including their requested developer checks.
            baseline_checked = (
                scoped
                and not remaining
                and not session.edited
                and not session.pending_write
                and bool(context["successful_developer_commands"])
                and not progress.failing_commands
            )
            # A known failure on these bytes needs an edit. Allow new checks,
            # explicit diagnostics and finish, but don't let alternating failed
            # commands buy another batch of reads on the same source.
            measured_failures = (
                {index for index, code in latest_commands.items() if code}
                if scoped and not remaining
                else set()
            )
            if baseline_checked:
                context["inspection_guidance"] = (
                    "The selected checks passed on the inherited source. Apply the "
                    "first scoped edit now. Include essential reads and checks with "
                    "the edit, or explain a concrete blocker."
                )
            elif measured_failures:
                context["inspection_guidance"] = (
                    f"Checks {sorted(measured_failures)} failed on these bytes. "
                    "Apply a repair before repeating them with more reads. "
                    "You can still run a new check or a targeted diagnostic."
                )
            elif not remaining:
                context["inspection_guidance"] = (
                    "Use the gathered evidence to edit, run a targeted check, or "
                    "give a concrete blocker. Include any essential remaining "
                    "source reads with an edit or check."
                )
            if notes := relevant_notes(
                project_memory or [], project, set(dependencies)
            ):
                context["project_memory"] = notes
            if session.plan:
                context["plan"] = plan_progress(
                    session, project, context["successful_developer_commands"]
                )
            target = target_bytes
            reserve = output_tokens
            turn_base = request
            if (
                targeted_requests.get()
                and selector.scope
                and project
                and (preflight or any(latest_commands.values()))
            ):
                if reduced_request is None:
                    reduced_request = repair_prefix(request, evidence, target_bytes)
                turn_base = reduced_request
            turn_request = _next_turn_request(provider, turn_base, session, progress)
            if gemini_config.GEMINI_BUILD_THINKING_LEVEL == "adaptive":
                measured = execution_profile(provider, turn_request)
                if request.max_output_tokens is None and measured.output_tokens:
                    reserve = max(reserve, measured.output_tokens)
                # Only narrow optional history. Keep the approved inputs and
                # never increase the configured working target on a cache hit.
                target = max(
                    1,
                    min(
                        target,
                        int(
                            (measured.bytes_per_token or 3)
                            * (settings.AIAE_BUILD_AGENT_CONTEXT_TOKENS - reserve)
                        ),
                    ),
                )
            current = _measured_turn(
                turn_request,
                context,
                session,
                project,
                evidence,
                selector,
                target=target,
                prefix=prefix_bytes
                if turn_base is request
                else request_payload_bytes(turn_base),
                projection_delta=projection_delta,
                tokens=settings.AIAE_BUILD_AGENT_CONTEXT_TOKENS,
                output=reserve,
                history=history,
                restore=bool(scoped and not remaining),
                show_lines=bool(scoped and (streak or not remaining)),
                prepare_started=prepare_started,
            )
            current_msg = current.messages[-1]
            turn_history.maybe_compact(
                fixed_bytes=prefix_bytes
                if turn_base is request
                else request_payload_bytes(turn_base),
                context_tokens=settings.AIAE_BUILD_AGENT_CONTEXT_TOKENS,
                output_reserve_tokens=reserve,
                pending_user_bytes=len(current_msg.text.encode("utf-8")),
            )
            current = replace(
                current,
                messages=turn_history.render_messages(current_msg),
                request_trace=(
                    *current.request_trace,
                    *turn_history.metrics().items(),
                ),
            )
            last_reasoning_parts: tuple[tuple[str | None, bytes | None], ...] = ()

            def _capture_result(call_result: object) -> None:
                """Retain opaque provider reasoning signatures for turn continuity."""
                nonlocal last_reasoning_parts
                raw_parts = getattr(call_result, "reasoning_parts", ())
                if isinstance(raw_parts, tuple):
                    last_reasoning_parts = raw_parts

            model_started = perf_counter()
            try:
                seed = None
                if prepared_draft and project is None and not sequence:
                    seed = await prepared_draft
                    prepared_draft = None
                if seed is not None:
                    turn = CodingTurn(decision="continue", draft=seed)
                else:
                    turn = await generate_checked(
                        provider,
                        current,
                        lambda _: None,
                        editable_notes=frozenset({"handoff", "memory", "plan"}),
                        on_result=_capture_result,
                    )
            except StructuredResponseError as error:
                if (
                    error.diagnostics.get("category") != "truncated"
                    or truncation_retries >= 2
                ):
                    raise
                truncation_retries += 1
                used = error.output_token_count
                prior = execution_profile(provider, current)
                observed_size = (
                    f"The provider reported {used} output tokens. " if used else ""
                )
                if prior.output_tokens and (not used or prior.output_tokens < used):
                    observed_size += (
                        "Comparable complete turns used a median of "
                        f"{prior.output_tokens} output tokens. "
                    )
                observed = {
                    "tool_error": render_prompt(
                        "build/coding_tools_messages",
                        "smaller_turn",
                        observed_size=observed_size,
                    ),
                    "edit_attempted": True,
                }
                result = CodingObservation(
                    sequence=sequence,
                    source_sha256=files_hash(project.files) if project else None,
                    decision="continue",
                    observations_json=json.dumps(
                        observed, ensure_ascii=False, separators=(",", ":")
                    ),
                    latency_ms=int((perf_counter() - started) * 1000),
                    model_latency_ms=int((perf_counter() - model_started) * 1000),
                    rationale=(
                        "Retry with a smaller file batch after output truncation."
                    ),
                    executor_sha256=executor_sha,
                )
                session.pending_write = None
                session.observations.append(result)
                await _disk_io(journal.save, session)
                continue
            model_latency_ms = int((perf_counter() - model_started) * 1000)
            _remember_delivered_reads(
                delivered, context["recent_tool_results"], sequence
            )
            if turn.decision == "blocked":
                raise ConflictError("Coding agent blocked: " + turn.rationale)
            observed: dict = {}
            before = project
            try:
                check_advances = turn.commands and (
                    turn.decision == "finish"
                    or (
                        not baseline_checked
                        and (
                            not measured_failures
                            or set(turn.commands) - latest_commands.keys()
                        )
                    )
                )
                if (
                    not remaining
                    and (turn.reads or turn.searches or turn.evidence_reads)
                    and not (
                        turn.draft
                        or turn.patch
                        or turn.line_edits
                        or check_advances
                        or turn.diagnostics
                    )
                ):
                    observed["inspection_rejected"] = True
                    if baseline_checked or measured_failures:
                        raise ValueError(context["inspection_guidance"])
                    raise ValueError(
                        "Repeated inspection of unchanged source is exhausted; "
                        "patch, run a targeted check, or explain a concrete blocker."
                    )
                if turn.evidence_reads:
                    observed["evidence_reads"] = await inspect_batch(
                        evidence, turn.evidence_reads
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
                    normalized_sha = files_hash(project.files)
                    validate_files(project.files)
                    if parallel_expand is not None and all(
                        any(f.path.startswith(side + "/") for f in project.files)
                        for side in ("frontend", "backend")
                    ):
                        expanded = await parallel_expand(project)
                        if expanded is not None:
                            validate_files(expanded.files)
                            check_changed_python(expanded, project)
                            project = await normalize(expanded)
                            normalized_sha = files_hash(project.files)
                            validate_files(project.files)
                            observed["parallel_expanded"] = True
                    await _disk_io(_record_write, session, journal, project, turn)
                    await _commit_source(commit, project, None)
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
                    if (
                        not turn.commands
                        and not turn.diagnostics
                        and (checks := _route_typechecks(project, candidate, profile))
                    ):
                        turn = turn.model_copy(update={"commands": checks})
                        observed["route_typechecks"] = checks
                    project = candidate
                    await _disk_io(_record_write, session, journal, project, turn)
                    await _commit_source(commit, project, None)
                    observed["patch"] = "saved"
                    checks_session.batches.clear()
                    if (
                        not turn.commands
                        and not turn.diagnostics
                        and isinstance(normalize, FormatAhead)
                    ):
                        normalize.prefetch(project)
                if (
                    turn.decision == "continue"
                    and session.pending_write
                    and not turn.commands
                    and not turn.diagnostics
                    and required_commands
                    and progress.unchecked + 1 >= settings.AIAE_BUILD_AGENT_STALL_TURNS
                ):
                    # Request feedback without changing the acceptance gate.
                    indices = sorted(static_commands or required_commands)[:20]
                    turn = turn.model_copy(update={"commands": indices})
                    observed["progress_checks"] = indices
                if turn.decision == "finish" and project is not None:
                    turn = turn.model_copy(
                        update={
                            "commands": checks_session.finish_commands(
                                files_hash(project.files), turn.commands
                            )
                        }
                    )
                if turn.reads or turn.searches or turn.commands or turn.diagnostics:
                    if project is None:
                        raise ValueError(
                            "No source exists yet; create the first draft."
                        )
                    if turn.commands or turn.diagnostics:
                        # Checks may normalize source. Skip redundant formatter
                        # runs when these exact bytes were already normalized.
                        project, normalized_sha = await _normalize_if_changed(
                            project,
                            normalized_sha,
                            normalize,
                            observed,
                            session,
                            journal,
                            turn,
                            commit,
                        )
                    await _read_batch(
                        project,
                        turn.reads,
                        context["recent_tool_results"],
                        observed,
                        tuple(turn.searches),
                        source_index,
                    )
                if turn.commands or turn.diagnostics:
                    timeout = min(
                        settings.AIAE_BUILD_TIMEOUT_SECONDS,
                        max(0.01, deadline - perf_counter()),
                    )
                    observed.update(
                        await checks_session.run(
                            workspace, project, turn, timeout, sequence
                        )
                    )
                if (
                    project
                    and turn.reads
                    and "execution" not in observed
                    and _repeated_batch(
                        files_hash(project.files),
                        observed,
                        prior_observations,
                        session,
                        delivered=delivered,
                    )
                ):
                    observed["repeated_inspection"] = True
                    observed["guidance"] = (
                        "These ranges were already inspected. Patch the cited "
                        "files, check the result, or use next_start_line."
                    )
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
                    if not required_commands or missing or any(latest.values()):
                        raise ValueError(
                            "Finish requires successful developer checks on current "
                            "source; repair observed failures first. "
                            f"Missing command indices: {missing}."
                        )
                    observed["finish"] = "Independent acceptance remains required."
                    if turn.handoff:
                        observed["handoff"] = turn.handoff
            except ValueError as error:
                observed["tool_error"] = str(error)
                observed["edit_attempted"] = bool(
                    turn.draft or turn.patch or turn.line_edits
                )
                if isinstance(error, SourceAnchorMismatch):
                    observed["rejected_edit_paths"] = error.paths
            update_plan(session, turn.plan, before, project, observed)
            session.memory = turn.memory or session.memory
            execution = observed.get("execution", {})
            observed_sha = files_hash(project.files) if project else None
            progress_key = {
                "source": observed_sha,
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
                source_sha256=observed_sha,
                decision=turn.decision,
                observations_json=json.dumps(
                    observed, ensure_ascii=False, separators=(",", ":")
                ),
                latency_ms=int((perf_counter() - started) * 1000),
                model_latency_ms=model_latency_ms,
                rationale=turn.rationale,
                next_step_complex=turn.next_step_complex,
                progress_sha256=hashlib.sha256(
                    json.dumps(progress_key, sort_keys=True).encode()
                ).hexdigest(),
                executor_sha256=executor_sha,
            )
            session.pending_write = None
            session.observations.append(result)
            turn_history.append(
                sequence=sequence,
                assistant_text=summarize_assistant_turn(
                    turn.decision,
                    turn.rationale,
                    commands=turn.commands,
                    reads_count=len(turn.reads),
                    searches_count=len(turn.searches),
                    edited=bool(turn.draft or turn.patch or turn.line_edits),
                ),
                observation_text=result.observations_json[:1600],
                reasoning_parts=last_reasoning_parts,
                edited_paths=tuple(sorted(session.edited))[:12],
                passed_commands=tuple(
                    sorted(
                        c["index"]
                        for c in execution.get("commands", [])
                        if isinstance(c.get("index"), int) and c.get("exit_code") == 0
                    )
                ),
                failing_commands=tuple(
                    sorted(
                        c["index"]
                        for c in execution.get("commands", [])
                        if isinstance(c.get("index"), int) and c.get("exit_code")
                    )
                ),
                error_note=str(observed.get("tool_error") or ""),
            )
            progress.observe(result)
            await _disk_io(journal.save, session)
            if project is not None:
                await _commit_source(commit, project, result.model_dump())
            if observed.get("finish"):
                return project
            recent_keys = [
                o.progress_sha256 or (o.source_sha256, o.observations_json)
                for o in session.observations[
                    max(session.progress_epoch_start, len(session.observations) - 6) :
                ]
            ]
            if (len(recent_keys) >= 3 and len(set(recent_keys[-3:])) == 1) or (
                len(recent_keys) == 6
                and len(set(recent_keys[0::2])) == 1
                and len(set(recent_keys[1::2])) == 1
                and recent_keys[0] != recent_keys[1]
            ):
                raise CodingStalled(
                    "Coding agent repeated an unchanged action without progress."
                )
