import { useState } from "react";
import { ChevronLeftIcon, ChevronRightIcon } from "@heroicons/react/24/outline";
import Dropdown from "./Dropdown";

const ICON = { strokeWidth: 1.75 };

export const PAGE_SIZES = [10, 20, 25];

export const DEFAULT_PAGE_SIZE = 10;

function pageWindow(current, pageCount) {
  if (pageCount <= 7) return Array.from({ length: pageCount }, (_, i) => i + 1);

  const wanted = new Set([1, pageCount, current, current - 1, current + 1]);
  const sorted = [...wanted]
    .filter((p) => p >= 1 && p <= pageCount)
    .sort((a, b) => a - b);

  return sorted.reduce((acc, p, i) => {
    if (i > 0 && p - sorted[i - 1] > 1) acc.push("gap");
    acc.push(p);
    return acc;
  }, []);
}

export function usePagination(count, resetKey) {
  const [page, setPage] = useState(0);
  const [pageSize, setSize] = useState(DEFAULT_PAGE_SIZE);
  const [seenKey, setSeenKey] = useState(resetKey);
  const pageCount = Math.max(1, Math.ceil(count / pageSize));
  const current = resetKey !== seenKey ? 0 : Math.max(0, Math.min(page, pageCount - 1));

  if (resetKey !== seenKey) {
    setSeenKey(resetKey);
    setPage(0);
  } else if (page !== current) {
    setPage(current);
  }

  return {
    page: current,
    pageCount,
    pageSize,
    setPageSize: (size) => {
      setSize(size);
      setPage(0);
    },
    from: current * pageSize,
    to: Math.min(count, (current + 1) * pageSize),
    setPage,
  };
}

export default function Pagination({
  page,
  pageCount,
  pageSize,
  from,
  to,
  total,
  onPage,
  onPageSize,
  noun = "rows",
  showSinglePage = true,
}) {
  if (total === 0 || (pageCount <= 1 && !showSinglePage)) return null;

  const go = (index) => onPage(Math.min(Math.max(index, 0), pageCount - 1));
  const last = pageCount - 1;

  const arrow = (Icon, label, index, disabled) => (
    <button
      type="button"
      onClick={() => go(index)}
      disabled={disabled}
      aria-label={label}
      className="btn btn--secondary btn--icon btn--sm"
    >
      <Icon className="h-4 w-4" aria-hidden="true" {...ICON} />
    </button>
  );

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-5 py-3">
      <p className="text-[13px] text-ink-3">
        Showing{" "}
        <span className="font-medium text-ink-2 tabular-nums">{from + 1}</span>–
        <span className="font-medium text-ink-2 tabular-nums">{to}</span> of{" "}
        <span className="font-medium text-ink-2 tabular-nums">{total}</span>{" "}
        {noun}
      </p>

      <div className="flex flex-wrap items-center gap-1">
        <Dropdown
          label={`${pageSize}`}
          ariaLabel="Rows per page"
          align="end"
          placement="top"
          width={100}
          selected={pageSize}
          className="btn--secondary mr-1"
          items={PAGE_SIZES.map((size) => ({
            id: size,
            label: `${size}`,
            onSelect: () => onPageSize(size),
          }))}
        />

        {arrow(ChevronLeftIcon, "Previous page", page - 1, page === 0)}

        {pageWindow(page + 1, pageCount).map((p, i) =>
          p === "gap" ? (
            <span key={`gap-${i}`} className="px-1 text-[13px] text-ink-3">
              …
            </span>
          ) : (
            <button
              key={p}
              type="button"
              onClick={() => go(p - 1)}
              aria-current={p === page + 1 ? "page" : undefined}
              className={`h-10 min-w-10 rounded-ctl px-2 pointer-fine:md:h-7 pointer-fine:md:min-w-7 text-[13px] tabular-nums transition-colors duration-150 ${
                p === page + 1
                  ? "bg-primary font-semibold text-on-solid"
                  : "font-medium text-ink-2 hover:bg-n-100 hover:text-ink"
              }`}
            >
              {p}
            </button>
          ),
        )}

        {arrow(ChevronRightIcon, "Next page", page + 1, page === last)}
      </div>
    </div>
  );
}
