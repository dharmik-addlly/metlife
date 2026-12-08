import { useEffect, useState } from "react";
import { ArrowDownTrayIcon, ArrowPathIcon, DocumentIcon } from "@heroicons/react/24/outline";
import Drawer from "../../util/Drawer";
import { LoaderStatus } from "../../util/Loader";
import { readLocalFilePreview } from "../../util/localFilePreview";

export default function AttachedFilePreview({ file, onClose }) {
  const [result, setResult] = useState(null);
  const [attempt, setAttempt] = useState(0);
  const source = file._file;
  const current = result?.source === source && result.attempt === attempt ? result : null;
  useEffect(() => {
    if (!source) return;
    const controller = new AbortController();
    const url = URL.createObjectURL(source.name.toLowerCase().endsWith(".pdf") ? source.slice(0, source.size, "application/pdf") : source);
    readLocalFilePreview(source, controller.signal).then((preview) => {
      if (!controller.signal.aborted) setResult({ source, attempt, url, ...preview });
    }).catch((error) => {
      if (!controller.signal.aborted) setResult({ source, attempt, url, error: error.message || "Could not open this file." });
    });
    return () => { controller.abort(); URL.revokeObjectURL(url); };
  }, [source, attempt]);

  return <Drawer width={760} title={file.name} description={`${file.type} · ${file.size} · Read-only preview`} onClose={onClose}
    header={<div className="flex flex-wrap gap-2"><span className="tag"><DocumentIcon className="h-3.5 w-3.5" aria-hidden="true"/>Attached document</span><span className="tag">Previewed on this device</span></div>}
    footer={<>
      <button type="button" className="btn btn--secondary" onClick={onClose}>Close</button>
      {current?.url && <a className="btn btn--primary" href={current.url} download={file.name}><ArrowDownTrayIcon className="h-4 w-4" aria-hidden="true"/>Download original</a>}
    </>}>
    {!current ? <LoaderStatus title="Loading document preview…"/> : current.error ? <section role="alert" className="space-y-3">
      <p className="text-sm text-ink-2">{current.error}</p>
      <button type="button" className="btn btn--secondary" onClick={() => setAttempt((value) => value + 1)}><ArrowPathIcon className="h-4 w-4" aria-hidden="true"/>Retry preview</button>
    </section> : current.kind === "unsupported" ? <p className="text-sm leading-6 text-ink-2">This file format cannot be previewed in the browser. Download the original to open it in its application.</p>
      : current.kind === "pdf" ? <div className="space-y-3"><iframe title={`Preview of ${file.name}`} src={current.url} className="h-[65dvh] w-full rounded-ctl border border-line bg-white"/><p className="hint">If your browser cannot display the PDF here, download the original to open it.</p></div>
        : <section aria-label="Document preview" className="space-y-3">
          <p className="hint">Text preview. Original formatting may differ.</p>
          {current.truncated && <p role="status" className="hint">Showing the first 40,000 characters. Download the original for the full document.</p>}
          {current.text?.trim() ? <pre className="max-w-full whitespace-pre-wrap break-words rounded-ctl border border-line bg-n-25 p-4 font-sans text-sm leading-7 text-ink">{current.text}</pre>
            : <p className="hint">No readable text was found. Download the original to view images or scanned pages.</p>}
        </section>}
  </Drawer>;
}
