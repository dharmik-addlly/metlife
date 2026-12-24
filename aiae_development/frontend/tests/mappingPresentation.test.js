import assert from "node:assert/strict";
import test from "node:test";
import { filterMappingRows, mappingCitationGroups, mappingOpenItems, mappingRows } from "../src/Components/System/Lifecycle/mappingPresentation.js";

test("field mapping review prioritizes real gaps, keeps parallel destinations, and searches business and exact names", () => {
  const title = { source_field: "customer_email", target_entity_id: "ENT-001", target_field: "email_address", transformation: "identity" };
  const value = {
    target_entities: [{ entity_id: "ENT-001", name: "Customer profile", fields: [{ name: "email_address", business_meaning: "Address used for receipts" }] }],
    mappings: [
      { ...title, mapping_id: "MAP-001", source_id: "SRC-001", status: "confirmed" },
      { ...title, mapping_id: "MAP-002", source_id: "SRC-002", status: "suggested" },
      { ...title, mapping_id: "MAP-003", source_id: "SRC-001", status: "missing", target_field: "verified_email", transformation: "Ask which address to use." },
      { ...title, mapping_id: "MAP-004", source_id: "SRC-002", status: "conflict", transformation: "Resolve conflicting formats.", requirement_ids: ["REQ-001"] },
    ],
    unmapped_fields: [{ source_id: "SRC-001", source_field: "old_notes", reason: "Out of scope." }],
  };
  const rows = mappingRows(value, [
    { source_id: "SRC-001", name: "Customer file", fields: [{ name: "customer_email", business_meaning: "Address provided by the customer" }] },
    { source_id: "SRC-002", name: "Intake form" },
  ]);

  assert.deepEqual(rows.map((row) => row.mapping_id), ["MAP-003", "MAP-004", "MAP-001", "MAP-002"]);
  assert.deepEqual(filterMappingRows(rows, "", true).map((row) => row.mapping_id), ["MAP-003", "MAP-004"]);
  assert.deepEqual(filterMappingRows(rows, "customer_email  customer file", false).map((row) => row.mapping_id), ["MAP-003", "MAP-001"]);
  assert.deepEqual(filterMappingRows(rows, "customer profile req-001", true).map((row) => row.mapping_id), ["MAP-004"]);
  assert.equal(rows[2].rule, "Copy as is");
  assert.equal(rows[3].label, "Proposed");
  assert.equal(filterMappingRows(rows, "old_notes", false).length, 0);
  assert.equal(rows[0].sourceMeaning, "Address provided by the customer");
  assert.equal(rows[2].targetMeaning, "Address used for receipts");
  assert.equal(rows[1].sourceMeaning, undefined);
  assert.deepEqual(filterMappingRows(rows, "used receipts", false).map((row) => row.mapping_id), ["MAP-004", "MAP-001", "MAP-002"]);
});

test("mapping display separates technical names without changing the saved field names", () => {
  const [row] = mappingRows({
    target_entities: [{ entity_id: "ENT-001", name: "MailOutbox" }],
    mappings: [{
      mapping_id: "MAP-001", source_id: "SRC-001", source_field: "owner_id",
      target_entity_id: "ENT-001", target_field: "owner_id", transformation: "identity", status: "confirmed",
    }],
  }, []);
  assert.equal(row.sourceLabel, "Owner ID");
  assert.equal(row.sourceDisplayName, "Not specified");
  assert.equal(row.source_id, "SRC-001");
  assert.equal(row.targetDisplayName, "Mail Outbox");
  assert.equal(row.targetName, "MailOutbox");
  assert.equal(row.target_field, "owner_id");
});

test("shows each open issue once, whether or not it is tied to a field", () => {
  const mapping = { source_id: "SRC-001", source_field: "email", target_entity_id: "ENT-001", target_field: "email", transformation: "identity", status: "confirmed" };
  const value = {
    target_entities: [],
    mappings: [{ ...mapping, mapping_id: "MAP-001" }, { ...mapping, mapping_id: "MAP-002" }],
    feature_feasibility: [
      { requirement_id: "REQ-001", feature: "Send receipts", status: "partially_feasible", mapping_ids: ["MAP-001", "MAP-001"], limitations: ["Email not verified"], additional_data_needed: ["Email not verified", "Approved contact list"] },
      { requirement_id: "REQ-002", feature: "Export records", status: "needs_information", mapping_ids: ["MAP-404"], additional_data_needed: ["Export format"] },
      { requirement_id: "REQ-003", feature: "Show records", status: "fully_feasible", mapping_ids: ["MAP-002"], limitations: ["Already reviewed"] },
    ],
  };
  assert.deepEqual(mappingOpenItems(value), [
    { id: "REQ-001", label: "Send receipts", items: ["Email not verified", "Approved contact list"] },
    { id: "REQ-002", label: "Export records", items: ["Export format"] },
  ]);
});

test("the saved lead owner rule and missing owner condition read in plain language", () => {
  const row = {
    source_id: "SRC-001", source_field: "owner_id", target_entity_id: "ENT-001", target_field: "owner_id",
    transformation: "Set to authenticated member account ID for workspace data isolation",
    status: "confirmed",
  };
  const [one, two, other] = mappingRows({
    target_entities: [{ entity_id: "ENT-001", name: "LeadRecord" }],
    mappings: [
      { ...row, mapping_id: "MAP-001", null_handling: "Reject nulls; lead record must belong to a specific member owner" },
      { ...row, mapping_id: "MAP-002", null_handling: "Reject nulls only when submitting." },
      { ...row, mapping_id: "MAP-003", target_entity_id: "ENT-002" },
    ],
  }, []);
  assert.equal(one.rule, "The signed-in member owns the lead. Their leads stay separate from other members’ leads.");
  assert.equal(one.missingRule, "The lead can’t be saved without an owner.");
  assert.equal(two.missingRule, "Reject nulls only when submitting.");
  assert.equal(other.rule, "Use signed-in member account ID to keep each member’s data separate");
});

