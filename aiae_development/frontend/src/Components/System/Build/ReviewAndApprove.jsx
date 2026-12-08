import NumberedTable from "../../../util/NumberedTable";
/* eslint-disable react-refresh/only-export-components --
   The code review is one stage, one screen: the sign-off store and the gate the
   lifecycle rail reads live here beside the view that writes them. */
import {
  lazy,
  Suspense,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import {
  ArrowLeftIcon,
  ArrowRightIcon,
  ArrowsPointingOutIcon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  CheckIcon,
  ClockIcon,
  ClipboardDocumentListIcon,
  CodeBracketIcon,
  LinkIcon,
  PlusIcon,
  ShieldCheckIcon,
} from "@heroicons/react/24/outline";
import { diffLines } from "diff";
import { buildCandidateWorkspace, codeReview } from "../../../data/mockData";
import Dialog from "../../../util/Dialog";
import Loader from "../../../util/Loader";
import { createSessionStore } from "../../../util/sessionStore";
import { EDITOR_KEY, editorProgress } from "../CodeEditor/editorStore";
import { buildCandidateProgress } from "./BuildCandidate";
import SignoffGate from "../SignoffGate";

/* The editor carries Monaco, so it only loads when it is opened. */
const CodeEditor = lazy(() => import("../CodeEditor/CodeEditor"));

const ICON = { strokeWidth: 1.75 };

/** The code sign-off, kept beside the view so the stage rail can read it. */
export const codeReviewProgress = createSessionStore(() => ({
  approved: false,
  viewed: [],
  comments: {},
}));

const lines = (text) => (text ? text.replace(/\n$/, "").split("\n") : []);

const countChanges = (file) => {
  let added = 0;
  let removed = 0;

  diffLines(file.before, file.after).forEach((part) => {
    const count = lines(part.value).length;
    if (part.added) added += count;
    if (part.removed) removed += count;
  });

  return { added, removed };
};

/**
 * The diff as rows.
 *
 * Removed and added lines are paired so the split view can sit them side by
 * side, and kept apart in the unified view where GitHub-style numbering runs
 * down a single column.
 */
function rowsFor(file) {
  const rows = [];
  let oldLine = 1;
  let newLine = 1;

  const parts = diffLines(file.before, file.after);
  const taken = new Set();

  parts.forEach((part, index) => {
    /* A removal and the addition that replaced it are read together, so the
       added lines are only written once — here, paired against what they
       replaced. */
    if (taken.has(index)) return;

    const text = lines(part.value);

    if (part.added) {
      text.forEach((line, offset) => {
        rows.push({
          key: `${file.id}:a-${index}-${offset}`,
          kind: "added",
          oldLine: null,
          newLine: newLine++,
          oldText: "",
          newText: line,
        });
      });
      return;
    }

    if (part.removed) {
      const next = parts[index + 1];
      const replaces = Boolean(next?.added);
      const addedText = replaces ? lines(next.value) : [];

      if (replaces) taken.add(index + 1);

      text.forEach((line, offset) => {
        const paired = addedText[offset];
        rows.push({
          key: `${file.id}:r-${index}-${offset}`,
          kind: paired ? "changed" : "removed",
          oldLine: oldLine++,
          newLine: paired ? newLine++ : null,
          oldText: line,
          newText: paired ?? "",
        });
      });

      addedText.slice(text.length).forEach((line, offset) => {
        rows.push({
          key: `${file.id}:a-extra-${index}-${offset}`,
          kind: "added",
          oldLine: null,
          newLine: newLine++,
          oldText: "",
          newText: line,
        });
      });
      return;
    }

    text.forEach((line, offset) => {
      rows.push({
        key: `${file.id}:c-${index}-${offset}`,
        kind: "same",
        oldLine: oldLine++,
        newLine: newLine++,
        oldText: line,
        newText: line,
      });
    });
  });

  return rows;
}

/**
 * A line number you can click to leave a comment on that line.
 *
 * `self-start` keeps the button its own height, so a number sits on the first
 * line of a wrapped row instead of floating in the middle of it.
 */
const gutter = (value, key, onComment, width) =>
  value === null ? (
    <span className={`${width} block self-stretch border-r border-line bg-n-25`} />
  ) : (
    <button
      type="button"
      onClick={() => onComment(key)}
      title="Comment on this line"
      className={`${width} block self-start border-r border-line bg-n-25 pr-2 text-right leading-5 text-ink-300 tabular-nums transition-colors duration-150 hover:bg-blue-100 hover:text-blue-800`}
    >
      {value}
    </button>
  );

/**
 * The marker that sits between the line number and the code.
 *
 * It gets a column of its own rather than taking the number's place, so the
 * code never shifts sideways when the marker appears, and it holds a filled
 * circle rather than a bare glyph so it reads as something to press.
 *
 * A line with no comment offers a blue `+` on hover. A line that already has
 * one keeps a marker of its own, in another colour and carrying the comment's
 * own icon, so the lines that were read back at a glance — and clicking it
 * reopens that comment to be edited rather than starting a second one.
 */
const marker = (key, onComment, commented) => (
  <button
    type="button"
    onClick={() => onComment(key)}
    title={commented ? "Edit the comment on this line" : "Comment on this line"}
    aria-label={
      commented ? "Edit the comment on this line" : "Comment on this line"
    }
    className="group/marker flex w-5 shrink-0 cursor-pointer self-stretch justify-center"
  >
    <span
      aria-hidden="true"
      className={`grid h-4 w-4 place-items-center rounded-full text-white shadow-xs transition-opacity duration-150 ${
        commented
          ? "bg-success-600 opacity-100"
          : "bg-blue-600 opacity-0 group-hover:opacity-100 group-focus-within/marker:opacity-100"
      }`}
    >
      {commented ? (
        <ChatBubbleLeftRightIcon className="h-2.5 w-2.5" strokeWidth={2.5} />
      ) : (
        <PlusIcon className="h-2.5 w-2.5" strokeWidth={3} />
      )}
    </span>
  </button>
);

const ADDED = "bg-success-50";
const REMOVED = "bg-danger-50";

/* What a row turns to under the pointer. Each is a shade stronger than the row
   it sits on, so the line being read is obvious without the highlight becoming
   louder than the code itself. */
const HOVER_PLAIN = "hover:bg-diff-hover-plain";
const HOVER_ADDED = "hover:bg-diff-hover-added";
const HOVER_REMOVED = "hover:bg-diff-hover-removed";

/** The hover that goes with a row's own tint. */
const hoverFor = (kind) =>
  kind === "added"
    ? HOVER_ADDED
    : kind === "removed" || kind === "changed"
      ? HOVER_REMOVED
      : HOVER_PLAIN;

/**
 * Code, wrapped rather than scrolled.
 *
 * A long line that will not fit the pane continues on the next line, indented
 * under itself, so a narrow screen never hides half a statement behind a
 * horizontal scrollbar.
 */
const CODE =
  "whitespace-pre-wrap break-words pl-4 text-indent-[-1rem] text-ink";

/** When a comment was left, in the market's own time. */
/** When the code was signed off, the way the banner states it. */
export const approvedWhen = (at) =>
  at
    ? new Date(at).toLocaleDateString("en-IN", {
        day: "numeric",
        month: "short",
        year: "numeric",
      })
    : "just now";

const stamp = (at) => {
  const date = new Date(at);
  const day = date.toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "Asia/Kolkata",
  });
  const time = date.toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: "Asia/Kolkata",
  });

  return `${day} · ${time} IST`;
};

