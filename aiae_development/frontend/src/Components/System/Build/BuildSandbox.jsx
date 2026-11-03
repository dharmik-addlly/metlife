/* eslint-disable react-refresh/only-export-components --
   The sandbox run is one stage, one screen: the store and the percentage the
   lifecycle rail reads live here beside the view that writes them. */
import { useEffect } from "react";
import {
  CheckIcon,
  CodeBracketIcon,
  InformationCircleIcon,
  MinusCircleIcon,
  PlayIcon,
} from "@heroicons/react/24/outline";
import { sandboxBuild } from "../../../data/mockData";
import { BuildManifest, CandidateCard } from "../CandidateCard";
import { createSessionStore } from "../../../util/sessionStore";
import { Spinner } from "../../../util/Loader";
import { TechLog } from "./Coding";

const ICON = { strokeWidth: 1.75 };
const TICK = 1400;
const total = sandboxBuild.steps.length;

/** The environment agent's run, kept where the stage rail can read it. */
export const sandboxRunProgress = createSessionStore(() => ({
  step: 0,
  done: false,
  startedAt: null,
  finishedAt: null,
}));

/** One line per sandbox step the environment agent has actually run. */
const sandboxLog = (step, done) =>
  sandboxBuild.steps
    .slice(0, done ? total : Math.min(step, total))
    .map(
      (task, index) =>
        `00:${String((index * 19) % 60).padStart(2, "0")}  [dev-env] done   ${task.label.toLowerCase()} · ${task.detail}`,
    );

