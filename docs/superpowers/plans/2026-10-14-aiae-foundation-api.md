# AIAE Foundation API Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver the fixed-workspace AIAE foundation APIs for development identity, workspace membership, least-privilege systems, system membership, and system versions.

**Architecture:** Thin FastAPI routers call async domain services that own authorization, set-based SQL, and transaction boundaries. A deployment seed creates the fixed India workspace and development administrator; an identity dependency resolves that configured user today and can be replaced by Microsoft Entra validation later without changing service authorization.

**Tech Stack:** Python 3.14.7, FastAPI, Pydantic 2, SQLAlchemy 2 async, PostgreSQL, Alembic, unittest, HTTPX, uv, Ruff

**Spec:** `docs/superpowers/specs/2026-10-14-aiae-foundation-api-design.md`

## Global Constraints

- Use one fixed deployment-owned workspace; do not add workspace create or delete APIs.
- Do not build passwords, login, registration, JWT, refresh-token, logout, or user-selectable impersonation.
- Permit development identity only when both authentication mode and application environment are `development`.
- Use `model/api/v1/__init__.py` for generic API response and page envelopes.
- Keep each route module under 200 physical lines and business logic out of routes.
- Put request/response models in `model/api/v1`, enums in `utils/v1/enum.py`, constants in `utils/v1/constant.py`, and narrow reusable functions in named utility modules.
- Use async SQLAlchemy for all request database I/O and one service-owned commit per write operation.
- Use set-based joins and bounded pagination; do not introduce lazy relationships or per-row database queries.
- Hide inaccessible systems with `404`, not `403`, so existence is not disclosed.
- Store only Microsoft identity references; never store passwords, provider tokens, or secret values.
- Preserve unrelated changes in the `lead_nurturing` submodule and any pre-existing workspace files.
- Follow PEP 8, project Ruff rules, explicit type annotations, and red-green-refactor development.

## Review Focus

- A development identity configuration used with a non-development environment must fail during settings validation; Task 1 tests this exact combination.
- Concurrent or repeated role assignment must not create duplicate workspace or system memberships; Tasks 2 and 4 test database uniqueness and service reactivation.
- A non-admin workspace member querying an unassigned system must receive the same `404` as a nonexistent system; Task 5 tests both paths.
- A system creation failure after inserting the system must roll back the system, version, assignments, and audit records together; Task 5 tests the failure boundary.
- Listing many members or systems must keep a constant query count; Tasks 4 and 5 assert query ceilings with session instrumentation.

---

## File Map

### Existing files to modify

- `aiae_development/backend/.env.sample`: document foundation settings.
- `aiae_development/backend/pyproject.toml`: add email validation and HTTP API test dependencies.
- `aiae_development/backend/uv.lock`: lock dependency changes.
- `aiae_development/backend/core/v1/api/__init__.py`: register domain routers.
- `aiae_development/backend/fastapi_application.py`: register domain exception handlers.
- `aiae_development/backend/model/api/v1/__init__.py`: expose `APIResponse[T]` and `Page[T]`.
- `aiae_development/backend/utils/v1/constant.py`: fixed defaults, limits, and event names.
- `aiae_development/backend/utils/v1/enum.py`: shared string enums.
- `aiae_development/backend/utils/v1/errors.py`: domain exceptions.

### Files to create

