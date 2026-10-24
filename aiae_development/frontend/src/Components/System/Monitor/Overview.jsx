/* eslint-disable react-refresh/only-export-components --
   The refresh timestamp the evidence bar reads lives here beside the view
   that writes it. */
import { useEffect, useState } from "react";
import {
  ArrowPathIcon,
  ArrowRightIcon,
  ArrowTrendingDownIcon,
  ArrowTrendingUpIcon,
  ClockIcon,
  ExclamationTriangleIcon,
  InformationCircleIcon,
  SparklesIcon,
  UserGroupIcon,
} from "@heroicons/react/24/outline";
import Drawer from "../../../util/Drawer";
import Toast from "../../../util/Toast";
import { createSessionStore } from "../../../util/sessionStore";
import { Sparkline } from "../../../util/charts";
import { FunnelStage } from "./FunnelBars";
import { funnelMetrics } from "./funnelMath";
import {
  latest,
  openChange,
  setViewingVersion,
  startChange,
  useChanges,
  useViewingVersion,
  useLiveVersion,
  versionsFor,
  viewingVersionFor,
} from "../../../util/changeKit";
import Dropdown from "../../../util/Dropdown";
import { monitoringConnections, monitoringOverview } from "../../../data/mockData";

const ICON = { strokeWidth: 1.75 };

const RANGE_KEYS = ["24h", "7d", "30d"];

export const overviewProgress = createSessionStore(() => ({
  refreshedAt: null,
}));

const fmtN = (value) => {
  try {
    return Number(value).toLocaleString("en-IN");
  } catch {
    return String(value);
  }
};

const scale = (count, range) =>
  Math.round(count * monitoringOverview.ranges[range].factor);

const refreshedLabel = (at) => {
  if (!at) return "just now";
  const sec = Math.max(0, Math.round((Date.now() - at) / 1000));
  if (sec < 10) return "just now";
  if (sec < 60) return `${sec}s ago`;
  return `${Math.round(sec / 60)}m ago`;
};

const DELTA_TONE = {
  success: "text-success-700",
  danger: "text-danger-700",
  neutral: "text-ink-3",
};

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

function KpiTile({ kpi, range }) {
  const value = kpi.values[range];
  const delta = kpi.deltas?.[range];
  // The colour says which way it moved, from the sign on the change itself: up
  // is green, down is red, and "No change" stays neutral.
  const direction = delta
    ? /^\+/.test(delta)
      ? "up"
      : /^[−-]/.test(delta)
        ? "down"
        : "flat"
    : "flat";
  const tone = direction === "up" ? "success" : direction === "down" ? "danger" : "neutral";
  const TrendIcon = direction === "down" ? ArrowTrendingDownIcon : ArrowTrendingUpIcon;

  return (
    <article className="card flex flex-col gap-1.5 px-4 pt-4 pb-3">
      <p className="text-[12px] leading-4 font-medium text-ink-3">
        {kpi.label}
      </p>
      <p className="flex items-baseline gap-1 text-ink">
        <span className="text-[28px] leading-8 font-semibold tracking-[-0.02em]">
          {value}
        </span>
        {kpi.unit && kpi.unit !== "count" && (
          <span className="text-[13px] font-medium text-ink-3">{kpi.unit}</span>
        )}
      </p>

      {delta && (
        <span
          className={`flex items-center gap-1 text-[12px] leading-4 font-medium ${
            tone === "neutral" ? DELTA_TONE.neutral : DELTA_TONE[tone]
          }`}
        >
          {tone !== "neutral" && (
            <TrendIcon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" {...ICON} />
          )}
          {delta}
        </span>
      )}

      {/* The trend runs the width of the tile, so the shape of the last two weeks
          is something you can read, not a squiggle in the corner. */}
      {kpi.spark && (
        <Sparkline
          points={kpi.spark}
          className="-mx-1 mt-1 h-12"
        />
      )}

      {kpi.hint && (
        <p className="text-[11px] leading-4 text-ink-3">{kpi.hint}</p>
      )}
    </article>
  );
}

