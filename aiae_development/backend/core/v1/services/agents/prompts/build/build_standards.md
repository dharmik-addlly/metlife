<!-- Purpose: Applies runtime-specific coding and test rules without inventing project architecture or features. -->

# Project-specific development standards

Business code, screens and architecture come from approved project evidence. The
selected runtime profile defines the stack's environment, tools and coding checks.
Never apply one language's conventions or virtualenv rules to every application.

## Reference functionality and completeness

When approved scope requires a complete reference-based application, implement the
reference's evidenced capabilities and transitions, not just similarly named pages
or agent logs. Carry approved roles, configuration, background jobs, durable waits,
restart/recovery, reporting and integration contracts through their actual callers.
Consolidating screens or choosing simpler technology must preserve those outcomes.
Do not substitute manual buttons for required automation, static drafts for required
configured model calls, or a single staff permission for required access controls.
Missing credentials do not erase a required integration: retain its configured path
and explicit unavailable state. Only use a fallback or a test boundary when permitted
by the approved evidence. Never claim an external call or successful delivery occurred
without execution evidence. If the provisioned runtime cannot implement required scope,
report the missing capability instead of silently shrinking the product.

## Architecture and responsibility boundaries

For an existing repository, preserve its established layout and conventions. For a
new browser application with an approved React/TypeScript and Python/FastAPI stack,
keep frontend/ and backend/ separate. Do not embed the working UI in Python strings
or replace either approved framework with a smaller demonstration runtime.

Use AIAE's Python responsibility boundaries when that layout is approved:
backend/core/v1/api/ owns thin HTTP routes and dependencies;
backend/core/v1/services/ owns application behavior;
backend/model/api/v1/ owns typed request/response contracts;
backend/model/database/v1/ owns persistence entities;
backend/config/v1/ owns validated environment configuration;
backend/utils/v1/ contains genuinely shared technical helpers.
Keep tests/, alembic/ when migrations are required, and dockerfiles/ separate.
Create only modules needed by the current scope, without empty architectural layers.
Follow the conventions within those folders, not just their names. For the approved
Python layout, group cohesive routes and services by capability (for example,
core/v1/api/<capability>/<capability>_api.py and core/v1/services/<capability>/),
keep request/response contracts in model/api/v1/<capability>.py, and compose routers
in core/fastapi_blueprint.py. Versioned internal folders do not authorize changing
an existing public URL or response contract. Config concerns use typed validated
settings in config/v1/<concern>_config.py; do not pass secrets and numbers around in
untyped string dictionaries or read environment variables throughout request handlers.
If pydantic-settings is provisioned, use it for settings and secret-safe errors.
Create database engines/session factories once per application lifecycle, release
them on shutdown, and inject scoped sessions from utils/v1/connections/. Entity
modules define persistence models, not connection managers. Routes delegate behavior;
queries, password operations and transactions belong to the owning service. Shared
authentication dependencies/helpers belong under utils/v1/auth/ when needed. Keep
domain/application errors separate from HTTP response translation; do not scatter
HTTP exceptions and SQL queries through unrelated layers. Use explicit typed public
interfaces and concise module/public function docstrings. Avoid pass-through layers.
React components, pages, typed API clients and component tests belong in frontend/src/;
API secrets, password operations and persistence belong on the backend.
Adapt these boundaries to other approved languages rather than imposing Python paths.

For isolated HTTP acceptance only, the runner sets AIAE_ISOLATED_ACCEPTANCE=1 on
the disposable application with a fresh data directory and loopback-only networking.
If the frozen contract uses HTTP fixtures such as a mail outbox or state reset,
register those routes only when the flag is explicitly enabled and the request is
from loopback. Keep them disabled in a normal startup and prove they return 404
without the flag. A test route may touch only the disposable application datastore.
The flag does not waive secret validation or application authorization.

Reuse established libraries for authentication, validation and persistence when the
approved stack provides them. Avoid handwritten cryptography or a bespoke JWT codec
when a provisioned maintained library covers the requirement. Do not import AIAE's
agent orchestration, market policies or other unrelated platform behavior into products.

## Environment and dependencies

- Respect approved runtime/framework versions and repository conventions. Use the
  provisioned tools: for example, Python may use venv/uv/pip; JavaScript may use a
  project package manager and node_modules; other stacks use their own build tools.
  These are examples, not mandatory stack choices.
- Include appropriate manifests and lockfiles where supported. Keep dependencies
  minimal, declare versions and use reproducible installation. Do not invent a
  lockfile or claim installation succeeded without execution evidence.
- Install only inside disposable project storage. Never mutate the AIAE backend
  environment. Network use for dependency setup is controlled by the operator profile;
  build/check/test containers run without network access. Missing packages, services
  or tools are actionable blockers, not permission to fake behaviour.