- `aiae_development/backend/config/v1/foundation_config.py`
- `aiae_development/backend/model/api/v1/auth.py`
- `aiae_development/backend/model/api/v1/workspace.py`
- `aiae_development/backend/model/api/v1/system.py`
- `aiae_development/backend/utils/v1/permissions.py`
- `aiae_development/backend/utils/v1/request_context.py`
- `aiae_development/backend/core/v1/api/auth/__init__.py`
- `aiae_development/backend/core/v1/api/auth/auth_api.py`
- `aiae_development/backend/core/v1/api/workspace/__init__.py`
- `aiae_development/backend/core/v1/api/workspace/workspace_api.py`
- `aiae_development/backend/core/v1/api/system/__init__.py`
- `aiae_development/backend/core/v1/api/system/system_api.py`
- `aiae_development/backend/core/v1/services/auth/__init__.py`
- `aiae_development/backend/core/v1/services/auth/auth_service.py`
- `aiae_development/backend/core/v1/services/workspace/__init__.py`
- `aiae_development/backend/core/v1/services/workspace/access_service.py`
- `aiae_development/backend/core/v1/services/workspace/workspace_service.py`
- `aiae_development/backend/core/v1/services/system/__init__.py`
- `aiae_development/backend/core/v1/services/system/system_service.py`
- `aiae_development/backend/core/v1/services/system/version_service.py`
- `aiae_development/backend/core/v1/services/foundation_seed_service.py`
- `aiae_development/backend/scripts/__init__.py`
- `aiae_development/backend/scripts/seed_foundation.py`
- `aiae_development/backend/alembic/versions/20261014_02_unique_access_assignments.py`
- `aiae_development/backend/tests/test_foundation_contracts.py`
- `aiae_development/backend/tests/test_foundation_seed.py`
- `aiae_development/backend/tests/test_auth_api.py`
- `aiae_development/backend/tests/test_workspace_api.py`
- `aiae_development/backend/tests/test_system_api.py`
- `aiae_development/backend/tests/test_system_versions_api.py`
- `aiae_development/backend/tests/foundation_fakes.py`

---

### Task 1: Foundation Configuration, Contracts, and Errors

**Files:**
- Create: `aiae_development/backend/config/v1/foundation_config.py`
- Create: `aiae_development/backend/model/api/v1/auth.py`
- Create: `aiae_development/backend/model/api/v1/workspace.py`
- Create: `aiae_development/backend/model/api/v1/system.py`
- Create: `aiae_development/backend/utils/v1/permissions.py`
- Create: `aiae_development/backend/utils/v1/request_context.py`
- Create: `aiae_development/backend/tests/test_foundation_contracts.py`
- Modify: `aiae_development/backend/.env.sample`
- Modify: `aiae_development/backend/model/api/v1/__init__.py`
- Modify: `aiae_development/backend/utils/v1/constant.py`
- Modify: `aiae_development/backend/utils/v1/enum.py`
- Modify: `aiae_development/backend/utils/v1/errors.py`
- Modify: `aiae_development/backend/pyproject.toml`
- Modify: `aiae_development/backend/uv.lock`

**Interfaces:**
- Consumes: `BaseSettingsWrapper` and existing database UUID conventions.
- Produces: `FoundationConfig`, `foundation_config`, `APIResponse[T]`, `Page[T]`, domain request/response models, `CurrentPrincipal`, enums, permission helpers, correlation-ID helper, and typed domain errors.

- [ ] **Step 1: Write failing configuration and contract tests**

Add tests that assert:

- `FoundationConfig(AUTH_MODE="development", APP_ENVIRONMENT="production", ...)` raises a Pydantic validation error;
- default workspace values are `india`, `IN`, `development`, and `active`;
- no request model accepts an unknown field;
- role and status inputs reject values outside their enums;
- `Page[T]` contains `items`, `total`, `limit`, and `offset`;
- standard success and error envelopes serialize with `success`, `message`, `data`, and `status_code`; and
- `can_view_system()` grants workspace admins and active system assignees only.

- [ ] **Step 2: Run the focused tests and verify the expected missing-contract failures**

Run: `.venv/bin/python -m unittest tests.test_foundation_contracts -v`

Expected: FAIL because the foundation settings, enums, models, and permission helpers do not exist.

- [ ] **Step 3: Implement settings, enums, constants, errors, models, and utilities**

Required definitions include:

```python
class FoundationConfig(BaseSettingsWrapper):
    AUTH_MODE: AuthMode = AuthMode.DEVELOPMENT
    APP_ENVIRONMENT: str = "development"
    AIAE_WORKSPACE_KEY: str = "india"
    AIAE_REGION_CODE: str = "IN"
    AIAE_WORKSPACE_ENVIRONMENT: str = "development"
    DEV_IDENTITY_TENANT_ID: str = "local-development"
    DEV_IDENTITY_OBJECT_ID: str = "local-admin"
    DEV_IDENTITY_EMAIL: EmailStr = "aiae-admin@example.invalid"

class APIResponse[DataT](BaseModel): ...
class Page[DataT](BaseModel): ...
class CurrentPrincipal(BaseModel): ...
def can_view_system(*, workspace_role: RoleKey | None, system_roles: set[RoleKey]) -> bool: ...
def get_request_correlation_id(request: Request) -> UUID: ...
```

