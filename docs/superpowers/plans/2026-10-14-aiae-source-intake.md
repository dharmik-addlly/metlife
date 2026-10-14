# AIAE Source Intake Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build governed source-category discovery, local development file upload, PostgreSQL artifact metadata, and authorized artifact read/download APIs.

**Architecture:** FastAPI route modules remain thin and are registered directly in `core/fastapi_blueprint.py`. Services own authorization and SQLAlchemy work, while an `ArtifactStorage` protocol isolates file bytes from PostgreSQL and allows the local provider to be replaced later without changing API contracts.

**Tech Stack:** Python 3.14, FastAPI, Pydantic v2, async SQLAlchemy, PostgreSQL, AnyIO filesystem APIs, `python-multipart`, `unittest`, Ruff, Alembic.

**Spec:** `docs/superpowers/specs/2026-10-14-aiae-source-intake-design.md`

## Global Constraints

- Keep router composition only in `core/fastapi_blueprint.py`; category `__init__.py` files remain empty.
- Keep every `*_api.py` route module below 200 lines.
- Use the existing `APIResponse`, `Page`, domain-error, request-correlation, and development-identity contracts.
- Store file bytes outside PostgreSQL; store no credentials and no free-form JSON.
- Default to `ARTIFACT_STORAGE_PROVIDER=local`, `LOCAL_ARTIFACT_STORAGE_ROOT=.data/artifacts`, and `MAX_ARTIFACT_SIZE_BYTES=26214400`.
- Initial uploads use `scan_status=not_scanned`, `extraction_status=pending`, `storage_status=available`, `artifact_revision=1`, `kind=source_document`, and `ingestion_method=upload`.
- Use direct multipart upload and a 64 KiB stream chunk; never read the complete upload into memory.
- Do not create systems automatically and do not claim scanning or extraction is complete.
- Keep unrelated `lead_nurturing` worktree changes untouched.

## Review Focus

- A filename containing path separators must remain metadata only and must not escape the configured storage root; Task 3 tests generated paths and traversal rejection.
- A stream that exceeds 25 MiB after several valid chunks must fail, close cleanly, and leave no partial file; Task 3 tests incremental limit enforcement and cleanup.
- An artifact/version/category from another system or an inactive category must be indistinguishable from unavailable data; Task 4 tests each scope mismatch.
- A database failure after local storage succeeds must remove the new object; Task 4 tests compensating deletion.
- A stored object missing from disk must return a safe not-found response rather than an unhandled filesystem exception; Task 5 tests the missing-object path.

---

## File Structure

### New files

- `aiae_development/backend/config/v1/artifact_storage_config.py`: validated storage provider, root, size, and chunk settings.
- `aiae_development/backend/model/api/v1/source.py`: source category, artifact, object, and upload response contracts.
- `aiae_development/backend/core/v1/services/source/source_category_seed_service.py`: canonical category definitions and idempotent upsert.
- `aiae_development/backend/core/v1/services/source/source_category_service.py`: active-category reads.
- `aiae_development/backend/core/v1/services/source/artifact_service.py`: artifact authorization, upload transaction, list, and detail.
- `aiae_development/backend/core/v1/storage/artifact_storage.py`: storage protocol and stored-object value types.
- `aiae_development/backend/core/v1/storage/local_artifact_storage.py`: safe local streaming implementation.
- `aiae_development/backend/core/v1/storage/dependencies.py`: configured storage singleton/dependency.
- `aiae_development/backend/core/v1/api/source/source_category_api.py`: category route.
- `aiae_development/backend/core/v1/api/source/artifact_api.py`: upload/list/detail/download routes.
- `aiae_development/backend/scripts/seed_source_categories.py`: command-line reference seed.
- `aiae_development/backend/tests/test_source_contracts.py`: config and contract tests.
- `aiae_development/backend/tests/test_source_categories.py`: seed/service/API tests.
- `aiae_development/backend/tests/test_local_artifact_storage.py`: filesystem provider tests.
- `aiae_development/backend/tests/test_artifact_api.py`: upload and read API/service tests.

### Modified files

