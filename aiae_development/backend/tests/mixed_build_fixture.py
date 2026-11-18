"""Compose two real toolchains to exercise generic multi-component execution."""

from core.v1.services.build.schemas import BuildProject, VerificationSuite
from model.api.v1.build_runtime import BuildRuntimeProfile
from tests.native_build_fixture import (
    native_profile,
    native_project,
    native_verification,
)


def mixed_profile() -> BuildRuntimeProfile:
    """Keep component-specific tools, directories and reports in one runtime profile."""
    profiles = [native_profile("python"), native_profile("node")]
    commands = []
    required, globs = [], []
    for folder, profile in zip(("backend", "frontend"), profiles, strict=True):
        required.extend(folder + "/" + value for value in profile.required_files)
        globs.extend(folder + "/" + value for value in profile.developer_test_globs)
        for command in profile.commands:
            data = command.model_dump()
            data["cwd"] = folder
            data["argv"] = [
                argument.replace("${VERIFICATION}", "${VERIFICATION}/" + folder)
                .replace(
                    "${DEVELOPER_REPORT}", "/work/reports/developer-" + folder + ".xml"
                )
                .replace(
                    "${ACCEPTANCE_REPORT}",
                    "/work/reports/acceptance-" + folder + ".xml",
                )
                for argument in data["argv"]
            ]
            commands.append(data)
    commands.sort(key=lambda command: command["stage"] not in {"setup", "install"})
    return BuildRuntimeProfile(
        id="python-node",
        image=profiles[0].image,
        description="Mixed Python backend and Node frontend with separate tools "
        "and native test reports.",
        instructions="Use backend/ for Python and frontend/ for Node. Preserve "
        "component-specific manifests, setup, lint, build and tests. "
        + "\n".join(profile.instructions for profile in profiles),
        required_files=required,
        developer_test_globs=globs,
        commands=commands,
        environment={
            "PYTHONPATH": "${PROJECT}/backend",
            "NODE_PATH": "${PROJECT}/frontend/node_modules",
        },
        developer_reports=["developer-backend.xml", "developer-frontend.xml"],
        acceptance_reports=["acceptance-backend.xml", "acceptance-frontend.xml"],
        allow_project_commands=True,
        allowed_executables=sorted(
            {value for profile in profiles for value in profile.allowed_executables}
        ),
    )


def mixed_project() -> BuildProject:
    """Use independent source roots and exact task-to-component ownership."""
    project = native_project("python")
    files, tasks = [], []
    for index, (kind, folder) in enumerate(
        (("python", "backend"), ("node", "frontend")), 1
    ):
        component = native_project(kind)
        files.extend(
            file.model_copy(update={"path": folder + "/" + file.path})
            for file in component.files
        )
        task = component.tasks[0].model_copy(deep=True)
        task.task_id, task.requirement_ids = f"TASK-{index:03d}", [f"REQ-{index:03d}"]
        task.paths = [folder + "/" + path for path in task.paths]
        tasks.append(task)
    files.append(project.files[-1].model_copy(update={"path": "README.md"}))
    return project.model_copy(
        update={
            "title": "Mixed-stack toolchain fixture",
            "runtime_id": "python-node",
            "files": files,
            "tasks": tasks,
        }
    )


def mixed_verification() -> VerificationSuite:
    """Retain all frozen case identities across both native test reporters."""
    files, cases = [], []
    for index, (kind, folder) in enumerate(
        (("python", "backend"), ("node", "frontend")), 1
    ):
        suite = native_verification(kind)
        for file in suite.files:
            files.append(
                file.model_copy(
                    update={
                        "path": folder + "/" + file.path,
                        "content": file.content.replace(
                            "AIAE_PROJECT_DIR + '/src/",
                            "AIAE_PROJECT_DIR + '/frontend/src/",
                        ),
                    }
                )
            )
        for case in suite.cases:
            cases.append(
                case.model_copy(
                    update={
                        "test_id": f"TC-{len(cases) + 1:03d}",
                        "requirement_ids": [f"REQ-{index:03d}"],
                    }
                )
            )
    return VerificationSuite(
        contract="Two public component APIs and native tools", files=files, cases=cases
    )
