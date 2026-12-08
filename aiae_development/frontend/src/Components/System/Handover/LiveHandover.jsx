import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { ArrowDownTrayIcon, ArrowPathIcon, ExclamationCircleIcon, CircleStackIcon, ClipboardDocumentCheckIcon, CodeBracketIcon, DocumentTextIcon, EyeIcon, TableCellsIcon, WindowIcon } from "@heroicons/react/24/outline";
import { Link } from "react-router-dom";
import axiosClient from "../../../app/api/axiosClient";
import { getErrorMessage } from "../../../features/auth/authUtils";
import Drawer from "../../../util/Drawer";
import Dialog from "../../../util/Dialog";
import Dropdown from "../../../util/Dropdown";
import ContentLoader, { ContentLoadingBoundary, ContentLoadingSkeleton } from "../../../util/ContentLoader";

const groups = [
  { id: "code", title: "Application source", icon: CodeBracketIcon, description: "Browse the source for the tested application.", prefix: "project/" },
  { id: "documents", title: "Project documents", icon: DocumentTextIcon, description: "Review the approved inputs and setup instructions.", prefix: "documents/" },
  { id: "dataset", title: "Approved test data", icon: CircleStackIcon, description: "Inspect the dataset packaged with the tested build.", prefix: "documents/synthetic_dataset.", download: "dataset/test-data.xlsx" },
  { id: "evidence", title: "Test evidence", icon: ClipboardDocumentCheckIcon, description: "Review the automated results and execution record.", prefix: "qa/", download: "qa/automated-test-results.csv" },
  { id: "prototype", title: "Interactive prototype", icon: WindowIcon, description: "Open the approved prototype and explore its screens.", prefix: "prototype/", download: "prototype/index.html" },
  { id: "uat", title: "Business UAT sheet", icon: TableCellsIcon, description: "Review the scenarios and record business acceptance results.", prefix: "uat-sheet.csv", download: "uat-sheet.csv" },
];

const HANDOVER_TIMEOUT = 180000;

function handoverError(cause, fallback) {
  if (["ECONNABORTED", "ETIMEDOUT"].includes(cause.code)) {
    return "This request took longer than expected. Please try again.";
  }
  return getErrorMessage({ data: cause.response?.data ?? cause.data }, fallback);
}

function useHandoverPreview(url, path) {
  const [result, setResult] = useState(null);
  const [attempt, setAttempt] = useState(0);
  const key = JSON.stringify([url, path, attempt]);
  useEffect(() => {
    const controller = new AbortController();
    axiosClient.get(url, { params: path ? { path } : undefined, timeout: HANDOVER_TIMEOUT, signal: controller.signal })
      .then(({ data }) => { if (!controller.signal.aborted) setResult({ key, url, path, data }); })
      .catch((cause) => {
        if (!controller.signal.aborted) setResult({ key, error: handoverError(cause,
          path ? "Could not preview this file." : "Could not open the handover package.") });
      });
    return () => controller.abort();
  }, [url, path, attempt, key]);
  const current = result?.key === key ? result : null;
  return {
    ...current,
    data: current?.data ?? (!current && result?.url === url && result?.path === path ? result.data : undefined),
    loading: !current,
    retry: () => setAttempt((value) => value + 1),
  };
}

function HandoverLoadError({ title, message, onRetry }) {
  return <section role="alert" className="rounded-card border border-line bg-surface px-5 py-5">
    <div className="flex items-start gap-3">
      <ExclamationCircleIcon className="mt-0.5 h-5 w-5 shrink-0 text-ink-3" aria-hidden="true" />
      <div className="min-w-0">
        <h3 className="text-[15px] font-semibold text-ink">{title}</h3>
        <p className="mt-1 break-words text-[13px] leading-5 text-ink-2">{message}</p>
        <button type="button" className="btn btn--secondary mt-4" onClick={onRetry}>
          <ArrowPathIcon className="h-4 w-4" aria-hidden="true" /> Retry
        </button>
      </div>
    </div>
  </section>;
}

function HandoverFile({ base, path }) {
  const { data: entry, error, retry } = useHandoverPreview(base, path);
  if (error) return <HandoverLoadError title="Unable to load file preview" message={error} onRetry={retry} />;
  if (!entry) return <ContentLoadingBoundary active className="min-h-64" loader={<ContentLoader title="Loading file preview…" />}><ContentLoadingSkeleton /></ContentLoadingBoundary>;
  if (entry.encoding !== "utf-8") return <p className="hint">Download this file to open it locally.</p>;
  if (entry.path === "prototype/index.html") {
    return <iframe title="Interactive prototype" sandbox="allow-scripts allow-forms"
      className="min-h-0 w-full flex-1 rounded-ctl border border-line bg-surface" srcDoc={entry.content} />;
  }
  return <pre className="overflow-auto whitespace-pre-wrap break-words rounded-ctl bg-n-25 p-4 text-sm">{entry.content}</pre>;
}

