import { useEffect, useRef, useState } from "react";
import {
  ArrowRightIcon,
  CheckCircleIcon,
  CodeBracketIcon,
  CubeIcon,
  CheckBadgeIcon,
} from "@heroicons/react/24/outline";
import Toast from "../../../util/Toast";
import { DecisionBar, LockedState, ProgressStrip } from "./changeShared";
import {
  advanceRun,
  approveCode,
  approveDesign,
  approverIds,
  byId,
  defFor,
  fill,
  latest,
  names,
  openChange,
  scopeApproved,
  stageDone,
  startRun,
  useChangeRun,
  useChanges,
} from "../../../util/changeKit";

const ICON = { strokeWidth: 1.75 };

const TONE_CLASS = {
  better: "text-success-700",
  same: "text-ink",
  worse: "text-warning-700",
};

function AgentCard({ title, agent, description, status, result }) {
  const active = status === "running";
  const done = status === "done";

  return (
    <article className="card flex items-start gap-3 px-4 py-3.5">
      <span
        className={`grid h-9 w-9 shrink-0 place-items-center rounded-ctl ${
          done
            ? "bg-success-50 text-success-600"
            : active
              ? "bg-blue-50 text-blue-700"
              : "bg-n-100 text-ink-3"
        }`}
      >
        <CubeIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <strong className="text-[13px] leading-5 font-semibold text-ink">
            {title}
          </strong>
          <span className="tag" data-tone={done ? "success" : active ? "info" : undefined}>
            {agent}
          </span>
        </div>
        <p className="mt-0.5 text-[12px] leading-5 text-ink-3">{description}</p>
        {(active || done) && (
          <div className="mt-2 flex items-center gap-2">
            <span
              aria-hidden="true"
              className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                done ? "bg-success-600" : "animate-pulse bg-blue-600"
              }`}
            />
            <span className="text-[12px] leading-4 text-ink-2">
              {result || (done ? "Done" : "Working…")}
            </span>
          </div>
        )}
      </div>
    </article>
  );
}

function CompareTable({ system, def, change }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left">
        <caption className="sr-only">
          Version {change.baseVersion} compared with Version {change.workingVersion}
        </caption>
        <thead>
          <tr className="border-b border-line">
            <th className="py-2 pr-3 text-[12px] leading-4 font-medium text-ink-3">
              On the same sample leads
            </th>
            <th className="py-2 pr-3 text-right text-[12px] leading-4 font-medium text-ink-3">
              Version {change.baseVersion}
            </th>
            <th className="py-2 text-right text-[12px] leading-4 font-medium text-ink-3">
              Version {change.workingVersion}
            </th>
          </tr>
        </thead>
        <tbody>
          {def.comparison.map((row) => (
            <tr key={row.label} className="border-b border-line last:border-0">
              <td className="py-2.5 pr-3 text-[13px] leading-5 text-ink-2">
                {fill(system, change, row.label)}
              </td>
              <td className="py-2.5 pr-3 text-right text-[13px] leading-5 text-ink-2 tabular-nums">
                {fill(system, change, row.v1)}
              </td>
              <td
                className={`py-2.5 text-right text-[13px] leading-5 font-semibold tabular-nums ${
                  TONE_CLASS[row.tone] ?? "text-ink"
                }`}
              >
                {fill(system, change, row.v2)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const BUILD_TICK = 900;
const TEST_TICK = 900;

export default function ChangeBuildTest({ system, onChangeView }) {
  useChanges(system.id);
  const runState = useChangeRun(system.id);
  const [toast, setToast] = useState(null);
  const startedRef = useRef(null);

  const change = openChange(system) || latest(system);
  const def = change ? defFor(system, change.recId) : null;

  const buildSteps = def?.build?.steps?.length ?? 4;
  const testSteps = def?.test?.steps?.length ?? 4;

  useEffect(() => {
    if (!change || !def) return undefined;
    if (!scopeApproved(change) || change.reviews?.design !== "approved") {
      return undefined;
    }
    if (change.results) return undefined;
    if (startedRef.current === change.id) return undefined;

    startedRef.current = change.id;
    startRun(system.id, change.id);

    return undefined;
  }, [change, def, system.id]);

  useEffect(() => {
    if (!change || change.results) return undefined;
    if (!scopeApproved(change) || change.reviews?.design !== "approved") {
      return undefined;
    }

    const timer = setInterval(() => {
      const live = byId(system, change.id);
      if (live?.results) {
        clearInterval(timer);
        return;
      }
      advanceRun(system.id, change.id, buildSteps, testSteps, system);
    }, Math.max(BUILD_TICK, TEST_TICK));

    return () => clearInterval(timer);
  }, [change, buildSteps, testSteps, system]);

  if (!change || !def) {
    return (
      <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
        <LockedState
          reason="No change is in progress. Changes start from an AIAE suggestion in monitoring."
          onGo={() => onChangeView?.("overview", "monitor")}
          goLabel="Open monitoring"
        />
      </div>
    );
  }

  if (!scopeApproved(change)) {
    return (
      <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
        <ProgressStrip system={system} change={change} />
        <LockedState
          reason="Build and test start when the scope is approved."
          onGo={() => onChangeView?.("scope")}
          goLabel="Go to scope"
        />
      </div>
    );
  }

  if (change.reviews?.design !== "approved") {
    return (
      <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
        <ProgressStrip system={system} change={change} />
        <section className="card flex flex-col gap-3 px-4 py-4 sm:px-5">
          <h2 className="card__title">Design &amp; plan review</h2>
          <p className="text-[13px] leading-6 text-ink-2">
            The affected architecture, data flow, scenarios and implementation
            plan are ready for the named reviewers. Approved Version{" "}
            {change.baseVersion} evidence remains linked and is not repeated.
          </p>
        </section>
        <DecisionBar
          icon={CheckBadgeIcon}
          status="ready"
          title="Design & plan approval required"
          sub="Build starts only after a named reviewer records the decision."
          actions={
            <button
              type="button"
              className="btn btn--approve"
              onClick={() => approveDesign(system, change.id)}
            >
              <CheckBadgeIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Approve design &amp; plan
            </button>
          }
        />
        {toast && (
          <Toast tone={toast.tone} title={toast.title} text={toast.text} onClose={() => setToast(null)} />
        )}
      </div>
    );
  }

  const run = runState[change.id] || {
    phase: "idle",
    step: 0,
    buildDone: false,
    testDone: false,
  };
  const results = change.results;
  const codeDone = stageDone(change, "code");
  const codeIds = approverIds(system, ["prReviewer"]);

  const buildTitle = `Build Version ${change.workingVersion}`;
  const testTitle = "Test and compare";

  const buildStatus = results
    ? "done"
    : run.buildDone
      ? "done"
      : run.phase === "building"
        ? "running"
        : "idle";
  const testStatus = results ? "done" : run.phase === "testing" ? "running" : "idle";

  const codeAction = codeDone ? (
    <button
      type="button"
      className="btn btn--primary"
      onClick={() => onChangeView?.("user-check")}
    >
      Continue to UAT
      <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
    </button>
  ) : change.reviews?.code === "awaiting" ? (
    <button type="button" className="btn btn--approve" disabled>
      Waiting for {names(codeIds)}
    </button>
  ) : (
    <button
      type="button"
      className="btn btn--approve"
      onClick={() => {
        approveCode(system, change.id);
        setToast({
          tone: "success",
          title: "Code review recorded",
          text: "Technical and business UAT are next.",
        });
      }}
    >
      <CodeBracketIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
      Approve code review
    </button>
  );

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <ProgressStrip system={system} change={change} />

      <div className="grid gap-3 sm:grid-cols-2">
        <AgentCard
          title={buildTitle}
          agent="Coding agent"
          description="Coding agent · in the test sandbox"
          status={buildStatus}
          result={results ? `Version ${change.workingVersion} built` : undefined}
        />
        <AgentCard
          title={testTitle}
          agent="Testing & Evidence agent"
          description={`Testing & Evidence agent · ${def.questions.length + (def.scenarios?.length ?? 0)} scenarios`}
          status={testStatus}
          result={results ? `${results.passed} of ${results.total} passed` : undefined}
        />
      </div>

      {results ? (
        <section className="card flex flex-col gap-4 px-4 py-4 sm:px-5">
          <div className="flex flex-wrap items-center gap-3">
            <CheckCircleIcon
              className="h-8 w-8 shrink-0 text-success-600"
              aria-hidden="true"
              {...ICON}
            />
            <div className="min-w-0 flex-1">
              <p className="text-[16px] leading-6 font-semibold text-ink">
                {results.passed} of {results.total} passed
              </p>
              <p className="text-[12px] leading-5 text-ink-3">
                {results.existing} existing scenarios plus {results.added} new
                ones, on {system.sampleLeads || 400} sample leads. No guardrail
                was broken.
              </p>
            </div>
            <div className="flex flex-col">
              <span className="eyebrow">Expected effect</span>
              <strong className="text-[13px] leading-5 font-semibold text-ink">
                {def.effect}
              </strong>
              <span className="text-[12px] leading-4 text-ink-3">
                {def.effectNote}
              </span>
            </div>
          </div>

          <CompareTable system={system} def={def} change={change} />

          <p className="flex flex-wrap items-center gap-2 text-[12px] leading-5 text-ink-3">
            <button
              type="button"
              className="link inline-flex items-center gap-1.5 font-medium"
              onClick={() => onChangeView?.("review", "build")}
            >
              <CodeBracketIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              View code changes
            </button>
            For engineers. The reviewer must inspect the code diff and linked
            test evidence.
          </p>
        </section>
      ) : (
        <p className="text-[13px] leading-5 text-ink-3">
          Results appear here as soon as the tests finish. Version{" "}
          {change.baseVersion} keeps running meanwhile.
        </p>
      )}

      {results && (
        <DecisionBar
          icon={codeDone ? CheckCircleIcon : CodeBracketIcon}
          status={codeDone ? "approved" : "ready"}
          title={
            codeDone
              ? "PR & code review approved"
              : "Automated tests passed; code review required"
          }
          sub="The named reviewer checks the diff and linked evidence before UAT."
          actions={codeAction}
        />
      )}

      {toast && (
        <Toast tone={toast.tone} title={toast.title} text={toast.text} onClose={() => setToast(null)} />
      )}
    </div>
  );
}
