# GitHub connection

## POC: enter a fine-grained PAT once

The browser's Build page links to `/systems/{system_id}/github`. A Technical Owner
or workspace administrator enters `owner/repository` and a fine-grained PAT. This is
separate from AIAE's username-or-email/password login; no Microsoft login is required.

Enable `GITHUB_PAT_ENABLED=true` and supply `GITHUB_TOKEN_ENCRYPTION_KEY`, generated
with `Fernet.generate_key()`. Inject this server-only key from Azure Key Vault or the
deployment secret store. Keep the same key across backend replicas and restarts.
Do not reuse the JWT signing key.

`POST /api/v1/systems/{system_id}/github/pat` accepts `token`,
`repository_full_name` and `base_branch` (only `development`). It verifies the live
GitHub user, repository access and existing development branch, then stores encrypted,
workspace/project-bound ciphertext. The token is not returned and never enters
model prompts or generated artifacts. Replacement overwrites the credential;
disconnect removes it from AIAE without revoking the user's token at GitHub.

Configure the token for only the selected repository, grant Contents and Pull requests
read/write, and set a short expiry. Connection checks cannot establish its exact write
permissions; future write operations must enforce those at their actual boundary.
Expiry/revocation blocks subsequent live checks and requires reconnection.
Organization policy may require PAT approval.

The token is entered once and reused until expiry, revocation or replacement. It is
not a single-use token. Classic PATs are rejected. PAT mode needs no GitHub App ID,
private key, OAuth callback or webhook secret. GitHub App support remains available
independently for longer-lived organizational use.

## GitHub App connection

The backend connects an AIAE system to a verified GitHub App installation and one
repository's existing `development` branch. It supports GitHub.com and reuses the
existing Technical Owner/workspace administrator boundary. AI-generated task content
does not decide credentials, repository permissions or protected branch policy.

Implemented: installation redirects, GitHub user authorization with PKCE, one-time
browser state, repository discovery, project binding, disconnection, audit records,
and signed, deduplicated webhook receipts. App tokens stay in request memory;
only App grants, metadata and hashes enter PostgreSQL. PAT credentials use the
separate encrypted storage described above. No API returns a stored GitHub token.

This milestone does **not** create task branches, push commits, open PRs, merge or
deploy. The local code-change pilot still uses its existing local repository grants.
Connecting GitHub does not switch that pilot to remote execution.

## Register the GitHub App

For backend origin `https://aiae-api.example.com`, configure:

| Setting | Value |
| --- | --- |
| User authorization callback URL | `https://aiae-api.example.com/api/v1/integrations/github/callback` |
| Setup URL | `https://aiae-api.example.com/api/v1/integrations/github/setup` |
| Request user authorization during installation | Unchecked; the setup endpoint initiates it with PKCE |
| Webhook URL | `https://aiae-api.example.com/api/v1/integrations/github/webhook` |
| Webhook secret | Random secret of at least 32 characters matching backend settings |
| Repository permissions | Metadata: read; Contents: read/write; Pull requests: read/write; Checks: read; Commit statuses: read |
| Events | Repository, Pull request, Check run, Check suite, Status; GitHub also delivers installation/installation-repository changes |
| Installation access | Select only intended repositories |

Generate the App private key and client secret. Keep credentials in deployment
secrets and mount the key outside the repository, readable only by the backend
account. No separate OAuth App is needed: this uses the GitHub App's own user
authorization flow. A setup `installation_id` alone is insufficient proof of access.

Copy the GitHub entries in `.env.sample` into deployment settings, supply the App
values and absolute private-key path, and enable `GITHUB_ENABLED=true`. Apply
`uv run alembic upgrade head` to the intended database during deployment. QA migrated
only temporary databases; the developer's existing database remains unchanged.

`GITHUB_FRONTEND_RETURN_URL` is an optional fixed UI page without query or fragment.
The callback redirects there with `?github_flow=<uuid>`. Without it, JSON instructs
the user to return to AIAE and complete the flow. HTTPS is required, except loopback
HTTP with `APP_ENVIRONMENT=development`. UI/API must share a site for SameSite=Lax
cookies; local ports should both use `localhost` or both use `127.0.0.1`. Cross-origin
browser requests must include credentials. Register the identical callback host.

