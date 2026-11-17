"""Public application Build interface using folders and isolated checks instead of Git.

Generation consumes approved lifecycle artifacts; readers expose immutable candidates,
check evidence and source ZIPs. GitHub remains an independent optional integration.
"""

from core.v1.services.build.generation import BuildGenerationService
from core.v1.services.build.reader import BuildReader
from core.v1.services.build.schemas import BuildBundle

__all__ = ["BuildGenerationService", "BuildReader", "BuildBundle"]
