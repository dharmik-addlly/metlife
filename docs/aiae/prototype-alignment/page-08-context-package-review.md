# Page 08 - Context package

Status: **complete - implemented and independently verified**.

Approval recorded 16 November 2026: the user said **"proceed"** for P08-01-P08-08 and the explicit package data/job/Context-only approval dependencies. GPT-6 Sol implements; GPT-6 Astra independently verifies. Existing uncommitted Page07 work is preserved.

Reviewed 16 November 2026 by GPT-6 Astra after Page07 passed 14 independent browser groups and 3 focused questionnaire tests. Scope: **`context.html?sys=...&view=package`**, including its displayed document, local content editing/version/export/reopen controls, draft/retry entry points and approval/next-step transition. Requirements bodies, repository-baseline implementation, global role/lifecycle redesign and later pages are outside this review.

Platform naming remains market-agnostic **AIAE Lead Management**. Japan is the depicted project, without “example” branding. Other-market data and compatible document links remain supported.

## Authoritative requirements

Source: `docs/aiae/blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html`.

| Evidence | Requirement for this page |
|---|---|
| `#PRD-01`, p24, line7429, Context and solution plan | “Create an editable context package: workflows, agents, rules, controls, integrations and implementation plan.” Link requirements, assumptions and dependencies. These are six content areas, not a requirement for six separate documents. |
| `#PRD-01`, p24, Context and solution plan acceptance | “Exported context retains all six areas, source links, open questions and version when reopened.” Export and demonstrable reopening are missing functionality, not optional wording improvements. |
| `#PRD-01`, p24, Context reconfiguration | Validate edited context against project, structure and baseline; preview conflicts before updates. Valid changes apply; invalid/stale input cannot overwrite the prior version or another project. |
| `#PRD-01`, p24, Discovery / initial gaps / projects | Keep source, owner and unknowns; separate facts, assumptions and missing inputs; preserve project versions and isolation. Current questionnaire responsibility and Understanding corrections must not disappear from the package. |
| `#TDD-AGENT-MAP`, p94, line7562 | Use current permitted inputs; unsafe/unreadable input holds affected work. “Hold affected work until the named reviewer approves the exact output version.” Required reviews cannot be disabled; agents cannot invent approval. |
| `#SAD-04`, p62, line7473 | Projects and their versioned records retain source metadata/readiness. Source version/ownership cannot be inferred from filenames or copied from a project role. |

These establish required behavior. The compact section editor, version selector and local JSON export/reopen proposed below are implementation choices. They do not imply a production document service or live AI generation.

## Preserve

Keep the readable document cover, table of contents, in-page anchors, source register, lead journey, assumptions/dependencies/exclusions, existing project-specific business content, Request changes, local drafting progress/retry, source links and existing approval records. Keep repository-baseline navigation after a valid Context approval. Preserve partial inputs as explicit pending work; do not invent missing business rules, versions, owners or permissions to make the package look complete.

## Confirmed findings

1. **The active package is static and incomplete against the required content areas.** Four sections render: Context summary, Source register, Lead journey map, and Assumptions/dependencies/exclusions. Workflows/rules are represented, but agents, controls, integrations and implementation approach lack a clearly complete, editable solution outline. The active view has no content editor or package export/reopen control. The legacy revise job only increments metadata and a diff message; it does not update the rendered section content.
2. **The package drops current evidence and responsibility.** It renders library definitions rather than an immutable snapshot of the current Understanding. Saved user corrections and questionnaire unknown owners/actions are absent. “Conflicts settled” displays a proposed quiet-hour value even when the conflict remains unresolved. Six files/nine answers are claimed without differentiating held inputs or unresolved measures.
3. **Source register and approval evidence still guess metadata.** The register substitutes the project Data Owner, parses versions from filenames and uses project creation time as the added date. The approval snapshot also parses filename versions and maps non-quarantined statuses to read. This contradicts the actual nullable source metadata now captured on Understanding.
4. **Approval bypass is confirmed in the browser.** With Aiko selected (Business Owner, not the configured Data Owner) and a source quarantined, Approve Context Package set the gate to approved while `approvedBy` remained null and `signoffs` remained empty. It recorded fallback approval attribution and started `requirements.generate`. Source calls `approveAsPersonas`, then unconditionally forces the gate approved even when that helper does not produce a valid signoff. `withApprovalLock` only prevents duplicate concurrent actions; it is not a permission/readiness check.
5. **Direct package entry bypasses the new Understanding guard.** An empty package reached directly starts `context.package` even while a source is quarantined. Package mount/retry/draft paths do not share the readiness check. This is a narrow current-page dependency, not a request to audit every job in the prototype.
6. **The claimed version lock is not a content snapshot.** Rendering continues to use live definitions/source records; revision labels are not independently reopenable package versions. Old approved content cannot be reliably reconstructed from these records. Approval should bind exact package content, source/questionnaire versions and the actual reviewer.
7. **Copy/states/tour overstate behavior.** The caption still says Stage 1 of 12, title uses old platform branding, and completion text says approval automatically starts Requirements despite the displayed repository prerequisite. T20-T22 still use India/Arjun and an approve-as-persona story. Loading/error/empty and retry need package-specific nonmutating handling.

