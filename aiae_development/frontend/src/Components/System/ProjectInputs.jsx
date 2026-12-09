import { useCallback, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRightIcon, ArrowUpTrayIcon, DocumentTextIcon } from "@heroicons/react/24/outline";
import PageHeader from "../Layout/PageHeader";
import { isUsable } from "../../util/intake";
import { IntakeStatus } from "./Intake/SourceIntake";
import ProjectFileUpload from "./ProjectFileUpload";

import { groupInputFiles, inputGroups } from "./Intake/inputGroups";

function InputGroup({ group, system, files, onOpenFile, onQueueChange, busy }) {
  const picker = useRef(null);
  const heading = `project-input-${group.id}`;
  const reportQueue = useCallback((pending, uploading) => {
    onQueueChange(group.id, pending, uploading);
  }, [group.id, onQueueChange]);

  return <section aria-labelledby={heading} className="px-4 py-4 sm:px-5">
    <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 sm:gap-4">
      <div className="min-w-0">
        <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
          <h4 id={heading} className="text-sm font-semibold text-ink">{group.title}</h4>
          {files.length > 0 && <span className="text-xs text-ink-3">{files.length} {files.length === 1 ? "file" : "files"}</span>}
        </div>
        <p className="hint mt-0.5">{group.description}</p>
      </div>
      <button type="button" className="btn btn--secondary btn--sm min-h-9" disabled={busy}
        onClick={() => picker.current?.click()}>
        <ArrowUpTrayIcon className="h-4 w-4" aria-hidden="true" /> Add files<span className="sr-only"> to {group.title}</span>
      </button>
    </div>
    {files.length > 0 && <ul className="mt-3 divide-y divide-line border-t border-line">
      {files.map((file) => <li key={file.id} className="grid grid-cols-[1rem_minmax(0,1fr)_auto_auto] items-center gap-2 py-2.5 last:pb-0 sm:gap-3">
        <DocumentTextIcon className="h-4 w-4 shrink-0 text-primary-ink" aria-hidden="true" />
        <div className="min-w-0 [overflow-wrap:anywhere]">
          <p className="text-sm font-medium text-ink">{file.name}</p>
          <p className="hint">{group.id === "other" ? [file.sourceType, file.size].filter(Boolean).join(" · ") : file.size}</p>
        </div>
        <IntakeStatus source={file} />
        <button type="button" className="btn btn--secondary btn--sm" onClick={() => onOpenFile(file)}>
          Preview<span className="sr-only"> {file.name}</span>
        </button>
      </li>)}
    </ul>}
    <ProjectFileUpload systemId={system.id} systemVersionId={system.workingVersionId} pickerRef={picker}
      onQueueChange={reportQueue} categoryKeys={group.keys} />
  </section>;
}

export default function ProjectInputs({ system, files, loading, error, onRetry, onOpenFile, canContinue, analysisStarted }) {
  const [queues, setQueues] = useState({});
  const reportQueue = useCallback((id, pending, uploading) => {
    setQueues((current) => ({ ...current, [id]: { pending, uploading } }));
  }, []);
  const uploading = Object.values(queues).some((queue) => queue.uploading);
  const hasPending = Object.values(queues).some((queue) => queue.pending > 0);
  const ready = files.filter(isUsable).length;
  const groups = groupInputFiles(files);
  return <section className="flex min-h-0 min-w-0 flex-1 flex-col bg-surface">
    <PageHeader compact title="Inputs"
      subtitle="Upload the documents AIAE should use to prepare clarification questions." />
    <div className="min-h-0 flex-1 overflow-y-auto px-5 py-5 sm:px-6">
      <section className="max-w-[960px] overflow-hidden rounded-card border border-line" aria-labelledby="project-documents-title">
        <header className="border-b border-line px-4 py-3 sm:px-5">
          <h3 id="project-documents-title" className="font-semibold text-ink">Project documents</h3>
          <p className="hint mt-1">Add multiple files to any category. Up to 20 MB per file.</p>
        </header>
        {error && <p className="px-4 py-3 text-sm" role="alert">Could not load project documents. <button type="button" className="link" onClick={onRetry}>Retry</button></p>}
        {loading && <p className="hint border-b border-line px-4 py-3" role="status">Loading project documents…</p>}
        <div className="divide-y divide-line">
          {inputGroups.map((group) => <InputGroup key={group.id} group={group} system={system}
            files={groups[group.id] ?? []} onOpenFile={onOpenFile} onQueueChange={reportQueue}
            busy={Boolean(queues[group.id]?.uploading)} />)}
        </div>
        <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-line bg-surface px-4 py-3 sm:px-5">
          <p className="text-sm text-ink-2" role="status">{uploading ? "Uploading documents…" : hasPending
            ? "Upload or remove selected files before continuing." : ready > 0
              ? `${ready} ${ready === 1 ? "document" : "documents"} ready for analysis`
              : "Upload at least one document to start clarification."}</p>
          {canContinue && !uploading && !hasPending ? <Link className="btn btn--primary" to={`/systems/${system.id}/context/clarification`}>
            {analysisStarted ? "Open clarification questions" : "Continue to clarification"}<ArrowRightIcon className="h-4 w-4" aria-hidden="true" />
          </Link> : <button type="button" className="btn btn--primary" disabled>Continue to clarification</button>}
        </footer>
      </section>
    </div>
  </section>;
}
