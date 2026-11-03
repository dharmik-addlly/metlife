import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ChartBarIcon,
  ChatBubbleLeftRightIcon,
  CheckBadgeIcon,
  CheckIcon,
  ClipboardDocumentCheckIcon,
  ComputerDesktopIcon,
  DocumentArrowUpIcon,
  FolderOpenIcon,
  ListBulletIcon,
  MagnifyingGlassIcon,
  PlusIcon,
  ShareIcon,
  Squares2X2Icon,
  TableCellsIcon,
} from "@heroicons/react/24/outline";
import {
  summaryStats,
  systemFilters,
  systems,
  workspace,
} from "../data/mockData";
import EmptyState from "../util/EmptyState";
import { trendDirection } from "../util/trend";
import FilterBar from "../util/FilterBar";

const ICON = { strokeWidth: 1.75 };

const steps = [
  {
    n: 1,
    phase: "Discover",
    title: "Upload what you have",
    icon: DocumentArrowUpIcon,
    tone: "blue",
  },
  {
    n: 2,
    phase: "Discover",
    title: "AIAE confirms what it understood",
    icon: ClipboardDocumentCheckIcon,
    tone: "success",
  },
  {
    n: 3,
    phase: "Discover",
    title: "Chat to fill the gaps",
    icon: ChatBubbleLeftRightIcon,
    tone: "ai",
  },
  {
    n: 4,
    phase: "Discover",
    title: "Context package",
    icon: FolderOpenIcon,
    tone: "warning",
    approve: true,
  },
  {
    n: 5,
    phase: "Design",
    title: "AIAE designs the system",
    icon: ShareIcon,
    tone: "ai",
  },
  {
    n: 6,
    phase: "Design",
    title: "Clickable HTML prototype",
    icon: ComputerDesktopIcon,
    tone: "ai",
    approve: true,
  },
  {
    n: 7,
    phase: "Build & handoff",
    title: "Build, test and hand off",
    icon: ChartBarIcon,
    tone: "success",
    approve: true,
  },
];

const tileTone = {
  blue: "bg-blue-50 text-blue-600",
  ai: "bg-ai-50 text-ai-600",
  warning: "bg-warning-50 text-warning-600",
  success: "bg-success-50 text-success-600",
};

const prepareMostUseful = [
  {
    label: "Project brief or BRD",
    detail: "Goals, scope and what success looks like.",
  },
  {
    label: "Lead nurturing workflow",
    detail: "Journeys or scenarios, even as a rough diagram.",
  },
  {
    label: "Data sources and field lists",
    detail: "Tables or exports that hold your leads, with no customer records.",
  },
  {
    label: "Consent and contact rules",
    detail:
      "Consent per channel, do-not-contact, contact hours and follow-up limits.",
  },
];

const prepareHelpful = [
  "Meeting notes, call transcripts and chat exports",
  "Approved message templates",
  "KPIs and baseline",
  "Existing test cases",
];

/** Green when handoffs are climbing, red when they are falling, blue when level. */
const TREND_COLOR = {
  up: "text-success-600",
  down: "text-danger-600",
  flat: "text-blue-600",
};

