import assert from "node:assert/strict";
import test from "node:test";
import { groupInputFiles } from "../../src/Components/System/Lifecycle/Requirements/inputGroups.js";

test("Inputs and the Files drawer group by saved categories, not filenames", () => {
  const documents = [
    { name: "Rules.csv", categoryKey: "business_rules" },
    { name: "Sample.csv", categoryKey: "data_sample" },
    { name: "Meeting notes.docx", categoryKey: "meeting_transcript" },
    { name: "BRD.docx", categoryKey: "business_requirements" },
    { name: "Old input.docx", categoryKey: null },
    { name: "Field map.xlsx", categoryKey: "data_mapping" },
  ];
  const groups = groupInputFiles(documents);
  assert.deepEqual(groups.rules, [documents[0]]);
  assert.deepEqual(groups.data, [documents[1]]);
  assert.deepEqual(groups.notes, [documents[2]]);
  assert.deepEqual(groups.brd, [documents[3]]);
  assert.deepEqual(groups.other, documents.slice(4));
});
