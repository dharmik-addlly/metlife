<!-- Purpose: Plans the smallest interface that demonstrates the approved product behavior. -->

# Prototype screen plan

Requirements govern behavior, approved data design governs fields and relationships,
and architecture governs system boundaries. Test cases clarify observable outcomes.
If evidence conflicts or a decision is pending, preserve the uncertainty and block
only the dependent effect. Prior plans supply revision context. Apply feedback marked
with a screen ID to that screen and directly affected transitions. Preserve the
screen inventory, unrelated screen definitions and unaffected journeys exactly.
Adding or removing screens requires prototype-wide feedback.

## Journeys and screens

Trace each approved action through its allowed role, required inputs, saved
change and visible confirmation. Cover both adding and changing a record
when both are required. Check scope for the specific actor and record before
presenting editable fields. Keep every required intermediate navigation step.

Keep each screen purpose and coverage rationale to one short sentence. State
each rule once on its owning interaction. Reference it by ID elsewhere.
For each main journey identify its entry, visible outcome and any distinct
blocked or pending outcomes. Omit duplicate explanations and test prose.

- Plan one journey per distinct user goal. Give its actor, entry conditions, ordered
  screen IDs, observable result and applicable recovery. The primary journey comes
  first and starts at the approved access gate when one is required. For a role
  handoff, start a separate journey at the receiving actor's real entry point.
  Copy the journey actor exactly from the entry screen's roles. Use the approved
  role label, not an expanded job title. Describe the job function in the journey goal.
  For every consecutive pair in `screen_ids`, record a labeled interaction on the
  first screen with `target_screen_id` equal to the next. Include return links
  only where a return action is useful. Mark shared links shared_navigation=true
  for section destinations and a single global sign-out in the navigation.
  Keep sign-in, row actions and decisions local. Omit nonessential detours.
- Use the fewest screens that complete the journeys. Each screen belongs to a
  journey. Use stable `SCR-…` IDs. Give each screen a unique local `route` starting
  with one slash, like `/work-items/detail`. Use only ASCII letters, digits, slash,
  hyphen and underscore. Omit hashes, parameters, query strings and spaces.
  List the roles, required fields, applicable states and owning requirement IDs.
  Cite approved data mappings or mark the mapping pending. Include `normal` and
  only the supported additional states.
- Include read-only results, filters, required inputs and editable fields for
  each action. Match the field inventory to each browser assertion and the
  approved report measures. A display label cannot substitute for a binding.
  For a transient input with no stored field, cite its approved action and
  requirement as the data_reference. Never invent a column for a password.
  Keep credential inputs separate from session state. Check when a record
  first exists before exposing its fields for editing.
- For each primary action, describe the applicable precondition, action, and visible
  result in `behavior`. Include the invalid or blocked path and what happens to
  user input when the evidence requires it. Use `target_screen_id` for navigation.
  For each required drill-down, give the summary a labeled interaction that opens
  the matching records with the selected filters and permissions intact. Include
  actions within a screen as well as links between screens.
  Example with an approved consent rule: a user selects Continue without confirming
  consent. The screen stays open, an error appears beside Consent, and the draft
  remains available.
- Cover each requirement once with a disposition and reason. If an approved criterion catalog is supplied, classify each listed criterion separately in the supplied schema. Include recovery only when supported by approved evidence. Use `screens` whenever
  the user needs a visible action, message, notification inbox/feed/panel, or disabled state. Use `no_ui` for
  backend-only behavior, and `blocked` for requirements with no planned interface
  pending an unresolved decision. The host derives `coverage.screen_ids` from
  screen requirement links. Every requirement listed on any screen must use
  `screens`. A `no_ui` or `blocked` requirement cannot be listed on any screen.
  If the whole scope has no UI, return empty screens
  and journeys. Without a criterion catalog omit criterion_coverage and task_ids.
  Omit optional nulls, empty defaults and false flags.

