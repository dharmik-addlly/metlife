# AIAE Foundation API Design

Date: 2026-10-14  
Status: Approved in conversation; pending written-spec review

## 1. Objective

Build the first usable AIAE backend API slice on the existing 23-table
PostgreSQL schema. The slice provides:

- one deployment-owned regional workspace;
- a development-only identity adapter while Microsoft Entra ID is unavailable;
- workspace membership and role administration;
- least-privilege system access;
- atomic system creation with version 1, ownership, and audit evidence; and
- system membership and version management.

The implementation must remain ready for Microsoft Entra ID without building a
temporary password or token system that would later need to be removed.

## 2. Current Constraints

- The deployment currently supports one region.
- The workspace is fixed and seeded; users cannot create or delete workspaces.
- Microsoft Entra ID is not provisioned yet.
- No external authentication, directory, email, storage, or monitoring service
  is required for this slice.
- AIAE stores external identity references only. It never stores Microsoft
  passwords, access tokens, or identity-provider secrets.
- Existing database models and Alembic revision `20261014_01` are the starting
  point.

## 3. Access Model

### 3.1 Fixed workspace

An idempotent foundation seed creates the configured workspace and development
administrator. Workspace values come from validated settings rather than API
request data. The initial values are expected to represent the India development
environment:

```text
workspace_key: india
region_code: IN
environment: development
status: active
```

The seed can run repeatedly without creating duplicates. It updates no existing
governed role or system data silently.

### 3.2 Development identity

In development mode, one configured identity is resolved from the database for
each authenticated request. It is seeded with a tenant ID, object ID, company
email, and active workspace-administrator assignment.

Development identity has these safeguards:

- it is enabled only when `AUTH_MODE=development`;
- the configured application environment must also be `development`;
- requests cannot select or impersonate arbitrary users through a header;
- no login, registration, password, JWT, refresh-token, or logout API exists;
- startup fails clearly if development identity is enabled outside development;
  and
- replacing the adapter with Entra validation does not change route or service
  authorization behavior.

The future Entra adapter will validate the identity-provider token, resolve the
user by `(tenant_id, object_id)`, update the verified email and last-login time,
and return the same internal current-user object used by development mode.

### 3.3 Visibility and permissions

System visibility follows least privilege:

- an active `workspace_admin` can view and manage every system in the fixed
  workspace;
- another active workspace member can enter the workspace but cannot see every
  system automatically;
- a non-administrator can view a system only with an active system-scoped access
  assignment; and
- inactive, revoked, suspended, or cross-workspace assignments never grant
  access.

Supported role keys are:

- `workspace_admin`
- `business_owner`
- `data_owner`
- `technical_owner`
- `reviewer`
- `operations_owner`

Only a workspace administrator can add, update, reactivate, or revoke workspace
members. Workspace administrators and a system's primary business or technical
owner can manage that system's members. System creation is restricted to a
workspace administrator.

## 4. API Structure

The API follows the existing repository convention of one category folder per
domain:

```text
core/v1/api/
  auth/
    __init__.py
    auth_api.py
  workspace/
    __init__.py
    workspace_api.py
  system/
    __init__.py
    system_api.py
```

Each API module remains below 200 physical lines. Route functions only:

1. declare the HTTP contract;
2. receive validated Pydantic data and dependencies;
3. call one service operation; and
4. return the standard API response.

Business rules, authorization decisions, transactions, and SQL queries do not
live in route modules.

## 5. Service Structure

```text
core/v1/services/
  auth/
    __init__.py
    auth_service.py
  workspace/
    __init__.py
    workspace_service.py
    access_service.py
  system/
    __init__.py
    system_service.py
```

Services receive an `AsyncSession` explicitly. They return Pydantic response
objects or small typed records rather than FastAPI responses. Domain exceptions
are translated to HTTP responses by shared exception handlers.

All write operations use one transaction boundary owned by the service. A route
never performs partial commits.

## 6. API Contracts

All endpoints use `/api/v1` and the generic `APIResponse[T]` model from
`model/api/v1/__init__.py`.

### 6.1 Identity

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/auth/me` | Return the current user, fixed workspace, workspace role, and accessible-system count |

### 6.2 Fixed workspace and members

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/workspace` | Return the configured workspace and the caller's active role |
| `GET` | `/workspace/members` | Return a paginated member list using one joined query plus one count query |
| `POST` | `/workspace/members` | Add or reactivate a Microsoft identity and workspace role atomically |
| `PATCH` | `/workspace/members/{assignment_id}` | Change role, primary-owner flag, or assignment status |
| `POST` | `/workspace/members/{assignment_id}/revoke` | Revoke the assignment without deleting history |

Adding a member accepts `tenant_id`, `object_id`, company email, role, and
primary-owner flag. It does not contact Microsoft. The values must be supplied
from an approved identity source. Existing identities are reused by tenant and
object ID; conflicting email or identity combinations return `409 Conflict`.

