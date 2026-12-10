import { useEffect, useId, useMemo, useRef } from "react";
import { PaperClipIcon, CheckIcon, ChevronRightIcon, XMarkIcon } from "@heroicons/react/24/outline";
import { useGetReviewNotesQuery, useGetReviewAnswersQuery } from "../../features/context/contextApi";
import { applyReviewAnswers, isReviewQuestion, reviewCounts } from "./Lifecycle/reviewNoteAnswers";
import { Spinner } from "../../util/Loader";

export default function ConversationReviewNotes({ systemId, artifact, selected, onToggle, onAnswered, onViewAnswer, disabled, openTarget, watching, refreshKey }) {
  const { currentData: savedGroups, isFetching, isError, refetch } = useGetReviewNotesQuery(
    { systemId, artifactId: artifact.artifact_id, kind: artifact.kind ?? "requirement_baseline" },
    { skip: artifact.groups !== undefined || artifact.loading || !artifact.artifact_id },
  );
  const { currentData: answers, isLoading: checkingAnswers, isError: answersError, refetch: refreshAnswers } = useGetReviewAnswersQuery(
    { systemId, artifactId: artifact.artifact_id },
    { skip: !artifact.artifact_id, pollingInterval: watching ? 1800 : 0, refetchOnMountOrArgChange: true },
  );
  useEffect(() => {
    if (refreshKey && artifact.artifact_id) void refreshAnswers();
  }, [refreshKey, artifact.artifact_id, refreshAnswers]);
  const rawGroups = artifact.loading ? undefined : artifact.groups ?? savedGroups;
  const groups = useMemo(() => answers ? applyReviewAnswers(rawGroups, answers) : rawGroups, [rawGroups, answers]);
  useEffect(() => {
    if (!groups || !onAnswered) return;
    for (const note of selected) {
      const current = groups.flatMap((group) => group.notes).find((item) => item.id === note.id);
      if (current?.answer && current.answer.id !== note.answer?.id) onAnswered(note.id);
    }
  }, [groups, selected, onAnswered]);
  const openGroups = groups?.map((group) => ({ ...group, notes: group.notes.filter((note) => !note.answer) })).filter((group) => group.notes.length);
  const answered = groups?.flatMap((group) => group.notes.filter((note) => note.answer)) ?? [];
  const answeredPanel = useRef(null);
  const loading = artifact.loading || isFetching;
  const failed = artifact.groups === undefined && isError;
  const panel = useRef(null);
  const sections = useRef(new Map());
  const detailGroup = useId();
  useEffect(() => {
    if (!openTarget || openTarget.artifactId !== artifact.artifact_id || !groups || loading) return;
    panel.current.open = true;
    const frame = requestAnimationFrame(() => {
      const section = openTarget.group === "answered" ? answeredPanel.current : sections.current.get(openTarget.group);
      if (section === answeredPanel.current && section) section.open = true;
      section?.querySelector("button, summary")?.focus({ preventScroll: true });
      section?.scrollIntoView({ block: "nearest" });
    });
    return () => cancelAnimationFrame(frame);
  }, [openTarget, artifact.artifact_id, groups, loading]);
  const count = reviewCounts(groups);
  return <details ref={panel} className="shrink-0 border-b border-line bg-n-25">
    <summary className="cursor-pointer px-4 py-2 text-[13px] font-medium text-ink"
      title={`${artifact.title ?? "Requirements"} · Version ${artifact.revision ?? "…"}`}>
      Review questions {groups && !checkingAnswers && <span className="ml-1 text-[12px] tabular-nums text-ink-3">{answersError
        ? `· ${count.open + count.answered + count.notes} items`
        : `· ${count.open} open · ${count.answered} answered${count.notes ? ` · ${count.notes} ${count.notes === 1 ? "note" : "notes"}` : ""}`}</span>}
    </summary>
    <div className="max-h-[min(24dvh,124px)] overflow-y-auto overscroll-contain px-4 pb-1">
      {artifact.draft && <p className="text-[12px] leading-5 text-ink-3">Working draft</p>}
      {loading && !groups && <p className="flex items-center gap-2 text-[13px] text-ink-2" role="status"><Spinner size={14} /> Loading items…</p>}
      {failed && <p className="text-[13px] text-danger-700" role="alert">Could not load review items. <button type="button" className="link" onClick={refetch}>Retry</button></p>}
      {checkingAnswers && <p role="status" className="text-[12px] text-ink-3">Checking saved answers…</p>}
      {answersError && <p role="status" className="text-[12px] text-ink-3">Saved answers unavailable. <button type="button" className="link" onClick={refreshAnswers}>Retry</button></p>}
      {!loading && !failed && groups && !openGroups?.length && !answered.length && <p className="text-[13px] text-ink-3">{artifact.kind && artifact.kind !== "requirement_baseline" ? "No review items recorded for this version." : "No open questions or assumptions recorded."}</p>}
      {openGroups?.map((group) => <section key={group.title} ref={(node) => { if (node) sections.current.set(group.title, node); else sections.current.delete(group.title); }} className="not-first:mt-1">
        {(openGroups.length > 1 || group.title !== "Open questions") && <h3 className="text-[12px] font-semibold text-ink-2">{group.title}{group.title === "Requirement notes" && artifact.revision ? ` · Version ${artifact.revision}` : ""}</h3>}
        <ul className="divide-y divide-line">
          {group.notes.map((note) => {
            const attached = selected.some((item) => item.id === note.id);
            const Icon = attached ? CheckIcon : PaperClipIcon;
            const canAnswer = isReviewQuestion(note);
            return <li key={note.id} className={`flex items-start gap-1 rounded-ctl ${attached ? "bg-blue-50" : ""}`}>
              <details className="group min-w-0 flex-1" name={detailGroup}>
                <summary className="flex min-h-9 cursor-pointer list-none items-start gap-1.5 py-2 text-[13px] leading-5 text-ink-2 [&::-webkit-details-marker]:hidden">
                  <ChevronRightIcon className="mt-1 h-3 w-3 shrink-0 group-open:rotate-90" aria-hidden="true" />
                  <span className="min-w-0 truncate group-open:overflow-visible group-open:whitespace-pre-wrap group-open:[overflow-wrap:anywhere]">{note.text}</span>
                </summary>
              </details>
              <button type="button" aria-pressed={attached} aria-label={`${attached ? "Remove" : canAnswer ? "Answer" : "Attach"} ${note.label.toLowerCase()}`}
                title={attached ? "Remove from reply" : "Attach to reply"} disabled={disabled || checkingAnswers}
                onClick={() => onToggle({ ...note, artifactId: artifact.artifact_id, revision: artifact.revision, draft: Boolean(artifact.draft), artifactTitle: artifact.title ?? "Requirements" })}
                className={canAnswer ? "link min-h-9 shrink-0 px-2 text-xs" : "icon-btn shrink-0 text-primary-ink"}>
                {canAnswer ? (attached ? "Attached" : "Answer") : <Icon className="h-4 w-4" aria-hidden="true" />}
              </button>
            </li>;
          })}
        </ul>
      </section>)}
      {answered.length > 0 && <details ref={answeredPanel} className="mt-3 border-t border-line pt-3">
        <summary className="cursor-pointer text-[13px] font-semibold text-success-700">Answered ({answered.length})</summary>
        <ul className="mt-2 divide-y divide-line">
          {answered.map((note) => <li key={note.id} className="py-3 text-[13px] leading-5">
            <details className="group">
              <summary className="cursor-pointer text-ink"><span className="inline-block max-w-full align-top line-clamp-2 break-words group-open:line-clamp-none">{note.text}</span></summary>
              <p className="mt-2 whitespace-pre-wrap break-words text-ink-2">{note.answer.text}</p>
              <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1">
                {onViewAnswer && note.answer.conversationId && <button type="button" className="link text-xs"
                  onClick={() => onViewAnswer(note.answer)}>View in conversation</button>}
                <button type="button" className="link text-xs" disabled={disabled || checkingAnswers}
                  onClick={() => onToggle({ ...note, artifactId: artifact.artifact_id, revision: artifact.revision, draft: Boolean(artifact.draft), artifactTitle: artifact.title ?? "Requirements" })}>Update answer</button>
              </div>
            </details>
          </li>)}
        </ul>
      </details>}
    </div>
  </details>;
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
