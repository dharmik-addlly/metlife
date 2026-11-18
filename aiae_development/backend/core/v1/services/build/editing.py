"""Apply model-authored anchored repairs without regenerating unaffected source.

Every edit must identify one exact occurrence in an existing generated file. The host
assembles and validates the complete candidate. Protected verification stays immutable.
"""

from collections.abc import Callable
from dataclasses import replace
from difflib import get_close_matches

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
    delete_files: list[str] = Field(default_factory=list, max_length=80)
    rename_files: dict[str, str] = Field(default_factory=dict, max_length=80)
    tasks: list[TaskImplementation] | None = None
    limitations: list[str] | None = None


def apply_repair(project: BuildProject, repair: ProjectRepair) -> BuildProject:
    """Reject stale, ambiguous, missing and no-op edits before changing any bytes."""
    files = {file.path: file for file in project.files}
    if not (
        repair.edits
        or repair.new_files
        or repair.delete_files
        or repair.rename_files
        or repair.tasks is not None
        or repair.limitations is not None
    ):
        raise ValueError("Repair must change source or add a regression test.")
    for edit in repair.edits:
        if edit.path not in files:
            raise ValueError(f"Edit path does not exist: {edit.path}")
        file = files[edit.path]
        count = file.content.count(edit.old_text)
        if count != 1 or edit.old_text == edit.new_text:
            lines = file.content.splitlines()
            first = next(
                (line for line in edit.old_text.splitlines() if line.strip()), ""
            )
            matches = get_close_matches(first, lines, n=1, cutoff=0.5)
            start = lines.index(matches[0]) if matches else 0
            excerpt = "\n".join(lines[max(0, start - 1) : start + 14])[:1600]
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
    tasks = (
        repair.tasks
        if repair.tasks is not None
        else [
            task.model_copy(
                update={
                    "paths": [
                        repair.rename_files.get(path, path) for path in task.paths
                    ]
                }
            )
            for task in project.tasks
        ]
    )
    if any(not set(task.paths) <= files.keys() for task in tasks):
        raise ValueError(
            "Deleted files must be removed from task paths using updated task metadata."
        )
    return project.model_copy(
        update={
            "files": list(files.values()),
            "tasks": tasks,
            "limitations": repair.limitations
            if repair.limitations is not None
            else project.limitations,
        }
    )


async def repair_project(
    provider: AIProvider,
    request: AIRequest,
    project: BuildProject,
    validate: Callable[[BuildProject], None],
) -> BuildProject:
    """Let the model choose repairs; validate the assembled complete project."""
    current = replace(
        request,
        response_schema=ProjectRepair,
        system_instruction=request.system_instruction
        + "\n\n"
        + load_agent_prompt(AgentPromptName.BUILD_REPAIR),
    )
    repair = await generate_checked(
        provider, current, lambda value: validate(apply_repair(project, value))
    )
    return apply_repair(project, repair)
