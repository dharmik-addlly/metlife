# Governed Existing-Code Development

This development-only workflow plans, edits, verifies and repairs existing tracked
source. It remains separate from the main application-generation Build workflow and
its governed implementation-plan/prototype approvals. GitHub PAT/App connections do
not yet clone or fetch source into it. Provision the granted repository first.

## Provisioning

Run `uv run alembic upgrade head` (revision `20261118_20`). Configure:

| Setting | Purpose |
| --- | --- |
| `AIAE_CODE_REPO_ROOT` | Absolute root for registered Git repositories. |
| `AIAE_CODE_WORKTREE_ROOT` | Persistent task-worktree and recovery volume, outside repository storage. |
| `AIAE_CODE_REPOSITORIES` | Exact project-to-repository grants, e.g. `{"<system-uuid>":["repository"]}`. |
| `AIAE_CODE_PILOT_ENABLED=true` | Enable development-only code-run actions. |
| `AIAE_CODE_CHECKS_ENABLED=true` | Enable checks for repositories trusted to execute project code. |
| `AIAE_CODE_CHECK_IMAGE` | Required locally installed Docker image for isolated checks; include Python 3.14+ and project test tools. |
| `AIAE_CODE_CONTEXT_ROUNDS` | Maximum AI inspection rounds: default 4, range 2–8. |
| `AIAE_CODE_MAX_PATCH_ATTEMPTS` | Maximum edit/check/repair attempts for one approved run: default 8, range 1–20. |
| `AIAE_CODE_CHECK_PROFILES` | Operator-provisioned verification commands available to the planning model. |

The Linux worker needs native Git from an approved JFrog image or OS package source.
`git grep` is included in Git; no GitPython or ripgrep dependency is required. Verify
`git --version` and `git --no-pager help -a` inside the worker image. Laptop Windows
Git does not supply Git inside a Linux container. No new Python packages are required.

There are no implicit verification commands. Define exact commands for the target
repository's installed toolchain. For example, **only if this repository already
provides such a runner**, an operator can configure:

```json
{
  "repository-tests": {
    "argv": ["python", "-m", "tests.run_checks", "--junit", "${REPORT}"],
    "purpose": "Run this repository's behavioral tests and produce JUnit evidence",
    "kind": "test",
    "report_format": "junit"
  }
}
```

Profiles may use any provisioned language/toolchain. `kind=quality` profiles can run
lint, compilation or whitespace checks. `kind=test` requires a JUnit report argument
using `${REPORT}`; the backend substitutes a path in the disposable container. AI
selects relevant profile IDs using observed project manifests and tests. Exact
commands, purposes and report contracts are bound into the plan approval. Provisioning
changes require a new plan. Explicit request `check_commands` restricts selection to
those commands, preserving their order. At least one behavioral-test profile is required.

Project commands run in a disposable Docker container with no network, a read-only
source mount, a writable in-container copy, the non-root worker UID and bounded CPU, memory,
processes, output and time. The local image is resolved to its immutable image ID for
each check; Docker and image availability are required. The controller omits `.git`
from the copy, so Git-history-dependent check profiles are unsupported. Provision test
dependencies in the image in advance. This pilot does not install packages during a
check. Keep image and dependency sources restricted to approved JFrog repositories.

Artifact storage uses `ARTIFACT_STORAGE_PROVIDER=filesystem` and
`ARTIFACT_STORAGE_ROOT` for its persistent volume path. Configure deployed workers
with these setting names before upgrading.

## Context and approval

Planning requires the latest approved Context Package for the current working version,
a Technical Owner or workspace administrator, and a project repository grant.

AIAE pins the commit and inventories safe regular files. `code_context_agent.md`
drives a bounded inspect → search → read → reassess loop. The model follows newly
observed imports, instructions, configuration, contracts and tests. It can narrow an
overflowing query, request more evidence, declare readiness, or stop for missing context.
Supporting read access never expands the authorized edit paths. Full selected UTF-8
files are read; source is not silently cropped at 12,000 characters.