Use `ConfigDict(extra="forbid", str_strip_whitespace=True)` on request models.
Add `email-validator>=2.2,<3` to runtime dependencies and `httpx>=0.28,<1` to the dev group, then run `uv lock` and `uv sync`.

- [ ] **Step 4: Run focused tests and Ruff**

Run: `.venv/bin/python -m unittest tests.test_foundation_contracts -v`

Run: `.venv/bin/ruff check config/v1 model/api/v1 utils/v1 tests/test_foundation_contracts.py`

Expected: both commands pass.

- [ ] **Step 5: Commit Task 1**

```bash
git add aiae_development/backend
git commit -m "feat: add AIAE foundation API contracts"
```

### Task 2: Assignment Uniqueness and Foundation Seed

**Files:**
- Create: `aiae_development/backend/alembic/versions/20261014_02_unique_access_assignments.py`
- Create: `aiae_development/backend/core/v1/services/foundation_seed_service.py`
- Create: `aiae_development/backend/scripts/__init__.py`
- Create: `aiae_development/backend/scripts/seed_foundation.py`
- Create: `aiae_development/backend/tests/test_foundation_seed.py`
- Modify: `aiae_development/backend/model/database/v1/access_assignment.py`
- Modify: `aiae_development/backend/tests/test_database_models.py`
- Modify: `aiae_development/backend/tests/test_alembic_schema.py`

**Interfaces:**
- Consumes: `FoundationConfig`, `Workspace`, `User`, `AccessAssignment`, `AuditEvent`, and async database manager.
- Produces: `FoundationSeedService.seed(session, config) -> SeedResult` and executable `python -m scripts.seed_foundation`.

- [ ] **Step 1: Write failing model, migration, and seed tests**

Assert that:

- metadata has named PostgreSQL partial unique indexes
  `uq_access_assignments_user_workspace_role` and
  `uq_access_assignments_user_system_role`;
- migration `20261014_02` creates and drops both indexes with the exact non-null
  predicates;
- a first seed creates one workspace, one development user, one active primary
  `workspace_admin` assignment, and one audit event;
- a repeated seed returns the same IDs and creates no duplicates; and
- conflicting configured identity values raise `ConflictError` without changing
  existing records.

- [ ] **Step 2: Run focused tests and verify failure**

Run: `.venv/bin/python -m unittest tests.test_database_models tests.test_alembic_schema tests.test_foundation_seed -v`

Expected: FAIL for missing partial indexes, migration, and seed service.

- [ ] **Step 3: Implement the indexes, migration, seed service, and command**

Use `postgresql_where` on model indexes and `postgresql_where=sa.text(...)` in
the immutable migration. The seed service uses explicit selects, `flush()`, one
commit, and rollback through the database session context on failure.

- [ ] **Step 4: Run focused tests, offline SQL checks, and Ruff**

Run: `.venv/bin/python -m unittest tests.test_database_models tests.test_alembic_schema tests.test_foundation_seed -v`

Run: `.venv/bin/alembic -c alembic.ini upgrade head --sql > /tmp/aiae-foundation.sql`

Run: `.venv/bin/ruff check model/database/v1 core/v1/services/foundation_seed_service.py scripts tests`

Expected: tests and Ruff pass; offline SQL contains revision `20261014_02` and both partial unique indexes.

- [ ] **Step 5: Commit Task 2**

```bash
git add aiae_development/backend
git commit -m "feat: seed the fixed AIAE workspace"
```

### Task 3: Development Identity and Current-User API

**Files:**
- Create: `aiae_development/backend/core/v1/api/auth/__init__.py`
- Create: `aiae_development/backend/core/v1/api/auth/auth_api.py`
- Create: `aiae_development/backend/core/v1/services/auth/__init__.py`
- Create: `aiae_development/backend/core/v1/services/auth/auth_service.py`
- Create: `aiae_development/backend/tests/foundation_fakes.py`
- Create: `aiae_development/backend/tests/test_auth_api.py`
- Modify: `aiae_development/backend/core/v1/api/__init__.py`

**Interfaces:**
- Consumes: `FoundationConfig`, `CurrentPrincipal`, `User`, `Workspace`, `AccessAssignment`, and `get_db()`.
- Produces: `AuthService.resolve_current_principal(session) -> CurrentPrincipal`, FastAPI dependency `get_current_principal()`, and `GET /api/v1/auth/me`.

