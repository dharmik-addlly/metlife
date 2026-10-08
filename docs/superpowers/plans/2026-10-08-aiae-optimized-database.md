# AIAE Optimized Database Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the 57-table AIAE schema and ER artifacts with a normalized 30-table AIAE model plus four native LangGraph checkpoint tables.

**Architecture:** `03_aiae_database_schema.html` remains the canonical structured schema catalogue. `04_aiae_database_er_diagram.html` mirrors its table IDs and foreign-key relationships while visually separating AIAE-owned tables from the four LangGraph-required checkpoint tables. Structural and browser tests prevent model drift and validate the compact interactive presentation.

**Tech Stack:** HTML5, CSS, vanilla JavaScript, PostgreSQL 16, LangGraph PostgresSaver contract, Redis Streams with Server-Sent Events, Node.js test runner, Chrome DevTools Protocol.

**Spec:** `docs/superpowers/specs/2026-10-08-aiae-optimized-database-design.md`

## Global Constraints

- Preserve unrelated worktree changes and deletions.
- Use exactly 30 AIAE-owned and 4 required LangGraph checkpoint tables.
- Child tables derive region through `projects.region_id`; do not repeat `region_id` on project-owned rows.
- Do not alter the native LangGraph table contract or replace it with `workflow_runs`.
- Keep large content in Blob Storage and database metadata in `artifacts`.
- Keep timestamps, relationships, query predicates, ownership, lifecycle, metrics, and audit data as typed columns.
- Use JSONB only for validated variable configuration and provider payloads.
- Keep both HTML pages standalone and offline-capable.

## Review Focus

- Native checkpoint fields or composite keys drift from PostgresSaver expectations; schema tests assert exact fields and keys.
- A removed table survives in an ER edge or Blob reference; cross-artifact tests reject unknown endpoints and legacy names.
- Consolidation creates ambiguous JSON without a discriminator; tests require type fields and validation descriptions.
- Mobile rendering clips a table name or modal field; browser tests check geometry at 320 px.
- Deep links name a removed or unknown table; browser and structural tests require safe no-op handling.

---

### Task 1: Optimized Canonical Schema

**Files:**
- Modify: `tests/test_database_schema.mjs`
- Modify: `03_aiae_database_schema.html`

**Interfaces:**
- Produces `schemaModel.domains`, `schemaModel.tables`, `schemaModel.latencyTargets`, and `schemaModel.globalDdl`.
- Each table retains `name`, `domain`, `purpose`, `scope`, `mutability`, `owner`, `fields`, `constraints`, `indexes`, `rls`, `retention`, and partition metadata.

- [x] Update structural tests to assert the 34-table contract, ownership groups, resolved foreign keys, normalized region ownership, required native checkpoint fields, and absence of removed notification, guardrail, Store, and vector tables.
- [x] Run `node --test tests/test_database_schema.mjs` and verify the old catalogue fails.
- [x] Replace the schema model, summaries, generated DDL, and search content with the optimized contract.
- [x] Run `node --test tests/test_database_schema.mjs` and verify all assertions pass.

### Task 2: Optimized ER Diagram

**Files:**
- Modify: `tests/test_database_er_diagram.mjs`
- Modify: `04_aiae_database_er_diagram.html`

**Interfaces:**
- Consumes canonical IDs and fields from Task 1.
- Produces `erModel.domains`, `erModel.entities`, and `erModel.relationships` with framework ownership metadata.

- [x] Update ER tests to assert 34 unique entities, valid field-level edges, required LangGraph internal relationships, and no legacy entity IDs.
- [x] Run `node --test tests/test_database_er_diagram.mjs` and verify failure against the old model.
- [x] Replace the duplicated schema subset, entity catalogue, relationships, counts, legend, and modal copy.
- [x] Run `node --test tests/test_database_er_diagram.mjs` and verify all assertions pass.

### Task 3: Blob References And Browser QA

**Files:**
- Modify: `tests/test_blob_storage_architecture.mjs`
- Modify: `05_aiae_blob_storage_architecture.html` only where old table names are referenced
- Modify: `tests/browser_database_artifacts.mjs`

**Interfaces:**
- Consumes `artifacts`, `artifact_links`, and `holds` from Task 1.
- Verifies all three standalone pages as one coherent database/storage package.

- [x] Update Blob tests and references from `files`/`file_versions`/`file_links` to `artifacts`/`artifact_links`.
- [x] Update browser contracts from 57 to 34 and assert ownership labels, modal field rendering, deep links, focus behavior, and 320 px geometry.
- [x] Run `node --test tests/test_blob_storage_architecture.mjs tests/browser_database_artifacts.mjs` and verify failures against stale references.
- [x] Apply the minimum Blob page and browser harness changes needed for the new contract.
- [x] Run the complete structural and browser suites and verify they pass.

### Task 4: Final Review

**Files:**
- Review: `03_aiae_database_schema.html`
- Review: `04_aiae_database_er_diagram.html`
- Review: `05_aiae_blob_storage_architecture.html`

**Interfaces:**
- Produces the final coherent AIAE database package.

- [x] Search for every removed table name and classify any remaining prose reference.
- [x] Validate HTML/JavaScript syntax and run the complete Node test suite.
- [x] Open all three pages through localhost and capture desktop/mobile screenshots.
- [x] Verify no overlap, blank canvas, runtime exception, clipped field, or broken modal.
- [x] Review `git diff --check` and the scoped diff without touching unrelated changes.
