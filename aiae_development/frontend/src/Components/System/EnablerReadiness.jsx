import { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowDownTrayIcon,
  ArrowRightIcon,
  CheckBadgeIcon,
  ClipboardDocumentIcon,
  ExclamationTriangleIcon,
  EyeIcon,
  TicketIcon,
} from "@heroicons/react/24/outline";

import Drawer from "../../util/Drawer";
import FilterBar from "../../util/FilterBar";
import Pagination, { usePagination } from "../../util/Pagination";
import { SettingsPanel, SettingsTable } from "../settings/SettingsPanel";
import { istStamp } from "./Requirement/repositoryProgress";
import {
  enablerStore,
  blockersFor,
  enablerSummary,
  statusOf,
} from "./enablerProgress";
import { currentUser, enablerNeeded } from "../../data/mockData";

const ICON = { strokeWidth: 1.75 };

const STATUS = {
  "not-raised": { label: "Not raised", tone: "warning" },
  requested: { label: "Requested", tone: "info" },
  granted: { label: "Granted", tone: "ai" },
  verified: { label: "Verified", tone: "success" },
  expired: { label: "Expired", tone: "danger" },
};

const GATE_LABEL = {
  all: "All gates",
  metlife: "Onboarding",
  design: "Design",
  build: "Build",
  test: "Test",
  demo: "Demo",
};

const LABEL_GATE = Object.fromEntries(
  Object.entries(GATE_LABEL).map(([key, label]) => [label, key]),
);

const STATUS_OPTIONS = ["All statuses", "Not verified", ...Object.values(STATUS).map((s) => s.label)];

const defaults = {
  q: "",
  gate: "All gates",
  status: "All statuses",
};

const filterFields = [
  {
    key: "q",
    type: "search",
    label: "Search enabler items",
    placeholder: "Search items, owners, teams…",
  },
  {
    key: "gate",
    type: "select",
    label: "Gate",
    options: Object.values(GATE_LABEL),
  },
  {
    key: "status",
    type: "select",
    label: "Status",
    options: STATUS_OPTIONS,
  },
];

const head = ["Item", "Status", "Needed before", "Owner", "Actions"];

function csvCell(value) {
  return `"${String(value ?? "").replaceAll('"', '""')}"`;
}

function downloadCsv(records) {
  const headRow = ["Ticket", "Action", "Item", "MetLife owner", "Scope", "Target date", "Escalation", "Status", "Grant evidence", "Verification", "Expiry", "Needed before"];
  const rows = records.map((r) => [
    r.ticket || r.id,
    r.action,
    r.title,
    r.owner,
    r.scope,
    r.targetDate,
    r.escalation,
    STATUS[statusOf(r)].label,
    r.evidence,
    r.verification,
    r.expiry,
    enablerNeeded[r.needed],
  ]);
  const csv = [headRow, ...rows].map((r) => r.map(csvCell).join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = "enabler-readiness-record.csv";
  a.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 500);
}

