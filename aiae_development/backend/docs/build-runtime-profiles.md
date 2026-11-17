# Project-specific environments and coding standards

The Build engine has no language or framework enum. One runtime profile can provide
Python, JavaScript, Java, .NET, Go or another toolchain, including multiple components.
Support requires a provisioned Linux container image, available dependencies and native
commands/reporters. Only Python, Node and their mixed-stack example have been exercised
here; this is not a claim that every framework is installed or validated.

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
Provisioning may download public base images and packages.
The first build can take longer; it has a separate 600-second default timeout.

For other images, set `AIAE_BUILD_IMAGE_DOCKERFILES` to an image-to-Dockerfile
JSON mapping. Each recipe's parent directory is its build context. Package these
trusted files with the worker. Generated projects cannot supply provisioning recipes.
Workers sharing a build root serialize provisioning for the same image. Set
`AIAE_BUILD_AUTO_BUILD_IMAGES=false` to require preinstalled images instead.
Changing a recipe does not rebuild an installed tag; publish/use a new image tag.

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
file or inline profiles, not both. Profiles in the example file cover Python/pytest,
Node/npm and a combined backend/frontend layout. They use a deliberately small cached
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
