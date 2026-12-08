import assert from "node:assert/strict";
import test from "node:test";
import { filterMappingRows, groupMappingFields, mappingFieldKey, mappingLimitations, mappingRows } from "../src/Components/System/Lifecycle/mappingPresentation.js";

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
  const groups = groupMappingFields(rows);
  assert.deepEqual(groups.map((group) => group.map((row) => row.mapping_id)), [
    ["MAP-003", "MAP-001"], ["MAP-004", "MAP-002"],
  ]);
  assert.notEqual(mappingFieldKey(groups[0][0]), mappingFieldKey(groups[1][0]));
  assert.equal(groups[0][0].sourceMeaning, "Address provided by the customer");
  assert.equal(groups[0][1].targetMeaning, "Address used for receipts");
  assert.equal(groups[1][0].sourceMeaning, undefined);
  assert.deepEqual(filterMappingRows(rows, "used receipts", false).map((row) => row.mapping_id), ["MAP-004", "MAP-001", "MAP-002"]);
});

test("review limitations appear on explicitly linked mappings without losing unlinked issues", () => {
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
  const rows = mappingRows(value, []);
  assert.deepEqual(rows[0].limitations, [{ id: "REQ-001", label: "Send receipts", items: ["Email not verified", "Approved contact list"] }]);
  assert.deepEqual(rows[1].limitations, []);
  assert.deepEqual(mappingLimitations(value).unlinked, [{ id: "REQ-002", label: "Export records", items: ["Export format"] }]);
});
