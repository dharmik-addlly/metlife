# Global System Selector Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add one global system selector to the application header and make monitoring setup belong to the selected system.

**Architecture:** The shared shell renders the fixed India workspace and a system-context dropdown on every framed screen. Switching systems reuses the current system-scoped page when valid and falls back to system home from workspace pages. Monitoring setup keeps its existing five source types but stores values under a system ID and exposes the selected system inside its sheet.

**Tech Stack:** HTML, CSS, browser JavaScript, Node test runner, CDP smoke tests.

**Spec:** Approved user message in this conversation dated 2026-10-09.

## Global Constraints

- Workspace remains fixed to `India · Lead Management`.
- The selector appears on every framed screen and lists only systems in the active workspace.
- Workspace screens support `All systems`; system screens show the active system.
- Every option includes the system's current lifecycle stage.
- Monitoring connections are isolated by system ID.
- The monitoring sheet names the selected system and starts with a System dropdown.
- Keep the header and sheet compact on desktop and mobile.

## Review Focus

- A stale or foreign system ID must not appear or navigate outside the fixed workspace.
- Switching between systems on lifecycle pages must preserve the current page and view when valid.
- Selecting a system from a workspace page must lead to a usable system screen.
- Connections made for one system must remain disconnected for another system.
- Long system names must truncate without creating horizontal overflow.

---

### Task 1: Global Header System Context

**Files:**
- Modify: `assets/js/shell.js`
- Modify: `assets/css/shell.css`
- Create: `dev/global-system-context.test.js`

**Interfaces:**
- Consumes: `systemsHere(ctx)`, `safeProgress(sys)`, `AIAE.nav`, and shell action delegation.
- Produces: `renderSystemContext(ctx)` and `shell-select-system` behavior used on all framed pages.

- [x] **Step 1: Write failing browser tests**

Assert that workspace and system pages render the fixed workspace beside a system selector, options show lifecycle stages, the current system is selected, `All systems` is available, switching on a lifecycle page preserves page/view, and mobile has no horizontal overflow.

- [x] **Step 2: Run the focused test and verify RED**

Run: `node --test dev/global-system-context.test.js`

Expected: FAIL because the system selector does not exist.

- [x] **Step 3: Implement the shared selector**

Add compact native selection UI to the app bar. Handle `shell-select-system` by validating the selected system against the active workspace, preserving the current system-scoped page and view, routing workspace settings to system settings, and routing other workspace pages to system home.

- [x] **Step 4: Run the focused test and verify GREEN**

Run: `node --test dev/global-system-context.test.js`

Expected: PASS.

### Task 2: Per-System Monitoring Connections

**Files:**
- Modify: `assets/js/pages/operations.js`
- Modify: `assets/css/pages/operations.css`
- Modify: `dev/admin-surfaces-cleanup.test.js`

**Interfaces:**
- Consumes: active-workspace systems and session storage.
- Produces: `session.p_monitoringConnections[systemId][sourceId]` and a monitoring sheet whose selected system can change independently of the page.

- [x] **Step 1: Write failing monitoring tests**

Assert that the sheet contains a System dropdown, uses `Monitoring connections · <system name>`, replaces `India workspace`, and isolates source state after switching systems.

- [x] **Step 2: Run the focused tests and verify RED**

Run: `node --test --test-name-pattern='monitoring' dev/admin-surfaces-cleanup.test.js`

Expected: FAIL because storage and copy are workspace-scoped.

- [x] **Step 3: Implement per-system setup**

Resolve a selected system ID from the sheet, key connection reads and writes by system ID, include the system ID on every source action, and rerender the sheet when its System selection changes.

- [x] **Step 4: Run focused tests and verify GREEN**

Run: `node --test --test-name-pattern='monitoring' dev/admin-surfaces-cleanup.test.js`

Expected: PASS.

### Task 3: Integration and Responsive Verification

**Files:**
- Modify: root `*.html` files and `assets/js/load.js` for the cache revision.

**Interfaces:**
- Consumes: Tasks 1 and 2.
- Produces: refreshed localhost assets and verified desktop/mobile flows.

- [x] **Step 1: Bump the shared cache revision**

Replace `20261009-18` with `20261009-19` in root HTML and `assets/js/load.js`.

- [x] **Step 2: Run focused and full verification**

Run the new tests, `node --test --test-concurrency=1 dev/*.test.js`, and `node dev/check.js --quiet`. Record unrelated pre-existing failures without changing user-owned work.

- [x] **Step 3: Verify desktop and mobile screenshots**

Check workspace, lifecycle, and monitoring screens at 1440px and 390px. Confirm selectors fit, system identity is unambiguous, and no control overlaps.
