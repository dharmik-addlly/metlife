"""Governed Context-stage orchestration and source preparation.

This package exposes the source context and fingerprint types shared by Context-stage
services. Generation, clarification, chat and approval implementations remain in focused
modules.
"""

from core.v1.services.context.input_fingerprint import InputFingerprint
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceContextBuilder,
    SourceObjectIdentity,
    SourceUse,
)

__all__ = [
    "InputFingerprint",
    "SourceContext",
    "SourceContextBuilder",
    "SourceObjectIdentity",
    "SourceUse",
]
