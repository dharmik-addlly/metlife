/* eslint-disable react-refresh/only-export-components --
   The sample data run is one stage, one screen: the store and the percentage the
   lifecycle rail reads live here beside the view that writes them. */
import { useEffect } from "react";
import {
  ArrowRightIcon,
  CheckIcon,
  InformationCircleIcon,
  MinusCircleIcon,
  PlayIcon,
} from "@heroicons/react/24/outline";
import { sampleDataRun } from "../../../data/mockData";
import { createSessionStore } from "../../../util/sessionStore";
import { StepCard } from "./BuildSandbox";
import { TechLog } from "./Coding";

const ICON = { strokeWidth: 1.75 };
const TICK = 1200;
const total = sampleDataRun.steps.length;

/** The data agent's run, kept where the stage rail can read it. */
export const sampleDataProgress = createSessionStore(() => ({
  step: 0,
  done: false,
  startedAt: null,
  finishedAt: null,
}));

/** One line per step the data agent has actually run. */
const sampleDataLog = (step, done) =>
  sampleDataRun.steps
    .slice(0, done ? total : Math.min(step, total))
    .map(
      (task, index) =>
        `00:${String(index * 19) % 60 < 10 ? "0" : ""}${String((index * 19) % 60)}  [sample-data] done   ${task.label.toLowerCase()} · ${task.detail}`,
    );

export default function SampleDataGenerator({ system, onContinue }) {
  const run = sampleDataProgress.use(system.id);
  const percent = Math.round((Math.min(run.step, total) / total) * 100);

  useEffect(() => {
    if (run.done || run.startedAt === null) return undefined;

    const timer = setInterval(() => {
      sampleDataProgress.write(system.id, (current) => {
        const next = Math.min(current.step + 1, total);
        const finished = next >= total;

        if (!finished) return { ...current, step: next };

        return { ...current, step: next, done: true, finishedAt: Date.now() };
      });
    }, TICK);

    return () => clearInterval(timer);
  }, [run.done, run.startedAt, system.id]);

  const start = () =>
    sampleDataProgress.write(system.id, (current) => ({
      ...current,
      step: Math.max(current.step, 1),
      startedAt: current.startedAt ?? Date.now(),
    }));

  return (
    <div className="mx-auto flex max-w-[1200px] flex-col gap-4">
      <div className="flex items-start gap-2.5 rounded-card border border-blue-200 bg-blue-50 px-5 py-3.5">
        <InformationCircleIcon
          className="mt-0.5 h-4 w-4 shrink-0 text-blue-700"
          aria-hidden="true"
          {...ICON}
        />
        <p className="text-[13px] leading-5 text-ink-2">
          <strong className="font-semibold text-ink">
            {sampleDataRun.banner.title}
          </strong>
          <br />
          {sampleDataRun.banner.body}
        </p>
      </div>

      <article
        className={`card overflow-hidden px-0 py-0 ${
          run.step > 0 && !run.done ? "pb-5" : ""
        }`}
      >
        <div className="px-5 py-5 sm:px-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-[16px] leading-7 font-semibold tracking-[-0.015em] text-ink">
              Seed and validate the sample data
            </h2>

            {run.done ? (
              <span className="tag" data-tone="success">
                <CheckIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
                Ready
              </span>
            ) : run.step > 0 ? (
              <span className="text-[16px] leading-7 font-semibold text-ai-700 tabular-nums">
                {percent}%
              </span>
            ) : (
              <span className="tag">
                <MinusCircleIcon className="h-2.5 w-2.5" aria-hidden="true" {...ICON} />
                Not started
              </span>
            )}
          </div>

          {run.step > 0 && !run.done && (
            <div
              role="progressbar"
              aria-label="Sample data progress"
              aria-valuenow={percent}
              aria-valuemin={0}
              aria-valuemax={100}
              className="mt-3 h-1.5 overflow-hidden rounded-full bg-n-100"
            >
              <div
                className="h-full rounded-full bg-ai-600 transition-[width] duration-300"
                style={{ width: `${percent}%` }}
              />
            </div>
          )}
        </div>

        <StepCard
          agent={sampleDataRun.agent}
          steps={sampleDataRun.steps}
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
                {sampleDataRun.ready.title}
              </p>
              <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
                {sampleDataRun.ready.body}
              </p>
            </div>
            <button
              type="button"
              onClick={onContinue}
              className="btn btn--primary btn--sm shrink-0"
            >
              Start testing
              <ArrowRightIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
            </button>
          </div>
        ) : run.step === 0 ? (
          <div className="mt-4 flex justify-end px-5 pb-5 sm:px-6">
            <button type="button" onClick={start} className="btn btn--primary">
              <PlayIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Generate sample data
            </button>
          </div>
        ) : null}
      </article>

      <TechLog lines={sampleDataLog(run.step, run.done)} />
    </div>
  );
}