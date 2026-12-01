import { useEffect } from "react";
import { Link } from "react-router-dom";
import { buildProgress } from "../Build/buildProgress";
import { testingState, currentRun, buildReady, finalPassed, runFinalTests } from "./testingState";
import TestResults from "./TestResults";
import { resultStats } from "./testResultData";
import { TestingHeader, TestingGuard } from "./TestingUI";

export default function FinalSystemTesting({ system, requirements }) {
  const build = buildProgress.use(system.id);
  const state = testingState.use(system.id);
  const run = currentRun(state, build);
  const ready = buildReady(build);
  useEffect(() => { if (ready && !run) void runFinalTests(system); }, [ready, run, system]);
  const running = ready && (!run || run.status === "running");
  const passed = finalPassed(run);
  return <div className="mx-auto flex w-full min-w-0 max-w-[1500px] flex-col gap-5">
    <TestingHeader system={system} title="Final application testing" subtitle="Final regression starts automatically when every Build task has passed." stats={!running && run ? resultStats(system, build, state, requirements) : []} status={running ? "Running simulation" : passed ? "Simulation passed" : run ? "Needs attention" : "Not run"} actions={ready && run && !running && <button type="button" className="btn btn--secondary" onClick={() => void runFinalTests(system)}>{passed ? "Run tests again" : "Retry final tests"}</button>} />
    {!ready ? <TestingGuard system={system} /> : <>
      <section className="card flex flex-col items-stretch gap-4 p-5 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between sm:p-6" role="status"><div className="flex min-w-0 flex-1 items-start gap-3">{running && <span className="spinner mt-1 shrink-0" aria-hidden="true" />}<div><h3 className="text-[18px] font-semibold text-ink">{running ? "Running final regression simulation" : passed ? "Final simulation checks passed" : "Final regression needs attention"}</h3><p className="mt-2 text-[13px] leading-6 text-ink-2">{running ? "Preparing sample final-regression results for the current Build tasks." : passed ? `${run.results.length} of ${run.results.length} simulated checks passed. Review the results before handover.` : run?.error || "Review the failed checks below and retry final tests."}</p><p className="mt-2 text-[12px] leading-5 text-ink-3">Simulation only. Application tests, external services, production CI and business UAT were not executed.</p></div></div>{passed && <Link className="btn btn--primary" to={`/systems/${system.id}/test/evidence`}>Review evidence</Link>}</section>
      {run && !running && <TestResults system={system} build={build} state={state} requirements={requirements} />}
    </>}
  </div>;
}
