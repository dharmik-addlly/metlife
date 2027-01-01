import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import Editor from "@monaco-editor/react";
import ReadOnlyDiff from "./ReadOnlyDiff.jsx";
import { GitComparisonControls, GitComparisonSummary } from "./GitComparison.jsx";
import { useGitReview } from "./useGitReview.js";
import { diffLines } from "diff";
import {
  ChevronDoubleDownIcon,
  ChevronDoubleUpIcon,
  ChevronRightIcon,
  CodeBracketSquareIcon,
  FolderIcon,
  FolderOpenIcon,
  MagnifyingGlassIcon,
  MagnifyingGlassMinusIcon,
  MagnifyingGlassPlusIcon,
  XMarkIcon,
  ArrowLeftIcon,
} from "@heroicons/react/24/outline";
import Collapse from "../../../../../util/Collapse.jsx";
import { applyMonacoTheme, languageFor, watchAppTheme } from "./monaco.js";

const ICON = { strokeWidth: 1.75 };

/** Keep the review zoom while the app is open. */
const DEFAULT_SIZE = 13;
const MIN_SIZE = 9;
const MAX_SIZE = 28;
let lastSize = DEFAULT_SIZE;

const clampSize = (value) => Math.min(MAX_SIZE, Math.max(MIN_SIZE, value));

/** The editor's own mono stack, the same one the rest of the app uses. */
const MONO =
  '"Cascadia Mono", "Cascadia Code", "JetBrains Mono", Consolas, "SF Mono", ui-monospace, Menlo, monospace';

/* ------------------------------------------------------------------ files */

/** A small tinted badge for a file type, in the theme's own colours. */
const GLYPH = {
  py: "bg-blue-50 text-blue-700",
  ts: "bg-ai-50 text-ai-700",
  tsx: "bg-ai-50 text-ai-700",
  js: "bg-warning-50 text-warning-700",
  jsx: "bg-warning-50 text-warning-700",
  json: "bg-warning-50 text-warning-700",
  sql: "bg-success-50 text-success-700",
  md: "bg-n-100 text-ink-2",
};

const extensionOf = (name) => name.split(".").pop()?.toLowerCase() ?? "";

function FileGlyph({ name }) {
  const extension = extensionOf(name);

  return (
    <span
      aria-hidden="true"
      className={`grid h-4 min-w-[20px] shrink-0 place-items-center rounded-[4px] px-1 text-[8px] leading-none font-bold tracking-[0.02em] uppercase ${GLYPH[extension] ?? "bg-n-100 text-ink-2"
        }`}
    >
      {extension.slice(0, 3) || "txt"}
    </span>
  );
}

const STATUS = {
  A: { label: "Added", className: "text-success-700" },
  M: { label: "Modified", className: "text-warning-700" },
  D: { label: "Deleted", className: "text-danger-700" },
  R: { label: "Renamed", className: "text-ai-700" },
  C: { label: "Copied", className: "text-ai-700" },
};

function buildTree(files) {
  const root = { type: "dir", name: "", path: "", children: [] };

  files.forEach((file) => {
    let node = root;
    let path = "";

    file.dir.split("/").filter(Boolean).forEach((part) => {
      path += `${part}/`;
      let next = node.children.find(
        (child) => child.type === "dir" && child.name === part,
      );

      if (!next) {
        next = { type: "dir", name: part, path, children: [] };
        node.children.push(next);
      }

      node = next;
    });

    node.children.push({ type: "file", file });
  });

  // A folder that holds only another folder reads as one: web/sales.
  const tidy = (node) => {
    node.children.forEach((child) => child.type === "dir" && tidy(child));

    node.children = node.children.map((child) => {
      let merged = child;

      while (
        merged.type === "dir" &&
        merged.children.length === 1 &&
        merged.children[0].type === "dir"
      ) {
        const only = merged.children[0];
        merged = {
          ...only,
          name: `${merged.name}/${only.name}`,
        };
      }

      return merged;
    });

    node.children.sort((a, b) =>
      a.type !== b.type
        ? a.type === "dir"
          ? -1
          : 1
        : (a.type === "dir" ? a.name : a.file.name).localeCompare(
          b.type === "dir" ? b.name : b.file.name,
        ),
    );
  };

  tidy(root);

  return root;
}

