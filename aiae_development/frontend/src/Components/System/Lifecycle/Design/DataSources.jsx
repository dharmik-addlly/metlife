import PreviewButton from "../../../../util/PreviewButton.jsx";
import { useCallback, useRef, useState } from "react";
import { Link } from "react-router-dom";
import ProjectFileUpload from "../../Files/ProjectFileUpload.jsx";
import { ArrowUpTrayIcon, DocumentIcon, TableCellsIcon, CheckCircleIcon } from "@heroicons/react/24/outline";
import LifecycleActions from "../Shared/LifecycleActions.jsx";
import { LoaderStatus } from "../../../../util/Loader.jsx";
import { SettingsTable } from "../../../settings/SettingsPanel.jsx";

export function SourceSelection({ system, files, loading, initialIds, historical, canUpload, editable, busy, onOpenFile, onStartMapping, mappingUrl }) {
  const picker = useRef(null);
  const [selection, setSelection] = useState(null);
  const [queue, setQueue] = useState({ count: 0, uploading: false });
  const reportQueue = useCallback((count, uploading) => setQueue({ count, uploading }), []);
  const currentFiles = historical ? files : files.filter((file) => !file.superseded);
  const ready = currentFiles.filter((file) => file.guardrail === "passed");
  const chosen = selection ?? initialIds ?? ready.map((file) => file.id);
  const shown = historical && initialIds ? files.filter((file) => initialIds.includes(file.id)) : currentFiles;
  const selectedIds = ready.filter((file) => chosen.includes(file.id)).map((file) => file.id);
  const waitingForFiles = selection?.some((id) => !files.some((file) => file.id === id));
  const includeUploaded = (file) => {
    if (editable && file?.id) setSelection((current) => [...new Set([...(current ?? selectedIds), file.id])]);
  };
  const allReady = shown.length > 0 && shown.every((file) => file.guardrail === "passed");
  const SummaryIcon = allReady ? CheckCircleIcon : DocumentIcon;
  return (
    <div className="flex min-h-0 min-w-0 flex-1 flex-col">
      <div data-lifecycle-scroll className="flex min-h-0 flex-1 flex-col overflow-y-auto px-4 py-3">
        <section className="flex min-w-0 grow shrink-0 flex-col overflow-hidden border border-line bg-panel" aria-labelledby="source-files-title">
          <div className="shrink-0 border-b border-line px-4 py-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h3 id="source-files-title" className="type-section-title">Sources and inputs</h3>
              {canUpload && <button type="button" className="btn btn--secondary btn--sm min-h-9"
                disabled={busy || queue.uploading} onClick={() => picker.current?.click()}>
                <ArrowUpTrayIcon className="h-4 w-4" aria-hidden="true" /> Add files
              </button>}
            </div>
            {canUpload && <ProjectFileUpload systemId={system.id} systemVersionId={system.workingVersionId}
              pickerRef={picker} onUploaded={includeUploaded} onQueueChange={reportQueue} />}
          </div>
          <div className="flex grow shrink-0 flex-col">
          {loading ? <div className="p-5"><LoaderStatus title="Loading source files…" /></div> : <>
            <SettingsTable ariaLabel="Source files" head={[...(editable ? ["Include"] : []), "Document name", "Category", "Size", ""]} minWidth={520}>
              {shown.map((file) => {
                const FileIcon = ["CSV", "XLSX", "XLS"].includes(file.type?.toUpperCase()) ? TableCellsIcon : DocumentIcon;
                const label = <>
                  <span className="grid h-8 w-8 shrink-0 place-items-center rounded-ctl border border-line bg-n-25 text-ink-3" aria-hidden="true"><FileIcon className="h-4 w-4" /></span>
                  <span className="min-w-0"><span className="block text-[13px] font-medium leading-5 text-ink [overflow-wrap:anywhere]">{file.name}</span>
                    <span className="mt-0.5 block text-[12px] leading-5 text-ink-3">{file.type ? `${file.type} file` : "Document"}{file.guardrail !== "passed" && " · Unavailable"}{!editable && initialIds && !initialIds.includes(file.id) && " · Outside this mapping"}</span></span>
                </>;
                return <tr key={file.id} className="border-b border-line last:border-0 hover:bg-n-25">
                  {editable && <td className="px-4 py-3"><input type="checkbox" className="check" checked={chosen.includes(file.id)}
                    aria-label={`Include ${file.name}`} disabled={busy || queue.uploading || file.guardrail !== "passed"}
                    onChange={(event) => setSelection(event.target.checked ? [...selectedIds, file.id] : selectedIds.filter((id) => id !== file.id))} /></td>}
                  <td className="min-w-[200px]">{onOpenFile ? <button type="button" onClick={() => onOpenFile(file)}
                    className="flex w-full items-center gap-3 px-4 py-2.5 text-left hover:bg-n-25" title={`Open ${file.name}`}>{label}</button>
                    : <span className="flex items-center gap-3 px-4 py-3">{label}</span>}</td>
                  <td className="px-4 py-3 text-[13px] leading-5 text-ink-2">{file.sourceType || "—"}</td>
                  <td className="px-4 py-3 whitespace-nowrap text-[12px] text-ink-3">{file.size || "—"}</td>
                  <td className="px-3 py-2">{onOpenFile && <PreviewButton name={file.name} onClick={() => onOpenFile(file)} />}</td>
                </tr>;
              })}
            </SettingsTable>
            <p className="type-caption mt-auto shrink-0 border-t border-line bg-n-25 px-4 py-2.5">{shown.length
              ? `Showing ${shown.length} of ${shown.length} ${shown.length === 1 ? "document" : "documents"}` : "Add a source file to start field mapping."}</p>
          </>}
          </div>
        </section>
      </div>
      <footer className="z-10 flex shrink-0 flex-wrap items-center justify-between gap-3 border-t border-line bg-surface px-4 py-3">
        <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 text-ui text-ink-2">
          <span className="inline-flex items-center gap-1.5">
            <SummaryIcon className={`h-4 w-4 shrink-0 ${allReady ? "text-success-600" : "text-primary-ink"}`} aria-hidden="true" />
            {editable ? "Choose files for field mapping" : "Source files for field mapping"}
          </span>
          <p className="type-caption" aria-live="polite">{loading ? "Loading source files…" : editable
            ? `${selectedIds.length} ${selectedIds.length === 1 ? "file" : "files"} selected. Only available files can be used for field mapping.`
            : "Review the input documents used for field mapping."}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {editable ? <button type="button" className="btn btn--primary"
            disabled={loading || busy || queue.count > 0 || waitingForFiles || !selectedIds.length}
            onClick={() => onStartMapping(selectedIds)}>{busy ? "Starting…" : "Start field mapping"}</button>
            : mappingUrl && <Link className="btn btn--primary" to={mappingUrl}>Open field mapping</Link>}
          <LifecycleActions />
        </div>
      </footer>
    </div>
  );
}
