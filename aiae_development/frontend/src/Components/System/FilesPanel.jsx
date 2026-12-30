import { useCallback, useId, useRef, useState } from "react";
import { ArrowUpTrayIcon, DocumentIcon } from "@heroicons/react/24/outline";
import DeleteDocument from "./DeleteDocument";
import Drawer from "../../util/Drawer";
import PreviewButton from "../../util/PreviewButton";
import ProjectFileUpload from "./ProjectFileUpload";
import { groupInputFiles, inputGroups } from "./Intake/inputGroups";

export default function FilesPanel({ system, files, loading, error, onRetry, onClose, onPreview, readOnly = true }) {
  const pickerRef = useRef(null);
  const replacementRef = useRef(null);
  const chooseDocument = (replacement) => {
    replacementRef.current = replacement;
    pickerRef.current.multiple = !replacement;
    pickerRef.current.click();
  };
  const canReplace = system.currentStage && !["intake", "context"].includes(system.currentStage);
  const [uploading, setUploading] = useState(false);
  const reportUploads = useCallback((_, busy) => setUploading(busy), []);
  const headingId = useId();
  const groups = groupInputFiles(files);

  return (
    <Drawer width={500} title="Files" description={system.name} onClose={onClose}>
      <div className="flex flex-wrap items-center justify-between gap-2.5">
        <h3 className="type-section-title">Input documents</h3>
        <button type="button" disabled={readOnly || uploading} onClick={() => chooseDocument(null)} className="btn btn--secondary btn--sm min-h-9">
          <ArrowUpTrayIcon className="h-4 w-4 shrink-0" aria-hidden="true" /> Add documents
        </button>
      </div>
      <ProjectFileUpload readOnly={readOnly} systemId={system.id} pickerRef={pickerRef} replacementRef={replacementRef} onQueueChange={reportUploads} />

      {loading && <p className="hint mt-3" role="status">Loading documents…</p>}
      {error && <p role="alert" className="hint mt-3">Could not load the project documents.
        {onRetry && <> <button type="button" className="link" onClick={onRetry}>Retry</button></>}
      </p>}
      {!loading && !error && !uploading && !files.length && <p className="hint mt-3">No documents uploaded yet.</p>}

      <div className="mt-3 divide-y divide-line">
        {inputGroups.map(({ id, title }) => {
          const entries = groups[id];
          if (!entries?.length) return null;
          const titleId = `${headingId}-${id}`;
          return <section key={id} aria-labelledby={titleId} className="py-3 first:pt-1">
            <div className="flex items-baseline justify-between gap-3">
              <h4 id={titleId} className="text-[13px] font-semibold text-ink">{title}</h4>
              <span className="shrink-0 whitespace-nowrap text-xs tabular-nums text-ink-3">{entries.length} {entries.length === 1 ? "file" : "files"}</span>
            </div>
            <ul className="mt-1 divide-y divide-line">
              {entries.map((file) => {
                const editable = !readOnly && (!file.versionId || file.versionId === system.workingVersionId);
                return <li key={file.id} className="flex min-w-0 items-start gap-2 py-3 last:pb-1">
                  <DocumentIcon className="mt-0.5 h-4 w-4 shrink-0 text-ink-3" aria-hidden="true" />
                  <div className="min-w-0 flex-1">
                    <button type="button" className="block max-w-full text-left text-[13px] font-medium leading-5 text-ink hover:underline [overflow-wrap:anywhere]"
                      onClick={() => onPreview(file)}>{file.name}</button>
                    <div className="mt-1 flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
                      <p className="hint min-w-0 [overflow-wrap:anywhere]">
                        {file.superseded && "Replaced · "}{file.removalPending && "Removal pending · "}
                        {id === "other" ? [file.sourceType, file.size].filter(Boolean).join(" · ") : file.size}
                      </p>
                      <div className="ml-auto flex shrink-0 items-center gap-1">
                        {editable && canReplace && !file.superseded && !file.removalPending && !file.isAttachment && file.guardrail === "passed" &&
                          <button type="button" disabled={uploading} className="link mr-2 text-[13px]"
                            aria-label={`Replace ${file.name}`} onClick={() => chooseDocument(file)}>Replace</button>}
                        <PreviewButton name={file.name} onClick={() => onPreview(file)} />
                        {editable && <DeleteDocument file={file} disabled={uploading} />}
                      </div>
                    </div>
                  </div>
                </li>;
              })}
            </ul>
          </section>;
        })}
      </div>
    </Drawer>
  );
}