- `aiae_development/backend/pyproject.toml` and `uv.lock`: add `python-multipart`.
- `aiae_development/backend/.env.sample`: document storage defaults.
- `aiae_development/backend/.gitignore`: ignore `.data/`.
- `aiae_development/backend/model/api/v1/__init__.py`: export source response types.
- `aiae_development/backend/utils/v1/constant.py`: artifact defaults and audit event names.
- `aiae_development/backend/utils/v1/enum.py`: artifact classification and status enums.
- `aiae_development/backend/core/fastapi_blueprint.py`: direct source-router imports and registration.
- `aiae_development/backend/README.md`: seed and upload instructions.
- `aiae_development/backend/tests/test_application.py`: exact source-route and package-ownership assertions.

### Empty package markers

- `aiae_development/backend/core/v1/api/source/__init__.py`
- `aiae_development/backend/core/v1/services/source/__init__.py`
- `aiae_development/backend/core/v1/storage/__init__.py`

## Task 1: Source Contracts And Storage Configuration

**Files:**
- Create: `aiae_development/backend/config/v1/artifact_storage_config.py`
- Create: `aiae_development/backend/model/api/v1/source.py`
- Create: `aiae_development/backend/tests/test_source_contracts.py`
- Modify: `aiae_development/backend/model/api/v1/__init__.py`
- Modify: `aiae_development/backend/utils/v1/constant.py`
- Modify: `aiae_development/backend/utils/v1/enum.py`
- Modify: `aiae_development/backend/.env.sample`
- Modify: `aiae_development/backend/pyproject.toml`
- Modify: `aiae_development/backend/uv.lock`

**Interfaces:**
- Consumes: existing `BaseSettingsWrapper`, `APIResponse`, `Page`, and string-enum conventions.
- Produces: `ArtifactStorageConfig`, `ArtifactClassification`, `ArtifactScanStatus`, `ArtifactExtractionStatus`, `ArtifactStorageStatus`, `SourceCategoryResponse`, `ArtifactObjectResponse`, and `ArtifactResponse`.

- [ ] **Step 1: Write failing configuration and contract tests**

Add tests named:

- `test_storage_defaults_are_local_and_bounded`
- `test_storage_provider_rejects_unknown_value`
- `test_artifact_responses_serialize_category_and_object_metadata`
- `test_artifact_classification_rejects_unknown_value`

Assert the exact global defaults, strict Pydantic input behavior, UUID/datetime serialization, and enum values from the spec.

- [ ] **Step 2: Run the new tests and verify RED**

Run: `uv run python -m unittest tests.test_source_contracts -v`

Expected: import failure for the missing storage config or source contracts.

- [ ] **Step 3: Add dependency and implement minimal contracts/configuration**

Run: `uv add python-multipart`

Implement:

```python
class ArtifactStorageConfig(BaseSettingsWrapper): ...

class SourceCategoryResponse(BaseModel): ...
class ArtifactObjectResponse(BaseModel): ...
class ArtifactResponse(BaseModel): ...
```

Use `Literal["local"]` or an equivalent stable string enum for the provider.
Add exact constants for 64 KiB chunks, the 25 MiB limit, initial statuses, and
`artifact.uploaded` audit events.

- [ ] **Step 4: Run focused tests and Ruff**

Run: `uv run python -m unittest tests.test_source_contracts -v && uv run ruff check config/v1/artifact_storage_config.py model/api/v1/source.py utils/v1`

Expected: all focused tests pass and Ruff reports no errors.

- [ ] **Step 5: Commit Task 1**

```bash
git add aiae_development/backend/config/v1/artifact_storage_config.py aiae_development/backend/model/api/v1/source.py aiae_development/backend/model/api/v1/__init__.py aiae_development/backend/utils/v1/constant.py aiae_development/backend/utils/v1/enum.py aiae_development/backend/.env.sample aiae_development/backend/pyproject.toml aiae_development/backend/uv.lock aiae_development/backend/tests/test_source_contracts.py
git commit -m "feat: add source intake contracts"
```

## Task 2: Source Category Seed And Read API