/**
 * The comment itself, sitting under the line it belongs to.
 *
 * It reads as a note in the margin rather than another line of code: who wrote
 * it, when, and a quote mark tying it back to the line above.
 */
function Comment({ comment }) {
  return (
    <div className="border-t border-line bg-blue-50/50 px-4 py-2.5">
      <div className="flex max-w-[460px] items-start gap-2.5 rounded-ctl border border-line bg-surface py-2.5 pr-3.5 pl-2.5 shadow-xs">
        <span
          aria-hidden="true"
          className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-blue-100 text-[11px] font-semibold text-blue-800 ring-2 ring-surface"
        >
          PS
        </span>

        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
            <span className="text-[13px] leading-5 font-semibold text-ink">
              {comment.by}
            </span>
            <span className="text-[12px] leading-4 text-ink-3">
              {stamp(comment.at)}
            </span>
          </span>

          <span className="mt-1 flex gap-1.5">
            <span className="min-w-0 text-[13px] leading-5 text-ink-2">
              {comment.text}
            </span>
          </span>
        </span>
      </div>
    </div>
  );
}

/**
 * The box that opens on the line being commented on.
 *
 * It opens there rather than at the foot of the file, because that is where the
 * reader's eye already is: the comment belongs to the line directly above it,
 * and the lines below are pushed down instead of jumping the panel.
 */
function CommentComposer({ draft, onDraft, onSave, onCancel }) {
  return (
    <div className="border-t border-blue-200 bg-blue-50/70 px-4 py-3">
      <div className="flex max-w-[560px] items-start gap-2.5">
        <span
          aria-hidden="true"
          className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-blue-100 text-[11px] font-semibold text-blue-800 ring-2 ring-surface"
        >
          PS
        </span>

        <div className="min-w-0 flex-1 overflow-hidden rounded-ctl border border-blue-200 bg-surface shadow-xs focus-within:border-blue-500">
          <textarea
            autoFocus
            value={draft}
            onChange={(event) => onDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Escape") onCancel();
              if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
                event.preventDefault();
                onSave();
              }
            }}
            rows={3}
            placeholder="What should the coding agent change here?"
            className="w-full resize-y bg-transparent px-3 py-2.5 text-[13px] leading-5 text-ink placeholder:text-ink-300 focus:outline-none"
          />

          <div className="flex flex-wrap items-center gap-2 border-t border-blue-100 px-3 py-2">
            <button
              type="button"
              onClick={onSave}
              disabled={!draft.trim()}
              className="btn btn--primary btn--sm"
            >
              Save comment
            </button>
            <button
              type="button"
              onClick={onCancel}
              className="btn btn--ghost btn--sm"
            >
              Cancel
            </button>
            <span className="ml-auto text-[11px] text-ink-3">
              {navigator.platform.includes("Mac") ? "⌘" : "Ctrl"} + Enter to save
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}

const mark = (row) => {
  if (row.kind === "same") return "";

  return row.kind === "added" ? (
    <span className="font-semibold text-success-700">+</span>
  ) : (
    <span className="font-semibold text-danger-700">−</span>
  );
};

/** The changed stretches of a diff, each with the header GitHub shows above it. */
function hunksOf(rows) {
  const hunks = [];
  let current = null;

  rows.forEach((row, index) => {
    const changed = row.kind !== "same";
    const previous = rows[index - 1];
    const previousChanged = previous ? previous.kind !== "same" : false;

    if (current && !changed && previousChanged) {
      hunks.push(current);
      current = null;
    }

    if (changed && !previousChanged) {
      current = { rows: [] };
    }

    if (current) current.rows.push(row);
  });

  if (current) hunks.push(current);

  return hunks.map((hunk) => {
    const first = hunk.rows[0];
    const last = hunk.rows[hunk.rows.length - 1];
    const oldStart = first.oldLine ?? first.newLine;
    const newStart = first.newLine ?? first.oldLine;
    const oldCount = hunk.rows.filter((row) => row.oldText !== undefined && row.kind !== "added").length;
    const newCount = hunk.rows.filter((row) => row.kind !== "removed").length;

    return {
      header: `@@ -${oldStart},${oldCount} +${newStart},${newCount} @@`,
      rows: hunk.rows,
      lastOld: last.oldLine,
      lastNew: last.newLine,
    };
  });
}

/**
 * One file's diff, in whichever mode is showing.
 *
 * A line that was replaced is one row side by side, but a unified diff has to
 * say what went and what came instead, so each row is expanded here into the two
 * lines a reader expects: the removal first, then the addition.
 */
