import { Children, cloneElement, useLayoutEffect, useRef, useState } from "react";
import Pagination, { usePagination } from "../../../../util/Pagination.jsx";

/** Keep table pages within the review body, including when a drawer wraps rows. */
export default function BoundedTable({ children, resetKey, noun = "rows", showSinglePage = true, fitToViewport = true, fillViewport = false, footer }) {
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
      let top = bounds.top;
      let bottom = window.innerHeight - 16;
      if (viewport) {
        const viewportStyle = getComputedStyle(viewport);
        bottom = viewport.getBoundingClientRect().top + viewport.clientTop + viewport.clientHeight
          - (parseFloat(viewportStyle.paddingBottom) || 0);
        // Keep measurements stable when the outer region has already scrolled.
        top += viewport.scrollTop;
        for (let parent = node.parentElement; parent && parent !== viewport; parent = parent.parentElement) {
          const style = getComputedStyle(parent);
          bottom -= (parseFloat(style.paddingBottom) || 0) + (parseFloat(style.borderBottomWidth) || 0);
        }
      }
      const available = Math.max(180, Math.floor(bottom - top));
      setHeight((current) => current === available ? current : available);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(table);
    if (viewport) {
      observer.observe(viewport);
      // Panels above the table can change its position as their content expands.
      for (const panel of viewport.children) {
        if (panel.contains(node)) break;
        observer.observe(panel);
      }
    }
    observer.observe(node);
    if (node.parentElement) observer.observe(node.parentElement);
    window.addEventListener("resize", measure);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", measure);
    };
  }, [fitToViewport, key, rows.length]);

  const visible = rows.slice(pagination.from, pagination.to);
  const content = body
    ? cloneElement(children, { rowOffset: pagination.from }, parts.map((part) => part === body ? cloneElement(body, {}, visible) : part))
    : cloneElement(children, { rowOffset: pagination.from }, visible);
  return <div ref={root} className="flex min-h-0 min-w-0 flex-col" style={fitToViewport ? { [fillViewport ? "height" : "maxHeight"]: height } : undefined}>
    <div className={`relative min-h-0 min-w-0 ${fillViewport ? "flex-1" : ""} overflow-auto [scrollbar-gutter:stable] [&_thead]:sticky [&_thead]:top-0 [&_thead]:z-[1] [&_thead]:bg-n-25`}>{content}</div>
    <div data-table-pagination className="shrink-0"><Pagination {...pagination} total={rows.length} noun={noun}
      showSinglePage={showSinglePage} onPage={pagination.setPage} onPageSize={pagination.setPageSize} /></div>
    {footer && <div className="shrink-0">{footer}</div>}
  </div>;
}