**Files:**
- Create: `aiae_development/backend/core/v1/services/source/__init__.py`
- Create: `aiae_development/backend/core/v1/services/source/source_category_seed_service.py`
- Create: `aiae_development/backend/core/v1/services/source/source_category_service.py`
- Create: `aiae_development/backend/core/v1/api/source/__init__.py`
- Create: `aiae_development/backend/core/v1/api/source/source_category_api.py`
- Create: `aiae_development/backend/scripts/seed_source_categories.py`
- Create: `aiae_development/backend/tests/test_source_categories.py`
- Modify: `aiae_development/backend/core/fastapi_blueprint.py`
- Modify: `aiae_development/backend/tests/test_application.py`

**Interfaces:**
- Consumes: `SourceCategory`, `SourceCategoryResponse`, `get_db`, and `get_current_principal`.
- Produces: `SourceCategorySeedService.seed(session: AsyncSession) -> int` and `SourceCategoryService.list_active(session: AsyncSession) -> list[SourceCategoryResponse]`.

- [ ] **Step 1: Write failing seed and service tests**

Add tests named:

- `test_seed_creates_exact_canonical_categories`
- `test_seed_is_idempotent_and_updates_known_reference_values`
- `test_seed_keeps_unknown_custom_categories`
- `test_list_active_excludes_inactive_categories_and_orders_by_label`

Assert all eight keys, exact extension arrays, `deferred` extraction strategy,
human-review flag, active filtering, and deterministic ordering.

- [ ] **Step 2: Run service tests and verify RED**

Run: `uv run python -m unittest tests.test_source_categories.SourceCategorySeedTests -v`

Expected: import failure for `SourceCategorySeedService`.

- [ ] **Step 3: Implement category seed and read service**

Keep canonical definitions in one immutable tuple in
`source_category_seed_service.py`. Upsert only the eight known keys and leave
unknown records untouched. Commit inside `seed`; rollback on every exception.

- [ ] **Step 4: Run service tests and verify GREEN**

Run: `uv run python -m unittest tests.test_source_categories.SourceCategorySeedTests tests.test_source_categories.SourceCategoryServiceTests -v`

Expected: all service tests pass.

- [ ] **Step 5: Write failing category route and blueprint tests**

Add:

- `test_source_category_route_returns_standard_contract`
- Update `test_openapi_contains_exact_unique_foundation_routes` to require
  `GET /api/v1/source-categories` exactly once.
- Extend `test_fastapi_blueprint_owns_router_composition` to confirm the source
  package exports no router.

- [ ] **Step 6: Run route tests and verify RED**

Run: `uv run python -m unittest tests.test_source_categories.SourceCategoryRouteTests tests.test_application.FoundationApplicationIntegrationTests.test_openapi_contains_exact_unique_foundation_routes -v`

Expected: the source route is absent.

- [ ] **Step 7: Implement route, script, and direct blueprint registration**

Define `router = APIRouter()` in `source_category_api.py`; import that concrete
module in `core/fastapi_blueprint.py` as `source_categories` and register it at
`/source-categories` with tag `Sources`. Keep source `__init__.py` files empty.

- [ ] **Step 8: Run Task 2 tests and Ruff**

Run: `uv run python -m unittest tests.test_source_categories tests.test_application.FoundationApplicationIntegrationTests.test_openapi_contains_exact_unique_foundation_routes -v && uv run ruff check .`

Expected: all selected tests pass and Ruff is clean.

- [ ] **Step 9: Commit Task 2**

```bash
git add aiae_development/backend/core/v1/services/source aiae_development/backend/core/v1/api/source aiae_development/backend/scripts/seed_source_categories.py aiae_development/backend/core/fastapi_blueprint.py aiae_development/backend/tests/test_source_categories.py aiae_development/backend/tests/test_application.py
git commit -m "feat: add source category reference API"
```

## Task 3: Local Artifact Storage Provider

**Files:**
- Create: `aiae_development/backend/core/v1/storage/__init__.py`
- Create: `aiae_development/backend/core/v1/storage/artifact_storage.py`
- Create: `aiae_development/backend/core/v1/storage/local_artifact_storage.py`
- Create: `aiae_development/backend/core/v1/storage/dependencies.py`
- Create: `aiae_development/backend/tests/test_local_artifact_storage.py`
- Modify: `aiae_development/backend/.gitignore`

