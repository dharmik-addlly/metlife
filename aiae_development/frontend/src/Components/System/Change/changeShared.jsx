import { CheckCircleIcon, LockClosedIcon } from "@heroicons/react/24/outline";
import { progress } from "../../../util/changeKit";

const ICON = { strokeWidth: 1.75 };

/**
 * The seven-segment progress strip that heads every change view. Each segment
 * fills as its stage completes; the note repeats the promise that runs through
 * the whole flow — the running version is untouched until release.
 */
export function ProgressStrip({ system, change }) {
  const { pct } = progress(system, change);
  const scopeDone = change.gates?.scope?.status === "approved";
  const buildDone = Boolean(change.results);
  const codeDone = change.reviews?.code === "approved";
  const uatDone = ["ready", "released", "rolled-back"].includes(change.status);
  const released = change.status === "released";

  const segments = [
    { label: "Scope & requirements", pct: scopeDone ? 100 : 55 },
    { label: "Design & plan", pct: scopeDone ? 100 : 0 },
    { label: "Build & automated tests", pct: buildDone ? 100 : scopeDone ? 40 : 0 },
    { label: "PR & code review", pct: codeDone ? 100 : buildDone ? 10 : 0 },
    { label: "Technical UAT", pct: uatDone ? 100 : codeDone ? 25 : 0 },
    { label: "Business UAT", pct: uatDone ? 100 : codeDone ? 25 : 0 },
    { label: "Release approval", pct: released ? 100 : 0 },
  ];

  return (
    <section
      aria-label={`Change progress ${pct}%`}
      className="card px-4 py-3.5 sm:px-5"
    >
      <div className="flex flex-wrap items-end justify-between gap-2">
        <p className="eyebrow">Change {change.id} · Version {change.workingVersion}</p>
        <p className="text-[13px] leading-5 font-semibold text-ink">{pct}%</p>
      </div>
      <div className="mt-3 flex flex-wrap gap-1.5">
        {segments.map((segment) => (
          <div
            key={segment.label}
            className="min-w-[120px] flex-1"
            title={segment.label}
          >
            <div className="h-1.5 overflow-hidden rounded-full bg-n-100">
              <div
                className="h-full rounded-full bg-[var(--blue-600)] transition-[width] duration-300"
                style={{ width: `${segment.pct}%` }}
              />
            </div>
            <span className="mt-1 block truncate text-[10px] leading-4 text-ink-3">
              {segment.label}
            </span>
          </div>
        ))}
      </div>
      <p className="mt-2 text-[12px] leading-4 text-ink-3">
        Only affected reviews repeat. Unchanged evidence stays linked to Version{" "}
        {change.baseVersion}.
      </p>
    </section>
  );
}

const STATUS_TONE = {
  approved: "success",
  ready: "info",
  awaiting: "warning",
};

function toneFor(status) {
  return STATUS_TONE[status] ?? "info";
}

/**
 * A decision bar pinned under the stage content. It carries the one action that
 * moves the change on, or says who we are waiting for.
 */
export function DecisionBar({
  icon: Icon = CheckCircleIcon,
  status = "ready",
  title,
  sub,
  actions,
}) {
  const tone = toneFor(status);
  const bannerTone =
    tone === "success" ? "success" : tone === "warning" ? "warning" : "ai";

  return (
    <section
      role="region"
      aria-label="Decision"
      className="card flex flex-wrap items-center justify-between gap-3 px-4 py-3.5 sm:px-5"
      data-tone={tone}
    >
      <div className="flex min-w-0 items-center gap-3">
        <span
          className={`grid h-9 w-9 shrink-0 place-items-center rounded-ctl ${
            bannerTone === "success"
              ? "bg-success-50 text-success-600"
              : bannerTone === "warning"
                ? "bg-warning-50 text-warning-600"
                : "bg-blue-50 text-blue-700"
          }`}
        >
          <Icon className="h-5 w-5" aria-hidden="true" {...ICON} />
        </span>
        <div className="min-w-0">
          <strong className="block text-[13px] leading-5 font-semibold text-ink">
            {title}
          </strong>
          <span className="block text-[12px] leading-4 text-ink-3">{sub}</span>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2">{actions}</div>
    </section>
  );
}

/** Says why a stage is not open yet, with a link back to the stage that is. */
export function LockedState({ reason, onGo, goLabel }) {
  return (
    <div className="card flex max-w-[560px] flex-col items-start gap-3 px-5 py-6">
      <span className="grid h-9 w-9 place-items-center rounded-ctl bg-n-100 text-ink-3">
        <LockClosedIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
      </span>
      <p className="text-[14px] leading-6 text-ink-2">{reason}</p>
      {onGo && (
        <button type="button" className="btn btn--secondary" onClick={onGo}>
          {goLabel}
        </button>
      )}
    </div>
  );
}
