"""Bind the architecture's application stack to the selected Build profile.

Design generation receives the profile's available packages. The saved design
records the selected profile and maps provisioned libraries to their components.
"""

import json
import re
from collections.abc import Iterable

from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.build_profile import public_text
from core.v1.services.delivery_stages.project_dependencies import (
    bundled_fullstack,
    project_dependencies,
)
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    ArchitectureStackItem,
)
from model.api.v1.build_runtime import BuildRuntimeProfile

_FRONTEND = re.compile(r"\b(frontend|react|web ui|web client)\b", re.I)
_BACKEND = re.compile(r"\b(backend|fastapi|api)\b", re.I)
_GATEWAY = re.compile(r"\b(gateway|ingress|waf|api management|apim)\b", re.I)


def workspace_architecture_policy() -> str:
    """Read the shared policy at the end of the architecture prompt."""
    heading = "\n## Workspace deployment and AI preferences\n"
    _, marker, policy = load_agent_prompt(AgentPromptName.ARCHITECTURE).partition(
        heading
    )
    if not policy.strip():
        raise RuntimeError("The architecture prompt is missing its workspace policy.")
    return (marker + policy).strip()


def default_azure_services() -> tuple[str, ...]:
    """Share the policy inventory between the writer and deployment validation."""
    _, _, services = workspace_architecture_policy().partition(
        "\n### Default Azure services\n"
    )
    baseline = services.partition("\n### ")[0].strip()
    if not baseline:
        raise RuntimeError(
            "The architecture prompt is missing its default Azure services."
        )
    return tuple(entry.removeprefix("- ") for entry in baseline.splitlines())


def planned_profile(profiles: list[BuildRuntimeProfile]) -> BuildRuntimeProfile | None:
    """Only pin a profile when there is exactly one fixed Build option."""
    return (
        profiles[0]
        if len(profiles) == 1 and not profiles[0].allow_project_commands
        else None
    )


def architecture_profile_id(content: str) -> str | None:
    """Read a pinned profile from an approved architecture, preserving legacy input."""
    try:
        value = json.loads(content)
    except TypeError, ValueError:
        return None
    profile_id = value.get("build_profile_id") if isinstance(value, dict) else None
    return profile_id if isinstance(profile_id, str) and profile_id else None


def _browser_support(profile: BuildRuntimeProfile) -> str:
    """Announce QA tooling separately from application dependencies."""
    if (
        bundled_fullstack(profile)
        and profile.acceptance_server
        and profile.environment.get("PLAYWRIGHT_BROWSERS_PATH")
    ):
        return (
            " The isolated QA runner provides Playwright and headless Chromium "
            "for browser tests. These are test tools outside the application stack."
        )
    return ""


def _sqlite_acceptance(profile: BuildRuntimeProfile) -> bool:
    """Identify the bundled SQLite acceptance contract for this profile."""
    return (
        bundled_fullstack(profile)
        and profile.environment.get("AIAE_ACCEPTANCE_STORAGE_CONTRACT") == "columns-v1"
    )


def acceptance_environment(
    profiles: list[BuildRuntimeProfile], *, pinned_id: str | None = None
) -> str:
    """Describe the configured acceptance environment separately from deployment."""
    if pinned_id:
        profile = next(
            (p for p in profiles if p.id == pinned_id and not p.allow_project_commands),
            None,
        )
        if profile is None:
            return (
                f"Architecture pins Build profile {pinned_id}, which is no longer "
                "available as a fixed profile. Restore it or revise Architecture "
                "before promising Build acceptance."
            )
        context = f"Architecture pins Build profile {profile.id}."
    else:
        profile = planned_profile(profiles)
        if profile is None:
            options = "".join(
                f"\n- {p.id} — {public_text(p, p.description)}" for p in profiles
            )
            return (
                "Build has no pinned or sole fixed profile. Required tools and "
                "services need confirmation before claiming they are provisioned."
                + (
                    " Available alternatives, select only one at Build:" + options
                    if options
                    else ""
                )
            )
        context = f"The only configured Build profile is {profile.id}."

    if _sqlite_acceptance(profile):
        return (
            f"{context} Isolated acceptance uses a real SQLite datastore in "
            "AIAE_DATA_DIR and trusted SQLite storage checks. The bundled image "
            "provides no PostgreSQL service or driver. Infrastructure in the "
            "deployment design is outside this environment." + _browser_support(profile)
        )
    return f"{context} Provisioned tools: {public_text(profile, profile.description)}"


