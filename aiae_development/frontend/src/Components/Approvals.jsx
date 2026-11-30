import { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowRightIcon,
  CheckBadgeIcon,
  InboxIcon,
  LockClosedIcon,
  LockOpenIcon,
} from "@heroicons/react/24/outline";
import { directoryUsers, systems, workspace } from "../data/mockData";
import EmptyState from "../util/EmptyState";
import FilterBar from "../util/FilterBar";
import Pagination, { usePagination } from "../util/Pagination";
import PersonCell from "./settings/PersonCell";
import { SettingsPanel, SettingsTable } from "./settings/SettingsPanel";

const ICON = { strokeWidth: 1.75 };
const PRIMARY_SYSTEM_ID = systems[0]?.id ?? "sys-001";

/* ------------------------------------------------------------------ helpers */

const person = (id) => directoryUsers.find((u) => u.id === id);
const personName = (id) => person(id)?.name ?? id;
const systemName = (id) => systems.find((s) => s.id === id)?.name ?? id;

/** The stage each lifecycle gate unlocks once it is approved. */
const unlocksAfter = {
  "Context package": "Requirements",
  Requirements: "Data design",
  Data: "Design",
  Design: "Plan",
  Plan: "Build",
  Build: "Test",
  "User testing": "Handover",
  Handover: "Monitor",
};

/**
 * TEMPORARY — stand-in until approvals arrive from the API.
 *
 * Each item mirrors the shape the lifecycle inbox will return: which gate on
 * which system, who requested it, whether it is waiting on you or on someone
 * else, and what approving it unlocks next.
 */
