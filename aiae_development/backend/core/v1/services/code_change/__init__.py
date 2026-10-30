"""Public interface for the governed code-change runtime.

This package exposes CodeChangeService as the stable entry point for code planning,
editing, checking and review. The implementation is composed from small responsibility-
specific modules.
"""

from core.v1.services.code_change.service import CodeChangeService

__all__ = ["CodeChangeService"]
