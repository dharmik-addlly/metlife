# Backend unused-code cleanup — 27 December 2026

Removed confirmed obsolete tooling regardless of whether it was staged. This is source cleanup, not a measured runtime latency improvement.

## Removed

- `backend/scripts/score_lifecycle.py`: offline scoring tool with no application caller.
- `backend/tests/test_score_lifecycle.py`: tests only for that retired tool.
- `backend/tests/test_repository_agent_cli.py`: tests for the already-removed repository CLI.
- `backend/tests/test_lifecycle_probe.py`: tests for the already-removed lifecycle probe.
- Four obsolete tool-only test methods in `test_engineering_agent.py` and `test_agent_scheduling.py`.
- 54 orphaned compiled Python files across backend source and test directories, including 31 from retired scripts.

In total, 15 tests dedicated to retired tools were removed. Live application regression tests were retained. Their small review and PDF fixtures were moved from retired benchmark dependencies into `tests/review_loop_fixture.py` and `tests/source_pdf_fixture.py`.

## Audit boundary

Checked Python imports, symbol references, script entry points, prompt references and runtime assets, including staged additions. Apparent orphan modules used by Docker, subprocesses and browser runners remain necessary. Prototype controls and historical tour adapters are loaded by computed paths and were retained. Migrations, operational scripts, saved application artifacts and databases were not removed.

No additional runtime source was conclusively unused after checking indirect loading. Static analysis cannot prove arbitrary dynamic code unreachable.

## Verification

- Initial focused baseline contained six import errors caused by references to already-deleted scripts.
- After cleanup: 75 focused tests, 74 passed and one skipped.
- Ruff across `core`, `config`, `model`, `utils`, `scripts` and `tests`: passed.
- `git diff --check`: passed.
- Full backend regression: 2,877 tests; 2,785 passed, 92 skipped, zero failures. Three isolated groups completed in 121.428s, 143.284s and 43.221s respectively.
- No remaining Python imports of missing `scripts.*` modules.

Machine-readable test evidence: [backend-cleanup-2026-12-27.json](verification/backend-cleanup-2026-12-27.json). The reduction from 2,892 to 2,877 tests is exactly the 15 retired-tool tests described above; the skip count is unchanged.

The live application workers were not restarted. Full regression uses scripted providers and disposable local databases, with GitHub delivery disabled.

Reversible source snapshot and manifest: `/private/tmp/aiae-backend-prune-20261227`.