const approvalItems = {
  forYou: [
    {
      id: "appr-001",
      gate: "Requirements",
      scope: "Requirements · Review & approve",
      systemId: PRIMARY_SYSTEM_ID,
      version: 1,
      requestedBy: "dir-003",
      since: "2 hours ago",
      role: "Business Owner",
      href: `/systems/${PRIMARY_SYSTEM_ID}/requirements/review`,
    },
    {
      id: "appr-002",
      gate: "Design",
      scope: "Design · Architecture",
      systemId: PRIMARY_SYSTEM_ID,
      version: 2,
      requestedBy: "dir-007",
      since: "yesterday",
      role: "Design Reviewer",
      href: `/systems/${PRIMARY_SYSTEM_ID}/design/architecture`,
    },
    {
      id: "appr-003",
      gate: "Demonstration",
      scope: "Test · Demonstration",
      systemId: PRIMARY_SYSTEM_ID,
      version: 2,
      requestedBy: "dir-005",
      since: "3 days ago",
      role: "Business Owner",
      href: `/systems/${PRIMARY_SYSTEM_ID}/test/demo`,
    },
    {
      id: "appr-004",
      gate: "Data",
      scope: "Data · Field mapping",
      systemId: PRIMARY_SYSTEM_ID,
      version: 2,
      requestedBy: "dir-002",
      since: "3 days ago",
      role: "Data Owner",
      href: `/systems/${PRIMARY_SYSTEM_ID}/data/mapping`,
    },
    {
      id: "appr-005",
      gate: "Plan",
      scope: "Plan · Test scenarios",
      systemId: PRIMARY_SYSTEM_ID,
      version: 2,
      requestedBy: "dir-004",
      since: "4 days ago",
      role: "MetLife QA Lead",
      href: `/systems/${PRIMARY_SYSTEM_ID}/plan/tests`,
    },
    {
      id: "appr-006",
      gate: "Build",
      scope: "Build · Review & approve",
      systemId: PRIMARY_SYSTEM_ID,
      version: 2,
      requestedBy: "dir-003",
      since: "4 days ago",
      role: "AIAE Technical Reviewer",
      href: `/systems/${PRIMARY_SYSTEM_ID}/build/review`,
    },
    {
      id: "appr-007",
      gate: "Design",
      scope: "Design · Prototype & versions",
      systemId: PRIMARY_SYSTEM_ID,
      version: 2,
      requestedBy: "dir-011",
      since: "5 days ago",
      role: "Technical Owner",
      href: `/systems/${PRIMARY_SYSTEM_ID}/design/prototype`,
    },
    {
      id: "appr-008",
      gate: "Handoff",
      scope: "Handoff · Candidate handoff",
      systemId: PRIMARY_SYSTEM_ID,
      version: 2,
      requestedBy: "dir-006",
      since: "5 days ago",
      role: "AIAE Technical Reviewer",
      href: `/systems/${PRIMARY_SYSTEM_ID}/handover/readiness`,
    },
    {
      id: "appr-009",
      gate: "Requirements",
      scope: "Requirements · Review & approve",
      systemId: PRIMARY_SYSTEM_ID,
      version: 2,
      requestedBy: "dir-001",
      since: "6 days ago",
      role: "Business Owner",
      href: `/systems/${PRIMARY_SYSTEM_ID}/requirements/review`,
    },
    {
      id: "appr-010",
      gate: "Data",
      scope: "Data · ER Diagram",
      systemId: PRIMARY_SYSTEM_ID,
      version: 2,
      requestedBy: "dir-002",
      since: "6 days ago",
      role: "Data Owner",
      href: `/systems/${PRIMARY_SYSTEM_ID}/data/model`,
    },
    {
      id: "appr-011",
      gate: "Demonstration",
      scope: "Test · Demonstration",
      systemId: PRIMARY_SYSTEM_ID,
      version: 2,
      requestedBy: "dir-012",
      since: "1 week ago",
      role: "Business Owner",
      href: `/systems/${PRIMARY_SYSTEM_ID}/test/demo`,
    },
    {
      id: "appr-012",
      gate: "Plan",
      scope: "Plan · Build plan",
      systemId: PRIMARY_SYSTEM_ID,
      version: 2,
      requestedBy: "dir-003",
      since: "1 week ago",
      role: "MetLife QA Lead",
      href: `/systems/${PRIMARY_SYSTEM_ID}/plan/plan`,
    },
  ],

  others: [
    {
      id: "appr-101",
      gate: "Context package",
      scope: "Context · Context package",
      systemId: PRIMARY_SYSTEM_ID,
      version: 1,
      waitingOn: [
        { personId: "dir-008", role: "Compliance" },
        { personId: "dir-010", role: "Data Protection" },
      ],
      since: "4 hours ago",
      status: "awaiting",
      href: `/systems/${PRIMARY_SYSTEM_ID}/context/package`,
    },
    {
      id: "appr-102",
      gate: "Build",
      scope: "Build · Review & approve",
      systemId: PRIMARY_SYSTEM_ID,
      version: 2,
      waitingOn: [{ personId: "dir-004", role: "AIAE Technical Reviewer" }],
      since: "yesterday",
      status: "ready",
      href: `/systems/${PRIMARY_SYSTEM_ID}/build/review`,
    },
    {
      id: "appr-103",
      gate: "Handoff",
      scope: "Handoff · Candidate handoff",
      systemId: PRIMARY_SYSTEM_ID,
      version: 2,
      waitingOn: [{ personId: "dir-004", role: "AIAE Technical Reviewer" }],
      since: "5 days ago",
      status: "awaiting",
      href: `/systems/${PRIMARY_SYSTEM_ID}/handover/readiness`,
    },
  ],

  completed: [
    {
      id: "appr-201",
      gate: "Context package",
      scope: "Context · Context package",
      systemId: PRIMARY_SYSTEM_ID,
      version: 1,
      approvedBy: "dir-001",
      approvedAt: "12 Jun 2026",
      href: `/systems/${PRIMARY_SYSTEM_ID}/context/package`,
    },
    {
      id: "appr-202",
      gate: "Requirements",
      scope: "Requirements · Review & approve",
      systemId: PRIMARY_SYSTEM_ID,
      version: 1,
      approvedBy: "dir-002",
      approvedAt: "18 Jun 2026",
      href: `/systems/${PRIMARY_SYSTEM_ID}/requirements/review`,
    },
    {
      id: "appr-203",
      gate: "Design",
      scope: "Design · Architecture",
      systemId: PRIMARY_SYSTEM_ID,
      version: 1,
      approvedBy: "dir-003",
      approvedAt: "24 Jun 2026",
      href: `/systems/${PRIMARY_SYSTEM_ID}/design/architecture`,
    },
    {
      id: "appr-204",
      gate: "Plan",
      scope: "Plan · Build plan",
      systemId: PRIMARY_SYSTEM_ID,
      version: 1,
      approvedBy: "dir-001",
      approvedAt: "30 Jun 2026",
      href: `/systems/${PRIMARY_SYSTEM_ID}/plan/plan`,
    },
  ],
};

