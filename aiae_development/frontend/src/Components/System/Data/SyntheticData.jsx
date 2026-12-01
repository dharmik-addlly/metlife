import { useState } from "react";
import {
  ArrowDownTrayIcon,
  ArrowPathIcon,
  ArrowUpTrayIcon,
  CircleStackIcon,
  SparklesIcon,
} from "@heroicons/react/24/outline";
import PageHeader from "../../Layout/PageHeader";
import Dropdown from "../../../util/Dropdown";
import EmptyState from "../../../util/EmptyState";
import { dataModel } from "../../../data/mockData";
import { sampleTables } from "./syntheticPreview";

const ICON = { strokeWidth: 1.75 };
const PREPARATION_NOTE = "Approve the Interactive Prototype before generating, uploading or approving test data.";

export default function SyntheticData({ system }) {
  const [source, setSource] = useState("generated");
  const [tableId, setTableId] = useState("lead");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const tables = sampleTables(dataModel, system.marketCode);
  const selected = tables.find((table) => table.id === tableId) ?? tables[0];
  const rows = selected?.rows ?? [];
  const total = tables.reduce((count, table) => count + table.rows.length, 0);
  const pageCount = Math.max(1, Math.ceil(rows.length / pageSize));
  const currentPage = Math.min(page, pageCount);
  const start = (currentPage - 1) * pageSize;
  const end = Math.min(start + pageSize, rows.length);

  const selectTable = (id) => { setTableId(id); setPage(1); };
  const tableItems = tables.map((table) => ({
    id: table.id,
    label: `${table.title} (${source === "generated" ? table.rows.length : 0})`,
    onSelect: () => selectTable(table.id),
  }));

  const download = () => {
    const content = { sample: true, tables: Object.fromEntries(tables.map((table) => [table.id, table.rows])) };
    const url = URL.createObjectURL(new Blob([JSON.stringify(content, null, 2)], { type: "application/json" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `synthetic-test-data-${system.marketCode.toLowerCase()}-sample.json`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  return (
    <div className="mx-auto flex w-full min-w-0 max-w-[1500px] flex-col gap-4">
      <section className="card min-w-0 overflow-hidden">
        <PageHeader
          eyebrow="Dataset"
          title="Synthetic Test Data"
          subtitle="Generate data from your ER diagram or use an existing dataset."
          stats={[{ label: "Tables", value: tables.length }, { label: source === "generated" ? "Sample rows" : "Uploaded rows", value: source === "generated" ? total : 0 }]}
          approvalStatus="draft"
          approvalLabel="Awaiting prototype"
          system={system}
          extraActions={
            <button type="button" className="btn btn--secondary" onClick={download} disabled={source !== "generated" || !tables.length} title={source === "uploaded" ? "Upload a dataset before downloading it" : "Download the sample dataset"}>
              <ArrowDownTrayIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Download dataset
            </button>
          }
        />
      </section>

      <fieldset className="grid min-w-0 gap-3 md:grid-cols-2">
        <legend className="sr-only">Choose your test data</legend>
        {[
          { id: "generated", title: "AIAE generated", description: "50 sample rows per business table · 4 for reference tables", icon: SparklesIcon },
          { id: "uploaded", title: "Upload and use existing", description: "Excel (.xlsx, .xls), CSV and JSON", icon: ArrowUpTrayIcon },
        ].map(({ id, title, description, icon: Icon }) => (
          <label key={id} className={`flex min-w-0 cursor-pointer items-center gap-3 rounded-card border px-4 py-5 transition-colors focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-ai-600 sm:px-5 ${source === id ? "border-blue-600 bg-blue-25 ring-1 ring-blue-600" : "border-line bg-surface hover:border-line-strong"}`}>
            <input type="radio" name={`synthetic-source-${system.id}`} value={id} checked={source === id} onChange={() => setSource(id)} className="h-4 w-4 shrink-0 accent-primary" />
            <span className="grid h-10 w-10 shrink-0 place-items-center rounded-ctl bg-blue-50 text-blue-700"><Icon className="h-5 w-5" aria-hidden="true" {...ICON} /></span>
            <span className="min-w-0">
              <span className="block text-[14px] leading-5 font-semibold text-ink">{title}</span>
              <span className="mt-1 block text-[12px] leading-5 text-ink-3">{description}</span>
            </span>
          </label>
        ))}
      </fieldset>

      <p id="synthetic-preparation-note" className="text-[12px] leading-5 text-ink-3">{PREPARATION_NOTE}</p>

      <section className="card min-w-0 overflow-hidden" aria-labelledby="synthetic-preview-title">
        {source === "generated" ? (
          <>
            <header className="flex flex-col gap-4 border-b border-line px-4 py-5 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2 text-[12px] leading-5 text-ink-3"><span className="tag" data-tone="info">AIAE generated</span><span>Sample dataset · {total} records</span></div>
                <h3 id="synthetic-preview-title" className="mt-3 text-[17px] leading-6 font-semibold text-ink">Data preview</h3>
                <p className="mt-1 text-[13px] leading-5 text-ink-3">{rows.length} records in {selected?.title ?? "the selected table"} · Rows {rows.length ? start + 1 : 0}–{end}</p>
              </div>
              <div className="flex w-full flex-wrap items-center gap-2 lg:w-auto lg:justify-end">
                <button type="button" disabled title={PREPARATION_NOTE} aria-describedby="synthetic-preparation-note" className="btn btn--secondary min-h-10">
                  <ArrowPathIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />Regenerate
                </button>
                <div className="w-full min-w-0 sm:w-[240px]">
                  <Dropdown field full ariaLabel="Preview ER table" label={selected ? `${selected.title} (${rows.length})` : "No tables"} selected={selected?.id} items={tableItems} disabled={!tables.length} />
                </div>
              </div>
            </header>
            {selected ? (
              <div className="max-w-full overflow-x-auto overscroll-x-contain" tabIndex={0} role="region" aria-label={`${selected.title} sample data preview`}>
                <table className="w-max min-w-full border-collapse text-left">
                  <caption className="sr-only">{selected.title} sample data · Rows {rows.length ? start + 1 : 0}–{end} of {rows.length}</caption>
                  <thead className="border-b border-line bg-n-25">
                    <tr><th scope="col" className="eyebrow whitespace-nowrap px-4 py-3">Row</th>{selected.fields.map((field) => <th key={field.id} scope="col" title={field.label} className="eyebrow whitespace-nowrap px-4 py-3">{field.id}</th>)}</tr>
                  </thead>
                  <tbody>
                    {rows.slice(start, end).map((row, index) => (
                      <tr key={start + index} className="border-b border-line last:border-b-0 hover:bg-n-25">
                        <th scope="row" className="whitespace-nowrap px-4 py-3 text-[12px] leading-5 font-medium text-ink-3 tabular-nums">{start + index + 1}</th>
                        {selected.fields.map((field) => <td key={field.id} className="whitespace-nowrap px-4 py-3 font-mono text-[12px] leading-5 text-ink-2">{String(row[field.id] ?? "—")}</td>)}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <EmptyState icon={CircleStackIcon} title="No tables to preview" description="Your ER diagram will provide the tables and columns for this dataset." className="border-0" />}
            <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-4 py-3 sm:px-6">
              <span role="status" aria-live="polite" className="text-[12px] leading-5 text-ink-3">{rows.length ? start + 1 : 0}–{end} of {rows.length} records</span>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[12px] text-ink-3">Rows</span>
                <Dropdown ariaLabel="Rows per page" label={`${pageSize}`} selected={pageSize} width={100} className="btn--secondary min-h-10" items={[10, 25, 50].map((size) => ({ id: size, label: `${size}`, onSelect: () => { setPageSize(size); setPage(1); } }))} />
                <button type="button" className="btn btn--secondary min-h-10" onClick={() => setPage(currentPage - 1)} disabled={currentPage === 1}>Previous</button>
                <button type="button" className="btn btn--secondary min-h-10" onClick={() => setPage(currentPage + 1)} disabled={currentPage === pageCount}>Next</button>
              </div>
            </footer>
          </>
        ) : (
          <>
            <header className="border-b border-line px-4 py-5 sm:px-6"><h3 id="synthetic-preview-title" className="text-[17px] leading-6 font-semibold text-ink">Upload and use existing</h3><p className="mt-1 text-[13px] leading-5 text-ink-3">Use ER table and column names. For a workbook, use one worksheet per table.</p></header>
            <div className="grid min-w-0 gap-4 px-4 py-5 sm:px-6 lg:grid-cols-2">
              <div className="min-w-0"><p className="label mb-2">Table for a CSV or JSON array</p><Dropdown field full ariaLabel="Upload ER table" label={selected?.title ?? "No tables"} selected={selected?.id} items={tableItems.map((item) => ({ ...item, label: tables.find((table) => table.id === item.id).title }))} disabled={!tables.length} /></div>
              <div className="min-w-0"><label htmlFor="synthetic-upload-file" className="label mb-2 block">Dataset file</label><input id="synthetic-upload-file" type="file" accept=".xlsx,.xls,.csv,.json" disabled aria-describedby="synthetic-preparation-note synthetic-upload-formats" className="field w-full min-w-0 text-[12px] file:mr-3 file:rounded-ctl file:border-0 file:bg-n-100 file:px-3 file:py-1 file:text-[12px] file:font-medium file:text-ink-2" /></div>
              <p id="synthetic-upload-formats" className="text-[12px] leading-5 text-ink-3 lg:col-span-2">Excel (.xlsx, .xls), CSV or JSON · Maximum 2 MB.</p>
            </div>
            <EmptyState icon={ArrowUpTrayIcon} title="Uploaded data will appear here" description="Choose an existing dataset after the Interactive Prototype is approved." className="rounded-none border-0 border-t border-line bg-n-25" />
          </>
        )}
        <footer className="flex flex-wrap items-center justify-end gap-2 border-t border-line px-4 py-4 sm:px-6">
          <button type="button" disabled className="btn btn--secondary" aria-describedby="synthetic-preparation-note">Request changes</button>
          <button type="button" disabled className="btn btn--approve" aria-describedby="synthetic-preparation-note">Approve</button>
        </footer>
      </section>
    </div>
  );
}
