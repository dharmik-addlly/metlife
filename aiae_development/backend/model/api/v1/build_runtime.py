"""Describe operator-provisioned toolchains without hardcoding application languages.

Profiles contain only container commands and project conventions. The coding model
selects a profile ID; it cannot change images, networking or trusted command policy.
"""

from fnmatch import fnmatchcase
from pathlib import PurePosixPath
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class RuntimeCommand(BaseModel):
    """Run one tool directly inside the disposable project environment."""

    model_config = ConfigDict(extra="forbid")
    stage: Literal[
        "setup", "install", "lint", "typecheck", "build", "test", "acceptance"
    ]
    argv: list[str] = Field(min_length=1, max_length=80)
    cwd: str = "."

    @field_validator("cwd")
    @classmethod
    def safe_directory(cls, value: str) -> str:
        """Keep command working directories under the disposable project copy."""
        path = PurePosixPath(value)
        if path.is_absolute() or ".." in path.parts or "\\" in value:
            raise ValueError("Runtime cwd must be a project-relative directory.")
        return value


class ProjectEnvironmentPlan(BaseModel):
    """Let AI derive project commands and conventions without runtime privileges."""

    model_config = ConfigDict(extra="forbid")
    instructions: str = Field(min_length=20, max_length=30_000)
    required_files: list[str] = Field(min_length=1, max_length=40)
    developer_test_globs: list[str] = Field(min_length=1, max_length=20)
    developer_reports: list[str] = Field(default_factory=lambda: ["developer.xml"])
    acceptance_reports: list[str] = Field(default_factory=lambda: ["acceptance.xml"])
    commands: list[RuntimeCommand] = Field(min_length=4, max_length=40)
    environment: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def complete_pipeline(self) -> ProjectEnvironmentPlan:
        """Require standards, a build, developer tests and independent acceptance."""
        stages = {command.stage for command in self.commands}
        if not {"lint", "build", "test", "acceptance"} <= stages:
            raise ValueError(
                "Profile requires lint, build, test and acceptance commands."
            )
        seen_check = False
        for command in self.commands:
            if command.stage not in {"setup", "install"}:
                seen_check = True
            elif seen_check:
                raise ValueError("Setup/install commands must precede all checks.")
        for value in self.required_files + self.developer_test_globs:
            if PurePosixPath(value).is_absolute() or ".." in PurePosixPath(value).parts:
                raise ValueError("Profile paths must remain inside the project.")
        reports = self.developer_reports + self.acceptance_reports
        if (
            not self.developer_reports
            or not self.acceptance_reports
            or len(reports) != len(set(reports))
        ):
            raise ValueError(
                "Declare distinct nonempty developer and acceptance reports."
            )
        for value in reports:
            if (
                PurePosixPath(value).name != value
                or not value.endswith(".xml")
                or value.startswith(".")
            ):
                raise ValueError("Native report names must be plain XML filenames.")
        for command in self.commands:
            if command.stage in {"test", "acceptance"} and any(
                argument == report or argument.endswith("=" + report)
                for argument in command.argv
                for report in reports
            ):
                raise ValueError(
                    "Test report destinations must use ${DEVELOPER_REPORT}, "
                    "${ACCEPTANCE_REPORT} or ${WORK}/reports/<declared-name>. "
                    "Bare report filenames write outside the evidence directory."
                )
        return self


class BuildRuntimeProfile(ProjectEnvironmentPlan):
    """Provision available tools, immutable policy and a project-specific plan."""

    id: str = Field(pattern=r"^[a-z][a-z0-9-]{1,63}$")
    description: str = Field(min_length=10, max_length=4000)
    image: str = Field(min_length=1, max_length=300)
    controller: str = "python3"
    verification_batch_size: int = Field(default=0, ge=0, le=24)
    build_cpus: int = Field(
        default=1,
        ge=1,
        le=2,
        exclude_if=lambda value: value == 1,
        description="CPU ceiling for the project container during setup and checks.",
    )
    parallel_installs: bool = Field(
        default=False,
        exclude_if=lambda value: not value,
        description="Overlap independent installs across working directories.",
    )
    parallel_static_checks: bool = Field(
        default=False,
        exclude_if=lambda value: not value,
        description="Run static checks concurrently across directories.",
    )
    verification_file_globs: list[str] = Field(default_factory=list, max_length=40)
    backend_feature_versions: dict[str, str] = Field(
        default_factory=dict,
        max_length=80,
        description="Feature packages confirmed by the custom image operator.",
    )
    managed_files: dict[str, str] = Field(default_factory=dict, max_length=20)
    formatter_entrypoint: str | None = None
    platform_verification_capabilities: list[
        Literal[
            "git.source_policy",
            "git.development_only",
            "git.tests_required",
            "delivery.handover",
        ]
    ] = Field(default_factory=list, max_length=4)
    allow_project_commands: bool = False
    allowed_executables: list[str] = Field(default_factory=list)
    acceptance_filter_args: list[str] = Field(default_factory=list, max_length=8)
    acceptance_filter_joiner: str = Field(default=" or ", min_length=1, max_length=20)
    acceptance_server: list[str] = Field(default_factory=list, max_length=12)
    provisioning_sha256: str | None = None
    dependency_network: Literal["none", "bridge"] = "none"
    memory_mb: int = Field(default=1024, ge=256, le=8192)
    tmp_mb: int = Field(default=256, ge=64, le=2048)
    workspace_mb: int = Field(default=1024, ge=128, le=8192)
    pids: int = Field(default=128, ge=32, le=512)

    @model_validator(mode="after")
    def command_policy(self) -> BuildRuntimeProfile:
        """Constrain AI-selected tools to the operator-provisioned executable list."""
        if self.acceptance_server and (
            self.allow_project_commands
            or any(
                command.argv[:3] != ["/work/venv/bin/python", "-m", "pytest"]
                for command in self.commands
                if command.stage == "acceptance"
            )
        ):
            raise ValueError("Isolated HTTP acceptance requires fixed pytest commands.")
        for source in [
            *self.managed_files.values(),
            *([self.formatter_entrypoint] if self.formatter_entrypoint else []),
        ]:
            path = PurePosixPath(source)
            if not path.is_absolute() or ".." in path.parts or "\\" in source:
                raise ValueError(
                    "Image tool and seed paths must be absolute and bounded."
                )
        if self.allow_project_commands:
            if not self.allowed_executables:
                raise ValueError("Dynamic profiles require allowed_executables.")
            for command in self.commands:
                if not any(
                    fnmatchcase(command.argv[0], pattern)
                    for pattern in self.allowed_executables
                ):
                    raise ValueError(
                        "Command executable is not provisioned: " + command.argv[0]
                    )
        return self


class BuildRuntimeSelection(BaseModel):
    """Select an available environment from evidence or expose a missing toolchain."""

    model_config = ConfigDict(extra="forbid")
    profile_id: str | None
    rationale: str = Field(min_length=1)
    blockers: list[str]
    environment_plan: ProjectEnvironmentPlan | None = None
