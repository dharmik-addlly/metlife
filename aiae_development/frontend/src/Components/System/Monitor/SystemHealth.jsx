import { useState } from "react";
import {
  CheckCircleIcon,
  ChatBubbleLeftRightIcon,
  ClockIcon,
  FunnelIcon,
  LanguageIcon,
  PaperAirplaneIcon,
  ShieldCheckIcon,
  SparklesIcon,
  UserGroupIcon,
  ArrowsRightLeftIcon,
  ArrowTrendingUpIcon,
} from "@heroicons/react/24/outline";
import Drawer from "../../../util/Drawer";
import ProgressRing from "../../../util/ProgressRing";
import { BarChart, LineChart } from "../../../util/charts";
import {
  monitoringHealth,
  monitoringOverview,
} from "../../../data/mockData";
import { useViewingVersion, viewingVersionFor } from "../../../util/changeKit";

const ICON = { strokeWidth: 1.75 };

const RANGE_KEYS = ["24h", "7d", "30d"];

const PIPELINE_ICON = {
  select: FunnelIcon,
  shield: ShieldCheckIcon,
  language: LanguageIcon,
  clock: ClockIcon,
  send: PaperAirplaneIcon,
  message: ChatBubbleLeftRightIcon,
  "hand-off": ArrowsRightLeftIcon,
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

const fillScale = (template, scale, range) => {
  if (typeof template !== "string" || !scale) return template;
  return template.replace(/\{(\w+)\}/g, (_, key) => {
    const base = scale[key] ?? 0;
    const factor = monitoringOverview.ranges[range]?.factor ?? 1;
    return Math.round(base * factor).toLocaleString("en-IN");
  });
};

function PipelineNode({ node, onOpen }) {
  const Icon = PIPELINE_ICON[node.icon] ?? ArrowTrendingUpIcon;
  const watching = node.status === "watch";

  return (
    <li className="min-w-[168px] flex-1">
      <button
        type="button"
        onClick={() => onOpen(node)}
        className="flex h-full w-full flex-col gap-1.5 rounded-ctl border border-line px-3 py-3 text-left transition-colors duration-150 hover:border-n-300 hover:bg-n-25"
      >
        <span className="flex items-center gap-2">
          <Icon className="h-4 w-4 shrink-0 text-ink-3" aria-hidden="true" {...ICON} />
          <span className="min-w-0 flex-1 text-[12px] leading-4 font-semibold text-ink">
            {node.label}
          </span>
        </span>
        <span
          className="tag self-start"
          data-tone={watching ? "warning" : "success"}
        >
          {watching ? "Watch" : "Healthy"} · {node.p95}
        </span>
        <span className="text-[11px] leading-4 text-ink-3">{node.volume}</span>
      </button>
    </li>
  );
}

function PipelineDrawer({ node, version, onClose, onReviewRec }) {
  const Icon = PIPELINE_ICON[node.icon] ?? ArrowTrendingUpIcon;
  const rec = node.recId
    ? monitoringOverview.suggestions.find((item) => item.id === node.recId)
    : null;

  return (
    <Drawer
      title={node.label}
      description={`Version ${version} · ${node.status === "watch" ? "Watch" : "Healthy"}`}
      width={520}
      onClose={onClose}
      footer={
        <button type="button" className="btn btn--primary" onClick={onClose}>
          Close
        </button>
      }
    >
      <div className="flex flex-col gap-5">
        <span className="flex items-center gap-2.5">
          <span className="grid h-9 w-9 place-items-center rounded-ctl bg-n-100 text-ink-3">
            <Icon className="h-4.5 w-4.5" aria-hidden="true" {...ICON} />
          </span>
          <span className="text-[13px] leading-5 text-ink-2">{node.note}</span>
        </span>

        <dl className="m-0 grid grid-cols-3 gap-3">
          <div className="rounded-ctl border border-line px-3 py-2.5">
            <dt className="text-[11px] leading-4 text-ink-3">p95</dt>
            <dd className="mt-0.5 text-[15px] leading-5 font-semibold text-ink tabular-nums">
              {node.p95}
            </dd>
          </div>
          <div className="rounded-ctl border border-line px-3 py-2.5">
            <dt className="text-[11px] leading-4 text-ink-3">Errors</dt>
            <dd className="mt-0.5 text-[15px] leading-5 font-semibold text-ink tabular-nums">
              {node.errors}
            </dd>
          </div>
          <div className="rounded-ctl border border-line px-3 py-2.5">
            <dt className="text-[11px] leading-4 text-ink-3">Status</dt>
            <dd className="mt-0.5 text-[15px] leading-5 font-semibold text-ink">
              {node.status === "watch" ? "Watch" : "Healthy"}
            </dd>
          </div>
        </dl>

        {rec && (
          <button
            type="button"
            onClick={() => onReviewRec(rec.id)}
            className="flex items-start gap-3 rounded-ctl border border-ai-200 bg-ai-25 px-4 py-3 text-left transition-colors duration-150 hover:bg-ai-50"
          >
            <SparklesIcon className="mt-0.5 h-4 w-4 shrink-0 text-ai-600" aria-hidden="true" {...ICON} />
            <span className="min-w-0">
              <span className="block text-[12px] leading-5 font-semibold text-ink">
                {rec.title}
              </span>
              <span className="mt-0.5 block text-[11px] leading-4 text-ink-3">
                {rec.id} · review this suggestion
              </span>
            </span>
          </button>
        )}
      </div>
    </Drawer>
  );
}

function GuardrailDrawer({ guard, range, onClose }) {
  const value = fillScale(guard.value, guard.scale, range);
  const detail = fillScale(guard.detail, guard.scale, range);

  return (
    <Drawer
      title={guard.label}
      description="Guardrail evidence"
      width={520}
      onClose={onClose}
      footer={
        <button type="button" className="btn btn--primary" onClick={onClose}>
          Close
        </button>
      }
    >
      <div className="flex flex-col gap-5">
        <p className="text-[13px] leading-5 text-ink-2">{detail}</p>
        <div className="flex items-baseline gap-2 rounded-ctl border border-line px-4 py-3">
          <span className="text-[22px] leading-7 font-semibold text-ink tabular-nums">
            {value}
          </span>
          {guard.valueNote && (
            <span className="text-[12px] leading-5 text-ink-3">
              {guard.valueNote}
            </span>
          )}
        </div>
      </div>
    </Drawer>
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
  const roles = suggestion.approverRoles.map(
    (role) => ROLE_LABEL[role] ?? role,
  );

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
          <p className="text-[13px] leading-5 text-ink-2">
            {suggestion.evidence}
          </p>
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
              <li
                key={item}
                className="flex gap-2 text-[12px] leading-5 text-ink-2"
              >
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

export default function SystemHealth({ system, onRequestChanges }) {
  const [range, setRange] = useState("30d");
  const [node, setNode] = useState(null);
  const [guard, setGuard] = useState(null);
  const [openRec, setOpenRec] = useState(null);

  useViewingVersion(system.id);
  const viewing = viewingVersionFor(system);

  const health = monitoringHealth;
  const overview = monitoringOverview;

  const isDayScale = range !== "24h";
  const p95Values = isDayScale ? health.p95.daily30 : health.p95.quarter;
  const p95Labels = isDayScale
    ? monitoringHealth.rangeLabels(p95Values.length)
    : health.p95.hourlyLabels;

  const failureValues = isDayScale
    ? health.failures.daily30
    : health.failures.hourly;
  const failureLabels = isDayScale
    ? monitoringHealth.rangeLabels(failureValues.length)
    : health.failures.hourlyLabels;

  const failureBars = failureValues.map((value, index) => ({
    label: failureLabels[index],
    value,
  }));

  const suggestion = openRec
    ? overview.suggestions.find((item) => item.id === openRec)
    : null;

  const uptime = health.uptime[range] ?? health.uptime["30d"];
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
              AIAE Monitoring · System health
            </p>

            <h1 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              {system.name}
            </h1>
            <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
              {overview.healthTitle} · {overview.healthBody}
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2 lg:flex">
            <Stat label="Health" value={overview.healthTitle} tone="approved" />
            <Stat label="Uptime" value={`${uptime}%`} />
            <Stat
              label="Incidents"
              value={overview.incidents}
              tone={overview.incidents ? true : false}
            />
          </dl>
        </header>

        <section className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-5 pt-6 pb-6 sm:px-8">
          <span className="min-w-0 text-[13px] leading-5 text-ink-2">
            <strong className="font-semibold text-ink">Version {viewing}</strong>{" "}
            · {system.name}
          </span>
          <div className="flex flex-wrap items-center gap-3">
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
            <button
              type="button"
              className="btn btn--sm btn--secondary"
              onClick={() => onRequestChanges?.()}
            >
              <SparklesIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Request change
            </button>
          </div>
        </section>
      </article>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <article className="card flex items-center gap-3 px-5 py-4">
          <span className="tag" data-tone="success">
            <CheckCircleIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
            Healthy
          </span>
          <span className="text-[13px] leading-5 text-ink-2">
            {monitoringHealth.pipeline.length} steps, none outside the limit.
          </span>
        </article>

        <article className="card flex items-center gap-3 px-5 py-4">
          <ProgressRing
            percent={uptime}
            size={56}
            thickness={5}
            tone="success"
            showValue
            label={`Uptime ${uptime}%`}
          />
          <div className="min-w-0">
            <p className="text-[15px] leading-6 font-semibold text-ink tabular-nums">
              {uptime}%
            </p>
            <p className="text-[12px] leading-4 text-ink-3">
              Uptime · {overview.ranges[range].label}
            </p>
          </div>
        </article>

        <article className="card flex items-center gap-3 px-5 py-4">
          <span className="text-[22px] leading-7 font-semibold text-ink tabular-nums">
            {overview.incidents}
          </span>
          <div className="min-w-0">
            <p className="text-[12px] leading-4 text-ink-3">Open incidents</p>
            <p className="mt-0.5 text-[12px] leading-4 text-ink-2">
              {overview.incidentLog[0]?.title ?? "No open incidents"}
            </p>
          </div>
        </article>
      </div>

      <article className="card px-5 py-4 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-[15px] leading-6 font-semibold text-ink">
            Lead flow, step by step
          </h2>
          <span className="text-[12px] leading-4 text-ink-3">
            Select a step for details
          </span>
        </div>
        <ol className="m-0 mt-4 flex list-none flex-wrap gap-2 p-0">
          {health.pipeline.map((item) => (
            <PipelineNode key={item.id} node={item} onOpen={setNode} />
          ))}
        </ol>
      </article>

      <article className="card px-5 py-4 sm:px-6">
        <LineChart
          title={`p95 send delay · ${isDayScale ? "daily" : "today (15-minute steps)"}`}
          labels={p95Labels}
          series={[{ label: "p95 send delay", values: p95Values }]}
          unit={health.p95.unit}
          threshold={health.p95.limit}
          window={{ from: health.p95.spikeAt - 2, to: health.p95.spikeAt, label: health.p95.windowLabel }}
          height={240}
          xEvery={isDayScale ? (range === "7d" ? 1 : 5) : 4}
        />
        {isDayScale && (
          <p className="mt-2 text-[11px] leading-4 text-ink-3">
            {health.p95.dailyNote}
          </p>
        )}
      </article>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <article className="card px-5 py-4 sm:px-6">
          <BarChart
            title={`Delivery failures per ${isDayScale ? "day" : "hour (IST)"}`}
            items={failureBars}
            orientation="vertical"
            unit={health.failures.unit}
            height={236}
            color="var(--primary)"
            labelEvery={isDayScale ? (range === "7d" ? 1 : 5) : 4}
            band={{
              from: health.failures.peakAt,
              to: health.failures.peakAt + 1,
            }}
          />
        </article>

        <article className="card px-5 py-4 sm:px-6">
          <h2 className="text-[15px] leading-6 font-semibold text-ink">
            Guardrails
          </h2>
          <ul className="m-0 mt-3 flex list-none flex-col gap-1 p-0">
            {overview.guardrailStats.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  onClick={() => setGuard(item)}
                  className="flex w-full items-start gap-3 rounded-ctl px-3 py-2.5 text-left transition-colors duration-150 hover:bg-n-25"
                >
                  <CheckCircleIcon className="mt-0.5 h-4 w-4 shrink-0 text-success-600" aria-hidden="true" {...ICON} />
                  <span className="min-w-0 flex-1">
                    <span className="block text-[13px] leading-5 font-semibold text-ink">
                      {item.label}
                    </span>
                    <span className="block text-[12px] leading-5 text-ink-2">
                      {fillScale(item.value, item.scale, range)}
                      {item.valueNote ? ` ${item.valueNote}` : ""}
                    </span>
                    <span className="mt-0.5 block text-[11px] leading-4 text-ink-3">
                      {fillScale(item.detail, item.scale, range)}
                    </span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </article>
      </div>

      <article className="card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-4 sm:px-6">
          <h2 className="text-[15px] leading-6 font-semibold text-ink">
            Suggestions to review
          </h2>
          <span className="text-[12px] leading-4 text-ink-3">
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

      {node && (
        <PipelineDrawer
          node={node}
          version={viewing}
          onClose={() => setNode(null)}
          onReviewRec={(id) => {
            setNode(null);
            setOpenRec(id);
          }}
        />
      )}

      {guard && (
        <GuardrailDrawer
          guard={guard}
          range={range}
          onClose={() => setGuard(null)}
        />
      )}

      {suggestion && (
        <SuggestionDrawer
          suggestion={suggestion}
          onClose={() => setOpenRec(null)}
        />
      )}
    </div>
  );
}