**Interfaces:**
- Consumes: `ArtifactStorageConfig` and an asynchronous readable stream exposing `read(size: int) -> Awaitable[bytes]`.
- Produces: `StoredArtifactObject`, `ArtifactStorage.save(...)`, `ArtifactStorage.stream(object_key: str) -> AsyncIterator[bytes]`, `ArtifactStorage.delete(object_key: str) -> None`, and `get_artifact_storage() -> ArtifactStorage`.

- [ ] **Step 1: Write failing storage behavior tests**

Add tests named:

- `test_save_streams_file_and_returns_checksum_and_size`
- `test_save_rejects_empty_stream_and_removes_temporary_file`
- `test_save_rejects_size_over_limit_after_multiple_chunks`
- `test_generated_object_key_cannot_escape_storage_root`
- `test_stream_returns_saved_bytes_in_chunks`
- `test_stream_rejects_missing_object`
- `test_delete_is_idempotent`

Use `TemporaryDirectory`, a small fake async reader, and limits smaller than the
test streams. Assert no complete-read call and no partial files after failures.

- [ ] **Step 2: Run storage tests and verify RED**

Run: `uv run python -m unittest tests.test_local_artifact_storage -v`

Expected: import failure for the missing storage protocol/provider.

- [ ] **Step 3: Implement protocol, local provider, and dependency factory**

Define exact methods:

```python
async def save(
    self,
    *,
    object_key: str,
    content: AsyncReadable,
    content_type: str,
) -> StoredArtifactObject: ...

def stream(self, object_key: str) -> AsyncIterator[bytes]: ...
async def delete(self, object_key: str) -> None: ...
```

Resolve every object under `Path(root).resolve()`, reject escaped paths, write
to a sibling `.uploading-<uuid>` file, calculate SHA-256 incrementally, then use
an atomic replace. Generate `blob_version_id` per successful save.

- [ ] **Step 4: Run storage tests and Ruff**

Run: `uv run python -m unittest tests.test_local_artifact_storage -v && uv run ruff check core/v1/storage tests/test_local_artifact_storage.py`

Expected: all storage tests pass and Ruff is clean.

- [ ] **Step 5: Commit Task 3**

```bash
git add aiae_development/backend/core/v1/storage aiae_development/backend/tests/test_local_artifact_storage.py aiae_development/backend/.gitignore
git commit -m "feat: add local artifact storage"
```

## Task 4: Governed Artifact Upload

**Files:**
- Create: `aiae_development/backend/core/v1/services/source/artifact_service.py`
- Create: `aiae_development/backend/core/v1/api/source/artifact_api.py`
- Create: `aiae_development/backend/tests/test_artifact_api.py`
- Modify: `aiae_development/backend/core/fastapi_blueprint.py`
- Modify: `aiae_development/backend/tests/test_application.py`

**Interfaces:**
- Consumes: `ArtifactStorage`, `CurrentPrincipal`, `UploadFile`, existing `Artifact`, `ArtifactObject`, `AuditEvent`, `System`, `SystemVersion`, and `AccessAssignment` models.
- Produces: `ArtifactService.upload(session, principal, system_id, file, source_category_key, system_version_id, classification, correlation_id, storage) -> ArtifactResponse` and `POST /api/v1/systems/{system_id}/artifacts`.

- [ ] **Step 1: Write failing upload service tests**

Add tests named:

- `test_upload_writes_artifact_object_and_correlated_audit`
- `test_upload_defaults_to_working_version_and_internal_classification`
- `test_upload_rejects_inactive_or_unknown_category`
- `test_upload_rejects_extension_not_allowed_for_category`
- `test_upload_rejects_version_from_another_system`
- `test_upload_rejects_read_only_system_role`
- `test_upload_hides_missing_and_inaccessible_system`
- `test_database_failure_deletes_stored_object`

Assert exact initial database statuses and that the stored checksum/size match
the uploaded bytes. Use a real temporary local provider; mock only the forced
database failure boundary.

- [ ] **Step 2: Run upload service tests and verify RED**

Run: `uv run python -m unittest tests.test_artifact_api.ArtifactUploadServiceTests -v`

Expected: import failure for `ArtifactService`.

- [ ] **Step 3: Implement minimal upload service**

