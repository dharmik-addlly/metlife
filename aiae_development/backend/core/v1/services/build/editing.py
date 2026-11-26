"""Apply model-authored anchored repairs without regenerating unaffected source.

Every edit must identify one exact occurrence in an existing generated file. The host
assembles and validates the complete candidate. Protected verification stays immutable.
"""

from collections.abc import Callable
from dataclasses import replace
from difflib import SequenceMatcher
from pathlib import Path

from pydantic import Field

from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIProvider, AIRequest
from core.v1.services.build.model_generation import generate_checked
from core.v1.services.build.schemas import (
    BuildModel,
    BuildProject,
    ProjectFile,
    TaskImplementation,
)


class FileEdit(BuildModel):
    """Replace an unambiguous exact source anchor in one generated project file."""

    path: str
    old_text: str = Field(min_length=1, max_length=100_000)
    new_text: str = Field(max_length=100_000)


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


def apply_repair(
    project: BuildProject,
    repair: ProjectRepair,
    *,
    allowed_tasks: dict[str, set[str]] | None = None,
    protected_paths: frozenset[str] = frozenset(),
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
    for edit in repair.edits:
        if edit.path not in files:
            raise ValueError(f"Edit path does not exist: {edit.path}")
        file = files[edit.path]
        count = file.content.count(edit.old_text)
        if count != 1 or edit.old_text == edit.new_text:
            lines = file.content.splitlines()
            anchor_lines = edit.old_text.splitlines()
            match = SequenceMatcher(
                None, anchor_lines, lines, autojunk=False
            ).find_longest_match()
            start = max(0, match.b - match.a - 3)
            excerpt = "\n".join(lines[start : start + max(20, len(anchor_lines) + 6)])[
                :4000
            ]
            raise ValueError(
                f"Anchor occurs {count} times in {edit.path}; use one exact changed "
                "anchor from the current file, not source quoted in old diagnostics. "
                f"Current source region:\n{excerpt}"
            )
        files[edit.path] = file.model_copy(
            update={"content": file.content.replace(edit.old_text, edit.new_text, 1)}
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
    validate: Callable[[BuildProject], None],
    *,
    allowed_tasks: dict[str, set[str]] | None = None,
    protected_paths: frozenset[str] = frozenset(),
    repair_checkpoint: Path | None = None,
) -> BuildProject:
    """Let the model choose repairs; validate the assembled complete project."""
    from core.v1.services.build.verification_generation import prototype_context

    current = replace(
        prototype_context(request),
        response_schema=ProjectRepair,
        system_instruction=request.system_instruction
        + "\n\n"
        + load_agent_prompt(AgentPromptName.BUILD_REPAIR),
    )
    repair = await generate_checked(
        provider,
        current,
        lambda value: validate(
            apply_repair(
                project,
                value,
                allowed_tasks=allowed_tasks,
                protected_paths=protected_paths,
            )
        ),
        repair_checkpoint=repair_checkpoint,
    )
    return apply_repair(
        project, repair, allowed_tasks=allowed_tasks, protected_paths=protected_paths
    )
