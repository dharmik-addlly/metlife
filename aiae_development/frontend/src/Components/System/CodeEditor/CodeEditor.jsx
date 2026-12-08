import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import Editor from "@monaco-editor/react";
import ReadOnlyDiff from "./ReadOnlyDiff";
import { diffLines } from "diff";
import {
  ArrowUturnLeftIcon,
  ChevronDoubleDownIcon,
  ChevronDoubleUpIcon,
  ChevronRightIcon,
  CheckIcon,
  CodeBracketSquareIcon,
  DocumentPlusIcon,
  FolderIcon,
  FolderOpenIcon,
  FolderPlusIcon,
  MagnifyingGlassIcon,
  MagnifyingGlassMinusIcon,
  MagnifyingGlassPlusIcon,
  PencilSquareIcon,
  PlusIcon,
  TrashIcon,
  XMarkIcon,
  ArrowLeftIcon,
} from "@heroicons/react/24/outline";
import Collapse from "../../../util/Collapse";
import Dialog from "../../../util/Dialog";
import {
  applyMonacoTheme,
  languageFor,
  watchAppTheme,
} from "./monaco";
import {
  EDITOR_KEY,
  contentFor,
  createFile,
  createFolder,
  deleteFile,
  editorProgress,
  hasEdit,
  isDirty,
  moveFolder,
  removeFile,
  removeFolder,
  restoreFile,
  revertContent,
  saveContent,
  setContent,
  setPath,
} from "./editorStore";

const ICON = { strokeWidth: 1.75 };
const READ_ONLY_STORE = { files: {}, folders: [], paths: {}, deleted: {}, newFiles: [] };

/** Code size, in pixels. Zooming steps it; it is remembered while the app is open. */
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

/** Git-style marker: A for a new file, M for one that was already there. */
const STATUS = {
  A: { label: "Added", className: "text-success-700" },
  M: { label: "Modified", className: "text-warning-700" },
  D: { label: "Deleted", className: "text-danger-700" },
};

