import { useState } from "react";
import Dropdown from "../../../../util/Dropdown.jsx";
import BoundedTable from "../Shared/BoundedTable.jsx";
import LifecycleActions from "../Shared/LifecycleActions.jsx";
import { RequestChangesIcon } from "../Shared/RequestChangesButton.jsx";
import { titleizeKey } from "../../../../features/systems/systemMappers.js";
import { SettingsPanel, SettingsTable } from "../../../settings/SettingsPanel.jsx";

function Table({ label, resetKey = label, columns, rows, noun = "rows", fillViewport = false, footer, primaryColumn, rowActions }) {
  return (
    <BoundedTable resetKey={resetKey} noun={noun} fillViewport={fillViewport} footer={footer}>
      <SettingsTable ariaLabel={label} head={rowActions ? [...columns, "Changes"] : columns}>
          {rows.map((row, index) => (
            <tr key={index} className="border-b border-line align-top last:border-0 hover:bg-blue-25">
              {row.map((value, column) => {
                const primary = column === primaryColumn;
                const identifier = /^(id|.*_id)$/i.test(columns[column]);
                const Cell = primary ? "th" : "td";
                const typography = primary ? "text-[14px] leading-5 font-semibold text-ink"
                  : identifier ? "font-mono text-[12px] leading-4 font-normal text-ink-3" : "text-ui font-normal text-ink-2";
                return <Cell key={column} scope={primary ? "row" : undefined}
                  className={`px-5 py-3 text-left ${typography} ${/^(id|.*_id|email|.*_at)$/i.test(columns[column]) ? "whitespace-nowrap" : ""}`}>
                  {typeof value === "boolean" ? (value ? "Yes" : "No") : value ?? "—"}
                </Cell>;
              })}
              {rowActions && <td className="px-3 py-2">{rowActions(index)}</td>}
            </tr>
          ))}
      </SettingsTable>
    </BoundedTable>
  );
}

export function DatasetReview({ value, entities = [], onRequest }) {
  const [tableId, setTableId] = useState(value.tables[0]?.entity_id ?? "");
  const names = new Map(entities.map((entity) => [entity.entity_id, entity.name]));
  const tables = value.tables.map((item, index) => ({
    ...item,
    name: names.get(item.entity_id)?.trim() || `Table ${index + 1}`,
    recordLabel: `${item.rows.length} ${item.rows.length === 1 ? "record" : "records"}`,
  }));
  const table = tables.find((item) => item.entity_id === tableId) ?? tables[0];
  if (!table) return (
    <SettingsPanel title={value.title} description="No stored tables required" actions={<LifecycleActions />}>
      <p className="px-5 py-4 text-sm text-ink-2">The approved data design does not require stored records. Tests may still provide inputs when they run.</p>
    </SettingsPanel>
  );
  const recordCount = value.tables.reduce((total, item) => total + item.rows.length, 0);
  return (
    <SettingsPanel title={value.title}
      description={`${recordCount} ${recordCount === 1 ? "record" : "records"} · ${titleizeKey(value.origin)}`}
      className="[&>div:first-child>div:last-child]:max-w-full"
      actions={<div className="flex min-w-0 flex-wrap items-center gap-2">
          <div className="min-w-0 max-w-full">
            <Dropdown field align="end" width={360} ariaLabel={`Dataset table: ${table.name}, ${table.recordLabel}`}
              className="h-auto min-h-9 py-1.5 [&>span]:[overflow-wrap:anywhere] [&>span]:whitespace-normal"
              panelClassName="min-w-0! [&_.truncate]:[overflow-wrap:anywhere] [&_.truncate]:whitespace-normal"
              selected={table.entity_id} label={`${table.name} · ${table.recordLabel}`}
              items={tables.map((item) => ({ id: item.entity_id, label: `${item.name} · ${item.recordLabel}`,
                onSelect: () => setTableId(item.entity_id) }))} />
          </div>
        <LifecycleActions /></div>}>
      {value.scenario_coverage?.some((item) => item.seed_mode === "isolated") && <p className="border-b border-line px-5 py-3 text-ui text-ink-3">These records support separate test scenarios. Each scenario starts with its assigned records in a clean test environment.</p>}
      <Table label={table.name} resetKey={table.entity_id} columns={table.columns} rows={table.rows} noun="records" fillViewport
        rowActions={onRequest && ((index) => {
          const row = index + 1;
          const target = table.entity_id + "/" + row;
          const choose = (column) => onRequest({ id: column ? target + "/" + column : target,
            name: [table.name, "Row " + row, column].filter(Boolean).join(" · ") });
          return <Dropdown iconOnly label="Request changes" ariaLabel={"Request changes to row " + row}
            icon={RequestChangesIcon} align="end" width={240}
            items={[{ id: "whole-row", label: "Entire row", onSelect: () => choose() },
              ...table.columns.filter((name) => name && !name.includes("/")).map((name) =>
                ({ id: "column-" + name, label: name, onSelect: () => choose(name) }))]} />;
        })}
        primaryColumn={table.columns.findIndex((column) => /^(full_name|name|title|label|display_name)$/i.test(column))}
        footer={table.record_count_rationale && <p className="border-t border-line px-5 py-3.5 text-ui text-ink-3">{table.record_count_rationale}</p>} />
    </SettingsPanel>
  );
}