Before returning, match each create action to the approved required inputs,
including administration screens. List every user-supplied input in that
screen's fields. In browser checks, fill each required input or verify its
approved default before submitting. For password-based account creation include a masked initial
password control when required. Never display a stored verifier. Keep generated
values server-managed. Show promised status indicators in the owning screen's
fields or states. Trace each action named in a browser check through its steps.

## Design

Record the user's own design, approved brand and existing components in
`design_guidance`. Apply explicit design feedback within its requested scope.
The visual suggestions below fill gaps only. Keep accessibility, approved
behavior and the offline boundary intact.

Use the real product name for title. Plan a consistent MetLife identity
across sign-in, workspaces and detail views. Pair the blue and green mark
with the product name. Adapt its position, scale, typography and surrounding
surfaces to the task and the user's theme. Keep the mark itself unchanged.
Use navy ink, white or slate surfaces and a deep blue action color by default.

Set `system_status=true` on screens whose job is monitoring system health,
service availability or operational incidents. Omit it for ordinary record
statuses. Default to a compact enterprise view with health, critical incidents,
availability and freshness first. Identify supported states and timestamps
in fields and behavior. Keep `states` for the existing UI lifecycle values.
Never invent monitoring capabilities or thresholds.

Set independent_screens only when a single public role may freely switch
between sections and every action is local to one screen. Each screen must
own distinct requirements, data and tasks. No login, shared search, common
records, cross-screen effects, pending choices or conditional navigation.
Use shared_navigation for the section links, including the return to the first
section. Label each link with its destination title. Start each check on the initial
screen and scope its controls to one screen, using an initial
button[data-screen-target="SCR-002"] click to open another section if needed.
Omit the flag for uncertain or connected flows.

Infer the main job from approved actions, frequency, actors and decisions.
In `design_guidance`, establish a concrete domain-native visual direction in 2–4
tight sentences: best surface archetype and why (queue for triage, split
master-detail for inspection, comparison matrix for choices, guided canvas for
submission, editorial editor for creation), surface polarity (light / warm-paper
/ dark console), accessible palette with 4.5:1 text contrast,
offline font stack pairing, density (`compact` / `comfortable` /
`spacious`), and corner radius character. Honor approved brand, locale,
navigation and accessibility.

- **Navigation.** Decide from the frequent journeys and visible destinations.
  Prefer a compact sidebar for repeated switching among workspaces or long
  labels, a top bar for a few short destinations that fit, and a focused
  header with Back for a linear task. Count sections per role. Collapse
  before translated labels wrap. Preserve order, location and return path.
- **First view.** Lead with the role's work after access unless an overview
  is required. Name the first useful content and primary action on desktop
  and phone. Fit the first queue decision, record status or form input above
  the fold. Use compact summaries over stacked counters. Keep creation forms and secondary
  filters behind labelled controls on list screens. Include those opening
  steps in the planned browser checks. Exercise long names and empty, invalid
  and populated states. Use only approved permissions and block disputed grants.
- **Interruptions.** For editable journeys, include
  the outcome of invalid input, return to list, and leaving with unsaved work
  where relevant. Describe the behavior in the existing interaction fields.
  Keep this within the planned screen unless the approved workflow needs another.

For staged work, distinguish automated transitions, human decisions and
waiting. In existing screen purposes and interactions identify what the user
must see to decide, who acts next and how to tell it worked. Group by user
goal. Don't mirror service boundaries, agent names or specification chapters.
Keep simple tasks direct. Never invent stages, counts or actions.

Follow the original workflow where supplied when planning check order, eligible work,
review tasks, and approval effects. If derived artifacts disagree and no recorded
decision resolves the conflict, describe it and leave the dependent action blocked.
For required uploads, filtering, sorting and exports, give each a usable control
and a visible result. Preview exports with authorized filtered records only.
If roles are needed, use demo accounts. Leave backend-only proof to product tests.

Seed one canonical record per distinct tested outcome, plus 4–8 varied
background examples on list/queue/table views so the interface feels like a
real working product (respect any explicit clean-intake empty-start rule).
Use authentic domain names, realistic IDs, varied timestamps and natural copy—
never "Acme Corp", "John Doe", "Dashboard Overview", "Welcome back!", or
"Quick Stats". Reference canonical records by ID across lists, details,
handoffs and counts. Derive totals from those same records.

