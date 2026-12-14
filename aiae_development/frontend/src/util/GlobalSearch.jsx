import { useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router-dom";
import { DocumentTextIcon, MagnifyingGlassIcon, XMarkIcon } from "@heroicons/react/24/outline";
import { matchProjectSearch } from "./projectSearch";

export default function GlobalSearch({ project, autoFocus = false, fullWidth = false, onDismiss }) {
  const [open, setOpen] = useState(autoFocus);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(-1);
  const [anchor, setAnchor] = useState(null);
  const id = useId();
  const rootRef = useRef(null);
  const panelRef = useRef(null);
  const inputRef = useRef(null);
  const available = Boolean(project?.systemId);
  const results = useMemo(() => matchProjectSearch(project?.entries ?? [], query), [project?.entries, query]);
  const shown = results.slice(0, 40);
  const close = useCallback(() => { setOpen(false); setActive(-1); onDismiss?.(); }, [onDismiss]);
  useEffect(() => { if (autoFocus) inputRef.current?.focus(); }, [autoFocus]);
  useLayoutEffect(() => {
    if (!open || !available) return undefined;
    const place = () => {
      const field = rootRef.current?.getBoundingClientRect();
      if (!field) return;
      const width = Math.min(Math.max(field.width, 360), window.innerWidth - 16);
      setAnchor({ left: Math.max(8, Math.min(field.left, window.innerWidth - width - 8)), width, top: field.bottom + 8 });
    };
    place();
    window.addEventListener("scroll", place, true);
    window.addEventListener("resize", place);
    return () => { window.removeEventListener("scroll", place, true); window.removeEventListener("resize", place); };
  }, [open, available]);
  useEffect(() => {
    if (!open) return undefined;
    const outside = (event) => {
      if (event.target.closest?.("[data-search-toggle]")) return;
      if (!rootRef.current?.contains(event.target) && !panelRef.current?.contains(event.target)) close();
    };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open, close]);
  const optionId = (index) => `${id}-result-${index}`;
  const select = (entry) => {
    if (entry.file) project.onOpenFile?.(entry.file);
    setQuery(""); close(); inputRef.current?.blur();
  };
  const keys = (event) => {
    if (event.key === "Escape") { event.preventDefault(); close(); inputRef.current?.focus(); return; }
    if (["ArrowDown", "ArrowUp"].includes(event.key)) {
      event.preventDefault(); setOpen(true);
      const next = shown.length ? active < 0 ? (event.key === "ArrowDown" ? 0 : shown.length - 1)
        : (active + (event.key === "ArrowDown" ? 1 : -1) + shown.length) % shown.length : -1;
      setActive(next);
      document.getElementById(optionId(next))?.scrollIntoView({ block: "nearest" });
    } else if (event.key === "Enter" && open && shown.length) {
      event.preventDefault(); document.getElementById(optionId(active < 0 ? 0 : active))?.click();
    }
  };
  return <>
    <div ref={rootRef} className={`relative w-full ${fullWidth ? "" : "max-w-[420px]"}`}>
      <div className="chrome-field w-full gap-2 py-0 pr-2 pl-3">
        <MagnifyingGlassIcon className="size-4 shrink-0 text-chrome-text-2" aria-hidden="true" />
        <input ref={inputRef} type="text" role="combobox" autoComplete="off" disabled={!available}
          aria-label="Search current project" aria-expanded={open && available} aria-controls={`${id}-results`}
          aria-autocomplete="list" aria-activedescendant={open && active >= 0 ? optionId(active) : undefined}
          value={query} onKeyDown={keys}
          onChange={(event) => { setQuery(event.target.value); setActive(-1); setOpen(true); }} onFocus={(event) => { if (!panelRef.current?.contains(event.relatedTarget)) setOpen(true); }}
          placeholder={available ? "Search documents and sections" : "Select a project to search"}
          className="min-w-0 flex-1 bg-transparent text-sm text-chrome-text outline-none placeholder:text-chrome-text-2 disabled:cursor-default max-lg:text-base" />
        {open && available && <button type="button" aria-label="Close search" title="Close search"
          onPointerDown={(event) => event.preventDefault()} onClick={() => { setQuery(""); close(); inputRef.current?.blur(); }}
          className="grid size-8 shrink-0 place-items-center rounded-ctl text-chrome-text-2 hover:bg-chrome-fill-hover">
          <XMarkIcon className="size-4" aria-hidden="true" />
        </button>}
      </div>
    </div>
    {open && available && createPortal(<div ref={panelRef} className="fixed z-[78] overflow-hidden rounded-card border border-line bg-surface shadow-xl"
      style={{ ...anchor, visibility: anchor ? "visible" : "hidden" }} onKeyDown={(event) => {
        if (event.key === "Escape") { event.preventDefault(); close(); inputRef.current?.focus(); }
      }}>
      <p className="type-caption truncate border-b border-line px-4 py-2.5">Search in {project.name}</p>
      <div id={`${id}-results`} role="listbox" aria-label="Project search results" className="max-h-[min(62dvh,460px)] overflow-y-auto overscroll-contain">
        {!query.trim() ? <p className="type-subtitle px-4 py-6">Find uploaded documents, unlocked sections, and project settings.</p>
          : !shown.length ? <p role="status" className="type-subtitle px-4 py-6">{project.loading && !project.error ? "Loading project documents and sections…" : "No matching documents or unlocked sections in this project."}</p>
            : shown.map((entry, index) => {
              const props = { id: optionId(index), role: "option", "aria-selected": active === index,
                onMouseEnter: () => setActive(index), onClick: () => select(entry),
                className: `flex w-full items-start gap-3 px-4 py-3 text-left outline-offset-[-2px] hover:bg-blue-25 ${active === index ? "bg-blue-25" : ""}` };
              const content = <><DocumentTextIcon className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden="true" /><span className="min-w-0">
                <span className="block break-words text-ui font-medium text-ink">{entry.title}</span>
                <span className="type-caption mt-0.5 block">{entry.group} · {entry.detail}</span>
              </span></>;
              return entry.href ? <Link key={entry.id} to={entry.href} {...props}>{content}</Link>
                : <button key={entry.id} type="button" {...props}>{content}</button>;
            })}
      </div>
      <div className="border-t border-line bg-n-25 px-4 py-2.5">
        {project.error ? <p role="status" className="type-caption">Some project content could not load. Refresh the page to try again.</p>
          : <p className="type-caption">{results.length > shown.length ? `Showing ${shown.length} of ${results.length} matches. Refine your search.` : "Only this project’s documents and available sections are searched."}</p>}
      </div>
    </div>, document.body)}
  </>;
}