The exact plan hash binds source evidence, file hashes and verification profiles.
`PlanProposed` stores the read manifest, prompt fingerprints, model call latency and
usage without duplicating source in database audit events. The plan approval also stores
its subject hash and Context Package fingerprint. Technical Owner approval creates a
detached worktree; it never silently rebases onto a new commit.

Before each edit/repair, AIAE reloads the approved supporting files and searches them
again. Current hashes must match the baseline plus recorded AIAE patches. Immediately
before writing it rechecks the approved Context Package, working version, exact plan
approval, source commits and file hashes. Expired, invalidated or superseded approvals
cannot authorize a patch.

## Editing, verification and repair

The coding/repair model returns `edit`, `needs_context` or `blocked`. Abstentions have
no edits and retain their rationale/request in `EditDeferred`. Missing context requires
retrieval and a newly approved plan before coding resumes. No-op replacements are
rejected without consuming a patch attempt.

Repair receives every current check result after the last patch, the latest diagnosis,
AI review findings and human change-request comments. A review-driven repair does not
need a fictitious failing command. All changes remain within the approved plan.

Checks have no whitespace-only fallback. A zero exit status cannot substitute for a
behavioral test report. Missing, malformed, failing, empty or skipped-only JUnit reports
fail verification. Review requires the exact approved commands and current executed-test
evidence. This demonstrates executed cases, not complete requirement coverage or UAT.

## Recovery

Before source changes, an owner-only journal is flushed to the persistent workspace
volume with the original/candidate bytes and patch identity. `PatchApplied` stores the
same identity in the database transaction. If commit fails, recovery restores the original
bytes once the database outcome can be checked. During a database outage the journal
is retained for reconciliation on retry. If commit succeeded but its acknowledgment was lost, the durable event preserves
the candidate. On retry after a worker crash, journals reconcile before another edit.
Unrelated external file changes stop recovery instead of being overwritten. Journals are
removed after reconciliation; evidence reports remain outside the source worktree.

## API flow

Use `POST /api/v1/systems/{system_id}/agent-stream`:

1. `start_code` with version, Context Package, repository, intent, allowed_paths and optional check_commands.
2. Read the proposed plan/hash at `GET /code-runs/{run_id}`.
3. `decide_code_plan` with the exact plan hash and approval decision.
4. `build_code` performs coding, checks, bounded repair and AI review.
5. Read `GET /code-runs/{run_id}/review`; `decide_code_review` approves the exact reviewed diff or requests changes.

`pause_code`, `resume_code` and `cancel_code` control eligible runs.
`GET /code-runs/{run_id}/events/stream` replays durable audit events. Source editing is
limited to tracked files: this slice does not create files, PRs, merges or deployments,
and does not establish CI/SIT/UAT acceptance. Worktrees require operator retention cleanup.

Evidence budgets: 100 KB per file, 200 KB total source, 200 KB inventory text, 50 read
files, 20 requested supporting paths and six literal queries per inspection, five matches
per file and 60 returned matches. Limits feed back to the model for narrower retrieval;
unresolved limits stop the task. Filename filters exclude `.env*`, credential directories
and key/configuration files; they do not replace secret-content scanning. Symlinks,
submodules, oversized/non-UTF-8 files and unresolved LFS pointers are unsupported.
Keep each source, contract, prompt and test module at or below 200 lines.

## Prompt regression evaluation

Run `uv run python -m scripts.evaluate_prompt_quality --output /tmp/aiae-prompt-review`.
The default repeats each synthetic regression three times using the configured Gemini
provider. Use `--case <name>` to rerun affected cases and `--repetitions <1-10>` to set
the sample size. The output saves input evidence, prompt hashes, responses, assertion
failures and request latency. It creates no lifecycle approvals or customer changes.

Cases exercise project-derived Understanding sections, applicable scenario counts,
source-free work, sample-independent API contracts, individual prototype outcomes,
injected reviewer instructions and a clean review control. These named assertions are
regression evidence; complete semantic fidelity and broader project accuracy require
independent review of the saved outputs and a larger unseen evaluation set.

Code review receives the refreshed full source, supporting contracts/tests and approved
Context Package. Source fingerprints and plan authority are rechecked after generation.
High and medium findings prevent a ready verdict for every review consumer.
