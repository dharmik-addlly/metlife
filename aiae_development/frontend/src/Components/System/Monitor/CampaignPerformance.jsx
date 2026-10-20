import { useState } from "react";
import {
  ArrowDownIcon,
  FunnelIcon,
  LanguageIcon,
  PaperAirplaneIcon,
  ShieldCheckIcon,
  SparklesIcon,
  UserGroupIcon,
} from "@heroicons/react/24/outline";
import Drawer from "../../../util/Drawer";
import Dropdown from "../../../util/Dropdown";
import { BarChart } from "../../../util/charts";
import { monitoringOverview } from "../../../data/mockData";

const ICON = { strokeWidth: 1.75 };

const RANGE_KEYS = ["24h", "7d", "30d"];

const STUCK_ICON = {
  language: LanguageIcon,
  shield: ShieldCheckIcon,
  message: PaperAirplaneIcon,
  select: FunnelIcon,
};

const ROLE_LABEL = {
  businessOwner: "Business Owner",
  compliance: "Compliance",
  dataOwner: "Data Owner",
};

const fmtN = (value) => {
  try {
    return Number(value).toLocaleString("en-IN");
  } catch {
    return String(value);
  }
};

const scale = (count, range) =>
  Math.max(0, Math.round(count * monitoringOverview.ranges[range].factor));

const pick = (list, value) =>
  value ? (list ?? []).find((item) => item.value === value) ?? null : null;

/**
 * Mirrors the reference funnel model: filter shares multiply the base counts,
 * channel choice changes the mix, stages never grow above the one before, and
 * every value scales with the selected range.
 */
function buildFunnel(range, filters) {
  const base = monitoringOverview.funnel;
  const prev = monitoringOverview.funnelPrev;
  const defs = monitoringOverview.filters;

  const journey = pick(defs.journeys, filters.journey);
  const source = pick(defs.sources, filters.source);
  const channel = pick(defs.channels, filters.channel);

  const out = [];
  base.forEach((stage, index) => {
    let share = 1;
    let mult = 1;
    if (journey) {
      share *= journey.share;
      mult *= journey.mult?.[index] ?? 1;
    }
    if (source) {
      share *= source.share;
      mult *= source.mult?.[index] ?? 1;
    }
    if (channel) {
      share *= channel.share ?? 1;
      mult *= channel.mult?.[index] ?? 1;
    }

    let value = scale(stage.count * share * mult, range);
    let previous =
      prev && prev[index] !== undefined
        ? scale(prev[index] * share * mult, range)
        : null;

    if (index > 0) {
      value = Math.min(value, out[index - 1].value);
      if (previous !== null && out[index - 1].previous !== null) {
        previous = Math.min(previous, out[index - 1].previous);
      }
    }

    out.push({
      id: stage.id,
      label: stage.label,
      value,
      previous,
      count: stage.count * share * mult,
    });
  });

  return out;
}

function FunnelStage({ stage, max, isWorst, conversion }) {
  const pct = max ? Math.round((stage.value / max) * 100) : 0;
  const prevPct = max && stage.previous !== null ? (stage.previous / max) * 100 : null;

  return (
    <li className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-[13px] leading-5 font-medium text-ink-2">
          {stage.label}
        </span>
        <span className="flex items-baseline gap-2">
          {prevPct !== null && (
            <span className="text-[11px] leading-4 text-ink-3 tabular-nums">
              was {fmtN(stage.previous)}
            </span>
          )}
          <span className="text-[13px] leading-5 font-semibold text-ink tabular-nums">
            {fmtN(stage.value)}
          </span>
        </span>
      </div>
      <div className="relative h-2.5 w-full overflow-hidden rounded-full bg-n-100">
        <div
          className="h-full rounded-full bg-primary"
          style={{ width: `${Math.max(pct, 1)}%` }}
        />
        {prevPct !== null && (
          <div
            className="absolute inset-y-0 w-0.5 bg-n-400"
            style={{ left: `${Math.min(prevPct, 100)}%` }}
            title={`Previous period: ${fmtN(stage.previous)}`}
          />
        )}
      </div>
      {conversion !== null && (
        <span
          className={`flex items-center gap-1 text-[11px] leading-4 tabular-nums ${
            isWorst ? "font-medium text-danger-700" : "text-ink-3"
          }`}
        >
          <ArrowDownIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
          {conversion}% from {stage.label.toLowerCase() === "selected" ? "previous" : "the step before"}
        </span>
      )}
    </li>
  );
}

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