Use one scoped system/role query and one category/version query. Generate UUIDs
for the artifact and object before storage so the service creates the object key
without trusting the filename. Store the object, add both metadata rows and one
audit event, commit, and call `storage.delete` on every post-storage exception.

- [ ] **Step 4: Run upload service tests and verify GREEN**

Run: `uv run python -m unittest tests.test_artifact_api.ArtifactUploadServiceTests -v`

Expected: all upload service tests pass.

- [ ] **Step 5: Write failing multipart route and blueprint tests**

Add `test_upload_route_accepts_multipart_and_returns_standard_contract`; extend
the OpenAPI test with `POST /api/v1/systems/{system_id}/artifacts` exactly once.

- [ ] **Step 6: Run route tests and verify RED**

Run: `uv run python -m unittest tests.test_artifact_api.ArtifactUploadRouteTests tests.test_application.FoundationApplicationIntegrationTests.test_openapi_contains_exact_unique_foundation_routes -v`

Expected: upload route is absent.

- [ ] **Step 7: Implement upload route and direct blueprint registration**

Use `File` and `Form` parameters, inject the configured storage provider, and
delegate all business behavior to `ArtifactService.upload`. Import
`artifact_api.router` directly in the blueprint under `/systems` with tag
`Sources`.

- [ ] **Step 8: Run Task 4 tests and route-size check**

Run: `uv run python -m unittest tests.test_artifact_api tests.test_application.FoundationApplicationIntegrationTests.test_openapi_contains_exact_unique_foundation_routes -v && find core/v1/api -name '*_api.py' -exec sh -c 'test "$(wc -l < "$1")" -lt 200' _ {} \;`

Expected: all tests pass and every route module is below 200 lines.

- [ ] **Step 9: Commit Task 4**

```bash
git add aiae_development/backend/core/v1/services/source/artifact_service.py aiae_development/backend/core/v1/api/source/artifact_api.py aiae_development/backend/core/fastapi_blueprint.py aiae_development/backend/tests/test_artifact_api.py aiae_development/backend/tests/test_application.py
git commit -m "feat: add governed source upload"
```

## Task 5: Artifact List, Detail, And Download

**Files:**
- Modify: `aiae_development/backend/core/v1/services/source/artifact_service.py`
- Modify: `aiae_development/backend/core/v1/api/source/artifact_api.py`
- Modify: `aiae_development/backend/tests/test_artifact_api.py`
- Modify: `aiae_development/backend/tests/test_application.py`

**Interfaces:**
- Consumes: Task 4 `ArtifactService` and storage protocol.
- Produces: `ArtifactService.list_visible(...) -> Page[ArtifactResponse]`, `ArtifactService.get_visible(...) -> ArtifactResponse`, `ArtifactService.get_content(...) -> ArtifactDownload`, and three GET routes from the spec.

- [ ] **Step 1: Write failing read-service tests**

Add tests named:

- `test_list_returns_only_system_artifacts_with_fixed_query_count`
- `test_list_uses_latest_object_without_duplicate_artifacts`
- `test_detail_hides_artifact_from_another_system`
- `test_detail_returns_category_and_current_object_metadata`
- `test_download_streams_original_bytes_and_filename`
- `test_download_returns_not_found_when_object_is_missing`
- `test_active_read_only_roles_can_read_and_download`

Populate multiple systems, versions, artifacts, and object versions. Assert list
ordering by newest upload, pagination metadata, constant query count, and the
same not-found behavior for missing/hidden records.

- [ ] **Step 2: Run read-service tests and verify RED**

Run: `uv run python -m unittest tests.test_artifact_api.ArtifactReadServiceTests -v`

Expected: missing list/detail/content methods.

- [ ] **Step 3: Implement list, detail, and content services**

Use a correlated latest-object subquery ordered by `created_at DESC, id DESC`.
Return one row per artifact, join category and creator metadata in the same data
query, and use a separate count query only for list pagination. `get_content`
returns metadata plus `storage.stream(object_key)` without loading bytes.

- [ ] **Step 4: Run read-service tests and verify GREEN**

Run: `uv run python -m unittest tests.test_artifact_api.ArtifactReadServiceTests -v`

Expected: all read-service tests pass.

- [ ] **Step 5: Write failing route and exact OpenAPI tests**

