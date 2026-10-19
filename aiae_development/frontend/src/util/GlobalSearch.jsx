import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router-dom";
import {
  DocumentTextIcon,
  MagnifyingGlassIcon,
  Squares2X2Icon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import {
  requirements,
  searchScopeNote,
  systems,
  workspace,
} from "../data/mockData";

const ICON = { strokeWidth: 1.75 };

const hit = (text, q) => text.toLowerCase().includes(q);


export default function GlobalSearch({
  autoFocus = false,
  fullWidth = false,
  onDismiss,
}) {
  const [open, setOpen] = useState(autoFocus);
  const [query, setQuery] = useState("");
  const [anchor, setAnchor] = useState(null);
  const close = useCallback(() => {
    setOpen(false);
    setAnchor(null);
    onDismiss?.();
  }, [onDismiss]);

  const rootRef = useRef(null);
  const inputRef = useRef(null);

  const q = query.trim().toLowerCase();

  const results = useMemo(() => {
    if (!q) return { systems: [], requirements: [] };

    return {
      systems: systems.filter((s) => hit(`${s.name} ${s.summary}`, q)),
      requirements: requirements.filter((r) => {
        const system = systems.find((s) => s.id === r.systemId);
        return hit(`${r.code} ${r.title} ${system?.name ?? ""}`, q);
      }),
    };
  }, [q]);

  useEffect(() => {
    if (autoFocus) inputRef.current?.focus();
  }, [autoFocus]);

  const empty =
    !q || (results.systems.length === 0 && results.requirements.length === 0);

  useLayoutEffect(() => {
    if (!open) return undefined;

    const place = () => {
      const field = rootRef.current?.getBoundingClientRect();
      if (!field) return;

      const gap = 8;
      const margin = 8;
      const width = Math.max(field.width, 320);
      const left = Math.min(
        Math.max(field.left, margin),
        Math.max(margin, window.innerWidth - width - margin),
      );

      setAnchor({
        left,
        width,
        top: Math.min(field.bottom + gap, window.innerHeight - 120),
      });
    };

    place();
    window.addEventListener("scroll", place, true);
    window.addEventListener("resize", place);

    return () => {
      window.removeEventListener("scroll", place, true);
      window.removeEventListener("resize", place);
    };
  }, [open]);

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "Escape" && open) {
        close();
        inputRef.current?.blur();
        return;
      }

      if (!rootRef.current?.getClientRects().length) return;

      const typing = ["INPUT", "TEXTAREA"].includes(
        document.activeElement?.tagName,
      );
      if (typing || e.metaKey || e.altKey) return;

      if ((e.ctrlKey && e.key.toLowerCase() === "k") || e.key === "/") {
        e.preventDefault();
        setOpen(true);
        inputRef.current?.focus();
      }
    };

    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, close]);

  // Clicking away closes it.
  useEffect(() => {
    if (!open) return undefined;

    const onPointerDown = (e) => {
      if (e.target.closest?.("[data-search-toggle]")) return;
      if (!rootRef.current?.contains(e.target)) close();
    };

    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open, close]);

  const systemName = (id) =>
    systems.find((s) => s.id === id)?.name ?? "Unassigned system";

  const panel = (
    <div
      id="app-search-results"
      role="dialog"
      aria-label="Search results"
      className="z-[78] overflow-hidden rounded-card border border-line bg-surface shadow-xl"
      style={{
        position: "fixed",
        top: anchor?.top ?? 0,
        left: anchor?.left ?? 0,
        width: anchor?.width ?? 420,
        visibility: anchor ? "visible" : "hidden",
      }}
    >
      <div className="max-h-[min(62dvh,460px)] overflow-y-auto overscroll-contain">
        {empty ? (
          <div className="px-5 py-8 text-center">
            <MagnifyingGlassIcon
              className="mx-auto h-6 w-6 text-n-300"
              aria-hidden="true"
              {...ICON}
            />
            <p className="mt-2.5 text-[14px] font-semibold text-ink">
              {q ? "No results" : "Start typing to search"}
            </p>
            <p className="mx-auto mt-1 max-w-[380px] text-[13px] leading-5 text-ink-2">
              Search covers systems, AIAE documents and requirements in{" "}
              {workspace.regionName} · {workspace.workspaceName}.
            </p>
          </div>
        ) : (
          <>
            {results.systems.length > 0 && (
              <Group title="Systems in this workspace">
                {results.systems.map((system) => (
                  <li key={system.id}>
                    <Link
                      to="/systems"
                      onClick={close}
                      className="flex items-start gap-3 px-5 py-3 transition-colors duration-150 hover:bg-blue-25"
                    >
                      <ResultIcon>
                        <Squares2X2Icon
                          className="h-4 w-4"
                          aria-hidden="true"
                          {...ICON}
                        />
                      </ResultIcon>
                      <span className="min-w-0">
                        <span className="block truncate text-[13px] leading-5 font-semibold text-ink">
                          {system.name}
                        </span>
                        <span className="block truncate text-xs leading-4 text-ink-3">
                          Context · {system.contextPercent ?? 0}% complete
                        </span>
                      </span>
                    </Link>
                  </li>
                ))}
              </Group>
            )}

            {results.requirements.length > 0 && (
              <Group title="Requirements">
                {results.requirements.map((req) => (
                  <li key={req.id}>
                    <Link
                      to="/systems"
                      onClick={close}
                      className="flex items-start gap-3 px-5 py-3 transition-colors duration-150 hover:bg-blue-25"
                    >
                      <ResultIcon>
                        <DocumentTextIcon
                          className="h-4 w-4"
                          aria-hidden="true"
                          {...ICON}
                        />
                      </ResultIcon>
                      <span className="min-w-0">
                        <span className="block truncate text-[13px] leading-5 font-medium text-ink">
                          <span className="font-semibold">{req.code}</span> ·{" "}
                          {req.title}
                        </span>
                        <span className="block truncate text-xs leading-4 text-ink-3">
                          {systemName(req.systemId)}
                        </span>
                      </span>
                    </Link>
                  </li>
                ))}
              </Group>
            )}
          </>
        )}
      </div>

      <p className="border-t border-line bg-n-25 px-5 py-2.5 text-xs leading-4 text-ink-3">
        {searchScopeNote}
      </p>
    </div>
  );

  return (
    <>
      <div
        ref={rootRef}
        className={`relative w-full ${fullWidth ? "" : "max-w-[420px]"}`}
      >
        <div className="chrome-field w-full gap-2 py-0 pr-2 pl-3">
          <MagnifyingGlassIcon
            className="h-4 w-4 shrink-0 text-chrome-text-2"
            aria-hidden="true"
            {...ICON}
          />

          <input
            id="app-search"
            ref={inputRef}
            type="text"
            role="combobox"
            aria-expanded={open}
            aria-controls="app-search-results"
            aria-label="Search systems and requirements"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setOpen(true);
            }}
            onFocus={() => setOpen(true)}
            placeholder={
              open
                ? `Search ${workspace.regionName} · ${workspace.workspaceName}`
                : "Search systems, documents, requirements"
            }
            className="min-w-0 flex-1 bg-transparent text-sm text-chrome-text outline-none placeholder:text-chrome-text-2 max-lg:text-base"
          />

          {open ? (
            <button
              type="button"
              onClick={() => {
                close();
                inputRef.current?.blur();
              }}
              aria-label="Close search"
              className="kbd h-5 shrink-0 cursor-pointer border-chrome-line bg-chrome-fill px-1.5 leading-5 text-chrome-text-2 transition-colors duration-150 hover:bg-chrome-fill-hover hover:text-chrome-text max-lg:-mr-1 max-lg:grid max-lg:h-9 max-lg:w-9 max-lg:place-items-center max-lg:border-0 max-lg:bg-transparent max-lg:px-0 max-lg:shadow-none"
            >

              <span className="max-lg:hidden">Esc</span>
              <XMarkIcon
                className="h-5 w-5 lg:hidden"
                aria-hidden="true"
                {...ICON}
              />
            </button>
          ) : (
            <kbd className="kbd hidden h-5 shrink-0 border-chrome-line bg-chrome-fill px-1.5 leading-5 text-chrome-text-2 2xl:inline-flex">
              Ctrl K
            </kbd>
          )}
        </div>
      </div>

      {open && createPortal(panel, document.body)}
    </>
  );
}

function Group({ title, children }) {
  return (
    <section className="border-b border-line last:border-0">
      <h3 className="eyebrow px-5 pt-3.5 pb-1.5">{title}</h3>
      <ul className="pb-1.5">{children}</ul>
    </section>
  );
}

function ResultIcon({ children }) {
  return (
    <span
      aria-hidden="true"
      className="grid h-7 w-7 shrink-0 place-items-center rounded-[7px] bg-blue-50 text-blue-600"
    >
      {children}
    </span>
  );
}
