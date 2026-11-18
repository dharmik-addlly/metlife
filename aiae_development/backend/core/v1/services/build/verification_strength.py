"""Execute model-designed negative controls without changing baseline source or QA.

Each bounded experiment runs the original acceptance suite against a disposable
mutant. Only an actual mapped assertion failure demonstrates fault sensitivity.
"""

import hashlib
from dataclasses import replace
from pathlib import Path, PurePosixPath

from pydantic import Field

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.editing import FileEdit, ProjectRepair, apply_repair
from core.v1.services.build.model_generation import generate_checked
from core.v1.services.build.runner import DockerBuildRunner
from core.v1.services.build.schemas import (
    BuildModel,
    BuildProject,
    VerificationExperiment,
    VerificationSuite,
)
from core.v1.services.build.validation import files_hash


class VerificationChallenge(BuildModel):
    """Describe one broken implementation and its expected failing cases."""

    title: str = Field(min_length=1)
    expected_test_ids: list[str] = Field(min_length=1)
    edits: list[FileEdit] = Field(min_length=1, max_length=3)


class VerificationChallenges(BuildModel):
    """Keep experiments bounded by operator policy rather than model preference."""

    experiments: list[VerificationChallenge] = Field(min_length=1, max_length=3)


async def assess_verification(
    provider: AIProvider,
    request: AIRequest,
    project: BuildProject,
    suite: VerificationSuite,
    runner: DockerBuildRunner,
    workspace: Path,
    count: int,
) -> list[VerificationExperiment]:
    """Require actual mapped assertion failures; crashes never establish sensitivity."""
    names = {case.test_id: case.test_name for case in suite.cases}
    digest = hashlib.sha256(
        (
            files_hash(project.files)
            + files_hash(suite.files)
            + load_agent_prompt(AgentPromptName.BUILD_SENSITIVITY)
            + str(count)
            + request.model
        ).encode()
    ).hexdigest()
    folder = workspace / ("sensitivity-" + digest)
    folder.mkdir(parents=True, exist_ok=True)
    plan_path = folder / "plan.json"

    def validate(plan: VerificationChallenges, expected_count: int = count) -> None:
        """Constrain experiments to original cases and existing production code."""
        if len(plan.experiments) != expected_count:
            raise ValueError(f"Return exactly {expected_count} bounded experiments.")
        for experiment in plan.experiments:
            if not set(experiment.expected_test_ids) <= names.keys():
                raise ValueError(
                    "expected_test_ids must use TC identifiers, never function names "
                    "or REQ/SC identifiers. Exact allowed TC-to-test mapping: "
                    + str(names)
                )
            for edit in experiment.edits:
                path = PurePosixPath(edit.path)
                if (
                    any(p.lower() in {"tests", "test", "__tests__"} for p in path.parts)
                    or path.suffix.lower()
                    in {
                        ".json",
                        ".toml",
                        ".yaml",
                        ".yml",
                        ".xml",
                        ".md",
                        ".txt",
                        ".lock",
                    }
                    or path.name.startswith(("test", "conftest", "pytest"))
                    or path.name in {"prototype.html", "Dockerfile", "Makefile"}
                    or ".test." in path.name
                    or ".spec." in path.name
                ):
                    raise ValueError("Mutate implementation code, not tests or assets.")
            mutant = apply_repair(project, ProjectRepair(edits=experiment.edits))
            for file in mutant.files:
                if file.path.endswith(".py"):
                    compile(file.content, file.path, "exec")

    if plan_path.is_file():
        plan = VerificationChallenges.model_validate_json(plan_path.read_text())
        validate(plan)
    else:
        plan = await generate_checked(
            provider,
            replace(
                request,
                response_schema=VerificationChallenges,
                system_instruction=load_agent_prompt(AgentPromptName.BUILD_SENSITIVITY),
                model=gemini_config.GEMINI_REVIEW_MODEL or request.model,
                thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
                messages=(
                    AIMessage(
                        role="user",
                        text=f"Create exactly {count} experiments. "
                        "expected_test_ids must use keys in this exact mapping: "
                        + str(names)
                        + "\nCurrent source:\n"
                        + project.model_dump_json()
                        + "\nFrozen suite:\n"
                        + suite.model_dump_json(),
                    ),
                ),
            ),
            validate,
        )
        save_snapshot(plan_path, plan)
    results = []
    for index, experiment in enumerate(plan.experiments):
        path = folder / f"result-{index}.json"
        if path.is_file():
            results.append(VerificationExperiment.model_validate_json(path.read_text()))
            continue
        attempt_root = folder / f"probe-{index}"
        attempt_root.mkdir(exist_ok=True)
        trials = []
        for revision in range(2):
            mutant = apply_repair(project, ProjectRepair(edits=experiment.edits))
            selected_names = {names[key] for key in experiment.expected_test_ids}
            all_names = set(names.values())
            selected_files = [
                file
                for file in suite.files
                if any(name in file.content for name in selected_names)
                or not any(name in file.content for name in all_names)
            ]
            selected_suite = suite.model_copy(
                update={
                    "files": selected_files,
                    "cases": [
                        case
                        for case in suite.cases
                        if case.test_id in experiment.expected_test_ids
                    ],
                }
            )
            run_index = (
                max(
                    (
                        int(p.name.removeprefix("attempt-"))
                        for p in attempt_root.glob("attempt-*")
                        if p.name.removeprefix("attempt-").isdigit()
                    ),
                    default=-1,
                )
                + 1
            )
            check = await runner.check(
                mutant, selected_suite, attempt_root, run_index, negative_control=True
            )
            trials.append(check)
            save_snapshot(attempt_root / f"trial-{run_index}.json", check)
            detected = not check.timed_out and bool(
                selected_names & set(check.failed_test_names)
            )
            inconclusive = (
                check.timed_out
                or check.errors > 0
                or check.tests_run == 0
                or (check.failures > 0 and not detected)
            )
            if detected or not inconclusive or revision == 1:
                break
            revised = await generate_checked(
                provider,
                replace(
                    request,
                    response_schema=VerificationChallenges,
                    system_instruction=load_agent_prompt(
                        AgentPromptName.BUILD_SENSITIVITY
                    )
                    + "\nReturn exactly ONE corrected experiment. The previous design "
                    "was inconclusive. Use anchors from the original source. "
                    "Repair the fault design or mapping using actual diagnostics. "
                    "Keep source/tests intact and the mutant lint/build valid.",
                    messages=(
                        AIMessage(
                            role="user",
                            text="Baseline source:\n"
                            + project.model_dump_json()
                            + "\nFrozen suite:\n"
                            + suite.model_dump_json()
                            + "\nPrevious design:\n"
                            + experiment.model_dump_json()
                            + "\nActual negative-control outcome:\n"
                            + check.model_dump_json(),
                        ),
                    ),
                ),
                lambda value: validate(value, 1),
            )
            experiment = revised.experiments[0]
            plan.experiments[index] = experiment
            save_snapshot(plan_path, plan)
        result = VerificationExperiment(
            title=experiment.title,
            expected_test_ids=experiment.expected_test_ids,
            mutant=mutant,
            check=check,
            detected=detected,
            verification_files=[file.path for file in selected_files],
            trials=trials,
        )
        save_snapshot(path, result)
        results.append(result)
    return results
