import { Link } from "react-router-dom";
import {
  ArrowRightIcon,
  CheckCircleIcon,
  DocumentTextIcon,
} from "@heroicons/react/24/outline";
import { Spinner } from "../../util/Loader";
import { lifecycleModules } from "../../util/Common";
import {
  describeRun,
  isActiveRun,
  isApproved,
  lifecycleViews,
  nextConversationStep,
} from "./Lifecycle/stages";

const artifactEntries = Object.entries(lifecycleViews).filter(
  ([path]) => !["test/evidence", "test/handover"].includes(path),
);

function DeliveryStatus({ artifact, view }) {
  const approvals = artifact.approvals;
  if (isApproved(artifact)) return <span className="tag" data-tone="success">Approved</span>;
  if (approvals.some((item) => item.status === "changes_requested")) {
    return <span className="tag" data-tone="warning">Changes requested</span>;
  }
  if (approvals.length) {
    const accepted = approvals.filter((item) => item.status === "approved").length;
    return <span className="tag" data-tone="info">{accepted} of {approvals.length} approvals</span>;
  }
  if (["build_candidate", "final_test_report"].includes(view.kind)) {
    return <span className="tag" data-tone="danger">Checks need attention</span>;
  }
  return <span className="tag">Saved</span>;
}

export default function SystemOverview({
  system,
  state,
  currentModule,
  overallPercent,
  completedStages,
  onRetry,
  error,
}) {
  const base = `/systems/${system.id}`;
  if (error || !state) {
    return (
      <section className="card mx-auto max-w-[1500px] p-6">
        <h2 className="text-xl font-semibold">Progress so far</h2>
        {error
          ? <p role="alert" className="mt-3 text-sm">Could not load your project progress. <button type="button" className="link" onClick={onRetry}>Retry</button></p>
          : <p role="status" className="mt-3 text-sm text-ink-2">Loading project progress…</p>}
      </section>
    );
  }
  const next = nextConversationStep(state, currentModule.id);
  const currentRun = state.runs.find(isActiveRun);
  const failed = !currentRun && state.runs[0]?.status === "failed";
  const stageTotal = lifecycleModules.length;
  const currentIndex = lifecycleModules.findIndex(({ id }) => id === currentModule.id) + 1;
  const artifacts = artifactEntries.filter(([, view]) => state.artifacts[view.kind]);
  const clarificationsSaved = Boolean(state.artifacts.context_package || state.artifacts.understanding);

  const progress = Math.max(0, Math.min(100, Math.round(overallPercent || 0)));
  const itemCount = artifacts.length + Number(clarificationsSaved);

  return (
    <div className="@container/overview mx-auto flex min-h-0 w-full max-w-[1500px] flex-1 flex-col overflow-y-auto bg-surface">
      <section aria-label="Project progress" className="shrink-0 border-b border-line">
        <div className="flex flex-wrap items-center gap-x-6 gap-y-4 px-4 py-4">
          <div className="min-w-0 flex-1 basis-[220px]">
            <h2 className="text-[22px] font-semibold leading-7 tracking-tight text-ink">Progress so far</h2>
            {system.description && <p className="mt-1 max-w-[75ch] text-[13px] leading-5 text-ink-2">{system.description}</p>}
          </div>
          <div className="min-w-0 flex-1 basis-[260px] @min-[640px]/overview:max-w-[360px]">
            <div className="flex items-baseline justify-between gap-3 text-[13px]">
              <p className="font-semibold text-ink">{currentModule.label}</p>
              <span className="shrink-0 font-semibold tabular-nums text-primary-ink">{progress}%</span>
            </div>
            <div role="progressbar" aria-label="Overall project progress" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100}
              className="mt-2 h-1.5 overflow-hidden rounded-full bg-n-100">
              <div className="h-full rounded-full bg-primary" style={{ width: `${progress}%` }} />
            </div>
            <p className="mt-1.5 text-[12px] leading-4 text-ink-3">Stage {currentIndex} of {stageTotal} · {completedStages} complete</p>
          </div>
          {next && <Link className="btn btn--primary w-full @min-[640px]/overview:w-auto" to={`${base}/${next.path}`}>
            {next.label}<ArrowRightIcon className="h-4 w-4" aria-hidden="true" />
          </Link>}
        </div>
        {currentRun && <p role="status" className="flex items-center gap-2 border-t border-line bg-ai-25 px-4 py-3 text-[13px] leading-5 text-ink-2">
          <Spinner size={14} />{describeRun(currentRun)}
        </p>}
        {failed && <p role="alert" className="border-t border-line bg-danger-50 px-4 py-3 text-[13px] leading-5 text-danger-700">
          {state.runs[0].message || "The last action needs attention. Open the current stage for details."}
        </p>}
      </section>

      <section aria-labelledby="saved-work-title">
        <header className="flex items-center justify-between gap-3 border-b border-line bg-n-25 px-4 py-3">
          <h3 id="saved-work-title" className="text-[14px] font-semibold text-ink">Saved work</h3>
          <p className="text-[12px] tabular-nums text-ink-3">{itemCount} {itemCount === 1 ? "item" : "items"}</p>
        </header>
        {itemCount > 0 ? <ul className="divide-y divide-line border-b border-line">
          {clarificationsSaved && <SavedWorkRow title="Clarification answers" version="Saved answers" href={`${base}/context/clarification`}
            icon={CheckCircleIcon} status={<span className="tag" data-tone="success">Recorded</span>} />}
          {artifacts.map(([path, view]) => {
            const artifact = state.artifacts[view.kind];
            return <SavedWorkRow key={path} title={view.title} version={`Version ${artifact.revision}`}
              href={`${base}/${path}`} icon={DocumentTextIcon} status={<DeliveryStatus artifact={artifact} view={view} />} />;
          })}
        </ul> : <p className="px-4 py-5 text-[13px] leading-5 text-ink-2">Completed reviews and generated deliverables will appear here.</p>}
      </section>
    </div>
  );
}

function SavedWorkRow({ title, version, status, href, icon: Icon }) {
  return <li>
    <Link to={href} className="group grid grid-cols-[32px_minmax(0,1fr)_16px] items-center gap-3 px-4 py-3 transition-colors hover:bg-blue-25 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary">
      <span className="grid h-8 w-8 place-items-center rounded-ctl bg-blue-50 text-primary-ink"><Icon className="h-4 w-4" aria-hidden="true" /></span>
      <span className="grid min-w-0 grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 @min-[640px]/overview:grid-cols-[minmax(0,1fr)_100px_180px]">
        <span className="min-w-0 text-[14px] font-semibold leading-5 text-ink [overflow-wrap:anywhere]"><span className="sr-only">Open </span>{title}</span>
        <span className="col-start-1 row-start-2 text-[12px] leading-4 text-ink-3 @min-[640px]/overview:col-start-2 @min-[640px]/overview:row-start-1">{version}</span>
        <span className="col-start-2 row-span-2 row-start-1 justify-self-end text-right @min-[640px]/overview:col-start-3 @min-[640px]/overview:row-span-1 @min-[640px]/overview:justify-self-start">{status}</span>
      </span>
      <ArrowRightIcon className="h-4 w-4 text-ink-3 transition-colors group-hover:text-primary-ink" aria-hidden="true" />
    </Link>
  </li>;
}
