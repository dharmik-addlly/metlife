import assert from "node:assert/strict";
import test from "node:test";
import { entityGraph, entityKind } from "../../src/Components/System/Lifecycle/Design/entityLayout.js";

function modelFixture() {
  return {
    entities: [
      { entity_id: "customers", name: "Customers", purpose: "Stored customer records.", fields: [{ name: "id", primary_key: true }] },
      { entity_id: "orders", name: "Orders", purpose: "Stored customer orders.", fields: [
        { name: "id", primary_key: true },
        ...Array.from({ length: 6 }, (_, i) => ({ name: `detail_${i + 1}` })),
        { name: "customer_id" },
      ] },
    ],
    relationships: [{ relationship_id: "customer-orders", from_entity_id: "customers", from_field: "id",
      to_entity_id: "orders", to_field: "customer_id", status: "supported" }],
  };
}

test("a stateless ER model renders an empty graph", () => {
  assert.deepEqual(entityGraph({ entities: [], relationships: [] }), { nodes: [], edges: [] });
});

test("ER layout keeps every record, connects known endpoints and preserves its input", () => {
  const model = modelFixture();
  const original = structuredClone(model);
  model.relationships.push({ relationship_id: "unknown-record", from_entity_id: "customers", to_entity_id: "missing" });
  const graph = entityGraph(model);
  assert.deepEqual(new Set(graph.nodes.map(({ id }) => id)), new Set(["customers", "orders"]));
  assert.deepEqual(graph.edges.map(({ id, source, target }) => [id, source, target]),
    [["customer-orders", "customers", "orders"]]);
  for (const node of graph.nodes) {
    assert.ok(Number.isFinite(node.position.x) && Number.isFinite(node.position.y));
    assert.ok(node.measured.width > 0 && node.measured.height > 0);
  }
  assert.deepEqual(model.entities, original.entities);
  assert.deepEqual(model.relationships[0], original.relationships[0]);
});

test("collapsed ER records retain primary and foreign keys and expand all fields", () => {
  const model = modelFixture();
  const collapsed = entityGraph(model).nodes.find(({ id }) => id === "orders");
  const expanded = entityGraph(model, new Set(["orders"])).nodes.find(({ id }) => id === "orders");
  assert.ok(collapsed.data.rows.some(({ name }) => name === "id"));
  assert.ok(collapsed.data.rows.some(({ name }) => name === "customer_id"));
  assert.ok(collapsed.data.rows.length < model.entities[1].fields.length);
  assert.equal(expanded.data.rows.length, model.entities[1].fields.length);
  assert.ok(expanded.measured.height > collapsed.measured.height);
});

test("ER layout keeps independent tables from overlapping", () => {
  const entities = Array.from({ length: 18 }, (_, i) => ({
    entity_id: `record-${i + 1}`, name: `Record ${i + 1}`, fields: [{ name: "id", primary_key: true }],
  }));
  const { nodes } = entityGraph({ entities, relationships: [] });
  assert.equal(nodes.length, entities.length);
  for (const [index, left] of nodes.entries()) {
    for (const right of nodes.slice(index + 1)) {
      const separated = left.position.x + left.measured.width <= right.position.x ||
        right.position.x + right.measured.width <= left.position.x ||
        left.position.y + left.measured.height <= right.position.y ||
        right.position.y + right.measured.height <= left.position.y;
      assert.ok(separated, `${left.id} overlaps ${right.id}`);
    }
  }
});

test("legacy stateless request and export contracts keep their entity classification", () => {
  assert.equal(entityKind({ entity_kind: "request", purpose: "Record" }), "request");
  assert.equal(entityKind({ purpose: "Transient customer request contract" }), "request");
  assert.equal(entityKind({ purpose: "Outbound customer export contract" }), "export");
  assert.equal(entityKind({ purpose: "Stored customer records" }), "record");
});
