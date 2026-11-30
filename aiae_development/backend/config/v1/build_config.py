"""Execution limits for application builds in disposable Docker containers."""

from pathlib import Path

from pydantic import Field, model_validator

from config.v1 import BaseSettingsWrapper
from model.api.v1.build_runtime import BuildRuntimeProfile


class BuildConfig(BaseSettingsWrapper):
    """Keep execution policy outside generated projects and model instructions."""

    AIAE_BUILD_PARALLEL_TASKS: int = Field(default=3, ge=1, le=8)
    AIAE_BUILD_ENABLED: bool = False
    AIAE_BUILD_TASK_EXECUTION_ENABLED: bool = True
    AIAE_BUILD_TASK_DELIVERY_REQUIRED: bool = True
    AIAE_BUILD_AGENT_ENABLED: bool = True
    AIAE_BUILD_AGENT_TURNS: int = Field(default=16, ge=2, le=64)
    AIAE_BUILD_AGENT_SECONDS: int = Field(default=600, ge=30, le=1800)
    AIAE_BUILD_AGENT_WINDOWS: int = Field(default=3, ge=1, le=8)
    AIAE_BUILD_BUILTIN_RUNTIME_ENABLED: bool = False
    AIAE_BUILD_ROOT: Path = Path(__file__).resolve().parents[2] / ".data/builds"
    AIAE_BUILD_IMAGE: str = "python:3.14-slim"
    AIAE_BUILD_AUTO_BUILD_IMAGES: bool = True
    AIAE_BUILD_IMAGE_BUILD_TIMEOUT_SECONDS: int = Field(default=600, ge=1, le=3600)
    AIAE_BUILD_IMAGE_DOCKERFILES: dict[str, Path] = Field(
        default_factory=lambda: {
            "python:3.14-slim": Path(__file__).resolve().parents[2]
            / "dockerfiles/python-stdlib.Dockerfile",
            "aiae-toolchains:build": Path(__file__).resolve().parents[2]
            / "dockerfiles/Dockerfile",
            "aiae-python-browser:build": Path(__file__).resolve().parents[2]
            / "dockerfiles/python-browser.Dockerfile",
            "aiae-react-fastapi:build": Path(__file__).resolve().parents[2]
            / "dockerfiles/react-fastapi.Dockerfile",
            "aiae-web-toolchains:build": Path(__file__).resolve().parents[2]
            / "dockerfiles/typescript-web.Dockerfile",
        }
    )
    AIAE_BUILD_PROFILES: list[BuildRuntimeProfile] = Field(default_factory=list)
    AIAE_BUILD_PROFILES_FILE: Path | None = None
    AIAE_BUILD_TIMEOUT_SECONDS: int = Field(default=60, ge=1, le=3600)
    AIAE_BUILD_REPAIRS: int = Field(default=2, ge=0, le=3)
    AIAE_BUILD_VERIFICATION_PROBES: int = Field(default=1, ge=0, le=3)
    AIAE_BUILD_QA_REPAIR_ENABLED: bool = False
    AIAE_BUILD_QA_REPAIR_LIMIT: int = Field(default=3, ge=0, le=10)

    @model_validator(mode="after")
    def load_profiles_file(self) -> BuildConfig:
        """Load operator-owned toolchains from a mounted JSON configuration file."""
        if self.AIAE_BUILD_PROFILES_FILE:
            import json

            if self.AIAE_BUILD_PROFILES:
                raise ValueError(
                    "Configure runtime profiles inline or by file, not both."
                )
            values = json.loads(self.AIAE_BUILD_PROFILES_FILE.read_text())
            if not isinstance(values, list):
                raise ValueError("Runtime profiles file must contain a JSON array.")
            self.AIAE_BUILD_PROFILES = [
                BuildRuntimeProfile.model_validate(value) for value in values
            ]
        return self
