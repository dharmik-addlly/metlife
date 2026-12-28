<!-- Purpose: Adds only the review checks that apply to the current candidate. -->

<!-- Purpose: Reviews verification evidence for the selected candidate. -->
<!-- prompt: verification -->
VerificationSuite: VerificationSuite: review TEST CODE ONLY. Assess mounted delivery files only as subjects of tests for explicit approved deliverables. The application is generated later, so
  do not demand its implementation files, HTML, README or dependency manifests inside
  the protected test suite. Tests may inspect the separately mounted application's
  declared deliverables when the approved requirement explicitly concerns those files,
  dependency policy or documentation. Such inspection is not a substitute for tests of
  runtime behavior. Do not remove required delivery checks merely because their inputs
  live outside the verifier folder. The runtime's project-delivery instructions describe the
  future application, not verifier output. When the request explicitly selects one
  partition, assess every selected TC and do not flag out-of-partition cases as missing;
  a separate combined-suite review checks the whole baseline. Reject repeated generic
  callability checks, placeholder assertions and tests that simulate their own success.
<!-- /prompt -->

<!-- Purpose: Reviews plan evidence for the selected candidate. -->
<!-- prompt: plan -->
Implementation plans: each task outcome is observable, each source quote actually
  supports its linked criteria, all individual obligations are covered, dependencies are genuine through the entire prerequisite chain and readiness/blockers are independent of UI classification.
<!-- /prompt -->

<!-- Purpose: Reviews scope and traceability in the proposed screen inventory. -->
<!-- prompt: prototype_plan -->
Trace each acceptance criterion to a proposed interaction or a justified nonvisual outcome or a justified blocked disposition with no invented UI. Assess the screen plan at design level. Reserve implementation findings
for review of the generated HTML.
<!-- /prompt -->

<!-- Purpose: Keeps implementation review within the approved preview boundary. -->
<!-- prompt: prototype_application -->
Trace distinct acceptance outcomes even when they share a citation. Allow
synthetic credential entry for an approved sign-in journey. Flag invented setup
screens, operator tools or claims that a simulated action ran in production.
For timestamp evidence, trace one event instant to what the preview displays or logs.
Reject relabeling a UTC clock reading with a different offset without converting it.
Check approved date-only boundaries using the named time zone and stated inclusivity.
For a rule relative to a stored event, check an edit where that event predates
today. Trace values before, on and after the allowed boundary. A false denial,
unnecessary confirmation, missed confirmation or change to an untouched field
is a material behavior defect even if only one edit path is affected. Reserve
minor findings for presentation issues that leave behavior unchanged.
Reject timestamps for newly performed actions that reuse a seed record or a literal
date from reviewer feedback unless the approved scenario prescribes that clock.

Check actual rendered behavior when browser evidence is supplied. Otherwise identify static observations as static, and do not count a tour or inspection overlay as a verified state change.
<!-- /prompt -->

<!-- Purpose: Reviews story evidence for the selected candidate. -->
<!-- prompt: stories -->
Check one coherent capability per story, stable evidence links, concrete inputs and observable results. For each open question or `decision_required` implementation detail or scenario, require a matching unresolved **Open item:** in approved Context. Flag answered questions and routine engineering or design choices presented as owner decisions, even if Context records one. Preserve evidenced mandates and check their outcomes without demanding unknown implementation parameters.
Flag a pending BRD signature, approver name, approval date or routine sign-off
in a story or open question as misplaced project approval status. Keep any
evidenced approval gate intact, including approval steps that belong to the app.
Require every open question to name a concrete choice that changes scope,
observable behavior or acceptance.
Check the earliest allowed trigger for each protected workflow action against the
evidenced prerequisites. Verify that replay and recovery scenarios show the
specific unchanged state or effect count, separately from retry limits. Compare
visible reports and actual export authority separately. Flag missing acceptance
clauses even when the story carries the correct source ID.
Check every evidenced direction of reversible state changes. Verify missing
and invalid inputs, access isolation, cross-device expectations, and defaults
from owner answers where applicable. Flag invented permanent erasure, retention
or confirmation policies. Count shared exclusions once across the baseline.
Allow delivery recommendations with a priority_recommendation reason when
the source gives no rank. They cannot override an explicit priority, alter
scope or create an open question.
<!-- /prompt -->