function DiffView({
  rows,
  mode,
  onComment,
  commentFor,
  commenting,
  draft,
  onDraft,
  onSave,
  onCancel,
}) {
  /* The unified view splits a replacement into two rows, so each carries the
     key the row had before it was split. A comment written on either half
     belongs to the change, and still shows when the reader flips to split. */
  const composerFor = (row) => {
    const key = row.commentKey ?? row.key;
    const comment = commentFor({ ...row, key });

    return (
      <>
        {comment && <Comment comment={comment} />}
        {commenting === key && (
          <CommentComposer
            draft={draft}
            onDraft={onDraft}
            onSave={onSave}
            onCancel={onCancel}
          />
        )}
      </>
    );
  };

  /* Whether a line already carries a comment, so its gutter keeps the marker
     showing instead of hiding it again on pointer-out. */
  const isCommented = (row) =>
    Boolean(commentFor({ ...row, key: row.commentKey ?? row.key }));

  if (mode === "unified") {
    const unified = [];
    let run = [];

    const flush = () => {
      /* Removals first, then the additions that replaced them — the order a
         diff is read in. */
      run.forEach((row) => {
        if (row.kind !== "added") {
          unified.push({
            ...row,
            key: `${row.key}-`,
            commentKey: row.key,
            kind: "removed",
            newLine: null,
          });
        }
      });
      run.forEach((row) => {
        if (row.kind !== "removed") {
          unified.push({
            ...row,
            key: `${row.key}+`,
            commentKey: row.key,
            kind: "added",
            oldLine: null,
          });
        }
      });
      run = [];
    };

    rows.forEach((row) => {
      if (row.kind === "same") {
        flush();
        unified.push(row);
        return;
      }
      run.push(row);
    });
    flush();

    return (
      <div className="font-mono text-[12px] leading-5">
        {hunksOf(unified).map((hunk, hunkIndex) => (
          <div key={hunk.header + hunkIndex}>
            <p className="border-y border-line bg-blue-50 px-4 py-1 text-[12px] leading-5 text-blue-800">
              {hunk.header}
            </p>

            {hunk.rows.map((row) => (
              <div key={row.key} className="group">
                <div
                  className={`grid grid-cols-[2.5rem_2.5rem_1.25rem_1.5rem_minmax(0,1fr)] ${hoverFor(row.kind)} ${
                    row.kind === "added"
                      ? ADDED
                      : row.kind === "removed" || row.kind === "changed"
                        ? REMOVED
                        : ""
                  }`}
                >
                  {gutter(row.oldLine, row.commentKey ?? row.key, onComment, "w-10")}
                  {gutter(row.newLine, row.commentKey ?? row.key, onComment, "w-10")}
                  {marker(row.commentKey ?? row.key, onComment, isCommented(row))}
                  <span className="w-6 self-start pr-2 text-right leading-5 text-ink-300">
                    {mark(row)}
                  </span>
                  <span className={`min-w-0 ${CODE}`}>
                    {row.kind === "added" ? row.newText : row.oldText}
                  </span>
                </div>

                {composerFor(row)}
              </div>
            ))}
          </div>
        ))}
      </div>
    );
  }

  /* A file the coding agent wrote from nothing has nothing to sit beside, so
     split view gives it the whole width instead of an empty left pane. */
  const brandNew = rows.every((row) => row.oldText === "");

  if (brandNew) {
    return (
      <div className="font-mono text-[12px] leading-5">
        {rows.map((row) => (
          <div key={row.key} className="group">
            <div
              className={`grid grid-cols-[2.25rem_1.25rem_1.5rem_minmax(0,1fr)] ${ADDED} ${HOVER_ADDED}`}
            >
              {gutter(row.newLine, row.key, onComment, "w-9")}
              {marker(row.key, onComment, isCommented(row))}
              <span className="w-6 self-start pr-2 text-right leading-5 text-ink-300">
                +
              </span>
              <span className={`min-w-0 ${CODE}`}>{row.newText}</span>
            </div>

            {composerFor(row)}
          </div>
        ))}
      </div>
    );
  }

  return (
    <div className="font-mono text-[12px] leading-5">
      {rows.map((row) => (
        <div key={row.key} className="group">
          <div className="grid grid-cols-2">
            <span
              className={`grid min-w-0 grid-cols-[2.25rem_1.25rem_1.5rem_minmax(0,1fr)] ${
                row.oldText === "" ? HOVER_PLAIN : `${REMOVED} ${HOVER_REMOVED}`
              }`}
            >
              {gutter(row.oldLine, row.key, onComment, "w-9")}
              {marker(row.key, onComment, isCommented(row))}
              <span className="w-6 self-start pr-2 text-right leading-5 text-ink-300">
                {row.oldText === "" ? "" : "−"}
              </span>
              <span className={`min-w-0 ${CODE}`}>{row.oldText}</span>
            </span>

            <span
              className={`grid min-w-0 grid-cols-[2.25rem_1.25rem_1.5rem_minmax(0,1fr)] border-l border-line ${
                row.newText === "" ? HOVER_PLAIN : `${ADDED} ${HOVER_ADDED}`
              }`}
            >
              {gutter(row.newLine, row.key, onComment, "w-9")}
              {marker(row.key, onComment, isCommented(row))}
              <span className="w-6 self-start pr-2 text-right leading-5 text-ink-300">
                {row.newText === "" ? "" : "+"}
              </span>
              <span className={`min-w-0 ${CODE}`}>{row.newText}</span>
            </span>
          </div>

          {composerFor(row)}
        </div>
      ))}
    </div>
  );
}

/* Whether the window is as wide as the layout needs, read live so a rotated
   tablet or a resized window changes the screen as it happens. */
const watchWidth = (query) => ({
  subscribe: (notify) => {
    const list = window.matchMedia(query);
    list.addEventListener("change", notify);
    return () => list.removeEventListener("change", notify);
  },
  read: () => window.matchMedia(query).matches,
});

const phoneWidth = watchWidth("(max-width: 767px)");
const deskWidth = watchWidth("(min-width: 1024px)");

function EditorLoading({ onCancel }) {
  useEffect(() => {
    const escape = (event) => event.key === "Escape" && onCancel();
    document.addEventListener("keydown", escape);
    return () => document.removeEventListener("keydown", escape);
  }, [onCancel]);
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Edit code"
      className="fixed inset-0 z-[80] flex flex-col bg-page"
    >
      <header className="flex flex-wrap items-center gap-2 border-b border-line bg-surface px-4 py-3 sm:px-5">
        <button
          type="button"
          onClick={onCancel}
          className="btn btn--secondary btn--sm shrink-0"
        >
          <ArrowLeftIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          Back
        </button>
        <div className="min-w-0 flex-1">
          <p className="truncate text-[14px] leading-5 font-semibold text-ink">
            Edit code
          </p>
          <p className="truncate text-[12px] leading-4 text-ink-3">
            Loading the editor…
          </p>
        </div>
        <span className="hidden items-center gap-1.5 text-[11px] leading-4 text-ink-3 lg:flex">
          <span className="kbd">Esc</span> to cancel
        </span>
      </header>
      <div className="grid min-h-0 flex-1 place-items-center overflow-auto bg-surface">
        <Loader
          title="Starting the code editor"
          subtitle="Monaco is loading with your workspace theme"
          lines={[
            { id: "load", label: "Loading the editor" },
            { id: "theme", label: "Applying the workspace theme" },
            { id: "files", label: "Opening the changed files" },
          ]}
          current={0}
          agent={{
            title: "Code editor",
            icon: CodeBracketIcon,
            desc: "Preparing the editor so the code you change here shows up in the diff beside it",
          }}
        />
      </div>
    </div>
  );
}

/**
 * Read-only context carried over from the prototype. It sits above the existing
 * review card so the diff, comments, file list and code editor stay untouched.
 * Every value here is a UI fixture from the Build Candidate workspace.
 */
