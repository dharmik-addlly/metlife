import { Children, cloneElement } from "react";
import { numberTableRows } from "./numberTableRows";

/** rowOffset is the start of the current page in the filtered results. */
export default function NumberedTable({ children, rowOffset = 0, ...props }) {
  return <table {...props}>{Children.map(children, (section) => {
    if (section?.type === "thead") return cloneElement(section, {}, Children.map(section.props.children, (row) =>
      cloneElement(row, {}, [<th key="row-number" scope="col" className="eyebrow w-14 whitespace-nowrap px-4 py-3">No.</th>, ...Children.toArray(row.props.children)])));
    if (section?.type === "tbody") return cloneElement(section, {}, numberTableRows(section.props.children, rowOffset));
    if (section?.type === "tfoot") return cloneElement(section, {}, Children.map(section.props.children, (row) => {
      const [first, ...rest] = Children.toArray(row.props.children);
      return cloneElement(row, {}, [cloneElement(first, { colSpan: (first.props.colSpan ?? 1) + 1 }), ...rest]);
    }));
    return section;
  })}</table>;
}