const dirPaths = (node) =>
  node.children.flatMap((child) =>
    child.type === "dir" ? [child.path, ...dirPaths(child)] : [],
  );

/** The tree with only the files that match every word typed, and their folders. */
function pruneTree(node, tokens) {
  const children = node.children
    .map((child) => {
      if (child.type === "dir") return pruneTree(child, tokens);

      const haystack = `${child.file.dir}${child.file.name}`.toLowerCase();
      return tokens.every((token) => haystack.includes(token)) ? child : null;
    })
    .filter(Boolean);

  return children.length ? { ...node, children } : null;
}

const filesIn = (node) =>
  node.children.flatMap((child) =>
    child.type === "dir" ? filesIn(child) : [child.file],
  );

/** A name with what was searched for picked out. */
function Highlight({ text, query }) {
  const at = query ? text.toLowerCase().indexOf(query) : -1;
  if (at < 0) return text;

  return (
    <>
      {text.slice(0, at)}
      <mark className="rounded-xs bg-warning-200 px-px text-ink">
        {text.slice(at, at + query.length)}
      </mark>
      {text.slice(at + query.length)}
    </>
  );
}

const INDENT = 14;

function TreeRows({
  node,
  depth,
  expanded,
  onToggle,
  activeId,
  onOpen,
  query,
}) {
  return node.children.map((child) => {
    const guides = Array.from({ length: depth }, (_, level) => (
      <span
        key={level}
        aria-hidden="true"
        className="absolute inset-y-0 w-px bg-line"
        style={{ left: 17 + level * INDENT }}
      />
    ));

    if (child.type === "dir") {
      const open = expanded.has(child.path);

      return (
        <li key={child.path} role="none">
          <button
            type="button"
            role="treeitem"
            aria-expanded={open}
            onClick={() => onToggle(child.path)}
            className="relative flex h-7 w-full items-center gap-1.5 pr-2 text-left text-[13px] leading-5 font-medium text-ink-2 transition-colors duration-150 hover:bg-n-50 hover:text-ink"
            style={{ paddingLeft: 8 + depth * INDENT }}
          >
            {guides}
            <ChevronRightIcon
              className={`h-3 w-3 shrink-0 text-ink-3 transition-transform duration-200 ${open ? "rotate-90" : ""
                }`}
              aria-hidden="true"
              strokeWidth={2.25}
            />
            {open ? (
              <FolderOpenIcon
                className="h-4 w-4 shrink-0 text-primary"
                aria-hidden="true"
                {...ICON}
              />
            ) : (
              <FolderIcon
                className="h-4 w-4 shrink-0 text-ink-3"
                aria-hidden="true"
                {...ICON}
              />
            )}
            <span className="min-w-0 flex-1 truncate">{child.name}</span>
          </button>

          <Collapse open={open}>
            <ul role="group" className="m-0 list-none p-0">
              <TreeRows
                node={child}
                depth={depth + 1}
                expanded={expanded}
                onToggle={onToggle}
                activeId={activeId}
                onOpen={onOpen}
                query={query}
              />
            </ul>
          </Collapse>
        </li>
      );
    }

    const { file } = child;
    const active = file.id === activeId;
    const status = STATUS[file.status];
    const removed = file.status === "D";

    return (
      <li key={file.id} role="none">
        <button
          type="button"
          role="treeitem"
          aria-selected={active}
          onClick={() => onOpen(file.id)}
          className={`relative flex h-7 w-full items-center gap-2 pr-2 text-left text-[13px] leading-5 transition-colors duration-150 ${active
              ? "bg-blue-50 font-medium text-ink"
              : "text-ink-2 hover:bg-n-50 hover:text-ink"
            } ${removed ? "line-through opacity-70" : ""}`}
          style={{ paddingLeft: 8 + depth * INDENT + 16 }}
        >
          {guides}
          {active && (
            <span
              aria-hidden="true"
              className="absolute inset-y-0 left-0 w-0.5 bg-primary"
            />
          )}
          <FileGlyph name={file.name} />
          <span className="min-w-0 flex-1 truncate">
            <Highlight text={file.name} query={query} />
          </span>
          {status && (
            <span
              title={status.label}
              className={`w-3 shrink-0 text-center text-[11px] leading-4 font-semibold ${status.className}`}
            >
              {file.status}
            </span>
          )}
        </button>
      </li>
    );
  });
}

