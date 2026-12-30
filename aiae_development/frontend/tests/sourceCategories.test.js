import assert from "node:assert/strict";
import test from "node:test";
import { uploadCategoryOptions } from "../src/features/systems/sourceCategories.js";
import { MAX_BYTES, screenFile, statusOf, isUsable, canReadCitation } from "../src/util/intake.js";

test("a spreadsheet goes into its selected category without falling back to sample data", () => {
  const activeCategories = [
    { category_key: "business_rules", allowed_extensions: [".xlsx"] },
    { category_key: "data_sample", allowed_extensions: [".xlsx", ".csv"] },
  ];

  assert.deepEqual(uploadCategoryOptions(["business_rules"], activeCategories, "Rules.XLSX"), [activeCategories[0]]);
  assert.deepEqual(uploadCategoryOptions(["business_rules"], activeCategories, "Records.csv"), []);
  assert.deepEqual(uploadCategoryOptions(["business_rules"], [{ ...activeCategories[0], active: false }, activeCategories[1]], "Rules.xlsx"), []);
});

test("category-specific file types are supported without bypassing intake guardrails", () => {
  const [category] = uploadCategoryOptions(["data_sample"], [], "records.JSON");
  const extensions = [...category.allowed_extensions, ".exe"];
  assert.equal(screenFile({ name: "records.JSON", size: 1024 }, extensions).guardrail, "passed");
  assert.equal(screenFile({ name: "program.exe", size: 1024 }, extensions).guardrail, "rejected");
  assert.equal(screenFile({ name: "empty.json", size: 0 }, extensions).guardrail, "unreadable");
  assert.equal(screenFile({ name: "large.json", size: MAX_BYTES + 1 }, extensions).guardrail, "rejected");
});

test("replaced inputs cannot start new clarification or count as accepted", () => {
  const old = { permission: "permitted", guardrail: "passed", superseded: true };
  assert.equal(isUsable(old), false);
  assert.equal(statusOf(old), "replaced");
  assert.equal(canReadCitation(old), true);
  assert.equal(canReadCitation({ ...old, permission: "denied" }), false);
  assert.equal(isUsable({ ...old, superseded: false }), true);
  assert.equal(statusOf({ ...old, guardrail: "rejected" }), "rejected");
});