function RecordDrawer({ record, onClose }) {
  const [copied, setCopied] = useState(false);
  const status = statusOf(record);
  const statusMeta = STATUS[status];
  const blocksBuild = record.needed === "build" && status !== "verified";

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(record.message || "");
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  return (
    <Drawer
      title={record.id}
      description={record.title}
      onClose={onClose}
      width={640}
      header={
        <div className="flex flex-wrap items-center gap-2">
          <span className="tag" data-tone={statusMeta.tone}>{statusMeta.label}</span>
          <span className="tag">{record.category}</span>
          {record.action && <span className="tag">Checklist action {record.action}</span>}
          {record.source === "stage04" && <span className="tag" data-tone="ai">From Stage 04</span>}
          {blocksBuild && <span className="tag" data-tone="warning">Pauses Build</span>}
        </div>
      }
      footer={
        <button type="button" className="btn btn--primary" onClick={onClose}>
          Done
        </button>
      }
    >
      <div className="space-y-5">
        <section>
          <p className="eyebrow">What MetLife needs to do</p>
          <p className="mt-1.5 text-[15px] leading-6 font-semibold text-ink">
            {record.summary}
          </p>
        </section>

        <section className="rounded-ctl border border-line bg-n-25 p-4">
          <p className="eyebrow">Prepared request</p>
          <p className="mt-1 text-[14px] leading-5 font-semibold text-ink">
            {record.team}
          </p>
          <p className="mt-2 whitespace-pre-wrap text-[13px] leading-6 text-ink-2">
            {record.message}
          </p>
          <button type="button" onClick={copy} className="btn btn--secondary btn--sm mt-3">
            <ClipboardDocumentIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
            {copied ? "Copied" : "Copy request text"}
          </button>
        </section>

        <section>
          <p className="eyebrow">Record at a glance</p>
          <dl className="mt-2 grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Detail label="Needed before" value={enablerNeeded[record.needed]} />
            <Detail label="Owner" value={record.owner || "Not named"} />
            <Detail label="Team" value={record.team} />
            <Detail label="Source" value={record.source === "stage04" ? "Stage 04" : "Intake"} />
            <Detail label="Category" value={record.category} />
            <Detail label="Checklist action" value={record.action ? record.action : "—"} />
          </dl>
        </section>

        {blocksBuild && (
          <p className="rounded-ctl border border-warning-200 bg-warning-50 px-4 py-3 text-[13px] leading-5 text-warning-700">
            <strong className="font-semibold">This item pauses Build.</strong>{" "}
            A ticket or target date is not access; Build stays paused until this is Verified.
          </p>
        )}

        <p className="border-t border-line pt-4 text-[12px] leading-5 text-ink-3">
          Record ticket references and approved evidence only. Never paste production data,
          production credentials or production endpoints.
        </p>
      </div>
    </Drawer>
  );
}

function Detail({ label, value }) {
  return (
    <div className="rounded-ctl border border-line bg-surface px-3 py-2">
      <dt className="text-[11px] leading-4 font-semibold uppercase tracking-[0.05em] text-ink-3">
        {label}
      </dt>
      <dd className="mt-0.5 text-[13px] leading-5 text-ink">{value}</dd>
    </div>
  );
}

/**
 * Enabler readiness: one MetLife-led record of access, registration and
 * environments, open from every stage. Only the activity a row is needed
 * before pauses while the row is open.
 */
