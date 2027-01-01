"""Execution limits for application builds in disposable Docker containers."""

import json
from pathlib import Path
from uuid import UUID

from pydantic import Field, model_validator

from config.v1 import BaseSettingsWrapper
from model.api.v1.build_runtime import BuildRuntimeProfile

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
RUNTIME_PROFILES_DIR = _BACKEND_ROOT / "core/v1/services/build/runtime_profiles"
FULLSTACK_BUILD_IMAGE = "aiae-react-fastapi:build-v4"
PREVIOUS_FULLSTACK_BUILD_IMAGE = "aiae-react-fastapi:build-v3"
PRIOR_FULLSTACK_BUILD_IMAGE = "aiae-react-fastapi:build-v2"
LEGACY_FULLSTACK_BUILD_IMAGE = "aiae-react-fastapi:build"
_LEGACY_RUNTIME_PROFILES_DIRS = {
    _BACKEND_ROOT / "docs/runtime-profiles",
    _BACKEND_ROOT / "config/runtime_profiles",
}


class BuildConfig(BaseSettingsWrapper):
    """Keep execution policy outside generated projects and model instructions."""

    AIAE_BUILD_PARALLEL_TASKS: int | None = Field(default=None, ge=1)
    AIAE_BUILD_PARALLEL_FEATURES: bool = True
    AIAE_BUILD_ENABLED: bool = False
    AIAE_BUILD_TASK_EXECUTION_ENABLED: bool = True
    AIAE_BUILD_TASK_DELIVERY_REQUIRED: bool = True
    AIAE_BUILD_LOCAL_SYSTEM_IDS: frozenset[UUID] = frozenset()
    AIAE_BUILD_TARGETED_REQUESTS: bool = False
    AIAE_BUILD_TARGETED_REQUEST_SYSTEM_IDS: frozenset[UUID] = frozenset()
    AIAE_FINAL_TEST_REUSE_RECEIPT: bool = False
    AIAE_BUILD_AGENT_ENABLED: bool = True
    AIAE_BUILD_AGENT_CONTEXT_TOKENS: int = Field(default=32000, ge=4096, le=500000)
    # Used only to locate checkpoints saved by workers with the old turn cap.
    AIAE_BUILD_AGENT_TURNS: int = Field(default=16, ge=2, le=64)
    AIAE_BUILD_AGENT_SECONDS: int = Field(default=600, ge=30, le=1800)
    # Limit fallback tool work on a checked task while preserving its saved edits.
    AIAE_BUILD_AGENT_REPAIR_TURNS: int = Field(default=12, ge=2, le=64)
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
            PREVIOUS_FULLSTACK_BUILD_IMAGE: _BACKEND_ROOT
            / "dockerfiles/react-fastapi.Dockerfile",
            PRIOR_FULLSTACK_BUILD_IMAGE: _BACKEND_ROOT
            / "dockerfiles/react-fastapi.Dockerfile",
            LEGACY_FULLSTACK_BUILD_IMAGE: _BACKEND_ROOT
            / "dockerfiles/react-fastapi.Dockerfile",
        }
    )
    AIAE_BUILD_PROFILES: list[BuildRuntimeProfile] = Field(default_factory=list)
    AIAE_BUILD_PROFILES_FILE: Path | None = None
    AIAE_BUILD_PROFILE_FILES: list[Path] = Field(default_factory=list)
    AIAE_BUILD_TIMEOUT_SECONDS: int = Field(default=60, ge=1, le=3600)
    AIAE_BUILD_REPAIRS: int = Field(default=2, ge=0, le=3)
    AIAE_BUILD_PARALLEL_PROBES: int = Field(default=3, ge=1, le=3)
    AIAE_BUILD_VERIFICATION_PROBES: int = Field(default=1, ge=0, le=3)
    AIAE_BUILD_QA_REPAIR_ENABLED: bool = True
    AIAE_BUILD_QA_REPAIR_LIMIT: int = Field(
        default=3,
        ge=0,
        le=10,
        description="Corrections per fixture per worker cycle; zero disables repair.",
    )

    def requires_delivery(self, system_id: UUID) -> bool:
        """Only an operator can select local execution for a specific project."""
        return (
            self.AIAE_BUILD_TASK_DELIVERY_REQUIRED
            and system_id not in self.AIAE_BUILD_LOCAL_SYSTEM_IDS
        )

    @model_validator(mode="after")
    def load_profiles_file(self) -> BuildConfig:
        """Load operator profiles and resolve the prior bundled configuration paths."""
        single = self.AIAE_BUILD_PROFILES_FILE
        paths = self.AIAE_BUILD_PROFILE_FILES
        if single and paths:
            raise ValueError("Choose one runtime profile file setting.")
        if not single and not paths:
            return self
        if self.AIAE_BUILD_PROFILES:
            raise ValueError("Configure runtime profiles inline or by file, not both.")
        profiles = {}
        for path in [single] if single else paths:
            path = _profile_path(path)
            values = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(values, list):
                raise ValueError("Runtime profiles file must contain a JSON array.")
            for value in values:
                profile = BuildRuntimeProfile.model_validate(value)
                if profile.id in profiles:
                    raise ValueError(f"Duplicate runtime profile ID {profile.id}.")
                profiles[profile.id] = profile
        self.AIAE_BUILD_PROFILES = list(profiles.values())
        if single:
            self.AIAE_BUILD_PROFILES_FILE = _profile_path(single)
        return self


def _profile_path(path: Path) -> Path:
    """Resolve moved bundled profile files without rewriting custom paths."""
    if not path.exists() and path.resolve().parent in _LEGACY_RUNTIME_PROFILES_DIRS:
        moved = RUNTIME_PROFILES_DIR / path.name
        if moved.suffix == ".json" and moved.is_file():
            return moved
    return path
