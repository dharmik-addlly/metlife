import os
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from pydantic import ValidationError

from config.v1.artifact_storage_config import ArtifactStorageConfig
from model.api.v1.source import (
    ArtifactObjectResponse,
    ArtifactResponse,
    SourceCategoryResponse,
)
from utils.v1.enum import (
    ArtifactClassification,
    ArtifactExtractionStatus,
    ArtifactScanStatus,
    ArtifactStorageStatus,
)


class ArtifactStorageConfigTests(unittest.TestCase):
    def test_storage_defaults_are_filesystem_and_bounded(self) -> None:
        with patch.dict(os.environ, clear=True):
            config = ArtifactStorageConfig(_env_file=None)

        self.assertEqual(config.ARTIFACT_STORAGE_PROVIDER, "filesystem")
        self.assertEqual(
            config.ARTIFACT_STORAGE_ROOT,
            Path(".data/artifacts"),
        )
        self.assertEqual(config.MAX_ARTIFACT_SIZE_BYTES, 25 * 1024 * 1024)
        self.assertEqual(config.ARTIFACT_STREAM_CHUNK_BYTES, 64 * 1024)
        self.assertEqual(config.EVIDENCE_CACHE_RETENTION_DAYS, 30)

    def test_storage_provider_rejects_unknown_value(self) -> None:
        with self.assertRaises(ValidationError):
            ArtifactStorageConfig(
                _env_file=None,
                ARTIFACT_STORAGE_PROVIDER="azure",
            )


class SourceContractTests(unittest.TestCase):
    def test_artifact_responses_serialize_category_and_object_metadata(self) -> None:
        now = datetime(2026, 10, 14, 12, 0, tzinfo=UTC)
        category_id = uuid4()
        artifact_id = uuid4()
        system_id = uuid4()
        version_id = uuid4()
        user_id = uuid4()
        object_id = uuid4()
        category = SourceCategoryResponse(
            id=category_id,
            category_key="business_requirements",
            label="Business requirements",
            description="BRDs and requirement notes.",
            allowed_extensions=[".pdf", ".docx", ".txt", ".md"],
            requires_human_review=True,
            active=True,
        )
        stored_object = ArtifactObjectResponse(
            id=object_id,
            blob_version_id="version-1",
            checksum_sha256="a" * 64,
            content_type="text/plain",
            size_bytes=12,
            storage_status=ArtifactStorageStatus.AVAILABLE,
            created_at=now,
        )
        artifact = ArtifactResponse(
            id=artifact_id,
            system_id=system_id,
            introduced_in_version_id=version_id,
            source_category=category,
            created_by_id=user_id,
            kind="source_document",
            ingestion_method="upload",
            original_filename="requirements.txt",
            media_type="text/plain",
            file_extension=".txt",
            scan_status=ArtifactScanStatus.NOT_SCANNED,
            extraction_status=ArtifactExtractionStatus.PENDING,
            artifact_revision=1,
            classification=ArtifactClassification.INTERNAL,
            uploaded_at=now,
            current_object=stored_object,
        )

        payload = artifact.model_dump(mode="json")

        self.assertEqual(payload["id"], str(artifact_id))
        self.assertEqual(
            payload["source_category"]["category_key"],
            "business_requirements",
        )
        self.assertEqual(payload["current_object"]["checksum_sha256"], "a" * 64)
        self.assertNotIn("object_key", payload["current_object"])
        self.assertEqual(payload["classification"], "internal")

    def test_artifact_classification_rejects_unknown_value(self) -> None:
        with self.assertRaises(ValueError):
            ArtifactClassification("secret")


if __name__ == "__main__":
    unittest.main()