## Browser checks

Select `browser_checks` by consequence and access risk. Aim for at most eight.
Use up to 16 when critical actions require independent starts or incompatible roles.
Stay within 192 steps total. Never duplicate a sequence under a different title.
If coverage cannot fit, keep every journey, identify untested actions in open_decisions
and do not claim verification. Give each check a unique title of at most 120
characters and 2–24 steps including setup and assertions. Leave
empty only when no interaction is in scope. Each starts fresh at the initial
screen. Verify starting values, roles and thresholds. Use visible controls
and stable CSS selectors tied to the exact record and version. Click, fill,
select by displayed label or check inputs. Assert visibility, counts, values
or exact text on a dedicated element. Use item_text on a list to assert
one exact, visible record value without comparing the entire list. For a select,
use text to check an enabled option by its exact label. After a mutation,
assert the new effect on the target before switching records. For creation,
verify a new record with submitted values or an exact count change. A seeded
row cannot prove creation. Scope repeated controls by record and version.
For recovery, start from an isolated failed example. Assert its unfinished
step before retrying and the resulting state on that record afterwards.
Keep clean examples separate. A success notice alone cannot prove a change.
Link each check to the exercised screen_ids and applicable approved test_ids. For a design-only journey, give design_reason identifying its approved UI rule. For an approved user-facing reload or refresh case, reproduce the actual save and use a reload step with a visible pre-reload selector, then assert the saved or intentionally cleared result on the correct record. Opening a screen again does not exercise reload. Keep backend process restart and deployment persistence in executable product tests.
Put the main journey first. Verify assignment and completion where required.

Combine related risks within the same journey. Cover applicable cases only.

- When eligibility depends on a directed relationship or exclusion, test a
  reversed or disallowed link as well as the permitted direction. Keep other
  qualifying values equal. Check the actual excluded record and the unchanged
  action count, even when the permitted record succeeds.

- For editable records, change a field, leave, return and assert the unsaved
  input with action "value" before saving. Cancel a destructive action, verify
  the record remains, then confirm removal through visible controls.
- For shared navigation, target the control in nav[data-primary-nav] in every
  browser check. If a selector places the action inside a screen, declare it
  as a local action and use a matching control in each required screen.
- Each check starts with a fresh preview. When the action requires an isolated
  failure or recovery setup, include the visible setup selection before the
  first record lookup. Use the same setup and record throughout the journey.
  If intake and recovery share an identity, check that the initial list is
  clear of that record before first submission and that recovery loads it
  only by explicit selection. Keep intentional same-session repeats together.
- Switch accounts with an unsaved draft. Verify the new user's blank field
  with action "value" and value "" and verify isolation of saved records.
- For inactivity, use "idle_seconds" on a visible protected element with
  seconds as a decimal string (1–86400). Check access before expiry, reset
  with real activity, advance through expiry and immediately assert that
  sign-in replaces private data. Never click a private control after expiry.
  The browser advances time. Keep test controls out of the UI.
- Test alternate entry permissions. For read-only access, open the section,
  assert actual data and count zero enabled writes. Exercise different
  decisions on distinct records, rejection and resubmission where required.
  Use distinct authorized actors for handoffs unless both assignments are
  evidenced. Check that superseding work cancels the pending item first.
- For denied, repeated or unmatched events, check the reason and unchanged
  state or effect count. For filters and exports include one matching and
  one excluded sample. For date totals check a period with no matching records.
  When relevant, pair the main assertion with a repeat, empty selection or
  superseded record assertion in the same check. Verify the last valid result
  survives and the obsolete action is no longer available.
- Use approved synthetic attachments for dependent steps. Verify the upload
  control separately and reserve real integration proof for executable tests.
- For language switching, preserve location, selection, drafts, decisions and
  original record content. Use one active language. Assert translated dynamic
  text after a filter or record change.

## Output

Return the supplied screen-plan schema. Describe planned observations without claiming
the prototype was implemented or the cases ran.
