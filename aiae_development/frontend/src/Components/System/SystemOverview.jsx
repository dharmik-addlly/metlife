import { Link } from "react-router-dom";
import {
  ArrowRightIcon,
  CheckCircleIcon,
  DocumentTextIcon,
} from "@heroicons/react/24/outline";
import ProgressRing from "../../util/ProgressRing";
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
  filesCount,
  onViewFiles,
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

  return (
    <div className="mx-auto max-w-[1500px] space-y-5">
      <section className="card px-5 py-5 sm:px-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-[25px] font-semibold tracking-tight text-ink">Progress so far</h2>
            {system.description && <p className="mt-2 max-w-[75ch] text-sm leading-6 text-ink-2">{system.description}</p>}
          </div>
          <button type="button" className="btn btn--secondary" onClick={onViewFiles}>
            <DocumentTextIcon className="h-4 w-4" aria-hidden="true" /> View files
            <span className="tag">{filesCount}</span>
          </button>
        </div>
        <div className="mt-5 flex flex-wrap items-center justify-between gap-4 border-t border-line pt-5">
          <div className="flex items-center gap-3.5">
            <div className="relative grid shrink-0 place-items-center">
              <ProgressRing size={56} thickness={4} percent={overallPercent}
                label={`${overallPercent}% overall progress`} />
              <span className="absolute text-sm font-semibold tabular-nums" aria-hidden="true">{overallPercent}%</span>
            </div>
            <div>
              <p className="font-semibold text-ink">{currentModule.label}</p>
              <p className="mt-0.5 text-[13px] text-ink-2">
                Stage {currentIndex} of {stageTotal} · {completedStages} complete
              </p>
            </div>
          </div>
          {next && <Link className="btn btn--primary" to={`${base}/${next.path}`}>
            {next.label}<ArrowRightIcon className="h-4 w-4" aria-hidden="true" />
          </Link>}
        </div>
        {currentRun && <p role="status" className="mt-4 rounded-ctl bg-ai-25 px-4 py-2.5 text-sm text-ink-2">
          <span className="mr-2 inline-block h-2 w-2 animate-pulse rounded-full bg-ai-600" aria-hidden="true" />
          {describeRun(currentRun)}
        </p>}
        {failed && <p role="alert" className="mt-4 rounded-ctl bg-danger-50 px-4 py-2.5 text-sm text-danger-700">
          {state.runs[0].message || "The last action needs attention. Open the current stage for details."}
        </p>}
      </section>

      <section className="card" aria-labelledby="saved-work-title">
        <header className="border-b border-line px-5 py-4 sm:px-6">
          <h3 id="saved-work-title" className="text-[16px] font-semibold text-ink">Saved work</h3>
        </header>
        {artifacts.length || clarificationsSaved ? (
          <ul className="divide-y divide-line">
            {clarificationsSaved && (
              <li className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 sm:px-6">
                <span className="inline-flex items-center gap-2 text-sm font-semibold">
                  <CheckCircleIcon className="h-4 w-4 text-success-600" aria-hidden="true" /> Clarification answers
                </span>
                <Link className="btn btn--secondary btn--sm" to={`${base}/context/clarification`}>View answers</Link>
              </li>
            )}
            {artifacts.map(([path, view]) => {
              const artifact = state.artifacts[view.kind];
              return (
                <li key={path} className="flex flex-wrap items-center gap-3 px-5 py-3 sm:px-6">
                  <div className="mr-auto min-w-0">
                    <p className="text-sm font-semibold text-ink">{view.title}</p>
                    <p className="mt-0.5 text-[12px] text-ink-3">Version {artifact.revision}</p>
                  </div>
                  <DeliveryStatus artifact={artifact} view={view} />
                  <Link className="btn btn--secondary btn--sm" to={`${base}/${path}`}>
                    Open<span className="sr-only"> {view.title}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        ) : (
          <p className="px-5 py-4 text-sm text-ink-2 sm:px-6">Completed reviews and generated deliverables will appear here.</p>
        )}
      </section>
    </div>
  );
}