export default function EnablerReadiness({ system }) {
  const navigate = useNavigate();
  const { baseline, records } = enablerStore.use(system.id);
  const [detailsId, setDetailsId] = useState(null);
  const [filters, setFilters] = useState(defaults);

  const summary = enablerSummary(records);
  const buildBlockers = blockersFor(records, "build");
  const buildPaused = buildBlockers.length > 0 || !baseline.confirmed;
  const verifiedPercent = summary.total ? Math.round((summary.verified / summary.total) * 100) : 0;

  const visible = records.filter((record) => {
    const q = filters.q.trim().toLowerCase();
    const gate = LABEL_GATE[filters.gate] ?? "all";
    const status = statusOf(record);

    if (gate !== "all" && record.needed !== gate) return false;
    if (filters.status === "Not verified" && status === "verified") return false;
    if (filters.status !== "All statuses" && filters.status !== "Not verified" && STATUS[status].label !== filters.status) return false;
    if (q) {
      const haystack = `${record.id} ${record.title} ${record.category} ${record.team} ${record.summary} ${record.owner}`.toLowerCase();
      if (!haystack.includes(q)) return false;
    }
    return true;
  });

  const { page, pageCount, pageSize, setPageSize, from, to, setPage } =
    usePagination(visible.length, filters);
  const rows = visible.slice(from, to);

  const detailsRecord = detailsId
    ? records.find((record) => record.id === detailsId) ?? null
    : null;

  const toggleBaseline = (confirmed) =>
    enablerStore.write(system.id, (current) => ({
      ...current,
      baseline: confirmed
        ? { confirmed: true, by: currentUser.name, at: istStamp() }
        : { confirmed: false, by: null, at: null },
    }));

  return (
    <main className="mx-auto flex w-full max-w-[1500px] flex-col gap-4 pb-8 text-ink">
      <section className="card">
        <div className="grid gap-6 px-5 py-5 sm:px-6 xl:grid-cols-[minmax(0,1fr)_360px] xl:items-start">
          <div className="min-w-0">
            <p className="eyebrow">MetLife · Access &amp; enablers</p>
            <h1 className="mt-1.5 text-[26px] font-semibold leading-8 tracking-[-0.02em] text-ink">
              Enabler readiness
            </h1>
            <p className="mt-2 max-w-[680px] text-[13px] leading-6 text-ink-2">
              MetLife raises and owns every ticket here. AIAE tracks them so nothing stalls unseen. Only the work an item is needed before pauses while it is open.
            </p>
            <p className="mt-2 max-w-[680px] text-[12px] leading-5 text-ink-3">
              Actions 01–05 start during intake and context work. Actions 06–07
              start after Stage 04 acceptance and are recorded in MetLife
              validation M1. Stage 04 adds the exact model, tool, network,
              artifact-store and development-environment needs here.
            </p>
          </div>

          <aside
            className={`rounded-card border p-4 ${
              buildPaused ? "border-warning-200 bg-warning-50" : "border-success-200 bg-success-50"
            }`}
            aria-label="Build gate"
          >
            <div className="flex items-start justify-between gap-3">
              <div className="flex min-w-0 items-start gap-2">
                {buildPaused ? (
                  <ExclamationTriangleIcon className="mt-0.5 h-5 w-5 shrink-0 text-warning-600" aria-hidden="true" {...ICON} />
                ) : (
                  <CheckBadgeIcon className="mt-0.5 h-5 w-5 shrink-0 text-success-600" aria-hidden="true" {...ICON} />
                )}
                <div>
                  <p className="eyebrow">Build gate</p>
                  <p className="mt-1 text-[15px] leading-5 font-semibold text-ink">
                    {buildBlockers.length
                      ? `Waiting on ${buildBlockers.map((r) => r.id).join(", ")}`
                      : !baseline.confirmed
                        ? "Platform baseline needed"
                        : "Build access verified"}
                  </p>
                </div>
              </div>
              <span className="tag shrink-0" data-tone={buildPaused ? "warning" : "success"}>
                {buildPaused ? "Paused" : "Ready"}
              </span>
            </div>

            <div className="mt-3 flex items-center gap-2">
              <div
                className="h-1.5 flex-1 overflow-hidden rounded-full bg-n-100"
                role="progressbar"
                aria-label="Enablers verified"
                aria-valuenow={summary.verified}
                aria-valuemin={0}
                aria-valuemax={summary.total}
              >
                <div
                  className="h-full rounded-full bg-primary transition-[width] duration-500"
                  style={{ width: `${verifiedPercent}%` }}
                />
              </div>
              <span className="text-[11px] font-semibold text-ink-3 tabular-nums">
                {summary.verified}/{summary.total}
              </span>
            </div>

            <p className="mt-3 text-[12px] leading-5 text-ink-2">
              A ticket or target date is not access. Build stays paused until every item it needs is Verified and the platform baseline is confirmed. AIAE does not grant permissions, so use MetLife's approved process.
            </p>
            <p className="mt-1.5 text-[11px] leading-4 text-ink-3">
              Keep production data, credentials and endpoints out of this record. Record ticket references and approved evidence only; never paste secrets.
            </p>

            <button
              type="button"
              onClick={() => navigate(`/systems/${system.id}/plan/tests`)}
              className="btn btn--primary btn--sm mt-3 w-full sm:w-auto"
            >
              Continue to test scenarios
              <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            </button>
          </aside>
        </div>

        <div className="border-t border-line px-5 py-4 sm:px-6">
          <label className="flex flex-wrap items-start justify-between gap-3 rounded-ctl border border-line bg-n-25 px-4 py-3">
            <span className="flex items-start gap-2 text-[13px] leading-5 text-ink">
              <input
                type="checkbox"
                className="check mt-0.5 shrink-0"
                checked={baseline.confirmed}
                onChange={(event) => toggleBaseline(event.target.checked)}
              />
              <span>
                <span className="font-semibold">Platform baseline confirmed</span>
                <span className="block text-[12px] text-ink-3">
                  Done once for the platform, with MetLife. {baseline.confirmed ? `Confirmed by ${baseline.by} · ${baseline.at}` : "Not confirmed yet. Build stays paused until it is confirmed."}
                </span>
              </span>
            </span>
            <span className="tag shrink-0" data-tone={baseline.confirmed ? "success" : "warning"}>
              {baseline.confirmed ? "Confirmed" : "Pending"}
            </span>
          </label>
        </div>
      </section>

      <SettingsPanel
        title="Enabler record"
        description={`${records.length} items · access and environments are tracked from every stage.`}
        actions={
          <>
            <FilterBar
              fields={filterFields}
              value={filters}
              onChange={(key, value) => setFilters((current) => ({ ...current, [key]: value }))}
              onClear={() => setFilters(defaults)}
              label="Filter"
              width={360}
            />
            <button
              type="button"
              className="btn btn--secondary"
              onClick={() => downloadCsv(records)}
            >
              <ArrowDownTrayIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Export record
            </button>
          </>
        }
      >
        <SettingsTable rowOffset={from} head={head} minWidth={900}>
          {rows.length === 0 ? (
            <tr>
              <td colSpan={head.length} className="px-5 py-10 text-center text-[13px] text-ink-3">
                No enabler items match these filters.
              </td>
            </tr>
          ) : (
            rows.map((record) => {
              const status = statusOf(record);
              const blocksBuild = record.needed === "build" && status !== "verified";

              return (
                <tr
                  key={record.id}
                  className="cursor-pointer border-b border-line last:border-0 hover:bg-blue-25"
                  onClick={() => setDetailsId(record.id)}
                >
                  <td className="px-5 py-3">
                    <span className="flex min-w-0 items-center gap-2.5">
                      <span
                        aria-hidden="true"
                        className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-blue-50 text-blue-600"
                      >
                        <TicketIcon className="h-4 w-4" {...ICON} />
                      </span>
                      <span className="min-w-0">
                        <span className="flex items-center gap-2">
                          <span className="truncate text-sm leading-5 font-semibold text-ink" title={record.title}>
                            {record.title}
                          </span>
                        </span>
                        <span className="eyebrow block truncate">
                          {record.id} · {record.category}
                        </span>
                      </span>
                    </span>
                  </td>

                  <td className="px-5 py-3">
                    <span className="flex flex-wrap items-center gap-1.5">
                      <span className="tag" data-tone={STATUS[status].tone}>
                        {STATUS[status].label}
                      </span>
                      {blocksBuild && (
                        <span className="tag" data-tone="warning">
                          Pauses Build
                        </span>
                      )}
                    </span>
                  </td>

                  <td className="px-5 py-3 text-[13px] leading-5 whitespace-nowrap text-ink-2">
                    {enablerNeeded[record.needed]}
                  </td>

                  <td className="max-w-[220px] px-5 py-3 text-[13px] leading-5 text-ink-2">
                    <span className="block truncate" title={record.owner || "No MetLife owner yet"}>
                      {record.owner || "No MetLife owner yet"}
                    </span>
                  </td>

                  <td className="px-5 py-3">
                    <span className="flex items-center justify-end gap-1">
                      <button
                        type="button"
                        aria-label={`View ${record.id}`}
                        className="icon-btn"
                        onClick={(event) => {
                          event.stopPropagation();
                          setDetailsId(record.id);
                        }}
                      >
                        <EyeIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
                      </button>
                    </span>
                  </td>
                </tr>
              );
            })
          )}
        </SettingsTable>

        <Pagination
          page={page}
          pageCount={pageCount}
          from={from}
          to={to}
          total={visible.length}
          pageSize={pageSize}
          onPage={setPage}
          onPageSize={setPageSize}
          noun="items"
        />
      </SettingsPanel>

      {detailsRecord && (
        <RecordDrawer
          record={detailsRecord}
          onClose={() => setDetailsId(null)}
        />
      )}
    </main>
  );
}