Live webhooks require publicly reachable HTTPS. Configure proxy/access logs to omit
redirect query strings; local uvicorn can use `--no-access-log`. The application's
own logger records paths only. AIAE's username-or-email/password JWT login authenticates the
operator. GitHub connection does not implement or replace AIAE login.

## UI/API contract

Project paths start with `/api/v1/systems/{system_id}/github`. All require the
existing AIAE principal and return the existing `APIResponse` envelope.

| Method/suffix | Use |
| --- | --- |
| `GET` (no suffix) | Last recorded metadata and enabled flag |
| `POST /connect` | Sets HttpOnly flow cookie; returns flow ID, authorization URL and expiry |
| `GET /flows/{flow_id}` | Initiator-only progress: install, authorize, verified, complete, expired |
| `POST /complete` | Body `{"flow_id":"<uuid>"}`; confirms as original AIAE user/browser; clears cookie |
| `GET /repositories` | Live installation repositories intersected with the user's explicit writable grant |
| `PUT /repository` | Body `{"repository_id":101,"base_branch":"development"}` |
| `DELETE` (no suffix) | Disconnect project and cancel pending flows; shared App stays installed |

The UI sequence is Connect → navigate to `authorization_url` → GitHub installation
and authorization → return to AIAE → authenticated `/complete` → repository picker
→ bind. Polling status does not complete the connection. Retain the returned flow
ID to recover an interrupted redirect. Cancellation, expiry or callback errors
require a new flow. The App redirect UI remains separate from the PAT form.

Cookies are host-only, HttpOnly, SameSite=Lax, scoped to `/api/v1`, expire after 15
minutes and are Secure on HTTPS. State rotates between setup and authorization;
hashes bind it to the browser and project. Completion requires the original user
and current operator authority, including after a role change during redirects.

Only `development` is accepted and it must already exist. No route creates it,
changes protections or requests bypass. Discovery tokens have read-only
contents/metadata permissions; branch inspection narrows tokens to one repository.

## Webhooks and changing access

`POST /api/v1/integrations/github/webhook` requires `X-Hub-Signature-256`,
`X-GitHub-Delivery` and `X-GitHub-Event`. HMAC-SHA256 covers the bounded raw body,
verified before parsing or recording. Valid receipts return 202; invalid signatures
403, oversized bodies 413, and conflicting delivery-ID reuse 409. Identical retries
do not repeat side effects.

Installation/repository changes mark regional connections `verification_required`
and increment `access_revision`. Events cannot add grants or reactivate disconnected
projects. Listing/binding rechecks the live installation. Rebinding restores
connected status. Reconnect through user authorization to broaden repository grants.
Revoked user authorization disconnects that user's grants and cancels already
verified pending flows, even without an installation ID in the webhook.

The user repository grant is a connection-time snapshot, not continuous verification
of every later change to the user's GitHub role. The App installation is the ongoing
resource authority; explicit authorization revocation is handled by webhook. Status
is recorded metadata, not permission for a future build to proceed.

Receipts are append-only provider records with hashes, IDs and bounded machine
status. Raw bodies, comments and check logs are excluded. The receipt ledger has no
public listing API. Connection/flow tables have workspace RLS and composite
system/workspace foreign keys. Receiving a successful check never authorizes a merge.

## Build integration still required

The next milestone must consume approved requirement-linked tasks, test cases and
prototype versions. It needs durable task/branch/PR records, isolated execution,
worker-only repository-scoped write tokens, conflict handling, idempotent retries,
and GitHub checks queried for the exact candidate commit. Recheck installation,
repository grant and connection revision before every remote operation. Create
feature branches per task and PRs targeting `development`, honoring protections and
merge requirements. Implement this before exposing automatic merge controls.

## Verification

GitHub tests cover configuration, RSA signatures, fixed origins, safe failures,
pagination, token scoping, authorization, repository filtering, protected branches,
browser flow, revocation, webhook signatures and deduplication. Database tests need
a migrated disposable PostgreSQL database. GitHub HTTP is mocked; live verification
requires the App registration above.

Provider references: [setup URL](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/about-the-setup-url),
[user authorization](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-a-user-access-token-for-a-github-app),
[installation tokens](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app),
[webhook signatures](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries).
