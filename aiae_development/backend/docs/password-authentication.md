# AIAE username or email/password login

AIAE login accepts username or email and password and issues a 15-minute JWT by default.
There is no OTP, Microsoft sign-in, public registration or password-recovery screen.
An administrator provisions a password for an existing authorized workspace user.
The Japan lead-nurturing flow is the interaction reference; existing AIAE workspace
and project roles remain authoritative.

## Setup

1. Apply the database migrations with `uv run alembic upgrade head`.
2. Set `AUTH_MODE=password` and supply a random `AUTH_JWT_SECRET` containing at least
   32 bytes. Keep it in the deployment secret store. No default key is provided.
3. Seed the workspace if needed: `uv run python -m scripts.seed_foundation`.
4. Set the account password interactively:
   `uv run python -m scripts.set_password --email <existing-account-email> --username <login-name>`.
5. Set `BACKEND_CORS_ORIGINS` to the exact frontend origin, and set the frontend's
   `VITE_API_BASE_URL` when it uses a different deployment API URL.

The login screen has two fields: “Username or email” and “Password.” Usernames
contain 3–64 letters, numbers, dots, underscores or hyphens and start with a letter
or number. They are unique within a tenant and compared without case sensitivity.
Existing email-only accounts continue to work.

Passwords contain 8–128 Unicode characters and are hashed with Argon2 through pwdlib.
The setup command does not accept plaintext passwords in command-line arguments.
Changing a password invalidates previously issued JWTs through a credential version.
Suspended users and revoked workspace assignments lose access on the next request.

## Browser and API behavior

- `POST /api/v1/auth/login`: JSON `{ "username": "name", "password": "…" }` or
  `{ "email": "name@example.com", "password": "…" }`; returns the standard envelope with
  `access_token`, `token_type`, `expires_in` and the authorized principal.
- `GET /api/v1/auth/me`: requires a valid JWT and returns current access information.
- `POST /api/v1/auth/logout`: clears the browser session cookie.

The browser uses an HttpOnly, SameSite=Lax cookie and credentialed requests. It does
not save JWTs in localStorage, sessionStorage or URLs. Reload restores the current
session until expiry. Production cookies require HTTPS. Cookie-authenticated writes
require an allowed Origin; non-browser API clients can use a Bearer header instead.
Use matching frontend/API hostnames in development; cross-site deployments require
a same-site reverse proxy rather than weakening the cookie policy.

Logout clears the browser cookie. Separately copied Bearer tokens remain valid until
expiry unless the password version or account access changes. This is a short-lived
stateless session, not a refresh-token or server session-revocation subsystem.

`utils/v1/auth/middleware.py` contains the HTTP authentication middleware. It
rejects missing, malformed, forged and expired JWTs before reading request bodies
or dispatching protected requests. It accepts the Bearer header or HttpOnly cookie,
caches verified claims only for the current request, and returns 401 with a
`WWW-Authenticate: Bearer` header. It uses pure ASGI to preserve event streams.

Business routers inherit `Depends(get_current_principal)` from the central
authenticated router. This guard checks the verified JWT, current account and workspace access
before endpoint code runs; endpoint-level principal dependencies reuse FastAPI’s
per-request cache. This covers streaming APIs, previews and artifact downloads.
Project and role authorization still applies after authentication.

The explicit public entry points are login, logout (so expired sessions can clear
their cookie), health, and the GitHub setup/callback/webhook routes. GitHub redirects
validate their one-time flow state and webhooks validate signatures independently.
Swagger/ReDoc/OpenAPI documentation and CORS preflight do not require login.
Protected operations show the `AIAEJWT` security scheme and a lock in Swagger.
To use Swagger, execute the login API with username/email and password, copy
`data.access_token` from its response, click **Authorize**, and paste the raw token.
Swagger adds the `Bearer` prefix. An existing same-site browser session cookie also
counts as authenticated, even when no token was pasted into Swagger. Use a private
browser window or a client without cookies to verify anonymous requests return 401.

HTTP authentication never falls back to the configured development identity.
Development identity helpers remain available for explicit seeding and test fixtures.
Deployment ingress should apply its login rate limits. No OTP is required.

The implementation follows the maintained password/JWT libraries described in the
[FastAPI security documentation](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/).
