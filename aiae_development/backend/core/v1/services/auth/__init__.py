"""Public authentication service interface.

API routes import authentication dependencies and services from this stable package
interface. Implementation details remain in auth_service.py.
"""

from core.v1.services.auth.auth_service import (
    AuthService,
    get_current_principal,
)

__all__ = ["AuthService", "get_current_principal"]
