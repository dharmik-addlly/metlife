/* eslint-disable react-refresh/only-export-components --
   Final system testing is one stage, one screen: the store the progress rail
   reads lives here beside the view that writes it. */
import { useCallback, useEffect } from "react";
import { Link } from "react-router-dom";
import {
  ArrowPathIcon,
  ArrowRightIcon,
  CheckCircleIcon,
  ExclamationTriangleIcon,
  PlayIcon,
  ShieldCheckIcon,
} from "@heroicons/react/24/outline";
import { useDevMode } from "../../../hooks/useDevMode";
import Loader from "../../../util/Loader";
import ProgressRing from "../../../util/ProgressRing";
import { createSessionStore } from "../../../util/sessionStore";
import {
  buildPlan,
  requirements,
  testScenarios,
  testingRun,
} from "../../../data/mockData";
import { issueFixed, testingProgress } from "./Testing";
import {
  FINAL_RUN_STEPS,
  finalCheckTotals,
} from "./testFixtures";

const ICON = { strokeWidth: 1.75 };
const FINAL_TICK = 820;

/**
 * The final validation, kept where the lifecycle rail can read it. `done`
 * means the AIAE-owned checks were consolidated — not that MetLife's SIT,
 * QA, accessibility or security reviews ran.
 */
export const finalTestingProgress = createSessionStore(() => ({
  started: false,
  step: 0,
  done: false,
  stopped: false,
  acknowledged: false,
  acknowledgedAt: null,
}));