### 6.3 Systems

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/systems` | Return only systems visible to the caller, paginated without per-system queries |
| `POST` | `/systems` | Create a system, version 1, creator assignment, owner assignments, and audit records atomically |
| `GET` | `/systems/{system_id}` | Return one accessible system with working version and owners |
| `PATCH` | `/systems/{system_id}` | Update allowed status or current-stage fields |

System creation accepts the system key, market code, lifecycle template, and
initial owner assignments. The fixed workspace ID and creator ID always come
from trusted server context. The service creates:

1. the system record;
2. immutable system version 1;
3. the system's working-version pointer;
4. the creator's system assignment when one is not already supplied;
5. requested owner assignments; and
6. audit events tied to the request correlation ID.

Any failure rolls back the complete operation.

### 6.4 System members

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/systems/{system_id}/members` | Return assigned users and roles in one joined query |
| `POST` | `/systems/{system_id}/members` | Add or reactivate a system assignment for an existing workspace member |

A system member must first be an active member of the fixed workspace. System
membership never creates a new identity implicitly.

### 6.5 Versions

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/systems/{system_id}/versions` | List versions visible to the caller |
| `POST` | `/systems/{system_id}/versions` | Create the next version from an existing version |
| `POST` | `/systems/{system_id}/versions/{version_id}/activate` | Set an eligible version as the working version |

Version numbers are allocated under a row lock on the parent system to prevent
concurrent requests from creating duplicate numbers. Activating a working
version does not make it live and does not bypass later approval or release
flows.

## 7. API Models, Enums, Constants, and Utilities

Pydantic request and response models are split by API domain:

```text
model/api/v1/
  __init__.py       # APIResponse[T], Page[T]
  auth.py
  workspace.py
  system.py
```

Pydantic models use UUID and timezone-aware datetime values directly. Request
models reject unknown fields, trim bounded strings, validate role/status values,
and never expose ORM objects.

Shared definitions remain focused:

- `utils/v1/enum.py`: string enums for role, user status, assignment status,
  system status, lifecycle stage, version status, and authentication mode;
- `utils/v1/constant.py`: fixed defaults, maximum page size, and event names;
- `utils/v1/errors.py`: typed domain exceptions;
- `utils/v1/permissions.py`: permission checks over resolved assignments; and
- `utils/v1/request_context.py`: the current request correlation ID.

No file becomes a miscellaneous helper collection.

## 8. Database and Seed Changes

A second Alembic revision adds deterministic uniqueness for assignments:

- one workspace assignment per `(user_id, workspace_id, role_key)` when
  `workspace_id IS NOT NULL`; and
- one system assignment per `(user_id, system_id, role_key)` when
  `system_id IS NOT NULL`.

Revoked assignments are reactivated by updating the existing row. Historical
changes remain visible through `audit_events`.

An explicit idempotent seed command creates the fixed workspace, development
administrator, and administrator assignment. It is not an HTTP endpoint and is
not performed silently on every application startup.

## 9. Query and Transaction Rules

- All database I/O uses SQLAlchemy's asynchronous APIs.
- List endpoints are paginated with bounded `limit` and non-negative `offset`.
- Member lists use explicit joins between users and assignments.
- System lists use one access-filtered query and do not fetch members in a loop.
- System detail uses a bounded number of explicit set-based queries regardless
  of member count.
- Services use `flush()` to obtain generated IDs and call `commit()` once.
- Expected uniqueness races are converted to `409 Conflict` without leaking SQL
  or database details.
- Authorization filters are part of the query, preventing fetch-then-check data
  exposure.
- No lazy ORM relationship is introduced, avoiding accidental N+1 behavior.

## 10. Errors and Responses

The standard response shape is:

```json
{
  "success": true,
  "message": "System created.",
  "data": {},
  "status_code": 201
}
```

Expected errors use the same shape with `success: false`:

- `400` for invalid state changes;
- `401` when no current identity can be resolved;
- `403` for insufficient role or scope;
- `404` for resources absent from the caller's authorized scope; and
- `409` for identity, assignment, system-key, or version conflicts.

Error messages are plain language and never expose SQL, secrets, stack traces,
or whether an inaccessible system exists.

## 11. Audit Behavior

The following writes create audit events inside the same transaction:

- workspace member added, changed, reactivated, or revoked;
- system created or updated;
- system member added or reactivated;
- system version created; and
- working version activated.

Every event records the fixed workspace, optional system, acting user, subject,
event type, request correlation ID, and server timestamp.

## 12. Testing and Review

Implementation follows red-green-refactor development. Tests cover:

- configuration safeguards for development identity;
- idempotent foundation seeding;
- identity resolution and inactive-user rejection;
- workspace administrator and system-scope authorization;
- hidden-system behavior returning `404`;
- member add, conflict, update, reactivate, and revoke paths;
- atomic system creation and rollback;
- visibility-filtered and paginated system lists;
- version allocation and activation rules;
- standard success and error response contracts;
- query-count ceilings for list and detail operations;
- route modules remaining under 200 lines;
- Alembic model parity and a clean migration drift check; and
- existing application and database regression tests.

After each domain is implemented, its focused tests and Ruff run before moving
on. Final verification runs the complete backend suite, Ruff, Alembic current,
and Alembic check. The completed patch receives a separate requirements and
code-quality review before integration.

## 13. Out of Scope

This slice does not include:

- Microsoft Entra token validation or directory lookup;
- custom passwords, JWTs, registration, logout, or token revocation;
- multiple regional workspaces or workspace creation APIs;
- source upload and Blob Storage APIs;
- conversations, requirements, approvals, agents, tests, releases, or monitoring
  APIs;
- UI implementation; or
- production deployment and secret provisioning.

Those capabilities can reuse the identity, authorization, response, service,
transaction, and audit boundaries established here.
