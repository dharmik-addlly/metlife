function sampleValue(field, table, index, market) {
  const number = index + 1;
  if (field.pk || field.type === "id") return `${table.id}_${number}`;
  if (field.type === "email") return `sample${number}@example.test`;
  if (field.type === "phone") return `+000${String(number).padStart(9, "0")}`;
  if (field.type === "bool") return index % 2 === 0;
  if (["int", "number", "decimal"].includes(field.type)) return field.id === "age" ? 20 + index % 50 : number;
  if (field.type === "time") return `2026-01-${String(1 + index % 28).padStart(2, "0")}T10:00:00Z`;
  if (field.type === "date") return `2026-01-${String(1 + index % 28).padStart(2, "0")}`;
  if (field.type === "url") return `https://example.test/sample/${number}`;
  if (field.id === "language") return market === "JP" ? "Japanese" : "English";
  return `sample_${field.id}_${number}`;
}

/** Deterministic presentation data only; it is not a prepared or approved dataset. */
export function sampleTables(model, market) {
  const tables = model.entities.map((table) => {
    const reference = table.fields.some((field) => field.reference) || /^(account|user|role|permission|reference|lookup)s?$/.test(table.id);
    return { ...table, rows: Array.from({ length: reference ? 4 : 50 }, (_, index) => Object.fromEntries(table.fields.map((field) => [field.id, sampleValue(field, table, index, market)]))) };
  });
  const references = model.relations.map(({ from, to }) => [from, to]);
  for (const table of tables) {
    for (const field of table.fields) if (field.fk) references.push([`${table.id}.${field.id}`, field.fk]);
  }
  for (const [from, to] of references) {
    const [childId, childField] = from.split(".");
    const [parentId, parentField] = to.split(".");
    const child = tables.find((table) => table.id === childId);
    const parent = tables.find((table) => table.id === parentId);
    if (child && parent?.rows.length) child.rows.forEach((row, index) => { row[childField] = parent.rows[index % parent.rows.length][parentField]; });
  }
  return tables;
}
