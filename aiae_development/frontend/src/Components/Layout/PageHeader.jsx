import { useContext } from "react";
import { createPortal } from "react-dom";
import { TabHeaderContext } from "./TabHeaderContext";
import StatusIndicator from "../../util/StatusIndicator";
import InfoButton from "../../util/InfoButton";

const STATUS_TONES = {
  approved: { label: "Approved" },
  "in-review": { label: "In review" },
  draft: { label: "Draft" },
  locked: { label: "Locked" },
};

function approvalTime(value, system) {
  if (!value) return "";
  try {
    return new Intl.DateTimeFormat("en-GB", {
      timeZone: system?.marketCode === "JP" ? "Asia/Tokyo" : "Asia/Kolkata",
      dateStyle: "medium",
      timeStyle: "short",
    }).format(new Date(value));
  } catch {
    return "";
  }
}

function StatItem({ label, value, tone = false }) {
  return (
    <div className="flex min-w-0 grow basis-[var(--stat-basis)] flex-col justify-between rounded-ctl border border-line bg-n-25 px-1 py-2.5 text-center @min-[440px]/page-header:px-3">
      <dt className="eyebrow text-[10px] tracking-[0.02em] @min-[440px]/page-header:text-[11px] @min-[440px]/page-header:tracking-[0.08em]">{label}</dt>
      <dd className={`mt-1 flex items-center justify-center gap-1.5 text-[15px] leading-5 font-semibold tabular-nums [overflow-wrap:anywhere] ${tone ? tone === "approved" ? "text-success-700" : "text-warning-700" : "text-ink"}`}>
        {tone && <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${tone === "approved" ? "bg-success-600" : "bg-warning-500"}`} aria-hidden="true" />}
        <span className="min-w-0">{value}</span>
      </dd>
    </div>
  );
}

export default function PageHeader({
  eyebrow,
  title,
  subtitle,
  stats = [],
  approvalStatus,
  approvalLabel,
  approvalVersion,
  approvalBy,
  approvalAt,
  system,
  actions,
  extraActions,
  children,
  className = "",
  localControls = false,
  compact = false,
}) {
  const tabHeaderTargets = useContext(TabHeaderContext);
  const tabHeaderTarget = tabHeaderTargets?.helper;
  const visibleStats = approvalStatus ? stats.filter((stat) => stat.label !== "Status") : stats;
  const status = STATUS_TONES[approvalStatus] ?? STATUS_TONES.draft;
  const time = approvalTime(approvalAt, system);
  const metadata = [approvalVersion && `Version ${approvalVersion}`, approvalBy, time].filter(Boolean);
  const showEyebrow = eyebrow && eyebrow.trim().toLowerCase() !== title.trim().toLowerCase();

  if (compact && tabHeaderTargets?.controls) return <>
    <h2 className="sr-only">{title}</h2>
    {createPortal(<div className="flex min-w-0 flex-wrap items-center gap-2">
      {actions}
      {visibleStats.length > 0 && <dl className="flex flex-wrap gap-3 text-[12px] text-ink-2">
        {visibleStats.map((stat, index) => <div key={stat.label ?? index} className="flex gap-1.5"><dt>{stat.label}</dt><dd className="font-medium tabular-nums text-ink">{stat.value}</dd></div>)}
      </dl>}
      {approvalStatus && <StatusIndicator status={approvalStatus} label={approvalLabel ?? status.label} />}
      {metadata.length > 0 && <span className="text-[12px] leading-5 text-ink-3">{metadata.join(" · ")}</span>}
      {extraActions}
      {subtitle && <InfoButton title={title} what={subtitle} />}
    </div>, tabHeaderTargets.controls)}
    {children && <div className="shrink-0 border-b border-line px-5 py-3 sm:px-8">{children}</div>}
  </>;

  if (tabHeaderTarget && localControls) return <>
    <h2 className="sr-only">{title}</h2>
    {(subtitle || actions) && createPortal(
      <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-6 gap-y-3">
        {subtitle && <p className="min-w-0 flex-1 basis-[300px] text-[13px] leading-5 text-ink-2 [overflow-wrap:anywhere]">{subtitle}</p>}
        {actions && <div className="flex min-w-0 max-w-full flex-wrap items-center gap-3">{actions}</div>}
      </div>, tabHeaderTarget,
    )}
    {children && <div className="shrink-0 border-b border-line px-5 py-3 sm:px-8">{children}</div>}
  </>;

  if (tabHeaderTarget) {
    const hasControls = actions || approvalStatus || extraActions || visibleStats.length > 0;
    return <>
      <h2 className="sr-only">{title}</h2>
      {(subtitle || hasControls) && createPortal(
        <div className="flex min-w-0 flex-wrap items-center justify-end gap-x-6 gap-y-3">
          {subtitle && <p className="mr-auto min-w-0 max-w-[680px] flex-1 basis-[300px] text-[13px] leading-5 text-ink-2 [overflow-wrap:anywhere]">{subtitle}</p>}
          {hasControls && <div className="flex min-w-0 max-w-full flex-wrap items-center gap-3">
            {actions}
            {visibleStats.length > 0 && <dl className="flex flex-wrap gap-3 text-[13px] text-ink-2">
              {visibleStats.map((stat, index) => <div key={stat.label ?? index} className="flex gap-1.5"><dt>{stat.label}</dt><dd className="font-medium text-ink">{stat.value}</dd></div>)}
            </dl>}
            {approvalStatus && <StatusIndicator status={approvalStatus} label={approvalLabel ?? status.label} />}
            {metadata.length > 0 && <span className="text-[12px] leading-5 text-ink-3">{metadata.join(" · ")}</span>}
            {extraActions}
          </div>}
        </div>, tabHeaderTarget,
      )}
      {children && <div className="border-b border-line px-5 py-4 sm:px-6">{children}</div>}
    </>;
  }

  return (
    <header className={`@container/page-header border-b border-line ${className}`}>
      <div className="px-5 py-5 @min-[600px]/page-header:px-6">
        <div className="grid min-w-0 gap-4 @min-[700px]/page-header:grid-cols-[minmax(0,1fr)_auto] @min-[700px]/page-header:items-start @min-[700px]/page-header:gap-6">
          <div className="min-w-0">
            {showEyebrow && (
              <p className="flex items-center gap-1.5 text-[11px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
                <span aria-hidden="true" className="h-1.5 w-1.5 shrink-0 rounded-full bg-ai-500" />
                <span className="min-w-0 [overflow-wrap:anywhere]">{eyebrow}</span>
              </p>
            )}
            <h2 className={`${showEyebrow ? "mt-1.5 " : ""}text-[22px] leading-7 font-semibold tracking-[-0.02em] text-ink [overflow-wrap:anywhere] @min-[600px]/page-header:text-[24px] @min-[600px]/page-header:leading-8`}>
              {title}
            </h2>
            {subtitle && <p className="mt-1.5 max-w-[680px] text-[13px] leading-5 text-ink-2 [overflow-wrap:anywhere]">{subtitle}</p>}
          </div>

          {actions && <div className="flex min-w-0 max-w-full flex-wrap items-center gap-2">{actions}</div>}

          {visibleStats.length > 0 && (
            <dl
              className="flex w-full max-w-full flex-wrap gap-2 @min-[440px]/page-header:grid @min-[440px]/page-header:w-[var(--stat-width)] @min-[440px]/page-header:grid-cols-[repeat(var(--stat-count),minmax(0,1fr))]"
              style={{ "--stat-count": visibleStats.length, "--stat-width": `${visibleStats.length * 136 - 8}px`, "--stat-basis": visibleStats.length > 3 ? "calc((100% - 8px) / 2)" : "96px" }}
            >
              {visibleStats.map((stat, index) => <StatItem key={stat.label ?? index} {...stat} />)}
            </dl>
          )}
        </div>

        {children && <div className="mt-4 border-t border-line pt-3">{children}</div>}

        {(approvalStatus || extraActions) && (
          <div className="mt-4 flex min-w-0 flex-wrap items-center justify-between gap-x-4 gap-y-3 border-t border-line pt-3">
            {approvalStatus && (
              <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-2 text-[12px] leading-5 text-ink-3 [overflow-wrap:anywhere]">
                <StatusIndicator status={approvalStatus} label={approvalLabel ?? status.label} />
                {metadata.length > 0 && <span className="min-w-0">{metadata.join(" · ")}</span>}
              </div>
            )}
            {extraActions && <div className="flex max-w-full flex-wrap items-center gap-2 [&>.btn]:min-h-10 [&>.btn]:whitespace-normal">{extraActions}</div>}
          </div>
        )}
      </div>
    </header>
  );
}
