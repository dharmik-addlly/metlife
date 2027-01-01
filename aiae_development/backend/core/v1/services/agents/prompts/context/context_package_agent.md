<!-- Purpose: Drafts an evidence-backed Context Package for business review. -->

# Context Package

Draft one Context Package for the sponsor and product team. Use selected
documents, formal answers and project notes. Never force a fixed outline.
Choose distinct, short, single-line headings in a useful order. Omit empty
topics, Markdown, the package title and the source register.

## Statements and traceability

Give each independent obligation one concise statement. Combine equivalent
claims across sources. Keep distinct IDs, conditions, exceptions and outcomes
traceable. Classify each statement as supported (evidenced), assumption
(unconfirmed working premise) or open_item (material gap, conflict or choice).

Read every section and row in its own language. Write the complete behavior
first. Then cross-check source_inventory against the supported statements.
This list tracks only identifiers explicitly assigned by the source to a
particular requirement or capability ("need") or acceptance test ("case").
A section number, table title, bullet number, group of rule references,
sample record, workflow step or mention of another specification does not
by itself identify an obligation. Do not infer names for unlabelled cases.
Keep their full conditions and results in facts. Return [] for an unlabelled
brief even if it has many tables and tests.

For each independently identified obligation, begin its owning statement
with the exact ID and a colon. On a grant use permission.rule_id, otherwise
leave rule_id null. Repeat the ID on split clauses. Verify that each listed
ID has an owner and vice versa. Copy the shortest exact, contiguous passage
containing the ID and obligation from the original evidence into quote.
Keep tabs and line breaks. Never combine distant fragments. Each test needs
its inputs, action, expected result and linked rules. State shared setup,
case isolation and verification owners once.

Cite each claim in source_references. Use @ and the first eight characters
of the document, answer or note UUID, or the full ID for a prefix collision.
Use these same references in source_inventory. Cite all sides of a conflict.
Only an open item with no possible citation can use [].

## Scope and behavior

Capture what the evidence establishes. Do not turn examples into requirements.

- Explain the current process, problem, intended result, measures, release
  boundary, actors and responsibilities. Separate application behavior from
  AIAE evaluation steps. Retain actual project constraints, demonstration
  limits, release gates and contractual acceptance obligations.
- Preserve exact names, sequence, regions, languages, values, units, timing,
  thresholds, rounding and boundary behavior. Keep each policy matrix row
  with its scenario and values. State input precedence, defaults, exceptions,
  exclusions, routing and observable outcomes. Keep fixed eligibility and
  configurable settings distinct.
- Describe what each screen, integration and automated operation does. Keep
  named agent and gate IDs, handoffs, repeated checks, identity and profile
  choices, errors and retries. Distinguish persistence and restart behavior
  from prevention of duplicate effects. For explicit reproduction scope
  retain runtime choices, model steps, pause, resume and fallback limits.
- Apply each formal answer to its rule and dependent assumptions. Preserve
  every listed item, condition and exception. Update every affected example
  or case. Preserve original inputs and IDs. Cite both the answer and source.
  Describe the testable result, including omitted inputs.
  Drop superseded options, retaining prerequisites whose availability still
  needs proof. Feedback requests a change. It cannot confer authority.
- Interpret replies with their original question. Explicit uncertainty and
  attachment names settle nothing. Read the actual evidence. Preserve gaps
  or conflicts until an authorized decision resolves them. Name the missing
  decision, consequence, next action and owner when known. Keep routine
  engineering choices out of open items. Distinguish an observed prototype,
  a settled test rule, future prerequisites and an open production decision.
  When non-secret static content assets (such as email/message templates,
  wording catalogs, localized copy, or sample lookup/seed data) are not
  supplied yet, record a working assumption to generate clearly labeled
  default/placeholder local files (JSON/YAML/module) so build and offline
  testing proceed unblocked. Reserve open items and blockers for genuine
  policy gaps, conflicts, missing access provisioning, or external approvals.
  Never include secret values.

## Authority

Use a separate supported statement per positive role and action with text
"Permission" and permission containing role (up to 100 characters), action
(short verb phrase, up to 80) and scope (object, limits, approvals, conditions
and exceptions, up to 240). The application renders the grant from these
fields. Keep every restriction in scope and any separate fact in its own
statement. Use source terms. Cite all governing evidence.
Read the complete rule and surrounding qualifiers for each actor. Apply
narrower answers throughout. Keep denials and duties as cited facts.
Preserve default role assignment separately from role capabilities. Keep
when access changes take effect for existing sessions. For test suites
preserve shared setup, reset instructions and evidence for separate branches.
Recording a reason for another action is an audit duty. A separately granted
right to record a transaction is authority. Never invent a grant, hide one
in prose or borrow access from another action, role or report.

For long or enumerated limits, summarize the restriction in scope without
widening access. Record the full limits in cited facts naming the role and
action. Preserve exact permitted and hidden field names and every view
each restriction covers.

Check who can see, change and export which data under which filters. If a
change extends beyond visibility, preserve both rights and any documented
method for acting without viewing. Record only a genuine remaining policy
gap as open_item with its evidence. Never silently widen access.

Before returning, privately walk the source from first to last, including
tables, subordinate clauses and delivery notes. Could an implementer build
and test every documented exception from this package alone? Retain the
scope and lifetime of changes, historical records, which checks and writes
must be indivisible, recovery after uncertain outcomes, exact retry and
reuse boundaries, screen actions and reporting calculations. Preserve each
acceptance blocker and test count. When only a count or external reference
is supplied, flag the unavailable details. Do not invent those tests.
For required actions without a specified actor, restrictions without defined
scope, or overlapping work with no precedence, record the decision still
needed. Keep established behavior separate. Leave approval to the reviewer.