const ROLE_LABEL = {
  businessOwner: "Business Owner",
  compliance: "Compliance",
  dataOwner: "Data Owner",
};

function SuggestionCard({ suggestion, onOpen }) {
  return (
    <li>
      <button
        type="button"
        onClick={onOpen}
        className="flex w-full flex-col gap-2 border-t border-line px-5 py-4 text-left transition-colors duration-150 first:border-t-0 hover:bg-n-25 sm:px-6"
      >
        <span className="flex flex-wrap items-center gap-1.5">
          <span className="tag" data-tone="ai">
            <SparklesIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
            Suggested by AIAE
          </span>
          <span className="font-mono text-[11px] leading-4 text-blue-700">
            {suggestion.id}
          </span>
        </span>
        <strong className="text-[14px] leading-5 font-semibold text-ink">
          {suggestion.title}
        </strong>
        <span className="text-[12px] leading-5 text-ink-2">
          {suggestion.summary}
        </span>
        <span className="flex flex-wrap items-center gap-2 text-[11px] leading-4 text-ink-3">
          <span className="tag">
            <UserGroupIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
            {suggestion.sample}
          </span>
          <span className="tag" data-tone="warning">
            {suggestion.validation}
          </span>
          <span>{suggestion.impact}</span>
        </span>
      </button>
    </li>
  );
}

function SuggestionDrawer({ suggestion, changeState, onStartChange, onOpenChange, onClose }) {
  const roles = suggestion.approverRoles.map(
    (role) => ROLE_LABEL[role] ?? role,
  );
  const inChange = changeState === "in-change" || changeState === "released";

  return (
    <Drawer
      title={suggestion.title}
      description={`${suggestion.id} · Business suggestion`}
      width={560}
      onClose={onClose}
      footer={
        <>
          {!inChange && (
            <button type="button" className="btn btn--secondary" onClick={onClose}>
              Decline
            </button>
          )}
          {inChange ? (
            <button
              type="button"
              className="btn btn--primary"
              onClick={() => onOpenChange?.()}
            >
              Open the change
              <ArrowRightIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
            </button>
          ) : (
            <button
              type="button"
              className="btn btn--primary"
              onClick={() => onStartChange?.(suggestion)}
            >
              <SparklesIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Start a change
            </button>
          )}
        </>
      }
    >
      <div className="flex flex-col gap-5">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="tag">Business</span>
          <span className="tag" data-tone="ai">
            <SparklesIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
            Suggested by AIAE
          </span>
          <span className="font-mono text-[11px] leading-4 text-blue-700">
            {suggestion.id}
          </span>
        </div>

        <p className="text-[13px] leading-6 text-ink-2">{suggestion.summary}</p>

        <section>
          <h3 className="text-[13px] leading-5 font-semibold text-ink">
            Evidence
          </h3>
          <p className="mt-1 text-[13px] leading-6 text-ink-2">
            {suggestion.evidence}
          </p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            <span className="tag" data-tone="info">
              {suggestion.sample}
            </span>
            <span className="tag" data-tone="warning">
              {suggestion.validation}
            </span>
          </div>
        </section>

        <section>
          <h3 className="text-[13px] leading-5 font-semibold text-ink">
            Requirement affected
          </h3>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-[13px] leading-5 text-ink-2">
            <span className="font-mono text-[12px] text-blue-700">
              {suggestion.reqs.join(", ")}
            </span>
            {suggestion.reqTitle}
          </p>
        </section>

        <section>
          <h3 className="text-[13px] leading-5 font-semibold text-ink">
            Expected effect
          </h3>
          <p className="mt-1 text-[13px] leading-6 text-ink-2">
            {suggestion.effect}
          </p>
        </section>

        <section>
          <h3 className="text-[13px] leading-5 font-semibold text-ink">
            Who decides
          </h3>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {roles.map((role) => (
              <span key={role} className="tag">
                {role}
              </span>
            ))}
          </div>
          <p className="mt-2 flex items-start gap-2 text-[12px] leading-5 text-ink-3">
            <InformationCircleIcon
              className="mt-0.5 h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            {suggestion.complianceNote}
          </p>
        </section>

        <details className="group/suggestion rounded-ctl border border-line">
          <summary className="flex cursor-pointer list-none items-center justify-between gap-2 px-4 py-3 text-[13px] leading-5 font-medium text-ink-2 transition-colors duration-150 hover:bg-n-25 [&::-webkit-details-marker]:hidden">
            Technical detail
            <span
              aria-hidden="true"
              className="text-ink-3 transition-transform duration-150 group-open/suggestion:rotate-90"
            >
              ›
            </span>
          </summary>
          <ul className="m-0 flex list-none flex-col gap-2 px-4 pt-0 pb-3 text-[13px] leading-5 text-ink-2">
            {suggestion.technical.map((item) => (
              <li key={item} className="flex gap-2">
                <span aria-hidden="true" className="text-ink-3">
                  ·
                </span>
                {item}
              </li>
            ))}
          </ul>
        </details>
      </div>
    </Drawer>
  );
}

