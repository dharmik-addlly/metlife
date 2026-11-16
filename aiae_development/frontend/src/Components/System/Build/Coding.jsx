/* eslint-disable react-refresh/only-export-components --
   The coding run is one stage, one screen: the store and the percentage the
   lifecycle rail reads live here beside the view that writes them. */
import { useEffect } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  ArrowRightIcon,
  ChatBubbleLeftRightIcon,
  CheckIcon,
  ChevronDownIcon,
  CodeBracketIcon,
  MinusCircleIcon,
  StopIcon,
  ArrowPathIcon,
} from "@heroicons/react/24/outline";
import { codingRun } from "../../../data/mockData";
import { createSessionStore } from "../../../util/sessionStore";
import { Spinner } from "../../../util/Loader";

const ICON = { strokeWidth: 1.75 };
const TICK = 1200;

/**
 * The coding agent's run, kept where the stage rail can read it.
 *
 * The work is worth watching rather than waiting for, so the step index lives
 * outside the view: leaving the stage and coming back shows where the agent got
 * to, and the finished run survives navigation. Nothing is written to storage.
 */
export const codingRunProgress = createSessionStore(() => ({
  step: 0,
  done: false,
  stopped: false,
  startedAt: null,
  finishedAt: null,
}));

const total = codingRun.tasks.length;

const statusFor = (index, step, done) => {
  if (done) return "done";
  if (index < step) return "done";
  if (index === step) return "running";

  return "waiting";
};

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

/** The technical log the reviewer can open under the table. */
/**
 * The technical log under a run.
 *
 * Only the work that has actually happened is written down, one numbered line
 * per step, so it reads like the output of the agent rather than a script.
 */
export function TechLog({ lines, label = "Show technical log" }) {
  if (lines.length === 0) return null;

  return (
    <details className="group/log rounded-card border border-line bg-surface">
      <summary className="flex cursor-pointer list-none items-center gap-2 px-5 py-3.5 text-[13px] leading-5 font-medium text-ink [&::-webkit-details-marker]:hidden">
        <ChevronDownIcon className="h-4 w-4 text-ink-2" aria-hidden="true" {...ICON} />
        {label}
        <span className="text-ink-3">
          {lines.length} {lines.length === 1 ? "line" : "lines"}
        </span>
        <ChevronDownIcon
          className="ml-auto h-4 w-4 text-ink-3 transition-transform duration-150 group-open/log:rotate-180"
          aria-hidden="true"
          {...ICON}
        />
      </summary>

      {/* A terminal reads the same in both themes, so the log keeps its own
          colours rather than following the page. */}
      <div className="overflow-x-auto border-t border-line bg-[#0d1526] px-5 py-3">
        <code className="block font-mono text-[12px] leading-5">
          {lines.map((line, index) => (
            <span key={line} className="flex gap-4">
              <span className="w-4 shrink-0 text-right text-[#5b6b85] select-none">
                {index + 1}
              </span>
              <span className="whitespace-pre text-[#d7e0ee]">{line}</span>
            </span>
          ))}
        </code>
      </div>
    </details>
  );
}

/** One line per step of the coding run, as the agent works through it. */
const codingLog = (step, done) =>
  codingRun.tasks.slice(0, done ? total : Math.min(step + 1, total)).map((task, index) => {
    const state = done || index < step ? "done  " : "start ";

    return `00:${String((index * 23) % 60).padStart(2, "0")}  [coding] ${state} ${task.label.toLowerCase()} · ${task.detail}`;
  });

