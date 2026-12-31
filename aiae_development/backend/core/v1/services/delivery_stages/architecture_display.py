"""Decorate saved architecture reviews without modifying approved artifacts.

Use the saved design to look up optional captions and the current workspace
profiles to describe the runtime selected for the latest revision.
"""

from hashlib import sha256
from uuid import UUID

from core.v1.services.delivery_stages.architecture_profile import (
    planned_profile,
    record_architecture_profile,
)
from core.v1.services.delivery_stages.project_dependencies import project_dependencies
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    ArchitectureReview,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json
from model.api.v1.build_runtime import BuildRuntimeProfile


async def component_descriptions(
    system_id: UUID, design: ArchitectureDesign, storage: ArtifactStorage
) -> dict[str, str]:
    """Use optional display copy only for the exact, already verified legacy design."""
    nodes = [node for view in design.views for node in view.nodes]
    if not any(len(node.responsibility) > 180 for node in nodes):
        return {}
    digest = sha256(design.model_dump_json().encode()).hexdigest()
    key = f"review-cache/{system_id}/descriptions-{digest}.json"
    captions = await read_json(storage, key, 64_000) or {}
    return {
        node.node_id: text.strip()
        for node in nodes
        if isinstance(text := captions.get(node.node_id), str)
        and 0 < len(text.strip()) <= 180
    }


def include_runtime_profile(
    review: ArchitectureReview, profiles: list[BuildRuntimeProfile]
) -> ArchitectureReview:
    """Add the configured runtime only for the latest authorized review."""
    profile = (
        next(
            (profile for profile in profiles if profile.id == review.build_profile_id),
            None,
        )
        if review.build_profile_id
        else planned_profile(profiles)
    )
    if profile is None:
        return review
    review.project_dependencies = project_dependencies(profile)
    if review.build_profile_id is None:
        recorded = record_architecture_profile(review, profile)
        review.configured_build_profile_id = profile.id
        review.configured_application_stack = [
            row
            for row in recorded.technology_stack
            if row.layer in {"frontend", "backend"}
        ]
    return review
