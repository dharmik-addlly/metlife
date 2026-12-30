"""Reuse a validated Design draft group when its actual prompt evidence is identical.

Bind each group to its project version and record the contributing input objects when
producing or reusing its draft.
"""

import hashlib
import json
from contextlib import suppress
from dataclasses import dataclass, replace
from uuid import uuid5

from core.v1.services.agents.runtime.contracts import (
    AIProvider,
    AIRequest,
    AIResult,
    request_digest,
    versioned_evidence_request,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from utils.v1.constant import DEFAULT_MAX_ARTIFACT_SIZE_BYTES
from utils.v1.errors import DomainError


def _checksum(value: dict) -> str:
    """Hash saved receipt contents in deterministic key order."""
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _input_projections(request: AIRequest) -> list[dict]:
    """Identify exact input objects and visible policy used for this draft or review."""
    return [
        {
            "artifact_id": str(s.artifact_id),
            "kind": s.category,
            "object_id": str(s.evidence_index.object_id) if s.evidence_index else None,
            "projected_sha256": hashlib.sha256(
                s.content.encode() if isinstance(s.content, str) else s.content
            ).hexdigest(),
        }
        for s in request.sources
    ]


def record_review(
    history: list[dict] | None, request: AIRequest, result: AIResult, items: set[str]
) -> None:
    """Identify the inputs of a successful independent review."""
    if history is not None:
        history.append(
            {
                "items": sorted(items),
                "check": "independent_review",
                "reused": result.provider == "reviewed-cache"
                and not (result.input_token_count or result.output_token_count),
                "inputs": _input_projections(request),
            }
        )


@dataclass(frozen=True)
class GroupReceipt:
    """A checked draft has no authority to grant or inherit a human approval."""

    key: str
    sources: list[dict]

    @classmethod
    def for_request(
        cls, request: AIRequest, provider: AIProvider, owners: list[str]
    ) -> GroupReceipt | None:
        """Bind the group to its version, governed input projections and validators."""
        if request.recovery or request.revision_binding or not owners:
            return None
        equivalent = versioned_evidence_request(request)
        if equivalent is None:
            return None
        normalized, _ = equivalent
        # Mapping creates a synthetic plan UUID from the entire catalog and plan.
        # For a scoped group only the visible, host-generated plan is consumed.
        catalog = next(
            (
                s.evidence_index
                for s in request.sources
                if s.category == "data_source_catalog" and s.evidence_index
            ),
            None,
        )
        if catalog:
            normalized = replace(
                normalized,
                sources=tuple(
                    replace(
                        s, artifact_id=uuid5(catalog.version, "mapping-target-plan")
                    )
                    if s.category == "mapping_target_plan"
                    and s.display_name == "mapping-target-plan.json"
                    else s
                    for s in normalized.sources
                ),
            )
        digest = request_digest(
            normalized, provider, group="design-draft-v1", owners=sorted(owners)
        )
        sources = _input_projections(request)
        return cls(f"evidence/design-groups/{digest}.json", sources)

    def note(self, owners: list[str], reused: bool, history: list[dict] | None) -> None:
        """Attach the verified input fingerprints to the project publication audit."""
        if history is not None:
            history.append(
                {
                    "group": self.key,
                    "items": sorted(owners),
                    "draft_reused": reused,
                    "check": "draft_validation",
                    "reused": reused,
                    "inputs": self.sources,
                }
            )

    async def load(self, storage: ArtifactStorage) -> dict | None:
        """Read a validated draft only if its stored provenance still matches."""
        with suppress(DomainError, OSError, ValueError, KeyError, TypeError):
            data = await read_json(storage, self.key, DEFAULT_MAX_ARTIFACT_SIZE_BYTES)
            if not data or data.get("key") != self.key:
                return None
            record = data["record"]
            if _checksum(record) != data.get("sha256"):
                return None
            old = {s["artifact_id"] for s in record["inputs"]}
            current = {s["artifact_id"] for s in self.sources}
            value = record["output"]
            if not isinstance(value, dict):
                return None
            # Evidence citations embedded in a draft belong to their original
            # artifact. Require fresh generation if one of those IDs moved.
            serialized = json.dumps(value).lower()
            if any(id_[:8].lower() in serialized for id_ in old - current):
                return None
            return value
        return None

    async def save(
        self, storage: ArtifactStorage, output: dict, owners: list[str]
    ) -> None:
        """Persist a checked draft with its input versions and item IDs."""
        record = {"inputs": self.sources, "owners": sorted(owners), "output": output}
        with suppress(DomainError, OSError):
            await save_json(
                storage,
                self.key,
                {"key": self.key, "record": record, "sha256": _checksum(record)},
            )
