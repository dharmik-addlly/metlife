import { Children, cloneElement, useLayoutEffect, useRef, useState } from "react";
import Pagination, { usePagination } from "../../../util/Pagination";

/** Keep table pages within the review body, including when a drawer wraps rows. */
export default function BoundedTable({ children, resetKey, noun = "rows" }) {
  const root = useRef(null);
  const measured = useRef({ width: 0, row: 0 });
  const [space, setSpace] = useState({ rows: 5, height: 480 });
  const parts = Children.toArray(children.props.children);
  const body = parts.find((part) => part.type === "tbody");
  const rows = Children.toArray(body ? body.props.children : children.props.children);
  const key = resetKey ?? rows.map((row) => row.key).join("|");
  const pagination = usePagination(rows.length, key, space.rows);

  useLayoutEffect(() => {
    const node = root.current;
    if (!node) return;
    const viewport = node.closest("[data-lifecycle-scroll]");
    const table = node.querySelector("table");
    if (!table) return;
    const measure = () => {
      const bounds = node.getBoundingClientRect();
      if (bounds.width !== measured.current.width) measured.current = { width: bounds.width, row: 0 };
      const heights = [...table.querySelectorAll("tbody > tr:not([data-table-detail])")].map((row) => row.getBoundingClientRect().height);
      measured.current.row = Math.max(measured.current.row, ...heights, 44);
      const bottom = viewport?.getBoundingClientRect().bottom ?? window.innerHeight;
      const available = Math.max(100, bottom - Math.max(bounds.top, viewport?.getBoundingClientRect().top ?? 0) - 16);
      const heading = table.querySelector("thead")?.getBoundingClientRect().height ?? 0;
      const withoutPages = Math.max(1, Math.floor((available - heading) / measured.current.row));
      const needsPages = rows.length > Math.min(withoutPages, pagination.requestedSize);
      const controls = needsPages ? node.querySelector("[data-table-pagination]")?.getBoundingClientRect().height || (window.innerWidth < 640 ? 132 : 72) : 0;
      const height = Math.max(available, heading + measured.current.row + controls);
      const fitting = Math.max(1, Math.floor((height - heading - controls) / measured.current.row));
      setSpace((current) => current.rows === fitting && current.height === height ? current : { rows: fitting, height });
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(table);
    if (viewport) observer.observe(viewport);
    observer.observe(node);
    window.addEventListener("resize", measure);
    return () => { observer.disconnect(); window.removeEventListener("resize", measure); };
  }, [key, rows.length, pagination.requestedSize]);

  const visible = rows.slice(pagination.from, pagination.to);
  const content = body
    ? cloneElement(children, {}, parts.map((part) => part === body ? cloneElement(body, {}, visible) : part))
    : cloneElement(children, {}, visible);
  return <div ref={root} className="flex min-h-0 min-w-0 flex-col" style={{ maxHeight: space.height }}>
    <div className="relative min-h-0 min-w-0 overflow-auto [scrollbar-gutter:stable] [&_thead]:sticky [&_thead]:top-0 [&_thead]:z-[1] [&_thead]:bg-n-25">{content}</div>
    <div data-table-pagination className="shrink-0"><Pagination {...pagination} total={rows.length} noun={noun} onPage={pagination.setPage} onPageSize={pagination.setPageSize} /></div>
  </div>;
}
