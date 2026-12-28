import { useCallback, useId, useRef, useState } from "react";
import { ArrowUpTrayIcon, DocumentIcon } from "@heroicons/react/24/outline";
import Drawer from "../../util/Drawer";
import PreviewButton from "../../util/PreviewButton";
import ProjectFileUpload from "./ProjectFileUpload";
import { groupInputFiles, inputGroups } from "./Intake/inputGroups";

export default function FilesPanel({ system, files, loading, error, onRetry, onClose, onPreview, readOnly = true }) {
  const pickerRef = useRef(null);
  const [uploading, setUploading] = useState(false);
  const reportUploads = useCallback((_, busy) => setUploading(busy), []);
  const headingId = useId();
  const groups = groupInputFiles(files);

  return (
    <Drawer width={500} title="Files" description={system.name} onClose={onClose}>
      <div className="flex flex-wrap items-center justify-between gap-2.5">
        <h3 className="type-section-title">Input documents</h3>
        <button type="button" disabled={readOnly || uploading} onClick={() => pickerRef.current?.click()} className="btn btn--secondary btn--sm min-h-9">
          <ArrowUpTrayIcon className="h-4 w-4 shrink-0" aria-hidden="true" /> Add documents
        </button>
      </div>
      <ProjectFileUpload readOnly={readOnly} systemId={system.id} pickerRef={pickerRef} onQueueChange={reportUploads} />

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
              <span className="text-xs tabular-nums text-ink-3">{entries.length} {entries.length === 1 ? "file" : "files"}</span>
            </div>
            <ul className="mt-1 divide-y divide-line">
              {entries.map((file) => <li key={file.id} className="grid grid-cols-[1rem_minmax(0,1fr)_auto] items-center gap-2 py-2.5 last:pb-1">
                <DocumentIcon className="h-4 w-4 text-ink-3" aria-hidden="true" />
                <div className="min-w-0 [overflow-wrap:anywhere]">
                  <p className="type-subtitle font-medium text-ink">{file.name}</p>
                  <p className="hint">{id === "other" ? [file.sourceType, file.size].filter(Boolean).join(" · ") : file.size}</p>
                </div>
                <PreviewButton name={file.name} onClick={() => onPreview(file)} />
              </li>)}
            </ul>
          </section>;
        })}
      </div>
    </Drawer>
  );
}