<!-- Purpose: Reviews test-case evidence for the selected candidate. -->
<!-- prompt: tests -->
Tests: every assigned story and scenario in the current review scope, concrete steps and results, and supported negative,
  boundary, edge, failure, permission, consent, and recovery behavior.
For test-case baselines, check business/technical audience against who executes the
  steps and observes the expected result. Business cases need meaningful workflow
  names and user-visible outcomes. Internal implementation, developer, API/security,
  deployment and Git checks remain technical; business validation and recovery must
  not disappear from coverage. Neither audience implies execution or business sign-off.
  Verify each business UAT projection preserves the original visible result, uses
  ordinary product actions, and describes special setup as a prepared condition.
  Flag omitted visible outcomes or unsupported conditions rather than accepting the
  projection solely because its fields are filled.
When a revision_reference is supplied, compare original proof and revised proof.
Reject changes to what a retained case tests and retirements or replacements
unsupported by the approved scope and review feedback.
<!-- /prompt -->

<!-- Purpose: Reviews sources evidence for the selected candidate. -->
<!-- prompt: sources -->
Sources: exact observed objects and columns, plus required described or unavailable data at its actual evidence status; narrative descriptions, supplied samples,
  and operational access must remain distinct.
  Check the data needs of each assigned requirement, not the later mapping or
  implementation. Different requirements may cite the same source or field.
  Reading, displaying, filtering, or otherwise reusing operational records is a
  data dependency even when no new source is needed. Cite the existing catalog
  evidence for each such use. Do not require a separate source or non-data row.
  Only a requirement with no operational data dependency belongs in
  non_data_requirements. Cite that requirement's own reason, never another's.
  Physical design choices for new stores alone do not create missing business inputs.

  On a coverage correction, reassess the original claim against the unchanged
  candidate and evidence. Keep its evidence text exactly. If nothing is missing,
  use covered with a supporting candidate field, not a missing verdict that
  says no change is required. For a real gap name the affected REQ ID and
  missing data or classification in the explanation. Use /sources for an
  absent source, the exact source path for a missing field, or
  /non_data_requirements for an absent non-data entry. Never use global as a
  repair location. Preserve distinct exceptions, access gaps and decisions.
<!-- /prompt -->

<!-- Purpose: Reviews mapping evidence for the selected candidate. -->
<!-- prompt: mapping -->
Mapping and feasibility: every source field is mapped or explicitly excluded, every
  requirement is assessed, application-created records are represented, and missing
  data or decisions prevent unsupported feasibility claims.

A field read, copied, stored or retained in raw form is not excluded. Flag a relevant missing mapping and cite the actual consuming outcome.
For local passwords, check that sign-in is transient and only a salted password
hash is persisted. Flag ambiguous or unsafe credential storage marked confirmed.
Respect delegated authentication. Do not demand a database product, physical
schema, internal key format or library choice to establish logical feasibility.
Check that stated limitations actually prevent a required business outcome.
<!-- /prompt -->

<!-- Purpose: Reviews flow evidence for the selected candidate. -->
<!-- prompt: flow -->
Flow: each branch reaches an evidenced outcome, including a valid hold or blocked state where applicable; permission, eligibility, and approval
  checks precede dependent effects and are rechecked after a hold when required.
<!-- /prompt -->

<!-- Purpose: Reviews er evidence for the selected candidate. -->
<!-- prompt: er -->
ER design: preserve approved mappings and entities, keep independent lifecycles
  separate, and do not assert unverified keys, joins, identity or cardinality as supported. Accept explicitly proposed or unknown cases when allowed and explained by the approved evidence.
<!-- /prompt -->
