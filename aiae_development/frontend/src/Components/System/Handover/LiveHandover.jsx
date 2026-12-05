import { useEffect, useState } from "react";
import { ArrowDownTrayIcon, CircleStackIcon, ClipboardDocumentCheckIcon, CodeBracketIcon, DocumentTextIcon, EyeIcon, TableCellsIcon, WindowIcon } from "@heroicons/react/24/outline";
import { Link } from "react-router-dom";
import axiosClient from "../../../app/api/axiosClient";
import { getErrorMessage } from "../../../features/auth/authUtils";
import Drawer from "../../../util/Drawer";
import Dropdown from "../../../util/Dropdown";
import { LoaderStatus } from "../../../util/Loader";

const groups = [
  { id: "code", title: "Application source", icon: CodeBracketIcon, description: "Browse the source for the tested application.", prefix: "project/" },
  { id: "documents", title: "Project documents", icon: DocumentTextIcon, description: "Review the approved inputs and setup instructions.", prefix: "documents/" },
  { id: "dataset", title: "Approved test data", icon: CircleStackIcon, description: "Inspect the dataset packaged with the tested build.", prefix: "documents/synthetic_dataset.", download: "dataset/test-data.xlsx" },
  { id: "evidence", title: "Test evidence", icon: ClipboardDocumentCheckIcon, description: "Review the automated results and execution record.", prefix: "qa/", download: "qa/automated-test-results.csv" },
  { id: "prototype", title: "Interactive prototype", icon: WindowIcon, description: "Open the approved prototype and explore its screens.", prefix: "prototype/", download: "prototype/index.html" },
  { id: "uat", title: "Business UAT sheet", icon: TableCellsIcon, description: "Review the scenarios and record business acceptance results.", prefix: "uat-sheet.csv", download: "uat-sheet.csv" },
];

function HandoverFile({ base, path }) {
  const [entry, setEntry] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    axiosClient.get(base, { params: { path }, signal: controller.signal })
      .then(({ data }) => setEntry(data))
      .catch((cause) => { if (!controller.signal.aborted) setError(getErrorMessage(cause, "Could not preview this file.")); });
    return () => controller.abort();
  }, [base, path]);
  if (error) return <p role="alert" className="hint">{error}</p>;
  if (!entry) return <LoaderStatus title="Loading file preview…" />;
  if (entry.encoding !== "utf-8") return <p className="hint">Download this file to open it locally.</p>;
  if (entry.path === "prototype/index.html") {
    return <iframe title="Interactive prototype" sandbox="allow-scripts allow-forms"
      className="h-[60vh] w-full rounded-ctl border border-line bg-surface" srcDoc={entry.content} />;
  }
  return <pre className="overflow-auto whitespace-pre-wrap break-words rounded-ctl bg-n-25 p-4 text-sm">{entry.content}</pre>;
}

export default function LiveHandover({ base, buildId, approved }) {
  const [index, setIndex] = useState(null);
  const [preview, setPreview] = useState(null);
  const [path, setPath] = useState("");
  const [reload, setReload] = useState(0);
  const build = `${base}/builds/${buildId}`;
  const api = (axiosClient.defaults.baseURL ?? "").replace(/\/$/, "");
  const previewUrl = `${build}/handover-preview`;
  const download = (name) => `${api}${previewUrl}?download=true&path=${encodeURIComponent(name)}`;

  useEffect(() => {
    if (!approved || !buildId) return;
    const controller = new AbortController();
    axiosClient.get(previewUrl, { signal: controller.signal })
      .then(({ data }) => setIndex({ buildId, files: data.files }))
      .catch((cause) => { if (!controller.signal.aborted) setIndex({ buildId, error: getErrorMessage(cause, "Could not open the handover package.") }); });
    return () => controller.abort();
  }, [approved, buildId, previewUrl, reload]);

  if (!approved || !buildId) return <section className="card px-6 py-10 text-center">
    <h3 className="text-base font-semibold">Approve application testing first</h3>
    <Link to={`${base}/test/final`} className="btn btn--secondary mt-4">Review application testing</Link>
  </section>;
  if (index?.buildId !== buildId) return <LoaderStatus title="Loading the handover package…" />;
  if (index.error) return <p role="alert" className="card p-5 text-sm">
    {index.error} <button type="button" className="link" onClick={() => setReload(reload + 1)}>Retry</button>
  </p>;

  return <>
    <div className="grid gap-4 lg:grid-cols-2" aria-label="Handover deliverables">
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
        return <article key={id} className="card flex min-w-0 flex-col p-5 sm:p-6">
          <Icon className="h-6 w-6 text-primary" aria-hidden="true" />
          <h3 className="mt-3 text-base font-semibold">{title}</h3>
          <p className="hint mt-1 flex-1">{description}</p>
          <div className="mt-4 flex flex-wrap gap-2">
            <button type="button" className="btn btn--secondary btn--sm" aria-label={`Preview ${title}`}
              onClick={() => { setPreview({ title, files }); setPath(first); }}>
              <EyeIcon className="h-4 w-4" aria-hidden="true" /> Preview
            </button>
            {single && <a className="btn btn--sm" download href={single} aria-label={`Download ${title}`}>
              <ArrowDownTrayIcon className="h-4 w-4" aria-hidden="true" /> Download {format}
            </a>}
          </div>
        </article>;
      })}
    </div>
    {preview && <Drawer title={preview.title} width={800} onClose={() => setPreview(null)}
      footer={<a className="btn btn--secondary" download href={download(path)}>
        <ArrowDownTrayIcon className="h-4 w-4" aria-hidden="true" /> Download file
      </a>}>
      {preview.files.length > 1 && <label className="mb-4 block text-sm font-medium">
        File
        <div className="mt-1"><Dropdown field full ariaLabel="File" selected={path} label={path}
          items={preview.files.map((name) => ({ id: name, label: name, onSelect: () => setPath(name) }))} /></div>
      </label>}
      <HandoverFile key={path} base={previewUrl} path={path} />
    </Drawer>}
  </>;
}
