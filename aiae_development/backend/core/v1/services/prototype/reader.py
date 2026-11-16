"""Read saved HTML prototypes using the shared immutable artifact reader.

This specialization selects the prototype kind/schema while the common reader enforces
visibility, byte integrity and version-bound review/history queries.
"""

from core.v1.services.prototype.schemas import PrototypeBundle
from core.v1.services.requirements.artifact_reader import ReviewedArtifactReader


class PrototypeReader(ReviewedArtifactReader[PrototypeBundle]):
    """Expose saved prototype versions and verified HTML bundles."""

    artifact_kind = "html_prototype"
    schema = PrototypeBundle