/* -------------------------------------------------------------------- diff */

/** The gutter marks for what changed: new lines green, rewritten lines amber. */
function gutterMarks(before, after, monaco) {
  const marks = [];
  let line = 1;
  let replaced = false;

  const parts = diffLines(before ?? "", after ?? "", { timeout: 1200 });
  if (!parts) return marks;
  parts.forEach((part) => {
    if (part.removed) {
      replaced = true;
      return;
    }

    const count = part.value.replace(/\n$/, "").split("\n").length;

    if (part.added) {
      marks.push({
        range: new monaco.Range(line, 1, line + count - 1, 1),
        options: {
          isWholeLine: true,
          linesDecorationsClassName: replaced
            ? "diff-gutter diff-gutter--changed"
            : "diff-gutter diff-gutter--added",
        },
      });
    }

    replaced = false;
    line += count;
  });

  return marks;
}

/* ------------------------------------------------------------------ editor */

/** Review the saved build source without creating an editable workspace. */
export default function CodeEditor({ systemId, files, onClose }) {
  const git = useGitReview(systemId, files.length === 0);
  // File paths can recur on different branches. Reset the editor model, search,
  // tabs and scroll positions together when a new immutable snapshot arrives.
  return <EditorWorkspace key={git.active?.key ?? "saved"} git={git}
    files={git.active?.files ?? files} onClose={onClose} />;
}

function ReviewHeader({ git, onClose, fileCount, view, setView, showExplorer, setShowExplorer }) {
  const comparison = git.active?.comparison;
  const branch = git.active?.branch;
  const revision = branch?.name ?? (comparison ? `${comparison.base} → ${comparison.head}` : git.onReset ? "Saved build" : "GitHub");
  return (
    <header className="flex flex-wrap items-center gap-2 border-b border-line bg-surface px-4 py-3 sm:px-5">
      <button
        type="button"
        onClick={onClose}
        className="btn btn--secondary btn--sm shrink-0"
      >
        <ArrowLeftIcon
          className="h-4 w-4 shrink-0"
          aria-hidden="true"
          {...ICON}
        />
        Back
      </button>
      <div className="min-w-0 flex-1">
        <p className="truncate text-[14px] leading-5 font-semibold text-ink">
          Code review
        </p>
        <p title={revision} className="truncate text-[12px] leading-4 text-ink-3">
          {revision} · {fileCount} {fileCount === 1 ? "file" : "files"} · Read only
        </p>
      </div>
      <button type="button" className="btn btn--secondary btn--sm lg:hidden" aria-expanded={showExplorer}
        onClick={() => setShowExplorer((open) => !open)}>Files</button>
      {git.connected && !git.shown && <button type="button" className="btn btn--secondary btn--sm"
        onClick={git.onShow}>Branches</button>}
      {!branch && fileCount > 0 && <div className="flex shrink-0 rounded-ctl border border-line bg-n-25 p-0.5" aria-label="Code review view">
        {["code", "diff"].map((mode) => (
          <button
            key={mode}
            type="button"
            aria-pressed={view === mode}
            onClick={() => setView(mode)}
            className={`rounded-xs px-3 py-1.5 text-[12px] font-medium ${view === mode ? "bg-surface text-primary shadow-xs" : "text-ink-2 hover:text-ink"}`}
          >
            {mode === "code" ? "Code" : "Diff"}
          </button>
        ))}
      </div>}
    </header>
  );
}

