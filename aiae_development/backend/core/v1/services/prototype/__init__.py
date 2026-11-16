"""Public interface for prompt-generated, versioned HTML prototypes.

Generation uses approved lifecycle artifacts and existing artifact/review persistence.
Readers expose saved previews without executing generated code on the platform origin.
"""

from core.v1.services.prototype.generation import PrototypeGenerationService
from core.v1.services.prototype.reader import PrototypeReader

__all__ = ["PrototypeGenerationService", "PrototypeReader"]
