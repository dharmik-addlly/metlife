import { isTechnicalBuildPause } from "./Build/buildPresentation";
import { useSelector } from "react-redux";
import { selectAuthUser } from "../../features/auth/authSlice";
import { canEditSection } from "../../features/context/reviewAuthority";
import { guidanceViews, isSectionComplete } from "./Lifecycle/lifecycleGuidance";
import { Link } from "react-router-dom";
import {
  ArrowRightIcon,
  CheckCircleIcon,
  DocumentTextIcon,
  ExclamationCircleIcon,
} from "@heroicons/react/24/outline";
import { Spinner } from "../../util/Loader";
import EmptyState from "../../util/EmptyState";
import PreviewButton from "../../util/PreviewButton";
import NumberedTable from "../../util/NumberedTable";
import BoundedTable from "./Lifecycle/BoundedTable";
import { lifecycleSections, sectionForModule } from "../../util/Common";
import {
  describeRun,
  isActiveRun,
  isApproved,
  lifecycleViews,
  nextConversationStep,
} from "./Lifecycle/stages";

const artifactEntries = Object.entries(lifecycleViews).filter(
  ([, view]) => !view.handover,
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
    return <span className="tag" data-tone={view.kind === "build_candidate" ? "neutral" : "danger"}>{view.kind === "build_candidate" ? "No approval recorded" : "Checks need attention"}</span>;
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
  const user = useSelector(selectAuthUser);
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
  const nextView = guidanceViews[next?.path];
  const nextDone = nextView && isSectionComplete(state, nextView);
  const mayContinue = nextView && (nextDone || canEditSection(system, user, nextView.kind));
  const currentRun = state.runs.find(isActiveRun);
  const failed = !currentRun && state.runs[0]?.status === "failed";
  const technicalPause = failed && isTechnicalBuildPause(state.runs[0]);
  const section = sectionForModule(currentModule.id);
  const currentIndex = lifecycleSections.indexOf(section) + 1;
  const artifacts = artifactEntries.filter(([, view]) => state.artifacts[view.kind]);
  const clarificationsSaved = Boolean(state.artifacts.context_package || state.artifacts.understanding);

  const progress = Math.max(0, Math.min(100, Math.round(overallPercent || 0)));
  const itemCount = artifacts.length + Number(clarificationsSaved);

  return (
    <div className="@container/overview mx-auto flex min-h-0 w-full max-w-[1500px] flex-1 flex-col overflow-hidden bg-[var(--bg-review-canvas)]">
      <section aria-label="Project progress" className="shrink-0 border-b border-line bg-panel">
        <div className={`grid items-center gap-4 px-5 py-4 sm:px-8 ${currentRun || failed
          ? "@min-[960px]/overview:grid-cols-[280px_minmax(0,1fr)_auto]"
          : "@min-[640px]/overview:grid-cols-[minmax(0,1fr)_auto]"}`}>
          <div className="min-w-0">
            <div className="flex max-w-[280px] items-baseline justify-between gap-4">
              <h2 className="type-section-title">Progress so far</h2>
              <span className="text-ui font-semibold tabular-nums text-primary-ink">{progress}%</span>
            </div>
            <div role="progressbar" aria-label="Project progress" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100}
              className="mt-2 h-1.5 max-w-[280px] overflow-hidden rounded-full bg-n-100">
              <div className="h-full rounded-full bg-primary" style={{ width: `${progress}%` }} />
            </div>
            <p className="type-caption mt-2"><span className="font-medium text-ink-2">{section?.label ?? currentModule.label}</span> · Stage {currentIndex} of {lifecycleSections.length} · {completedStages} complete</p>
            {system.description && <p className="type-caption mt-1 max-w-prose">{system.description}</p>}
          </div>
          {currentRun && <div role="status" className="flex min-w-0 items-start gap-2 border-t border-line pt-3 @min-[960px]/overview:border-t-0 @min-[960px]/overview:border-l @min-[960px]/overview:pt-0 @min-[960px]/overview:pl-5">
            <span className="mt-0.5 shrink-0"><Spinner size={14} /></span>
            <p className="text-ui text-ink-2 [overflow-wrap:anywhere]">{describeRun(currentRun)}</p>
          </div>}
          {failed && <div role={technicalPause ? "status" : "alert"} className="flex min-w-0 items-start gap-2 border-t border-line pt-3 @min-[960px]/overview:border-t-0 @min-[960px]/overview:border-l @min-[960px]/overview:pt-0 @min-[960px]/overview:pl-5">
            <ExclamationCircleIcon className={`mt-0.5 h-4 w-4 shrink-0 ${technicalPause ? "text-ink-3" : "text-danger-700"}`} aria-hidden="true" strokeWidth={1.75} />
            <div className="min-w-0">
              <p className="text-ui font-semibold text-ink">{technicalPause ? "Build paused" : "Last action needs attention"}</p>
              <p className="text-ui mt-1 text-ink-2 [overflow-wrap:anywhere]">{technicalPause ? "Build is paused for technical review." : state.runs[0].message || "Open the current stage for details."}</p>
            </div>
          </div>}
          {next && mayContinue && <Link className="btn btn--primary justify-self-start @min-[960px]/overview:justify-self-end" to={`${base}/${next.path}`}>
            {nextDone ? `View ${nextView.title}` : next.label}<ArrowRightIcon className="h-4 w-4" aria-hidden="true" />
          </Link>}
        </div>
      </section>

      <div data-lifecycle-scroll className="min-h-0 flex-1 overflow-y-auto px-5 py-5 sm:px-8">
      <section aria-labelledby="saved-work-title" className={`card overflow-hidden ${itemCount === 0 ? "flex h-full min-h-0 flex-col" : ""}`}>
        <header className="shrink-0 border-b border-line px-4 py-3 sm:px-5">
          <h3 id="saved-work-title" className="type-section-title">Saved work</h3>
        </header>
        {itemCount > 0 ? <BoundedTable noun="items" fillViewport>
          <NumberedTable aria-label="Saved project work" className="w-full min-w-[600px] border-collapse text-left text-ui">
            <thead><tr className="border-b border-line bg-n-25">
              <th scope="col" className="eyebrow px-4 py-3">Deliverable</th>
              <th scope="col" className="eyebrow w-32 px-4 py-3">Version</th>
              <th scope="col" className="eyebrow w-48 px-4 py-3">Status</th>
              <th scope="col" className="eyebrow w-24 px-4 py-3 text-right">Actions</th>
            </tr></thead>
            <tbody>
              {clarificationsSaved && <SavedWorkRow key="clarifications" title="Clarification answers" version="Saved answers" href={`${base}/context/clarification`}
                icon={CheckCircleIcon} status={<span className="tag" data-tone="success">Recorded</span>} />}
              {artifacts.map(([path, view]) => {
                const artifact = state.artifacts[view.kind];
                return <SavedWorkRow key={path} title={view.title} version={`Version ${artifact.revision}`}
                  href={`${base}/${path}`} icon={DocumentTextIcon} status={<DeliveryStatus artifact={artifact} view={view} />} />;
              })}
            </tbody>
          </NumberedTable>
        </BoundedTable> : <div className="flex min-h-0 flex-1 items-center justify-center px-5 py-6">
          <EmptyState icon={DocumentTextIcon} tone="primary" size="sm" className="w-full max-w-xl"
            title="No saved work yet"
            description="Completed reviews and generated deliverables will appear here." />
        </div>}
      </section>
      </div>
    </div>
  );
}

function SavedWorkRow({ title, version, status, href, icon: Icon, rowNumber }) {
  return <tr className="border-b border-line last:border-b-0 hover:bg-blue-25">
    <td className="w-14 whitespace-nowrap px-4 py-3 text-[12px] text-ink-3 tabular-nums">{rowNumber}</td>
    <td className="px-4 py-3">
      <Link to={href} className="flex items-center gap-3 font-semibold text-ink hover:text-primary-ink">
        <span className="grid h-8 w-8 shrink-0 place-items-center rounded-ctl border border-line bg-surface text-primary-ink">
          <Icon className="h-4 w-4" aria-hidden="true" strokeWidth={1.75} />
        </span>
        <span className="text-[14px] leading-5 [overflow-wrap:anywhere]">{title}</span>
      </Link>
    </td>
    <td className="px-4 py-3 text-ink-2">{version}</td>
    <td className="px-4 py-3">{status}</td>
    <td className="px-4 py-3 text-right"><PreviewButton to={href} label="View" name={title} /></td>
  </tr>;
}
