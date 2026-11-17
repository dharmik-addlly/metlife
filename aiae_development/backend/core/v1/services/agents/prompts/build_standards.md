# Project-specific development standards

Business code, screens and architecture come from approved project evidence. The
selected runtime profile defines the stack's environment, tools and coding checks.
Never apply one language's conventions or virtualenv rules to every application.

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
- Each declared check/build script must process the actual intended files. Respect
  tool argument and discovery behavior; passing several filenames to a single-file
  tool does not prove all were checked. If no compilation is needed, validate or
  package real source instead of using a no-op or printed success as a build.
- Validate types and business constraints at the actual receiving boundary. Use safe query APIs, appropriate
  transactions, output-context escaping, narrow exception handling and useful errors.
  Keep credentials and personal data out of source and logs.
- Implement approved scope with requirement/task traceability. Test valid operations,
  boundaries, invalid inputs, failure paths and persistence where required. For projects with a UI, preserve
  minimal responsive layouts, associated labels and keyboard use.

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