/* The items stay in the fixture above, but discontinued flows and non-gate
   reviews are hidden. Demonstration and Handoff are gone; architecture is a
   design review confirmation, not one of the nine approval gates. */
const HIDDEN_GATES = new Set(["Demonstration", "Handoff"]);
const HIDDEN_SCOPES = new Set(["Design · Architecture"]);
const visibleApprovalItems = Object.fromEntries(
  Object.entries(approvalItems).map(([key, rows]) => [
    key,
    rows.filter(
      (row) => !HIDDEN_GATES.has(row.gate) && !HIDDEN_SCOPES.has(row.scope),
    ),
  ]),
);

const TABS = [
  { id: "for-you", label: "For you", key: "forYou" },
  { id: "others", label: "Waiting for others", key: "others" },
  { id: "completed", label: "Completed", key: "completed" },
];

const TAB_META = {
  "for-you": {
    title: "Waiting for your decision",
    description:
      "Approvals assigned to you. Approving one unlocks the next stage of that system.",
    head: ["Decision", "System", "Requested", "Unlocks", ""],
    empty: {
      title: "No approvals waiting",
      description: "Decisions assigned to you will appear here.",
    },
  },
  others: {
    title: "Waiting for other people",
    description:
      "Approvals you sent that are still with someone else. You will see them here until they decide.",
    head: ["Decision", "System", "Waiting for", "Unlocks", ""],
    empty: {
      title: "You are not waiting on anyone",
      description:
        "Approvals you have sent to other people appear here until they decide.",
    },
  },
  completed: {
    title: "Completed decisions",
    description:
      "Approved stages, kept as your audit trail with who approved them and when.",
    head: ["Decision", "System", "Approved by", "Unlocks", ""],
    empty: {
      title: "No decisions yet",
      description:
        "Approved stages are listed here with who approved them and when.",
    },
  },
};

/* --------------------------------------------------------------- filtering */

const systemOptions = ["Any system", ...systems.map((s) => s.name)];

const FILTERS = {
  "for-you": {
    defaults: { q: "", system: "Any system", role: "Any role" },
    fields: [
      {
        key: "q",
        type: "search",
        label: "Search decisions",
        placeholder: "Search by decision or scope…",
      },
      { key: "system", type: "select", label: "System", options: systemOptions },
      {
        key: "role",
        type: "select",
        label: "Role",
        options: ["Any role", ...new Set(visibleApprovalItems.forYou.map((i) => i.role))],
      },
    ],
  },
  others: {
    defaults: { q: "", system: "Any system", role: "Any role" },
    fields: [
      {
        key: "q",
        type: "search",
        label: "Search decisions",
        placeholder: "Search by decision or scope…",
      },
      { key: "system", type: "select", label: "System", options: systemOptions },
      {
        key: "role",
        type: "select",
        label: "Waiting on role",
        options: [
          "Any role",
          ...new Set(visibleApprovalItems.others.flatMap((i) => i.waitingOn.map((w) => w.role))),
        ],
      },
    ],
  },
  completed: {
    defaults: { q: "", system: "Any system", approver: "Any approver" },
    fields: [
      {
        key: "q",
        type: "search",
        label: "Search decisions",
        placeholder: "Search by decision or scope…",
      },
      { key: "system", type: "select", label: "System", options: systemOptions },
      {
        key: "approver",
        type: "select",
        label: "Approved by",
        options: [
          "Any approver",
          ...new Set(visibleApprovalItems.completed.map((i) => personName(i.approvedBy))),
        ],
      },
    ],
  },
};

function matches(row, kind, filters) {
  const q = filters.q.trim().toLowerCase();
  if (q && ![row.gate, row.scope, systemName(row.systemId)].join(" ").toLowerCase().includes(q))
    return false;

  if (filters.system !== "Any system" && systemName(row.systemId) !== filters.system)
    return false;

  if (kind === "for-you" && filters.role !== "Any role" && row.role !== filters.role)
    return false;

  if (
    kind === "others" &&
    filters.role !== "Any role" &&
    !row.waitingOn.some((w) => w.role === filters.role)
  )
    return false;

  if (
    kind === "completed" &&
    filters.approver !== "Any approver" &&
    personName(row.approvedBy) !== filters.approver
  )
    return false;

  return true;
}

