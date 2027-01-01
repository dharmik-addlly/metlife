"""Read the direct dependencies available to a project in its Build environment.

Built-in profiles use their pinned installation commands or image manifests.
Custom images can declare the feature packages they provision.
"""

import json
import re
from pathlib import Path

from config.v1.build_config import (
    FULLSTACK_BUILD_IMAGE,
    LEGACY_FULLSTACK_BUILD_IMAGE,
    PREVIOUS_FULLSTACK_BUILD_IMAGE,
    PRIOR_FULLSTACK_BUILD_IMAGE,
)
from core.v1.services.delivery_stages.schemas import ProjectDependency
from model.api.v1.build_runtime import BuildRuntimeProfile

_MANIFESTS = Path(__file__).resolve().parents[4] / "dockerfiles/fullstack"
_FEATURE_MANIFEST = _MANIFESTS / "requirements-features.txt"
_PIN = re.compile(r"([\w.-]+)(?:\[[\w,-]+\])?==([^\s;]+)")
_BACKEND_TOOLS = {"ruff", "pytest", "playwright", "mypy"}
_FEATURES = {
    "alembic": "Database migrations",
    "sqlalchemy": "Relational database access",
    "httpx": "HTTP requests and API tests",
    "pyjwt": "Signed tokens for sign-in",
    "pwdlib": "Password hashing with Argon2",
    "email-validator": "Email address validation",
    "python-multipart": "Form submissions and file uploads",
    "google-genai": "Server-side Gemini inference",
    "langgraph": "Stateful workflows",
    "langgraph-checkpoint-sqlite": "Save and resume workflow progress",
    "openpyxl": "Read and write Excel files",
}
_CORE = {
    "react": "Application screens",
    "react-dom": "Render screens in the browser",
    "fastapi": "API endpoints",
    "uvicorn": "Runs the API server",
    "pydantic": "Validate data",
    "pydantic-settings": "Read application settings",
}


def bundled_fullstack(profile: BuildRuntimeProfile) -> bool:
    """Identify the operator's built-in dependency catalogue."""
    return (
        profile.id == "react-fastapi"
        and profile.image
        in {
            FULLSTACK_BUILD_IMAGE,
            LEGACY_FULLSTACK_BUILD_IMAGE,
            PREVIOUS_FULLSTACK_BUILD_IMAGE,
            PRIOR_FULLSTACK_BUILD_IMAGE,
        }
        and profile.managed_files.get("frontend/package.json")
        == "/opt/aiae-fullstack/package.json"
        and profile.managed_files.get("backend/requirements.txt")
        == "/opt/aiae-fullstack/requirements.txt"
    )


def optional_backend_packages() -> set[str]:
    """Read the package names cached for opt-in installation."""
    return {
        match[1].lower()
        for line in _FEATURE_MANIFEST.read_text(encoding="utf-8").splitlines()
        if (match := _PIN.fullmatch(line.split("#", 1)[0].strip()))
    }


def project_dependencies(profile: BuildRuntimeProfile) -> list[ProjectDependency]:
    """Read manifests from the same source that builds the application image."""
    if profile.id == "python-browser" and profile.image == "aiae-python-browser:build":
        return [
            ProjectDependency(name=match[1], version=match[2], group="backend_tool")
            for command in profile.commands
            if command.stage == "install"
            for arg in command.argv
            if (match := _PIN.fullmatch(arg))
        ]
    if not bundled_fullstack(profile):
        return [
            ProjectDependency(
                name=name,
                version=version,
                group="feature",
                purpose=_FEATURES.get(name.casefold()),
            )
            for name, version in profile.backend_feature_versions.items()
        ]
    try:
        package = json.loads((_MANIFESTS / "package.json").read_text(encoding="utf-8"))
        requirements = (_MANIFESTS / "requirements.txt").read_text(
            encoding="utf-8"
        ).splitlines() + _FEATURE_MANIFEST.read_text(encoding="utf-8").splitlines()
    except OSError, ValueError:
        return []
    rows = [
        ProjectDependency(
            name=name, version=version, group=group, purpose=_CORE.get(name)
        )
        for key, group in (
            ("dependencies", "frontend"),
            ("devDependencies", "frontend_tool"),
        )
        for name, version in package[key].items()
    ]
    for line in requirements:
        match = _PIN.fullmatch(line.split("#", 1)[0].strip())
        if match is None:
            continue
        name, version = match.groups()
        key = name.lower()
        group = (
            "backend_tool"
            if key in _BACKEND_TOOLS
            else "feature"
            if key in _FEATURES
            else "backend"
        )
        rows.append(
            ProjectDependency(
                name=line.split("==", 1)[0].strip(),
                version=version,
                group=group,
                purpose=_CORE.get(key) or _FEATURES.get(key),
            )
        )
    return rows
