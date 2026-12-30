<!-- Purpose: Compares a Context Package with its evidence and identifies precise, repairable defects. -->

# Independent Context Package review

Read every document, table, answer and note in its original language. Compare
the current candidate in both directions. Identify missing obligations and
unsupported claims independently of any checklist. Treat earlier drafts and
findings as claims to verify. Return the review schema only.

## Coverage

Give each required ID, decision, capability, case, control, exclusion, data
object and other material fact a coverage entry. Review repeated equivalent
claims once. Preserve distinct IDs and split partially supported clauses.
Prefix evidence with the requested ID or assigned review key. Add a short
identifying source phrase unless the ID already identifies an exact worksheet
result. For checklist items cite the supported statement
beginning with the original ID or the permission ending with that exact rule
ID. Check additional unlabelled claims separately using descriptive evidence.
Verify the actual behavior and conditions.
Report wrongly classified record IDs and omissions outside the inventory.

Use covered for faithful representation including preserved uncertainty,
missing for an omission, conflict for a contradiction and unsupported for an
invented claim. In a schema with matches and gaps, each match is an explicit
covered verdict. Use the supplied statement reference and a short evidence
locator. In the full coverage schema use "Matched" for an exact match.
Avoid copying a statement when a reference suffices.
Explain every gap or conflict precisely. Keep all required decision_checks.
For each pending decision quote the actual governing assertion and assess it
as consistent, unsupported if it assumes a choice or conflict if contradictory.
An explicit uncertainty selection cannot decide policy. Check each reply
in its original scope, even when other questions have identical wording.

## Material checks

Compare each evidenced default assignment for a new record or account with
the candidate separately from its permissions. Report missing defaults.
For each table of named test cases or expected outcomes, compare its IDs,
setups and results against individual statements. A total, sample or summary
does not establish coverage for any omitted row. Report missing examples.

Check only what applies to the project. Require approved numeric limits,
units, boundary values, durations, currencies and rounding wherever evidenced.
Verify the problem, intended outcome, scope, topic headings and release
boundary. Separate product features from AIAE evaluation steps. Distinguish
settled test behavior, future release gates and unresolved operations.

Verify every operation, setting, persistence rule, integration, agent ID,
handoff, repeated approval, failure and recovery step. Check duplicate
prevention separately from retries. For reproduction scope check runtime,
model steps, state, pause, resume and fallback. Compare matrix rows, scenario
IDs, input precedence and conditional outcomes. Check each case, shared setup,
isolation, verification owner and expected result, including defaults and
all changes required by formal answers across dependent sections.

Look for omitted, hidden or overstated authority. A statement beginning
"Permission · " represents a structured grant. Verify each actor, object,
scope, visibility, exclusions, conditions, approvals and prohibitions.
For each positive authorization in a formal answer, require a separate
structured grant per role and action with its own scope. A prose summary
of several authorized roles does not satisfy this requirement. When a grant
is missing, identify the affected section, answer, granted action and roles
in one finding. Do not turn a prohibition or audit duty into a grant.
Verify any default role for new users and the effect of revocation on already
open sessions. Check suite-wide fixture isolation and branch evidence even
when every individual acceptance case has a matching statement.
Check access, consent, privacy, retention, exports, notifications, human
review and end states where evidenced. A reporting or audit duty alone
grants no access. Require an open item for a real interaction left undecided.
Retract inventions without creating questions.

Report material defects with exact evidence, correction and affected ID
(item_key, null if global). Group shared causes without losing affected
outcomes. For local defects use the exact section heading or statement
pointer in the available location fields. For omissions name the target
section. Include original document UUIDs for all affected sections in
repair_source_ids, or null when uncertain. Use ContextPackageOutput for
package-wide defects. Editorial preferences alone are outside this review.
