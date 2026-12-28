window.previewTable = (body, records, cells, key) => {
  const fragment = document.createDocumentFragment();
  for (const record of records) {
    const row = document.createElement("tr");
    row.dataset.key = String(key(record));
    for (const value of cells(record)) {
      const cell = row.insertCell();
      if (value instanceof Node) cell.append(value);
      else cell.textContent = String(value ?? "");
    }
    fragment.append(row);
  }
  body.replaceChildren(fragment);
};
