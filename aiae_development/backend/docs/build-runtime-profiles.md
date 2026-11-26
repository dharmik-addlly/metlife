# Project-specific environments and coding standards

The Build engine has no language or framework enum. One runtime profile can provide
Python, JavaScript, Java, .NET, Go or another toolchain, including multiple components.
Support requires a provisioned Linux container image, available dependencies and native
commands/reporters. Python, Node and their mixed-stack example have technical smoke
coverage. TypeScript compilation and React TSX server rendering are also exercised;
this does not establish full React browser or Next.js build coverage.

The catalogue also declares `typescript-node`, `react-typescript` and
`nextjs-typescript`. These require the separately provisioned
`aiae-web-toolchains:build` image. Adding a profile does not install its dependencies
or establish successful framework execution.

## What AI decides

The runtime-selection agent reads approved requirements, context, data design,
implementation tasks and prototype. It selects a compatible profile, or reports a
missing environment. With `allow_project_commands=true`, it also generates a structured
`environment_plan`: manifests, layout, setup/install commands, coding checks, build/test
commands, working directories, environment placeholders and native report names.
It follows supplied repository conventions, package managers, lockfiles and scripts.
It does not replace an explicitly approved technology stack with a convenient default.

Application code, screens, tests and repairs remain AI-generated from project evidence.
No application template, domain-specific code generator or filename-to-business-rule
mapping is used. The example commands document available tools; dynamic profiles can
adapt them to the actual project. Fixed profiles remain available for tightly bounded
environments such as the original stdlib POC.

## What execution policy fixes

Operators provision images, controllers, allowed executables, dependency networking
and resource limits. AI cannot change those through its environment plan. Commands
run as argv arrays inside the container, never on the backend host. The generic
controller requires Python 3 in the image; application code can use any installed stack.
CPU, memory, PID count, output, elapsed time and writable tmpfs storage are bounded.
Source/QA mounts are read-only and the application receives a disposable working copy.
Do not put credentials in images, profile environment values or source artifacts.

Setup can use preloaded caches offline. If an operator explicitly permits
`dependency_network=bridge`, setup can download packages. The host detaches that
network before checks. No backend credentials or Docker socket are mounted inside.
Cancellation and timeouts remove the container and its installed dependencies/storage.

## Configure a worker

Docker must be running. Missing images are built automatically on first use from
operator-configured Dockerfiles; installed images are reused and pinned to their
immutable IDs. Default recipes in `backend/dockerfiles/` cover `python:3.14-slim`
and `aiae-toolchains:build`. The optional `aiae-python-browser:build` recipe provisions
Python 3.14, pytest and real Playwright Chromium for native UI acceptance tests; select
`docs/runtime-profiles/python-browser.json` as the profile file to use it.
Provision approved base images and packages through enterprise sources. Existing
example base-image recipes need the appropriate registry configuration for JFrog-only
deployments; the added web-toolchain recipe installs exclusively from staged caches.
The first build can take longer; it has a separate 600-second default timeout.

For other images, set `AIAE_BUILD_IMAGE_DOCKERFILES` to an image-to-Dockerfile
JSON mapping. Each recipe's parent directory is its build context. Package these
trusted files with the worker. Generated projects cannot supply provisioning recipes.
Workers sharing a build root serialize provisioning for the same image. Set
`AIAE_BUILD_AUTO_BUILD_IMAGES=false` to require preinstalled images instead.
Changing a recipe does not rebuild an installed tag; publish/use a new image tag.

### TypeScript, React and Next.js

Use the same prompt-driven environment selection, generation, verification and repair
workflow. The new profiles provide explicit typecheck stages; React and Next.js use
real Chromium acceptance checks against the application. Their defaults are examples,
and existing repository scripts, router conventions and dependency versions govern
the generated environment plan.

Stage approved exact npm versions, the matching real lockfile and a complete Linux
npm cache in [`dockerfiles/web-toolchains/`](../dockerfiles/web-toolchains/README.md).
Populate that cache only through the approved JFrog npm registry. Include optional
Linux native packages for the worker architecture. Credentials belong in the external
provisioning environment and must not enter the staged directory or image.
The added image recipe installs offline, verifies the TypeScript compiler and Next.js
native binary, and reuses the existing Node and browser QA base images.

```sh
docker build --network=none -t aiae-web-toolchains:build \
  -f dockerfiles/typescript-web.Dockerfile dockerfiles
```

The recipe is registered for first-use builds after staging. A missing JFrog cache
must remain a provisioning error. The backend's Python dependencies are unchanged.
Set `AIAE_BUILD_PROFILES_FILE` as shown below to offer all six catalogue profiles;
do not enable the web image until its required approved packages are provisioned.

