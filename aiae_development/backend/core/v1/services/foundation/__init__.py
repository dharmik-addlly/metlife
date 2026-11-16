"""Public interface for regional workspace foundation setup.

Application startup and tests import regional foundation setup through this package
interface. The concrete idempotent seed operation lives in seed.py.
"""

from core.v1.services.foundation.seed import FoundationSeedService, SeedResult

__all__ = ["FoundationSeedService", "SeedResult"]
