import { ArrowRightIcon, ClipboardDocumentCheckIcon } from "@heroicons/react/24/outline";
import EmptyState from "../../../util/EmptyState";
import Drawer from "../../../util/Drawer";
import PreviewButton from "../../../util/PreviewButton";
import NumberedTable from "../../../util/NumberedTable";
import LifecycleActions from "../Lifecycle/LifecycleActions";
import BoundedTable from "../Lifecycle/BoundedTable";
import { useState } from "react";
import StatusIndicator from "../../../util/StatusIndicator";
import { LoaderStatus } from "../../../util/Loader";
import { BuildDiagnosisSummary, CheckLogOutput } from "./LiveBuildTasks";
import { useGetBuildTaskActivityQuery, useGetBuildTaskEvidenceQuery } from "../../../features/context/contextApi";
import useRunProgress from "../../../features/context/useRunProgress";
import Dropdown from "../../../util/Dropdown";
import { checkOutcome, latestBaseline, reviewForCheck } from "./buildPresentation";
import "./LiveBuildTasks.css";

function duration(milliseconds) {
  if (!Number.isFinite(milliseconds)) return "Not recorded";
  const seconds = Math.round(milliseconds / 1000);
  return seconds < 60 ? `${seconds}s` : `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
}

function TechnicalDetails({ check }) {
  const values = [
    ["Source SHA-256", check.project_sha256],
    ["Verification SHA-256", check.verification_sha256],
    ["Image", check.image_id],
    ["Runtime", check.runtime_id],
    ["Runtime SHA-256", check.runtime_sha256],
    ["Executor SHA-256", check.executor_sha256],
    ["Exit code", check.exit_code],
    ["Acceptance boundary", check.acceptance_boundary],
    ["Executed case IDs", check.executed_test_ids?.join(", ")],
    ["Failed test names", check.failed_test_names?.join(", ")],
    ["Report files", Object.keys(check.test_reports ?? {}).join(", ")],
  ].filter(([, value]) => value !== undefined && value !== null && value !== "");
  return <details className="build-checks__technical">
    <summary>Technical details</summary>
    <dl>{values.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
  </details>;
}

function CheckMetrics({ check }) {
  return <dl className="build-checks__metrics">
        <div><dt>Tests executed</dt><dd>{check.tests_run ?? "—"}</dd></div>
        <div><dt>Failures</dt><dd data-severity={check.failures > 0 ? "error" : undefined}>{check.failures ?? "—"}</dd></div>
        <div><dt>Errors</dt><dd data-severity={check.errors > 0 ? "error" : undefined}>{check.errors ?? "—"}</dd></div>
        <div><dt>Skipped</dt><dd data-severity={check.skipped > 0 ? "warning" : undefined}>{check.skipped ?? "—"}</dd></div>
        <div><dt>Duration</dt><dd>{duration(check.latency_ms)}</dd></div>
      </dl>;
}

function ReviewStatus({ review }) {
  return <StatusIndicator status={review.verdict === "ready" ? "ready" : "needs-attention"}
    label={review.verdict === "ready" ? "Ready" : "Needs attention"} />;
}

function CodeReviewSummary({ review, onView }) {
  const count = review.findings?.length ?? 0;
  return <section aria-label="Code review summary" className="border-b border-line px-5 py-5">
    <div className="flex items-start gap-3">
      <span className="grid size-9 shrink-0 place-items-center rounded-ctl bg-blue-25 text-primary-ink">
        <ClipboardDocumentCheckIcon className="size-5" strokeWidth={1.75} aria-hidden="true" />
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
          <h3 className="type-section-title">Code review</h3>
          <ReviewStatus review={review} />
        </div>
        <p className="type-caption mt-0.5">Latest assessment for this baseline</p>
        <p className="mt-3 line-clamp-2 max-w-[88ch] break-words text-[13px] leading-5 text-ink-2">
          {review.summary || "Open the review to see the recorded assessment."}
        </p>
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <p className="type-caption">{count ? `${count} ${count === 1 ? "finding" : "findings"} recorded` : "No findings recorded"}</p>
          <button type="button" className="btn btn--secondary btn--sm" aria-haspopup="dialog" onClick={onView}>
            View review <ArrowRightIcon className="size-4" aria-hidden="true" />
          </button>
        </div>
      </div>
    </div>
  </section>;
}

function CodeReviewDetails({ review, onClose }) {
  const findings = review.findings ?? [];
  return <Drawer title="Code review" description="Latest baseline assessment" width={560} onClose={onClose}
    footer={<button type="button" className="btn btn--secondary" onClick={onClose}>Close</button>}>
    <div className="space-y-6">
      <section aria-label="Review assessment">
        <ReviewStatus review={review} />
        <h3 className="type-section-title mt-4">Review summary</h3>
        <p className="mt-2 whitespace-pre-line break-words text-[13px] leading-6 text-ink-2">{review.summary || "No summary was recorded for this review."}</p>
      </section>
      <section aria-label="Review findings" className="border-t border-line pt-5">
        <h3 className="type-section-title">Findings <span className="font-normal text-ink-3">({findings.length})</span></h3>
        {!findings.length ? <p className="type-subtitle mt-2">No findings were recorded in this assessment.</p>
          : <ol className="mt-3 list-none space-y-4 p-0">{findings.map((finding, index) => <li key={index} className="rounded-ctl border border-line p-4">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <h4 className="text-[13px] font-semibold text-ink">Finding {index + 1}</h4>
              <span className="tag capitalize">{finding.severity}</span>
            </div>
            {finding.path && <p className="mt-2 break-all font-mono text-xs text-ink-3">{finding.path}</p>}
            <dl className="mt-3 space-y-3 text-[13px] leading-5">
              <div><dt className="font-medium text-ink">Evidence</dt><dd className="mt-1 whitespace-pre-line break-words text-ink-2">{finding.evidence}</dd></div>
              <div><dt className="font-medium text-ink">Recommendation</dt><dd className="mt-1 whitespace-pre-line break-words text-ink-2">{finding.recommendation}</dd></div>
            </dl>
          </li>)}</ol>}
      </section>
    </div>
  </Drawer>;
}

export function BuildValidationResults({ systemId, run, ...props }) {
  const running = ["queued", "running"].includes(run?.status);
  useRunProgress(systemId, running ? run.id : null);
  const activity = useGetBuildTaskActivityQuery(systemId, {
    skip: props.historical,
    pollingInterval: running ? 2500 : 0,
    skipPollingIfUnfocused: true,
    refetchOnFocus: true,
    refetchOnReconnect: true,
    refetchOnMountOrArgChange: true,
  });
  const [selection, setSelection] = useState(null);
  const tasks = (activity.currentData?.tasks ?? []).filter((task) => task.artifact_id);
  const blocked = tasks.findLast((task) => ["needs_attention", "awaiting_repair", "stopped"].includes(task.status));
  const selected = selection ?? blocked?.task_id ?? (props.value?.checks?.length ? "baseline" : tasks.at(-1)?.task_id);
  const task = tasks.find((item) => item.task_id === selected);
  const evidence = useGetBuildTaskEvidenceQuery({ systemId, artifactId: task?.artifact_id }, { skip: !task });
  if (props.historical) return <BuildChecksReview {...props} running={false} />;
  if (activity.isError && !activity.currentData) return <section className="card p-5" role="alert">
    <p className="text-sm">Could not load task validation results.</p>
    <button type="button" className="btn btn--secondary btn--sm mt-3" onClick={activity.refetch}>Retry</button>
  </section>;
  if (task && evidence.isError && !evidence.currentData) return <section className="card p-5" role="alert">
    <p className="text-sm">Could not load the saved checks for {task.task_id}.</p>
    <button type="button" className="btn btn--secondary btn--sm mt-3" onClick={evidence.refetch}>Retry</button>
  </section>;
  const options = [
    ...(props.value?.checks?.length ? [{ value: "baseline", label: "Overall build" }] : []),
    ...tasks.map((item) => ({ value: item.task_id, label: item.task_id, detail: item.title })),
  ];
  return <div className="space-y-4">
    {!!options.length && <div className="flex flex-wrap items-center justify-between gap-3">
      <div className="min-w-0"><h3 className="type-section-title">Validation results</h3>
        {task && <p className="type-subtitle mt-1">{task.title}</p>}</div>
      <Dropdown field ariaLabel="Validation scope" label={options.find((item) => item.value === selected)?.label ?? "Choose task"}
        selected={selected} items={options.map((item) => ({ id: item.value, label: item.label, detail: item.detail, onSelect: () => setSelection(item.value) }))} />
    </div>}
    <BuildChecksReview {...props} value={task ? evidence.currentData : props.value}
      loading={Boolean(activity.isLoading || (task ? evidence.isFetching && !evidence.currentData : props.loading))}
      error={task ? evidence.isError ? "Could not load the saved task checks. Switch tasks or reopen Validation results to try again." : null : props.error}
      running={running} />
  </div>;
}

export default function BuildChecksReview({ value, loading, error, historical = false, revision, running = false }) {
  const [selected, setSelected] = useState(null);
  const [reviewOpen, setReviewOpen] = useState(false);
  if (error) return <p className="card p-5 text-sm text-danger-700" role="alert">{error}</p>;
  if (loading) return <LoaderStatus title="Loading saved build checks…" />;
  const checks = value?.checks ?? [];
  const current = latestBaseline(checks);
  const outcome = current ? checkOutcome(current) : null;
  const latestReview = reviewForCheck(value?.reviews, current)?.assessment;
  if (!checks.length) return <section className="flex min-h-60 flex-1 items-center justify-center py-6" aria-label="Build checks">
    <EmptyState icon={ClipboardDocumentCheckIcon} size="sm" className="w-full max-w-xl"
      title="No validation results yet"
      description={running ? "Results will appear after the build saves its first check run." : "There are no recorded check results for this build version."} />
  </section>;
  return <section className="card build-checks-review shrink-0" aria-label="Build check results">
    <BuildDiagnosisSummary value={value} />
    <header className="build-checks__overview">
      <div className="build-checks__outcome">
        <h3 className="type-section-title">Latest baseline</h3>
        {historical && <p className="mt-1 text-ui text-ink-3">Version {revision}</p>}
        <div className="mt-2">{outcome ? <StatusIndicator {...outcome} /> : <StatusIndicator status="not-started" label="No baseline recorded" tone="neutral" />}</div>
      </div>
      {current && <CheckMetrics check={current} />}
    </header>
    {latestReview && <CodeReviewSummary review={latestReview} onView={() => setReviewOpen(true)} />}
    <div className="build-checks__history-heading"><div><h3>Check history</h3><p>{checks.length} recorded {checks.length === 1 ? "run" : "runs"} · Latest first{historical ? ` · Version ${revision}` : ""}</p></div><div className="flex min-w-0 flex-wrap items-center gap-2"><LifecycleActions /></div></div>
    <BoundedTable noun="runs" fitToViewport={false} resetKey={checks.map((check) => `${check.project_sha256}:${check.attempt}`).join("|")}><NumberedTable className="build-checks__table" aria-label="Saved check runs">
      <thead><tr><th scope="col">Run</th><th scope="col">Result</th><th scope="col">Tests</th><th scope="col">Findings</th><th scope="col">Duration</th><th scope="col">Actions</th></tr></thead>
      <tbody>{checks.map((check, index) => ({ check, index })).toReversed().map(({ check, index }) => {
        const owner = (value?.task_results ?? []).filter((task) => check.project_sha256 && task.source_sha256 === check.project_sha256).map((task) => task.task_id).join(", ");
        const result = checkOutcome(check);
        const key = `${index}:${check.project_sha256}:${check.attempt}`;
        return <CheckRun key={key} check={check} index={index} owner={owner} result={result} onView={() => setSelected({ check, index, owner })} />;
      })}</tbody>
    </NumberedTable></BoundedTable>
    {reviewOpen && latestReview && <CodeReviewDetails review={latestReview} onClose={() => setReviewOpen(false)} />}
    {selected && <Drawer title={`Validation run ${selected.index + 1}`}
      description={`Attempt ${Number.isInteger(selected.check.attempt) ? selected.check.attempt + 1 : "—"} · ${selected.check.purpose === "negative_control" ? "Negative control" : selected.check.purpose === "baseline" ? "Baseline" : "Purpose not recorded"}`}
      width={600} onClose={() => setSelected(null)}>
      <div className="build-checks-review space-y-5">
        <section className="card space-y-4 p-4" aria-label="Run summary">
          <StatusIndicator {...checkOutcome(selected.check)} />
          <CheckMetrics check={selected.check} />
          {selected.owner && <p className="text-ui text-ink-2"><span className="font-semibold text-ink">Related tasks: </span>{selected.owner}</p>}
        </section>
        <section aria-label="Original output">
          <h3 className="type-section-title">Original output</h3>
          <CheckLogOutput check={selected.check} />
        </section>
        <TechnicalDetails check={selected.check} />
      </div>
    </Drawer>}
  </section>;
}

function CheckRun({ check, index, owner, result, onView, rowNumber }) {
  return <tr className="build-checks__run">
      <td data-row-number>{rowNumber}</td>
      <td><strong>Run {index + 1}</strong><p className="build-checks__run-meta">Attempt {Number.isInteger(check.attempt) ? check.attempt + 1 : "—"} · {check.purpose === "negative_control" ? "Negative control" : check.purpose === "baseline" ? "Baseline" : "Purpose not recorded"}</p>{owner && <p className="build-checks__run-meta">{owner}</p>}</td>
      <td><span className="build-checks__mobile-label">Result</span><StatusIndicator {...result} /></td>
      <td><span className="build-checks__mobile-label">Tests</span><span>{check.tests_run ?? "—"} executed</span></td>
      <td><span className="build-checks__mobile-label">Findings</span><div className="build-checks__findings">
        <span data-severity={check.failures > 0 ? "error" : undefined}>{check.failures ?? "—"} {check.failures === 1 ? "failure" : "failures"}</span>
        <span data-severity={check.errors > 0 ? "error" : undefined}>{check.errors ?? "—"} {check.errors === 1 ? "error" : "errors"}</span>
        <span data-severity={check.skipped > 0 ? "warning" : undefined}>{check.skipped ?? "—"} skipped</span>
      </div></td>
      <td><span className="build-checks__mobile-label">Duration</span>{duration(check.latency_ms)}</td>
      <td><PreviewButton label="View details" name={`for run ${index + 1}`} aria-haspopup="dialog" onClick={onView} /></td>
    </tr>;
}