Source references: `assets/js/data/context.js:239`-`:260` (four package definitions), `:598` (metadata-only package records), `:728` (draft job), `:746` (revision job); `assets/js/pages/context.js:597`-`:692` (approval sources and document), `:712`-`:790` (automatic preparation/view), `:914` (live document body), `:1085` (mount), `:1249`-`:1295` (approval), `:1332` (change request); `assets/js/components.js:1424` (locking helper); `assets/js/model.js:534` (persona shortcut); `assets/js/data/tour-steps.js:158`-`:177` (T20-T22). References describe the baseline and may move after implementation.

## Proposed changes for approval

| ID | Concrete change | Preserve / boundary |
|---|---|---|
| P08-01 | Use **Context · Context package** and **Review the versioned context, pending inputs and required sign-off.** Display factual eligible/held-source and answered/unresolved counts. Preserve the four useful sections and add a compact **Solution outline** so workflows, agents, rules, controls, integrations and implementation approach are explicitly covered. | Six areas do not mean six new documents. Reuse agreed project content; missing details show Not recorded/Pending with responsibility. Do not generate invented architecture or treat later Design decisions as approved. |
| P08-02 | Build package content from the current reviewed Understanding, explicit user corrections, questionnaire version, actual source metadata, assumptions/dependencies and pending gap/unknown records. Unresolved conflicts remain **Pending decision**; held/unavailable evidence remains excluded from usable claims and listed with its hold. | Preserve original evidence and legacy documents. Use actual source versions, per-file owners, permitted use and recorded dates; unknown metadata stays unknown. No filename inference, guessed facts/extraction counts or retroactive approval attribution. |
| P08-03 | Add **Edit draft**, Save and Cancel for the package's six content areas and associated assumptions/open questions/source links. Saving changes actual rendered content, records actor/time and creates a new immutable project-local package version. Show a compact change/conflict preview before applying; reject stale base versions or wrong-project/invalid structure without overwriting saved work. | Minimal local state, no generic document framework. Existing approved versions stay read-only; editing creates a new draft requiring fresh review. Opening older versions never changes current content or restarts jobs. Existing incomplete legacy records remain readable with unavailable provenance explicitly marked. |
| P08-04 | Add **Package version**, **Export package** and **Reopen exported package**. Export one portable JSON package with all six areas, source links/metadata, pending inputs, assumptions/dependencies, version and recorded review data. Reopen locally in a validated read-only view; malformed or wrong-project files produce a clear error and do not mutate saved data. | No server, external upload or automatic import/application. Exported text is treated as data. Reopening proves retained content/version; it does not certify signatures or grant approval. Keep existing in-page document links. |
| P08-05 | Guard direct entry, automatic drafting, Retry and explicit draft actions with the same narrowly scoped readiness used by Understanding. Explain holds/missing permission/missing responsibility/stale source review with a route back to Understanding. Leave valid older packages readable while new drafting is held. Use explicit local loading/error/empty states and package-specific Retry/Return. | Missing version/owner with recorded accountable follow-up stays pending and is not an automatic blanket block; missing permitted use and affected-work holds remain blocking. Extend only the package entry/job dependency, preserving questionnaire and source-security behavior. |
| P08-06 | Replace the all-persona/forced approval shortcut with an explicit named-review flow. Show the configured Data Owner/relevant existing gate reviewer and exact package version. Request review records a request, not a signoff. Only the selected authorized reviewer can confirm that version after required readiness/decisions pass. Record actual reviewer/time, version/content/source/questionnaire snapshot and decision; double clicks cannot create duplicate signoffs. | Reuse existing capability/approval helpers where correct, with a narrow Context-only adapter if needed. No new role or global gate redesign. Do not mark every section reviewed on behalf of the user or invent a reviewer for old records. Any edit creates a new draft and invalidates approval only for that new draft, preserving prior approved versions. Responsible nonblocking unknowns can remain visible; required decisions and explicit Holds cannot be silently cleared. |
| P08-07 | After valid approval show the recorded signoff and **Review repository baseline** using the existing route/control. Remove the unconditional `requirements.generate` start from this page; expose the existing Requirements continuation only when its existing prerequisite is met. | Preserve the repository-baseline feature and current gate semantics. Do not implement Requirements or change its renderer/jobs. This corrects the current page's contradictory release action rather than globally rewriting the lifecycle. |
| P08-08 | Update **T20-T22 only** to Japan and the actual named-review workflow, content editing/version/export and pending-input behavior. Keep desktop/mobile layout, source-table scrolling, keyboard access, section links and Request changes usable. | No other tours, global sidebar changes or “example” labels. General conversation drawer implementation remains untouched. |