function RepositoryToolbar({ git, view, activeId, onOpen }) {
  if (!git.connected) return null;
  const comparison = git.active?.comparison;
  const branch = git.active?.branch;
  return (
    <>
      {view === "diff" && !comparison && !git.shown && <div className="flex items-center gap-3 border-b border-line px-5 py-2 text-xs text-ink-2">
        <span>This snapshot uses an empty baseline.</span>
        <button className="link font-medium" type="button" onClick={git.onShow}>Compare branches</button>
      </div>}
      {git.shown && <div className="shrink-0 max-h-[40vh] overflow-y-auto border-b border-line bg-surface">
        <GitComparisonControls branches={git.branches} base={git.base} head={git.head}
          onBaseChange={git.onBaseChange} onHeadChange={git.onHeadChange} onBrowse={git.onBrowse}
          onCompare={git.onCompare} onReset={git.onReset} onRefresh={git.onRefresh}
          busy={git.busy} error={git.error} comparison={comparison} />
        {git.active && <GitComparisonSummary comparison={comparison} branch={branch}
          history={git.history} activeId={activeId} onOpen={onOpen} />}
      </div>}
    </>
  );
}

function EditorWorkspace({ files, git, onClose }) {
  const comparison = git.active?.comparison;
  const branch = git.active?.branch;
  const [view, setView] = useState(comparison ? "diff" : "code");
  const [sideBySide, setSideBySide] = useState(() => window.innerWidth >= 1024);
  const [ignoreWhitespace, setIgnoreWhitespace] = useState(false);
  const [showExplorer, setShowExplorer] = useState(false);

  const tree = useMemo(() => buildTree(files), [files]);
  const first = files.find((entry) => !entry.unavailable)?.id ?? files[0]?.id;
  const [tabs, setTabs] = useState(() => (first ? [first] : []));
  const [activeId, setActiveId] = useState(first ?? null);
  const [expanded, setExpanded] = useState(() => new Set(dirPaths(tree)));
  const [editorTheme, setEditorTheme] = useState(() => applyMonacoTheme());
  const [cursor, setCursor] = useState({ line: 1, column: 1 });
  const [query, setQuery] = useState("");
  const [size, setSize] = useState(lastSize);
  const panelRef = useRef(null);

  useEffect(() => {
    panelRef.current?.querySelector("button")?.focus();
  }, []);

  const searchRef = useRef(null);
  const codeRef = useRef(null);
  const [bindings, setBindings] = useState(null);
  const editor = bindings?.editor;
  const viewStates = useRef(new Map());
  const file = files.find((entry) => entry.id === activeId);
  const before = file?.before ?? "";
  const content = file?.status === "D" ? before : file?.after ?? "";

  /* The editor's own colours follow the app's tokens, so a palette or
     light/dark change repaints the code with it. */
  useEffect(() => watchAppTheme(setEditorTheme), []);

  // What is searched for decides what the explorer shows; a search opens every
  // folder that holds a match, whatever was open before.
  const tokens = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const shown = tokens.length
    ? (pruneTree(tree, tokens) ?? { ...tree, children: [] })
    : tree;
  const matches = filesIn(shown);
  const visibleDirs = tokens.length ? new Set(dirPaths(shown)) : expanded;

  useEffect(() => {
    lastSize = size;
  }, [size]);

  /* Keyboard: Ctrl/Cmd+P goes to the file search; Ctrl/Cmd with + − 0 zooms the
     code, as it does in any editor. Both are taken here so the browser's own
     page zoom and print dialog stay out of the way. */
  useEffect(() => {
    const onKey = (event) => {
      if (!(event.ctrlKey || event.metaKey) || event.altKey) return;

      if (event.key.toLowerCase() === "p") {
        event.preventDefault();
        searchRef.current?.focus();
        searchRef.current?.select();
      } else if (event.key === "=" || event.key === "+") {
        event.preventDefault();
        setSize((current) => clampSize(current + 1));
      } else if (event.key === "-" || event.key === "_") {
        event.preventDefault();
        setSize((current) => clampSize(current - 1));
      } else if (event.key === "0") {
        event.preventDefault();
        setSize(DEFAULT_SIZE);
      }
    };

    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  // Ctrl/Cmd and the scroll wheel zoom the code. Native, because React's wheel
  // listener is passive and could not stop the page from scrolling.
  useEffect(() => {
    const node = codeRef.current;
    if (!node) return undefined;

    const onWheel = (event) => {
      if (!(event.ctrlKey || event.metaKey)) return;
      event.preventDefault();
      setSize((current) => clampSize(current + (event.deltaY < 0 ? 1 : -1)));
    };

    node.addEventListener("wheel", onWheel, { passive: false });
    return () => node.removeEventListener("wheel", onWheel);
  }, [file]);

  const open = (id) => {
    setTabs((current) => (current.includes(id) ? current : [...current, id]));
    setActiveId(id);
    setShowExplorer(false);
  };

  const closeTab = (id) => {
    const index = tabs.indexOf(id);
    const next = tabs.filter((tab) => tab !== id);

    setTabs(next);
    if (id === activeId) setActiveId(next[Math.min(index, next.length - 1)] ?? null);
  };

  const toggleDir = (path) =>
    setExpanded((current) => {
      const next = new Set(current);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      return next;
    });

  // A path can recur across projects. Keep one anonymous Monaco model for this
  // review and remember only the per-tab positions until the review closes.
  useLayoutEffect(() => {
    if (!editor || !activeId || view !== "code") return;
    const positions = viewStates.current;
    return () => {
      const state = editor.saveViewState();
      if (state) positions.set(activeId, state);
    };
  }, [editor, activeId, view]);

  useEffect(() => {
    if (editor && activeId && view === "code") {
      editor.restoreViewState(viewStates.current.get(activeId) ?? null);
    }
  }, [editor, activeId, view]);

  const mount = (editor, monaco) => {
    setBindings({ editor, monaco });
    editor.onDidDispose(() => setBindings(null));
    const updateCursor = () => {
      const position = editor.getPosition();
      if (position) setCursor({ line: position.lineNumber, column: position.column });
    };
    editor.onDidChangeCursorPosition(updateCursor);
    updateCursor();
  };

  useEffect(() => {
    if (!bindings || !activeId || view !== "code" || branch || file?.status === "D") return;
    const { editor, monaco } = bindings;
    const marks = editor.createDecorationsCollection(
      gutterMarks(before, content, monaco),
    );
    return () => marks.clear();
  }, [bindings, activeId, before, content, view, branch, file?.status]);

  const language = file ? languageFor(file.name) : "";
  const crumbs = file ? [...file.dir.split("/").filter(Boolean), file.name] : [];

  return createPortal(
    <div
      ref={panelRef}
      role="dialog"
      aria-modal="true"
      aria-label="Code review"
      className="fixed inset-x-0 top-14 bottom-0 z-[80] flex flex-col bg-page"
    >
      <ReviewHeader git={git} onClose={onClose} fileCount={files.length} view={view} setView={setView}
        showExplorer={showExplorer} setShowExplorer={setShowExplorer} />
      <RepositoryToolbar git={git} view={view} activeId={activeId} onOpen={open} />
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden lg:flex-row">
        {/* Explorer */}
        <aside
          aria-label="Explorer"
          className={`${showExplorer ? "flex" : "hidden"} min-h-0 flex-1 flex-col border-b border-line bg-n-25 lg:flex lg:w-[300px] lg:flex-none lg:border-r lg:border-b-0`}
        >
          <div className="flex shrink-0 items-center justify-between gap-2 px-3 pt-3 pb-2">
            <p className="eyebrow">Explorer</p>

            <span className="flex items-center gap-0.5">
              <button
                type="button"
                onClick={() => setExpanded(new Set(dirPaths(tree)))}
                className="icon-btn h-6 w-6"
                aria-label="Expand all folders"
                title="Expand all"
              >
                <ChevronDoubleDownIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
              </button>
              <button
                type="button"
                onClick={() => setExpanded(new Set())}
                className="icon-btn h-6 w-6"
                aria-label="Collapse all folders"
                title="Collapse all"
              >
                <ChevronDoubleUpIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
              </button>
            </span>
          </div>

          <div className="shrink-0 px-3 pb-2">
            <label className="relative block">
              <span className="sr-only">Search files</span>
              <MagnifyingGlassIcon
                className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-ink-3"
                aria-hidden="true"
                {...ICON}
              />
              <input
                ref={searchRef}
                type="text"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && matches[0]) {
                    event.preventDefault();
                    open(matches[0].id);
                  } else if (event.key === "Escape" && query) {
                    // Clear the search before letting Escape close the review.
                    event.stopPropagation();
                    setQuery("");
                  }
                }}
                placeholder="Search files"
                autoComplete="off"
                spellCheck={false}
                className="h-8 w-full rounded-ctl border border-line-input bg-surface pr-14 pl-8 text-[13px] leading-5 text-ink outline-none placeholder:text-ink-3 focus:border-blue-500 focus:ring-[3px] focus:ring-blue-100"
              />
              {query ? (
                <button
                  type="button"
                  onClick={() => {
                    setQuery("");
                    searchRef.current?.focus();
                  }}
                  aria-label="Clear search"
                  className="absolute top-1/2 right-1.5 grid h-5 w-5 -translate-y-1/2 place-items-center rounded-xs text-ink-3 hover:bg-n-100 hover:text-ink"
                >
                  <XMarkIcon className="h-3.5 w-3.5" aria-hidden="true" strokeWidth={2} />
                </button>
              ) : (
                <kbd className="kbd pointer-events-none absolute top-1/2 right-2 -translate-y-1/2 border-line-input bg-n-50 px-1.5 text-[10px] leading-4 text-ink-3">
                  Ctrl P
                </kbd>
              )}
            </label>
          </div>

          <ul
            role="tree"
            aria-label="Source files"
            className="m-0 min-h-0 flex-1 list-none overflow-y-auto overscroll-contain p-0 pb-2"
          >
            {matches.length === 0 ? (
              <li className="px-4 py-6 text-center text-[13px] leading-5 text-ink-3">
                {files.length === 0 ? "No files available" : `No files match “${query.trim()}”.`}
              </li>
            ) : (
              <TreeRows
                node={shown}
                depth={0}
                expanded={visibleDirs}
                onToggle={toggleDir}
                activeId={activeId}
                onOpen={open}
                query={tokens[0] ?? ""}
              />
            )}
          </ul>

          <p className="shrink-0 border-t border-line px-3 py-2 text-[11px] leading-4 text-ink-3">
            {tokens.length > 0 && `${matches.length} of `}
            {files.length} {files.length === 1 ? "file" : "files"}
            {Object.entries(STATUS).map(([status, { className, label }]) => {
              const count = matches.filter((entry) => entry.status === status).length;
              return count ? (
                <span key={status} className={`ml-2 font-semibold ${className}`} title={label}>
                  {count} {status}
                </span>
              ) : null;
            })}
          </p>
        </aside>

        {/* Editor */}
        <div className={`${showExplorer ? "hidden" : "flex"} min-h-0 min-w-0 flex-1 flex-col bg-surface lg:flex`}>
          <div
            role="tablist"
            aria-label="Open files"
            className="flex h-9 shrink-0 overflow-x-auto overflow-y-hidden border-b border-line bg-n-25"
          >
            {tabs.map((id) => {
              const entry = files.find((item) => item.id === id);
              if (!entry) return null;
              const current = id === activeId;

              return (
                <div
                  key={id}
                  className={`group relative flex shrink-0 items-center border-r border-line ${current
                      ? "bg-surface text-ink before:absolute before:inset-x-0 before:top-0 before:h-0.5 before:bg-primary"
                      : "text-ink-3 hover:bg-n-50 hover:text-ink-2"
                    }`}
                >
                  <button
                    type="button"
                    role="tab"
                    aria-selected={current}
                    onClick={() => setActiveId(id)}
                    className="flex h-9 items-center gap-2 pr-1 pl-3 text-[12px] leading-4"
                  >
                    <FileGlyph name={entry.name} />
                    {entry.name}
                  </button>

                  <button
                    type="button"
                    onClick={() => closeTab(id)}
                    aria-label={`Close ${entry.name}`}
                    className="mr-2 grid h-5 w-5 place-items-center rounded-xs text-ink-3 transition-colors duration-150 hover:bg-n-100 hover:text-ink"
                  >
                    <XMarkIcon
                      className={`h-3.5 w-3.5 transition-opacity duration-150 ${current ? "" : "opacity-0 group-hover:opacity-100"
                        }`}
                      aria-hidden="true"
                      strokeWidth={2}
                    />
                  </button>
                </div>
              );
            })}
          </div>

          {file ? (
            <>
              <div className="flex shrink-0 items-center justify-between gap-3 border-b border-line px-3 py-1.5">
                <nav
                  title={file.previousPath ? `${file.previousPath} → ${file.id}` : file.id}
                  aria-label="File path"
                  className="flex min-w-0 items-center gap-1 text-[12px] leading-4 text-ink-3"
                >
                  {file.previousPath && <span className="max-w-40 truncate">{file.previousPath} →</span>}
                  {crumbs.map((part, index) => (
                    <span key={`${part}-${index}`} className="flex min-w-0 items-center gap-1">
                      {index > 0 && (
                        <ChevronRightIcon
                          className="h-3 w-3 shrink-0"
                          aria-hidden="true"
                          strokeWidth={2}
                        />
                      )}
                      <span
                        className={`truncate ${index === crumbs.length - 1 ? "font-medium text-ink-2" : ""
                          }`}
                      >
                        {part}
                      </span>
                    </span>
                  ))}
                </nav>

                <div className="flex shrink-0 items-center gap-2">
                  {view === "code" && <button
                    type="button"
                    onClick={() => editor?.getAction("actions.find")?.run()}
                    className="icon-btn h-7 w-7"
                    aria-label="Find in this file"
                    title="Find in this file (Ctrl F)"
                  >
                    <MagnifyingGlassIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
                  </button>}

                  {view === "diff" && <button type="button" className="btn btn--secondary btn--sm"
                    onClick={() => setSideBySide((value) => !value)}
                    aria-label={sideBySide ? "Show unified diff" : "Show split diff"}>
                    {sideBySide ? "Unified" : "Split"}
                  </button>}
                  {view === "diff" && <button type="button" className="btn btn--secondary btn--sm max-sm:hidden"
                    aria-pressed={ignoreWhitespace} onClick={() => setIgnoreWhitespace((value) => !value)}>
                    Ignore whitespace
                  </button>}
                  <span
                    role="group"
                    aria-label="Zoom"
                    className="flex items-center rounded-ctl border border-line"
                  >
                    <button
                      type="button"
                      onClick={() => setSize((current) => clampSize(current - 1))}
                      disabled={size <= MIN_SIZE}
                      className="icon-btn h-7 w-7 rounded-r-none"
                      aria-label="Zoom out"
                      title="Zoom out (Ctrl −)"
                    >
                      <MagnifyingGlassMinusIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
                    </button>
                    <button
                      type="button"
                      onClick={() => setSize(DEFAULT_SIZE)}
                      className="h-7 min-w-[48px] border-x border-line px-1.5 text-[12px] leading-4 font-medium text-ink-2 tabular-nums hover:bg-n-50 hover:text-ink"
                      aria-label={`Zoom ${Math.round((size / DEFAULT_SIZE) * 100)} percent, reset`}
                      title="Reset zoom (Ctrl 0)"
                    >
                      {Math.round((size / DEFAULT_SIZE) * 100)}%
                    </button>
                    <button
                      type="button"
                      onClick={() => setSize((current) => clampSize(current + 1))}
                      disabled={size >= MAX_SIZE}
                      className="icon-btn h-7 w-7 rounded-l-none"
                      aria-label="Zoom in"
                      title="Zoom in (Ctrl +)"
                    >
                      <MagnifyingGlassPlusIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
                    </button>
                  </span>

                  {STATUS[file.status] && (
                    <span
                      className="tag shrink-0 max-md:hidden"
                      data-tone={{ A: "success", M: "warning", D: "danger", R: "warning", C: "success" }[file.status]}
                    >
                      {STATUS[file.status].label}
                    </span>
                  )}
                </div>
              </div>

              <div ref={codeRef} className="min-h-0 flex-1">
                {file.unavailable ? <p className="p-5 text-sm text-ink-2" role="status">{file.unavailable}</p>
                : view === "diff" ? <ReadOnlyDiff
                  key={file.id}
                  ignoreWhitespace={ignoreWhitespace}
                  before={before}
                  after={file.status === "D" ? "" : content}
                  size={size}
                  split={sideBySide}
                /> : <Editor
                  height="100%"
                  saveViewState={false}
                  language={language}
                  value={content}
                  onMount={mount}
                  theme={editorTheme}
                  loading={
                    <span role="status" aria-live="polite" className="flex items-center gap-2 text-[13px] text-ink-3">
                      <span
                        aria-hidden="true"
                        className="orb-sm text-primary"
                        style={{ "--orb-size": "16px" }}
                      />
                      Opening code editor…
                    </span>
                  }
                  options={{
                    readOnly: true,
                    fontSize: size,
                    lineHeight: Math.round(size * 1.6),
                    fontFamily: MONO,
                    fontLigatures: true,
                    minimap: {
                      enabled: true,
                      renderCharacters: false,
                      maxColumn: 80,
                      scale: 1,
                    },
                    scrollBeyondLastLine: false,
                    padding: { top: 12, bottom: 12 },
                    renderLineHighlight: "all",
                    smoothScrolling: true,
                    cursorBlinking: "smooth",
                    cursorSmoothCaretAnimation: "on",
                    bracketPairColorization: { enabled: true },
                    guides: { indentation: true, bracketPairs: true },
                    stickyScroll: { enabled: true },
                    renderWhitespace: "selection",
                    lineNumbersMinChars: 3,
                    glyphMargin: false,
                    folding: true,
                    overviewRulerBorder: false,
                    scrollbar: {
                      verticalScrollbarSize: 10,
                      horizontalScrollbarSize: 10,
                      useShadows: false,
                    },
                    automaticLayout: true,
                    tabSize: 4,
                  }}
                />}
              </div>

              <div className="flex h-7 shrink-0 items-center gap-4 border-t border-line bg-n-25 px-3 text-[11px] leading-4 text-ink-3">
                <span className="tabular-nums">
                  Ln {cursor.line}, Col {cursor.column}
                </span>
                <span className="max-sm:hidden">Spaces: 4</span>
                <span className="max-sm:hidden">UTF-8</span>
                <span className="max-sm:hidden">LF</span>

                <span className="ml-auto first-letter:uppercase">{language}</span>

                <span className="flex items-center gap-1.5 text-ai-700">
                  <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-ai-500" />
                  {view === "diff" ? comparison ? "Merge base / head" : "Empty baseline / saved file" : file.status === "D" ? "Before deletion" : "Read only"}
                </span>
              </div>
            </>
          ) : (
            <div className="grid min-h-0 flex-1 place-items-center px-6 text-center">
              <div>
                <CodeBracketSquareIcon
                  className="mx-auto h-8 w-8 text-n-300"
                  aria-hidden="true"
                  {...ICON}
                />
                <p className="mt-3 text-[14px] leading-5 font-semibold text-ink">
                  No file open
                </p>
                <p className="type-subtitle mt-1 text-ink-3">
                  {files.length ? "Pick a file from the explorer to review it." : comparison ? "No files changed between these branches." : "Select a branch to browse its files or compare two branches."}
                </p>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>,
    document.body,
  );
}
