"""Apply model-authored anchored repairs without regenerating unaffected source.

Every edit must match its declared occurrence count (one by default). The host
assembles and validates the complete candidate. Protected verification stays immutable.
"""

import hashlib
import json
from collections.abc import Awaitable, Callable
from dataclasses import replace
from difflib import SequenceMatcher
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import Field

from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.build.schemas import (
    BuildModel,
    BuildProject,
    ProjectFile,
    TaskImplementation,
)
from core.v1.services.build.structured_generation import generate_checked
from utils.v1.errors import ProviderUnavailableError

if TYPE_CHECKING:
    from core.v1.services.build.coding_contracts import SourceLineEdit


class SourceAnchorMismatch(ValueError):
    """An edit did not match the source snapshot it tried to change."""

    def __init__(
        self,
        message: str,
        paths: tuple[str, ...],
        failed_edit: tuple[int, ProjectFile] | None = None,
    ) -> None:
        """Retain the affected paths for coding recovery."""
        super().__init__(message)
        self.paths = paths
        self.failed_edit = failed_edit


class FileEdit(BuildModel):
    """Replace an unambiguous exact source anchor in one generated project file."""

    path: str
    old_text: str = Field(min_length=1, max_length=100_000)
    new_text: str = Field(max_length=100_000)
    expected_occurrences: int = Field(
        default=1,
        ge=1,
        le=1000,
        description=(
            "Exact observed match count. Use counts above one only for intentional "
            "repeated literal edits; the host rejects any mismatch."
        ),
    )


class ProjectRepair(BuildModel):
    """Carry only changed text and new source files, never protected test files."""

    edits: list[FileEdit] = Field(default_factory=list, max_length=80)
    new_files: list[ProjectFile] = Field(default_factory=list, max_length=80)
    replace_files: list[ProjectFile] = Field(default_factory=list, max_length=80)
    delete_files: list[str] = Field(default_factory=list, max_length=80)
    rename_files: dict[str, str] = Field(default_factory=dict, max_length=80)
    file_modes: dict[str, bool] = Field(default_factory=dict, max_length=80)
    tasks: list[TaskImplementation] | None = Field(
        default=None,
        description=(
            "Updates for existing task IDs. Paths are additive; existing links "
            "remain until their file is deleted or renamed. "
            "Unmentioned tasks are preserved."
        ),
    )
    limitations: list[str] | None = None


class FeaturePatch(ProjectRepair):
    """Implement a new task on the inherited application with its source links."""

    tasks: list[TaskImplementation] = Field(
        min_length=1,
        description=(
            "Include every newly assigned task, with the approved requirement IDs. "
            "Link only implemented paths present after this patch. Include new "
            "source and developer test files in new_files in the same response."
        ),
    )


class DiagnosedSourceEdits(BuildModel):
    """Return exact textual edits to existing files implicated by a failed check."""

    edits: list[FileEdit] = Field(min_length=1)


