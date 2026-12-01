import { Link, useNavigate } from "react-router-dom";
import { buildProgress } from "../Build/buildProgress";
import { testingState, currentRun, buildReady, finalPassed, currentApproval } from "./testingState";
import TestResults from "./TestResults";
import { resultStats } from "./testResultData";
import { TestingHeader, TestingGuard, ExecutionRecord, TestingDecision } from "./TestingUI";
import { download, evidenceSnapshot } from "./handoverArtifacts";

export default function EvidenceReport({ system, requirements }) {
  const navigate = useNavigate();
  const build = buildProgress.use(system.id);
  const state = testingState.use(system.id);
  const run = currentRun(state, build);
  const finished = run && run.status !== "running";
  const ready = buildReady(build) && finalPassed(run);
  const approval = ready && currentApproval(state.evidenceApproval, run);
  return <div className="mx-auto flex w-full min-w-0 max-w-[1500px] flex-col gap-5">
    <TestingHeader system={system} title="Test evidence" subtitle="See exactly what passed, what failed and what has not been run." stats={finished ? resultStats(system, build, state, requirements) : []} approval={approval} status={finished ? "For review" : "Not ready"} actions={finished && <button type="button" className="btn btn--secondary" onClick={() => download(`${system.id}-test-evidence.json`, JSON.stringify(evidenceSnapshot(system, build, state, requirements), null, 2), "application/json")}>Download evidence</button>} />
    {!buildReady(build) ? <TestingGuard system={system} /> : !finished ? <TestingGuard system={system} type="final" /> : <>
      <TestResults system={system} build={build} state={state} requirements={requirements} />
      <ExecutionRecord run={run} />
      {!ready && <section className="card p-5"><p className="text-[13px] leading-6 text-ink-2">Resolve the failed final checks before approving evidence.</p><Link className="btn btn--primary mt-3" to={`/systems/${system.id}/test/final`}>Retry final tests</Link></section>}
      {approval ? <footer className="card flex justify-end p-4"><Link className="btn btn--primary" to={`/systems/${system.id}/test/handover`}>Open handover pack</Link></footer> : <TestingDecision system={system} kind="evidenceApproval" ready={ready} onApproved={() => navigate(`/systems/${system.id}/test/handover`)} />}
    </>}
  </div>;
}
