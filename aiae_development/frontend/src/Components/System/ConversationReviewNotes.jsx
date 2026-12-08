import { useEffect, useMemo, useRef } from "react";
import { PaperClipIcon, CheckIcon, XMarkIcon } from "@heroicons/react/24/outline";
import { useGetReviewNotesQuery, useGetReviewAnswersQuery } from "../../features/context/contextApi";
import { applyReviewAnswers } from "./Lifecycle/reviewNoteAnswers";
import { Spinner } from "../../util/Loader";

export default function ConversationReviewNotes({ systemId, artifact, selected, onToggle, disabled, openTarget, watching, refreshKey }) {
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
  const { title: sourceTitle, kind: sourceKind, revision: sourceRevision, draft: sourceDraft } = artifact;
  const groups = useMemo(() => applyReviewAnswers(rawGroups, answers ?? [], {
    title: sourceTitle, kind: sourceKind, revision: sourceRevision, draft: sourceDraft,
  }), [rawGroups, answers, sourceTitle, sourceKind, sourceRevision, sourceDraft]);
  const openGroups = groups?.map((group) => ({ ...group, notes: group.notes.filter((note) => !note.answer) })).filter((group) => group.notes.length);
  const answered = groups?.flatMap((group) => group.notes.filter((note) => note.answer)) ?? [];
  const answeredPanel = useRef(null);
  const loading = artifact.loading || isFetching;
  const failed = artifact.groups === undefined && isError;
  const panel = useRef(null);
  const sections = useRef(new Map());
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
  const count = openGroups?.reduce((total, group) => total + group.notes.length, 0);
  return <details ref={panel} className="shrink-0 border-b border-line bg-n-25">
    <summary className="cursor-pointer px-4 py-3 text-[13px] font-medium text-ink">
      {artifact.kind && artifact.kind !== "requirement_baseline" ? "Questions & review items" : "Questions & assumptions"} {count != null && <span className="ml-1 text-[12px] tabular-nums text-ink-3">({count} open{answered.length > 0 ? ` · ${answered.length} answered` : ""})</span>}
    </summary>
    <div className="max-h-64 overflow-y-auto px-4 pb-3">
      <p className="mb-2 text-[12px] leading-5 text-ink-3">{artifact.title ?? "Requirements"} · Select items to attach, then answer below. {artifact.draft ? "Working draft" : "Version"} {artifact.revision ?? "…"}.</p>
      {loading && !groups && <p className="flex items-center gap-2 text-[13px] text-ink-2" role="status"><Spinner size={14} /> Loading items…</p>}
      {failed && <p className="text-[13px] text-danger-700" role="alert">Could not load review items. <button type="button" className="link" onClick={refetch}>Retry</button></p>}
      {checkingAnswers && <p role="status" className="text-[12px] text-ink-3">Checking saved answers…</p>}
      {answersError && <p role="alert" className="text-[12px] text-danger-700">Could not check saved answers. <button type="button" className="link" onClick={refreshAnswers}>Retry</button></p>}
      {!loading && !failed && count === 0 && answered.length === 0 && <p className="text-[13px] text-ink-3">{artifact.kind && artifact.kind !== "requirement_baseline" ? "No review items recorded for this version." : "No open questions or assumptions recorded."}</p>}
      {openGroups?.map((group) => <section key={group.title} ref={(node) => { if (node) sections.current.set(group.title, node); else sections.current.delete(group.title); }} className="mt-3 first:mt-0">
        <h3 className="text-[12px] font-semibold text-ink-2">{group.title} <span className="font-normal tabular-nums">({group.notes.length})</span></h3>
        <ul className="mt-1 divide-y divide-line">
          {group.notes.map((note) => {
            const attached = selected.some((item) => item.id === note.id);
            const Icon = attached ? CheckIcon : PaperClipIcon;
            return <li key={note.id}>
              <button type="button" aria-pressed={attached} aria-label={`${attached ? "Remove" : "Attach"} ${note.label.toLowerCase()}`}
                disabled={disabled || checkingAnswers || answersError} onClick={() => onToggle({ ...note, artifactId: artifact.artifact_id, revision: artifact.revision, draft: Boolean(artifact.draft), artifactTitle: artifact.title ?? "Requirements" })}
                className={`flex w-full items-start gap-3 px-2 py-3 text-left text-[13px] leading-5 transition-colors disabled:opacity-50 ${attached ? "bg-blue-50 text-ink" : "text-ink-2 hover:bg-surface"}`}>
                <span className="min-w-0 flex-1 whitespace-pre-wrap break-words">{note.text}</span>
                <Icon className="mt-0.5 h-4 w-4 shrink-0 text-primary-ink" aria-hidden="true" />
              </button>
            </li>;
          })}
        </ul>
      </section>)}
      {answered.length > 0 && <details ref={answeredPanel} className="mt-3 border-t border-line pt-3">
        <summary className="cursor-pointer text-[13px] font-semibold text-success-700">Answered ({answered.length})</summary>
        <ul className="mt-2 divide-y divide-line">
          {answered.map((note) => <li key={note.id} className="py-3 text-[13px] leading-5">
            <p className="flex items-center gap-2 text-[12px] font-medium text-success-700"><CheckIcon className="h-4 w-4" aria-hidden="true" />{note.label} · Answered</p>
            <p className="mt-1 whitespace-pre-wrap break-words text-ink">{note.text}</p>
            <p className="mt-2 whitespace-pre-wrap break-words text-ink-2"><span className="font-medium">Answer:</span> {note.answer.text}</p>
            <button type="button" className="link mt-2 text-[12px]" disabled={disabled || checkingAnswers || answersError}
              onClick={() => onToggle({ ...note, artifactId: artifact.artifact_id, revision: artifact.revision, draft: Boolean(artifact.draft), artifactTitle: artifact.title ?? "Requirements" })}>Update answer</button>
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
