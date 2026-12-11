import { useEffect, useId, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { PaperClipIcon, ChevronRightIcon, XMarkIcon } from "@heroicons/react/24/outline";
import { isReviewQuestion, suggestedReviewAnswer } from "./Lifecycle/reviewNoteAnswers";
import { lifecycleViews } from "./Lifecycle/stages";
import { Spinner } from "../../util/Loader";

export default function ConversationReviewNotes({
  systemId, artifact, review, openTarget, visible, busy, disabled, lockedByRequest, selectedNotes,
  onToggleNote, onViewAnswer, onSubmit, result, changeStatus,
}) {
  const notes = useMemo(() => review.groups?.flatMap((group) => group.notes) ?? [], [review.groups]);
  const open = useMemo(() => notes.filter((note) => isReviewQuestion(note) && !note.answer), [notes]);
  const answered = notes.filter((note) => isReviewQuestion(note) && note.answer);
  const reference = notes.filter((note) => !isReviewQuestion(note));
  const [selectedId, setSelectedId] = useState(null);
  const [drafts, setDrafts] = useState({});
  const [success, setSuccess] = useState(false);
  const [editing, setEditing] = useState(null);
  const [usedSuggestion, setUsedSuggestion] = useState(null);
  const heading = useRef(null);
  const listId = useId();
  const answerId = useId();
  const handled = useRef(null);
  const artifactHref = Object.entries(lifecycleViews).find(([, view]) => view.kind === artifact.kind)?.[0];
  const label = artifact.title ?? "Business requirements";
  const version = artifact.revision == null ? "" : artifact.draft
    ? `Working draft · Based on version ${artifact.revision}` : `Version ${artifact.revision}`;
  const sourceLabel = [label, version].filter(Boolean).join(" · ");
  const source = artifactHref && artifact.revision && !artifact.draft
    ? `/systems/${systemId}/${artifactHref}?version=${artifact.revision}`
    : null;

  useEffect(() => {
    if (visible && openTarget) heading.current?.focus({ preventScroll: true });
  }, [openTarget, visible]);
  useEffect(() => {
    if (!result?.saved || handled.current === result.runId) return;
    const frame = requestAnimationFrame(() => {
      handled.current = result.runId;
      const next = open.find((note) => note.id !== result.noteId);
      setSelectedId(next?.id ?? null);
      setEditing(null);
      setSuccess(true);
      setDrafts((current) => {
        const fresh = { ...current };
        delete fresh[result.noteId];
        return fresh;
      });
      document.getElementById(next ? `${listId}-${next.id}` : listId)?.focus();
    });
    return () => cancelAnimationFrame(frame);
  }, [open, result, listId]);

  const select = (note, update = false) => {
    setSuccess(false);
    setSelectedId((id) => !update && id === note.id ? null : note.id);
    setEditing(update ? note.id : null);
  };
  const bound = (note) => ({
    ...note, artifactId: artifact.artifact_id, revision: artifact.revision,
    draft: Boolean(artifact.draft), artifactTitle: label,
  });
  const openRows = result?.saved ? open.filter((note) => note.id !== result.noteId) : open;

  const form = (note) => {
    const active = result?.noteId === note.id && !result.saved;
    const suggestion = active && result.intent === "suggest" ? suggestedReviewAnswer(result.body, note.text) : "";
    const draft = drafts[note.id] ?? note.answer?.text ?? "";
    return <form onSubmit={(event) => {
      event.preventDefault();
      if (!busy && !disabled && !review.error && draft.trim()) onSubmit(bound(note), "answer", draft);
    }} className="space-y-3 pb-4 pl-5">
      <div>
        <label htmlFor={answerId} className="mb-1.5 block text-xs font-medium text-ink">Your answer</label>
        <textarea id={answerId} rows={3} maxLength={2000} value={draft}
          onChange={(event) => setDrafts((current) => ({ ...current, [note.id]: event.target.value }))}
          placeholder="Enter the decision for this question"
          disabled={disabled || busy || review.error}
          className="block w-full resize-y rounded-ctl border border-line-input bg-surface px-3 py-2 text-ui leading-5 text-ink focus-visible:outline-2 focus-visible:outline-primary disabled:opacity-60" />
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className="btn btn--primary btn--sm" disabled={disabled || busy || review.error || !draft.trim()}>
          Save answer
        </button>
        <button type="button" className="link min-h-8 text-ui" disabled={disabled || busy || review.error}
          onClick={() => onSubmit(bound(note), "suggest", "")}>Ask AIAE</button>
      </div>
      {active && result.pending && <p role="status" className="flex items-center gap-2 text-xs text-ink-2">
        <Spinner size={13} />{result.intent === "answer" ? "Saving answer…" : "Preparing a suggestion…"}
      </p>}
      {active && result.error && <p role="alert" className="text-xs text-danger-700">{result.error}</p>}
      {suggestion && usedSuggestion === result.runId && <p role="status" className="text-xs text-ink-2">
        Suggestion added. Review it before saving.
      </p>}
      {suggestion && usedSuggestion !== result.runId && <div className="rounded-ctl border border-line bg-n-25 p-3 text-ui">
        <p className="text-xs font-semibold text-ink-2">Suggested answer</p>
        <p className="mt-1 break-words text-ink">{suggestion}</p>
        <button type="button" className="link mt-2 min-h-8 text-xs" disabled={disabled || busy} onClick={() => {
          setDrafts((current) => ({ ...current, [note.id]: suggestion }));
          setUsedSuggestion(result.runId);
          document.getElementById(answerId)?.focus();
        }}>Use suggestion</button>
      </div>}
      {active && result.intent === "suggest" && !result.pending && !result.error && !suggestion && result.body &&
        <p className="whitespace-pre-wrap break-words text-ui text-ink-2">{result.body}</p>}
    </form>;
  };

  return <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 pb-5">
    <header className="py-4">
      <h2 ref={heading} id={listId} tabIndex={-1} className="type-section-title">Open questions</h2>
      {source ? <Link className="link mt-1 inline-block text-xs" to={source}>{sourceLabel}</Link>
        : <p className="mt-1 text-xs text-ink-2">{sourceLabel}</p>}
    </header>
    {review.loading && <p role="status" className="flex items-center gap-2 py-3 text-ui text-ink-2"><Spinner size={14} /> Loading questions…</p>}
    {review.error && <p role="alert" className="mb-3 text-ui text-danger-700">
      Could not check the saved questions and answers. <button type="button" className="link" onClick={review.retry}>Retry</button>
    </p>}
    {disabled && !review.loading && <p className="mb-3 text-xs text-ink-2">{lockedByRequest
      ? "Finish or close the change request before saving an answer."
      : "Only the assigned section reviewer can send an answer."}</p>}
    {success && <p role="status" className="mb-2 text-ui text-success-700">
      {openRows.length ? "Answer saved. Next question is ready." : "Answer saved."}
    </p>}
    {result?.saved && result.body && !result.changeRunId && result.body !== "Answer saved." &&
      <p className="mb-2 text-ui text-ink-2">{result.body.replace(/^Answer saved\.\s*/, "")}</p>}
    {changeStatus}
    {!review.loading && !review.error && !openRows.length && <p className="border-t border-line py-5 text-ui text-ink-2">No open questions for this version.</p>}
    <ul className="divide-y divide-line border-b border-line">
      {openRows.map((note) => {
        const expanded = note.id === selectedId;
        const id = `${listId}-${note.id}`;
        return <li key={note.id}>
          <button type="button" id={id} aria-expanded={expanded} aria-controls={`${id}-answer`}
            onClick={() => select(note)}
            className="flex w-full items-start gap-2 py-3 text-left text-ui leading-5 text-ink hover:text-primary focus-visible:outline-2 focus-visible:outline-primary">
            <ChevronRightIcon aria-hidden="true" className={`mt-1 size-3 shrink-0 text-ink-2 ${expanded ? "rotate-90" : ""}`} />
            <span className="min-w-0">
              <span className={`[overflow-wrap:anywhere] ${expanded ? "block whitespace-pre-wrap font-semibold" : "line-clamp-2"}`}>{note.text}</span>
            </span>
          </button>
          <div id={`${id}-answer`} hidden={!expanded}>{expanded && form(note)}</div>
        </li>;
      })}
    </ul>
    {answered.length > 0 && <details className="mt-3" open={openTarget?.group === "answered" ? true : undefined}>
      <summary className="cursor-pointer py-2 text-ui font-medium text-ink">Answered ({answered.length})</summary>
      <p className="pb-2 text-xs leading-5 text-ink-2">Later stages use these answers when generating new versions. Saved versions stay unchanged.</p>
      <ul className="divide-y divide-line">
        {answered.map((note) => <li key={note.id} className="space-y-2 py-3 text-ui">
          <p className="whitespace-pre-wrap break-words font-medium text-ink">{note.text}</p>
          <p className="whitespace-pre-wrap break-words text-ink-2">{note.answer.text}</p>
          <div className="flex flex-wrap gap-3">
            {note.answer.conversationId && onViewAnswer && <button type="button" className="link text-xs" onClick={() => onViewAnswer(note.answer)}>View in chat</button>}
            <button type="button" className="link text-xs" disabled={disabled || busy} onClick={() => select(note, true)}>Update answer</button>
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
  </div>;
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
