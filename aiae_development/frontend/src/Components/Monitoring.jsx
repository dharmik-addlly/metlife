import { Link } from "react-router-dom";
import {
  ArrowRightIcon,
  PresentationChartLineIcon,
  PlusIcon,
} from "@heroicons/react/24/outline";
import { monitoringOverview, systems, workspace } from "../data/mockData";
import { Sparkline } from "../util/charts";
import EmptyState from "../util/EmptyState";

const ICON = { strokeWidth: 1.75 };

const fmtN = (value) => {
  try {
    return Number(value).toLocaleString("en-IN");
  } catch {
    return String(value);
  }
};

/**
 * A system that is not running yet. Sample rows only — the live list comes from
 * the lifecycle once more than one system exists in the workspace.
 */
const notInUseSample = [
  {
    id: "sys-draft-1",
    name: "Senior Revival Campaign",
    stage: "Design",
    overallPct: 34,
  },
  {
    id: "sys-draft-2",
    name: "Portal Lead Intake",
    stage: "Plan",
    overallPct: 52,
  },
];

const HEALTH = {
  healthy: {
    label: "Healthy",
    dot: "bg-success-600",
    tag: "success",
  },
  watch: {
    label: "Watch",
    dot: "bg-warning-500",
    tag: "warning",
  },
  failed: {
    label: "Action needed",
    dot: "bg-danger-600",
    tag: "danger",
  },
};

function SystemCard({ system }) {
  const funnel = monitoringOverview.funnel;
  const first = funnel[0] ?? { label: "Selected", count: 0 };
  const last = funnel[funnel.length - 1] ?? { count: 0 };
  const health = HEALTH.healthy;
  const openSuggestions = monitoringOverview.suggestions.length;
  const spark = monitoringOverview.kpis[1]?.spark ?? [];

  return (
    <article className="card flex flex-col gap-3 p-5">
      <div className="flex items-center gap-2">
        <span
          aria-hidden="true"
          className={`h-2.5 w-2.5 shrink-0 rounded-full ${health.dot}`}
        />
        <Link
          to={`/systems/${system.id}/monitor/overview`}
          className="text-base leading-6 font-semibold tracking-[-0.012em] text-ink hover:text-primary"
        >
          {system.name}
        </Link>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <span className="tag gap-1.5 bg-surface">
          <span
            aria-hidden="true"
            className="h-1.5 w-1.5 rounded-full bg-primary"
          />
          <span className="font-bold text-ink">{workspace.regionCode}</span>
          <span className="font-medium text-ink-3">{workspace.regionName}</span>
        </span>
        <span className="tag" data-tone="info">
          Pilot
        </span>
        <span className="tag">Version 1</span>
      </div>

      <div className="flex items-center gap-3 text-ink-3">
        <div className="flex flex-col">
          <strong className="text-[20px] leading-7 font-semibold text-ink tabular-nums">
            {fmtN(first.count)}
          </strong>
          <span className="text-xs text-ink-2">{first.label}</span>
        </div>

        <ArrowRightIcon
          className="h-3.5 w-3.5 shrink-0 text-ink-3"
          aria-hidden="true"
          {...ICON}
        />

        <div className="flex flex-col">
          <strong className="text-[20px] leading-7 font-semibold text-ink tabular-nums">
            {fmtN(last.count)}
          </strong>
          <span className="text-xs text-ink-2">{last.label}</span>
        </div>

        <Sparkline
          points={spark}
          className="ml-auto h-8 w-[120px] shrink-0"
        />
      </div>

      <div className="flex items-center justify-between gap-2 border-t border-line pt-3">
        <span className="tag" data-tone={health.tag}>
          <span
            aria-hidden="true"
            className={`h-1.5 w-1.5 rounded-full ${health.dot}`}
          />
          {health.label}
        </span>
        <span className="text-[13px] text-ink-3">
          {openSuggestions
            ? `${openSuggestions} suggestion${openSuggestions > 1 ? "s" : ""} waiting`
            : "No open suggestions"}
        </span>
      </div>
    </article>
  );
}

function NotInUseRow({ system }) {
  return (
    <li className="grid grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(80px,1fr)_40px] items-center gap-4 px-4 py-3 text-[13px] [&+&]:border-t [&+&]:border-line">
      <Link
        to={`/systems/${system.id}`}
        className="truncate font-medium text-ink hover:text-primary"
      >
        {system.name}
      </Link>

      <span className="text-ink-3">{system.stage}</span>

      <span
        className="h-1.5 overflow-hidden rounded-full bg-n-100"
        role="progressbar"
        aria-label="Overall progress"
        aria-valuenow={system.overallPct}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <span
          className="block h-full rounded-full bg-primary"
          style={{ width: `${system.overallPct}%` }}
        />
      </span>

      <span className="text-right tabular-nums text-ink-3">
        {system.overallPct}%
      </span>
    </li>
  );
}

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

export default function Monitoring() {
  /** Systems with monitoring switched on — in use means released and running. */
  const inUse = systems.filter((s) => s.stage === "Pilot" || s.stage === "Live");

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
              AIAE Monitoring
            </p>

            <h1 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              Monitoring
            </h1>
            <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
              Lead nurturing systems in {workspace.regionName} ·{" "}
              {workspace.workspaceName}. Only this workspace is shown.
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2 lg:flex">
            <Stat label="In use" value={inUse.length} />
            <Stat label="Not in use" value={notInUseSample.length} />
            <Stat
              label="Status"
              value={inUse.length ? "Running" : "Idle"}
              tone={inUse.length ? "approved" : true}
            />
          </dl>
        </header>

        <section className="border-t border-line px-5 pt-6 pb-6 sm:px-8">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="text-[15px] leading-4 font-semibold text-ink">
                  In use
                </span>
                <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-n-100 text-[12px] leading-none font-semibold text-ink-2 tabular-nums">
                  {inUse.length}
                </span>
              </div>
              <p className="mt-1 text-[13px] leading-5 text-ink-2">
                Connect evidence sources separately for each system.
              </p>
            </div>

            <button
              type="button"
              className="btn btn--secondary btn--sm"
              disabled
              title="Connect monitoring for a system from its Connections view"
            >
              <PlusIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Manage connections
            </button>
          </div>

          <div className="mt-4">
            {inUse.length === 0 ? (
              <EmptyState
                icon={PresentationChartLineIcon}
                title="No systems in use"
                description="Monitoring data appears after release. You can connect the evidence sources now."
                action={{ label: "View systems", to: "/systems" }}
              />
            ) : (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
                {inUse.map((system) => (
                  <SystemCard key={system.id} system={system} />
                ))}
              </div>
            )}
          </div>
        </section>

        <section className="border-t border-line px-5 pt-6 pb-6 sm:px-8">
          <div className="flex items-center gap-2">
            <span className="text-[15px] leading-4 font-semibold text-ink">
              Not in use yet
            </span>
            <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-n-100 text-[12px] leading-none font-semibold text-ink-2 tabular-nums">
              {notInUseSample.length}
            </span>
          </div>

          <ul className="m-0 mt-4 list-none overflow-hidden rounded-card border border-line bg-surface p-0">
            {notInUseSample.map((system) => (
              <NotInUseRow key={system.id} system={system} />
            ))}
          </ul>
        </section>
      </article>
    </div>
  );
}
