import { useEffect, useId, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { PaperClipIcon, ChevronRightIcon, XMarkIcon } from "@heroicons/react/24/outline";
import { isReviewQuestion, suggestedReviewAnswer, unresolved } from "../Lifecycle/Shared/reviewNoteAnswers.js";
import { lifecycleViews } from "../Lifecycle/Shared/stages.js";
import { Spinner } from "../../../util/Loader.jsx";


function questionStatus(jobs, active) {
  const saving = new Set();
  let result = null;
  const suggestions = new Map();
  const errors = [];
  for (const job of jobs) {
    if (job.intent === "suggest") {
      const status = job === active ? "Preparing a suggestion…" : "Suggestion queued";
      suggestions.set(job.noteIds[0], { ...job, status });
    } else if (job.pending) {
      for (const id of job.noteIds) saving.add(id);
    } else if (job.saved) {
      result = job;
      for (const id of job.noteIds) suggestions.delete(id);
    } else if (job.error) errors.push(job);
  }
  return { saving, result, suggestions, errors };
}

function suggestionFor(request, note, used) {
  if (!request?.body) return null;
  if (used[note.id] === request.key) return { used: true };
  const text = suggestedReviewAnswer(request.body, note.text);
  if (!text || text.length > 2000 || unresolved.test(text)) return { unavailable: true };
  return { text, reason: request.body.match(/^Reason: (.+)$/m)?.[1] };
}

function QuestionStatus({ draft, saving, request, suggestion }) {
  const status = saving ? "Saving…" : request?.pending ? request.status
    : request?.error ? "Suggestion failed" : draft?.trim() ? (unresolved.test(draft.trim()) ? "Needs a decision" : "Draft ready")
    : suggestion?.text ? "Suggestion ready" : suggestion?.unavailable ? "Try again" : null;
  return status && <span className="mt-1 block text-xs text-primary-ink">{status}</span>;
}

export default function ConversationReviewNotes({
  systemId, artifact, review, openTarget, visible, busy, disabled, selectedNotes,
  onToggleNote, onViewAnswer, onSubmit, jobs, active, changeStatus,
}) {
  const notes = useMemo(() => review.groups?.flatMap((group) => group.notes) ?? [], [review.groups]);
  const open = useMemo(() => notes.filter((note) => isReviewQuestion(note) && !note.answer), [notes]);
  const answered = notes.filter((note) => isReviewQuestion(note) && note.answer);
  const reference = notes.filter((note) => !isReviewQuestion(note));
  const [selectedId, setSelectedId] = useState(null);
  const [drafts, setDrafts] = useState({});
  const [success, setSuccess] = useState(false);
  const [editing, setEditing] = useState(null);
  const [used, setUsed] = useState({});
  const heading = useRef(null);
  const listId = useId();
  const answerId = useId();
  const [handled, setHandled] = useState(null);
  const openedTarget = useRef(null);
  const artifactHref = Object.entries(lifecycleViews).find(([, view]) => view.kind === artifact.kind)?.[0];
  const label = artifact.title ?? "Business requirements";
  const copy = artifact.kind === "context_package" ? {
    heading: "Open decisions",
    empty: "No open decisions for this version.",
    answered: "Requirements use the approved Context package. Review and approve any changes to include them.",
  } : {
    heading: "Open questions",
    empty: "No open questions for this version.",
    answered: "Later stages use these answers when generating new versions. Saved versions stay unchanged.",
  };
  const version = artifact.revision == null ? "" : artifact.draft
    ? `Working draft · Based on version ${artifact.revision}` : `Version ${artifact.revision}`;
  const sourceLabel = [label, version].filter(Boolean).join(" · ");
  const source = artifactHref && artifact.revision && !artifact.draft
    ? `/systems/${systemId}/${artifactHref}?version=${artifact.revision}`
    : null;

  useEffect(() => {
    if (!visible || !openTarget || openedTarget.current === openTarget || review.loading) return;
    const frame = requestAnimationFrame(() => {
      openedTarget.current = openTarget;
      heading.current?.focus({ preventScroll: true });
      if (openTarget.noteId) {
        setSelectedId(openTarget.noteId);
        if (answered.some((note) => note.id === openTarget.noteId)) setEditing(openTarget.noteId);
      }
    });
    return () => cancelAnimationFrame(frame);
  }, [openTarget, visible, review.loading, answered]);
  const { result, saving, suggestions, errors } = questionStatus(jobs, active);
  const openRows = open.filter((note) => !result?.noteIds.includes(note.id));
  const filled = openRows.filter((note) => drafts[note.id]?.trim());
  const ready = filled.filter((note) => !saving.has(note.id));
  const blocked = disabled || busy || review.error || review.loading;

  // A reply can arrive while the reviewer is typing in another question.
  // Only advance the selection if the saved form is still the active one.
  if (result && handled !== result.key) {
    setHandled(result.key);
    setSuccess(true);
    setDrafts(Object.fromEntries(Object.entries(drafts).filter(([id]) => !result.noteIds.includes(id))));
    if (result.noteIds.includes(selectedId)) {
      setSelectedId(openRows[0]?.id ?? null);
      setEditing(null);
    }
  }

  const select = (note, update = false) => {
    setSuccess(false);
    setSelectedId((id) => !update && id === note.id ? null : note.id);
    setEditing(update ? note.id : null);
  };
  const bound = (note) => ({
    ...note, artifactId: artifact.artifact_id, revision: artifact.revision,
    draft: Boolean(artifact.draft), artifactTitle: label,
  });
  const submit = (rows) => {
    if (blocked || !rows.length) return;
    setSuccess(false);
    onSubmit(rows.map((note) => ({ note: bound(note), text: drafts[note.id] })), "answer");
    const next = openRows.find((note) => !saving.has(note.id) && !rows.includes(note));
    if (next && !editing && rows.some((note) => note.id === selectedId)) {
      setSelectedId(next.id);
      document.getElementById(`${listId}-${next.id}`)?.focus();
    }
  };

  const form = (note, request = suggestions.get(note.id), suggestion = suggestionFor(request, note, used)) => {
    const locked = blocked || saving.has(note.id);
    const draft = drafts[note.id] ?? note.answer?.text ?? "";
    const invalid = unresolved.test(draft.trim());
    return <div className="space-y-3 pb-4 pl-5">
      <div>
        <label htmlFor={answerId} className="mb-1.5 block text-xs font-medium text-ink">Your answer</label>
        <textarea id={answerId} rows={3} maxLength={2000} value={draft}
          onChange={(event) => setDrafts((current) => ({ ...current, [note.id]: event.target.value }))}
          placeholder="Enter the decision for this question"
          disabled={disabled || saving.has(note.id) || review.error} aria-invalid={invalid}
          className="block w-full resize-y rounded-ctl border border-line-input bg-surface px-3 py-2 text-ui leading-5 text-ink focus-visible:outline-2 focus-visible:outline-primary disabled:opacity-60" />
      </div>
      {invalid && <p className="text-xs text-danger-700">Enter a decision or leave this question blank.</p>}
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className="link min-h-8 text-ui" disabled={locked || request?.pending}
          onClick={() => onSubmit([{ note: bound(note), text: "" }], "suggest")}>{suggestion?.unavailable ? "Ask AIAE again" : "Ask AIAE"}</button>
        {suggestion?.text && <button type="button" className="btn btn--primary btn--sm" disabled={locked} onClick={() => {
          setDrafts((current) => ({ ...current, [note.id]: suggestion.text }));
          setUsed((current) => ({ ...current, [note.id]: request.key }));
          document.getElementById(answerId)?.focus();
        }}>Use suggestion</button>}
        {note.answer && <button type="button" className="btn btn--primary btn--sm"
          disabled={locked || !draft.trim() || invalid || draft.trim() === note.answer.text}
          onClick={() => submit([note])}>Save update</button>}
      </div>
      {saving.has(note.id) && <p role="status" className="text-xs text-ink-2">Saving your answer and checking related changes…</p>}
      {request?.pending &&
        <p role="status" className="flex items-center gap-2 text-xs text-ink-2"><Spinner size={13} />{request.status}</p>}
      {request?.error && <p role="alert" className="text-xs text-danger-700">{request.error}</p>}
      {suggestion?.used && <p role="status" className="text-xs text-ink-2">
        Suggestion added. Review it before saving.
      </p>}
      {suggestion?.text && <div className="rounded-ctl border border-line bg-n-25 p-3 text-ui">
        <p className="text-xs font-semibold text-ink-2">Suggested answer</p>
        <p className="mt-1 break-words text-ink">{suggestion.text}</p>
        {suggestion.reason && <p className="mt-1 text-xs text-ink-2">{suggestion.reason}</p>}
      </div>}
      {suggestion?.unavailable && <p role="status" className="text-xs text-ink-2">
        No editable suggestion was returned. Ask again or enter your answer.
      </p>}
    </div>;
  };

  return <>
  <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 pb-5">
    <header className="py-4">
      <h2 ref={heading} id={listId} tabIndex={-1} className="type-section-title">{copy.heading}</h2>
      {source ? <Link className="link mt-1 inline-block text-xs" to={source}>{sourceLabel}</Link>
        : <p className="mt-1 text-xs text-ink-2">{sourceLabel}</p>}
    </header>
    {review.loading && <p role="status" className="flex items-center gap-2 py-3 text-ui text-ink-2"><Spinner size={14} /> Loading questions…</p>}
    {review.error && <p role="alert" className="mb-3 text-ui text-danger-700">
      Could not check the saved questions and answers. <button type="button" className="link" onClick={review.retry}>Retry</button>
    </p>}
    {disabled && !review.loading && <p className="mb-3 text-xs text-ink-2">Only the assigned section reviewer can send an answer.</p>}
    {success && result?.saved && <p role="status" className="mb-2 text-ui text-success-700">
      {result.noteIds.length > 1 ? "Answers saved." : openRows.length ? "Answer saved. Next question is ready." : "Answer saved."}
    </p>}
    {success && result?.saved && result.body && !/^Answers? saved\.$/.test(result.body) &&
      <p className="mb-2 text-ui text-ink-2">{result.body.replace(/^Answers? saved\.\s*/, "")}</p>}
    {changeStatus}
    {!review.loading && !review.error && !openRows.length && <p className="border-t border-line py-5 text-ui text-ink-2">
      {copy.empty}
    </p>}
    <ul className="divide-y divide-line border-b border-line">
      {openRows.map((note) => {
        const expanded = note.id === selectedId;
        const request = suggestions.get(note.id);
        const suggestion = suggestionFor(request, note, used);
        const id = `${listId}-${note.id}`;
        return <li key={note.id}>
          <button type="button" id={id} aria-expanded={expanded} aria-controls={`${id}-answer`}
            onClick={() => select(note)}
            className="flex w-full items-start gap-2 py-3 text-left text-ui leading-5 text-ink hover:text-primary focus-visible:outline-2 focus-visible:outline-primary">
            <ChevronRightIcon aria-hidden="true" className={`mt-1 size-3 shrink-0 text-ink-2 ${expanded ? "rotate-90" : ""}`} />
            <span className="min-w-0">
              <span className={`[overflow-wrap:anywhere] ${expanded ? "block whitespace-pre-wrap font-semibold" : "line-clamp-2"}`}>{note.text}</span>
              {!expanded && <QuestionStatus draft={drafts[note.id]} saving={saving.has(note.id)}
                request={request} suggestion={suggestion} />}
            </span>
          </button>
          <div id={`${id}-answer`} hidden={!expanded}>{expanded && form(note, request, suggestion)}</div>
        </li>;
      })}
    </ul>
    {answered.length > 0 && <details className="mt-3" open={openTarget?.group === "answered" ? true : undefined}>
      <summary className="cursor-pointer py-2 text-ui font-medium text-ink">Answered ({answered.length})</summary>
      <p className="pb-2 text-xs leading-5 text-ink-2">{copy.answered}</p>
      <ul className="divide-y divide-line">
        {answered.map((note) => <li key={note.id} className="space-y-2 py-3 text-ui">
          <p className="whitespace-pre-wrap break-words font-medium text-ink">{note.text}</p>
          <p className="whitespace-pre-wrap break-words text-ink-2">{note.answer.text}</p>
          <div className="flex flex-wrap gap-3">
            {note.answer.conversationId && onViewAnswer && <button type="button" className="link text-xs" onClick={() => onViewAnswer(note.answer)}>View in chat</button>}
            <button type="button" className="link text-xs" disabled={disabled || saving.has(note.id)} onClick={() => select(note, true)}>Update answer</button>
          </div>
          {editing === note.id && form(note)}
        </li>)}
      </ul>
    </details>}
    {reference.length > 0 && <details className="mt-2" open={openTarget?.group && !["answered", "Open questions", "Open decisions"].includes(openTarget.group) ? true : undefined}>
      <summary className="cursor-pointer py-2 text-ui font-medium text-ink">Notes ({reference.length})</summary>
      <ul className="divide-y divide-line">
        {reference.map((note) => <li key={note.id} className="py-3 text-ui">
          <p className="whitespace-pre-wrap break-words text-ink-2">{note.text}</p>
          {onToggleNote && <button type="button" className="link mt-1 text-xs" disabled={disabled || busy}
            onClick={() => onToggleNote(bound(note))}>{selectedNotes.some((item) => item.id === note.id) ? "Remove from message" : "Attach to message"}</button>}
        </li>)}
      </ul>
    </details>}
  </div>
  {errors.map((job) => <p role="alert" key={job.key} className="px-4 py-2 text-xs text-danger-700">{job.error}</p>)}
  {openRows.length > 0 && !disabled && <footer className="shrink-0 border-t border-line bg-surface px-4 py-3">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <span className="text-xs text-ink-2" role="status">{filled.length} of {openRows.length} filled</span>
      <button type="button" className="btn btn--primary btn--sm" onClick={() => submit(ready)}
        disabled={blocked || !ready.length || ready.some((note) => unresolved.test(drafts[note.id].trim()))}>
        {saving.size && !ready.length ? <><Spinner size={13} />Saving…</> : openRows.length === 1 ? "Submit answer" : "Submit answers"}
      </button>
    </div>
    {openRows.length > 1 && <p className="mt-2 text-xs text-ink-2">Questions left blank stay open.</p>}
  </footer>}
  </>;
}

export function ReviewNoteAttachments({ notes, onRemove, disabled }) {
  if (!notes.length) return null;
  return <ul aria-label="Attached review notes" className="mb-2 max-h-40 space-y-2 overflow-y-auto">
    {notes.map((note) => <li key={note.id} className="flex items-start gap-2 rounded-ctl border border-line bg-surface px-3 py-2">
      <PaperClipIcon className="mt-0.5 h-4 w-4 shrink-0 text-primary-ink" aria-hidden="true" />
      <div className="min-w-0 flex-1">
        <p className="text-[11px] text-ink-3">{note.label} · {note.artifactTitle ?? "Requirements"} · {note.draft ? "Working draft" : "Version"} {note.revision}</p>
        <p className="line-clamp-2 break-words text-[13px] leading-5 text-ink" title={note.text}>{note.text}</p>
      </div>
      <button type="button" className="icon-btn shrink-0" aria-label={`Remove ${note.label.toLowerCase()} attachment`} disabled={disabled} onClick={() => onRemove(note.id)}>
        <XMarkIcon className="h-4 w-4" aria-hidden="true" />
      </button>
    </li>)}
  </ul>;
}
