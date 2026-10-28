"""Build the configured document guardrail once per process."""

from functools import lru_cache

from config.v1.artifact_storage_config import artifact_storage_config
from config.v1.guardrail_config import guardrail_config
from utils.v1.guardrails.document.document_guardrail import DocumentGuardrail


@lru_cache(maxsize=1)
def get_document_guardrail() -> DocumentGuardrail:
    return DocumentGuardrail(
        max_bytes=artifact_storage_config.MAX_ARTIFACT_SIZE_BYTES,
        max_archive_members=guardrail_config.MAX_ARCHIVE_MEMBERS,
        max_archive_expanded_bytes=(
            guardrail_config.MAX_ARCHIVE_EXPANDED_BYTES
        ),
        max_archive_compression_ratio=(
            guardrail_config.MAX_ARCHIVE_COMPRESSION_RATIO
        ),
    )