export default function LiveHandover({ base, buildId, approved }) {
  if (!approved || !buildId) return <section className="card px-6 py-10 text-center">
    <h3 className="text-base font-semibold">Approve application testing first</h3>
    <Link to={`${base}/test/final`} className="btn btn--secondary mt-4">Review application testing</Link>
  </section>;
  return <HandoverPackage key={`${base}/builds/${buildId}`} base={base} buildId={buildId} />;
}

function HandoverPackage({ base, buildId }) {
  const [preview, setPreview] = useState(null);
  const [path, setPath] = useState("");
  const build = `${base}/builds/${buildId}`;
  const api = (axiosClient.defaults.baseURL ?? "").replace(/\/$/, "");
  const previewUrl = `${build}/handover-preview`;
  const download = (name) => `${api}${previewUrl}?download=true&path=${encodeURIComponent(name)}`;
  const { data: index, error, loading, retry } = useHandoverPreview(previewUrl);

  if (error) return <HandoverLoadError title="Unable to load handover package" message={error} onRetry={retry} />;

  const prototypePreview = preview?.id === "prototype";
  const PreviewPanel = prototypePreview ? Dialog : Drawer;
  const previewPanel = preview && <PreviewPanel title={preview.title} onClose={() => setPreview(null)}
    {...(prototypePreview ? { wide: true, xl: true } : { width: 800 })}
    footer={<a className="btn btn--secondary" download href={download(path)}>
      <ArrowDownTrayIcon className="h-4 w-4" aria-hidden="true" /> Download file
    </a>}>
    {preview.files.length > 1 && <label className="mb-4 block text-sm font-medium">
      File
      <div className="mt-1"><Dropdown field full ariaLabel="File" selected={path} label={path}
        items={preview.files.map((name) => ({ id: name, label: name, onSelect: () => setPath(name) }))} /></div>
    </label>}
    <HandoverFile key={`${previewUrl}:${path}`} base={previewUrl} path={path} />
  </PreviewPanel>;

  return <>
    <ContentLoadingBoundary page active={loading} className="@container/handover min-h-[360px]"
      loader={<ContentLoader title="Loading the handover package…" />}>
    {!index ? <ContentLoadingSkeleton /> : <div className="grid auto-rows-fr items-stretch gap-3 @min-[640px]/handover:grid-cols-2 @min-[1100px]/handover:grid-cols-3" aria-label="Handover deliverables">
      {groups.map(({ id, title, icon: Icon, description, prefix, download: primaryFile }) => {
        const files = index.files.filter(({ path: name }) =>
          (name.startsWith(prefix) && (id !== "documents" || !name.startsWith("documents/synthetic_dataset.")))
          || (id === "documents" && name === "README.md"))
          .map(({ path: name }) => name);
        if (!files.length) return null;
        const first = files.includes(primaryFile) ? primaryFile : files[0];
        const hasPrimary = index.files.some(({ path: name }) => name === primaryFile);
        const single = id === "code" ? `${api}${build}/source.zip`
          : hasPrimary ? download(primaryFile)
            : files.length === 1 ? download(files[0]) : null;
        const format = id === "code" ? "ZIP" : (hasPrimary ? primaryFile : first).split(".").at(-1).toUpperCase();
        return <article key={id} className="card flex min-w-0 flex-col overflow-hidden">
          <div className="grid flex-1 grid-cols-[32px_minmax(0,1fr)] items-start gap-3 p-4">
            <span className="grid h-8 w-8 place-items-center rounded-ctl bg-blue-50 text-primary-ink"><Icon className="h-5 w-5" aria-hidden="true" /></span>
            <div className="min-w-0">
              <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                <h3 className="text-[14px] font-semibold leading-5 text-ink">{title}</h3>
                <p className="shrink-0 text-[12px] leading-5 tabular-nums text-ink-3">{files.length} {files.length === 1 ? "file" : "files"}</p>
              </div>
              <p className="mt-1.5 text-[13px] leading-5 text-ink-2">{description}</p>
            </div>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line bg-n-25 px-4 py-3">
              <button type="button" className="btn btn--secondary btn--sm" aria-label={`Preview ${title}`}
                onClick={() => { setPreview({ id, title, files }); setPath(first); }}>
                <EyeIcon className="h-4 w-4" aria-hidden="true" /> Preview
              </button>
              {single && <a className="btn btn--secondary btn--sm" download href={single} aria-label={`Download ${title}`}>
                <ArrowDownTrayIcon className="h-4 w-4" aria-hidden="true" /> Download {format}
              </a>}
          </div>
        </article>;
      })}
    </div>}
    </ContentLoadingBoundary>
    {prototypePreview ? createPortal(previewPanel, document.body) : previewPanel}
  </>;
}
