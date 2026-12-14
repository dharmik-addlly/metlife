"""Bind the architecture's application stack to the selected Build profile.

Design generation receives the profile's available packages. The saved design
records the selected profile and maps provisioned libraries to their components.
"""

import json
import re
from collections.abc import Iterable

from core.v1.services.delivery_stages.project_dependencies import project_dependencies
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    ArchitectureStackItem,
)
from model.api.v1.build_runtime import BuildRuntimeProfile

_FRONTEND = re.compile(r"\b(frontend|react|web ui|web client|browser)\b", re.I)
_BACKEND = re.compile(r"\b(backend|fastapi|api)\b", re.I)
_GATEWAY = re.compile(r"\b(gateway|ingress|waf|api management|apim)\b", re.I)
_HOST = re.compile(
    r"\b(azure kubernetes service|aks|azure container apps|app service)\b", re.I
)
_REGISTRY = re.compile(r"\b(container registry|acr)\b", re.I)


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
            return (
                "Build has no pinned or sole fixed profile. Required tools and "
                "services need confirmation before claiming they are provisioned."
            )
        context = f"The only configured Build profile is {profile.id}."

    if (
        profile.id == "react-fastapi"
        and profile.image == "aiae-react-fastapi:build"
        and profile.environment.get("AIAE_ACCEPTANCE_STORAGE_CONTRACT") == "columns-v1"
    ):
        return (
            f"{context} Isolated acceptance uses a real SQLite datastore in "
            "AIAE_DATA_DIR and trusted SQLite storage checks. The bundled image "
            "provides no PostgreSQL service or driver. Infrastructure in the "
            "deployment design is outside this environment."
        )
    return f"{context} Provisioned tools: {profile.description}"


def profile_instructions(profile: BuildRuntimeProfile | None) -> str:
    """Describe verified build capabilities for the architecture generator."""
    if profile is None:
        return (
            "No application Build profile is pinned yet. Use plain component roles "
            "and leave frontend and backend technology inventory unconfirmed."
        )
    if profile.id == "react-fastapi":
        features = [
            row.name for row in project_dependencies(profile) if row.group == "feature"
        ]
        return (
            "Build is pinned to React with TypeScript and Vite for the frontend, "
            "and FastAPI on Python for the backend. Use the labels React frontend "
            "and FastAPI backend. To support the BRD, record selected "
            "backend feature packages by their exact provisioned names. "
            f"Verified optional packages: {', '.join(features) or 'none listed'}. "
            "Document other needed dependencies and their provisioning in the design."
        )
    if profile.id == "python-browser":
        return (
            "Build is pinned to the Python standard library with a browser UI. "
            "Do not add React, FastAPI, or third-party application dependencies."
        )
    return (
        f"The provisioned Build profile is {profile.id} ({profile.description}). "
        "Use plain component labels and do not infer dependencies from requirements."
    )


def record_architecture_profile(
    output: ArchitectureDesign,
    profile: BuildRuntimeProfile | None,
    *,
    approved_model_sources: Iterable[str] = (),
) -> ArchitectureDesign:
    """Record server-owned profile metadata and keep the Azure plan separate."""
    profile_id = profile.id if profile else None
    infrastructure = next(
        view for view in output.views if view.kind == "infrastructure"
    )
    nodes = infrastructure.nodes
    front_ids, back_ids = [], []
    for node in nodes:
        if _GATEWAY.search(node.label):
            continue
        description = f"{node.label} {node.technology}"
        if (
            _FRONTEND.search(node.label)
            or not _BACKEND.search(node.label)
            and _FRONTEND.search(description)
        ):
            front_ids.append(node.node_id)
        elif _BACKEND.search(description):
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

    if app_ids:
        existing_host = next(
            (
                match.group()
                for node in nodes
                if node.status == "approved"
                and (match := _HOST.search(f"{node.label} {node.technology}"))
            ),
            None,
        )
        stack.extend(
            [
                ArchitectureStackItem(
                    layer="azure",
                    name=existing_host or "Azure Kubernetes Service (AKS)",
                    purpose="Runs the application containers in MetLife production.",
                    component_ids=app_ids,
                ),
                ArchitectureStackItem(
                    layer="azure",
                    name="Azure Container Registry",
                    purpose="Stores images used for deployment.",
                    component_ids=app_ids,
                ),
            ]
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
        if item.layer == "backend" and item.name.casefold() in features:
            stack.append(item)
            continue
        if (
            item.layer != "azure"
            or app_ids
            and (_HOST.search(item.name) or _REGISTRY.search(item.name))
        ):
            continue
        if app_ids and re.search(
            r"Application Insights|Azure Monitor", item.name, re.I
        ):
            item = item.model_copy(
                update={
                    "purpose": "Monitors application health, performance and errors.",
                    "component_ids": app_ids,
                }
            )
        elif re.search(r"\bkey vault\b", item.name, re.I):
            item = item.model_copy(
                update={"purpose": "Stores application secrets and certificates."}
            )
        elif re.search(r"\b(api management|apim)\b", item.name, re.I):
            item = item.model_copy(
                update={
                    "purpose": (
                        "Routes API requests and applies access controls and "
                        "rate limits."
                    )
                }
            )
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
