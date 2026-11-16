"""Read implementation plans under the existing immutable artifact boundary.

The shared reader verifies scope and stored bytes. This specialization selects the
planning kind/schema and exposes the same version and approval history as prototypes.
"""

from core.v1.services.planning.schemas import PlanningBundle
from core.v1.services.requirements.artifact_reader import ReviewedArtifactReader


class PlanningReader(ReviewedArtifactReader[PlanningBundle]):
    """Expose reviewed task-plan versions and exact source manifests."""

    artifact_kind = "implementation_plan"
    schema = PlanningBundle