function IncidentsDrawer({ version, onClose }) {
  const rows = monitoringOverview.incidentLog;

  return (
    <Drawer
      title="Incident history"
      description={`Version ${version} · ${monitoringOverview.incidents} open`}
      width={560}
      onClose={onClose}
      footer={
        <button type="button" className="btn btn--primary" onClick={onClose}>
          Close
        </button>
      }
    >
      <div className="flex flex-col gap-4">
        <p className="text-[12px] leading-5 text-ink-3">
          AIAE keeps incident records with the monitoring evidence. Nothing
          changes in the system from this view.
        </p>
        <ul className="m-0 flex list-none flex-col gap-3 p-0">
          {rows.map((row) => (
            <li
              key={row.id}
              className="flex items-start gap-3 rounded-ctl border border-line px-4 py-3"
            >
              <span
                className="tag shrink-0"
                data-tone={row.status === "Open" ? "warning" : "success"}
              >
                {row.status}
              </span>
              <div className="min-w-0">
                <strong className="block text-[13px] leading-5 font-semibold text-ink">
                  {row.id} · {row.title}
                </strong>
                <p className="mt-0.5 text-[12px] leading-5 text-ink-2">
                  {row.detail}
                </p>
                <span className="mt-1 flex items-center gap-1.5 text-[11px] leading-4 text-ink-3">
                  <ClockIcon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" {...ICON} />
                  {row.timeAgo}
                </span>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </Drawer>
  );
}

export default function Overview({ system, onRequestChanges, onStartChange }) {
  const state = overviewProgress.use(system.id);
  useChanges(system.id);
  useLiveVersion(system.id);
  useViewingVersion(system.id);
  const [range, setRange] = useState("30d");
  const [openRec, setOpenRec] = useState(null);
  const [incidentsOpen, setIncidentsOpen] = useState(false);
  const [toast, setToast] = useState(null);

  const versions = versionsFor(system);
  const viewing = viewingVersionFor(system);
  const liveVersion = versions.find((item) => item.live)?.version ?? 1;
  const viewingLive = viewing === liveVersion;

  const versionItems = versions.map((item) => ({
    id: String(item.version),
    label: `Version ${item.version}${item.live ? " · live" : ""}`,
    detail: item.live ? undefined : "kept for roll-back",
    onSelect: () => setViewingVersion(system, item.version),
  }));

  const activeChange = openChange(system) || latest(system);
  const changeState =
    activeChange && activeChange.recId === openRec
      ? activeChange.status === "released"
        ? "released"
        : activeChange.status === "rolled-back"
          ? "pending"
          : "in-change"
      : "pending";

  const overview = monitoringOverview;
  const [primary, ...rest] = overview.kpis;
  const funnelStages = overview.funnel.map((stage, index) => ({
    ...stage,
    value: scale(stage.count, range),
    previous:
      overview.funnelPrev?.[index] === undefined
        ? null
        : scale(overview.funnelPrev[index], range),
  }));
  const { conversions, worstIndex } = funnelMetrics(funnelStages);
  const maxStage = funnelStages[0]?.value ?? 1;
  const last = funnelStages[funnelStages.length - 1] ?? { value: 0 };

  const ready = monitoringConnections.sources.every(
    (source) =>
      source.builtIn ||
      ["connected", "available"].indexOf(source.status) !== -1,
  );

  const suggestion = openRec
    ? overview.suggestions.find((item) => item.id === openRec)
    : null;

  const firstSuggestion = overview.suggestions[0] ?? null;

  useEffect(() => {
    if (!toast) return undefined;
    const timer = setTimeout(() => setToast(null), 6000);
    return () => clearTimeout(timer);
  }, [toast]);

  const refresh = () => {
    overviewProgress.write(system.id, (current) => ({
      ...current,
      refreshedAt: Date.now(),
    }));
    setToast({
      tone: "info",
      title: "Monitoring evidence refreshed",
      text: "Sample monitoring evidence refreshed.",
    });
  };

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-ai-500"
              />
              AIAE Monitoring · Overview
            </p>

            <h1 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              {system.name}
            </h1>
            <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
              Lead funnel and AIAE suggestions · refreshed{" "}
              {refreshedLabel(state.refreshedAt)}
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2 lg:flex">
            <Stat label="Health" value="Healthy" tone="approved" />
            <Stat label="Version" value={viewing} />
            <Stat
              label="Suggestions"
              value={overview.suggestions.length}
              tone={overview.suggestions.length ? true : false}
            />
          </dl>
        </header>

        <section className="flex flex-wrap items-center gap-x-4 gap-y-3 border-t border-line px-5 pt-4 pb-4 sm:px-6">
          <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-2">
            <span className="min-w-0 truncate text-[13px] leading-5 text-ink-2">
              <strong className="font-semibold text-ink">
                Version {viewing}
              </strong>{" "}
              · {system.name}
            </span>
            {!viewingLive && (
              <span className="tag shrink-0" data-tone="neutral">
                Viewing an earlier version · records kept
              </span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              className={`btn btn--sm ${firstSuggestion ? "btn--secondary" : "btn--primary"}`}
              onClick={() => onRequestChanges?.()}
            >
              <SparklesIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Request change
            </button>
            {firstSuggestion && (
              <button
                type="button"
                className="btn btn--sm btn--primary"
                onClick={() => setOpenRec(firstSuggestion.id)}
              >
                Review {overview.suggestions.length} suggestion
                {overview.suggestions.length > 1 ? "s" : ""}
              </button>
            )}
            {versions.length > 1 && (
              <Dropdown
                className="min-w-[132px]"
                ariaLabel="Version"
                label={`Version ${viewing}`}
                selected={String(viewing)}
                items={versionItems}
              />
            )}
            <button
              type="button"
              className="btn btn--sm btn--secondary"
              onClick={refresh}
              disabled={!ready}
            >
              <ArrowPathIcon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" {...ICON} />
              Refresh
            </button>
            <button
              type="button"
              className="btn btn--sm btn--ghost"
              onClick={() => setIncidentsOpen(true)}
            >
              <ExclamationTriangleIcon
                className="h-3.5 w-3.5 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Incidents
            </button>

            <div className="flex items-center rounded-ctl border border-line p-0.5">
              {RANGE_KEYS.map((key) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setRange(key)}
                  aria-pressed={range === key}
                  className={`rounded-[calc(var(--radius-ctl)-2px)] px-2.5 py-1 text-[12px] leading-5 font-medium transition-colors duration-150 max-md:py-2 pointer-coarse:py-2 ${
                    range === key
                      ? "bg-blue-50 text-blue-800"
                      : "text-ink-3 hover:text-ink-2"
                  }`}
                >
                  {key}
                </button>
              ))}
            </div>
          </div>
        </section>
      </article>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <KpiTile kpi={primary} range={range} />
        {rest.slice(0, 2).map((kpi) => (
          <KpiTile key={kpi.id} kpi={kpi} range={range} />
        ))}
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1.6fr_1fr]">
        <article className="card flex flex-col gap-5 px-5 py-5 sm:px-6">
          <div className="flex flex-wrap items-end justify-between gap-2">
            <div>
              <h2 className="text-[15px] leading-6 font-semibold text-ink">
                Lead funnel · {overview.ranges[range].label}
              </h2>
              <p className="mt-0.5 text-[12px] leading-5 text-ink-3">
                {overview.heroLabel}
              </p>
            </div>
            <span className="text-[28px] leading-8 font-semibold tracking-[-0.02em] text-ink tabular-nums">
              {fmtN(last.value)}
            </span>
          </div>

          <div className="flex flex-col gap-3">
            <span className="flex items-center gap-3 text-[11px] leading-4 text-ink-3">
              <span className="flex items-center gap-1.5">
                <span className="h-2 w-3 rounded-r-[3px] bg-primary" aria-hidden="true" />
                This period
              </span>
              <span className="flex items-center gap-1.5">
                <span className="h-1 w-3 rounded-r-[2px] bg-n-300" aria-hidden="true" />
                <span className="first-letter:uppercase">
                  {overview.ranges[range].prevLabel}
                </span>
              </span>
            </span>

            <ol className="m-0 flex list-none flex-col gap-2.5 p-0">
              {funnelStages.map((stage, index) => (
                <FunnelStage
                  key={stage.id}
                  stage={stage}
                  max={maxStage}
                  isWorst={index === worstIndex}
                  conversion={conversions[index]}
                />
              ))}
            </ol>
          </div>

          {overview.dropText && (
            <p className="flex items-start gap-2 border-t border-line pt-4 text-[12px] leading-5 text-ink-3">
              <InformationCircleIcon
                className="mt-0.5 h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              {overview.dropText}
            </p>
          )}
        </article>

        <article className="card flex flex-col overflow-hidden px-0 py-0">
          <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-4 sm:px-6">
            <div>
              <h2 className="text-[15px] leading-6 font-semibold text-ink">
                AIAE suggestions
              </h2>
              <p className="mt-0.5 text-[12px] leading-5 text-ink-3">
                Nothing changes until the right person approves.
              </p>
            </div>
            <span className="tag" data-tone="success">
              {overview.suggestions.length} waiting
            </span>
          </div>

          <ul className="m-0 list-none p-0">
            {overview.suggestions.map((item) => (
              <SuggestionCard
                key={item.id}
                suggestion={item}
                onOpen={() => setOpenRec(item.id)}
              />
            ))}
          </ul>
        </article>
      </div>

      {suggestion && (
        <SuggestionDrawer
          suggestion={suggestion}
          changeState={changeState}
          onStartChange={(suggestionToStart) => {
            startChange(system, suggestionToStart.id);
            setOpenRec(null);
            onStartChange?.("scope");
          }}
          onOpenChange={() => {
            setOpenRec(null);
            onStartChange?.("scope");
          }}
          onClose={() => setOpenRec(null)}
        />
      )}

      {incidentsOpen && (
        <IncidentsDrawer version={viewing} onClose={() => setIncidentsOpen(false)} />
      )}

      {toast && <Toast {...toast} onClose={() => setToast(null)} />}
    </div>
  );
}