function Stat({ label, value, tone = false }) {
  return (
    <div className="min-w-0 rounded-ctl border border-line bg-n-25 px-2 py-2 text-center sm:px-3 lg:min-w-[86px]">
      <dt className="eyebrow">{label}</dt>
      <dd className="mt-1">
        {tone ? (
          <span
            className={`inline-flex items-center gap-1 text-[12px] leading-5 font-semibold sm:gap-1.5 sm:text-[13px] ${
              tone === "approved" ? "text-success-700" : "text-warning-700"
            }`}
          >
            <span
              aria-hidden="true"
              className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                tone === "approved" ? "bg-success-600" : "bg-warning-500"
              }`}
            />
            {value}
          </span>
        ) : (
          <span className="text-[15px] leading-5 font-semibold text-ink tabular-nums">
            {value}
          </span>
        )}
      </dd>
    </div>
  );
}

/** The task table both build runs share: one row per step. */
function StepTable({ steps, step, done }) {
  const status = (index) => {
    if (done || (step > 0 && index < step)) return "done";
    if (step > 0 && index === step) return "running";

    return "waiting";
  };

  return (
    <div className="overflow-x-auto border-t border-line">
      <table className="w-full border-collapse text-left sm:min-w-[480px]">
        <thead>
          <tr className="bg-n-25">
            <th scope="col" className="hidden w-[120px] px-5 py-2.5 sm:table-cell">
              <span className="eyebrow">Task ID</span>
            </th>
            <th scope="col" className="px-4 py-2.5 sm:px-3">
              <span className="eyebrow">Task</span>
            </th>
            <th scope="col" className="px-4 py-2.5 text-right sm:w-[150px] sm:px-5">
              <span className="eyebrow">Status</span>
            </th>
          </tr>
        </thead>

        <tbody>
          {steps.map((task, index) => {
            const state = status(index);

            return (
              <tr
                key={task.id}
                className={`border-t border-line ${
                  state === "running" ? "bg-blue-50" : ""
                }`}
              >
                <td className="hidden px-5 py-3 sm:table-cell">
                  <code className="font-mono text-[12px] text-ink-3">
                    TASK-{String(index + 1).padStart(2, "0")}
                  </code>
                </td>
                <td
                  className={`px-4 py-3 sm:px-3 ${
                    state === "running" ? "border-l-2 border-blue-600 pl-3.5 sm:pl-3" : ""
                  }`}
                >
                  <strong
                    className={`text-[13px] leading-5 ${
                      state === "running" ? "text-blue-900" : "text-ink"
                    }`}
                  >
                    {task.label}
                  </strong>
                  {/* The ID column has no room on a phone, so the ID sits under the name. */}
                  <code className="mt-0.5 block font-mono text-[11px] leading-4 text-ink-3 sm:hidden">
                    TASK-{String(index + 1).padStart(2, "0")}
                  </code>
                </td>
                <td className="px-4 py-3 text-right sm:px-5">
                  {state === "done" && (
                    <span className="tag" data-tone="success">
                      <CheckIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
                      Done
                    </span>
                  )}
                  {state === "running" && (
                    <span className="tag" data-tone="ai">
                      <Spinner size={12} />
                      In progress
                    </span>
                  )}
                  {state === "waiting" && (
                    <span className="tag">
                      <MinusCircleIcon
                        className="h-2.5 w-2.5"
                        aria-hidden="true"
                        {...ICON}
                      />
                      Not started
                    </span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** The agent working through those steps, with how far it has got. */
export function StepCard({ agent, steps, step, done }) {
  const finished = done
    ? steps.length
    : steps.filter((_, index) => step > 0 && index < step).length;
  const running = done || step === 0 ? 0 : 1;
  const waiting = steps.length - finished - running;

  return (
    <article className="card card--flush mx-4 overflow-hidden px-0 py-0 sm:mx-5">
      <header className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
        <span className="flex min-w-0 items-center gap-2.5">
          <span className="grid h-7 w-7 shrink-0 place-items-center rounded-ctl bg-blue-50 text-blue-700">
            <CodeBracketIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
          </span>
          <span className="min-w-0">
            <span className="block text-[14px] leading-5 font-semibold text-ink">
              {agent.title}
            </span>
            <span className="block text-[12px] leading-4 text-ink-3">
              {agent.sub}
            </span>
          </span>
        </span>

        <div
          className="flex flex-wrap items-center gap-2"
          role="status"
          aria-label={`${agent.title} progress`}
        >
          <span className="tag" data-tone="success">
            <CheckIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
            {finished} Done
          </span>
          {running > 0 && (
            <span className="tag" data-tone="ai">
              <Spinner size={12} />
              {running} In progress
            </span>
          )}
          {waiting > 0 && (
            <span className="tag">
              <MinusCircleIcon className="h-2.5 w-2.5" aria-hidden="true" {...ICON} />
              {waiting} Not started
            </span>
          )}
        </div>
      </header>

      <StepTable steps={steps} step={step} done={done} />
    </article>
  );
}

export default function BuildSandbox({ system, onContinue }) {
  const run = sandboxRunProgress.use(system.id);
  const percent = Math.round((Math.min(run.step, total) / total) * 100);

  /* Two steps, so the run is two ticks: the development environment is created, then the
     schema is applied on it. */
  useEffect(() => {
    if (run.done || run.startedAt === null) return undefined;

    const timer = setInterval(() => {
      sandboxRunProgress.write(system.id, (current) => {
        const next = Math.min(current.step + 1, total);
        const finished = next >= total;

        if (!finished) return { ...current, step: next };

        return { ...current, step: next, done: true, finishedAt: Date.now() };
      });
    }, TICK);

    return () => clearInterval(timer);
  }, [run.done, run.startedAt, system.id]);

  const start = () =>
    sandboxRunProgress.write(system.id, (current) => ({
      ...current,
      step: Math.max(current.step, 1),
      startedAt: current.startedAt ?? Date.now(),
    }));

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <div className="flex items-start gap-2.5 rounded-card border border-blue-200 bg-blue-50 px-5 py-3.5">
        <InformationCircleIcon
          className="mt-0.5 h-4 w-4 shrink-0 text-blue-700"
          aria-hidden="true"
          {...ICON}
        />
        <p className="text-[13px] leading-5 text-ink-2">
          <strong className="font-semibold text-ink">
            {sandboxBuild.banner.title}
          </strong>
          <br />
          {sandboxBuild.banner.body}
        </p>
      </div>

      <article
        className={`card overflow-hidden px-0 py-0 ${
          run.step > 0 && !run.done ? "pb-5" : ""
        }`}
      >
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-ai-500"
              />
              AIAE Build · Development environment
            </p>

            <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              Create the development environment and apply schema
            </h2>
            <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
              An isolated environment is built from the approved blueprint and
              the data schema is applied on it.
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2 lg:flex">
            <Stat label="Progress" value={`${percent}%`} />
            <Stat label="Step" value={`${Math.min(run.step, total)}/${total}`} />
            <Stat
              label="Status"
              value={run.done ? "Ready" : run.step > 0 ? "Building" : "Not started"}
              tone={run.done ? "approved" : run.step > 0 ? undefined : true}
            />
          </dl>
        </header>

        {run.step > 0 && !run.done && (
          <section className="px-5 pt-5 pb-5 sm:px-6">
            <div
              role="progressbar"
              aria-label="Development environment build progress"
              aria-valuenow={percent}
              aria-valuemin={0}
              aria-valuemax={100}
              className="h-1.5 overflow-hidden rounded-full bg-n-100"
            >
              <div
                className="h-full rounded-full bg-ai-600 transition-[width] duration-300"
                style={{ width: `${percent}%` }}
              />
            </div>
          </section>
        )}

        <StepCard
          agent={sandboxBuild.agent}
          steps={sandboxBuild.steps}
          step={run.step}
          done={run.done}
        />

        {run.done ? (
          <div className="mx-4 mt-4 mb-4 flex flex-wrap items-center gap-3 rounded-ctl border border-success-200 bg-success-50 px-5 py-3.5 sm:mx-5">
            <CheckIcon
              className="h-5 w-5 shrink-0 text-success-600"
              aria-hidden="true"
              {...ICON}
            />
            <div className="min-w-0 flex-[1_1_16rem]">
              <p className="text-[14px] leading-6 font-semibold text-ink">
                {sandboxBuild.ready.title}
              </p>
              <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
                {sandboxBuild.ready.body}
              </p>
            </div>
            <button
              type="button"
              onClick={onContinue}
              className="btn btn--primary btn--sm shrink-0"
            >
              Load the synthetic dataset
            </button>
          </div>
        ) : run.step === 0 ? (
          <div className="mt-4 flex justify-end px-5 pb-5 sm:px-6">
            <button type="button" onClick={start} className="btn btn--primary">
              <PlayIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Create the development environment
            </button>
          </div>
        ) : null}
      </article>

      {run.done && (
        <>
          <CandidateCard note="This is the exact development-branch candidate. Test, Demonstration and Handoff all refer to this commit." />
          <BuildManifest />
        </>
      )}

      <TechLog lines={sandboxLog(run.step, run.done)} />
    </div>
  );
}