/** One row per capability the agent works through. */
function TaskTable({ step, done }) {
  const rows = codingRun.tasks.map((task, index) => ({
    ...task,
    id: `TASK-${String(index + 1).padStart(2, "0")}`,
    status: statusFor(index, step, done),
  }));

  return (
    <div className="overflow-x-auto border-t border-line">
      <table className="w-full border-collapse text-left sm:min-w-[520px]">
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
          {rows.map((row) => (
            <tr
              key={row.id}
              className={`border-t border-line ${
                row.status === "running" ? "bg-blue-50" : ""
              }`}
            >
              <td className="hidden px-5 py-3 sm:table-cell">
                <code className="font-mono text-[12px] text-ink-3">{row.id}</code>
              </td>
              <td
                className={`px-4 py-3 sm:px-3 ${
                  row.status === "running" ? "border-l-2 border-blue-600 pl-3.5 sm:pl-3" : ""
                }`}
              >
                <strong
                  className={`text-[13px] leading-5 ${
                    row.status === "running"
                      ? "text-blue-900"
                      : row.status === "waiting"
                        ? "text-ink-2"
                        : "text-ink"
                  }`}
                >
                  {row.label}
                </strong>
                {/* The ID column has no room on a phone, so the ID sits under the name. */}
                <code className="mt-0.5 block font-mono text-[11px] leading-4 text-ink-3 sm:hidden">
                  {row.id}
                </code>
              </td>
              <td className="px-4 py-3 text-right sm:px-5">
                {row.status === "done" && (
                  <span className="tag" data-tone="success">
                    <CheckIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
                    Done
                  </span>
                )}
                {row.status === "running" && (
                  <span className="tag" data-tone="ai">
                    <Spinner size={12} />
                    In progress
                  </span>
                )}
                {row.status === "waiting" && (
                  <span className="tag">
                    <MinusCircleIcon className="h-2.5 w-2.5" aria-hidden="true" {...ICON} />
                    Not started
                  </span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function TaskCounts({ step, done }) {
  const rows = codingRun.tasks.map((_, index) => statusFor(index, step, done));
  const finished = rows.filter((row) => row === "done").length;
  const running = rows.filter((row) => row === "running").length;
  const waiting = rows.filter((row) => row === "waiting").length;

  return (
    <div
      className="flex flex-wrap items-center gap-2"
      role="status"
      aria-label="Coding tasks progress"
    >
      {done ? (
        <span className="tag" data-tone="success">
          <CheckIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
          {total} of {total} Done
        </span>
      ) : (
        <>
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
        </>
      )}
    </div>
  );
}

/** The agent is at work: what it is on, how far along, and what is next. */
function RunningCoding({ step, onStop }) {
  const percent = Math.round((Math.min(step, total) / total) * 100);
  const current = codingRun.tasks[Math.min(step, total - 1)];

  return (
    <>
      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-ai-500"
              />
              AIAE Build · Coding
            </p>

            <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              Coding {current?.label}
            </h2>
            <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
              The AI coding agent is working through this system&apos;s
              capabilities. The run keeps going if you leave this screen.
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2 lg:flex">
            <Stat label="Progress" value={`${percent}%`} />
            <Stat label="Step" value={`${Math.min(step + 1, total)}/${total}`} />
            <Stat label="Status" value="Running" tone="approved" />
          </dl>
        </header>

        <section className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-5 pt-6 pb-6 sm:px-8">
          <div
            role="progressbar"
            aria-label="Coding progress"
            aria-valuenow={percent}
            aria-valuemin={0}
            aria-valuemax={100}
            className="h-1.5 min-w-[200px] flex-1 overflow-hidden rounded-full bg-n-100"
          >
            <div
              className="h-full rounded-full bg-ai-600 transition-[width] duration-300"
              style={{ width: `${percent}%` }}
            />
          </div>
          <button
            type="button"
            onClick={onStop}
            className="btn btn--secondary btn--sm"
          >
            <StopIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
            Cancel coding
          </button>
        </section>
      </article>

      <article className="card overflow-hidden px-0 pb-5">
        <header className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-6">
          <span className="flex min-w-0 items-center gap-2.5">
            <span className="grid h-7 w-7 shrink-0 place-items-center rounded-ctl bg-ai-50 text-ai-700">
              <CodeBracketIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
            </span>
            <span className="min-w-0">
              <span className="block text-[14px] leading-5 font-semibold text-ink">
                Coding tasks
              </span>
              <span className="block text-[12px] leading-4 text-ink-3">
                AI coding agent
              </span>
            </span>
          </span>

          <TaskCounts step={step} done={false} />
        </header>

        <TaskTable step={step} done={false} />
      </article>

      <TechLog lines={codingLog(step, false)} />
    </>
  );
}

/** The run is over: what changed, and the way into the review. */
function FinishedCoding({ run, onContinue, onRequestChanges, onReCode }) {
  const minutes = Math.max(
    1,
    Math.round((run.finishedAt - run.startedAt) / 60000),
  );
  const when = new Date(run.finishedAt).toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Asia/Kolkata",
  });

  return (
    <>
      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-ai-500"
              />
              AIAE Build · Coding
            </p>

            <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              Coding complete
            </h2>
            <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
              Coding {codingRun.id} finished in {minutes} min · Unit checks
              passed. Branch{" "}
              <code className="font-mono text-ink-2">{codingRun.branch}</code> ·{" "}
              {when}
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2 lg:flex">
            <Stat label="Files" value={codingRun.filesChanged} />
            <Stat
              label="Requirements"
              value={codingRun.requirementsImplemented}
            />
            <Stat label="Checks" value="Passed" tone="approved" />
          </dl>
        </header>

        <section className="flex flex-wrap items-center justify-end gap-2 border-t border-line px-5 pt-6 pb-6 sm:px-8">
          <button
            type="button"
            onClick={onContinue}
            className="btn btn--primary btn--sm shrink-0"
          >
            Review code changes
            <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          </button>
        </section>
      </article>

      <article className="card overflow-hidden px-0 pb-5">
        <header className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-6">
          <span className="flex min-w-0 items-center gap-2.5">
            <span className="grid h-7 w-7 shrink-0 place-items-center rounded-ctl bg-ai-50 text-ai-700">
              <CodeBracketIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
            </span>
            <span className="min-w-0">
              <span className="block text-[14px] leading-5 font-semibold text-ink">
                Coding tasks
              </span>
              <span className="block text-[12px] leading-4 text-ink-3">
                Completed
              </span>
            </span>
          </span>

          <TaskCounts step={total} done />
        </header>

        <TaskTable step={total} done />
      </article>

      <div className="flex flex-wrap items-center justify-end gap-2">
        <button
          type="button"
          onClick={onRequestChanges}
          className="btn btn--secondary"
        >
          <ChatBubbleLeftRightIcon
            className="h-4 w-4 shrink-0"
            aria-hidden="true"
            {...ICON}
          />
          Request changes
        </button>
        <button
          type="button"
          onClick={onReCode}
          className="btn btn--secondary"
        >
          <ArrowPathIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          Re-code with feedback
        </button>
      </div>
    </>
  );
}

export default function Coding({
  system,
  onRequestChanges,
  onContinue,
  onReCode,
}) {
  const location = useLocation();
  const navigate = useNavigate();
  const run = codingRunProgress.use(system.id);
  const started = location.state?.startCoding === true || run.step > 0;

  useEffect(() => {
    if (run.done || run.stopped || !started) return undefined;
    if (!run.startedAt) {
      codingRunProgress.write(system.id, (current) => ({
        ...current,
        startedAt: Date.now(),
      }));
      return undefined;
    }

    const timer = setInterval(() => {
      codingRunProgress.write(system.id, (current) => {
        const next = Math.min(current.step + 1, total);
        const finished = next >= total;

        return {
          ...current,
          step: next,
          done: finished,
          finishedAt: finished ? Date.now() : null,
        };
      });
    }, TICK);

    return () => clearInterval(timer);
  }, [run.done, run.stopped, run.startedAt, started, system.id]);

  const stop = () =>
    codingRunProgress.write(system.id, (current) => ({
      ...current,
      stopped: true,
    }));

  if (run.stopped) {
    return (
      <article className="card px-5 py-6 sm:px-6">
        <p className="text-[16px] leading-6 font-semibold text-ink">
          Coding cancelled
        </p>
        <p className="mt-1 text-[13px] leading-5 text-ink-2">
          Nothing from this run was applied. Start coding again when you are
          ready.
        </p>
        <button
          type="button"
          onClick={() =>
            codingRunProgress.write(system.id, {
              step: 0,
              done: false,
              stopped: false,
              startedAt: Date.now(),
              finishedAt: null,
            })
          }
          className="btn btn--primary mt-4"
        >
          <ArrowPathIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          Start coding again
        </button>
      </article>
    );
  }

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <div className="flex flex-wrap items-center justify-end gap-2 rounded-card border border-dashed border-line bg-n-25 px-4 py-2">
        <span className="text-[11px] text-ink-3">Temporary navigation</span>
        <button
          type="button"
          onClick={() => navigate(`/systems/${system.id}/plan/enablers`)}
          className="btn btn--secondary btn--sm"
        >
          Open enabler readiness
        </button>
        <button
          type="button"
          onClick={() => {
            codingRunProgress.write(system.id, (current) => ({
              ...current,
              startedAt: current.startedAt || Date.now(),
            }));
            navigate(`/systems/${system.id}/build/coding`, { state: { startCoding: true } });
          }}
          className="btn btn--primary btn--sm"
        >
          Move into build section
        </button>
      </div>
      {run.done ? (
        <FinishedCoding
          run={run}
          onContinue={onContinue}
          onRequestChanges={onRequestChanges}
          onReCode={onReCode}
        />
      ) : (
        <RunningCoding step={run.step} onStop={stop} />
      )}
    </div>
  );
}