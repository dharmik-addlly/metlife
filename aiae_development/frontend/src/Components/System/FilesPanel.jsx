import { useRef } from "react";
import { ArrowUpTrayIcon, DocumentIcon } from "@heroicons/react/24/outline";
import Drawer from "../../util/Drawer";
import ProjectFileUpload from "./ProjectFileUpload";

export default function FilesPanel({ system, files, loading, error, onClose, onPreview }) {
  const pickerRef = useRef(null);

  return (
    <Drawer width={500} title="Files" description={system.name} onClose={onClose}>
      <h3 className="text-[13px] font-semibold text-ink">Input documents</h3>

      {loading && <p className="hint mt-2">Loading documents…</p>}
      {error && <p role="alert" className="hint mt-2">Could not load the project documents.</p>}
      {!loading && !error && !files.length && (
        <p className="hint mt-2">No documents uploaded yet.</p>
      )}

      <ul className="mt-2 divide-y divide-line">
        {files.map((file) => (
          <li key={file.id} className="flex items-start gap-2 py-3">
            <DocumentIcon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div className="min-w-0 flex-1">
              <p className="break-words text-[13px] font-semibold text-ink">{file.name}</p>
              <p className="hint">{file.sourceType} · {file.size}</p>
            </div>
            <button type="button" className="btn btn--secondary btn--sm" onClick={() => onPreview(file)}>
              Preview<span className="sr-only"> {file.name}</span>
            </button>
          </li>
        ))}
      </ul>

      <button
        type="button"
        onClick={() => pickerRef.current?.click()}
        className="btn btn--secondary mt-3 w-full"
      >
        <ArrowUpTrayIcon className="h-4 w-4 shrink-0" aria-hidden="true" />
        Add documents
      </button>

      <ProjectFileUpload systemId={system.id} pickerRef={pickerRef} />
    </Drawer>
  );
}