/** Shared modal holding the read-only prototype context panels. */
function CandidateContextDialog({
  open,
  onClose,
  system,
  onContinue,
  onRequestChanges,
}) {
  const candidate = buildCandidateWorkspace;
  const approvalState = buildCandidateProgress.use(system.id);
  const currentVersion = approvalState.version === candidate.version;
  const signoffs = currentVersion ? approvalState.signoffs ?? {} : {};
  const approved = currentVersion && approvalState.approved;

  /** The same G9 roles and version rule used on the Build Candidate tab. */
  const buildSigners = [
    {
      id: "technical-owner",
      role: "Technical Owner",
      note: "Owns implementation and development checks",
      personId: "dir-003",
    },
    {
      id: "qa-lead",
      role: "QA Lead",
      note: "Owns test evidence and requirement coverage",
      personId: "dir-004",
    },
  ];

  const signCandidate = (roleId) => {
    buildCandidateProgress.write(system.id, (current) => {
      if (current.signoffs?.[roleId] || current.version !== candidate.version) {
        return current;
      }

      const nextSignoffs = {
        ...(current.signoffs ?? {}),
        [roleId]: { at: new Date().toISOString(), version: candidate.version },
      };
      const complete = buildSigners.every((signer) => nextSignoffs[signer.id]);

      return { ...current, signoffs: nextSignoffs, approved: complete };
    });
  };

  const requestChanges = () => {
    buildCandidateProgress.write(system.id, (current) => ({
      ...current,
      signoffs: {},
      approved: false,
    }));
    onRequestChanges?.();
    onClose();
  };

  const approvalChecks = [
    {
      met: candidate.files.every((file) => file.taskIds.length > 0 && file.requirements.length > 0),
      label: "Every proposed file links to a task and requirement",
    },
    {
      met: candidate.checks.length > 0,
      label: "Required development checks have fixtures attached",
    },
    {
      met: true,
      label: `Plan v${candidate.planVersion} is approved and unchanged`,
    },
  ];

  const steps = [
    {
      label: "Plan approved",
      detail: "Approved task contracts and case links",
      state: "done",
    },
    {
      label: "Changes prepared",
      detail: "Source snapshots and proposed files",
      state: "done",
    },
    {
      label: "Checks & correction",
      detail: "Fixtures attached; no runner connected",
      state: "done",
    },
    {
      label: "Independent review",
      detail: "The exact version shown below",
      state: "current",
    },
    {
      label: "Test handoff",
      detail: "Illustrative next stage only",
      state: "upcoming",
    },
  ];

  if (!open) return null;

  return (
    <Dialog
      wide
      title="Build candidate review"
      description="Read-only prototype panels and the G9 gate for this exact candidate version. The diff and editor stay unchanged."
      onClose={onClose}
      footer={
        <button type="button" onClick={onClose} className="btn btn--secondary">
          Close
        </button>
      }
    >
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto pr-1">
        <section className="rounded-ctl border border-line bg-n-25 px-3 py-3" aria-label="Sample build journey">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-[12px] leading-5 font-semibold text-ink">
              Sample build journey
            </p>
            <span className="tag" data-tone="info">
              Illustrative
            </span>
          </div>
          <ol className="mt-3 grid gap-2 sm:grid-cols-3 lg:grid-cols-5">
            {steps.map((step) => (
              <li
                key={step.label}
                className={`rounded-ctl border px-3 py-2.5 ${
                  step.state === "current"
                    ? "border-blue-200 bg-blue-25"
                    : "border-line bg-surface"
                }`}
              >
                <p className="flex items-center gap-2 text-[12px] leading-5 font-medium text-ink">
                  <span
                    className={`grid h-5 w-5 shrink-0 place-items-center rounded-full ${
                      step.state === "done"
                        ? "bg-success-50 text-success-700"
                        : step.state === "current"
                          ? "bg-blue-50 text-blue-700"
                          : "bg-n-100 text-ink-3"
                    }`}
                  >
                    {step.state === "done" ? (
                      <CheckIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
                    ) : step.state === "current" ? (
                      <ArrowRightIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
                    ) : (
                      <ClockIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
                    )}
                  </span>
                  {step.label}
                </p>
                <p className="mt-1 pl-7 text-[11px] leading-4 text-ink-3">
                  {step.detail}
                </p>
              </li>
            ))}
          </ol>
        </section>

        <section aria-label="Change manifest">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="text-[12px] leading-5 font-semibold text-ink">
                Change manifest
              </p>
              <p className="mt-0.5 text-[11px] leading-4 text-ink-3">
                Each proposed file keeps its task, requirement and case links.
              </p>
            </div>
            <span className="tag" data-tone="ai">
              {candidate.files.length} proposed
            </span>
          </div>
          <div className="mt-2 overflow-x-auto rounded-ctl border border-line">
            <NumberedTable className="w-full min-w-[760px] border-collapse text-left text-[12px]">
              <thead>
                <tr className="bg-n-25">
                  {["File", "Change", "Task", "Requirement / cases"].map((label) => (
                    <th
                      key={label}
                      scope="col"
                      className="eyebrow whitespace-nowrap px-3 py-2"
                    >
                      {label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {candidate.files.map((file) => (
                  <tr key={file.path} className="border-t border-line">
                    <td className="px-3 py-2 align-top font-mono text-[11px] text-ink">
                      {file.path}
                      <span className="mt-0.5 block font-sans text-[10px] text-ink-3">
                        baseline {file.hash}
                      </span>
                    </td>
                    <td className="px-3 py-2 align-top">
                      <span className="tag" data-tone="info">
                        {file.operation}
                      </span>
                    </td>
                    <td className="px-3 py-2 align-top font-mono text-[11px] text-ink-2">
                      {file.taskIds.join(", ")}
                    </td>
                    <td className="px-3 py-2 align-top text-ink-2">
                      <span>{file.requirements.join(", ") || "—"}</span>
                      <span className="mt-0.5 block text-[10px] text-ink-3">
                        {file.caseIds.length ? file.caseIds.join(", ") : "No case link"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </NumberedTable>
          </div>
        </section>

        <div className="grid gap-3 lg:grid-cols-2">
          <section className="rounded-ctl border border-line bg-surface px-3 py-3" aria-label="Human changes stay protected">
            <p className="flex items-center gap-2 text-[12px] leading-5 font-semibold text-ink">
              <ShieldCheckIcon
                className="h-4 w-4 shrink-0 text-success-700"
                aria-hidden="true"
                {...ICON}
              />
              Human changes stay protected
            </p>
            <p className="mt-1.5 text-[12px] leading-5 text-ink-2">
              A proposed patch must match its captured baseline hash. If source
              bytes or approved inputs change, the proposal must be refreshed and
              reviewed again. A later candidate preserves the earlier version; it
              never silently overwrites a human edit.
            </p>
            <p className="mt-2 flex items-start gap-1.5 border-t border-line pt-2 text-[11px] leading-4 text-ink-3">
              <LinkIcon
                className="mt-0.5 h-3 w-3 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              The G9 gate below is the same record shown in Build Candidate. Both
              roles approve this exact version once; there is no second sign-off.
            </p>
          </section>

          <section className="rounded-ctl border border-line bg-surface px-3 py-3" aria-label="Planned development checks">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-[12px] leading-5 font-semibold text-ink">
                Planned development checks
              </p>
              <span className="tag" data-tone="warning">
                No runner
              </span>
            </div>
            <p className="mt-1 text-[11px] leading-4 text-ink-3">
              Fixtures from the Plan-bound candidate. No scan, test or build result
              is produced here.
            </p>
            <ul className="mt-2 space-y-1.5">
              {candidate.checks.map((check) => (
                <li
                  key={check.id}
                  className="flex items-start gap-2 rounded-ctl bg-n-25 px-2.5 py-2"
                >
                  <ClockIcon
                    className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning-700"
                    aria-hidden="true"
                    {...ICON}
                  />
                  <div className="min-w-0">
                    <p className="text-[12px] leading-4 font-medium text-ink">
                      {check.label}
                    </p>
                    <p className="mt-0.5 text-[11px] leading-4 text-ink-3">
                      {check.detail}
                    </p>
                  </div>
                </li>
              ))}
            </ul>
          </section>
        </div>

        <SignoffGate
          id="build-candidate-review-signoff"
          code="G9 · build review"
          title="Approve the build candidate"
          approvedTitle={`Build candidate v${candidate.version} approved`}
          intro="The Technical Owner and QA Lead review the exact candidate that passed development checks. Both roles must approve before this version advances."
          approvedIntro="This exact candidate version is approved. A later change needs a new version and both approvals again."
          covers={[
            `Build candidate v${candidate.version} from approved Plan v${candidate.planVersion}`,
            `${candidate.files.length} source snapshots and proposed file changes`,
            "Mock development check results attached to this candidate version",
            "Requirement, test case and task links recorded in the candidate manifest",
          ]}
          checks={approvalChecks}
          signers={buildSigners}
          signoffs={signoffs}
          approved={approved}
          onSign={signCandidate}
          onRequestChanges={requestChanges}
          requestHint="Not right yet? Ask for changes. AIAE revises the candidate and both owners approve the new version."
          onContinue={() => {
            onClose();
            onContinue?.();
          }}
          continueLabel="Continue"
          confirmDescription={`You are approving build candidate v${candidate.version}, including its source snapshots, proposed changes and attached check results. Both roles are required before it advances.`}
          confirmNote="Approving locks this candidate version. Any later change needs a new version and both approvals again."
        />
      </div>
    </Dialog>
  );
}

export default function ReviewAndApprove({
  system,
  approved,
  onRequestChanges,
  onContinue,
}) {
  const progress = codeReviewProgress.use(system.id);
  const candidateApproval = buildCandidateProgress.use(system.id);
  const candidateApproved =
    candidateApproval.version === buildCandidateWorkspace.version &&
    candidateApproval.approved;
  const [openId, setOpenId] = useState(codeReview.files[0].id);
  const [chosenMode, setMode] = useState("split");
  const [contextOpen, setContextOpen] = useState(false);

  // Side by side needs two columns of code, which a phone does not have, so
  // there the diff is always read as one.
  const phone = useSyncExternalStore(phoneWidth.subscribe, phoneWidth.read, () => false);
  const desk = useSyncExternalStore(deskWidth.subscribe, deskWidth.read, () => false);
  const mode = phone ? "unified" : chosenMode;

  const shell = useRef(null);
  const card = useRef(null);

  const [commenting, setCommenting] = useState(null);
  const [fullScreen, setFullScreen] = useState(false);
  const [editorOpen, setEditorOpen] = useState(false);
  const [draft, setDraft] = useState("");

  /* Full screen and the editor own the whole viewport: the page behind them
     must not scroll while either is covering it. */
  useEffect(() => {
    if (!fullScreen && !editorOpen && !contextOpen) return undefined;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previousOverflow;
    };
  }, [fullScreen, editorOpen, contextOpen]);

  /* Escape leaves the full diff. The comment composer cancels itself with
     Escape, so a press inside it must not also close the screen. */
  useEffect(() => {
    if (!fullScreen) return undefined;
    const escape = (event) => {
      const target = event.target;
      if (target instanceof HTMLElement && target.closest("textarea, input")) return;
      setFullScreen(false);
    };
    document.addEventListener("keydown", escape);
    return () => document.removeEventListener("keydown", escape);
  }, [fullScreen]);

  /* Edits saved in the code editor belong to the file they were made in, so
     the diff shows them like any other change. */
  const editorStore = editorProgress.use(EDITOR_KEY);

  const files = useMemo(() => {
    const edited = codeReview.files.map((entry) => {
      const saved = editorStore.files[entry.id]?.saved;
      const removed = Boolean(editorStore.deleted?.[entry.id]);
      const path = editorStore.paths?.[entry.id];

      /* A renamed or moved file keeps the code it had; only where it sits
         changes. */
      let name = entry.name;
      let dir = entry.dir;

      if (path) {
        const parts = path.split("/").filter(Boolean);
        name = parts.pop() ?? entry.name;
        dir = parts.length ? `${parts.join("/")}/` : "";
      }

      return {
        ...entry,
        name,
        dir,
        status: removed ? "D" : entry.status,
        after: removed ? "" : (saved ?? entry.after),
      };
    });

    /* Files the reviewer created in the editor are new to the build, so they
       sit beside the changed ones as additions. */
    const added = (editorStore.newFiles ?? []).map((entry) => ({
      ...entry,
      after: editorStore.files[entry.id]?.saved ?? "",
    }));

    return [...edited, ...added];
  }, [editorStore]);

  /**
   * On a desktop the screen takes whatever is left of the window.
   *
   * Below that the file list stacks over the diff and the page scrolls like any
   * other, so nothing is sized to the window there.
   *
   * The stage header above it is not a fixed height, so measuring it is the
   * only way to keep the diff and the decision bar on screen without a page
   * scrollbar underneath them.
   */
  useLayoutEffect(() => {
    const fit = () => {
      const node = shell.current;
      const panel = card.current;
      if (!node || !panel) return;

      if (!desk) {
        node.style.height = "";
        panel.style.maxHeight = "";
        return;
      }

      const top = node.getBoundingClientRect().top + window.scrollY;
      const height = Math.max(240, window.innerHeight - top - 30);
      node.style.height = `${height}px`;

      /* The panel is as tall as the code it holds, and only stops there when
         the code is taller than the room left for it — so a short file does not
         sit above a block of empty white. */
      panel.style.maxHeight = "";
      const chrome = node.scrollHeight - panel.offsetHeight;
      panel.style.maxHeight = `${Math.max(120, height - chrome)}px`;
    };

    fit();
    /* The stage header settles after the first paint, so the space left for
       the panel is measured again once the page has finished laying out. */
    const frame = requestAnimationFrame(fit);
    window.addEventListener("resize", fit);

    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", fit);
    };
  }, [openId, mode, desk, commenting]);

  const counts = useMemo(
    () => Object.fromEntries(files.map((file) => [file.id, countChanges(file)])),
    [files],
  );
  const rows = useMemo(
    () => Object.fromEntries(files.map((file) => [file.id, rowsFor(file)])),
    [files],
  );

  const totals = files.reduce(
    (sum, file) => ({
      added: sum.added + counts[file.id].added,
      removed: sum.removed + counts[file.id].removed,
    }),
    { added: 0, removed: 0 },
  );

  const file = files.find((entry) => entry.id === openId) ?? files[0];
  const fileIndex = files.findIndex((entry) => entry.id === openId) ?? files[0];
  const viewed = progress.viewed.length;

  const openFile = (id) => {
    setOpenId(id);
    setCommenting(null);
  };

  /** Read, or not yet read — only the reviewer decides that. */
  const toggleViewed = (id) => {
    codeReviewProgress.write(system.id, (current) => ({
      ...current,
      viewed: current.viewed.includes(id)
        ? current.viewed.filter((entry) => entry !== id)
        : [...current.viewed, id],
    }));
  };

  const saveComment = (key) => {
    if (!draft.trim()) {
      setCommenting(null);
      return;
    }

    codeReviewProgress.write(system.id, (current) => ({
      ...current,
      comments: {
        ...current.comments,
        [key]: { text: draft.trim(), by: "Priya Sharma", at: Date.now() },
      },
    }));
    setDraft("");
    setCommenting(null);
  };

  const commentFor = (row) => progress.comments[row.key];

  const commentCount = Object.keys(progress.comments).length;

  /** How many comments sit on one file's lines. */
  const commentCountFor = (id) => {
    const keys = rows[id].map((row) => row.key);
    return keys.filter((key) => progress.comments[key]).length;
  };

  return (
    <div
      ref={shell}
      className="mx-auto flex max-w-[1500px] flex-col gap-3"
    >
      {approved && (
        <div className="flex shrink-0 flex-wrap items-center gap-3 rounded-card border border-success-200 bg-success-50 px-5 py-3.5">
          <CheckCircleIcon
            className="h-5 w-5 shrink-0 text-success-600"
            aria-hidden="true"
            {...ICON}
          />
          <div className="min-w-0 flex-[1_1_16rem]">
            <p className="text-[14px] leading-6 font-semibold text-ink">
              Code changes approved
            </p>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
              Approved by {approved.by} · {approved.when}. Next, check the task
              pipeline, then create the development environment.
            </p>
          </div>
          <button
            type="button"
            onClick={onContinue}
            className="btn btn--primary btn--sm shrink-0"
          >
            Open Task Pipeline
            <ArrowRightIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
          </button>
        </div>
      )}

      <article
        ref={card}
        className="card flex min-h-0 flex-col overflow-hidden px-0 py-0"
      >
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <h2 className="flex flex-wrap items-center gap-2 text-[22px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              {approved
                ? "Code changes approved · Version v1 signed off"
                : "Review code changes · Version v1"}
              {approved ? (
                <span className="tag" data-tone="success">
                  Approved
                </span>
              ) : (
                <span className="tag" data-tone="ai">
                  AI Draft
                </span>
              )}
            </h2>
            <p className="mt-1.5 max-w-[560px] text-[13px] leading-5 text-ink-2">
              {approved
                ? "Approved by the AIAE Technical Reviewer. Next, check the task pipeline, then create the development environment."
                : `${files.length} files changed. Review code diffs and sign off to move on to the task pipeline.`}
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-2 gap-2 sm:grid-cols-4">
            {[
              { label: "Files", value: files.length },
              { label: "Additions", value: `+${totals.added}` },
              { label: "Deletions", value: `−${totals.removed}` },
              { label: "Comments", value: commentCount },
            ].map((stat) => (
              <div
                key={stat.label}
                className="min-w-0 rounded-ctl border border-line bg-n-25 px-2 py-2 text-center sm:min-w-[86px] sm:px-3"
              >
                <dt className="eyebrow max-sm:tracking-[0.02em]">{stat.label}</dt>
                <dd className="mt-1 text-[15px] leading-5 font-semibold text-ink tabular-nums">
                  {stat.value}
                </dd>
              </div>
            ))}
          </dl>
        </header>

        <div className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-3 sm:px-6">
          <span className="eyebrow">Built from</span>

          <span className="flex items-center gap-1.5 rounded-full border border-line bg-n-50 px-2.5 py-0.5 text-[12px] text-ink-2">
            <CodeBracketIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
            Azure Repos
          </span>

          {[
            { label: "Repository", value: codeReview.repo },
            { label: "Branch", value: codeReview.branch },
            { label: "Build", value: codeReview.build },
          ].map((input) => (
            <span
              key={input.label}
              className="rounded-full border border-line bg-n-50 px-2.5 py-0.5 text-[12px] text-ink-2"
            >
              {input.label}
              <span className="text-ink-3"> · {input.value}</span>
            </span>
          ))}

          <button
            type="button"
            onClick={() => setContextOpen(true)}
            className="btn btn--ghost btn--sm ml-auto"
          >
            <ClipboardDocumentListIcon
              className="h-3.5 w-3.5 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            Candidate context
          </button>
        </div>

        <div className="grid min-h-0 flex-1 gap-0 lg:grid-cols-[300px_minmax(0,1fr)]">
          <div className="flex min-h-0 flex-col border-b border-line lg:border-r lg:border-b-0">
            <div className="px-4 py-3">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[13px] leading-5 font-semibold text-ink">
                  {files.length} files changed
                </p>
                <p className="text-[12px] leading-5 tabular-nums">
                  <span className="text-success-700">+{totals.added}</span>{" "}
                  <span className="text-danger-700">−{totals.removed}</span>
                </p>
              </div>

              <div className="mt-2 h-1 overflow-hidden rounded-full bg-n-100">
                <div
                  className="h-full rounded-full bg-ai-600 transition-[width] duration-300"
                  style={{
                    width: `${(viewed / files.length) * 100}%`,
                  }}
                />
              </div>
              <p className="mt-1.5 flex items-center gap-1.5 text-[12px] text-ink-3">
                <span>
                  {viewed} of {files.length} viewed
                </span>
                {commentCount > 0 && (
                  <>
                    <span aria-hidden="true">·</span>
                    <span>
                      {commentCount}{" "}
                      {commentCount === 1 ? "comment" : "comments"} for the coding
                      agent
                    </span>
                  </>
                )}
              </p>
            </div>

            <ul className="m-0 max-h-64 min-h-0 flex-1 list-none overflow-y-auto border-t border-line p-0 lg:max-h-none">
              {files.map((entry) => {
                const isViewed = progress.viewed.includes(entry.id);

                return (
                  <li key={entry.id}>
                    <div
                      className={`flex items-center border-l-2 transition-colors duration-150 ${
                        entry.id === file.id
                          ? "border-blue-600 bg-blue-50"
                          : "border-transparent hover:bg-n-25"
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => openFile(entry.id)}
                        className="flex min-w-0 flex-1 cursor-pointer items-center gap-2 py-2.5 pr-1 pl-3.5 text-left"
                      >
                        <span
                          aria-hidden="true"
                          className={`grid h-5 w-5 shrink-0 place-items-center rounded-xs text-[10px] font-bold ${
                            entry.status === "A"
                              ? "bg-success-100 text-success-700"
                              : "bg-warning-100 text-warning-700"
                          }`}
                        >
                          {entry.status}
                        </span>

                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-[13px] leading-5 font-medium text-ink">
                            {entry.name}
                          </span>
                          <span className="block truncate text-[11px] leading-4 text-ink-3">
                            {entry.dir}
                          </span>
                        </span>

                        <span className="flex shrink-0 items-center gap-2">
                          <span className="text-[11px] tabular-nums">
                            <span className="text-success-700">
                              +{counts[entry.id].added}
                            </span>
                            {counts[entry.id].removed > 0 && (
                              <span className="text-danger-700">
                                {" "}
                                −{counts[entry.id].removed}
                              </span>
                            )}
                          </span>

                          {commentCountFor(entry.id) > 0 && (
                            <span className="flex items-center gap-0.5 text-[11px] text-ink-2">
                              <ChatBubbleLeftRightIcon
                                className="h-3 w-3"
                                aria-hidden="true"
                                {...ICON}
                              />
                              {commentCountFor(entry.id)}
                            </span>
                          )}
                        </span>
                      </button>

                      {/* Read it? Tick it here rather than opening every file. */}
                      <button
                        type="button"
                        onClick={() => toggleViewed(entry.id)}
                        aria-pressed={isViewed}
                        aria-label={`Mark ${entry.name} as ${
                          isViewed ? "not viewed" : "viewed"
                        }`}
                        className="shrink-0 cursor-pointer py-2.5 pr-3.5 pl-1"
                      >
                        <span
                          aria-hidden="true"
                          className={`grid h-4 w-4 place-items-center rounded-xs border transition-colors duration-150 ${
                            isViewed
                              ? "border-success-600 bg-success-600 text-white"
                              : "border-n-300 bg-surface hover:border-ink-300"
                          }`}
                        >
                          {isViewed && <CheckIcon className="h-3 w-3" {...ICON} />}
                        </span>
                      </button>
                    </div>
                  </li>
                );
              })}
            </ul>

            <p className="mt-auto shrink-0 border-t border-line bg-blue-50 px-4 py-3 text-[12px] leading-5 text-ink-2">
              {codeReview.note}
            </p>
          </div>

          <div className="flex min-h-0 min-w-0 flex-col">
            <header className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2.5">
              <p className="min-w-0 truncate font-mono text-[12px] text-ink-2">
                <span className="text-ink-3">{file.dir}</span>
                {file.name}
                <span className="ml-2 tabular-nums">
                  <span className="text-success-700">+{counts[file.id].added}</span>{" "}
                  <span className="text-danger-700">−{counts[file.id].removed}</span>
                </span>
              </p>

              <div className="flex shrink-0 items-center gap-2">
                <button
                  type="button"
                  onClick={() => setEditorOpen(true)}
                  title="Open the code in the editor"
                  aria-label={`Edit ${file.name} in the code editor`}
                  aria-haspopup="dialog"
                  className="icon-btn"
                >
                  <CodeBracketIcon
                    className="h-4 w-4"
                    aria-hidden="true"
                    {...ICON}
                  />
                </button>

                <button
                  type="button"
                  onClick={() => setFullScreen(true)}
                  title="Open the whole diff"
                  aria-label={`Open the whole diff of ${file.name}`}
                  aria-haspopup="dialog"
                  className="icon-btn"
                >
                  <ArrowsPointingOutIcon
                    className="h-4 w-4"
                    aria-hidden="true"
                    {...ICON}
                  />
                </button>

                <div
                  role="group"
                  aria-label="Diff mode"
                  className="flex overflow-hidden rounded-ctl border border-line max-md:hidden"
                >
                  {["split", "unified"].map((entry) => (
                    <button
                      key={entry}
                      type="button"
                      onClick={() => setMode(entry)}
                      aria-pressed={chosenMode === entry}
                      className={`px-2.5 py-1 text-[12px] font-medium capitalize transition-colors duration-150 pointer-coarse:py-2 ${
                        chosenMode === entry
                          ? "bg-blue-50 text-blue-800"
                          : "text-ink-2 hover:bg-n-25"
                      }`}
                    >
                      {entry}
                    </button>
                  ))}
                </div>

                <button
                  type="button"
                  onClick={() => toggleViewed(file.id)}
                  aria-pressed={progress.viewed.includes(file.id)}
                  className={`btn btn--sm ${
                    progress.viewed.includes(file.id)
                      ? "btn--primary"
                      : "btn--secondary"
                  }`}
                >
                  <CheckIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
                  {progress.viewed.includes(file.id) ? "Viewed" : "Mark viewed"}
                </button>
              </div>
            </header>

            <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden">
              <DiffView
                rows={rows[file.id]}
                mode={mode}
                commentFor={commentFor}
                onComment={(key) => {
                  setCommenting(key);
                  setDraft(progress.comments[key]?.text ?? "");
                }}
                commenting={commenting}
                draft={draft}
                onDraft={setDraft}
                onSave={() => commenting && saveComment(commenting)}
                onCancel={() => {
                  setCommenting(null);
                  setDraft("");
                }}
              />
            </div>
          </div>
        </div>
      </article>

      <section className="shrink-0 border-t border-line">
        <div className="flex flex-col gap-3 py-4 lg:flex-row lg:items-center lg:justify-end">
          <div className="flex shrink-0 flex-col gap-2 sm:flex-row">
            <button
              type="button"
              onClick={onRequestChanges}
              className="btn btn--secondary"
            >
              <ChatBubbleLeftRightIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Request changes
            </button>

            <button
              type="button"
              onClick={() => setContextOpen(true)}
              className="btn btn--approve"
            >
              <CheckIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              {candidateApproved ? "View approval" : "Approve build candidate"}
            </button>
          </div>
        </div>
      </section>

      <CandidateContextDialog
        open={contextOpen}
        onClose={() => setContextOpen(false)}
        system={system}
        onContinue={onContinue}
        onRequestChanges={onRequestChanges}
      />

      {fullScreen && (
      <div
        role="dialog"
        aria-modal="true"
        aria-label={`Full diff · ${file.name}`}
        className="fixed inset-0 z-[80] flex flex-col bg-page"
      >
        <header className="flex flex-wrap items-center gap-2 border-b border-line bg-surface px-4 py-3 sm:px-5">
          <button
            type="button"
            onClick={() => setFullScreen(false)}
            className="btn btn--secondary btn--sm shrink-0"
          >
            <ArrowLeftIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            Back
          </button>
          <div className="min-w-0 flex-1">
            <p className="truncate text-[14px] leading-5 font-semibold text-ink">
              Full diff
            </p>
            <p className="truncate text-[12px] leading-4 text-ink-3">
              {files.length} changed files · {viewed} of {files.length} viewed
              {commentCount > 0 && ` · ${commentCount} comments`}
            </p>
          </div>
          <span className="hidden items-center gap-1.5 text-[11px] leading-4 text-ink-3 lg:flex">
            <span className="kbd">Esc</span> to exit
          </span>
        </header>

        <div className="flex min-h-0 flex-1">
          {/* File list — switch files without leaving full screen */}
          <aside
            aria-label="Changed files"
            className="flex w-[260px] shrink-0 flex-col border-r border-line bg-surface max-md:hidden"
          >
            <div className="flex shrink-0 items-center justify-between gap-2 border-b border-line px-3 py-2">
              <p className="text-[12px] leading-4 font-semibold text-ink">
                {files.length} files changed
              </p>
              <p className="text-[11px] leading-4 tabular-nums">
                <span className="text-success-700">+{totals.added}</span>{" "}
                <span className="text-danger-700">−{totals.removed}</span>
              </p>
            </div>
            <ul className="m-0 min-h-0 flex-1 list-none overflow-y-auto p-0">
              {files.map((entry) => {
                const isViewed = progress.viewed.includes(entry.id);
                return (
                  <li key={entry.id}>
                    <div
                      className={`flex items-center border-l-2 transition-colors duration-150 ${
                        entry.id === file.id
                          ? "border-blue-600 bg-blue-50"
                          : "border-transparent hover:bg-n-25"
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => openFile(entry.id)}
                        className="flex min-w-0 flex-1 cursor-pointer items-center gap-2 py-2 pr-1 pl-3 text-left"
                      >
                        <span
                          aria-hidden="true"
                          className={`grid h-5 w-5 shrink-0 place-items-center rounded-xs text-[10px] font-bold ${
                            entry.status === "A"
                              ? "bg-success-100 text-success-700"
                              : "bg-warning-100 text-warning-700"
                          }`}
                        >
                          {entry.status}
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-[12px] leading-4 font-medium text-ink">
                            {entry.name}
                          </span>
                          <span className="block truncate text-[11px] leading-4 text-ink-3">
                            {entry.dir}
                          </span>
                        </span>
                        <span className="shrink-0 text-[11px] tabular-nums">
                          <span className="text-success-700">
                            +{counts[entry.id].added}
                          </span>
                          {counts[entry.id].removed > 0 && (
                            <span className="text-danger-700">
                              {" "}
                              −{counts[entry.id].removed}
                            </span>
                          )}
                        </span>
                      </button>
                      <button
                        type="button"
                        onClick={() => toggleViewed(entry.id)}
                        aria-pressed={isViewed}
                        aria-label={`Mark ${entry.name} as ${
                          isViewed ? "not viewed" : "viewed"
                        }`}
                        className="shrink-0 cursor-pointer py-2 pr-3 pl-1"
                      >
                        <span
                          aria-hidden="true"
                          className={`grid h-4 w-4 place-items-center rounded-xs border transition-colors duration-150 ${
                            isViewed
                              ? "border-success-600 bg-success-600 text-white"
                              : "border-n-300 bg-surface hover:border-ink-300"
                          }`}
                        >
                          {isViewed && <CheckIcon className="h-3 w-3" {...ICON} />}
                        </span>
                      </button>
                    </div>
                  </li>
                );
              })}
            </ul>
          </aside>

          <div className="flex min-w-0 flex-1 flex-col">
            <header className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-line bg-surface px-4 py-2.5">
              <p className="min-w-0 truncate font-mono text-[12px] text-ink-2">
                <span className="text-ink-3">{file.dir}</span>
                {file.name}
                <span className="ml-2 tabular-nums">
                  <span className="text-success-700">+{counts[file.id].added}</span>{" "}
                  <span className="text-danger-700">−{counts[file.id].removed}</span>
                </span>
              </p>
              <div className="flex shrink-0 flex-wrap items-center gap-2">
                <span
                  role="group"
                  aria-label="Step through files"
                  className="flex items-center overflow-hidden rounded-ctl border border-line"
                >
                  <button
                    type="button"
                    onClick={() => openFile(files[fileIndex - 1].id)}
                    disabled={fileIndex <= 0}
                    className="icon-btn h-7 w-7 rounded-none"
                    aria-label="Previous file"
                    title="Previous file"
                  >
                    <ArrowLeftIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
                  </button>
                  <span className="border-x border-line px-2 text-[11px] leading-4 text-ink-3 tabular-nums">
                    {fileIndex + 1}/{files.length}
                  </span>
                  <button
                    type="button"
                    onClick={() => openFile(files[fileIndex + 1].id)}
                    disabled={fileIndex >= files.length - 1}
                    className="icon-btn h-7 w-7 rounded-none"
                    aria-label="Next file"
                    title="Next file"
                  >
                    <ArrowRightIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
                  </button>
                </span>
                <div
                  role="group"
                  aria-label="Diff mode"
                  className="flex overflow-hidden rounded-ctl border border-line max-md:hidden"
                >
                  {["split", "unified"].map((entry) => (
                    <button
                      key={entry}
                      type="button"
                      onClick={() => setMode(entry)}
                      aria-pressed={chosenMode === entry}
                      className={`px-2.5 py-1 text-[12px] font-medium capitalize transition-colors duration-150 ${
                        chosenMode === entry
                          ? "bg-blue-50 text-blue-800"
                          : "text-ink-2 hover:bg-n-25"
                      }`}
                    >
                      {entry}
                    </button>
                  ))}
                </div>
                <button
                  type="button"
                  onClick={() => toggleViewed(file.id)}
                  aria-pressed={progress.viewed.includes(file.id)}
                  className={`btn btn--sm ${
                    progress.viewed.includes(file.id)
                      ? "btn--primary"
                      : "btn--secondary"
                  }`}
                >
                  <CheckIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
                  {progress.viewed.includes(file.id) ? "Viewed" : "Mark viewed"}
                </button>
              </div>
            </header>
            <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden bg-surface">
              <DiffView
                rows={rows[file.id]}
                mode={mode}
                commentFor={commentFor}
                onComment={(key) => {
                  setCommenting(key);
                  setDraft(progress.comments[key]?.text ?? "");
                }}
                commenting={commenting}
                draft={draft}
                onDraft={setDraft}
                onSave={() => commenting && saveComment(commenting)}
                onCancel={() => {
                  setCommenting(null);
                  setDraft("");
                }}
              />
            </div>
          </div>
        </div>
      </div>
    )}

      {editorOpen && (
     <Suspense fallback={<EditorLoading onCancel={() => setEditorOpen(false)} />}>
       <CodeEditor
         files={files}
         activeFileId={file.id}
         onClose={() => setEditorOpen(false)}
       />
     </Suspense>
   )}
    </div>
  );
}