## Explicit shared dependencies

Likely files: package-specific portions/actions in `assets/js/pages/context.js`; package content/upsert/draft/revision helpers in `assets/js/data/context.js`; Context CSS; package-only title/caption in core/shell; T20-T22; focused test/checker expectations. Reuse the Page07 readiness helper for package entry so its already-approved distinctions remain consistent. New package snapshots can use a local `sys.context` record while preserving legacy `context.package` IDs/links and existing artifact references.

The approval dependency is explicit: replace this page's use of the persona shortcut/forced status with actual current-actor capability and version-bound approval. Prefer the existing shared API; any necessary adjustment must be Context-only and preserve other gates. Remove only this package page's premature Requirements-start call. Shared role definitions, persona switching, unrelated lifecycle gates and future page bodies are not approved for changes.

Preserve Page06 questionnaire versions/submit and Page07 source metadata/gap/correction behavior. A new package draft snapshots those records instead of rewriting them. Do not rewrite legacy approved records to pretend they contain evidence that was never stored.

## Browser evidence

Installed Edge/CDP in isolated state: [runner](evidence/page-08/review-package.cjs), [three baseline groups](evidence/page-08/baseline/results.json), [captured UI/state](evidence/page-08/baseline/captures.json). [Desktop](evidence/page-08/baseline/desktop.png), [mobile](evidence/page-08/baseline/mobile.png), [before held-source approval](evidence/page-08/baseline/before-approval.png), [after approval](evidence/page-08/baseline/after-approval.png), [direct held entry](evidence/page-08/baseline/direct-held-entry.png).

Desktop 1440 x 900 and mobile 390 x 844 have no horizontal document overflow. The grouped document and section navigation are usable; the source table scrolls. The probe completed the local package job to reach a draft, then observed the actual approval button and direct entry. All mutations were confined to disposable browser data. No external requests/runtime errors. Requirements job status was inspected only; no Requirements body was reviewed.

Current route shape: `context.html?sys=<saved-project-id>&view=package`. Concrete tested routes are recorded below. The Page07 browser route remains documented in its completed audit.

## Approval gate

- User approval: **received**, 16 November 2026, for P08-01-P08-08 and the package data/job/Context-only approval dependencies above.
- Implementation: **complete** by GPT-6 Sol; independent source and browser verification **passed** by GPT-6 Astra on 16 November 2026.
- Required verification: six areas and truthful provenance/pending inputs; content edits actually applied; Save/Cancel/stale conflict rejection; two immutable versions; export/reopen round trip and invalid/wrong-project rejection; source/questionnaire history and project isolation; held/direct/retry draft guards; authorized versus unauthorized/missing/stale approval, exact signoff and double click; no premature Requirements start; existing baseline link; initial/returning/loading/error/empty states; desktop/mobile/keyboard/tours; protected prior pages and unaffected gates.
- Next page review only after completion: the **repository-baseline review reached after Context approval**, with its own scope and approval gate. No downstream implementation is authorized by this plan.


## Implementation and independent verification - 16 November 2026

