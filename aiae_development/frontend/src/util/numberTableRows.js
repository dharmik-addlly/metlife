import { Children, cloneElement, createElement } from "react";

export function numberTableRows(children, rowOffset = 0) {
  let index = 0;
  return Children.toArray(children).map((row) => {
    if (row.type !== "tr") return cloneElement(row, { rowNumber: rowOffset + ++index });
    const cells = Children.toArray(row.props.children);
    // Empty states and expanded details span the table and are not data rows.
    if (cells.length === 1 && cells[0].props.colSpan) {
      return cloneElement(row, {}, cloneElement(cells[0], { colSpan: cells[0].props.colSpan + 1 }));
    }
    return cloneElement(row, {}, [
      createElement("td", { key: "row-number", className: "w-14 whitespace-nowrap px-4 py-3 text-[12px] font-normal text-ink-3 tabular-nums", "data-row-number": true }, rowOffset + ++index),
      ...cells,
    ]);
  });
}