/* -------------------------------------------------------------- cell pieces */

function DecisionCell({ row }) {
  return (
    <td className="px-5 py-3">
      <p className="text-[13px] leading-5 font-semibold tracking-[0.01em] text-ink uppercase">
        {row.gate}
      </p>
      <p className="mt-0.5 text-xs leading-4 text-ink-3">{row.scope}</p>
    </td>
  );
}

function SystemCell({ row }) {
  return (
    <td className="px-5 py-3">
      <p className="text-[13px] leading-5 font-semibold text-ink">
        {systemName(row.systemId)}
      </p>
      {row.version ? (
        <p className="mt-0.5 text-xs leading-4 text-ink-3">
          Version {row.version}
        </p>
      ) : null}
    </td>
  );
}

function UnlockCell({ row, done = false }) {
  return (
    <td className="px-5 py-3">
      <span className="flex items-center gap-1.5 text-[13px] text-ink-2">
        {done ? (
          <LockOpenIcon
            className="h-3.5 w-3.5 shrink-0 text-success-700"
            {...ICON}
          />
        ) : (
          <LockClosedIcon className="h-3.5 w-3.5 shrink-0 text-ink-3" {...ICON} />
        )}
        {done ? "Unlocked" : "Unlocks"} {unlocksAfter[row.gate] ?? "—"}
      </span>
    </td>
  );
}

function ActionCell({ row, kind, onOpen }) {
  const label =
    kind === "for-you" ? "Review" : kind === "others" ? "Open" : "View";

  return (
    <td className="px-5 py-3 text-right whitespace-nowrap">
      <button
        type="button"
        onClick={() => onOpen(row.href)}
        className="btn btn--sm btn--secondary"
      >
        <span>{label}</span>
        <ArrowRightIcon className="h-4 w-4 shrink-0" {...ICON} />
      </button>
    </td>
  );
}

function Row({ row, kind, onOpen }) {
  return (
    <tr className="border-b border-line last:border-0 hover:bg-blue-25">
      <DecisionCell row={row} />
      <SystemCell row={row} />

      {kind === "for-you" && (
        <td className="px-5 py-3">
          <PersonCell person={person(row.requestedBy)} note={row.role} />
          <p className="mt-0.5 text-xs leading-4 text-ink-3">
            Requested {row.since}
          </p>
        </td>
      )}

      {kind === "others" && (
        <td className="px-5 py-3">
          <div className="flex flex-col gap-2">
            {row.waitingOn.map((w) => (
              <PersonCell
                key={w.personId}
                person={person(w.personId)}
                note={w.role}
              />
            ))}
          </div>
          <p className="mt-1 text-xs leading-4 text-ink-3">
            Since {row.since}
            {row.status === "ready" ? " · ready to send" : ""}
          </p>
        </td>
      )}

      {kind === "completed" && (
        <td className="px-5 py-3">
          <PersonCell person={person(row.approvedBy)} />
          <p className="mt-0.5 text-xs leading-4 text-ink-3">
            {row.approvedAt}
          </p>
        </td>
      )}

      <UnlockCell row={row} done={kind === "completed"} />
      <ActionCell row={row} kind={kind} onOpen={onOpen} />
    </tr>
  );
}

/* ------------------------------------------------------------------- page  */

