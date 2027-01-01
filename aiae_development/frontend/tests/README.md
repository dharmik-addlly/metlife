# Lifecycle unit tests

Run from `aiae_development/frontend`:

```sh
npm test
# or
npm run test:lifecycle
```

The suite uses the existing Node test runner and local fixtures. It does not need
a running backend, database, browser, AI provider, GitHub connection, or network
access.

All tests live in `tests/lifecycle` and cover:

- The five modules, sixteen stage files, original routes and artifact kinds.
- PascalCase component filenames, moved imports, lazy chunks and central CSS paths.
- Inputs, clarification answers, Context progress and requirements review recovery.
- Field mapping, data-flow presentation, ER layout and architecture presentation.
- Stage permissions, assigned reviewers, approval readiness and saved review answers.
- Prototype, synthetic data, implementation plan, Build and application-test approval gates.
- Build task progress, check evidence, pause reasons and saved review matching.
- Live progress replay, terminal outcomes, stream health and submission idempotency.

Use `npm run lint` and `npm run build` alongside these tests to check JavaScript,
JSX and stylesheet compilation. These unit tests do not execute the backend
lifecycle or render and interact with the full browser UI.
