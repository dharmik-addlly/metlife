import { useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import {
  ArrowRightIcon,
  CheckCircleIcon,
  CheckIcon,
  CommandLineIcon,
  SparklesIcon,
  StopIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import { contextPackage } from "../../../data/mockData";
import Loader, { Spinner } from "../../../util/Loader";

const ICON = { strokeWidth: 1.75 };
const TICK = 620;
const JUMP_SETTLE_MS = 900;

export default function ContextPackage({
  system,
  approved = false,
  onApprove,
  onContinueToRequirements,
  onRequestChanges,
}) {
  const location = useLocation();
  const steps = contextPackage.draftSteps;
  const total = steps.length;

  const [drafting, setDrafting] = useState(
    location.state?.redraftContextPackage === true,
  );
  const [step, setStep] = useState(0);
  const [noticeOpen, setNoticeOpen] = useState(
    location.state?.redraftContextPackage === true,
  );
  const [active, setActive] = useState(contextPackage.sections[0].id);

  useEffect(() => {
    if (!drafting) return undefined;

    const timer = setInterval(() => {
      setStep((current) => Math.min(current + 1, total));
    }, TICK);

    const done = setTimeout(() => setDrafting(false), TICK * (total + 1));

    return () => {
      clearInterval(timer);
      clearTimeout(done);
    };
  }, [drafting, total]);

  const jumpTimer = useRef(null);

  const jumpTo = (id) => {
    setActive(id);

    clearTimeout(jumpTimer.current);
    jumpTimer.current = setTimeout(() => {
      jumpTimer.current = null;
    }, JUMP_SETTLE_MS);

    document
      .getElementById(`cp-${id}`)
      ?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  useEffect(() => () => clearTimeout(jumpTimer.current), []);
  useEffect(() => {
    const READING_LINE_PX = 140;

    const updateActive = () => {
      if (jumpTimer.current) return;

      const line = READING_LINE_PX;
      let seen = contextPackage.sections[0].id;

      for (const section of contextPackage.sections) {
        const node = document.getElementById(`cp-${section.id}`);

        if (node && node.getBoundingClientRect().top <= line) {
          seen = section.id;
        }
      }

      const lastSection = contextPackage.sections.at(-1);
      const lastNode = document.getElementById(`cp-${lastSection.id}`);

      if (
        lastNode &&
        lastNode.getBoundingClientRect().bottom <= window.innerHeight + 4
      ) {
        seen = lastSection.id;
      }

      setActive((current) => (current === seen ? current : seen));
    };

    updateActive();

    document.addEventListener("scroll", updateActive, {
      capture: true,
      passive: true,
    });
    window.addEventListener("resize", updateActive);

    return () => {
      document.removeEventListener("scroll", updateActive, {
        capture: true,
      });
      window.removeEventListener("resize", updateActive);
    };
  }, []);

  if (drafting) {
    return (
      <div className="mx-auto flex max-w-[1000px] flex-col gap-4">
        <Loader
          title="Drafting Context Package"
          detail="Discovery agent is synthesising approved documents, data sources, lead journeys, and assumptions into the consolidated Context Package."
          percent={(step / total) * 100}
          percentClassName="text-[15px] font-semibold text-primary"
          className="w-full"
        />

        <AgentPanel
          note={contextPackage.agentNote}
          steps={steps}
          step={step}
          onStop={() => setDrafting(false)}
        />

        {noticeOpen && <Notice onClose={() => setNoticeOpen(false)} />}
      </div>
    );
  }

  return (
    <div className="mx-auto flex max-w-[1080px] flex-col gap-4">
      {approved && (
        <section className="flex flex-wrap items-center gap-3 rounded-card border border-success-200 bg-success-50 px-4 py-3.5">
          <CheckCircleIcon
            className="h-5 w-5 shrink-0 text-success-600"
            aria-hidden="true"
            {...ICON}
          />

          <div className="min-w-0 flex-1 basis-48">
            <p className="text-[14px] leading-6 font-semibold text-ink">
              Context Package approved · {contextPackage.version} locked
            </p>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
              Requirements are unlocked for the Business Owner. Proceed to
              requirements below.
            </p>
          </div>

          <button
            type="button"
            onClick={onContinueToRequirements}
            className="btn btn--primary btn--sm shrink-0 max-sm:w-full"
          >
            Open Requirements
            <ArrowRightIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
          </button>
        </section>
      )}

      <section className="card">
        <header className="flex flex-col gap-5 border-b border-line px-6 py-5 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-ai-500"
              />
              AIAE generated document · {contextPackage.version}
            </p>

            <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              {system.name}
            </h2>
            <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
              Complete Context Package · Synthesised from{" "}
              {systemFilesCount(contextPackage)} files &amp; 9 answers
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2 lg:flex">
            <Stat
              label="Sources"
              value={contextPackage.sections[1].inputs.length}
            />
            <Stat label="Answers" value={9} />
            <Stat
              label="Status"
              value={approved ? "Approved" : contextPackage.status}
              tone={approved ? "approved" : true}
            />
          </dl>
        </header>

        <div className="grid grid-cols-1 lg:grid-cols-[260px_minmax(0,1fr)]">
          <div className="border-b border-line lg:border-b-0 lg:border-r">
            <nav
              aria-label="Package contents"
              className="px-6 py-5 lg:sticky lg:top-6"
            >
              <p className="eyebrow">Contents</p>

              <ol className="mt-3 grid list-none grid-cols-1 gap-0.5 p-0 md:grid-cols-2 md:gap-x-2 lg:grid-cols-1">
                {contextPackage.sections.map((section, index) => {
                  const isActive = section.id === active;

                  return (
                    <li key={section.id}>
                      <button
                        type="button"
                        onClick={() => jumpTo(section.id)}
                        aria-current={isActive ? "true" : undefined}
                        className={`flex w-full items-start gap-2.5 rounded-ctl px-2 py-2 text-left text-[13px] leading-5 transition-colors duration-150 ${
                          isActive
                            ? "bg-blue-25 font-semibold text-blue-800"
                            : "text-ink-2 hover:bg-n-100 hover:text-ink"
                        }`}
                      >
                        <span
                          className={`grid h-6 w-6 shrink-0 place-items-center rounded-xs text-[12px] leading-none font-semibold tabular-nums ${
                            isActive
                              ? "bg-primary text-on-solid"
                              : "bg-n-100 text-ink-2"
                          }`}
                        >
                          {index + 1}
                        </span>
                        <span className="min-w-0 flex-1">{section.title}</span>
                      </button>
                    </li>
                  );
                })}
              </ol>
            </nav>
          </div>

          <div className="min-w-0 px-4 py-5 sm:px-6">
            {contextPackage.sections.map((section, index) => (
              <Section
                key={section.id}
                index={index}
                section={section}
                approved={approved}
              />
            ))}
          </div>
        </div>

        <footer className="flex flex-col gap-3 rounded-b-card border-t border-line bg-n-25 px-6 py-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="min-w-0">
            <p className="text-[13px] leading-5 font-semibold text-ink">
              {approved ? "Approval recorded" : "Review & sign off"}
            </p>
            <p className="mt-0.5 max-w-[420px] text-[13px] leading-5 text-ink-3">
              {approved
                ? `${contextPackage.version} is locked with its sources and decisions.`
                : "Approval locks this Context Package and automatically starts the Requirements phase."}
            </p>
          </div>

          <div className="flex shrink-0 flex-col gap-2 sm:flex-row">
            {!approved && (
              <button
                type="button"
                onClick={onRequestChanges}
                className="btn btn--secondary"
              >
                <CommandLineIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
                Request changes
              </button>
            )}

            {approved ? (
              <button
                type="button"
                onClick={onContinueToRequirements}
                className="btn btn--primary"
              >
                Continue to Requirements
                <ArrowRightIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
              </button>
            ) : (
              <button
                type="button"
                onClick={onApprove}
                className="btn btn--approve"
              >
                <CheckIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
                Approve Context Package
                <ArrowRightIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
              </button>
            )}
          </div>
        </footer>
      </section>
    </div>
  );
}

/** How many documents went into the package, read from the source register. */
function systemFilesCount(pkg) {
  return (
    pkg.sections.find((section) => section.id === "sources")?.inputs.length ?? 0
  );
}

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

function Section({ index, section, approved }) {
  return (
    <section
      id={`cp-${section.id}`}
      aria-labelledby={`cp-${section.id}-title`}
      className="mt-2 scroll-mt-6 border-b border-line pb-6 last:border-b-0 last:pb-0"
    >
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="flex items-start gap-3">
          <span className="grid h-6 w-6 shrink-0 place-items-center rounded-xs bg-ai-50 text-[12px] leading-none font-semibold text-ai-700 tabular-nums">
            {String(index + 1).padStart(2, "0")}
          </span>
          <div className="min-w-0">
            <h3
              id={`cp-${section.id}-title`}
              className="text-[16px] leading-6 font-semibold text-ink"
            >
              {section.title}
            </h3>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-3">
              {section.blurb}
            </p>
          </div>
        </div>

        <span
          className="tag shrink-0"
          data-tone={approved ? "success" : "warning"}
        >
          <span
            aria-hidden="true"
            className={`h-1.5 w-1.5 rounded-full ${approved ? "bg-success-600" : "bg-warning-500"}`}
          />
          {approved ? "Approved" : contextPackage.status}
        </span>
      </div>

      <div className="mt-5 pl-0 sm:pl-9">
        {section.id === "summary" && (
          <>
            <h4 className="text-[13px] leading-5 font-semibold text-ink">
              Summary
            </h4>
            <p className="mt-1.5 text-[14px] leading-6 text-ink-2">
              {section.summary}
            </p>

            <h3 className="mt-5 text-[13px] leading-5 font-semibold text-ink">
              Key facts
            </h3>
            <ul className="mt-1.5 flex list-none flex-col gap-1.5 p-0">
              {section.keyFacts.map((fact) => (
                <li
                  key={fact}
                  className="flex gap-2 text-[14px] leading-6 text-ink-2 before:mt-2.5 before:h-1 before:w-1 before:shrink-0 before:rounded-full before:bg-n-400 before:content-['']"
                >
                  {fact}
                </li>
              ))}
            </ul>
          </>
        )}

        {section.id === "sources" && <SourceTable section={section} />}
        {section.id === "journeys" && <LeadFlow section={section} />}

        {section.id === "assumptions" && (
          <>
            <h4 className="text-[13px] leading-5 font-semibold text-ink">
              Assumptions
            </h4>
            <ul className="mt-1.5 flex list-none flex-col gap-1.5 p-0">
              {section.assumptions.map((item) => (
                <li
                  key={item}
                  className="flex gap-2 text-[14px] leading-6 text-ink-2 before:mt-2.5 before:h-1 before:w-1 before:shrink-0 before:rounded-full before:bg-n-400 before:content-['']"
                >
                  {item}
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </section>
  );
}

const SOURCE_COLUMNS = [
  { head: "Input", width: "w-[30%]" },
  { head: "Owner", width: "w-[16%]" },
  { head: "Version", width: "w-[10%]" },
  { head: "Added", width: "w-[15%]" },
  { head: "Permission", width: "w-[15%]" },
  { head: "Status", width: "w-[14%]" },
];

function SourceTable({ section }) {
  const facts = (input) => [
    ["Owner", input.owner],
    ["Version", input.version],
    ["Added", section.added],
    ["Permission", section.permission],
    ["Status", section.read],
  ];

  return (
    <>
      <h4 className="text-[13px] leading-5 font-semibold text-ink">Inputs</h4>
      <div className="@container mt-2.5">
        <table className="hidden w-full table-fixed border-collapse text-left @2xl:table">
          <thead>
            <tr className="border-b border-line">
              {SOURCE_COLUMNS.map(({ head, width }) => (
                <th
                  key={head}
                  scope="col"
                  className={`eyebrow ${width} px-2 py-2 first:pl-0 last:pr-0`}
                >
                  {head}
                </th>
              ))}
            </tr>
          </thead>

          <tbody>
            {section.inputs.map((input) => (
              <tr
                key={input.name}
                className="border-b border-line last:border-b-0"
              >
                <td
                  className="truncate px-2 py-2.5 text-[13px] leading-5 font-medium text-ink first:pl-0"
                  title={input.name}
                >
                  {input.name}
                </td>
                <td
                  className="truncate px-2 py-2.5 text-[13px] leading-5 text-ink-2"
                  title={input.owner}
                >
                  {input.owner}
                </td>
                <td className="truncate px-2 py-2.5 text-[13px] leading-5 text-ink-2 tabular-nums">
                  {input.version}
                </td>
                <td className="truncate px-2 py-2.5 text-[13px] leading-5 whitespace-nowrap text-ink-2">
                  {section.added}
                </td>
                <td className="truncate px-2 py-2.5 text-[13px] leading-5 text-ink-2">
                  {section.permission}
                </td>
                <td className="truncate px-2 py-2.5 text-[13px] leading-5 text-ink-2 last:pr-0">
                  {section.read}
                </td>
              </tr>
            ))}
          </tbody>
        </table>

        <ul className="m-0 flex list-none flex-col p-0 @2xl:hidden">
          {section.inputs.map((input) => (
            <li
              key={input.name}
              className="border-b border-line py-3 first:pt-1 last:border-b-0 last:pb-0"
            >
              <p className="text-[13px] leading-5 font-medium break-all text-ink">
                {input.name}
              </p>
              <dl className="mt-1.5 grid grid-cols-2 gap-x-4 gap-y-1 @md:grid-cols-3">
                {facts(input).map(([label, value]) => (
                  <div key={label} className="min-w-0">
                    <dt className="eyebrow">{label}</dt>
                    <dd className="m-0 truncate text-[13px] leading-5 text-ink-2">
                      {value}
                    </dd>
                  </div>
                ))}
              </dl>
            </li>
          ))}
        </ul>
      </div>
    </>
  );
}

function LeadFlow({ section }) {
  return (
    <>
      <h4 className="text-[13px] leading-5 font-semibold text-ink">
        {section.title === "Lead journey map" ? "Lead flow" : "Flow"}
      </h4>
      <p className="mt-1 text-[13px] leading-5 text-ink-2">
        <span className="font-semibold text-ink">
          {section.steps.length} steps
        </span>{" "}
        {section.stepNote}
      </p>

      <ol className="mt-4 flex list-none flex-col p-0">
        {section.steps.map((item, index) => {
          const last = index === section.steps.length - 1;

          return (
            <li key={item} className="relative flex gap-3.5 pb-3 last:pb-0">
              {!last && (
                <span
                  aria-hidden="true"
                  className="absolute top-8 left-[15px] h-[calc(100%-1.25rem)] w-px bg-line-strong"
                />
              )}

              <span className="relative z-10 grid h-8 w-8 shrink-0 place-items-center rounded-full bg-ai-500 text-[13px] leading-none font-semibold text-white tabular-nums">
                {index + 1}
              </span>

              <div className="min-w-0 flex-1 rounded-ctl border border-line px-4 py-3">
                <p className="text-[14px] leading-5 font-semibold text-ink">
                  {item}
                </p>
                <p className="mt-1.5 flex flex-wrap items-center gap-2 text-[13px] leading-5 text-ink-3">
                  <span className="rounded-xs bg-ai-50 px-1.5 py-0.5 text-[11px] leading-4 font-semibold tracking-[0.04em] text-ai-700 uppercase">
                    Rule
                  </span>
                  {section.rule}
                </p>
              </div>
            </li>
          );
        })}
      </ol>
    </>
  );
}

/** What the agent is doing, and what is left to do. */
function AgentPanel({ note, steps, step, onStop }) {
  const percent = (step / steps.length) * 100;

  return (
    <section className="card overflow-hidden">
      <header className="flex flex-wrap items-start gap-3 px-5 py-4">
        <span
          aria-hidden="true"
          className="grid h-9 w-9 shrink-0 place-items-center rounded-ctl bg-ai-50 text-ai-600"
        >
          <SparklesIcon className="h-[18px] w-[18px]" {...ICON} />
        </span>

        <div className="min-w-0 flex-[1_1_12rem]">
          <p className="text-[15px] leading-5 font-semibold text-ink">
            Discovery agent
          </p>
          <p className="mt-0.5 text-[13px] leading-5 text-ink-3">{note}</p>
        </div>

        <span className="tag shrink-0" data-tone="ai">
          <Spinner size={12} />
          AI working
        </span>
      </header>

      <div
        role="progressbar"
        aria-valuenow={Math.round(percent)}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label="Context Package drafting"
        className="h-1 w-full bg-n-100"
      >
        <div
          className="h-full bg-ai-500 transition-[width] duration-500"
          style={{ width: `${percent}%` }}
        />
      </div>

      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 px-5 pt-3.5 text-[13px] leading-5 text-ink-2">
        <Spinner size={16} />
        <span className="min-w-0 truncate">
          {steps[Math.min(step, steps.length - 1)]}
        </span>
        <span className="text-ink-3">
          · {Math.min(step + 1, steps.length)} of {steps.length}
        </span>
      </div>

      <div className="flex items-center justify-between gap-3 px-5 py-3">
        <span className="text-[12px] leading-4 text-ink-3">
          Started just now
        </span>
        <button
          type="button"
          onClick={onStop}
          className="btn btn--ghost h-8 px-2 text-[13px]"
        >
          <StopIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          Stop
        </button>
      </div>

      <ul className="m-0 flex list-none flex-col gap-0.5 border-t border-line px-5 py-4 p-0">
        {steps.map((item, index) => {
          const done = index < step;
          const current = index === step;

          return (
            <li key={item} className="flex items-center gap-2.5 py-0.5">
              {done ? (
                <CheckIcon
                  className="h-4 w-4 shrink-0 text-success-600"
                  aria-label="Done"
                  {...ICON}
                />
              ) : current ? (
                <Spinner size={16} />
              ) : (
                <span
                  aria-hidden="true"
                  className="h-4 w-4 shrink-0 rounded-full border border-line-strong"
                />
              )}

              <span
                className={`text-[13px] leading-5 ${
                  current
                    ? "font-semibold text-ai-700"
                    : done
                      ? "text-ink-2"
                      : "text-ink-3"
                }`}
              >
                {item}
              </span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function Notice({ onClose }) {
  return (
    <aside className="fixed right-4 bottom-4 z-[60] w-[300px] rounded-card border border-line bg-surface p-4 shadow-lg">
      <div className="flex items-start gap-2.5">
        <SparklesIcon
          className="mt-0.5 h-4 w-4 shrink-0 text-ai-600"
          aria-hidden="true"
          {...ICON}
        />

        <div className="min-w-0 flex-1">
          <p className="text-[13px] leading-5 font-semibold text-ink">
            Drafting Context Package
          </p>
          <p className="mt-0.5 text-[12px] leading-4 text-ink-3">
            Discovery agent is assembling the executive documents from your
            sources and understanding.
          </p>
        </div>

        <button
          type="button"
          onClick={onClose}
          aria-label="Dismiss"
          className="-mt-1 -mr-1 shrink-0 text-ink-3 transition-colors duration-150 hover:text-ink"
        >
          <XMarkIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
        </button>
      </div>
    </aside>
  );
}