function SuggestionDrawer({ suggestion, onClose }) {
  const roles = suggestion.approverRoles.map((role) => ROLE_LABEL[role] ?? role);

  return (
    <Drawer
      title={suggestion.title}
      description={`${suggestion.id} · ${suggestion.kind} suggestion`}
      width={600}
      onClose={onClose}
      footer={
        <button type="button" className="btn btn--primary" onClick={onClose}>
          Close
        </button>
      }
    >
      <div className="flex flex-col gap-5">
        <p className="text-[13px] leading-5 text-ink-2">{suggestion.summary}</p>

        <div className="flex flex-col gap-1.5">
          <h3 className="text-[12px] leading-4 font-semibold tracking-[0.01em] text-ink-3 uppercase">
            Evidence
          </h3>
          <p className="text-[13px] leading-5 text-ink-2">{suggestion.evidence}</p>
          <div className="flex flex-wrap gap-2">
            <span className="tag">{suggestion.sample}</span>
            <span className="tag" data-tone="warning">
              {suggestion.validation}
            </span>
          </div>
        </div>

        <div className="flex flex-col gap-1.5">
          <h3 className="text-[12px] leading-4 font-semibold tracking-[0.01em] text-ink-3 uppercase">
            Requirement affected
          </h3>
          <p className="text-[13px] leading-5 text-ink-2">
            <span className="font-mono text-[12px] text-blue-700">
              {suggestion.reqs.join(", ")}
            </span>{" "}
            {suggestion.reqTitle}
          </p>
        </div>

        <div className="rounded-ctl border border-line px-4 py-3">
          <p className="text-[11px] leading-4 font-semibold tracking-[0.01em] text-ink-3 uppercase">
            Expected effect
          </p>
          <p className="mt-0.5 text-[15px] leading-6 font-semibold text-ink">
            {suggestion.effect}
          </p>
        </div>

        <div className="flex flex-col gap-1.5">
          <h3 className="text-[12px] leading-4 font-semibold tracking-[0.01em] text-ink-3 uppercase">
            Who decides
          </h3>
          <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
            {roles.map((role) => (
              <li
                key={role}
                className="flex items-center gap-2 text-[13px] leading-5 text-ink-2"
              >
                <UserGroupIcon className="h-4 w-4 shrink-0 text-ink-3" aria-hidden="true" {...ICON} />
                {role}
              </li>
            ))}
          </ul>
          <p className="mt-1 text-[12px] leading-5 text-ink-3">
            {suggestion.complianceNote}
          </p>
        </div>

        <details className="rounded-ctl border border-line px-4 py-3">
          <summary className="cursor-pointer text-[12px] leading-5 font-semibold text-ink-2">
            Technical detail
          </summary>
          <ul className="mt-2 flex list-none flex-col gap-1.5 p-0">
            {suggestion.technical.map((item) => (
              <li key={item} className="flex gap-2 text-[12px] leading-5 text-ink-2">
                <span className="text-ink-3" aria-hidden="true">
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

export default function CampaignPerformance({ system }) {
  const overview = monitoringOverview;
  const [range, setRange] = useState("30d");
  const [filters, setFilters] = useState({
    journey: "",
    channel: "",
    source: "",
  });
  const [openRec, setOpenRec] = useState(null);

  const stages = buildFunnel(range, filters);
  const maxStage = stages[0]?.value ?? 1;

  const conversions = stages.map((stage, index) => {
    if (!index) return null;
    const before = stages[index - 1].value;
    return before ? Math.round((stage.value / before) * 100) : 0;
  });
  let worstIndex = -1;
  let worstValue = 101;
  conversions.forEach((value, index) => {
    if (value !== null && value < worstValue) {
      worstValue = value;
      worstIndex = index;
    }
  });

  const breakdowns = overview.breakdowns;
  const stageValue = (stageIndex, nextFilters) => {
    const rows = buildFunnel(range, nextFilters);
    return (rows[stageIndex] ?? rows[rows.length - 1] ?? { value: 0 }).value;
  };

  const journeyBars = overview.filters.journeys.map((journey) => ({
    label: journey.label,
    value: stageValue(breakdowns.journeyStage, {
      ...filters,
      journey: journey.value,
      source: filters.source,
    }),
  }));
  const sourceBars = overview.filters.sources.map((source) => ({
    label: source.label,
    value: stageValue(breakdowns.sourceStage, {
      ...filters,
      source: source.value,
      journey: filters.journey,
    }),
  }));

  const suggestion = openRec
    ? overview.suggestions.find((item) => item.id === openRec)
    : null;

  const filterField = (key, label, allLabel, options) => {
    const selectedOption =
      options.find((item) => item.value === filters[key])?.label ?? allLabel;
    return (
      <div className="min-w-[160px] flex-1">
        <label className="label">{label}</label>
        <Dropdown
          className="mt-1.5"
          label={selectedOption}
          ariaLabel={label}
          field
          full
          selected={filters[key] || ""}
          items={[
            {
              id: "",
              label: allLabel,
              onSelect: () => setFilters((current) => ({ ...current, [key]: "" })),
            },
            ...options.map((item) => ({
              id: item.value,
              label: item.label,
              onSelect: () =>
                setFilters((current) => ({ ...current, [key]: item.value })),
            })),
          ]}
        />
      </div>
    );
  };

  return (
    <div className="mx-auto flex max-w-[1200px] flex-col gap-4">
      <div className="card flex flex-wrap items-end gap-x-4 gap-y-3 px-5 py-4 sm:px-6">
        {filterField(
          "journey",
          "Journey",
          "All journeys",
          overview.filters.journeys,
        )}
        {filterField(
          "channel",
          "Channel",
          "All channels",
          overview.filters.channels,
        )}
        {filterField(
          "source",
          "Source",
          "All sources",
          overview.filters.sources,
        )}
        <div className="flex items-center rounded-ctl border border-line p-0.5">
          {RANGE_KEYS.map((key) => (
            <button
              key={key}
              type="button"
              onClick={() => setRange(key)}
              aria-pressed={range === key}
              className={`rounded-[calc(var(--radius-ctl)-2px)] px-2.5 py-1 text-[12px] leading-5 font-medium transition-colors duration-150 max-md:py-2 pointer-coarse:py-2 ${
                range === key ? "bg-blue-50 text-blue-800" : "text-ink-3 hover:text-ink-2"
              }`}
            >
              {key}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <article className="card px-5 py-4 sm:px-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-[15px] leading-6 font-semibold text-ink">
              Lead funnel · {overview.ranges[range].label}
            </h2>
            <span className="flex items-center gap-1.5 text-[11px] leading-4 text-ink-3">
              <span className="h-2.5 w-0.5 bg-n-400" aria-hidden="true" />
              {overview.ranges[range].prevLabel} · {system.name}
            </span>
          </div>
          <ol className="m-0 mt-4 flex list-none flex-col gap-3 p-0">
            {stages.map((stage, index) => (
              <FunnelStage
                key={stage.id}
                stage={stage}
                max={maxStage}
                isWorst={index === worstIndex}
                conversion={conversions[index]}
              />
            ))}
          </ol>
          <p className="mt-4 flex items-start gap-2 rounded-ctl bg-warning-50 px-3 py-2 text-[12px] leading-5 text-warning-700">
            <FunnelIcon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            {overview.dropText}
          </p>
        </article>

        <article className="card px-5 py-4 sm:px-6">
          <h2 className="text-[15px] leading-6 font-semibold text-ink">
            Change vs {overview.ranges[range].prevLabel}
          </h2>
          <ul className="m-0 mt-3 flex list-none flex-col p-0">
            {stages.map((stage) => {
              const delta =
                stage.previous === null || stage.previous === 0
                  ? null
                  : Math.round(((stage.value - stage.previous) / stage.previous) * 100);
              return (
                <li
                  key={stage.id}
                  className="flex items-center justify-between gap-3 border-b border-line py-2.5 last:border-b-0"
                >
                  <span className="text-[13px] leading-5 text-ink-2">
                    {stage.label}
                  </span>
                  <strong
                    className={`text-[13px] leading-5 font-semibold tabular-nums ${
                      delta === null
                        ? "text-ink-3"
                        : delta >= 0
                          ? "text-success-700"
                          : "text-danger-700"
                    }`}
                  >
                    {delta === null
                      ? "—"
                      : `${delta >= 0 ? "+" : "−"}${Math.abs(delta)}%`}
                  </strong>
                </li>
              );
            })}
          </ul>
        </article>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <article className="card px-5 py-4 sm:px-6">
          <BarChart
            title={breakdowns.journeyTitle}
            items={journeyBars}
            orientation="horizontal"
            unit="leads"
          />
        </article>
        <article className="card px-5 py-4 sm:px-6">
          <BarChart
            title={breakdowns.sourceTitle}
            items={sourceBars}
            orientation="horizontal"
            unit="leads"
          />
        </article>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <article className="card px-5 py-4 sm:px-6">
          <h2 className="text-[15px] leading-6 font-semibold text-ink">
            Stuck leads
          </h2>
          <ul className="m-0 mt-3 flex list-none flex-col gap-3 p-0">
            {overview.stuck.map((item) => {
              const Icon = STUCK_ICON[item.icon] ?? FunnelIcon;
              return (
                <li key={item.id} className="flex items-start gap-3">
                  <span className="grid h-8 w-8 shrink-0 place-items-center rounded-ctl bg-n-100 text-ink-3">
                    <Icon className="h-4 w-4" aria-hidden="true" {...ICON} />
                  </span>
                  <div className="min-w-0">
                    <p className="text-[13px] leading-5 font-semibold text-ink">
                      {item.label.replace("{n}", fmtN(scale(item.count, range)))}
                    </p>
                    <p className="mt-0.5 text-[12px] leading-5 text-ink-3">
                      {item.reason}
                    </p>
                    {item.recId && (
                      <button
                        type="button"
                        onClick={() => setOpenRec(item.recId)}
                        className="mt-1 text-[12px] leading-5 font-medium text-blue-700 hover:underline max-md:py-2 pointer-coarse:py-2"
                      >
                        See suggestion {item.recId}
                      </button>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        </article>

        <article className="card overflow-hidden">
          <div className="px-5 py-4 sm:px-6">
            <h2 className="text-[15px] leading-6 font-semibold text-ink">
              AIAE suggestions
            </h2>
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
          onClose={() => setOpenRec(null)}
        />
      )}
    </div>
  );
}
