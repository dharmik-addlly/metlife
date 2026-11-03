import { useState } from "react";
import {
  ArrowDownTrayIcon,
  ChevronDownIcon,
  ClipboardDocumentIcon,
  ExclamationTriangleIcon,
  ShieldCheckIcon,
} from "@heroicons/react/24/outline";

import Dropdown from "../../util/Dropdown";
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

/** What each status needs recorded before a record may move to it. */
const REQUIRED = {
  requested: [
    ["ticket", "ticket ID"],
    ["owner", "MetLife owner"],
    ["scope", "scope"],
    ["targetDate", "target date"],
    ["escalation", "escalation path"],
  ],
  granted: [
    ["evidence", "grant evidence"],
    ["expiry", "expiry date"],
  ],
  verified: [["verification", "verification result"]],
};
const RANK = ["not-raised", "requested", "granted", "verified"];

function missingFor(draft) {
  const target = draft.status;
  const upTo = RANK.slice(1, RANK.indexOf(target) + 1);

  return upTo.flatMap((step) =>
    REQUIRED[step].filter(([key]) => !String(draft[key] ?? "").trim()),
  );
}

function csvCell(value) {
  return `"${String(value ?? "").replaceAll('"', '""')}"`;
}

function downloadCsv(records) {
  const head = ["Ticket", "Action", "Item", "MetLife owner", "Scope", "Target date", "Escalation", "Status", "Grant evidence", "Verification", "Expiry", "Needed before"];
  const rows = records.map((r) => [
    r.ticket || r.id, r.action, r.title, r.owner, r.scope, r.targetDate,
    r.escalation, STATUS[statusOf(r)].label, r.evidence, r.verification,
    r.expiry, enablerNeeded[r.needed],
  ]);
  const csv = [head, ...rows].map((r) => r.map(csvCell).join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob(["﻿", csv], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = "enabler-readiness-record.csv";
  a.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 500);
}

function Metric({ label, value }) {
  return (
    <div className="min-w-0 rounded-ctl border border-line bg-n-25 px-2 py-2 text-center sm:min-w-[86px] sm:px-3">
      <dt className="eyebrow max-sm:tracking-[0.02em]">{label}</dt>
      <dd className="mt-1 text-[15px] leading-5 font-semibold text-ink tabular-nums">{value}</dd>
    </div>
  );
}

function Field({ id, label, children, wide }) {
  return (
    <div className={`min-w-0 ${wide ? "sm:col-span-2" : ""}`}>
      <label htmlFor={id} className="label">{label}</label>
      <div className="mt-1.5">{children}</div>
    </div>
  );
}

function RecordCard({ record, expanded, onToggle, onSave }) {
  const [draft, setDraft] = useState(record);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const [copied, setCopied] = useState(false);
  const status = statusOf(record);
  const blocksBuild = record.needed === "build" && status !== "verified";

  const set = (key) => (e) => {
    setSaved(false);
    setDraft((d) => ({ ...d, [key]: e.target.value }));
  };
  const input = (key, type = "text", props = {}) => (
    <input id={`${record.id}-${key}`} type={type} className="field" value={draft[key] ?? ""} onChange={set(key)} {...props} />
  );

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(record.message || "");
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  const save = (event) => {
    event.preventDefault();
    const missing = missingFor(draft);

    if (missing.length) {
      setError(`To mark this ${STATUS[draft.status].label.toLowerCase()}, add: ${missing.map(([, label]) => label).join(", ")}.`);
      return;
    }
    setError("");
    setSaved(true);
    onSave(record.id, draft);
  };

  return (
    <li className="overflow-hidden rounded-ctl border border-line bg-surface">
      <button type="button" aria-expanded={expanded} aria-controls={`en-body-${record.id}`} onClick={onToggle}
        className="flex w-full items-start gap-3 px-4 py-4 text-left transition-colors hover:bg-n-25 sm:px-5">
        <span className="mt-0.5 rounded-xs border border-line bg-n-50 px-1.5 py-0.5 font-mono text-[11px] text-ink-2">{record.id}</span>
        <span className="min-w-0 flex-1">
          <span className="block text-[14px] font-semibold leading-5 text-ink">{record.title}</span>
          <span className="mt-1 block text-[12px] leading-5 text-ink-2">{record.summary}</span>
          <span className="mt-2 flex flex-wrap items-center gap-2">
            <span className="tag" data-tone={STATUS[status].tone}>{STATUS[status].label}</span>
            <span className="tag">{record.category}</span>
            {record.action && <span className="tag">Checklist action {record.action}</span>}
            {record.source === "stage04" && <span className="tag" data-tone="ai">From Stage 04</span>}
            <span className="text-[12px] text-ink-3">Needed before {enablerNeeded[record.needed]}</span>
            <span className="text-[12px] text-ink-3">· {record.owner ? `Owner ${record.owner}` : "No MetLife owner yet"}</span>
            {blocksBuild && <span className="tag" data-tone="warning">Pauses Build</span>}
          </span>
        </span>
        <ChevronDownIcon className={`mt-1 h-4 w-4 shrink-0 text-ink-3 transition-transform ${expanded ? "rotate-180" : ""}`} {...ICON} />
      </button>

      {expanded && (
        <div id={`en-body-${record.id}`} className="border-t border-line px-4 py-4 sm:px-5">
          <div className="rounded-ctl border border-line bg-n-25 p-3">
            <p className="text-[12px] font-semibold text-ink">Prepared request for {record.team}</p>
            <p className="mt-1 whitespace-pre-wrap text-[13px] leading-5 text-ink-2">{record.message}</p>
            <button type="button" onClick={copy} className="btn btn--secondary btn--sm mt-3">
              <ClipboardDocumentIcon className="h-4 w-4" {...ICON} />{copied ? "Copied" : "Copy request text"}
            </button>
          </div>

          <form onSubmit={save} className="mt-4 max-w-[760px] rounded-ctl border border-line p-4">
            <div className="flex items-start gap-2">
              <ShieldCheckIcon className="h-4 w-4 shrink-0 text-primary-ink" {...ICON} />
              <div>
                <h4 className="text-[13px] font-semibold text-ink">Record the MetLife ticket</h4>
                <p className="mt-1 text-[12px] leading-5 text-ink-3">MetLife raises and owns this ticket. This records what MetLife reports; it does not grant or verify access. Requested or Granted is not enough for the linked activity; only Verified unblocks it.</p>
              </div>
            </div>

            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <Field id={`${record.id}-status`} label="Status">
                <Dropdown
                  id={`${record.id}-status`}
                  field
                  full
                  ariaLabel="Status"
                  selected={draft.status === "expired" ? "verified" : draft.status}
                  label={STATUS[draft.status === "expired" ? "verified" : draft.status].label}
                  items={RANK.map((key) => ({
                    id: key,
                    label: STATUS[key].label,
                    onSelect: () => {
                      setSaved(false);
                      setDraft((current) => ({ ...current, status: key }));
                    },
                  }))}
                />
              </Field>
              <Field id={`${record.id}-ticket`} label="MetLife ticket ID">{input("ticket", "text", { placeholder: "For example SNOW-1234" })}</Field>
              <Field id={`${record.id}-owner`} label="Named MetLife owner">{input("owner")}</Field>
              <Field id={`${record.id}-action`} label="Checklist action">{input("action", "text", { placeholder: "Action number, if any" })}</Field>
              <Field id={`${record.id}-scope`} label="Scope" wide>{input("scope")}</Field>
              <Field id={`${record.id}-targetDate`} label="Target date">{input("targetDate", "date")}</Field>
              <Field id={`${record.id}-escalation`} label="Escalation path">{input("escalation")}</Field>
              <Field id={`${record.id}-evidence`} label="Grant evidence" wide>{input("evidence", "text", { placeholder: "Where the grant is recorded, for example a ticket comment or email" })}</Field>
              <Field id={`${record.id}-verification`} label="Verification result" wide>{input("verification", "text", { placeholder: "What was checked, by whom, and what it showed" })}</Field>
              <Field id={`${record.id}-expiry`} label="Access expiry date">{input("expiry", "date")}</Field>
              <Field id={`${record.id}-needed`} label="Needed before">
                <Dropdown
                  id={`${record.id}-needed`}
                  field
                  full
                  ariaLabel="Needed before"
                  selected={draft.needed}
                  label={enablerNeeded[draft.needed]}
                  items={Object.entries(enablerNeeded).map(([key, label]) => ({
                    id: key,
                    label,
                    onSelect: () => {
                      setSaved(false);
                      setDraft((current) => ({ ...current, needed: key }));
                    },
                  }))}
                />
              </Field>
            </div>

            {error && <p role="alert" className="mt-3 text-[12px] text-danger-600">{error}</p>}
            {saved && !error && <p role="status" className="mt-3 text-[12px] text-success-700">Saved.</p>}
            <button type="submit" className="btn btn--primary mt-4">Save record</button>
          </form>
        </div>
      )}
    </li>
  );
}

/**
 * Enabler readiness: one MetLife-led record of access, registration and
 * environments, open from every stage. Only the activity a row is needed
 * before pauses while the row is open.
 */
export default function EnablerReadiness({ system }) {
  const { baseline, records } = enablerStore.use(system.id);
  const [openId, setOpenId] = useState(records[0]?.id ?? null);
  const [filter, setFilter] = useState("all");
  const [search, setSearch] = useState("");

  const summary = enablerSummary(records);
  const buildBlockers = blockersFor(records, "build");
  const buildPaused = buildBlockers.length > 0 || !baseline.confirmed;

  const filterLabels = { all: "All items", open: "Not verified", ...Object.fromEntries(Object.keys(STATUS).map((k) => [k, STATUS[k].label])) };
  const filterItems = Object.keys(filterLabels).map((key) => ({ id: key, label: filterLabels[key], onSelect: () => setFilter(key) }));

  const filtered = records.filter((r) => {
    const status = statusOf(r);
    const matches = filter === "all" || (filter === "open" ? status !== "verified" : status === filter);
    return matches && `${r.id} ${r.title} ${r.category} ${r.team} ${r.summary} ${r.owner}`.toLowerCase().includes(search.toLowerCase().trim());
  });

  const saveRecord = (id, draft) =>
    enablerStore.write(system.id, (current) => ({
      ...current,
      records: current.records.map((r) => (r.id === id ? { ...r, ...draft } : r)),
    }));

  const toggleBaseline = (confirmed) =>
    enablerStore.write(system.id, (current) => ({
      ...current,
      baseline: confirmed
        ? { confirmed: true, by: currentUser.name, at: istStamp() }
        : { confirmed: false, by: null, at: null },
    }));

  return (
    <main className="mx-auto flex w-full max-w-[1500px] flex-col gap-4 pb-8 text-ink">
      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <h2 className="text-[22px] leading-8 font-semibold tracking-[-0.02em] text-ink">Enabler readiness</h2>
            <p className="mt-1.5 max-w-[620px] text-[13px] leading-5 text-ink-2">
              MetLife raises and owns every ticket here. AIAE tracks them so nothing stalls unseen. Only the work an item is needed before pauses while it is open.
            </p>
            <p className="mt-2 max-w-[620px] text-[12px] leading-5 text-ink-3">
              Actions 01–05 start during intake and context work. Actions 06–07
              start after Stage 04 acceptance and are recorded in MetLife
              validation M1. Stage 04 adds the exact model, tool, network,
              artifact-store and development-environment needs here.
            </p>
          </div>
          <dl className="grid shrink-0 grid-cols-4 gap-2">
            <Metric label="Items" value={summary.total} />
            <Metric label="Verified" value={summary.verified} />
            <Metric label="Expiring" value={summary.expiring} />
            <Metric label="Expired" value={summary.expired} />
          </dl>
        </header>

        <div className="px-5 py-5 sm:px-6">
          <div className="flex flex-wrap items-start justify-between gap-3 rounded-ctl border border-line bg-n-25 px-4 py-3">
            <label className="flex items-start gap-2 text-[13px] leading-5 text-ink">
              <input type="checkbox" className="check mt-0.5 shrink-0" checked={baseline.confirmed} onChange={(e) => toggleBaseline(e.target.checked)} />
              <span>
                <span className="font-semibold">Platform baseline confirmed</span>
                <span className="block text-[12px] text-ink-3">Done once for the platform, with MetLife. {baseline.confirmed ? `Confirmed by ${baseline.by} · ${baseline.at}` : "Not confirmed yet. Build stays paused until it is confirmed."}</span>
              </span>
            </label>
          </div>

          <div className="banner mt-4" data-tone={buildPaused ? "warning" : "success"}>
            <div className="flex items-start gap-2">
              <ExclamationTriangleIcon className="mt-0.5 h-4 w-4 shrink-0 text-warning-700" {...ICON} />
              <div>
                <p className="text-[13px] font-semibold text-ink">
                  {buildBlockers.length
                    ? `Build is paused: waiting on ${buildBlockers.map((r) => r.id).join(", ")}`
                    : !baseline.confirmed
                      ? "Build is paused: platform baseline not confirmed"
                      : "Access needed for Build is verified"}
                </p>
                <p className="mt-1 text-[12px] leading-5 text-ink-2">
                  A ticket or target date is not access. Build stays paused
                  until every item it needs is Verified and the platform
                  baseline is confirmed. AIAE does not grant permissions, so
                  use MetLife's approved process.
                </p>
                <p className="mt-1 text-[12px] leading-5 text-ink-2">
                  Keep production data, production credentials and production
                  endpoints out of this record. Record ticket references and
                  approved evidence only; never paste secrets.
                </p>
              </div>
            </div>
          </div>

          <div className="mt-4 flex flex-wrap items-center gap-2">
            <input className="field min-w-[190px] max-w-[360px] flex-1" aria-label="Search enabler items" placeholder="Search items, owners, teams..." value={search} onChange={(e) => setSearch(e.target.value)} />
            <Dropdown field label={filterLabels[filter]} items={filterItems} selected={filter} width={220} />
            <button type="button" onClick={() => downloadCsv(records)} className="btn btn--secondary btn--sm ml-auto">
              <ArrowDownTrayIcon className="h-4 w-4" {...ICON} /> Export record
            </button>
          </div>

          <ul className="m-0 mt-4 flex list-none flex-col gap-3 p-0">
            {filtered.map((record) => (
              <RecordCard key={record.id} record={record} expanded={openId === record.id}
                onToggle={() => setOpenId((current) => (current === record.id ? null : record.id))}
                onSave={saveRecord} />
            ))}
            {!filtered.length && <li className="rounded-ctl border border-line bg-n-25 p-6 text-center text-[13px] text-ink-2">No items match your filters.</li>}
          </ul>
        </div>
      </article>
    </main>
  );
}