Add route tests for list, detail, and streamed content. Extend exact OpenAPI
expectations with the three GET paths from the spec.

- [ ] **Step 6: Run route tests and verify RED**

Run: `uv run python -m unittest tests.test_artifact_api.ArtifactReadRouteTests tests.test_application.FoundationApplicationIntegrationTests.test_openapi_contains_exact_unique_foundation_routes -v`

Expected: read routes are absent.

- [ ] **Step 7: Implement read/download routes**

Return `APIResponse[Page[ArtifactResponse]]` and
`APIResponse[ArtifactResponse]` for JSON routes. Return `StreamingResponse` for
content with the stored content type and RFC 5987-safe `Content-Disposition`
filename handling.

- [ ] **Step 8: Run Task 5 tests and Ruff**

Run: `uv run python -m unittest tests.test_artifact_api tests.test_application.FoundationApplicationIntegrationTests.test_openapi_contains_exact_unique_foundation_routes -v && uv run ruff check .`

Expected: all selected tests pass and Ruff is clean.

- [ ] **Step 9: Commit Task 5**

```bash
git add aiae_development/backend/core/v1/services/source/artifact_service.py aiae_development/backend/core/v1/api/source/artifact_api.py aiae_development/backend/tests/test_artifact_api.py aiae_development/backend/tests/test_application.py
git commit -m "feat: add artifact read and download APIs"
```

## Task 6: Development Seed, Documentation, And Full Verification

**Files:**
- Modify: `aiae_development/backend/README.md`
- Modify: `aiae_development/backend/tests/test_application.py`
- Modify: `aiae_development/backend/tests/test_source_categories.py`
- Modify: `aiae_development/backend/tests/test_artifact_api.py`

**Interfaces:**
- Consumes: all source-intake APIs, services, storage, and seed commands.
- Produces: verified development database reference rows and operator instructions.

- [ ] **Step 1: Add final boundary tests**

Pin these system-level assertions:

- No source package `__init__.py` exports a router.
- No upload route exists outside the direct blueprint registrations.
- Unsupported scanning/extraction success states are never written by upload.
- The source list does not expose local absolute filesystem paths.
- Every API route module remains below 200 lines.

- [ ] **Step 2: Run boundary tests**

Run: `uv run python -m unittest tests.test_application tests.test_source_categories tests.test_artifact_api -v`

Expected: all boundary tests pass.

- [ ] **Step 3: Update operator documentation**

Document:

```bash
uv run python -m scripts.seed_source_categories
uv run uvicorn fastapi_application:application --reload --host 127.0.0.1 --port 8000
```

State the local `.data/artifacts` location, 25 MiB limit, accepted categories,
truthful pending/not-scanned statuses, and that local storage is development
only.

- [ ] **Step 4: Apply the reference seed to the development database**

Run: `uv run python -m scripts.seed_source_categories`

Expected: reports eight canonical source categories created or synchronized.

- [ ] **Step 5: Verify database records without exposing credentials**

Run a small async SQLAlchemy read using `config.v1.database.database` and print
only category key, active flag, extraction strategy, and total count.

Expected: exactly eight known active keys use `deferred`; unknown custom keys,
if any, remain untouched.

- [ ] **Step 6: Run complete verification**

Run:

```bash
uv run python -m unittest discover -s tests -v
uv run ruff check .
uv run alembic -c alembic.ini current
uv run alembic -c alembic.ini check
find core/v1/api -name '*_api.py' -exec sh -c 'test "$(wc -l < "$1")" -lt 200' _ {} \;
```

Expected: all tests pass, Ruff is clean, Alembic reports
`20261014_02 (head)`, no upgrade operations are detected, and all route modules
are below 200 lines.

- [ ] **Step 7: Run a live API smoke test**

Start Uvicorn on an available local port, then verify health, category list,
multipart upload of a small temporary `.txt` BRD, artifact list/detail, and
downloaded bytes. Delete only the smoke-test database records and local object
after verification.

Expected: every request succeeds, downloaded bytes match the upload checksum,
and cleanup leaves no smoke-test object.

- [ ] **Step 8: Commit Task 6**

```bash
git add aiae_development/backend/README.md aiae_development/backend/tests
git commit -m "docs: complete source intake verification"
```
