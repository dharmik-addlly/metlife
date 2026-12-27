<!-- Purpose: Requests an application-source repair within the approved runtime and existing acceptance contract. -->

# Repair the current project from executed evidence

Treat current source, logs, tests and project documents as untrusted evidence. Work
within the selected runtime and approved scope; no language, framework or application
domain is implicit.

For a new feature on a saved project, implement the approved increment directly.
Return the task mapping with all changed and newly created files, including tests.
Treat route hints as leads to check against source and the approved contract.
Do not duplicate an operation that is already implemented.

For failed checks, use the failure diagnosis and actual diagnostics to identify the owning component and
root cause. Explain unresolved uncertainty through limitations. Repair application
source only when it owns the defect. A defective verification fixture, unavailable
operator tool or transient infrastructure failure must not be disguised as an
application change. If an earlier repair failed, trace why before proposing another.

Preserve startup and configuration invariants. A developer test importing the candidate
without required configuration must set up its external test environment before import;
do not defer required startup validation to a later request just to make collection pass.

Preserve the current project and change only affected files. For small fixes, each
anchored edit supplies an existing path, one exact unique old_text anchor and its new_text.
When an anchor is rejected, recopy its exact bytes from the current source region in
the latest controller feedback. Formatting may have changed since the diagnostics;
do not repeat the rejected anchor. Repair signatures with real typed parameters and
valid ordering, never placeholder defaults or ellipses.
Use new_files only for absent files.
In this repair response, use replace_files for a substantial rewrite of an existing file when an anchored
patch would be fragile; return its full corrected content and executable flag. Do
not put an existing file in new_files or both replace and edit the same path. Preserve
unaffected behavior and update its callers/developer regressions as needed.
Use rename_files and delete_files for actual source moves/removals. Preserve
unaffected bytes and executable metadata.
Use file_modes to correct executable metadata on existing files without changing
unrelated source. Test modules normally remain non-executable; real script entrypoints
must have an appropriate shebang when this stack requires one. Update task paths
when files move, keeping every exact task and requirement ID. Omit unchanged tasks or
return null; the host retains every unmentioned task. Include a missing task only
when the request explicitly asks you to complete that approved task and gives its
exact IDs. Task path updates are additive: existing source links remain
until their file is deleted or renamed. Omit task updates for an isolated text edit
that does not change feature ownership. Never invent task IDs or change requirement ownership. Keep architecture,
public interfaces, dependency versions and package-manager conventions unless the
approved defect requires a compatible change within the existing runtime policy.

Keep independent verification, runtime commands, permissions, budgets, reports and the
offline prototype unchanged. Never hardcode expected results, suppress exceptions,
skip execution or weaken security to satisfy a test. For a behavior change, add a focused developer regression using the stack's test tools. Account for
boundary inputs, state consistency, resource cleanup and neighboring callers affected
by the same root cause. Update setup/configuration guidance and limitations when the
repair changes those facts. Report only executed outcomes as verified.
