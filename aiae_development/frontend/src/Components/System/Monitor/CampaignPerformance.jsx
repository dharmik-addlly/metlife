import { useState } from "react";
import {
  ArrowDownIcon,
  ArrowUpIcon,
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
import { EndToEnd, FunnelStage } from "./FunnelBars";
import { changePercent, fmtN, funnelMetrics, signed } from "./funnelMath";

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

/** Change per step as bars from a zero line: up to the right, down to the left. */
function ChangeBars({ stages }) {
  const deltas = stages.map(changePercent);
  const hasDown = deltas.some((value) => value !== null && value < 0);
  const maxAbs = Math.max(10, ...deltas.map((value) => Math.abs(value ?? 0)));
  const zero = hasDown ? 50 : 0;
  const reach = hasDown ? 50 : 100;

  return (
    <ul className="m-0 mt-3 flex flex-1 list-none flex-col p-0">
      {stages.map((stage, index) => {
        const delta = deltas[index];
        const width = delta === null ? 0 : (Math.abs(delta) / maxAbs) * reach;
        const up = delta !== null && delta >= 0;

        return (
          <li
            key={stage.id}
            className="grid flex-1 grid-cols-[minmax(92px,132px)_1fr] items-center gap-3 border-b border-line py-2 last:border-b-0"
          >
            <div className="min-w-0">
              <p className="truncate text-[13px] leading-5 text-ink-2">{stage.label}</p>
              {stage.previous !== null && (
                <p className="text-[11px] leading-4 text-ink-3 tabular-nums">
                  {fmtN(stage.previous)} → {fmtN(stage.value)}
                </p>
              )}
            </div>

            <div className={hasDown ? "px-14" : "pr-16"}>
              <div className="relative h-6">
                <span
                  aria-hidden="true"
                  className="absolute inset-y-0 w-px bg-n-300"
                  style={{ left: `${zero}%` }}
                />
                {delta !== null && (
                  <span
                    aria-hidden="true"
                    className={`absolute top-1/2 h-3 -translate-y-1/2 transition-[width] duration-300 ease-out ${
                      up
                        ? "rounded-r-[4px] bg-success-600"
                        : "rounded-l-[4px] bg-danger-600"
                    }`}
                    style={
                      up
                        ? { left: `${zero}%`, width: `max(${width}%, 2px)` }
                        : { right: `${100 - zero}%`, width: `max(${width}%, 2px)` }
                    }
                  />
                )}
                <span
                  className="absolute top-1/2 flex -translate-y-1/2 items-center gap-1 text-[13px] leading-5 font-semibold text-ink tabular-nums"
                  style={
                    up || delta === null
                      ? { left: `calc(${zero}% + ${width}% + 8px)` }
                      : { right: `calc(${100 - zero}% + ${width}% + 8px)` }
                  }
                >
                  {delta !== null &&
                    (up ? (
                      <ArrowUpIcon
                        className="h-3 w-3 shrink-0 text-success-600"
                        aria-hidden="true"
                        strokeWidth={2.25}
                      />
                    ) : (
                      <ArrowDownIcon
                        className="h-3 w-3 shrink-0 text-danger-600"
                        aria-hidden="true"
                        strokeWidth={2.25}
                      />
                    ))}
                  {delta === null ? "—" : `${Math.abs(delta)}%`}
                  <span className="sr-only">{up ? " up" : " down"}</span>
                </span>
              </div>
            </div>
          </li>
        );
      })}
    </ul>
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

  const { conversions, worstIndex } = funnelMetrics(stages);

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
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-ai-500"
              />
              AIAE Monitoring · Campaign performance
            </p>

            <h1 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              {system.name}
            </h1>
            <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
              Lead funnel, conversion and where leads get stuck ·{" "}
              {overview.ranges[range].label}
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2 lg:flex">
            <Stat label="Selected" value={fmtN(stages[0]?.value ?? 0)} />
            <Stat
              label="Handed to sales"
              value={fmtN(stages[stages.length - 1]?.value ?? 0)}
            />
            <Stat
              label="Suggestions"
              value={overview.suggestions.length}
              tone={overview.suggestions.length ? true : false}
            />
          </dl>
        </header>

        <section className="flex flex-wrap items-end gap-x-4 gap-y-3 border-t border-line px-5 pt-6 pb-6 sm:px-8">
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
        </section>
      </article>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <article className="card px-5 py-4 sm:px-6">
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
            <h2 className="text-[15px] leading-6 font-semibold text-ink">
              Lead funnel · {overview.ranges[range].label}
            </h2>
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
          </div>

          <EndToEnd stages={stages} />

          <ol className="m-0 mt-4 flex list-none flex-col gap-2.5 p-0">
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

          <details className="mt-3">
            <summary className="cursor-pointer text-[12px] leading-5 font-medium text-blue-700">
              View as table
            </summary>
            <table className="mt-2 w-full border-collapse text-[12px] leading-5">
              <thead>
                <tr className="border-b border-line text-left text-ink-3">
                  <th className="py-1.5 pr-2 font-medium">Step</th>
                  <th className="px-2 py-1.5 text-right font-medium">This period</th>
                  <th className="px-2 py-1.5 text-right font-medium">Previous</th>
                  <th className="px-2 py-1.5 text-right font-medium">Change</th>
                  <th className="py-1.5 pl-2 text-right font-medium">From step before</th>
                </tr>
              </thead>
              <tbody>
                {stages.map((stage, index) => (
                  <tr key={stage.id} className="border-b border-line last:border-b-0">
                    <th className="py-1.5 pr-2 text-left font-medium text-ink-2">
                      {stage.label}
                    </th>
                    <td className="px-2 py-1.5 text-right text-ink tabular-nums">
                      {fmtN(stage.value)}
                    </td>
                    <td className="px-2 py-1.5 text-right text-ink-2 tabular-nums">
                      {stage.previous === null ? "—" : fmtN(stage.previous)}
                    </td>
                    <td className="px-2 py-1.5 text-right text-ink-2 tabular-nums">
                      {signed(changePercent(stage))}
                    </td>
                    <td className="py-1.5 pl-2 text-right text-ink-2 tabular-nums">
                      {conversions[index] === null ? "—" : `${conversions[index]}%`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        </article>

        <article className="card flex flex-col px-5 py-4 sm:px-6">
          <h2 className="text-[15px] leading-6 font-semibold text-ink">
            Change vs {overview.ranges[range].prevLabel}
          </h2>
          <p className="mt-0.5 text-[12px] leading-5 text-ink-3">
            How far each step moved. Bars grow from zero.
          </p>
          <ChangeBars stages={stages} />
        </article>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <article className="card px-5 py-4 sm:px-6">
          <BarChart
            title={breakdowns.journeyTitle}
            items={journeyBars}
            orientation="horizontal"
            unit="leads"
            showShare
          />
        </article>
        <article className="card px-5 py-4 sm:px-6">
          <BarChart
            title={breakdowns.sourceTitle}
            items={sourceBars}
            orientation="horizontal"
            unit="leads"
            showShare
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