/** The changed files as folders and files, the way an explorer shows them. */
function buildTree(files, extraFolders = []) {
  const root = { type: "dir", name: "", path: "", children: [] };

  /* A folder is made the same way whichever holds it, so the tree walks the
     path a piece at a time. */
  const folderAt = (parts) => {
    let node = root;
    let path = "";

    parts.forEach((part) => {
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

    return node;
  };

  files.forEach((file) => {
    const node = folderAt(file.dir.split("/").filter(Boolean));

    node.children.push({ type: "file", file });
  });

  /* Folders the reviewer made with nothing in them yet still belong in the
     tree. */
  extraFolders.forEach((dir) => {
    folderAt(dir.split("/").filter(Boolean));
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
  onCreateIn,
  onNewFolderIn,
  onMove,
  onRename,
  onRenameFolder,
  onDelete,
  onDeleteFolder,
  dragging,
  onDragStart,
  onDragEnd,
  dropPath,
  onDropPath,
  activeId,
  onOpen,
  store,
  query,
  readOnly = false,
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
      const over = dropPath === child.path;

      return (
        <li key={child.path} role="none">
          <div
            className={`group relative flex items-center rounded-[3px] ${over ? "bg-blue-50 ring-1 ring-blue-200" : ""
              }`}
            draggable={!readOnly}
            onDragStart={(event) => {
              event.dataTransfer.setData(
                "text/plain",
                `folder:${child.path}`,
              );
              event.dataTransfer.effectAllowed = "move";
              onDragStart(`folder:${child.path}`);
            }}
            onDragEnd={onDragEnd}
            onDragOver={(event) => {
              if (!dragging) return;
              /* A folder cannot be dropped inside itself. */
              if (dragging === `folder:${child.path}`) return;
              event.preventDefault();
              event.dataTransfer.dropEffect = "move";
              onDropPath(child.path);
            }}
            onDragLeave={() => {
              if (dropPath === child.path) onDropPath(null);
            }}
            onDrop={(event) => {
              event.preventDefault();
              const id = event.dataTransfer.getData("text/plain");

              if (id && !readOnly) onMove(id, child.path);
              onDropPath(null);
            }}
          >
            <button
              type="button"
              role="treeitem"
              aria-expanded={open}
              onClick={() => onToggle(child.path)}
              className="relative flex h-7 w-full items-center gap-1.5 pr-[74px] text-left text-[13px] leading-5 font-medium text-ink-2 transition-colors duration-150 hover:bg-n-50 hover:text-ink"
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

            {/* A file or a folder can be added inside this one without
                opening it, and the folder itself can be renamed or removed. */}
            <span style={readOnly ? { display: "none" } : undefined} className="absolute right-1 flex items-center gap-0.5 opacity-0 transition-opacity duration-150 focus-within:opacity-100 group-hover:opacity-100">
              <button
                type="button"
                onClick={() => onCreateIn(child.path)}
                className="grid h-4 w-4 place-items-center rounded-xs text-ink-3 hover:bg-n-100 hover:text-ink"
                aria-label={`New file in ${child.name}`}
                title={`New file in ${child.name}`}
              >
                <DocumentPlusIcon
                  className="h-3.5 w-3.5"
                  aria-hidden="true"
                  {...ICON}
                />
              </button>
              <button
                type="button"
                onClick={() => onNewFolderIn(child.path)}
                className="grid h-4 w-4 place-items-center rounded-xs text-ink-3 hover:bg-n-100 hover:text-ink"
                aria-label={`New folder in ${child.name}`}
                title={`New folder in ${child.name}`}
              >
                <FolderPlusIcon
                  className="h-3.5 w-3.5"
                  aria-hidden="true"
                  {...ICON}
                />
              </button>
              <button
                type="button"
                onClick={() => onRenameFolder(child)}
                className="grid h-4 w-4 place-items-center rounded-xs text-ink-3 hover:bg-n-100 hover:text-ink"
                aria-label={`Rename ${child.name}`}
                title="Rename folder"
              >
                <PencilSquareIcon
                  className="h-3.5 w-3.5"
                  aria-hidden="true"
                  {...ICON}
                />
              </button>
              <button
                type="button"
                onClick={() => onDeleteFolder(child)}
                className="grid h-4 w-4 place-items-center rounded-xs text-ink-3 hover:bg-danger-50 hover:text-danger-700"
                aria-label={`Delete ${child.name}`}
                title="Delete folder"
              >
                <TrashIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
              </button>
            </span>
          </div>

          <Collapse open={open}>
            <ul role="group" className="m-0 list-none p-0">
              <TreeRows
                node={child}
                depth={depth + 1}
                expanded={expanded}
                onToggle={onToggle}
                onCreateIn={onCreateIn}
                onNewFolderIn={onNewFolderIn}
                onMove={onMove}
                onRename={onRename}
                onRenameFolder={onRenameFolder}
                onDelete={onDelete}
                onDeleteFolder={onDeleteFolder}
                dragging={dragging}
                onDragStart={onDragStart}
                onDragEnd={onDragEnd}
                dropPath={dropPath}
                onDropPath={onDropPath}
                activeId={activeId}
                onOpen={onOpen}
                store={store}
                query={query}
                readOnly={readOnly}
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
        <div
          className={`group relative flex items-center rounded-[3px] ${dragging === `file:${file.id}` ? "opacity-50" : ""
            }`}
          draggable={!readOnly}
          onDragStart={(event) => {
            event.dataTransfer.setData("text/plain", `file:${file.id}`);
            event.dataTransfer.effectAllowed = "move";
            onDragStart(`file:${file.id}`);
          }}
          onDragEnd={onDragEnd}
        >
          <button
            type="button"
            role="treeitem"
            aria-selected={active}
            onClick={() => onOpen(file.id)}
            className={`relative flex h-7 w-full items-center gap-2 pr-16 text-left text-[13px] leading-5 transition-colors duration-150 ${active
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
            {isDirty(file, store) ? (
              <span
                aria-label="Unsaved changes"
                title="Unsaved changes"
                className="h-1.5 w-1.5 shrink-0 rounded-full bg-warning-500"
              />
            ) : hasEdit(file, store) ? (
              <span
                aria-label="Edited"
                title="Edited"
                className="h-1.5 w-1.5 shrink-0 rounded-full bg-primary"
              />
            ) : null}
            {status && (
              <span
                title={status.label}
                className={`w-3 shrink-0 text-center text-[11px] leading-4 font-semibold ${status.className}`}
              >
                {file.status}
              </span>
            )}
          </button>

          {/* Rename and delete, shown when the row is looked at. */}
          <span style={readOnly ? { display: "none" } : undefined} className="absolute right-1.5 flex items-center gap-0.5 opacity-0 transition-opacity duration-150 focus-within:opacity-100 group-hover:opacity-100">
            <button
              type="button"
              onClick={() => onRename(file)}
              className="grid h-5 w-5 place-items-center rounded-xs text-ink-3 hover:bg-n-100 hover:text-ink"
              aria-label={`Rename ${file.name}`}
              title="Rename"
            >
              <PencilSquareIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
            </button>
            <button
              type="button"
              onClick={() => onDelete(file)}
              className="grid h-5 w-5 place-items-center rounded-xs text-ink-3 hover:bg-danger-50 hover:text-danger-700"
              aria-label={`Delete ${file.name}`}
              title="Delete"
            >
              <TrashIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
            </button>
          </span>
        </div>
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

  diffLines(before ?? "", after ?? "").forEach((part) => {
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

/**
 * The code editor.
 *
 * Laid out the way a code editor is: an explorer tree of the changed files on
 * the left, tabs for the files that are open, the path above the code, and a
 * status bar beneath it. Everything around Monaco is styled like the rest of the
 * app and follows the workspace palette and the light/dark switch; the code area
 * is Monaco, given the same neutrals so the two do not look like separate
 * products.
 */
export default function CodeEditor({ files, activeFileId, onClose, readOnly = false, enableDiff = false }) {
  const [view, setView] = useState("code");
  const [sideBySide, setSideBySide] = useState(() => window.innerWidth >= 768);
  useEffect(() => {
    if (!enableDiff) return undefined;
    const resize = () => setSideBySide(window.innerWidth >= 768);
    window.addEventListener("resize", resize);
    return () => window.removeEventListener("resize", resize);
  }, [enableDiff]);
  const editorState = editorProgress.use(EDITOR_KEY);
  const store = readOnly ? READ_ONLY_STORE : editorState;
  const tree = useMemo(
    () => buildTree(files, readOnly ? [] : store.folders ?? []),
    [files, store.folders, readOnly],
  );

  const first = activeFileId ?? files[0]?.id;
  const [tabs, setTabs] = useState(() => (first ? [first] : []));
  const [activeId, setActiveId] = useState(first ?? null);
  const [expanded, setExpanded] = useState(() => new Set(dirPaths(tree)));
  const [editorTheme, setEditorTheme] = useState(() => applyMonacoTheme());
  const [cursor, setCursor] = useState({ line: 1, column: 1 });
  const [query, setQuery] = useState("");
  const [size, setSize] = useState(lastSize);
  const [form, setForm] = useState(null);
  const [formError, setFormError] = useState("");
  const [dragging, setDragging] = useState(null);
  const [dropPath, setDropPath] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const panelRef = useRef(null);

  useEffect(() => {
    if (readOnly) panelRef.current?.querySelector("button")?.focus();
  }, [readOnly]);

  const searchRef = useRef(null);
  const codeRef = useRef(null);
  const editorRef = useRef(null);
  const monacoRef = useRef(null);
  const marksRef = useRef(null);
  const saveRef = useRef(() => { });

  const file = files.find((entry) => entry.id === activeId) ?? null;
  const content = file ? readOnly ? file.after : contentFor(file, store) : "";
  const dirty = !readOnly && file ? isDirty(file, store) : false;
  const edited = !readOnly && file ? hasEdit(file, store) : false;
  const unsaved = files.filter((entry) => isDirty(entry, store)).length;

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

  /* A file the reviewer adds to the build. The path is checked against the
     files already there, and the new file is opened straight away so they can
     start writing it. */
  const startCreate = (dir = "") => {
    setForm({ mode: "new", path: dir });
    setFormError("");
  };

  const startRename = (target) => {
    setForm({ mode: "rename", path: `${target.dir}${target.name}`, file: target });
    setFormError("");
  };

  const startNewFolder = (dir = "") => {
    setForm({ mode: "newFolder", path: dir });
    setFormError("");
  };

  const startRenameFolder = (target) => {
    setForm({ mode: "renameFolder", path: target.path, folder: target });
    setFormError("");
  };

  const cancelForm = () => {
    setForm(null);
    setFormError("");
  };

  const submitForm = (event) => {
    event.preventDefault();

    const path = form.path.trim().replace(/^\/+/, "");
    const isFolder = form.mode === "newFolder" || form.mode === "renameFolder";

    if (!path) {
      setFormError(isFolder ? "Give the folder a name." : "Give the file a name.");
      return;
    }

    const name = path.split("/").filter(Boolean).pop() ?? "";

    if (!isFolder && !name.includes(".")) {
      setFormError("Give the file an extension, such as .py or .ts.");
      return;
    }

    if (isFolder) {
      const dir = `${path.replace(/\/+$/, "")}/`;
      const folders = new Set([...dirPaths(tree), ...(store.folders ?? [])]);

      if (form.mode === "renameFolder") {
        if (form.folder.path !== dir && folders.has(dir)) {
          setFormError(`${dir} already exists.`);
          return;
        }

        renameFolder(form.folder.path, dir);
        cancelForm();
        return;
      }

      if (folders.has(dir)) {
        setFormError(`${dir} already exists.`);
        return;
      }

      createFolder(dir);
      setExpanded((current) => new Set([...current, dir]));
      cancelForm();
      return;
    }

    const taken = files.some(
      (entry) =>
        entry.id !== form.file?.id && `${entry.dir}${entry.name}` === path,
    );

    if (taken) {
      setFormError(`${path} already exists.`);
      return;
    }

    if (form.mode === "rename") {
      setPath(form.file.id, path);
    } else {
      const created = createFile(path);

      setExpanded((current) => new Set([...current, created.dir]));
      open(created.id);
    }

    cancelForm();
  };

  /* Everything in a folder, including what is in the folders below it. */
  const filesUnder = (dir) =>
    files.filter((entry) => entry.dir.startsWith(dir));

  /* A file or a folder dragged onto another folder moves into it. */
  const move = (payload, dir) => {
    if (payload.startsWith("folder:")) {
      const from = payload.slice("folder:".length);

      /* A folder cannot be dropped inside itself. */
      if (dir === from || dir.startsWith(from)) return;

      const name = from.replace(/\/$/, "").split("/").pop() ?? "";

      renameFolder(from, `${dir}${name}/`);
      return;
    }

    const fileId = payload.replace("file:", "");
    const target = files.find((entry) => entry.id === fileId);
    if (!target) return;

    setPath(fileId, `${dir}${target.name}`);
    setExpanded((current) => new Set([...current, dir]));
  };

  /* Renaming a folder takes everything in it with it. */
  const renameFolder = (from, to) => {
    const source = from.replace(/\/$/, "");
    const target = to.replace(/\/$/, "");

    filesUnder(source).forEach((entry) => {
      const rest = `${entry.dir}${entry.name}`.slice(source.length);

      setPath(entry.id, `${target}${rest}`);
    });

    moveFolder(source, target);
    setExpanded((current) => new Set([...current, `${target}/`]));
  };

  /* Taking a folder out takes the files in it with it. */
  const deleteFolder = (dir) => {
    filesUnder(dir).forEach((entry) => deleteFile(entry.id));
    removeFolder(dir);
  };

  const save = () => {
    if (file && !readOnly) saveContent(file.id, content);
  };

  // The keyboard shortcut is registered once, so it reads the latest save here.
  useEffect(() => {
    saveRef.current = save;
  });

  const revert = () => {
    if (!file) return;

    /* A file the reviewer created has nothing to go back to, so it is taken
       out of the editor instead. */
    if (file.id.startsWith("new:")) {
      removeFile(file.id);
      closeTab(file.id);
      return;
    }

    /* A file taken out of the build is put back. */
    if (file.status === "D") {
      restoreFile(file.id);
      return;
    }

    revertContent(file.id);
  };

  /* Mark what changed in the gutter, and keep the marks in step with edits. */
  useEffect(() => {
    const editor = editorRef.current;
    const monaco = monacoRef.current;
    if (!editor || !monaco || !file || view === "diff") return;

    marksRef.current?.clear();
    marksRef.current = editor.createDecorationsCollection(
      gutterMarks(file.before, content, monaco),
    );
  }, [file, content, view]);

  const mount = (editor, monaco) => {
    editorRef.current = editor;
    monacoRef.current = monaco;

    editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS, () =>
      saveRef.current(),
    );
    editor.onDidChangeCursorPosition((event) =>
      setCursor({
        line: event.position.lineNumber,
        column: event.position.column,
      }),
    );

    if (file) {
      marksRef.current = editor.createDecorationsCollection(
        gutterMarks(file.before, content, monaco),
      );
    }
  };

  const language = file ? languageFor(file.name) : "";
  const crumbs = file ? [...file.dir.split("/").filter(Boolean), file.name] : [];

  return createPortal(
    <div
      ref={panelRef}
      role="dialog"
      aria-modal="true"
      aria-label={readOnly ? "Code review" : "Edit code"}
      className="fixed inset-x-0 top-14 bottom-0 z-[80] flex flex-col bg-page"
    >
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
            {readOnly ? "Code review" : "Edit code"}
          </p>
          <p className="truncate text-[12px] leading-4 text-ink-3">
            {readOnly ? `${files.length} files · Sample code · Read only` : `${files.length} changed files · changes you save here are shown in the diff`}
          </p>
        </div>
        {enableDiff && <div className="flex shrink-0 rounded-ctl border border-line bg-n-25 p-0.5" aria-label="Code review view">
          {[{ id: "code", label: "Code" }, { id: "diff", label: "Diff" }].map((option) => <button key={option.id} type="button" aria-pressed={view === option.id} onClick={() => { editorRef.current = null; marksRef.current = null; setView(option.id); }} className={`rounded-xs px-3 py-1.5 text-[12px] font-medium ${view === option.id ? "bg-surface text-primary shadow-xs" : "text-ink-2 hover:text-ink"}`}>{option.label}</button>)}
        </div>}
      </header>
     
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden lg:flex-row">
        {/* Explorer */}
        <aside
          aria-label="Explorer"
          className="flex max-h-[200px] shrink-0 flex-col border-b border-line bg-n-25 lg:max-h-none lg:w-[300px] lg:border-r lg:border-b-0"
        >
          <div className="flex shrink-0 items-center justify-between gap-2 px-3 pt-3 pb-2">
            <p className="eyebrow">Explorer</p>

            <span className="flex items-center gap-0.5">
              <button
                type="button"
                onClick={() => startCreate("")}
                className="icon-btn h-6 w-6"
                style={readOnly ? { display: "none" } : undefined}
                aria-label="New file"
                title="New file"
              >
                <PlusIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
              </button>
              <button
                type="button"
                onClick={() => startNewFolder("")}
                className="icon-btn h-6 w-6"
                style={readOnly ? { display: "none" } : undefined}
                aria-label="New folder"
                title="New folder"
              >
                <FolderPlusIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
              </button>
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
                    // Clears the search; with nothing typed, Escape closes as usual.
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

          {/* New file, or a rename */}
          {form && (
            <form onSubmit={submitForm} className="shrink-0 px-3 pb-2">
              <label className="block">
                <span className="eyebrow">
                  {form.mode === "rename"
                    ? "Rename file"
                    : form.mode === "renameFolder"
                      ? "Rename folder"
                      : form.mode === "newFolder"
                        ? "New folder"
                        : "New file"}
                </span>
                <input
                  autoFocus
                  type="text"
                  value={form.path}
                  onChange={(event) => {
                    setForm({ ...form, path: event.target.value });
                    setFormError("");
                  }}
                  onKeyDown={(event) => {
                    if (event.key === "Escape") {
                      event.stopPropagation();
                      cancelForm();
                    }
                  }}
                  placeholder={
                    form.mode === "newFolder"
                      ? form.path
                        ? `${form.path}folder`
                        : "src/module"
                      : form.mode === "renameFolder"
                        ? "src/module"
                        : form.path
                          ? `${form.path}file.py`
                          : "src/module/file.py"
                  }
                  autoComplete="off"
                  spellCheck={false}
                  className="mt-1 h-8 w-full rounded-ctl border border-line-input bg-surface px-2 text-[13px] leading-5 text-ink outline-none placeholder:text-ink-3 focus:border-blue-500 focus:ring-[3px] focus:ring-blue-100"
                />
              </label>

              {formError && (
                <p className="mt-1 text-[11px] leading-4 text-warning-700">
                  {formError}
                </p>
              )}

              <div className="mt-2 flex items-center gap-1.5">
                <button type="submit" className="btn btn--sm btn--primary">
                  {form.mode === "newFolder" ? (
                    <FolderPlusIcon
                      className="h-3.5 w-3.5 shrink-0"
                      aria-hidden="true"
                      {...ICON}
                    />
                  ) : form.mode === "rename" ||
                    form.mode === "renameFolder" ? (
                    <CheckIcon
                      className="h-3.5 w-3.5 shrink-0"
                      aria-hidden="true"
                      {...ICON}
                    />
                  ) : (
                    <DocumentPlusIcon
                      className="h-3.5 w-3.5 shrink-0"
                      aria-hidden="true"
                      {...ICON}
                    />
                  )}
                  {form.mode === "rename" || form.mode === "renameFolder"
                    ? "Rename"
                    : form.mode === "newFolder"
                      ? "Create folder"
                      : "Create file"}
                </button>
                <button
                  type="button"
                  onClick={cancelForm}
                  className="btn btn--sm btn--secondary"
                >
                  Cancel
                </button>
              </div>

              <p className="mt-1.5 text-[11px] leading-4 text-ink-3">
                {form.mode === "rename"
                  ? "Give the whole path, and the file moves with it."
                  : form.mode === "renameFolder"
                    ? "Give the whole path, and everything in the folder moves with it."
                    : form.mode === "newFolder"
                      ? "The folder is created from the repository root, empty until a file goes in it."
                      : "The path is created from the repository root and shows in the diff as a new file."}
              </p>
            </form>
          )}

          <ul
            role="tree"
            aria-label="Changed files"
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
                onCreateIn={startCreate}
                onNewFolderIn={startNewFolder}
                onMove={move}
                onRename={startRename}
                onRenameFolder={startRenameFolder}
                onDelete={(target) => setDeleting({ kind: "file", file: target })}
                onDeleteFolder={(target) =>
                  setDeleting({
                    kind: "folder",
                    folder: target,
                    count: filesUnder(target.path).length,
                  })
                }
                dragging={dragging}
                onDragStart={setDragging}
                onDragEnd={() => {
                  setDragging(null);
                  setDropPath(null);
                }}
                dropPath={dropPath}
                onDropPath={setDropPath}
                activeId={activeId}
                onOpen={open}
                store={store}
                query={tokens[0] ?? ""}
                readOnly={readOnly}
              />
            )}
          </ul>

          <p className="shrink-0 border-t border-line px-3 py-2 text-[11px] leading-4 text-ink-3">
            {tokens.length > 0
              ? `${matches.length} of ${files.length} files · `
              : `${files.length} changed files · `}
            <span className="font-semibold text-success-700">
              {matches.filter((entry) => entry.status === "A").length} A
            </span>{" "}
            <span className="font-semibold text-warning-700">
              {matches.filter((entry) => entry.status === "M").length} M
            </span>
          </p>
        </aside>

        {/* Editor */}
        <div className="flex min-h-[320px] min-w-0 flex-1 flex-col bg-surface">
          <div
            role="tablist"
            aria-label="Open files"
            className="flex h-9 shrink-0 overflow-x-auto overflow-y-hidden border-b border-line bg-n-25"
          >
            {tabs.map((id) => {
              const entry = files.find((item) => item.id === id);
              if (!entry) return null;
              const current = id === activeId;
              const unsavedTab = isDirty(entry, store);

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
                    {unsavedTab ? (
                      <>
                        <span
                          aria-hidden="true"
                          className="h-2 w-2 rounded-full bg-warning-500 group-hover:hidden"
                        />
                        <XMarkIcon
                          className="hidden h-3.5 w-3.5 group-hover:block"
                          aria-hidden="true"
                          strokeWidth={2}
                        />
                      </>
                    ) : (
                      <XMarkIcon
                        className={`h-3.5 w-3.5 transition-opacity duration-150 ${current ? "" : "opacity-0 group-hover:opacity-100"
                          }`}
                        aria-hidden="true"
                        strokeWidth={2}
                      />
                    )}
                  </button>
                </div>
              );
            })}
          </div>

          {file ? (
            <>
              <div className="flex shrink-0 items-center justify-between gap-3 border-b border-line px-3 py-1.5">
                <nav
                  aria-label="File path"
                  className="flex min-w-0 items-center gap-1 text-[12px] leading-4 text-ink-3"
                >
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
                  {!(enableDiff && view === "diff") && <button
                    type="button"
                    onClick={() => editorRef.current?.getAction("actions.find")?.run()}
                    className="icon-btn h-7 w-7"
                    aria-label="Find in this file"
                    title="Find in this file (Ctrl F)"
                  >
                    <MagnifyingGlassIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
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
                      data-tone={file.status === "A" ? "success" : "warning"}
                    >
                      {file.status === "A" ? "New file" : "Modified"}
                    </span>
                  )}
                </div>
              </div>

              <div ref={codeRef} className="min-h-0 flex-1">
                {enableDiff && view === "diff" ? <ReadOnlyDiff
                  before={file.before ?? ""}
                  after={file.status === "D" ? "" : content ?? ""}
                  size={size}
                  split={sideBySide}
                /> : <Editor
                  height="100%"
                  path={`${readOnly ? "build-source/" : ""}${file.dir}${file.name}`}
                  language={language}
                  value={content}
                  onChange={readOnly ? undefined : (value) => setContent(file.id, value ?? "")}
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
                    readOnly,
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

                {dirty ? (
                  <span className="flex items-center gap-1.5 font-medium text-warning-700">
                    <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-warning-500" />
                    Unsaved changes
                  </span>
                ) : edited ? (
                  <span className="flex items-center gap-1.5 font-medium text-success-700">
                    <CheckIcon className="h-3 w-3" aria-hidden="true" strokeWidth={2.5} />
                    Saved
                  </span>
                ) : (
                  <span className="flex items-center gap-1.5 text-ai-700">
                    <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-ai-500" />
                    {readOnly ? view === "diff" ? "Before / after" : "Read only" : "Written by AIAE"}
                  </span>
                )}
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
                <p className="mt-1 text-[13px] leading-5 text-ink-3">
                  {files.length ? `Pick a file from the explorer to ${readOnly ? "review" : "read or edit"} it.` : "No code is available for this task yet."}
                </p>
              </div>
            </div>
          )}
        </div>
      </div>

      {deleting && (
        <Dialog
          title={
            deleting.kind === "folder"
              ? `Delete ${deleting.folder.name}?`
              : `Delete ${deleting.file.name}?`
          }
          description={
            deleting.kind === "folder"
              ? `The folder and the ${deleting.count} file${deleting.count === 1 ? "" : "s"
              } in it are taken out of this review.`
              : deleting.file.id.startsWith("new:")
                ? "The file you created is taken out of the editor."
                : "The file is marked as deleted and the diff shows it as removed."
          }
          onClose={() => setDeleting(null)}
          footer={
            <>
              <button
                type="button"
                onClick={() => setDeleting(null)}
                className="btn btn--ghost"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => {
                  if (deleting.kind === "folder") {
                    deleteFolder(deleting.folder.path);
                  } else {
                    deleteFile(deleting.file.id);
                    closeTab(deleting.file.id);
                  }

                  setDeleting(null);
                }}
                className="btn btn--primary"
              >
                <TrashIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
                {deleting.kind === "folder" ? "Delete folder" : "Delete file"}
              </button>
            </>
          }
        >
          <p className="text-[13px] leading-5 text-ink-2">
            {deleting.kind === "folder"
              ? `${deleting.folder.path} is taken out of this review.`
              : `${deleting.file.dir
                ? `${deleting.file.dir}${deleting.file.name}`
                : deleting.file.name
              } is taken out of this review. You can put it back from the file it was removed from.`}
          </p>
        </Dialog>
      )}
       {!readOnly && <footer className="flex flex-wrap items-center gap-2 border-t border-line bg-surface px-4 py-2.5 sm:px-5">
        <>
          <p className="mr-auto flex min-w-0 flex-wrap items-center gap-x-4 gap-y-1 text-[12px] leading-5 text-ink-3 max-md:hidden">
            {[
              ["Ctrl S", "Save"],
              ["Ctrl P", "Find a file"],
              ["Ctrl F", "Find in file"],
              ["Ctrl + / −", "Zoom"],
            ].map(([keys, label]) => (
              <span key={label} className="flex items-center gap-1.5">
                <kbd className="kbd border-line-input bg-n-50 px-1.5 leading-5 text-ink-2">
                  {keys}
                </kbd>
                {label}
              </span>
            ))}
            {unsaved > 0 && (
              <span className="font-medium text-warning-700">
                {unsaved} {unsaved === 1 ? "file has" : "files have"} unsaved
                changes
              </span>
            )}
          </p>

          <button
            type="button"
            onClick={revert}
            disabled={!file || (!edited && !dirty)}
            className="btn btn--ghost"
          >
            <ArrowUturnLeftIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            {file?.id.startsWith("new:") ? "Remove file" : "Revert"}
          </button>

          <button
            type="button"
            onClick={save}
            disabled={!dirty}
            className="btn btn--primary"
          >
            <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            Save changes
          </button>
        </>
      </footer>}
    </div>,
    document.body,
  );
}