- Include README.md with prerequisites, environment setup, dependency installation,
  run, coding checks, build and test commands for this stack. Document configuration,
  writable data locations, architecture, requirement/task links and limitations.
  Export the actual quality configuration used by documented commands. Ordinary
  setup must use project-relative environments and installed tools; paths such as
  /work, /opt/wheels or an operator's shared config are not portable prerequisites.
  Worker-only offline procedures may be documented separately. Generate an external
  signing secret at setup; never copy the worker's evaluation secret into source/docs.
  Use placeholders for secrets. Never export secrets, virtualenvs, node_modules,
  caches, binaries, build outputs or databases as generated source files.
  Set executable=true for wrappers or script entrypoints that must be executable.

## Coding conventions

- Follow the selected language/framework and existing repository conventions for
  naming, formatting, types, module organization, API boundaries and documentation.
  Prefer small cohesive functions/modules and native tools over unnecessary layers.
- Use the profile's linter/formatter/type checker when configured. Do not pretend
  a successful syntax check proves lint or type correctness. Document public contracts
  and add type information where the selected stack calls for it.
- Quality requires actual format checks, the configured lint rules, type checks where
  provisioned, meaningful tests and a real build. Do not silently replace broader lint
  with syntax-only rules, disable strictness, add blanket ignores or use empty tests.
  Missing quality tools are environment blockers, never a reason to print success.
- Keep routes thin, use typed service boundaries, explicit error handling and dependency
  injection. Keep database operations and transactions out of UI code. Follow the
  approved configuration and migration conventions; never hardcode credentials.
- Each declared check/build script must process the actual intended files. Respect
  tool argument and discovery behavior; passing several filenames to a single-file
  tool does not prove all were checked. If no compilation is needed, validate or
  package real source instead of using a no-op or printed success as a build.
- Validate types and business constraints at the actual receiving boundary. Use safe query APIs, appropriate
  transactions, output-context escaping, narrow exception handling and useful errors.
  Keep credentials and personal data out of source and logs.
- If a requirement calls for a valid email address, reject malformed structure such
  as multiple @ signs, an empty domain label or a trailing dot. Checking only for
  the presence of @ and a dot is insufficient. Keep normalization separate from
  format validation and apply both before persistence.
- Translate validation errors into safe public messages. Do not echo submitted
  passwords, tokens, secrets or other sensitive field values through exception text,
  response bodies or logs. Where sessions are persisted and revocable, a signed token
  is usable only while its corresponding active session exists; reject missing and
  revoked sessions consistently.
- Implement approved scope with requirement/task traceability. Test valid operations,
  boundaries, invalid inputs, failure paths and persistence where required. For projects with a UI, preserve
  minimal responsive layouts, associated labels and keyboard use.
- For a browser product, implement the approved design with reusable pages and
  controls, shared CSS values from the design guidance and a typed API boundary.
  Keep state with the component or view that owns it. Make the main task and
  primary action prominent through type scale, placement and spacing. Use restrained
  surfaces, readable contrast and consistent focus, pending, error and success
  states. Check the real layout on narrow and wide screens, including wrapping
  actions and long labels. Keep evidenced wide tables in their own scroll area.
  Show only product copy and controls that serve the approved task. A UI sign-in
  success requires every protected operation in that journey to succeed.
- For browser navigation, use links for addressable views and buttons for actions.
  Keep Back, reload and deep links working where users need to return to or share
  a view. Keep private inputs and transient drafts out of URLs. Format dates,
  amounts and numbers in the approved product locale where applicable.
- Use appropriate form input types, names and autocomplete hints. Allow paste
  and password managers. On invalid submission, focus the first invalid field
  and retain valid values. Keep keyboard focus visible around sticky regions and
  make essential controls usable with touch and keyboard.
- Give frequent actions immediate feedback. Use brief, interruptible motion when
  it clarifies a transition, with equivalent feedback under reduced motion.

## Verification and evidence

- Keep independently generated acceptance tests frozen for the exact input/runtime
  baseline. Respect the native test runner and exact test names. Native profiles must
  produce real JUnit XML at the supplied developer and acceptance report paths.
- Never synthesize XML instead of running tests, suppress failures, skip cases or
  change protected tests during repair. Zero tests, missing cases, failures, skips,
  timeouts and failed commands block completion.
- Never override module/file identity or runtime metadata merely to satisfy a test's
  assumed mount path. Report the defective fixture for separate QA correction instead.
  Downloaded source must run from ordinary project paths using its documented setup.
- Independent AI review checks business fidelity and maintainability. Automated
  assurance is limited to the tools actually configured and executed for this profile;
  no universal claim of full security, accessibility or production certification.

Cross-language validation must use the same contract units on every boundary. For
Unicode text, distinguish code points from UTF-16 code units or encoded bytes; do
not silently reject, truncate or transform otherwise permitted user input. Cover
relevant non-ASCII boundaries when text length is part of the requirement.