test("the saved lead gap appears once and leaves other open issues intact", () => {
  const notes = mappingOpenItems({ feature_feasibility: [{
    requirement_id: "REQ-006",
    feature: "Workspace Authorization and Lead Isolation",
    status: "needs_information",
    limitations: ["Specific schema fields and business operations for lead records in the workspace are unknown."],
    additional_data_needed: ["Specification of lead record fields, data structure, and supported business operations.", "Confirm who can export leads."],
  }] });
  assert.deepEqual(notes, [{
    id: "REQ-006", label: "Workspace access and lead privacy",
    items: ["Decide what information to keep about each lead and what users can do with leads.", "Confirm who can export leads."],
  }]);
});

test("groups matching citations without confusing same-name files or hiding unavailable evidence", () => {
  const first = { id: "0de40ebb-09cb-4185-93dd-ce111265b8e2", name: "requirements.txt" };
  const second = { id: "034fa024-0fce-4400-9882-a98c5f9de468", name: "requirements.txt" };
  const approved = { id: "22c55e0f-e924-486e-be08-4cb11152f3d2", name: "Approved requirements", href: "/systems/one/requirements/review" };
  const ref = (file) => `[${file.name} | ${file.id}]`;
  const rows = [
    { mapping_id: "1", source_references: [ref(second), ref(approved), `requirements.txt | ${second.id.toUpperCase()} · Section 2`] },
    { mapping_id: "2", source_references: [ref(approved), ref(second)] },
    { mapping_id: "3", source_references: [ref(first)] },
    { mapping_id: "4", source_references: [ref(first), "requirements.txt | 158b0859-516b-4528-b551-d09ba9ab0cc4"] },
    { mapping_id: "5", source_references: ["requirements.txt", "https://example.com/requirements.txt"] },
    { mapping_id: "6" },
  ];
  const { groups, byRow } = mappingCitationGroups(rows, [first, second, approved]);
  assert.deepEqual(groups, [
    { number: 1, citations: [second, approved], incomplete: false },
    { number: 2, citations: [first], incomplete: false },
    { number: 3, citations: [first], incomplete: true },
    { number: 4, citations: [], incomplete: true },
  ]);
  assert.deepEqual([...byRow], [["1", 1], ["2", 1], ["3", 2], ["4", 3], ["5", 4]]);
  assert.deepEqual(mappingCitationGroups([rows[4]], [first]).groups[0].citations, [first]);
});

test("saved settings, sign-in and audit rows use plain language without hiding defaults or access rules", () => {
  const cases = [
    ["setting_key", "Direct copy of setting key identifier string.", "Reject nulls; mandatory configuration key.",
      "Keep the setting name.", "Every setting needs a name."],
    ["setting_value", "Direct copy of setting value string.", "Preserve null or empty string if setting value is cleared.",
      "Keep the setting value.", "Keep the value unset or blank when cleared."],
    ["email", "Direct copy after string trimming and lowercasing for authentication index matching.",
      "Reject null or empty values; email is required for authentication.",
      "Remove spaces at the start and end of the email address and make it lowercase.", "An email address is required for sign-in."],
    ["is_active", "Direct copy of boolean active flag.", "Default to true upon provisioning if unspecified.",
      "Keep the account’s active or inactive status.", "New accounts are active by default."],
    ["password", "Store securely using application password hashing algorithm upon receipt.",
      "Reject null or empty password strings during user creation.",
      "Save a version of the password that can be checked but not read back.", "A password is required to create an account."],
    ["role", "Direct copy of role string (Administrator, Manager, Employee).",
      "Reject null values; mandatory for RBAC authorization enforcement.",
      "Keep the assigned role: Administrator, Manager, or Employee.", "A role is required to control access."],
    ["timestamp", "System timestamp captured when audit record is generated.",
      "Reject nulls; system-captured timestamp.", "Record when the log entry is created.", "The time is required."],
  ];
  for (const [field, transformation, null_handling, expectedRule, expectedMissing] of cases) {
    const [row] = mappingRows({ target_entities: [], mappings: [{
      mapping_id: "MAP-001", source_id: "SRC-001", target_entity_id: "ENT-001",
      source_field: field, target_field: field, transformation, null_handling, status: "confirmed",
    }] }, []);
    assert.equal(row.rule, expectedRule);
    assert.equal(row.missingRule, expectedMissing);
    assert.equal(row.transformation, transformation);
    assert.equal(row.null_handling, null_handling);
    assert.equal(row.label, "Supported by sources");
  }
});

test("shared limitations appear once and retain every affected requirement", () => {
  const note = (id, feature, limitations) => ({
    requirement_id: id, feature, limitations, status: "partially_feasible",
  });
  const value = { feature_feasibility: [
    note("REQ-001", "Send", ["Verify the workbook", "Check recipient"]),
    note("REQ-002", "Report", ["Verify the workbook ", "Check dates"]),
    note("REQ-003", "Archive", ["Verify another workbook"]),
  ] };
  const rows = mappingOpenItems(value);
  assert.deepEqual(rows.flatMap(row => row.items).sort(),
    ["Check dates", "Check recipient", "Verify another workbook", "Verify the workbook"]);
  assert.equal(rows.find(row => row.items.includes("Verify the workbook")).id, "REQ-001, REQ-002");
  assert.equal(rows.find(row => row.items.includes("Check dates")).label, "Report");
});
