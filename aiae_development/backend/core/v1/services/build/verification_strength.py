"""Execute model-designed negative controls without changing baseline source or QA.

Each bounded experiment runs the original acceptance suite against a disposable
mutant. Only an actual mapped assertion failure demonstrates fault sensitivity.
"""

import hashlib
from collections import Counter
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
    VerificationControlReview,
    VerificationExperiment,
    VerificationSuite,
)
from core.v1.services.build.validation import executor_identity, files_hash


class VerificationChallenge(BuildModel):
    """Describe one broken implementation and its expected failing cases."""

    title: str = Field(min_length=1)
    expected_test_ids: list[str] = Field(min_length=1)
    edits: list[FileEdit] = Field(min_length=1, max_length=3)


class VerificationChallenges(BuildModel):
    """Keep experiments bounded by operator policy rather than model preference."""

    experiments: list[VerificationChallenge] = Field(min_length=1, max_length=3)


def mutation_path(path: str) -> bool:
    """Scope control design to production source rather than unrelated test assets."""
    path = PurePosixPath(path)
    return not (
        any(p.lower() in {"tests", "test", "__tests__"} for p in path.parts)
        or path.suffix.lower()
        in {".json", ".toml", ".yaml", ".yml", ".xml", ".md", ".txt", ".lock"}
        or path.name.startswith(("test", "conftest", "pytest"))
        or path.name in {"prototype.html", "Dockerfile", "Makefile"}
        or ".test." in path.name
        or ".spec." in path.name
    )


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
    request = replace(
        request,
        sources=tuple(
            source
            for source in request.sources
            if source.category in {"requirement_baseline", "test_case_baseline"}
        ),
    )
    names = {case.test_id: case.test_name for case in suite.cases}
    name_counts = Counter(names.values())
    aliases = {name: key for key, name in names.items() if name_counts[name] == 1}
    source_json = project.model_copy(
        update={"files": [file for file in project.files if mutation_path(file.path)]}
    ).model_dump_json()
    digest = hashlib.sha256(
        (
            files_hash(project.files)
            + files_hash(suite.files)
            + load_agent_prompt(AgentPromptName.BUILD_SENSITIVITY)
            + load_agent_prompt(AgentPromptName.BUILD_SENSITIVITY_REVIEW)
            + str(count)
            + request.model
            + executor_identity()
            + str(getattr(runner, "image_id", ""))
            + (
                runner.profile.model_dump_json()
                if getattr(runner, "profile", None) is not None
                else ""
            )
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
            # Bind exact native-name aliases to existing immutable case identities.
            # Unknown or ambiguous names still fail; no case or result is invented.
            experiment.expected_test_ids = list(
                dict.fromkeys(
                    aliases.get(key, key) for key in experiment.expected_test_ids
                )
            )
            if not set(experiment.expected_test_ids) <= names.keys():
                raise ValueError(
                    "expected_test_ids must use TC identifiers, never function names "
                    "or REQ/SC identifiers. Exact allowed TC-to-test mapping: "
                    + str(names)
                )
            for edit in experiment.edits:
                if not mutation_path(edit.path):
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
                        + source_json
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
        control_reviews = []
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
            save_snapshot(attempt_root / f"design-{run_index}.json", experiment)
            save_snapshot(attempt_root / f"trial-{run_index}.json", check)
            detected = (
                not check.timed_out
                and check.errors == 0
                and check.skipped == 0
                and bool(selected_names & set(check.failed_test_names))
            )
            inconclusive = (
                check.timed_out
                or check.errors > 0
                or check.skipped > 0
                or check.tests_run == 0
                or (check.failures > 0 and not detected)
            )
            if not detected and not inconclusive and revision == 0:
                baseline_files = {file.path: file.content for file in project.files}
                mutant_files = {file.path: file.content for file in mutant.files}

                def validate_review(
                    value: VerificationControlReview,
                    baseline_files: dict[str, str] = baseline_files,
                    mutant_files: dict[str, str] = mutant_files,
                ) -> None:
                    """Require source evidence for an equivalent controlled fault."""
                    if value.verdict == "equivalent" and not value.evidence:
                        raise ValueError(
                            "Equivalence requires exact surviving source guards."
                        )
                    for item in value.evidence:
                        if item.quote not in baseline_files.get(
                            item.path, ""
                        ) or item.quote not in mutant_files.get(item.path, ""):
                            raise ValueError(
                                "Quote guards present in both baseline and mutant."
                            )

                control_review = await generate_checked(
                    provider,
                    replace(
                        request,
                        response_schema=VerificationControlReview,
                        system_instruction=load_agent_prompt(
                            AgentPromptName.BUILD_SENSITIVITY_REVIEW
                        ),
                        model=gemini_config.GEMINI_REVIEW_MODEL or request.model,
                        thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
                        messages=(
                            AIMessage(
                                role="user",
                                text="Baseline source:\n"
                                + source_json
                                + "\nProposed mutation:\n"
                                + experiment.model_dump_json()
                                + "\nMapped frozen assertions:\n"
                                + selected_suite.model_dump_json()
                                + "\nActual control result:\n"
                                + check.model_dump_json(),
                            ),
                        ),
                    ),
                    validate_review,
                )
                control_reviews.append(control_review)
                save_snapshot(attempt_root / "control-review.json", control_review)
                inconclusive = control_review.verdict == "equivalent"
            if detected or not inconclusive or revision == 1:
                break
            original_ids = set(experiment.expected_test_ids)

            def validate_redesign(
                value: VerificationChallenges, original_ids: set[str] = original_ids
            ) -> None:
                """Bind a redesigned fault to its original acceptance cases."""
                validate(value, 1)
                if set(value.experiments[0].expected_test_ids) != original_ids:
                    raise ValueError(
                        "Redesign must preserve the same original test IDs."
                    )

            revised = await generate_checked(
                provider,
                replace(
                    request,
                    response_schema=VerificationChallenges,
                    system_instruction=load_agent_prompt(
                        AgentPromptName.BUILD_SENSITIVITY
                    )
                    + "\nReturn exactly ONE corrected experiment. The previous design "
                    "was inconclusive or independently evidenced as equivalent. "
                    "Target the SAME original test IDs and behavioral obligation. "
                    "Use anchors from the original source. "
                    "Repair the fault design or mapping using actual diagnostics. "
                    "Keep source/tests intact and the mutant lint/build valid.",
                    messages=(
                        AIMessage(
                            role="user",
                            text="Baseline source:\n"
                            + source_json
                            + "\nFrozen suite:\n"
                            + suite.model_dump_json()
                            + "\nPrevious design:\n"
                            + experiment.model_dump_json()
                            + "\nActual negative-control outcome:\n"
                            + check.model_dump_json()
                            + "\nIndependent equivalence review, if available:\n"
                            + (
                                control_reviews[-1].model_dump_json()
                                if control_reviews
                                else "None"
                            ),
                        ),
                    ),
                ),
                validate_redesign,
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
            control_reviews=control_reviews,
        )
        save_snapshot(path, result)
        results.append(result)
    return results
