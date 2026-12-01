"""Read saved HTML prototypes using the shared immutable artifact reader.

This specialization selects the prototype kind/schema while the common reader enforces
visibility, byte integrity and version-bound review/history queries.
"""

from core.v1.services.lifecycle.artifact_reader import ReviewedArtifactReader
from core.v1.services.prototype.schemas import PrototypeBundle


class PrototypeReader(ReviewedArtifactReader[PrototypeBundle]):
    """Expose saved prototype versions and verified HTML bundles."""

    artifact_kind = "html_prototype"
    schema = PrototypeBundle
