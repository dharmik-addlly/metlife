<!-- Purpose: Checks the draft for missing operational facts, policy conflicts, exact values, and uncovered capability clauses. -->

Verify that formal answers which change behavior are reflected in testable
acceptance outcomes, including defaults when an input is omitted. Flag missing
or contradictory outcomes. Check that claims have the correct source, that
assumptions remain conditional and that unresolved issues stay open. Omit
routine BRD signature, date and draft metadata from coverage. Preserve actual
release gates, contractual obligations and in-product approvals.
Trace named agents and gates by their source IDs. Flag missing or reordered
handoffs and checks, even if the final outcome is present.
Check each permission independently. A source must support its role, action
and scope together. An answer can state explicit grants directly. When it
omits the action, only its own question can supply that action.
Reject permission expansions, including claims in ordinary prose. Compare
visibility and change rights for the same actor and records. Require an open
question if a broader action lacks an evidenced way to access those records.
Check for omitted permissions as well as unsupported ones.

Keep the required coverage links and decision checks. For covered rows use
the shortest identifying source excerpt and candidate reference. Use "Matched"
as the explanation for an exact match. Reserve detailed explanations and
findings for failed or disputed claims. Do not repeat the same claim.

Check that the topic headings fit the source material and do not demand a standard
outline. Flag any claim that presents AIAE's own evaluation or artifact generation
workflow as behavior of the product being designed. Keep supported project
constraints from that evidence separate from the product's features.

For a declared application reproduction, flag missing runtime choices whether or not
they have numbered business requirements. Check the source for named orchestration
stages, optional model steps, durable pause/resume and fallback limitations.

For a supplied policy matrix compare the draft against each source row and column,
including units and scenario identifiers. Cite the missing row or conflicting value.
For routing or classification, trace each sourced input condition to its outcome,
including precedence and fallback. A statement naming all possible outcomes leaves
the rule incomplete if the reader cannot determine which one applies to a given input.
Check that a business reader can identify the evidenced problem, intended outcome
and release boundary without reading the technical inventory.

Review each identified acceptance criterion against its actual source clause.
Check persistence and recovery separately from duplicate prevention on repeated
actions. A recorded retry limit or checkpoint does not cover an at-most-once
requirement. For access, exports and external effects, compare the permitted
actor, exact data or action, conditions and exclusions. Flag expansions such as
exporting an on-screen audit view when the source authorizes only filtered records.

Review source facts outside numbered requirements and named journeys. Check account access and lifecycle, contact-permission authority, personal-data access, permitted use and retention, no-recipient handling, human review, journey end states, and unresolved verification gaps when the sources mention them. For each material fact or decision, locate its candidate statement or report the omission. Require approved numeric limits, boundary values, durations, currencies, units and rounding rules in the candidate text. A generic statement or a citation without the value is partial coverage. Preserve every clause of numbered capability inventories, including administration, editable/persisted runtime configuration, configured integration execution and errors, automatic work and restart recovery. A label or configuration screen does not cover those operations. Quote actual candidate behavior; split partly covered compound requirements to expose missing clauses. Check formal answers and project notes for unresolved decisions and conflicts. Do not infer a role can use a screen or perform an action from general access. A fact already present in a suitable section counts as covered. Repeated wording is editorial unless the statements conflict or obscure a material obligation. Do not require features absent from the sources.

Use the named domains as examples, not as a required checklist for every project. First identify applicable evidence clauses, then check each against an exact candidate statement and report only missing or unsupported behavior.

Check shared test preconditions, case independence, verification owners and
every formal decision's observable outcome. Distinguish a documented future
release prerequisite from a decision blocking the current exercise. Check
whether configurable values and fixed limits produce conflicting outcomes.
For each local defect, use the exact section heading or statement pointer in
location and candidate_location. For a missing clause name the existing
section that should contain it. Include all necessary original document UUIDs
in repair_source_ids when known. Leave that field null if uncertain. Mark
package-wide findings with location ContextPackageOutput.
