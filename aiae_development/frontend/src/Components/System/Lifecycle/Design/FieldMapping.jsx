import { memo, useId, useState } from "react";
import Dropdown from "../../../../util/Dropdown.jsx";
import InfoButton from "../../../../util/InfoButton.jsx";
import NumberedTable from "../../../../util/NumberedTable.jsx";
import BoundedTable from "../Shared/BoundedTable.jsx";
import LifecycleActions from "../Shared/LifecycleActions.jsx";
import { filterMappingRows, mappingRows, mappingSourceOptions } from "./mappingPresentation.js";

function MappingStatus({ row }) {
  return <span className="tag" data-tone={row.tone}>{row.label}</span>;
}

const dataSourceLabel = "Where the app gets the data";
const mappingColumns = [
  [dataSourceLabel, "The part of the proposed app that supplies the field, such as a user account or a task log. This is separate from the document that describes the requirement."],
  ["Destination", "Where the app puts the value after it gets it, such as a field on a user account or in task history."],
  ["What happens", "Whether the app keeps the value as it is, changes it, or follows a rule when the value is missing."],
  ["Status", "How well the sources support this mapping. Supported by sources does not mean the mapping has already been built."],
];

export const MappingReview = memo(function MappingReview({ value, sources = [], files = [] }) {
  const [search, setSearch] = useState("");
  const [source, setSource] = useState("");
  const [decisionsOnly, setDecisionsOnly] = useState(false);
  const [showColumnHelp, setShowColumnHelp] = useState(false);
  const citationId = useId();
  const rows = mappingRows(value, sources, files);
  const decisionCount = rows.filter((row) => row.needsDecision).length;
  const filtered = filterMappingRows(rows, search, decisionsOnly && decisionCount > 0)
    .filter((row) => !source || row.source_id === source);
  const sourceOptions = mappingSourceOptions(rows);
  const mobileLabel = "type-caption block font-medium sm:hidden";
  return <section className="card overflow-hidden" aria-label="Field mappings review">
    <div className="flex min-w-0 flex-wrap items-center gap-3 border-b border-line px-4 py-3">
      <div className="flex shrink-0 items-center gap-1.5">
        <h3 className="type-section-title">Excel view</h3>
        <InfoButton title="Field mapping"
          what="Review where the app gets and saves each field. The first column shows the proposed app data source, such as a user account or task log. A listed source may not exist yet."
          actionLabel="Questions and review items"
          action="Open Questions to read and answer decisions. Unmapped fields and other context are under Notes." />
      </div>
      {rows.length > 0 && <>
        <label className="min-w-0 flex-1 basis-[220px] sm:max-w-[320px]">
          <span className="sr-only">Find a field</span>
          <input type="search" className="field block w-full" placeholder="Search field, source, or rule" value={search} onChange={(event) => setSearch(event.target.value)} />
        </label>
        {sourceOptions.length > 1 && <div className="min-w-0 flex-1 basis-[180px] sm:max-w-[220px]">
          <Dropdown field full ariaLabel="Filter by app data source" selected={source}
            label={sourceOptions.find(([id]) => id === source)?.[1] ?? "All sources"}
            items={[{ id: "", label: "All sources", onSelect: () => setSource("") },
              ...sourceOptions.map(([id, name]) => ({ id, label: name, onSelect: () => setSource(id) }))]} />
        </div>}
        {decisionCount > 0 && <label className="flex min-h-9 cursor-pointer items-center gap-2 text-[13px] font-medium text-ink-2">
          <input type="checkbox" className="h-4 w-4 accent-primary" checked={decisionsOnly} onChange={(event) => setDecisionsOnly(event.target.checked)} />
          Only items to review ({decisionCount})
        </label>}
      </>}
      <LifecycleActions />
      <div className="ml-auto flex shrink-0 flex-wrap items-center gap-3">
        <p className="type-caption tabular-nums" role="status">{filtered.length === rows.length ? rows.length : `${filtered.length} of ${rows.length}`} {rows.length === 1 ? "mapping" : "mappings"}</p>
      </div>
    </div>
    {filtered.length > 0 && <div className="border-b border-line px-5 py-3 text-[13px] text-ink-2 sm:hidden" data-mapping-column-help>
      <button type="button" className="link font-medium" aria-expanded={showColumnHelp}
        aria-controls={`${citationId}-column-help`} onClick={() => setShowColumnHelp((shown) => !shown)}>Column help</button>
      <ul id={`${citationId}-column-help`} hidden={!showColumnHelp} className="mt-1 divide-y divide-line">
        {mappingColumns.map(([label, explanation]) => <li key={label} className="flex items-center justify-between gap-3">
          <span>{label}</span>
          <InfoButton title={label} what={explanation} />
        </li>)}
      </ul>
    </div>}
    {filtered.length ? <BoundedTable resetKey={`${source}:${decisionsOnly}:${search}`} noun="mappings" showSinglePage={false} fitToViewport={false}>
      <NumberedTable role="table" aria-label="Field mappings" className="block w-full border-collapse text-left text-ui sm:table">
        <thead role="rowgroup" className="sr-only sm:not-sr-only sm:table-header-group">
          <tr role="row" className="border-b border-line bg-n-25">
            {mappingColumns.map(([label, explanation]) => <th role="columnheader" key={label} scope="col" aria-label={label} className="eyebrow whitespace-nowrap px-5 py-2.5">
              <span className="inline-flex items-center gap-1">
                <span>{label}</span>
                <span className="hidden sm:inline-flex"><InfoButton title={label} what={explanation} /></span>
              </span>
            </th>)}
          </tr>
        </thead>
        <tbody role="rowgroup" className="block sm:table-row-group">
          {filtered.map((row, index) => {
            const previous = filtered[index - 1];
            const startsGroup = previous?.source_id !== row.source_id || previous?.needsDecision !== row.needsDecision;
            return <tr role="row" key={row.mapping_id} className={`grid gap-2 border-b border-line px-4 py-3 hover:bg-blue-25 [overflow-wrap:anywhere] sm:table-row sm:p-0 ${index > 0 && startsGroup ? "border-t-2 border-t-line-strong" : ""}`}>
              <th role="rowheader" scope="row" className="min-w-0 text-left font-normal sm:w-[24%] sm:px-5 sm:py-3 sm:align-top">
                <p aria-hidden="true" className={mobileLabel}>{dataSourceLabel}</p>
                <p className="text-[14px] leading-5 font-semibold text-ink" title={row.source_field}>{row.sourceLabel}</p>
                <p className="type-caption mt-1" title={row.sourceName}>{row.sourceDisplayName}</p>
                {row.sourceFileNames.filter(name => name !== row.sourceDisplayName).map(name => (
                  <p key={name} className="type-caption mt-1 text-ink-3" title={name}>Source file: {name}</p>
                ))}
              </th>
              <td role="cell" className="min-w-0 sm:w-[23%] sm:px-5 sm:py-3 sm:align-top">
                <p aria-hidden="true" className={mobileLabel}>Destination</p>
                <p className="text-[14px] leading-5 font-semibold text-ink" title={row.target_field}>{row.targetLabel}</p>
                <p className="type-caption mt-1" title={row.targetName}>{row.targetDisplayName}</p>
              </td>
              <td role="cell" className="min-w-0 text-ui text-ink-2 sm:w-[36%] sm:px-5 sm:py-3 sm:align-top">
                <span aria-hidden="true" className={mobileLabel}>What happens</span>{row.rule}
                {row.missingRule && row.missingRule !== row.rule && <p className="type-caption mt-1"><span className="font-medium text-ink">If missing</span> · {row.missingRule}</p>}
              </td>
              <td role="cell" className="sm:px-5 sm:py-3 sm:align-top">
                <MappingStatus row={row} />
              </td>
            </tr>;
          })}
        </tbody>
      </NumberedTable>
    </BoundedTable> : <p className="hint px-5 py-4" role="status">{rows.length ? "No mappings match your search or filter." : value?.mapping_not_applicable_reason ? `Not applicable: ${value.mapping_not_applicable_reason}` : "No field mappings are recorded for this version."}</p>}
  </section>;
});
