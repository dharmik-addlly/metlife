"""Reuse a completed test review only for the same evidence and a bounded edit.

A changed source or a wider decision sends the affected case baseline through
the normal approval and independent review path.
"""

import logging
from dataclasses import replace
from uuid import UUID

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts.loader import artifact_review_prompt
from core.v1.services.agents.runtime.contracts import (
    AIProvider,
    AIRequest,
    request_digest,
)
from core.v1.services.agents.runtime.schemas import TestCaseBaselineOutput
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence, PriorEvidence
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json

logger = logging.getLogger(__name__)


def case_review_binding(
    request: AIRequest,
    evidence: ApprovedEvidence,
    provider: AIProvider,
    scenarios: set[str],
    system_id: UUID,
) -> str:
    """Bind coverage to the exact inputs, decisions and review policy."""
    review = replace(
        request,
        system_instruction=artifact_review_prompt("TestCaseBaselineOutput"),
        sources=tuple(
            s for s in request.sources if s.category != "prior_test_case_baseline"
        ),
        messages=evidence.decision_messages,
        # The prior candidate is verified by its separate artifact checksum.
        evidence_selection=None,
        response_schema=TestCaseBaselineOutput,
    )
    return request_digest(
        review,
        provider,
        policy="test-case-owner-review-v1",
        stage_prompt=request.system_instruction,
        review_model=gemini_config.GEMINI_REVIEW_MODEL,
        review_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        project=str(system_id),
        version=str(evidence.system_version_id),
        objects=[
            (str(i.object_id), i.checksum_sha256)
            for i in (evidence, *evidence.additional)
        ],
        scenarios=sorted(scenarios),
    )


async def prior_cases_verified(
    storage: ArtifactStorage, prior: PriorEvidence, binding: str
) -> bool:
    """Read the review receipt for the exact prior case baseline and binding."""
    key = f"baseline-review/cases/{prior.artifact_id}.json"
    try:
        proof = await read_json(storage, key, 1024)
    except Exception:
        logger.warning("Could not read saved test case review", exc_info=True)
        return False
    return proof == {"context": binding, "checksum": prior.checksum_sha256}


async def record_case_review(
    storage: ArtifactStorage, artifact_id: UUID, binding: str, checksum: str
) -> None:
    """Retain the verified baseline and source binding for scoped revisions."""
    try:
        await save_json(
            storage,
            f"baseline-review/cases/{artifact_id}.json",
            {"context": binding, "checksum": checksum},
        )
    except Exception:
        logger.warning("Could not retain completed test case review", exc_info=True)
