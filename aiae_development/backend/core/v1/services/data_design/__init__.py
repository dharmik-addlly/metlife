"""Public services for governed, evidence grounded Data Design.

The package exposes generation and approval services while keeping schemas, rendering,
fingerprinting and persistence details behind the domain boundary.
"""

from core.v1.services.data_design.decision import DataDesignDecisionService
from core.v1.services.data_design.generation import DataDesignGenerationService

__all__ = ["DataDesignDecisionService", "DataDesignGenerationService"]