- [ ] **Step 1: Write failing identity service and route tests**

Test that one joined query resolves the configured active user, fixed workspace,
and active workspace role; inactive users, revoked assignments, missing seeds,
and ambiguous duplicate active assignments return typed authentication errors.
Test `GET /auth/me` through dependency overrides and assert the generic response
contract and accessible-system count.

- [ ] **Step 2: Run the focused tests and verify failure**

Run: `.venv/bin/python -m unittest tests.test_auth_api -v`

Expected: FAIL because the auth service, dependency, router, and route are absent.

- [ ] **Step 3: Implement identity resolution and the thin auth route**

Use one explicit join across `users`, `access_assignments`, and `workspaces`.
`auth_api.py` must remain below 200 lines and contain no SQL.

- [ ] **Step 4: Run focused tests, route line check, and Ruff**

Run: `.venv/bin/python -m unittest tests.test_auth_api -v`

Run: `test "$(wc -l < core/v1/api/auth/auth_api.py)" -lt 200`

Run: `.venv/bin/ruff check core/v1/api/auth core/v1/services/auth tests/test_auth_api.py tests/foundation_fakes.py`

Expected: all commands pass.

- [ ] **Step 5: Commit Task 3**

```bash
git add aiae_development/backend
git commit -m "feat: add development identity API"
```

### Task 4: Fixed Workspace and Membership APIs

**Files:**
- Create: `aiae_development/backend/core/v1/api/workspace/__init__.py`
- Create: `aiae_development/backend/core/v1/api/workspace/workspace_api.py`
- Create: `aiae_development/backend/core/v1/services/workspace/__init__.py`
- Create: `aiae_development/backend/core/v1/services/workspace/access_service.py`
- Create: `aiae_development/backend/core/v1/services/workspace/workspace_service.py`
- Create: `aiae_development/backend/tests/test_workspace_api.py`
- Modify: `aiae_development/backend/core/v1/api/__init__.py`

**Interfaces:**
- Consumes: current-principal dependency, workspace API models, role enums, assignment uniqueness, audit event model, and correlation-ID helper.
- Produces: `WorkspaceService.get_current()`, `AccessService.list_workspace_members()`, `add_workspace_member()`, `update_workspace_member()`, `revoke_workspace_member()`, and five `/workspace` endpoints.

- [ ] **Step 1: Write failing workspace service and route tests**

Cover workspace retrieval; bounded pagination; one list query plus one count query;
admin-only writes; identity reuse by `(tenant_id, object_id)`; conflicting email;
new assignment; revoked assignment reactivation; role/status update; idempotent
revoke; self-revocation rejection for the only active workspace admin; and an
audit event in every successful write transaction.

- [ ] **Step 2: Run focused tests and verify failure**

Run: `.venv/bin/python -m unittest tests.test_workspace_api -v`

Expected: FAIL for missing workspace services and router.

- [ ] **Step 3: Implement set-based services and thin workspace routes**

Member listing returns `Page[WorkspaceMemberResponse]`. Writes catch expected
`IntegrityError`, roll back, and raise `ConflictError` without exposing database
text. Reactivation updates the existing assignment instead of inserting another.

- [ ] **Step 4: Run focused tests, query ceilings, line check, and Ruff**

Run: `.venv/bin/python -m unittest tests.test_workspace_api -v`

Run: `test "$(wc -l < core/v1/api/workspace/workspace_api.py)" -lt 200`

Run: `.venv/bin/ruff check core/v1/api/workspace core/v1/services/workspace tests/test_workspace_api.py`

Expected: all commands pass and the list-query test reports exactly two SQL executions regardless of member count.

- [ ] **Step 5: Commit Task 4**

```bash
git add aiae_development/backend
git commit -m "feat: add fixed workspace membership APIs"
```

### Task 5: System Creation, Visibility, Detail, and Update APIs

**Files:**
- Create: `aiae_development/backend/core/v1/api/system/__init__.py`
- Create: `aiae_development/backend/core/v1/api/system/system_api.py`
- Create: `aiae_development/backend/core/v1/services/system/__init__.py`
- Create: `aiae_development/backend/core/v1/services/system/system_service.py`
- Create: `aiae_development/backend/tests/test_system_api.py`
- Modify: `aiae_development/backend/core/v1/api/__init__.py`