export default function FinalSystemTesting({
  system,
  onFinalComplete,
  onRequestChanges,
}) {
  const { on: devMode } = useDevMode();
  const run = testingProgress.use(system.id);
  const state = finalTestingProgress.use(system.id);

  const taskTestsReady = devMode || (run.done && issueFixed(run));
  const asked = taskTestsReady && state.started && !state.done;

  useEffect(() => {
    if (!taskTestsReady || !asked || state.stopped || state.done) return undefined;

    if (!state.started) {
      finalTestingProgress.write(system.id, (current) => ({
        ...current,
        started: true,
      }));
      return undefined;
    }

    const timer = setInterval(() => {
      let finished = false;

      finalTestingProgress.write(system.id, (current) => {
        const next = Math.min(current.step + 1, FINAL_RUN_STEPS.length);
        finished = next >= FINAL_RUN_STEPS.length;
        return {
          ...current,
          step: next,
          done: finished,
        };
      });

      if (finished) clearInterval(timer);
    }, FINAL_TICK);

    return () => clearInterval(timer);
  }, [taskTestsReady, asked, state.stopped, state.started, state.done, system.id]);

  /* Mark the view complete once, so the report tab unlocks without repeating
     the toast or the done tick on every render. */
  useEffect(() => {
    if (!state.done || state.acknowledged) return;

    finalTestingProgress.write(system.id, (current) => ({
      ...current,
      acknowledged: true,
      acknowledgedAt: Date.now(),
    }));
    onFinalComplete?.();
  }, [state.done, state.acknowledged, system.id, onFinalComplete]);

  const startRun = useCallback(
    () =>
      finalTestingProgress.write(system.id, (current) => ({
        ...current,
        started: true,
        step: 0,
        done: false,
        stopped: false,
      })),
    [system.id],
  );

  const stop = useCallback(
    () =>
      finalTestingProgress.write(system.id, (current) => ({
        ...current,
        stopped: true,
      })),
    [system.id],
  );

  const totals = finalCheckTotals(state.done);
  const passRate = totals.total ? Math.round((totals.passed / totals.total) * 100) : 0;
  const evidenceHref = `/systems/${system.id}/test/evidence`;
  const runningHref = `/systems/${system.id}/test/running`;

  if (!taskTestsReady) {
    return (
      <div className="mx-auto flex max-w-[720px] flex-col gap-4">
        <article className="card px-5 py-6 sm:px-6">
          <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
            <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-ai-500" />
            AIAE Test · Final system testing
          </p>
          <h1 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
            Finish the task tests first
          </h1>
          <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
            Final validation starts only after every scenario has a decision and
            the task-test results are approved for {testingRun.versionLabel}.
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            <Link to={runningHref} className="btn btn--primary">
              Go to task tests
              <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            </Link>
            <button type="button" onClick={onRequestChanges} className="btn btn--secondary">
              Request changes
            </button>
          </div>
        </article>
      </div>
    );
  }

  if (state.stopped && !state.done) {
    return (
      <div className="mx-auto flex max-w-[720px] flex-col gap-4">
        <article className="card px-5 py-6 sm:px-6">
          <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
            <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-ai-500" />
            AIAE Test · Final system testing
          </p>
          <h1 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
            Final validation was stopped
          </h1>
          <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
            No final result was recorded. The approved task tests are unchanged.
          </p>
          <button type="button" onClick={startRun} className="btn btn--primary mt-4">
            <ArrowPathIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            Run final system tests again
          </button>
        </article>
      </div>
    );
  }

  if (asked && !state.done) {
    return (
      <div className="mx-auto flex max-w-[720px] flex-col gap-4">
        <Loader
          title="Final system testing"
          subtitle={`${testingRun.versionLabel} · consolidating approved development results`}
          agent={{
            title: "Testing & Evidence agent",
            icon: ShieldCheckIcon,
            desc: "Replaying approved scenarios, journeys and recovery cases on synthetic data.",
          }}
          lines={FINAL_RUN_STEPS}
          current={state.step}
          onStop={stop}
        />
      </div>
    );
  }

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      {state.done ? (
        <div className="banner flex flex-wrap items-center gap-3" data-tone="success">
          <CheckCircleIcon
            className="h-5 w-5 shrink-0 text-success-600"
            aria-hidden="true"
            {...ICON}
          />
          <div className="min-w-0 flex-[1_1_16rem]">
            <p className="text-[14px] leading-6 font-semibold text-ink">
              Final system testing passed · {testingRun.versionLabel}
            </p>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
              {totals.passed} of {totals.total} AIAE checks passed. {totals.metlifeOpen} MetLife-owned
              check groups stay open for SIT/QA and are not counted as passed.
            </p>
          </div>
          <Link to={evidenceHref} className="btn btn--secondary shrink-0">
            Open the evidence report
            <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          </Link>
        </div>
      ) : (
        <div className="banner flex flex-wrap items-center gap-3" data-tone="info">
          <ExclamationTriangleIcon
            className="h-5 w-5 shrink-0 text-warning-700"
            aria-hidden="true"
            {...ICON}
          />
          <div className="min-w-0 flex-[1_1_16rem]">
            <p className="text-[14px] leading-6 font-semibold text-ink">
              Every task has passed. Test the whole system together.
            </p>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
              This consolidates task results on the exact candidate. It does not
              run MetLife's SIT, QA, accessibility or security reviews.
            </p>
          </div>
          <button type="button" onClick={startRun} className="btn btn--primary shrink-0">
            <PlayIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            Run final system tests
          </button>
        </div>
      )}

      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-ai-500" />
              AIAE Test · Final system testing
            </p>
            <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              The whole candidate, checked together
            </h2>
            <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
              {testScenarios.scenarios.length} approved scenarios · {requirements.length} requirements ·
              {" "}
              {buildPlan.tasks.length} plan tasks. Open MetLife-owned checks are listed, not hidden.
            </p>
          </div>

          <div className="flex shrink-0 items-center gap-4">
            <ProgressRing
              percent={passRate}
              size={64}
              thickness={5}
              tone={state.done ? "success" : undefined}
              label={`${totals.passed} of ${totals.total} AIAE checks passed`}
            />
            <dl className="grid grid-cols-2 gap-2">
              <div className="rounded-ctl border border-line bg-n-25 px-3 py-2">
                <dt className="eyebrow">AIAE checks</dt>
                <dd className="mt-1 text-[15px] leading-5 font-semibold text-ink tabular-nums">
                  {totals.passed}/{totals.total}
                </dd>
              </div>
              <div className="rounded-ctl border border-line bg-n-25 px-3 py-2">
                <dt className="eyebrow">MetLife open</dt>
                <dd className="mt-1 text-[15px] leading-5 font-semibold text-ink tabular-nums">
                  {totals.metlifeOpen}
                </dd>
              </div>
            </dl>
          </div>
        </header>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] border-collapse text-left text-[12px]">
            <thead className="bg-n-25">
              <tr>
                {["Kind of check", "What it covers", "Owner", "Checks passed", "Result"].map((label) => (
                  <th key={label} scope="col" className="eyebrow px-5 py-2.5 whitespace-nowrap">
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {totals.rows.map((row) => (
                <tr key={row.id} className="border-t border-line align-top">
                  <td className="px-5 py-3 font-medium text-ink">{row.label}</td>
                  <td className="px-5 py-3 text-ink-2">{row.detail}</td>
                  <td className="px-5 py-3 whitespace-nowrap text-ink-2">{row.owner}</td>
                  <td className="px-5 py-3 whitespace-nowrap text-ink-2 tabular-nums">
                    {row.passed} of {row.total}
                  </td>
                  <td className="px-5 py-3">
                    {row.status === "passed" ? (
                      <span className="tag" data-tone="success">Passed</span>
                    ) : row.status === "not-run" ? (
                      <span className="tag" data-tone="warning">Not run · MetLife SIT/QA</span>
                    ) : (
                      <span className="tag">Not run yet</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <footer className="flex flex-col gap-2 border-t border-line px-5 py-4 text-[12px] leading-5 text-ink-3 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <p className="m-0">
            Blocked and not-run checks are never counted as passed. This is AIAE
            development validation, not SIT, QA or UAT.
          </p>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={onRequestChanges} className="btn btn--ghost btn--sm">
              Request changes
            </button>
            {state.done && (
              <Link to={evidenceHref} className="btn btn--secondary btn--sm">
                Continue to evidence report
                <ArrowRightIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
              </Link>
            )}
          </div>
        </footer>
      </article>
    </div>
  );
}
