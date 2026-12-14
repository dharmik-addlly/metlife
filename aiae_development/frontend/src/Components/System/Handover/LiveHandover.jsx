import PreviewButton from "../../../util/PreviewButton";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ArrowDownTrayIcon, ArrowPathIcon, ArrowsPointingInIcon, ArrowsPointingOutIcon, ExclamationCircleIcon, CircleStackIcon, ClipboardDocumentCheckIcon, CodeBracketIcon, DocumentTextIcon, TableCellsIcon, WindowIcon, XMarkIcon } from "@heroicons/react/24/outline";
import { Link } from "react-router-dom";
import axiosClient from "../../../app/api/axiosClient";
import { getErrorMessage } from "../../../features/auth/authUtils";
import Drawer from "../../../util/Drawer";
import Dropdown from "../../../util/Dropdown";
import ContentLoader, { ContentLoadingBoundary, ContentLoadingSkeleton } from "../../../util/ContentLoader";
import BoundedTable from "../Lifecycle/BoundedTable";
import { ReviewDocument } from "../Lifecycle/ReviewDocument";
import { SettingsTable } from "../../settings/SettingsPanel";
import { titleizeKey } from "../../../features/systems/systemMappers";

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
        <h3 className="type-section-title">{title}</h3>
        <p className="type-subtitle mt-1 break-words">{message}</p>
        <button type="button" className="btn btn--secondary mt-4" onClick={onRetry}>
          <ArrowPathIcon className="h-4 w-4" aria-hidden="true" /> Retry
        </button>
      </div>
    </div>
  </section>;
}

function HandoverFile({ result, sheetName, onSheetChange }) {
  const { data: entry, error, retry } = result;
  if (error) return <HandoverLoadError title="Unable to load file preview" message={error} onRetry={retry} />;
  if (!entry) return <ContentLoadingBoundary active className="min-h-64" loader={<ContentLoader title="Loading file preview…" />}><ContentLoadingSkeleton /></ContentLoadingBoundary>;
  if (entry.encoding === "table") {
    const sheets = entry.sheets;
    const sheet = sheets.find(({ name }) => name === sheetName) ?? sheets[0];
    if (!sheet) return <p className="hint">This workbook has no sheets to preview.</p>;
    return <div className="min-w-0 space-y-3">
      {sheets.length > 1 && <Dropdown field ariaLabel="Sheet" label={sheet.name} selected={sheet.name}
        items={sheets.map(({ name }) => ({ id: name, label: name, onSelect: () => onSheetChange(name) }))} />}
      {sheet.columns.length > 0 ? <div className="overflow-hidden rounded-card border border-line">
        <BoundedTable key={sheet.name} showSinglePage={false} fitToViewport={false}>
          <SettingsTable ariaLabel={sheets.length > 1 ? sheet.name : "Spreadsheet preview"}
            head={sheet.columns.map((column) => titleizeKey(column).replace(/\bId\b/g, "ID"))} minWidth={0}>
            {sheet.rows.map((row, index) => <tr key={index} className="border-b border-line last:border-0 hover:bg-blue-25">
              {sheet.columns.map((_, col) => <td key={col} className="min-w-[7rem] max-w-[24rem] whitespace-pre-wrap px-4 py-2 align-top text-[13px] leading-5 text-ink-2 [overflow-wrap:anywhere]">
                {row[col] == null ? "—" : typeof row[col] === "boolean" ? (row[col] ? "Yes" : "No") : String(row[col])}
              </td>)}
            </tr>)}
          </SettingsTable>
        </BoundedTable>
      </div> : <p className="hint">This sheet is empty.</p>}
      {sheet.truncated && <p className="hint">Download the file to see all its rows and columns.</p>}
    </div>;
  }
  if (entry.encoding !== "utf-8") return <p className="hint">Download this file to open it locally.</p>;
  if (entry.path === "prototype/index.html") {
    return <iframe title="Interactive prototype" sandbox="allow-scripts allow-forms"
      className="min-h-0 w-full flex-1 rounded-ctl border border-line bg-surface" srcDoc={entry.content} />;
  }
  if (/\.md$/i.test(entry.path)) return <article className="max-w-3xl"><ReviewDocument value={entry.content} /></article>;
  return <pre className="overflow-auto whitespace-pre-wrap break-words rounded-ctl bg-n-25 p-4 text-sm">{entry.content}</pre>;
}

function ExpandedPreview({ title, header, footer, onCollapse, onClose, children }) {
  const panel = useRef(null);
  useLayoutEffect(() => { panel.current.showModal(); }, []);
  return createPortal(<dialog ref={panel} aria-label={title} aria-modal="true"
    onCancel={(event) => { event.preventDefault(); onCollapse(); }}
    className="fixed inset-2 m-0 h-auto max-h-none w-auto max-w-none flex-col overflow-hidden rounded-card border border-line bg-surface p-0 text-ink backdrop:bg-black/40 open:flex sm:inset-6">
    <div className="flex shrink-0 items-center justify-between gap-3 border-b border-line px-4 py-3">
      <h2 className="type-section-title">{title}</h2>
      <button type="button" className="icon-btn" aria-label="Close preview" onClick={onClose}><XMarkIcon className="h-5 w-5" aria-hidden="true" /></button>
    </div>
    <div className="shrink-0 border-b border-line px-4 py-3">{header}</div>
    <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-auto p-4 sm:p-6">{children}</div>
    <div className="flex shrink-0 justify-end border-t border-line bg-n-25 px-4 py-3">{footer}</div>
  </dialog>, document.body);
}