**Interfaces:**
- Consumes: current principal, system API models, system and assignment models, audit model, enums, domain errors, and request correlation ID.
- Produces: `SystemService.create()`, `list_visible()`, `get_visible()`, `update()`, and four `/systems` endpoints.

- [ ] **Step 1: Write failing system behavior tests**

Test that:

- only a workspace admin can create a system;
- creation atomically writes the system, draft version 1, working-version pointer,
  creator `technical_owner` assignment when absent, requested owner assignments,
  and audit events;
- duplicate owners are rejected before database writes;
- owners must be active fixed-workspace members;
- a forced failure after system flush leaves all related tables unchanged;
- admins list all fixed-workspace systems while other users list only actively
  assigned systems;
- system listing uses one data query plus one count query for any result size;
- inaccessible and nonexistent system detail both return `NotFoundError`; and
- update permits only defined status and lifecycle-stage transitions.

- [ ] **Step 2: Run focused tests and verify failure**

Run: `.venv/bin/python -m unittest tests.test_system_api -v`

Expected: FAIL because the system service and routes are absent.

- [ ] **Step 3: Implement transactional system services and routes**

Use access-filtered SQL rather than fetching then authorizing. Rely on the
existing `(workspace_id, system_key)` unique constraint for concurrency, convert
its expected race to `409 Conflict`, use `flush()` for IDs, and commit once.
`system_api.py` contains HTTP declarations only and remains below 200 lines.

- [ ] **Step 4: Run focused tests, query ceilings, line check, and Ruff**

Run: `.venv/bin/python -m unittest tests.test_system_api -v`

Run: `test "$(wc -l < core/v1/api/system/system_api.py)" -lt 200`

Run: `.venv/bin/ruff check core/v1/api/system core/v1/services/system/system_service.py tests/test_system_api.py`

Expected: all commands pass.

- [ ] **Step 5: Commit Task 5**

```bash
git add aiae_development/backend
git commit -m "feat: add governed system APIs"
```

### Task 6: System Membership and Version APIs

**Files:**
- Create: `aiae_development/backend/core/v1/services/system/version_service.py`
- Create: `aiae_development/backend/tests/test_system_versions_api.py`
- Modify: `aiae_development/backend/core/v1/api/system/system_api.py`
- Modify: `aiae_development/backend/core/v1/services/workspace/access_service.py`

**Interfaces:**
- Consumes: Task 5 visible-system authorization, current principal, assignment uniqueness, version models, and system API contracts.
- Produces: `AccessService.list_system_members()`, `add_system_member()`, `VersionService.list_versions()`, `create_version()`, `activate_working_version()`, and five nested system endpoints.

- [ ] **Step 1: Write failing membership and version tests**

Cover one-query system-member listing; member must already have active workspace
access; workspace admin or primary business/technical owner can manage system
members; revoked assignment reactivation; exact system authorization; ordered
version listing; concurrent-safe next version allocation under `FOR UPDATE`;
lineage through `based_on_id`; rejection of a base version from another system;
and activation of only draft, review, or approved versions belonging to the
system.

- [ ] **Step 2: Run focused tests and verify failure**

Run: `.venv/bin/python -m unittest tests.test_system_versions_api -v`

Expected: FAIL for missing system-member and version service behavior.

- [ ] **Step 3: Implement membership and version services and routes**

Split route declarations into private registration functions inside the same
module if needed, but keep `system_api.py` below 200 physical lines. If that is
not possible without obscuring behavior, create `system_member_api.py` and
`system_version_api.py` in the same category folder and include all three in
`system/__init__.py`; each file must remain below 200 lines.

- [ ] **Step 4: Run focused tests, line checks, and Ruff**

Run: `.venv/bin/python -m unittest tests.test_system_versions_api -v`

Run: `find core/v1/api/system -name '*_api.py' -exec sh -c 'test "$(wc -l < "$1")" -lt 200' _ {} \;`

Run: `.venv/bin/ruff check core/v1/api/system core/v1/services/system core/v1/services/workspace/access_service.py tests/test_system_versions_api.py`

Expected: all commands pass.

- [ ] **Step 5: Commit Task 6**

```bash
git add aiae_development/backend
git commit -m "feat: add system membership and version APIs"
```