def profile_instructions(profile: BuildRuntimeProfile | None) -> str:
    """Describe verified build capabilities for the architecture generator."""
    if profile is None:
        return (
            "No application Build profile is pinned yet. Use plain component roles "
            "and leave frontend and backend technology inventory unconfirmed."
        )
    boundary = (
        "The Build profile establishes tool availability only. Mark each node "
        "and connection using a profile technology, datastore or protocol as "
        "proposed unless project evidence explicitly approves that choice. "
        "Describe planned checks in future tense. Claim a passed check only "
        "when citing a recorded result. "
    )
    if profile.id == "react-fastapi":
        features = [
            row.name for row in project_dependencies(profile) if row.group == "feature"
        ]
        orchestration = (
            " For durable multi-step workflows propose LangGraph unless project "
            "constraints conflict. Bind langgraph to its orchestrator and workloads. "
            "Show the checkpoint owner and resume boundary."
            if any(name.casefold() == "langgraph" for name in features)
            else ""
        )
        return (
            boundary
            + "Build is pinned to React with TypeScript and Vite for the frontend, "
            "and FastAPI on Python for the backend. Use the labels React frontend "
            "and FastAPI backend. To support the BRD, record selected "
            "backend feature packages by their exact provisioned names. "
            f"Available optional packages: {', '.join(features) or 'none listed'}. "
            "Document other needed dependencies and their provisioning in the design."
            + orchestration
            + _browser_support(profile)
        )
    if profile.id == "python-browser":
        return (
            boundary
            + "Build is pinned to the Python standard library with a browser UI. "
            "Use only standard library application dependencies. Do not propose "
            "third-party workflow or model libraries for this profile."
        )
    return (
        boundary
        + f"The provisioned Build profile is {profile.id} "
        + f"({public_text(profile, profile.description)}). "
        "Use plain component labels and do not infer dependencies from requirements."
    )


def architecture_environment(profile: BuildRuntimeProfile | None) -> str:
    """Supply only the selected runtime's storage boundary to Architecture."""
    if profile and _sqlite_acceptance(profile):
        return (
            "Isolated acceptance uses SQLite in AIAE_DATA_DIR with trusted storage "
            "checks. It provides no PostgreSQL service or driver. If shown, label "
            "this store SQLite (local acceptance). Keep it outside the production "
            "deployment inventory. The same boundary applies to SQLite workflow "
            "checkpoints. These checks do not establish a hosting override."
        )
    return ""


def record_architecture_profile(
    output: ArchitectureDesign,
    profile: BuildRuntimeProfile | None,
    *,
    approved_model_sources: Iterable[str] = (),
) -> ArchitectureDesign:
    """Record provisioned Build metadata while preserving the reviewed deployment."""
    profile_id = profile.id if profile else None
    infrastructure = next(
        view for view in output.views if view.kind == "infrastructure"
    )
    nodes = infrastructure.nodes
    deployment_names = {
        item.name.casefold()
        for item in output.technology_stack
        if item.layer in {"azure", "deployment"}
    }
    front_ids, back_ids = [], []
    for node in nodes:
        if node.label.casefold() in deployment_names or _GATEWAY.search(node.label):
            continue
        # A client or worker can mention the API it calls in its technology.
        # Bind the configured stack to the component's role, not that dependency.
        if _FRONTEND.search(node.label):
            front_ids.append(node.node_id)
        elif _BACKEND.search(node.label):
            back_ids.append(node.node_id)

    app_ids = front_ids + back_ids
    stack = []
    if profile_id == "react-fastapi":
        if front_ids:
            stack.extend(
                [
                    ArchitectureStackItem(
                        layer="frontend",
                        name="React",
                        purpose="Displays the application screens.",
                        component_ids=front_ids,
                    ),
                    ArchitectureStackItem(
                        layer="frontend",
                        name="TypeScript and Vite",
                        purpose="Checks and builds the browser code.",
                        component_ids=front_ids,
                    ),
                ]
            )
        if back_ids:
            stack.append(
                ArchitectureStackItem(
                    layer="backend",
                    name="Python and FastAPI",
                    purpose="Runs the API and application rules.",
                    component_ids=back_ids,
                )
            )
    elif profile_id == "python-browser" and app_ids:
        stack.append(
            ArchitectureStackItem(
                layer="backend",
                name="Python standard library",
                purpose="Serves the application and runs its logic.",
                component_ids=app_ids,
            )
        )

    features = (
        {
            row.name.casefold()
            for row in project_dependencies(profile)
            if row.group == "feature"
        }
        if profile
        else set()
    )
    for item in output.technology_stack:
        if item.layer in {"azure", "deployment"} or (
            item.layer == "backend" and item.name.casefold() in features
        ):
            stack.append(item)
    views = output.views
    if profile_id == "react-fastapi":
        front = {"label": "React frontend", "technology": "React, TypeScript and Vite"}
        back = {"label": "FastAPI backend", "technology": "Python and FastAPI"}
        infrastructure = infrastructure.model_copy(
            update={
                "nodes": [
                    node.model_copy(update=front if node.node_id in front_ids else back)
                    if node.node_id in app_ids
                    else node
                    for node in nodes
                ]
            }
        )
        views = [
            infrastructure if view.kind == "infrastructure" else view for view in views
        ]
    sources = tuple(approved_model_sources)
    views = [
        view.model_copy(update={"runtime_model": None})
        if view.runtime_model
        and (
            view.kind != "ai"
            or view.not_applicable
            or not any(
                re.search(
                    rf"(?<![\w-]){re.escape(view.runtime_model)}(?![\w-])", source, re.I
                )
                for source in sources
            )
        )
        else view
        for view in views
    ]
    return output.model_copy(
        update={
            "views": views,
            "build_profile_id": profile_id,
            "technology_stack": stack,
        }
    )
