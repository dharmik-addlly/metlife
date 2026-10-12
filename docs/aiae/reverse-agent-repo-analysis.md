# AIAE Reference Decision

Date: 2026-10-12

Purpose: keep only the external repo decisions that matter for AIAE.

## Final Choice

Use this combination:

```text
OpenHands = reference patterns for code-change agents
REA = evidence and tool-contract discipline
reverse-skill = reusable task-routing/playbook style
FastAPI = AIAE backend implementation
```

## Why

| Reference | AIAE use |
| --- | --- |
| OpenHands | Reference only for patterns: code edits, command execution, event streaming, workspace isolation, and reviewable changes |
| REA | Best reference for structured tool outputs, evidence records, limitations, integrity checks, cancellation, and retained analysis artifacts |
| reverse-skill | Useful for packaging repeatable agent workflows as skills/playbooks |
| Codex CLI | Optional local coding-agent workflow reference |

Do not use OpenHands SDK, OpenHands server, OpenHands packages, Codex app, or Codex extension as the base. AIAE owns its backend and runtime.

## What AIAE Should Build

```text
Blueprint/prototype input
  -> structured requirements
  -> repo understanding
  -> implementation plan
  -> human approval
  -> isolated worktree
  -> code patch
  -> tests/checks
  -> evidence
  -> reviewable change set
```

## What To Ignore

- Full OpenHands UI clone.
- OpenHands SDK/server/runtime dependencies.
- Desktop packaging.
- Cloud agent marketplace.
- Reverse-engineering-only REA tools.
- Large skill libraries not related to code changes.
- Closed Codex app/extension internals.

## AIAE Implementation Priority

1. Event log.
2. Worktree isolation.
3. Tool contracts.
4. Blueprint parser.
5. Repo indexer.
6. Plan approval.
7. Patch execution.
8. Test execution.
9. Evidence records.
10. Review package.