function Sparkline({ points, className }) {
  const w = 108;
  const h = 34;
  const pad = 3;
  const min = Math.min(...points);
  const max = Math.max(...points);
  const span = max - min || 1;

  const path = points
    .map((v, i) => {
      const x = pad + (i * (w - pad * 2)) / (points.length - 1);
      const y = h - pad - ((v - min) / span) * (h - pad * 2);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      aria-hidden="true"
      focusable="false"
      className={className}
    >
      <polyline
        points={path}
        fill="none"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function SystemCard({ system }) {
  return (
    <article className="card group relative flex flex-col p-5 transition-colors duration-150 hover:border-line-strong focus-within:ring-2 focus-within:ring-focus">
      <Link
        to={`/systems/${system.id}`}
        aria-label={`Open ${system.name}`}
        className="absolute inset-0 rounded-card"
      >
        <span className="sr-only">Open {system.name}</span>
      </Link>

      <div className="flex items-start justify-between gap-3">
        <h3 className="text-[15px] leading-5 font-semibold tracking-[-0.01em] text-ink">
          {system.name}
        </h3>
        <span className="tag shrink-0">{system.release}</span>
      </div>

      <p className="mt-2.5 line-clamp-2 text-[13px] leading-5 text-ink-2">
        {system.summary}
      </p>

      <p className="mt-3 flex items-center gap-2 text-[13px] font-semibold text-ink-2">
        <span
          aria-hidden="true"
          className="h-2 w-2 rounded-full bg-success-600"
        />
        {system.health} · {system.stage}
      </p>

      <div className="mt-5 flex items-end justify-between gap-4">
        <div>
          <p className="text-[30px] leading-9 font-semibold tracking-[-0.02em] text-ink">
            {system.handoffs.toLocaleString("en-IN")}
          </p>
          <p className="text-[13px] text-ink-3">
            handoffs · {system.handoffWindow}
          </p>
        </div>
        <Sparkline
          points={system.trend}
          className={`h-[34px] w-[108px] shrink-0 ${TREND_COLOR[trendDirection(system.trend)]}`}
        />
      </div>

      <div className="mt-4 flex items-center justify-between gap-3 border-t border-line pt-3.5">
        <Link
          to="/monitoring"
          className="link-btn relative z-10 text-[13px]"
          aria-label={`Check monitoring for ${system.name}`}
        >
          Check monitoring
        </Link>
        <span className="text-[13px] text-ink-3">{system.note}</span>
      </div>
    </article>
  );
}

const filterFields = [
  {
    key: "q",
    type: "search",
    label: "Search systems",
    placeholder: "Search by name, journey or channel",
    defaultValue: "",
  },
  ...[
    ["stage", "Stage"],
    ["journey", "Journey"],
    ["channel", "Channel"],
    ["owner", "Owner"],
  ].map(([key, label], i) => ({
    key,
    type: "select",
    label,
    options: systemFilters[i].options,
    defaultValue: systemFilters[i].options[0],
  })),
];

const matchField = (system, key, value) => {
  const field = filterFields.find((f) => f.key === key);
  if (!field) return true;

  const fallback =
    field.defaultValue ?? (field.type === "select" ? field.options?.[0] : "");
  if (value === fallback) return true;

  if (key === "stage") return system.stage === value;
  if (key === "journey") return system.journeys.includes(value);
  if (key === "channel") return system.channels.includes(value);
  if (key === "owner") return system.owner === value;

  return true; // free-text queries are matched by the caller
};

function SystemsTable({ rows }) {
  const head = ["System", "Stage", "Health", "Handoffs", ""];

  return (
    <div className="card mt-4 overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[720px] border-collapse text-left">
          <thead>
            <tr className="border-b border-line bg-n-25">
              {head.map((h) => (
                <th
                  key={h}
                  scope="col"
                  className="eyebrow px-4 py-2.5 whitespace-nowrap"
                >
                  {h}
                </th>
              ))}
            </tr>
          </thead>

          <tbody>
            {rows.map((system) => (
              <tr
                key={system.id}
                className="border-b border-line last:border-0 hover:bg-blue-25"
              >
                <td className="px-4 py-3">
                  <p className="text-sm leading-5 font-semibold text-ink">
                    {system.name}
                  </p>
                  <p className="mt-0.5 max-w-[420px] truncate text-xs leading-5 text-ink-3">
                    {system.summary}
                  </p>
                </td>

                <td className="px-4 py-3 whitespace-nowrap">
                  <span className="tag">{system.stage}</span>
                </td>

                <td className="px-4 py-3 whitespace-nowrap">
                  <span className="flex items-center gap-2 text-[13px] text-ink-2">
                    <span
                      aria-hidden="true"
                      className="h-2 w-2 rounded-full bg-success-600"
                    />
                    {system.health}
                  </span>
                </td>

                <td className="px-4 py-3 whitespace-nowrap">
                  <span className="flex items-center gap-3">
                    <span className="text-sm font-semibold tabular-nums text-ink">
                      {system.handoffs.toLocaleString("en-IN")}
                    </span>
                    <Sparkline
                      points={system.trend}
                      className={`h-6 w-16 ${TREND_COLOR[trendDirection(system.trend)]}`}
                    />
                    <span className="text-xs text-ink-3">
                      {system.handoffWindow}
                    </span>
                  </span>
                </td>

                <td className="px-4 py-3 text-right whitespace-nowrap">
                  <span className="link-btn text-[13px]">Check monitoring</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function SystemsRegistry() {
  const [view, setView] = useState("cards");
  const [filters, setFilters] = useState(() =>
    Object.fromEntries(filterFields.map((f) => [f.key, f.defaultValue])),
  );
  const navigate = useNavigate();
  const setFilter = (key, value) =>
    setFilters((prev) => ({ ...prev, [key]: value }));

  const visible = systems.filter((system) => {
    const q = filters.q.trim().toLowerCase();
    const hitText =
      !q ||
      [
        system.name,
        system.summary,
        system.stage,
        ...system.journeys,
        ...system.channels,
      ]
        .join(" ")
        .toLowerCase()
        .includes(q);

    return (
      hitText &&
      filterFields.every((f) => matchField(system, f.key, filters[f.key]))
    );
  });

  return (
    <section aria-labelledby="systems-registry">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h2
          id="systems-registry"
          className="text-[20px] leading-7 font-semibold tracking-[-0.018em] text-ink"
        >
          Lead nurturing systems in {workspace.regionName} ·{" "}
          {workspace.workspaceName}
        </h2>

        <button
          onClick={() => navigate("/systems/new")}
          type="button"
          className="btn btn--secondary"
        >
          <PlusIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          <span>New lead nurturing system</span>
        </button>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {summaryStats(systems).map((item) => (
          <div key={item.label} className="card px-5 py-4">
            <p className="text-[13px] leading-5 text-ink-2">{item.label}</p>
            <p className="mt-1.5 text-[30px] leading-9 font-semibold tracking-[-0.02em] text-ink">
              {item.value}
            </p>
            <p className="mt-1.5 text-[13px] leading-5 text-ink-3">
              {item.foot}
            </p>
          </div>
        ))}
      </div>

      {/* Filter panel + view switch */}
      <div className="mt-4 flex flex-wrap items-center justify-end gap-2.5">
        <FilterBar
          fields={filterFields}
          value={filters}
          onChange={setFilter}
          onClear={() =>
            setFilters(
              Object.fromEntries(
                filterFields.map((f) => [f.key, f.defaultValue]),
              ),
            )
          }
          align="end"
          width={360}
        />

        {/* Cards / Table view switch */}
        <div
          className="flex rounded-ctl bg-n-100 p-0.5"
          role="group"
          aria-label="View"
        >
          {[
            { id: "cards", label: "Cards", Icon: Squares2X2Icon },
            { id: "table", label: "Table", Icon: TableCellsIcon },
          ].map(({ id, label, Icon }) => (
            <button
              key={id}
              type="button"
              aria-pressed={view === id}
              onClick={() => setView(id)}
              className={`flex h-10 items-center gap-1.5 rounded-[5px] pointer-fine:md:h-8 px-3 text-[13px] transition-colors duration-150 ${
                view === id
                  ? "bg-surface font-semibold text-ink shadow-xs"
                  : "font-medium text-ink-2 hover:text-ink"
              }`}
            >
              <Icon className="h-4 w-4" aria-hidden="true" {...ICON} />
              {label}
            </button>
          ))}
        </div>
      </div>

      {visible.length === 0 ? (
        <EmptyState
          className="mt-4"
          icon={MagnifyingGlassIcon}
          title="No systems match these filters"
          description="Clear the search or pick a different stage, journey, channel or owner."
          action={{
            label: "Clear filters",
            onClick: () =>
              setFilters(
                Object.fromEntries(
                  filterFields.map((f) => [f.key, f.defaultValue]),
                ),
              ),
          }}
        />
      ) : view === "table" ? (
        <SystemsTable rows={visible} />
      ) : (
        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {visible.map((system) => (
            <SystemCard key={system.id} system={system} />
          ))}
        </div>
      )}
    </section>
  );
}

function StepCard({ n, phase, title, icon: Icon, tone, approve }) {
  return (
    <article className="card card--flush flex items-start gap-3.5 px-4 py-3.5">
      <span
        className={`grid h-11 w-11 shrink-0 place-items-center rounded-[8px] ${tileTone[tone]}`}
      >
        <Icon className="h-[21px] w-[21px]" aria-hidden="true" {...ICON} />
      </span>

      <div className="min-w-0 flex-1">
        <p className="text-xs leading-4 text-ink-3">{phase}</p>
        <p className="mt-1 flex items-center gap-2 text-sm leading-5 font-semibold tracking-[-0.008em] text-ink">
          <span
            aria-hidden="true"
            className="grid h-[19px] w-[19px] shrink-0 place-items-center rounded-full bg-primary text-[11px] leading-none font-bold text-on-solid"
          >
            {n}
          </span>
          <span className="min-w-0">{title}</span>
        </p>
      </div>

      {approve && (
        <span className="tag shrink-0 self-center" data-tone="info">
          <CheckBadgeIcon
            className="h-3.5 w-3.5"
            aria-hidden="true"
            {...ICON}
          />
          You approve
        </span>
      )}
    </article>
  );
}

function PrepareList({ title, checked }) {
  const items = checked ? prepareMostUseful : prepareHelpful;

  return (
    <div>
      <p className="text-[13px] leading-4 font-semibold text-ink-2">{title}</p>
      <ul className="mt-3.5 flex list-none flex-col gap-4 p-0">
        {items.map((item) => {
          const label = checked ? item.label : item;
          const detail = checked ? item.detail : null;

          return (
            <li key={label} className="flex items-start gap-2.5">
              <span
                aria-hidden="true"
                className={`mt-[1px] grid h-[18px] w-[18px] shrink-0 place-items-center rounded-full ${
                  checked
                    ? "border-[1.5px] border-blue-600 text-blue-600"
                    : "border-[1.5px] border-dashed border-line-strong"
                }`}
              >
                {checked && <CheckIcon className="h-3 w-3" {...ICON} />}
              </span>

              <span className="min-w-0">
                <span className="block text-sm leading-5 font-semibold tracking-[-0.006em] text-ink">
                  {label}
                </span>
                {detail && (
                  <span className="mt-0.5 block text-[13px] leading-5 text-ink-3">
                    {detail}
                  </span>
                )}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export default function Systems() {
  const navigate = useNavigate();
  const hasSystems = systems.length > 0;
  const activeSystem = systems[0];

  return (
    <div className="flex flex-col gap-5">
      <section className="rounded-xl border border-line bg-surface px-6 py-7 sm:px-8 sm:py-8">
        {hasSystems && (
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="tag gap-1.5 bg-surface">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-primary"
              />
              <span className="font-bold text-ink">{workspace.regionCode}</span>
              <span className="font-medium text-ink-3">
                {workspace.regionName} · {activeSystem.stage}
              </span>
            </span>
            <span className="text-[13px] text-ink-3">
              Welcome to {workspace.productName}
            </span>
          </div>
        )}

        <h1
          className={`max-w-[820px] text-[26px] leading-9 font-semibold tracking-[-0.022em] text-ink sm:text-[30px] sm:leading-10 ${
            hasSystems ? "mt-4" : ""
          }`}
        >
          Create your lead nurturing system
        </h1>

        <p className="mt-2.5 max-w-[760px] text-[15px] leading-6 text-ink-2">
          Design, deliver, and monitor lead nurturing systems with AI assistance
          and human approval.
        </p>

        <button
          type="button"
          onClick={() => navigate("/systems/new")}
          className="btn btn--lg mt-6 max-w-full border-primary bg-primary font-semibold text-on-solid hover:bg-primary-hover active:bg-primary-active"
        >
          <PlusIcon
            className="h-[18px] w-[18px] shrink-0"
            aria-hidden="true"
            {...ICON}
          />
          <span className="min-w-0 truncate">Create a lead nurturing system</span>
        </button>

        <h2 className="mt-9 text-[13px] leading-4 font-semibold text-ink-2">
          How it works
        </h2>

        <div className="mt-3.5 grid grid-cols-1 gap-3 xl:grid-cols-2">
          {steps.map((step) => (
            <StepCard key={step.n} {...step} />
          ))}
        </div>
      </section>

      <section className="card px-6 py-6 sm:px-7">
        <div className="flex items-start gap-3.5">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-blue-50 text-blue-600">
            <ListBulletIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
          </span>
          <div className="min-w-0">
            <h2 className="text-[17px] leading-6 font-semibold tracking-[-0.012em] text-ink">
              Prepare before you start
            </h2>
            <p className="mt-1 text-[13px] leading-5 text-ink-3">
              Bring what you have. All of it or only some: anything missing can
              be added later, and AIAE asks about it.
            </p>
          </div>
        </div>

        <div className="mt-6 grid grid-cols-1 gap-8 md:grid-cols-2">
          <PrepareList title="Most useful" checked />
          <PrepareList title="Helpful" checked={false} />
        </div>
      </section>
      <SystemsRegistry />
    </div>
  );
}