function Stat({ label, value, tone = false }) {
  return (
    <div className="min-w-0 rounded-ctl border border-line bg-n-25 px-2 py-2 text-center sm:px-3 lg:min-w-[86px]">
      <dt className="eyebrow">{label}</dt>
      <dd className="mt-1">
        {tone ? (
          <span
            className={`inline-flex items-center gap-1 text-[12px] leading-5 font-semibold sm:gap-1.5 sm:text-[13px] ${
              tone === "approved" ? "text-success-700" : "text-warning-700"
            }`}
          >
            <span
              aria-hidden="true"
              className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                tone === "approved" ? "bg-success-600" : "bg-warning-500"
              }`}
            />
            {value}
          </span>
        ) : (
          <span className="text-[15px] leading-5 font-semibold text-ink tabular-nums">
            {value}
          </span>
        )}
      </dd>
    </div>
  );
}

export default function Approvals() {
  const [tab, setTab] = useState("for-you");
  const [filters, setFilters] = useState(() => ({ ...FILTERS["for-you"].defaults }));
  const navigate = useNavigate();
  const meta = TAB_META[tab];
  const activeKey = TABS.find((t) => t.id === tab).key;
  const rows = visibleApprovalItems[activeKey];

  const switchTab = (next) => {
    setTab(next);
    setFilters({ ...FILTERS[next].defaults });
  };

  const visible = rows.filter((row) => matches(row, tab, filters));

  const { page, pageCount, pageSize, setPageSize, from, to, setPage } =
    usePagination(visible.length, `${tab}:${JSON.stringify(filters)}`);
  const current = visible.slice(from, to);

  const forYouCount = visibleApprovalItems.forYou.length;
  const othersCount = visibleApprovalItems.others.length;
  const completedCount = visibleApprovalItems.completed.length;

  return (
    <div className="flex flex-col gap-5">
      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-ai-500"
              />
              AIAE Governance · Decisions
            </p>

            <h1 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              Approvals
            </h1>
            <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
              Review decisions across this workspace. Nothing changes until the
              right person approves.
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2 lg:flex">
            <Stat label="For you" value={forYouCount} />
            <Stat label="Waiting" value={othersCount} />
            <Stat label="Completed" value={completedCount} />
          </dl>
        </header>

        <section className="border-t border-line px-5 pt-6 pb-6 sm:px-8">
          <div
            role="tablist"
            aria-label="Approvals"
            className="flex gap-1 border-b border-line"
          >
            {TABS.map((t) => {
              const active = tab === t.id;
              const count = visibleApprovalItems[t.key].length;

              return (
                <button
                  key={t.id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => switchTab(t.id)}
                  className={`-mb-px flex items-center gap-2 border-b-2 px-3 py-2.5 text-sm transition-colors duration-150 ${
                    active
                      ? "border-primary font-semibold text-ink"
                      : "border-transparent font-medium text-ink-2 hover:text-ink"
                  }`}
                >
                  {t.label}
                  <span
                    className={`grid h-5 min-w-5 place-items-center rounded-full px-1 text-[11px] font-bold ${
                      active ? "bg-primary text-on-solid" : "bg-n-100 text-ink-2"
                    }`}
                  >
                    {count}
                  </span>
                </button>
              );
            })}
          </div>

          {rows.length === 0 ? (
            <div className="mt-4">
              <EmptyState
                icon={tab === "completed" ? CheckBadgeIcon : InboxIcon}
                title={meta.empty.title}
                description={meta.empty.description}
                action={{ label: "View systems", to: "/systems" }}
              />
            </div>
          ) : (
            <div className="mt-4">
              <SettingsPanel
                title={meta.title}
                description={meta.description}
                badges={
                  <span className="tag gap-1.5 bg-surface">
                    <span
                      aria-hidden="true"
                      className="h-1.5 w-1.5 rounded-full bg-primary"
                    />
                    <span className="font-bold text-ink">
                      {workspace.regionCode}
                    </span>
                    <span className="font-medium text-ink-3">
                      {workspace.regionName} · {workspace.workspaceName}
                    </span>
                  </span>
                }
                actions={
                  <FilterBar
                    fields={FILTERS[tab].fields}
                    value={filters}
                    onChange={(key, value) =>
                      setFilters((f) => ({ ...f, [key]: value }))
                    }
                    onClear={() => setFilters({ ...FILTERS[tab].defaults })}
                    width={360}
                  />
                }
              >
                <SettingsTable head={meta.head} minWidth={880}>
                  {current.length === 0 ? (
                    <tr>
                      <td
                        colSpan={meta.head.length}
                        className="px-5 py-10 text-center text-[13px] text-ink-3"
                      >
                        No approvals match these filters.
                      </td>
                    </tr>
                  ) : (
                    current.map((row) => (
                      <Row key={row.id} row={row} kind={tab} onOpen={navigate} />
                    ))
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
                  noun="decisions"
                />
              </SettingsPanel>
            </div>
          )}
        </section>
      </article>
    </div>
  );
}
