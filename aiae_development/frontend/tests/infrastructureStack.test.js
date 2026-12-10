import assert from "node:assert/strict";
import test from "node:test";
import { infrastructureStack } from "../src/Components/System/Lifecycle/infrastructureStack.js";

test("saved inventory takes precedence over hosting suggestions", () => {
  const rows = [{ layer: "azure", name: "Azure SQL Database", component_ids: ["db"] }];
  assert.deepEqual(infrastructureStack({ technology_stack: rows }), rows);
});

test("older designs only suggest relational hosting for relational stores", () => {
  const nodes = [
    { node_id: "api", label: "Application API", technology: "FastAPI" },
    { node_id: "db", label: "Document database", technology: "MongoDB" },
  ];
  const rows = infrastructureStack({ views: [{ kind: "infrastructure", nodes }] });
  assert.deepEqual(rows.find((item) => item.name === "FastAPI").component_ids, ["api"]);
  assert.equal(rows.some((item) => /PostgreSQL|METIQ/.test(item.name)), false);
});
