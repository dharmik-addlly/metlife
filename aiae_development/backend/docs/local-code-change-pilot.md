# Local Code Change Pilot

Keep each source, contract, API, prompt, and test file for this pilot at or below
200 lines. Split new behavior by responsibility and retain the stable service
facades used by the API.

Apply `uv run alembic -c alembic.ini upgrade head` before using the new routes.
Planning and build actions require Gemini, the **latest approved Context Package**
for the current working version, a Technical Owner or workspace administrator, and an
explicit repository grant. Configure absolute `AIAE_CODE_REPO_ROOT` and
`AIAE_CODE_WORKTREE_ROOT` paths outside one another. Set
`AIAE_CODE_REPOSITORIES` to JSON such as
`{"<system-uuid>":["pilot-repository"]}`. The repository name is relative to
`AIAE_CODE_REPO_ROOT`; it must identify a Git root. Worktrees are retained for
review until an operator cleans them up manually. Enable the route only in
development with `AIAE_CODE_PILOT_ENABLED=true`; The pilot remains a separate development tool grounded in the Context Package;
it does not yet consume the governed implementation-plan/prototype approvals. It
must not be used as a production delivery gate.

Use `POST /api/v1/systems/{system_id}/agent-stream` for all code-run commands.
Start with `{"action":"start_code", ...}` and supply `system_version_id`,
`context_package_id`, `repository`, `intent`, `allowed_paths`, and optional
`check_commands`. Selected files must be tracked UTF-8 files at the pinned
commit, each at most 100 KB. The planner returns a `code_plan_proposed` event
with the run ID and plan hash. Read the plan at `GET /code-runs/{run_id}`. A
Technical Owner approves the exact hash with `{"action":"decide_code_plan",
"run_id":"...","decision":"approve","plan_hash":"..."}`; approval creates a
detached worktree. Start coding and local build with
`{"action":"build_code","run_id":"..."}`. This emits
`code_run_started` and `code_run_progress` SSE messages while the coding agent
applies hash-checked edits, local checks run, a bounded repair loop handles
failures, and the review agent assesses the passing diff. The resulting state
is `awaiting_review_approval` or `stuck`. `GET /code-runs/{run_id}/review`
returns the diff, build and review assessments, and check evidence. A Technical
Owner records an exact diff-hash decision with `decide_code_review`. The
`pause_code`, `resume_code`, and `cancel_code` actions control the run. The
`GET /code-runs/{run_id}/events/stream` route replays durable audit events for
reconnecting clients. Coding, checks, build assessment, and AI review remain
internal workflow steps.

Allowed command profiles are `git diff --check`, `python -m compileall -q .`,
`uv run python -m unittest discover -s tests`, and `npm run build --offline`.
Local check execution is disabled until the operator sets
`AIAE_CODE_LOCAL_CHECKS_ENABLED=true`. Enable it only for repositories trusted
to execute their local test/build scripts; a Git worktree separates files but
does not sandbox process privileges or network access. The pilot supports
tracked text-file edits only. It does not create files, create PRs, merge,
deploy, or satisfy CI/SIT/UAT gates. The provider call is real when Gemini is
enabled; no OpenHands SDK or runtime is installed.