function HandoverPreview({ preview, url, download, onClose }) {
  const [path, setPath] = useState(preview.first);
  const [sheetName, setSheetName] = useState("");
  const [expanded, setExpanded] = useState(preview.id === "prototype");
  const result = useHandoverPreview(url, path);
  const Panel = expanded ? ExpandedPreview : Drawer;
  const ExpandIcon = expanded ? ArrowsPointingInIcon : ArrowsPointingOutIcon;
  const header = <div className="flex flex-wrap items-center gap-2">
    {preview.files.length > 1 && <div className="min-w-0 flex-1 basis-48">
      <Dropdown field full ariaLabel="File" selected={path} label={path}
        items={preview.files.map((name) => ({ id: name, label: name, onSelect: () => { setPath(name); setSheetName(""); } }))} />
    </div>}
    <button type="button" className="btn btn--secondary btn--sm ml-auto" onClick={() => setExpanded(!expanded)}>
      <ExpandIcon className="h-4 w-4" aria-hidden="true" /> {expanded ? "Return to side panel" : "Expand preview"}
    </button>
  </div>;
  return <Panel title={preview.title} onClose={onClose} header={header}
    {...(expanded ? { onCollapse: () => setExpanded(false) } : { width: 800, bodyClassName: "flex min-w-0 flex-col" })}
    footer={<a className="btn btn--secondary" download href={download(path)}>
      <ArrowDownTrayIcon className="h-4 w-4" aria-hidden="true" /> Download file
    </a>}>
    <HandoverFile key={path} result={result} sheetName={sheetName} onSheetChange={setSheetName} />
  </Panel>;
}

export default function LiveHandover({ base, buildId, approved, readOnly = false }) {
  if (!approved || !buildId) return <section className="card px-6 py-10 text-center">
    <h3 className="type-section-title">Approve application testing first</h3>
    <Link to={`${base}/test/final`} className="btn btn--secondary mt-4">Review application testing</Link>
  </section>;
  return <HandoverPackage key={`${base}/builds/${buildId}`} base={base} buildId={buildId} readOnly={readOnly} />;
}

function HandoverPackage({ base, buildId, readOnly }) {
  const [preview, setPreview] = useState(null);
  const [preparing, setPreparing] = useState(false);
  const [preparationError, setPreparationError] = useState("");
  const build = `${base}/builds/${buildId}`;
  const api = (axiosClient.defaults.baseURL ?? "").replace(/\/$/, "");
  const previewUrl = `${build}/handover-preview`;
  const download = (name) => `${api}${previewUrl}?download=true&path=${encodeURIComponent(name)}`;
  const { data: index, error, loading, retry } = useHandoverPreview(previewUrl);

  if (error) return <HandoverLoadError title="Unable to load handover package" message={error} onRetry={retry} />;
  if (index?.preparation_required) {
    const prepare = async () => {
      setPreparing(true);
      setPreparationError("");
      try {
        await axiosClient.post(`${build}/handover/prepare-uat`, null, { timeout: HANDOVER_TIMEOUT });
        retry();
      } catch (cause) {
        setPreparationError(handoverError(cause, "Could not prepare the business UAT sheet."));
      } finally {
        setPreparing(false);
      }
    };
    return <section className="card px-6 py-8">
      <h3 className="type-section-title">Prepare the business UAT sheet</h3>
      <p className="mt-2 text-sm text-ink-2">This test baseline doesn’t include business-facing steps. Prepare them once to finish the handover package. Business UAT will remain marked not run.</p>
      {preparationError && <p className="mt-3 text-sm text-danger" role="alert">{preparationError}</p>}
      {readOnly ? <p className="hint mt-4">The assigned Handover reviewer will arrange preparation of the business UAT sheet. No action is required from you.</p> : <button type="button" className="btn btn--primary mt-4" disabled={preparing || loading} onClick={prepare}>
        {preparing ? "Preparing UAT sheet…" : "Prepare UAT sheet"}
      </button>}
    </section>;
  }

  return <>
    <ContentLoadingBoundary page active={loading} className="@container/handover min-h-[360px]"
      loader={<ContentLoader title="Loading the handover package…" />}>
    {!index ? <ContentLoadingSkeleton /> : <div className="grid auto-rows-fr items-stretch gap-3 @min-[640px]/handover:grid-cols-2 @min-[1100px]/handover:grid-cols-3" aria-label="Handover deliverables">
      {groups.map(({ id, title, icon: Icon, description, prefix, download: primaryFile }) => {
        const hasPrimary = index.files.some(({ path: name }) => name === primaryFile);
        const files = index.files.filter(({ path: name }) =>
          id === "dataset" && hasPrimary ? name === primaryFile
            : (name.startsWith(prefix) && (id !== "documents" || !name.startsWith("documents/synthetic_dataset.")))
              || (id === "documents" && name === "README.md"))
          .map(({ path: name }) => name);
        if (!files.length) return null;
        const first = files.includes(primaryFile) ? primaryFile : files[0];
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
              <p className="type-subtitle mt-1.5">{description}</p>
            </div>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line bg-n-25 px-4 py-3">
              <PreviewButton name={title} onClick={() => setPreview({ id, title, files, first })} />
              {single && <a className="btn btn--secondary btn--sm" download href={single} aria-label={`Download ${title}`}>
                <ArrowDownTrayIcon className="h-4 w-4" aria-hidden="true" /> Download {format}
              </a>}
          </div>
        </article>;
      })}
    </div>}
    </ContentLoadingBoundary>
    {preview && <HandoverPreview key={preview.id} preview={preview} url={previewUrl} download={download} onClose={() => setPreview(null)} />}
  </>;
}
