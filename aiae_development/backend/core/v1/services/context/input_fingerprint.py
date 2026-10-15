"""Deterministic fingerprints for exact-version generation inputs."""

import hashlib
from collections.abc import Iterable
from typing import Protocol
from uuid import UUID

from core.v1.services.context.source_context_builder import SourceContext


class FingerprintMessage(Protocol):
    id: UUID
    sequence_no: int
    body: str


class InputFingerprint:
    @staticmethod
    def build(
        source_context: SourceContext,
        messages: Iterable[FingerprintMessage],
    ) -> str:
        digest = hashlib.sha256()

        def add(value: object) -> None:
            encoded = str(value).encode("utf-8")
            digest.update(len(encoded).to_bytes(8, "big"))
            digest.update(encoded)

        add("aiae-input-fingerprint-v3")
        add(source_context.system_version_id)
        add("source-state")
        add(source_context.state_hash)
        add("classification")
        add(source_context.classification.value)
        for artifact_id in source_context.selected_artifact_ids:
            add("artifact")
            add(artifact_id)
        for identity in source_context.object_identities:
            add("object")
            add(identity.artifact_id)
            add(identity.object_id)
            add(identity.checksum_sha256)
        for skipped in source_context.sources_skipped:
            add("skipped")
            add(skipped.artifact_id)
            add(skipped.reason or "")
        for source in source_context.sources:
            add("source")
            add(source.artifact_id)
            add(source.display_name)
            add(source.category)
            add(source.media_type)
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