P08-01-P08-08 are complete. Eight prototype files changed: `assets/js/pages/context.js`, `assets/js/data/context.js`, `assets/css/pages/context.css`, `assets/js/core.js`, `assets/js/shell.js`, `assets/js/data/tour-steps.js`, `assets/js/model.js`, and `dev/check.js`. The model change is restricted to validating and recording the current Context Package version; other gates retain their existing working-version behavior.

The package now contains all six solution areas alongside its four existing sections, truthful evidence and pending responsibilities, editable immutable versions, change preview and stale/wrong-project rejection, actual JSON download and validated read-only reopen. Approval records the configured current reviewer and exact content version after explicit area reviews and existing prerequisites. It preserves historical signoffs and never starts Requirements automatically. Missing metadata remains unknown. Historical records without saved content state their provenance limitation.

Independent Edge/CDP verification: **14 functional groups passed**, plus no runtime errors or external requests (15 entries in [results](evidence/page-08/verified/results.json)). The reusable [runner](evidence/page-08/verify-package.cjs) uses isolated browser storage and retains previously passing groups when checking localized corrections. Coverage includes held direct/retry/job-completion paths; six areas and factual provenance; Cancel/Preview/Save and immutable older versions; stale handler and wrong-project rejection; actual download/native file reopen, malformed/nested-invalid/wrong-project files and untrusted approval data; named request/unauthorized/missing reviewer; exact authorized signoff and double click; historical approval/new draft/current holds; initial/saved simulated states and Retry; mobile keyboard/editor/source-preview reachability; project isolation; unrelated-gate version behavior; protected source boundaries; concrete tour route; and visible inherited milestone blockers.

Corrections found during verification were resolved: stale edit previews retain their captured content instead of disappearing; inherited approval prerequisites are shown before approval; phone-width contents navigation stacks above the body. Mobile source preview uses the existing native dialog; the harness checks its implicit dialog semantics. Scroll reachability checks use instant scrolling to avoid measuring an in-progress smooth scroll. No shared dialog or scroll behavior was changed.

Desktop **1440 x 900** and mobile **390 x 844** have no horizontal document overflow. [Desktop draft](evidence/page-08/verified/draft-desktop.png), [named approval](evidence/page-08/verified/named-approval.png), [mobile package](evidence/page-08/verified/mobile-package.png), [mobile editor](evidence/page-08/verified/mobile-editor.png), [source preview](evidence/page-08/verified/mobile-source.png), [historical approval](evidence/page-08/verified/historical-approved.png), and [reopened export](evidence/page-08/verified/reopened-export.png) preserve visual evidence.

Protected Page06 questionnaire render/submit, Page07 Understanding content, shared conversation drawer/components, workspace fixtures and wizard source compare unchanged to the captured baseline. The removed unused package helper was only a boundary marker; the preceding Understanding slice is byte-equivalent. An isolated non-Context approval with a supplied packageVersion still records its normal working version. No React frontend files were changed.

The existing focused questionnaire suite passed **3/3** with the documented invocation-only Edge workaround: [test evidence](evidence/page-08/focused-test-edge.md). Changed JavaScript syntax checks passed, the static checker reported **0 errors / 0 warnings**, and `git diff --check` passed.

### Browser route

Tested read-only preview under the prototype base:

`metlife-lead-nurture-aiae/context.html?sys=jp-newsletter&ws=ws-jp-digital-sales&view=package&at=context.documents&u=1`

This checkpoint contains an older package record, explicitly marked with unavailable historical content provenance. It previews the package presentation; it does not permit editing or grant a live approval. [Route evidence](evidence/page-08/verified/browser-route.json), [screenshot](evidence/page-08/verified/browser-route-preview.png).

The editable acceptance project used `context.html?sys=newsletter-subscriber-nurture-with-consultation-handoff&view=package` in isolated test storage. That project is not injected into the user's browser. For an editable project in normal storage, create/open a project, complete Clarification questions and Understanding, then open **Context package**; the route uses that saved project's actual ID and no `at` preview parameter.

Scope limits remain intentional: local prototype snapshots and JSON are not server storage or cryptographically verified signatures; reopened files cannot authorize a live project. Source extraction, external authentication, repository verification and future workflow bodies were not implemented here. The repository-baseline review is the next separate approval gate.
