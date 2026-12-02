"""Deterministic fingerprints for exact-version generation inputs.

Fingerprints combine ordered evidence identifiers, content hashes and relevant messages
into a stable digest. Services use the digest to detect stale approvals and changed
generation inputs.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable
from functools import partial
from typing import TYPE_CHECKING, Protocol
from uuid import UUID

if TYPE_CHECKING:
    from core.v1.services.context.source_context_builder import SourceContext


def update_fingerprint(update: Callable[[bytes], None], value: object) -> None:
    """Append the existing length-prefixed UTF-8 fingerprint representation."""
    encoded = str(value).encode("utf-8")
    update(len(encoded).to_bytes(8, "big"))
    update(encoded)


class FingerprintMessage(Protocol):
    """Describe the stable message fields included in an input fingerprint."""

    id: UUID
    sequence_no: int
    body: str


class InputFingerprint:
    """Build stable hashes used to detect changed model inputs."""

    @staticmethod
    def build(
        source_context: SourceContext,
        messages: Iterable[FingerprintMessage],
    ) -> str:
        """Hash selected sources and ordered messages from a SourceContext."""
        return InputFingerprint.build_from_state(
            source_context.system_version_id,
            source_context.state_hash,
            source_context.selected_artifact_ids,
            messages,
        )

    @staticmethod
    def build_from_state(
        system_version_id: UUID,
        source_state_hash: str,
        selected_artifact_ids: Iterable[UUID],
        messages: Iterable[FingerprintMessage],
    ) -> str:
        """Hash a version, source state, selection, and ordered messages."""
        digest = hashlib.sha256()

        add = partial(update_fingerprint, digest.update)

        add("aiae-input-fingerprint-v4")
        add(system_version_id)
        add("source-state")
        add(source_state_hash)
        for artifact_id in selected_artifact_ids:
            add("artifact")
            add(artifact_id)
        ordered_messages = sorted(
            messages,
            key=lambda item: (
                int(item.sequence_no),
                str(item.id),
            ),
        )
        for message in ordered_messages:
            add("message")
            add(message.id)
            body = str(message.body)
            add(hashlib.sha256(body.encode("utf-8")).hexdigest())
        return digest.hexdigest()