### Task 7: Error Handling and Router Integration

**Files:**
- Modify: `aiae_development/backend/fastapi_application.py`
- Modify: `aiae_development/backend/core/v1/api/__init__.py`
- Modify: `aiae_development/backend/tests/test_application.py`
- Modify: `aiae_development/backend/tests/test_auth_api.py`
- Modify: `aiae_development/backend/tests/test_workspace_api.py`
- Modify: `aiae_development/backend/tests/test_system_api.py`
- Modify: `aiae_development/backend/tests/test_system_versions_api.py`

**Interfaces:**
- Consumes: all domain routers and typed errors from Tasks 1-6.
- Produces: registered `/api/v1/auth`, `/api/v1/workspace`, and `/api/v1/systems` routes with uniform error envelopes.

- [ ] **Step 1: Add failing application integration tests**

Assert route uniqueness in OpenAPI; exact expected methods and paths; no
workspace-create, login, registration, password, token, or logout routes;
uniform `400/401/403/404/409` error envelopes; request correlation IDs in
responses and audit writes; and route modules below 200 lines.

- [ ] **Step 2: Run integration tests and verify failure**

Run: `.venv/bin/python -m unittest tests.test_application tests.test_auth_api tests.test_workspace_api tests.test_system_api tests.test_system_versions_api -v`

Expected: FAIL until handlers and all routers are connected consistently.

- [ ] **Step 3: Register handlers and finalize router composition**

Use one shared handler for typed domain errors and preserve the existing internal
server handler. Do not catch broad exceptions in routes.

- [ ] **Step 4: Run all focused API tests and Ruff**

Run: `.venv/bin/python -m unittest tests.test_application tests.test_auth_api tests.test_workspace_api tests.test_system_api tests.test_system_versions_api -v`

Run: `.venv/bin/ruff check fastapi_application.py core model/api/v1 utils/v1 tests`

Expected: all commands pass.

- [ ] **Step 5: Commit Task 7**

```bash
git add aiae_development/backend
git commit -m "feat: integrate AIAE foundation routes"
```

### Task 8: Apply, Seed, and Verify the Complete Foundation

**Files:**
- Modify only if verification finds a demonstrated defect: files owned by Tasks 1-7 and the test reproducing that defect.

**Interfaces:**
- Consumes: completed migration, seed command, APIs, services, models, and configured development database.
- Produces: live database at the new head, one fixed workspace, one development administrator, and verified API behavior.

- [ ] **Step 1: Run pre-apply database checks**

Use read-only inspection to confirm revision `20261014_01`, detect duplicate
assignments that would block the partial unique indexes, and print only safe
counts and identifiers. Stop on conflicts; never print credentials.

- [ ] **Step 2: Apply the migration and run the explicit seed command**

Run: `.venv/bin/alembic -c alembic.ini upgrade head`

Run: `.venv/bin/python -m scripts.seed_foundation`

Expected: revision `20261014_02`; the seed reports created or already present
without exposing secrets.

- [ ] **Step 3: Verify live schema and seeded invariants**

Use a read-only async verification script to assert one configured workspace,
one configured development identity, one active primary `workspace_admin`
assignment, both partial unique indexes, and no new password/token columns or
tables.

- [ ] **Step 4: Run complete verification**

Run: `.venv/bin/python -m unittest discover -s tests -v`

Run: `.venv/bin/ruff check .`

Run: `.venv/bin/alembic -c alembic.ini current`

Run: `.venv/bin/alembic -c alembic.ini check`

Run: `find core/v1/api -name '*_api.py' -exec sh -c 'test "$(wc -l < "$1")" -lt 200' _ {} \;`

Expected: all tests pass, Ruff is clean, Alembic reports `20261014_02 (head)`
with no new upgrade operations, and every API module is below 200 lines.

- [ ] **Step 5: Perform final requirements and code-quality review**

Review the complete branch against the approved spec, with special attention to
authorization filters, transaction ownership, conflict handling, N+1 query
ceilings, secret safety, and absent authentication routes. Fix Critical and
Important findings test-first, rerun Step 4, and record any deferred Minor items.

- [ ] **Step 6: Commit verification corrections, if any**

```bash
git add aiae_development/backend
git commit -m "fix: complete AIAE foundation verification"
```

If Step 5 finds no defect, do not create an empty commit.
