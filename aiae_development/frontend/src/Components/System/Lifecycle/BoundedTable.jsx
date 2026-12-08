import { Children, cloneElement, useLayoutEffect, useRef, useState } from "react";
import Pagination, { usePagination } from "../../../util/Pagination";

/** Keep table pages within the review body, including when a drawer wraps rows. */
export default function BoundedTable({ children, resetKey, noun = "rows", showSinglePage = true, fitToViewport = true }) {
  const root = useRef(null);
  const [height, setHeight] = useState(480);
  const parts = Children.toArray(children.props.children);
  const body = parts.find((part) => part.type === "tbody");
  const rows = Children.toArray(body ? body.props.children : children.props.children);
  const key = resetKey ?? rows.map((row) => row.key).join("|");
  const pagination = usePagination(rows.length, key);

  useLayoutEffect(() => {
    root.current?.firstElementChild?.scrollTo({ top: 0, behavior: "instant" });
  }, [pagination.page, pagination.pageSize]);

  useLayoutEffect(() => {
    if (!fitToViewport) return;
    const node = root.current;
    if (!node) return;
    const viewport = node.closest("[data-lifecycle-scroll]");
    const table = node.querySelector("table");
    if (!table) return;
    const measure = () => {
      const bounds = node.getBoundingClientRect();
      const bottom = viewport?.getBoundingClientRect().bottom ?? window.innerHeight;
      const available = Math.max(180, bottom - Math.max(bounds.top, viewport?.getBoundingClientRect().top ?? 0) - 16);
      setHeight((current) => current === available ? current : available);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(table);
    if (viewport) observer.observe(viewport);
    observer.observe(node);
    window.addEventListener("resize", measure);
    return () => { observer.disconnect(); window.removeEventListener("resize", measure); };
  }, [fitToViewport, key, rows.length]);

  const visible = rows.slice(pagination.from, pagination.to);
  const content = body
    ? cloneElement(children, { rowOffset: pagination.from }, parts.map((part) => part === body ? cloneElement(body, {}, visible) : part))
    : cloneElement(children, { rowOffset: pagination.from }, visible);
  return <div ref={root} className="flex min-h-0 min-w-0 flex-col" style={fitToViewport ? { maxHeight: height } : undefined}>
    <div className="relative min-h-0 min-w-0 overflow-auto [scrollbar-gutter:stable] [&_thead]:sticky [&_thead]:top-0 [&_thead]:z-[1] [&_thead]:bg-n-25">{content}</div>
    <div data-table-pagination className="shrink-0"><Pagination {...pagination} total={rows.length} noun={noun}
      showSinglePage={showSinglePage} onPage={pagination.setPage} onPageSize={pagination.setPageSize} /></div>
  </div>;
}