def apply_repair(
    project: BuildProject,
    repair: ProjectRepair,
    *,
    allowed_tasks: dict[str, set[str]] | None = None,
    protected_paths: frozenset[str] = frozenset(),
    resolved_line: tuple[int, SourceLineEdit] | None = None,
) -> BuildProject:
    """Reject stale, ambiguous, missing and no-op edits before changing any bytes."""
    files = {file.path: file for file in project.files}
    touched = (
        {edit.path for edit in repair.edits}
        | {file.path for file in repair.new_files}
        | {file.path for file in repair.replace_files}
        | set(repair.delete_files)
        | set(repair.rename_files)
        | set(repair.rename_files.values())
        | set(repair.file_modes)
    )
    if touched & protected_paths:
        raise ValueError(
            "Runtime manifests and lockfiles are host-managed and cannot be edited."
        )
    if not (
        repair.edits
        or repair.new_files
        or repair.replace_files
        or repair.delete_files
        or repair.rename_files
        or repair.file_modes
        or repair.tasks is not None
        or repair.limitations is not None
    ):
        raise ValueError("Repair must change source or add a regression test.")
    # Report independent path defects together so one model correction can fix them.
    replacement_paths = [file.path for file in repair.replace_files]
    edited_paths = {edit.path for edit in repair.edits}
    issues = [
        f"Replace requires an existing path: {path}; use new_files if absent."
        for path in replacement_paths
        if path not in files
    ]
    issues.extend(
        f"New file already exists: {file.path}; use replace_files or an anchored edit."
        for file in repair.new_files
        if file.path in files
    )
    issues.extend(
        f"Replace overlaps another edit or replacement: {path}"
        for path in set(replacement_paths)
        if replacement_paths.count(path) > 1 or path in edited_paths
    )
    anticipated = (
        (
            set(files)
            | {file.path for file in repair.new_files}
            | set(repair.rename_files.values())
        )
        - set(repair.rename_files)
        - set(repair.delete_files)
    )
    for task in repair.tasks or []:
        absent = sorted(
            {
                repair.rename_files.get(path, path)
                for path in task.paths
                if path not in repair.delete_files
            }
            - anticipated
        )
        if absent:
            issues.append(f"Task {task.task_id} links absent source files: {absent}")
    if issues:
        raise ValueError("\n".join(issues))
    anchor_errors: dict[str, str] = {}
    failed_edit = None
    for index, edit in enumerate(repair.edits):
        if edit.path in anchor_errors:
            # Later anchors in this file may depend on the rejected edit.
            continue
        if edit.path not in files:
            anchor_errors[edit.path] = f"Edit path does not exist: {edit.path}"
            continue
        file = files[edit.path]
        if resolved_line is not None and index == resolved_line[0]:
            from core.v1.services.build.coding_tools import replace_source_lines

            line_edit = resolved_line[1]
            if line_edit.path != edit.path:
                raise ValueError(
                    "Line correction must target the rejected edit's file."
                )
            files[edit.path] = replace_source_lines(
                project.model_copy(update={"files": [file]}), [line_edit]
            )[0]
            continue
        count = file.content.count(edit.old_text)
        if count != edit.expected_occurrences:
            if edit.expected_occurrences == 1:
                failed_edit = (index, file)
            lines = file.content.splitlines()
            anchor_lines = edit.old_text.splitlines()
            match = SequenceMatcher(
                None, anchor_lines, lines, autojunk=False
            ).find_longest_match()
            start = max(0, match.b - match.a - 3)
            excerpt = "\n".join(lines[start : start + max(20, len(anchor_lines) + 6)])[
                :4000
            ]
            anchor_errors[edit.path] = (
                f"Anchor occurs {count} times in {edit.path}; expected "
                f"{edit.expected_occurrences}. Use an exact current anchor or declare "
                "the observed expected_occurrences for an intentional repeated edit. "
                "Do not copy stale source from old diagnostics. "
                f"Current source region:\n{excerpt}"
            )
            continue
        files[edit.path] = file.model_copy(
            update={
                "content": file.content.replace(
                    edit.old_text, edit.new_text, edit.expected_occurrences
                )
            }
        )
    if anchor_errors:
        if len(anchor_errors) == 1:
            raise SourceAnchorMismatch(
                next(iter(anchor_errors.values())), tuple(anchor_errors), failed_edit
            )
        raise SourceAnchorMismatch(
            "Independent anchor failures (no changes committed):\n"
            + "\n".join(error.split(". Use ")[0] for error in anchor_errors.values())
            + "\nInspect each current file and repair its anchors. "
            "Subsequent edits in a rejected file were not validated.\n"
            + "\n".join(error[:1200] for error in list(anchor_errors.values())[:3]),
            tuple(anchor_errors),
        )
    for file in repair.new_files:
        if file.path in files:
            raise ValueError(f"New file already exists: {file.path}")
        files[file.path] = file
    replaced = set()
    for file in repair.replace_files:
        if (
            file.path not in {item.path for item in project.files}
            or file.path in replaced
            or any(edit.path == file.path for edit in repair.edits)
        ):
            raise ValueError(
                "Replace an existing file once, without overlapping edits."
            )
        files[file.path] = file
        replaced.add(file.path)
    for old, new in repair.rename_files.items():
        if old not in files or new in files:
            raise ValueError(
                f"Rename requires an existing source and absent destination: {old}"
            )
        files[new] = ProjectFile(
            path=new, content=files[old].content, executable=files[old].executable
        )
        del files[old]
    for path in repair.delete_files:
        if path not in files:
            raise ValueError(f"Delete path does not exist: {path}")
        del files[path]
    for path, executable in repair.file_modes.items():
        if path not in files:
            raise ValueError(f"File mode path does not exist: {path}")
        files[path] = files[path].model_copy(update={"executable": executable})
    original_tasks = {task.task_id: task for task in project.tasks}
    owners = allowed_tasks or {
        key: set(task.requirement_ids) for key, task in original_tasks.items()
    }
    updates = {task.task_id: task for task in repair.tasks or []}
    if (
        len(updates) != len(repair.tasks or [])
        or not updates.keys() <= owners.keys()
        or any(
            set(task.requirement_ids) != owners[key] for key, task in updates.items()
        )
    ):
        raise ValueError(
            "Task updates must preserve unique existing IDs and requirement ownership."
        )
    tasks = [
        task.model_copy(
            update={
                "paths": list(
                    dict.fromkeys(
                        [
                            *[
                                repair.rename_files.get(path, path)
                                for path in original_tasks[task.task_id].paths
                                if repair.rename_files.get(path, path) in files
                            ],
                            *[
                                repair.rename_files.get(path, path)
                                for path in task.paths
                                if path not in repair.delete_files
                            ],
                        ]
                    )
                )
            }
        )
        for task in (updates.get(task.task_id, task) for task in project.tasks)
    ]
    tasks.extend(task for key, task in updates.items() if key not in original_tasks)
    if any(not task.paths for task in tasks):
        raise ValueError("Each task requires a retained or replacement source path.")
    missing = {
        task.task_id: sorted(set(task.paths) - files.keys())
        for task in tasks
        if not set(task.paths) <= files.keys()
    }
    if missing:
        raise ValueError(
            f"Task links reference absent source files: {missing}. Create the required "
            "files or update task paths to actual retained/renamed files."
        )
    result = project.model_copy(
        update={
            "files": list(files.values()),
            "tasks": tasks,
            "limitations": repair.limitations
            if repair.limitations is not None
            else project.limitations,
        }
    )
    if result == project:
        raise ValueError("Repair must change source or task metadata; no-op rejected.")
    return result


