import { useCallback, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRightIcon, ArrowUpTrayIcon, CheckCircleIcon, DocumentTextIcon,
  FolderIcon, InformationCircleIcon, MagnifyingGlassIcon, Squares2X2Icon,
} from "@heroicons/react/24/outline";
import PageHeader from "../../../Layout/PageHeader.jsx";
import Dropdown from "../../../../util/Dropdown.jsx";
import PreviewButton from "../../../../util/PreviewButton.jsx";
import { INTAKE_STATUS, isUsable, statusOf, typeOf } from "../../../../util/intake.js";
import ProjectFileUpload from "../../Files/ProjectFileUpload.jsx";
import DeleteDocument from "../../Files/DeleteDocument.jsx";
import { groupInputFiles, inputGroups } from "./inputGroups.js";

const ICON = { strokeWidth: 1.75 };
const categoryOf = (file) => inputGroups.find((group) => group.keys.includes(file.categoryKey)) ?? inputGroups.at(-1);
const otherDocumentTypes = [
  { id: "other", label: "Other documents" },
  { id: "architecture_document", label: "Architecture document" },
  { id: "questionnaire", label: "Questionnaire" },
  { id: "response_sheet", label: "Response sheet" },
  { id: "data_mapping", label: "Data mapping" },
];

function AddDocuments({ group, pickers, disabled }) {
  const openPicker = (id, category) => pickers.current[id]?.(category);
  if (group && group.id !== "other") return <button type="button" className="btn btn--secondary" disabled={disabled}
    aria-describedby="project-upload-guidance"
    aria-label={`Add files to ${group.title}`} onClick={() => openPicker(group.id)}>
    <ArrowUpTrayIcon className="h-4 w-4" aria-hidden="true" {...ICON} /> Add files
  </button>;
  return <Dropdown label="Add files" ariaLabel="Add files to a category" ariaDescribedBy="project-upload-guidance"
    className="btn--secondary" disabled={disabled} align="end" width={280}
    icon={(props) => <ArrowUpTrayIcon className="h-4 w-4" aria-hidden="true" {...props} />}
    items={group ? otherDocumentTypes.map(({ id, label }) => ({ id, label, onSelect: () => openPicker("other", id === "other" ? null : id) }))
      : inputGroups.map((item) => ({ id: item.id, label: item.title, onSelect: () => openPicker(item.id) }))} />;
}

function CategoryUpload({ group, system, pickerRef, pending, onQueueChange }) {
  const categoryChoice = useRef(null);
  const reportQueue = useCallback((count, uploading) => {
    onQueueChange(group.id, count, uploading);
  }, [group.id, onQueueChange]);
  return <div className={pending ? "py-2" : undefined} aria-label={`${group.title} uploads`}>
    {pending > 0 && <h4 className="text-[13px] font-semibold text-ink">{group.title}</h4>}
    <ProjectFileUpload systemId={system.id} systemVersionId={system.workingVersionId}
      pickerRef={(input) => pickerRef(input && ((category) => {
        categoryChoice.current = category ?? null;
        input.click();
      }))} onQueueChange={reportQueue} categoryKeys={group.keys} categoryChoice={categoryChoice} />
  </div>;
}