Framework contracts follow [TypeScript tooling](https://www.typescriptlang.org/download/),
[Vite](https://vite.dev/guide/) and [Next.js installation](https://nextjs.org/docs/app/getting-started/installation).
TypeScript transpilation alone does not establish type correctness; React SSR checks
alone do not establish browser interactions. `next build` and real server/browser
checks are required for a Next.js execution claim.

An optional manual build from the backend directory uses:

```sh
docker build -t aiae-toolchains:build -f dockerfiles/Dockerfile dockerfiles
```

Set these environment values for the worker, then restart it:

```dotenv
AIAE_BUILD_ENABLED=true
AIAE_BUILD_PROFILES_FILE=/absolute/backend/docs/runtime-profiles/profiles.json
AIAE_BUILD_TIMEOUT_SECONDS=300
```

No configured profiles means Build stops before model generation; no language is
selected implicitly. The optional fixed adapter requires explicit
`AIAE_BUILD_BUILTIN_RUNTIME_ENABLED=true`; see [its contract](runtime-profiles/python-stdlib.md).

Alternatively supply the same JSON array as `AIAE_BUILD_PROFILES`. Configure a
file or inline profiles, not both. Profiles in the example file cover Python/pytest, Node/npm, a combined
backend/frontend layout, TypeScript, React and Next.js. They use a deliberately small cached
dependency set; preload other packages or configure an appropriate network installer
for another project. Production workers need their own approved image/registry values.
Missing images without configured recipes stop the build with an explicit error.

## Profile contract

`BuildRuntimeProfile` separates infrastructure policy from `ProjectEnvironmentPlan`.
Infrastructure contains image, controller, allowed executable patterns, dependency
network policy and resource limits. The project plan contains instructions, required
files, developer-test globs, argv commands with stage/cwd, environment values, and all
developer/acceptance report filenames. Instructions can include the repository's
coding guidelines; the shared [Markdown standards](../core/v1/services/agents/prompts/build_standards.md)
apply to every stack. Native source/configuration extensions and executable wrappers
are supported. Secret stores, virtualenvs and dependency directories cannot be source.

Commands must include lint, build, developer test and independent acceptance stages.
Setup/install precede checks; optional typecheck runs the stack's actual checker.
Allowed executable patterns constrain AI-designed commands to provisioned tools.
Missing commands/dependencies fail with real diagnostics, not a successful placeholder.

Available argv/environment placeholders are `${PROJECT}`, `${WORK}`, `${VERIFICATION}`,
`${DEVELOPER_REPORT}` and `${ACCEPTANCE_REPORT}`. Stable variables include
`AIAE_PROJECT_DIR`, `AIAE_VERIFICATION_DIR`, `AIAE_DATA_DIR`, `AIAE_DEVELOPER_REPORT` and
`AIAE_ACCEPTANCE_REPORT`. Relative command cwd resolves under the disposable project.
For mixed stacks, declare separate component XML reports under `/work/reports`; every
declared report must exist, contain executed cases and have no failures/errors/skips.
The union of native acceptance testcase names must cover every frozen original TC.

JUnit evidence is emitted by actual native test tools, such as the
[Node test reporters](https://nodejs.org/download/release/latest-jod/docs/api/test.html)
and [pytest JUnit output](https://docs.pytest.org/en/stable/how-to/output.html).
Other ecosystems need their appropriate provisioned reporter or conversion command.
The engine parses XML safely and retains reports, partial failures, profile/source
hashes and command diagnostics in the saved build. ZIP includes runtime-profile.json.

## Revisions and verification

For unchanged approved inputs and provisioning policy, revisions reuse the exact AI
environment plan and independent acceptance suite. Repair cannot switch stack, commands
or tests to hide a failure. Changing the operator policy starts a fresh independent
runtime/test baseline. Historical artifacts retain their original evidence.

```sh
AIAE_RUN_CONTAINER_TESTS=1 uv run python -m unittest tests.test_build_runtime_profiles tests.test_build_environment_plan tests.test_native_build_runner -v
uv run python scripts/evaluate_runtime_profiles.py --output /absolute/new/smoke-folder
```

These are hand-authored technical fixtures and mocked-model orchestration checks,
with actual package installation and container execution. They do not establish
general AI accuracy, visual fidelity or original Japan UAT coverage.

## Web toolchain verification

`tests/test_web_runtime_profiles.py` checks all three new runtime-selection contracts.
Its opt-in container checks compile TypeScript, reject a real type error, render and
escape a React TSX component, and exercise a failed TypeScript candidate through repair
without changing the runtime or frozen acceptance suite. Those repair-model responses
are controlled test doubles; this is execution evidence, not an AI accuracy benchmark.

Set `AIAE_WEB_SMOKE_IMAGE` to a provisioned compiler image and
`AIAE_WEB_SMOKE_FIXTURE` to a directory containing a real npm-generated package.json
and matching package-lock.json whose dependencies are available inside that image.
Then run `uv run python -m unittest tests.test_web_runtime_profiles -v`. No public
package download is needed for these checks. Full React browser and Next.js checks
require the approved web image and its framework/native dependencies first.