async def repair_project(
    provider: AIProvider,
    request: AIRequest,
    project: BuildProject,
    validate: Callable[[BuildProject], Awaitable[None] | None],
    *,
    allowed_tasks: dict[str, set[str]] | None = None,
    protected_paths: frozenset[str] = frozenset(),
    repair_checkpoint: Path | None = None,
    selected_cases: set[str] | None = None,
) -> BuildProject:
    """Let the model choose repairs; validate the assembled complete project."""
    from core.v1.services.build.coding_contracts import SourceLineEdit
    from core.v1.services.build.prompt_context import (
        prototype_context,
        repair_context,
        stable_build_prefix,
        verification_context,
    )

    def assemble(
        repair: ProjectRepair, line: tuple[int, SourceLineEdit] | None = None
    ) -> BuildProject:
        """Apply all operations atomically, in their original order and ownership."""
        return apply_repair(
            project,
            repair,
            allowed_tasks=allowed_tasks,
            protected_paths=protected_paths,
            resolved_line=line,
        )

    async def recover_saved_anchor() -> BuildProject | None:
        """Resume only a repeated exact-anchor failure in the saved project proposal."""
        if repair_checkpoint is None:
            return None
        try:
            saved = json.loads(repair_checkpoint.read_text())
            corrections = saved["corrections"]
            if not isinstance(corrections, list) or len(corrections) < 2:
                return None
            proposal = ProjectRepair.model_validate(saved["candidate"])
            assemble(proposal)
        except SourceAnchorMismatch as error:
            if not error.failed_edit or corrections.count(str(error)) < 2:
                return None
            index, file = error.failed_edit
        except OSError, KeyError, ValueError:
            return None
        else:
            return None
        fingerprint = hashlib.sha256(
            (project.model_dump_json() + "\n" + proposal.model_dump_json()).encode()
        ).hexdigest()
        scoped = replace(
            request,
            sources=(),
            response_schema=SourceLineEdit,
            thinking_level="low",
            system_instruction=render_prompt(
                "build/drafting_messages", "recover_saved_anchor"
            ),
            messages=(
                AIMessage(
                    role="user",
                    text=json.dumps(
                        {
                            "proposed_edit": proposal.edits[index].model_dump(),
                            "sha256": hashlib.sha256(file.content.encode()).hexdigest(),
                            "source": "\n".join(
                                f"{n}: {text}"
                                for n, text in enumerate(
                                    file.content.splitlines(), start=1
                                )
                            ),
                        },
                        ensure_ascii=False,
                    ),
                ),
            ),
        )
        line = await generate_checked(
            provider,
            scoped,
            lambda value: validate(assemble(proposal, (index, value))),
            repair_checkpoint=repair_checkpoint.with_suffix(
                f".line-{fingerprint}.json"
            ),
        )
        revised = assemble(proposal, (index, line))
        repair_checkpoint.unlink(missing_ok=True)
        return revised

    if (revised := await recover_saved_anchor()) is not None:
        return revised
    new_tasks = {}
    if selected_cases:
        context = verification_context(
            request, selected_cases, include_visual_reference=True
        )
        existing = {task.task_id for task in project.tasks}
        new_tasks = {
            key: sorted(requirements)
            for key, requirements in (allowed_tasks or {}).items()
            if key not in existing
        }
        if new_tasks:
            context = replace(
                context,
                messages=(
                    *context.messages,
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "build/drafting_messages",
                            "feature_ownership",
                            assignments=json.dumps(new_tasks, sort_keys=True),
                        ),
                    ),
                ),
            )
    elif any(s.category == "build_task_scope" for s in request.sources):
        # The controller supplies the active task and frozen contract in the
        # instructions. Retain the exact approved plan, scope the remaining
        # evidence to active cases and avoid resending superseded designs.
        context = stable_build_prefix(repair_context(request))
    else:
        context = prototype_context(request, include_visual_reference=True)
    current = replace(
        context,
        response_schema=FeaturePatch if new_tasks else ProjectRepair,
        # Leave the response budget for executable edits, not reasoning tokens.
        thinking_level="low",
        system_instruction=request.system_instruction
        + "\n\n"
        + load_agent_prompt(AgentPromptName.BUILD_REPAIR),
    )
    try:
        repair = await generate_checked(
            provider,
            current,
            lambda value: validate(assemble(value)),
            repair_checkpoint=repair_checkpoint,
            resume_source_repair=True,
        )
    except ProviderUnavailableError as error:
        if (
            isinstance(error.__cause__, SourceAnchorMismatch)
            and (revised := await recover_saved_anchor()) is not None
        ):
            return revised
        raise
    return assemble(repair)