export default function ProjectInputs({ system, files, loading, error, onRetry, onOpenFile, canContinue, analysisStarted, readOnly = false, uploadBlocked = false }) {
  const [category, setCategory] = useState("all");
  const [search, setSearch] = useState("");
  const [queues, setQueues] = useState({});
  const pickers = useRef({});
  const reportQueue = useCallback((id, pending, uploading) => {
    setQueues((current) => ({ ...current, [id]: { pending, uploading } }));
  }, []);
  const uploading = Object.values(queues).some((queue) => queue.uploading);
  const hasPending = Object.values(queues).some((queue) => queue.pending > 0);
  const ready = files.filter(isUsable).length;
  const groups = groupInputFiles(files);
  const populated = inputGroups.filter((group) => groups[group.id]?.length).length;
  const selected = inputGroups.find((group) => group.id === category);
  const categoryFiles = selected ? groups[selected.id] ?? [] : files;
  const query = search.trim().toLowerCase();
  const visibleFiles = categoryFiles.filter((file) => !query ||
    [file.name, file.sourceType, categoryOf(file).title].some((value) => value?.toLowerCase().includes(query)));
  const filters = [{ id: "all", title: "All documents", count: files.length },
    ...inputGroups.map((group) => ({ ...group, count: groups[group.id]?.length ?? 0 }))];
  const stats = [
    { label: "Total documents", value: files.length, icon: DocumentTextIcon, tone: "bg-blue-50 text-primary-ink" },
    { label: "Accepted", value: ready, icon: CheckCircleIcon, tone: "bg-success-50 text-success-700" },
    { label: "Categories with files", value: populated, suffix: `/ ${inputGroups.length}`, icon: Squares2X2Icon, tone: "bg-blue-50 text-primary-ink" },
  ];

  return <section className="flex min-h-0 min-w-0 flex-1 flex-col bg-surface">
    <PageHeader compact title="Inputs"
      subtitle="Upload the documents AIAE should use to prepare clarification questions." />
    <div data-lifecycle-scroll className="@container/inputs flex min-h-0 min-w-0 flex-1 flex-col overflow-y-auto px-5 py-5 sm:px-8 sm:pb-6">

      <dl className="mb-5 grid shrink-0 grid-cols-3 divide-x divide-line rounded-ctl border border-line bg-panel py-4" aria-label="Document summary">
        {stats.map(({ label, value, suffix, icon: Icon, tone }) => <div key={label}
          className="relative flex min-w-0 flex-col px-3 @min-[600px]/inputs:pr-5 @min-[600px]/inputs:pl-[68px]">
          <dt className="order-2 mt-1 text-[11px] leading-4 text-ink-3">{label}</dt>
          <dd className="order-1 text-[20px] leading-6 font-semibold tabular-nums text-ink">
            <span className={`absolute top-1/2 left-5 hidden h-9 w-9 -translate-y-1/2 place-items-center rounded-ctl @min-[600px]/inputs:grid ${tone}`}>
              <Icon className="h-[18px] w-[18px]" aria-hidden="true" {...ICON} />
            </span>
            {value}{suffix && <span className="ml-1 text-xs font-medium text-ink-3">{suffix}</span>}
          </dd>
        </div>)}
      </dl>

      {error && <p className="mb-4 rounded-ctl border border-danger-200 bg-danger-50 px-4 py-3 text-sm text-danger-700" role="alert">
        Could not load project documents. <button type="button" className="link" onClick={onRetry}>Retry</button>
      </p>}

      <div className="grid min-w-0 grow shrink-0 overflow-hidden rounded-ctl border border-line bg-panel @min-[800px]/inputs:grid-cols-[224px_minmax(0,1fr)]">
        <nav aria-label="Document categories" className="min-w-0 border-b border-line bg-panel p-3 @min-[800px]/inputs:border-r @min-[800px]/inputs:border-b-0">
          <h3 className="type-caption hidden px-2 pb-3 pt-1 font-semibold @min-[800px]/inputs:block">Document categories</h3>
          <div className="@min-[800px]/inputs:hidden">
            <Dropdown field full ariaLabel="Document category" selected={category} label={selected?.title ?? "All documents"}
              items={filters.map((item) => ({ id: item.id, label: item.title,
                detail: `${item.count} ${item.count === 1 ? "document" : "documents"}`,
                onSelect: () => setCategory(item.id) }))} />
          </div>
          <div className="hidden flex-col gap-1 @min-[800px]/inputs:flex">
            {filters.map((item) => {
              const active = category === item.id;
              const Icon = item.id === "all" ? Squares2X2Icon : FolderIcon;
              const queue = queues[item.id];
              return <button key={item.id} type="button" aria-pressed={active}
                onClick={() => setCategory(item.id)} className={`flex min-w-0 items-start gap-2.5 rounded-ctl px-2.5 py-3 text-left text-[13px] leading-5 transition-colors ${active
                  ? "bg-blue-50 font-semibold text-primary-ink" : "font-medium text-ink-2 hover:bg-n-100 hover:text-ink"}`}>
                <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                <span className="min-w-0 flex-1">{item.title}
                  {queue?.pending > 0 && <span className="mt-0.5 block text-xs font-normal text-ink-3">{queue.uploading ? "Uploading…" : `${queue.pending} not uploaded`}</span>}
                </span>
                <span className="shrink-0 text-xs leading-5 tabular-nums">{item.count}</span>
              </button>;
            })}
          </div>
        </nav>

        <section className="relative min-w-0" aria-labelledby="input-documents-title">
          <div className="border-b border-line px-4 py-4 @min-[600px]/inputs:px-5">
            <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0 flex-1 basis-48">
                <h3 id="input-documents-title" className="type-section-title">{selected?.title ?? "All documents"}</h3>
                <p className="type-subtitle mt-1">{selected?.description ??
                  `${files.length} ${files.length === 1 ? "document" : "documents"} across ${populated} ${populated === 1 ? "category" : "categories"}`}</p>
              </div>
              {!readOnly && <AddDocuments group={selected} pickers={pickers} disabled={uploading || uploadBlocked} />}
            </div>
            <p id="project-upload-guidance" className="type-caption mb-3 flex items-start gap-2">
              <InformationCircleIcon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              {uploadBlocked
                ? "Uploads are temporarily disabled while AI work is running for this project."
                : "Files upload when selected. Only add documents you can use for this project. Maximum 20 MB per file."}
            </p>
            <div className="relative">
              <MagnifyingGlassIcon className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-ink-3" aria-hidden="true" {...ICON} />
              <input type="search" aria-label="Search documents" placeholder="Search documents…" className="field pl-9"
                value={search} onChange={(event) => setSearch(event.target.value)} />
            </div>
          </div>

          <div className={hasPending ? "border-b border-line bg-n-25 px-4 py-3 @min-[600px]/inputs:px-5" : undefined}>
            {hasPending && <h3 className="mb-2 text-sm font-semibold text-ink">File uploads</h3>}
            {!readOnly && inputGroups.map((group) => <CategoryUpload key={group.id} group={group} system={system}
              pickerRef={(input) => { pickers.current[group.id] = input; }}
              pending={queues[group.id]?.pending} onQueueChange={reportQueue} />)}
          </div>

          {loading && <p className="px-5 py-4 text-sm text-ink-3" role="status">Loading project documents…</p>}
          {visibleFiles.length > 0 ? <>
            <div aria-hidden="true" className="hidden grid-cols-[minmax(0,1fr)_140px_128px] gap-4 border-b border-line bg-n-25 px-5 py-2 text-[11px] font-medium text-ink-3 @min-[600px]/inputs:grid">
              <span>Document name</span><span>Status</span><span className="text-right">Actions</span>
            </div>
            <ul className="divide-y divide-line">
              {visibleFiles.map((file) => {
                const type = typeOf(file.name);
                const status = file.removalPending ? { label: "Removal pending", tone: "warning" } : INTAKE_STATUS[statusOf(file)];
                const data = ["CSV", "XLS", "XLSX", "JSON"].includes(type);
                return <li key={file.id} className="grid min-w-0 grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-3 px-4 py-4 hover:bg-blue-25 @min-[600px]/inputs:grid-cols-[minmax(0,1fr)_140px_128px] @min-[600px]/inputs:px-5">
                  <div className="col-span-2 flex min-w-0 items-center gap-3 @min-[600px]/inputs:col-span-1">
                    <span aria-hidden="true" className={`grid h-10 w-10 shrink-0 place-items-center rounded-ctl text-[10px] font-semibold ${data ? "bg-success-50 text-success-700" : "bg-blue-50 text-primary-ink"}`}>
                      {type.length <= 4 ? type : <DocumentTextIcon className="h-4 w-4" {...ICON} />}
                    </span>
                    <div className="min-w-0 [overflow-wrap:anywhere]">
                      <p className="text-[13px] leading-5 font-medium text-ink">{file.name}</p>
                      <p className="type-caption mt-0.5">{[categoryOf(file).title, file.size].filter(Boolean).join(" · ")}</p>
                    </div>
                  </div>
                  <div><span className="tag shrink-0" data-tone={status.tone}>{status.label}</span></div>
                  <div className="flex items-center justify-end gap-1">
                    <PreviewButton name={file.name} onClick={() => onOpenFile(file)} />
                    {!readOnly && <DeleteDocument file={file} disabled={uploading} showLabel />}
                  </div>
                </li>;
              })}
            </ul>
          </> : !loading && !hasPending && <div className="flex min-h-56 flex-col items-center justify-center px-5 py-8 text-center">
            <DocumentTextIcon className="h-8 w-8 text-ink-3" aria-hidden="true" {...ICON} />
            <h4 className="mt-3 text-sm font-medium text-ink">{query ? "No matching documents" : selected ? "No documents in this category" : "Add your first project document"}</h4>
            <p className="type-subtitle mt-1 max-w-sm text-ink-3">{query ? "Try a different search or choose another category." : "Use Add files to select documents for the project."}</p>
            {query && <button type="button" className="btn btn--secondary mt-4" onClick={() => setSearch("")}>Clear search</button>}
          </div>}
          <p className="sr-only" role="status">{visibleFiles.length} matching {visibleFiles.length === 1 ? "document" : "documents"}</p>
        </section>
      </div>

    </div>
    <footer className="shrink-0 z-10 border-t border-line bg-surface px-4 py-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="type-subtitle flex items-center gap-2" role="status">
          {ready > 0 && !uploading && !hasPending && <CheckCircleIcon className="h-4 w-4 shrink-0 text-success-700" aria-hidden="true" {...ICON} />}
          {uploading ? "Uploading documents…" : hasPending ? "Retry or dismiss files that did not upload." : ready > 0
            ? `${ready} ${ready === 1 ? "document" : "documents"} ready for analysis` : "Upload at least one document to start clarification."}
        </p>
        {canContinue && !uploading && !hasPending ? <Link className="btn btn--primary" to={`/systems/${system.id}/context/clarification`}>
          {analysisStarted ? "Open clarification questions" : "Continue to clarification"}<ArrowRightIcon className="h-4 w-4" aria-hidden="true" />
        </Link> : <button type="button" className="btn btn--primary" disabled>Continue to clarification</button>}
      </div>
    </footer>
  </section>;
}
