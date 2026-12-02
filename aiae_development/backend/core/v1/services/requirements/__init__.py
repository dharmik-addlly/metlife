"""Generate Requirements and Test Case baselines for the governed lifecycle.

The package exports the generation service used by the agent graph. Story drafting
and baseline rendering live alongside it.
"""

from core.v1.services.requirements.generation_service import (
    RequirementsGenerationService,
)

__all__ = ["RequirementsGenerationService"]