async def repair_diagnosed_source(
    provider: AIProvider,
    request: AIRequest,
    project: BuildProject,
    paths: set[str],
    validate: Callable[[BuildProject], Awaitable[None] | None],
    *,
    allowed_tasks: dict[str, set[str]],
    protected_paths: frozenset[str],
    repair_checkpoint: Path | None = None,
    repair_cases: set[str] | None = None,
) -> BuildProject:
    """Apply a focused fallback repair to files named by the checked diagnosis."""
    from core.v1.services.build.prompt_context import (
        repair_context,
        stable_build_prefix,
    )

    selected = [file for file in project.files if file.path in paths]
    if (
        not paths
        or paths & protected_paths
        or {file.path for file in selected} != paths
    ):
        raise ValueError("Diagnosed edits require existing, editable source files.")
    current = repair_context(request, repair_cases=repair_cases)
    scoped_task = any(s.category == "build_task_scope" for s in current.sources)
    current = replace(
        current,
        sources=tuple(
            source
            for source in current.sources
            if not scoped_task or source.category != "implementation_plan"
        ),
        response_schema=DiagnosedSourceEdits,
        thinking_level="low",
        messages=(
            *current.messages,
            AIMessage(
                role="user",
                text=render_prompt(
                    "build/drafting_messages",
                    "repair_diagnosed_source",
                    files=json.dumps(
                        [file.model_dump() for file in selected], ensure_ascii=False
                    ),
                ),
            ),
        ),
    )

    def assemble(value: DiagnosedSourceEdits) -> BuildProject:
        """Bind every proposed change to the named files of the complete candidate."""
        if any(edit.path not in paths for edit in value.edits):
            raise ValueError("An edit targets a path outside the supplied diagnosis.")
        return apply_repair(
            project,
            ProjectRepair(edits=value.edits),
            allowed_tasks=allowed_tasks,
            protected_paths=protected_paths,
        )

    edits = await generate_checked(
        provider,
        stable_build_prefix(current) if scoped_task else current,
        lambda value: validate(assemble(value)),
        repair_checkpoint=repair_checkpoint,
        regenerate_on_repeat=True,
    )
    return assemble(edits)
