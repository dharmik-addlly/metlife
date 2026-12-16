"""Execution limits for application builds in disposable Docker containers."""

import json
from pathlib import Path

from pydantic import Field, model_validator

from config.v1 import BaseSettingsWrapper
from model.api.v1.build_runtime import BuildRuntimeProfile

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
RUNTIME_PROFILES_DIR = _BACKEND_ROOT / "core/v1/services/build/runtime_profiles"
FULLSTACK_BUILD_IMAGE = "aiae-react-fastapi:build-v2"
LEGACY_FULLSTACK_BUILD_IMAGE = "aiae-react-fastapi:build"
_LEGACY_RUNTIME_PROFILES_DIRS = {
    _BACKEND_ROOT / "docs/runtime-profiles",
    _BACKEND_ROOT / "config/runtime_profiles",
}


class BuildConfig(BaseSettingsWrapper):
    """Keep execution policy outside generated projects and model instructions."""

    AIAE_BUILD_PARALLEL_TASKS: int | None = Field(default=None, ge=1)
    AIAE_BUILD_ENABLED: bool = False
    AIAE_BUILD_TASK_EXECUTION_ENABLED: bool = True
    AIAE_BUILD_TASK_DELIVERY_REQUIRED: bool = True
    AIAE_BUILD_AGENT_ENABLED: bool = True
    # Used only to locate checkpoints saved by workers with the old turn cap.
    AIAE_BUILD_AGENT_TURNS: int = Field(default=16, ge=2, le=64)
    AIAE_BUILD_AGENT_SECONDS: int = Field(default=600, ge=30, le=1800)
    AIAE_BUILD_AGENT_STALL_TURNS: int = Field(default=12, ge=3, le=64)
    AIAE_BUILD_ROOT: Path = Path(__file__).resolve().parents[2] / ".data/builds"
    AIAE_BUILD_SCRATCH_RETENTION_DAYS: int | None = Field(default=None, ge=1)
    AIAE_BUILD_AUTO_BUILD_IMAGES: bool = True
    AIAE_BUILD_IMAGE_BUILD_TIMEOUT_SECONDS: int = Field(default=600, ge=1, le=3600)
    AIAE_BUILD_IMAGE_DOCKERFILES: dict[str, Path] = Field(
        default_factory=lambda: {
            "aiae-toolchains:build": Path(__file__).resolve().parents[2]
            / "dockerfiles/Dockerfile",
            "aiae-python-browser:build": Path(__file__).resolve().parents[2]
            / "dockerfiles/python-browser.Dockerfile",
            FULLSTACK_BUILD_IMAGE: _BACKEND_ROOT
            / "dockerfiles/react-fastapi.Dockerfile",
            LEGACY_FULLSTACK_BUILD_IMAGE: _BACKEND_ROOT
            / "dockerfiles/react-fastapi.Dockerfile",
        }
    )
    AIAE_BUILD_PROFILES: list[BuildRuntimeProfile] = Field(default_factory=list)
    AIAE_BUILD_PROFILES_FILE: Path | None = None
    AIAE_BUILD_TIMEOUT_SECONDS: int = Field(default=60, ge=1, le=3600)
    AIAE_BUILD_REPAIRS: int = Field(default=2, ge=0, le=3)
    AIAE_BUILD_VERIFICATION_PROBES: int = Field(default=1, ge=0, le=3)
    AIAE_BUILD_QA_REPAIR_ENABLED: bool = True
    AIAE_BUILD_QA_REPAIR_LIMIT: int = Field(
        default=3,
        ge=0,
        le=10,
        description="Corrections per fixture per worker cycle; zero disables repair.",
    )

    @model_validator(mode="after")
    def load_profiles_file(self) -> BuildConfig:
        """Load operator profiles and resolve the prior bundled configuration paths."""
        path = self.AIAE_BUILD_PROFILES_FILE
        if path is None:
            return self
        if self.AIAE_BUILD_PROFILES:
            raise ValueError("Configure runtime profiles inline or by file, not both.")
        if not path.exists() and path.resolve().parent in _LEGACY_RUNTIME_PROFILES_DIRS:
            moved = RUNTIME_PROFILES_DIR / path.name
            if moved.suffix == ".json" and moved.is_file():
                path = moved
        values = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(values, list):
            raise ValueError("Runtime profiles file must contain a JSON array.")
        self.AIAE_BUILD_PROFILES = [
            BuildRuntimeProfile.model_validate(value) for value in values
        ]
        self.AIAE_BUILD_PROFILES_FILE = path
        return self
