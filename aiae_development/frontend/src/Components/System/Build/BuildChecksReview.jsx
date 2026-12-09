import NumberedTable from "../../../util/NumberedTable";
import LifecycleActions from "../Lifecycle/LifecycleActions";
import BoundedTable from "../Lifecycle/BoundedTable";
import { useState } from "react";
import StatusIndicator from "../../../util/StatusIndicator";
import { LoaderStatus } from "../../../util/Loader";
import { CheckLogOutput } from "./LiveBuildTasks";
import { checkOutcome, latestBaseline } from "./buildPresentation";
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

export default function BuildChecksReview({ value, loading, error, historical = false, revision, running = false }) {
  const [expanded, setExpanded] = useState(null);
  if (error) return <p className="card p-5 text-sm text-danger-700" role="alert">{error}</p>;
  if (loading) return <LoaderStatus title="Loading saved build checks…" />;
  const checks = value?.checks ?? [];
  const current = latestBaseline(checks);
  const outcome = current ? checkOutcome(current) : null;
  const latestReview = (value?.reviews ?? []).findLast((review) => review.project_sha256 === current?.project_sha256)?.assessment;
  if (!checks.length) return <section className="build-checks__empty" aria-label="Build checks">
    <div className="flex min-w-0 flex-wrap items-center justify-between gap-3"><h3>No saved checks yet</h3><LifecycleActions /></div>
    <p>{running ? "Results will appear after the build saves its first check run." : "There are no recorded check results for this build version."}</p>
  </section>;
  return <section className="build-checks-review" aria-label="Build check results">
    <header className="build-checks__overview">
      <div className="build-checks__outcome">
        <p className="build-workspace__eyebrow">{historical ? `Version ${revision} · Latest saved baseline` : "Latest baseline"}</p>
        <div className="mt-2">{outcome ? <StatusIndicator {...outcome} /> : <StatusIndicator status="not-started" label="No baseline recorded" tone="neutral" />}</div>
      </div>
      {current && <dl className="build-checks__metrics">
        <div><dt>Tests executed</dt><dd>{current.tests_run ?? "—"}</dd></div>
        <div><dt>Failures</dt><dd data-severity={current.failures > 0 ? "error" : undefined}>{current.failures ?? "—"}</dd></div>
        <div><dt>Errors</dt><dd data-severity={current.errors > 0 ? "error" : undefined}>{current.errors ?? "—"}</dd></div>
        <div><dt>Skipped</dt><dd data-severity={current.skipped > 0 ? "warning" : undefined}>{current.skipped ?? "—"}</dd></div>
        <div><dt>Duration</dt><dd>{duration(current.latency_ms)}</dd></div>
      </dl>}
    </header>
    {latestReview && <details className="border-t border-line px-4 py-3">
      <summary className="w-fit cursor-pointer text-sm font-semibold">Code review · {latestReview.verdict === "ready" ? "Ready" : "Needs attention"}</summary>
      <p className="mt-2 break-words text-sm text-ink-2">{latestReview.summary}</p>
      {latestReview.findings?.length > 0 && <ul className="mt-2 divide-y divide-line">
        {latestReview.findings.map((finding, index) => <li key={index} className="space-y-1 py-2 text-sm">
          <p className="break-all font-medium text-ink">{finding.path} <span className="text-ink-3">· {finding.severity}</span></p>
          <p className="break-words text-ink-2">{finding.evidence}</p>
          <p className="break-words text-ink-2">{finding.recommendation}</p>
        </li>)}
      </ul>}
    </details>}
    <div className="build-checks__history-heading"><div><h3>Check history</h3><p>{checks.length} recorded {checks.length === 1 ? "run" : "runs"} · Latest first{historical ? ` · Version ${revision}` : ""}</p></div><div className="flex min-w-0 flex-wrap items-center gap-2"><LifecycleActions /></div></div>
    <BoundedTable noun="runs"><NumberedTable className="build-checks__table" aria-label="Saved check runs">
      <thead><tr><th scope="col">Run</th><th scope="col">Result</th><th scope="col">Tests</th><th scope="col">Findings</th><th scope="col">Duration</th><th scope="col">Logs</th></tr></thead>
      <tbody>{checks.map((check, index) => ({ check, index })).toReversed().map(({ check, index }) => {
        const owner = (value?.task_results ?? []).filter((task) => check.project_sha256 && task.source_sha256 === check.project_sha256).map((task) => task.task_id).join(", ");
        const result = checkOutcome(check);
        const open = expanded === index;
        const key = `${index}:${check.project_sha256}:${check.attempt}`;
        return <CheckRun key={key} check={check} index={index} owner={owner} result={result} open={open} onToggle={() => setExpanded(open ? null : index)} />;
      })}</tbody>
    </NumberedTable></BoundedTable>
  </section>;
}

function CheckRun({ check, index, owner, result, open, onToggle, rowNumber }) {
  const detailId = `build-check-run-${index}`;
  return <>
    <tr className="build-checks__run">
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
      <td><button type="button" className="btn btn--secondary btn--sm" aria-expanded={open} aria-controls={detailId} onClick={onToggle}>{open ? "Hide logs" : "View logs"}<span className="sr-only"> for run {index + 1}</span></button></td>
    </tr>
    <tr data-table-detail className="build-checks__details" hidden={!open}><td colSpan={7}><div id={detailId}>
      <h4>Run {index + 1} · Original output</h4>
      <CheckLogOutput check={check} />
      <TechnicalDetails check={check} />
    </div></td></tr>
  </>;
}
