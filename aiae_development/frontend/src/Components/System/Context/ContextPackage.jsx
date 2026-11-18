import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  ArrowRightIcon,
  CheckCircleIcon,
  CheckIcon,
  ChatBubbleLeftEllipsisIcon,
  CommandLineIcon,
  DocumentIcon,
  SparklesIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import {
  clarificationQuestions,
  contextGate,
  contextPackage,
  currentUser,
  directoryUsers,
  outOfScope,
  understanding,
} from "../../../data/mockData";
import Dialog from "../../../util/Dialog";
import Dropdown from "../../../util/Dropdown";
import Loader from "../../../util/Loader";
import { istStamp } from "../Requirement/repositoryProgress";
import {
  contextProgress,
  answerChoice,
  answerLabel,
  isAnswerComplete,
  NOT_SURE,
  SKIP_ANSWER,
} from "./contextProgress";
import { collectItems, isRecorded, personName } from "./pendingItems";

const ICON = { strokeWidth: 1.75 };
const TICK = 620;
const JUMP_SETTLE_MS = 900;

/** Every question AIAE asked, one row each. */
const registerRows = (answers) =>
  clarificationQuestions.map((item) => {
    const answer = answers[item.id];
    const choice = answerChoice(answer);
    const state = !isAnswerComplete(answer)
      ? "open"
      : choice === NOT_SURE || choice === SKIP_ANSWER
        ? "skipped"
        : "answered";

    return {
      id: item.id,
      label: item.question,
      item,
      answer,
      state,
      decision:
        state === "answered"
          ? `Recorded as: ${answerLabel(answer)}`
          : state === "skipped"
            ? `Recorded as: ${answerLabel(answer)}. AIAE carries an assumption and lists it as an open question.`
            : "Not answered yet.",
      impact: state === "skipped" ? (item.ifSkipped ?? item.reason) : item.reason,
    };
  });

const nameOf = (personId) =>
  directoryUsers.find((user) => user.id === personId)?.name ?? "Not named";

export default function ContextPackage({
  system,
  answers = {},
  approved = false,
  onApprove,
  onContinueToRequirements,
  onRequestChanges,
}) {
  const location = useLocation();
  const navigate = useNavigate();
  const { version, signoffs, changes, pending } = contextProgress.use(system.id);
  const register = registerRows(answers);
  /* The same open items the Understanding page lists, with whoever owns them. */
  const { unknowns, decisions } = collectItems(understanding.topics, answers);
  const openItems = [...unknowns, ...decisions];
  const unowned = openItems.filter((item) => !isRecorded(pending[item.id])).length;
  const assumptionCount =
    contextPackage.sections.find((section) => section.id === "assumptions")
      ?.assumptions.length ?? 0;
  const recordedAnswers = Object.values(answers).filter(isAnswerComplete).length;
  const [changeOpen, setChangeOpen] = useState(false);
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

  /* A material change to a source makes a new version: the package is drafted
     again and the gate has to be signed again. */
  const recordSourceChange = (change) => {
    contextProgress.write(system.id, (current) => ({
      ...current,
      version: current.version + 1,
      approved: false,
      signoffs: [],
      changes: [
        ...current.changes,
        { version: current.version + 1, ...change, at: istStamp() },
      ],
    }));
    setChangeOpen(false);
    setStep(0);
    setNoticeOpen(true);
    setDrafting(true);
  };

  const sign = (signerId) => {
    const next = signoffs.includes(signerId) ? signoffs : [...signoffs, signerId];

    contextProgress.write(system.id, (current) => ({ ...current, signoffs: next }));
    if (contextGate.signers.every((signer) => next.includes(signer.id))) onApprove?.();
  };

  if (drafting) {
    return (
      <div className="flex flex-col items-center gap-4">
        <Loader
          title="Drafting Context Package"
          subtitle="Consolidating source-linked facts, recorded decisions and lead journeys into the Context Package."
          lines={steps}
          current={step}
          agent={{
            title: "Discovery agent",
            icon: SparklesIcon,
            desc: contextPackage.agentNote,
          }}
          onStop={() => setDrafting(false)}
        />

        {noticeOpen && <Notice onClose={() => setNoticeOpen(false)} />}
      </div>
    );
  }

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      {approved && (
        <section className="flex flex-wrap items-center gap-3 rounded-card border border-success-200 bg-success-50 px-4 py-3.5">
          <CheckCircleIcon
            className="h-5 w-5 shrink-0 text-success-600"
            aria-hidden="true"
            {...ICON}
          />

          <div className="min-w-0 flex-1 basis-48">
            <p className="text-[14px] leading-6 font-semibold text-ink">
              Context Package approved · Version {version} locked
            </p>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
              Signed by{" "}
              {contextGate.signers
                .map((signer) => `${nameOf(signer.personId)} (${signer.role})`)
                .join(" and ")}
              . Open items stay open and are tracked from here.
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

      {changes.length > 0 && <VersionBanner version={version} changes={changes} />}

      <section className="card">
        <header className="flex flex-col gap-5 border-b border-line px-6 py-5 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-ai-500"
              />
              AIAE generated document · Version {version}
            </p>

            <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              {system.name}
            </h2>
            <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
              Complete Context Package · Synthesised from{" "}
              {systemFilesCount(contextPackage)} files &amp;{" "}
              {recordedAnswers} answers
            </p>
          </div>

          <div className="flex shrink-0 flex-col gap-2">
          <dl className="grid shrink-0 grid-cols-2 gap-2 lg:flex">
            <Stat
              label="Sources"
              value={sourceInputs(contextPackage).length}
            />
            <Stat label="Answers" value={recordedAnswers} />
            <Stat label="Open items" value={openItems.length} />
          </dl>
          <button
            type="button"
            onClick={() => setChangeOpen(true)}
            className="btn btn--secondary btn--sm self-end"
          >
            A source changed
          </button>
          </div>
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
                        {section.id === "open" && openItems.length > 0 && (
                          <span
                            className="tag shrink-0"
                            data-tone="warning"
                            title={`${openItems.length} open items`}
                          >
                            {openItems.length}
                          </span>
                        )}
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
                register={register}
                openItems={openItems}
                pending={pending}
                onRecord={() =>
                  navigate(`/systems/${system.id}/context/understanding`, {
                    state: { focus: "pending" },
                  })
                }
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
                ? `Version ${version} is locked with its sources and decisions.`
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

            {approved && (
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
            )}
          </div>
        </footer>

        {!approved && (
          <GateSignoff
            signoffs={signoffs}
            onSign={sign}
            assumptions={assumptionCount}
            openCount={openItems.length}
            unowned={unowned}
          />
        )}
      </section>

      {changeOpen && (
        <SourceChangeDialog
          onClose={() => setChangeOpen(false)}
          onConfirm={recordSourceChange}
        />
      )}
    </div>
  );
}

/** How many documents went into the package, read from the source register. */
function sourceInputs(pkg) {
  return pkg.sections.find((section) => section.id === "sources")?.inputs ?? [];
}

function systemFilesCount(pkg) {
  return sourceInputs(pkg).length;
}

/** The gate question and the named people who answer it. */
function GateSignoff({ signoffs, onSign, assumptions, openCount, unowned }) {
  return (
    <div className="border-t border-line px-6 py-4">
      <p className="text-[13px] leading-5 font-semibold text-ink">
        {contextGate.question}
      </p>
      <p className="mt-0.5 text-[12px] leading-4 text-ink-3">
        Both named owners record their approval. Approving locks this package and
        starts Requirements.
      </p>

      <div className="mt-3 rounded-ctl border border-line bg-n-25 px-3 py-2.5">
        <p className="eyebrow">What your approval covers</p>
        <ul className="m-0 mt-1.5 flex list-none flex-col gap-1 p-0 text-[13px] leading-5 text-ink-2">
          <li>
            Every supported statement is locked with its sources in this version.
          </li>
          <li>
            {assumptions} assumptions stay marked as assumptions. They are not
            approved policy.
          </li>
          <li>
            {openCount === 0
              ? "There are no open items."
              : `${openCount} open items stay open. Approval does not resolve them.`}
          </li>
        </ul>
        {unowned > 0 && (
          <p className="mt-2 flex items-start gap-1.5 text-[12px] leading-[18px] text-warning-700">
            <span
              aria-hidden="true"
              className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-warning-500"
            />
            {unowned} of {openCount} open items have no owner or next action yet.
            You can still approve, but they will stay unowned.
          </p>
        )}
      </div>

      <ul className="m-0 mt-3 grid list-none grid-cols-1 gap-2 p-0 sm:grid-cols-2">
        {contextGate.signers.map((signer) => {
          const signed = signoffs.includes(signer.id);

          return (
            <li
              key={signer.id}
              className="flex items-center justify-between gap-3 rounded-ctl border border-line px-3 py-2.5"
            >
              <span className="min-w-0">
                <span className="block text-[13px] leading-5 font-semibold text-ink">
                  {signer.role}
                </span>
                <span className="block truncate text-[12px] leading-4 text-ink-3">
                  {nameOf(signer.personId)} · {signer.note}
                </span>
              </span>

              {signed ? (
                <span className="tag shrink-0" data-tone="success">
                  Approved
                </span>
              ) : (
                <button
                  type="button"
                  onClick={() => onSign(signer.id)}
                  className="btn btn--approve btn--sm shrink-0"
                >
                  <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                  Approve
                </button>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/** Version 2 and later: what changed, so the owners know what to re-read. */
function VersionBanner({ version, changes }) {
  const latest = changes[changes.length - 1];

  return (
    <section
      role="status"
      className="rounded-card border border-warning-200 bg-warning-50 px-4 py-3.5"
    >
      <p className="text-[14px] leading-6 font-semibold text-ink">
        Version {version} — source changed
      </p>
      <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
        {latest.source}: {latest.from} → {latest.to}
        {latest.reason ? ` · ${latest.reason}` : ""} · {latest.at}. The package
        was drafted again and needs approval again.
      </p>

      <table className="mt-3 w-full border-collapse text-left text-[13px] leading-5">
        <thead>
          <tr className="border-b border-warning-200">
            <th className="eyebrow py-1.5 pr-3 font-medium">Section</th>
            <th className="eyebrow py-1.5 font-medium">What to check</th>
          </tr>
        </thead>
        <tbody>
          {[
            ["Source register", `${latest.source} is now ${latest.to}`],
            ["Objective and scope basis", "Confirm scope and exclusions still hold"],
            ["Documented rules and decisions", "Re-check affected decisions and safeguards"],
          ].map(([section, check]) => (
            <tr key={section} className="border-b border-warning-200 last:border-b-0">
              <td className="py-1.5 pr-3 font-medium text-ink">{section}</td>
              <td className="py-1.5 text-ink-2">{check}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {changes.length > 1 && (
        <p className="mt-3 text-[12px] leading-4 text-ink-3">
          History:{" "}
          {changes.map((change) => `Version ${change.version} (${change.source} ${change.to})`).join(" · ")}
        </p>
      )}
    </section>
  );
}

/** Tell AIAE a source changed in a way that matters. */
function SourceChangeDialog({ onClose, onConfirm }) {
  const inputs = sourceInputs(contextPackage);
  const [source, setSource] = useState(inputs[0].name);
  const [to, setTo] = useState("");
  const [reason, setReason] = useState("");
  const from = inputs.find((input) => input.name === source)?.version;

  return (
    <Dialog
      title="A source changed"
      description="A material change makes a new Context Package version. AIAE drafts it again and both owners approve it again."
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn btn--secondary" onClick={onClose}>
            Cancel
          </button>
          <button
            type="submit"
            form="source-change-form"
            className="btn btn--primary"
          >
            Create new version
          </button>
        </>
      }
    >
      <form
        id="source-change-form"
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (to.trim()) onConfirm({ source, from, to: to.trim(), reason: reason.trim() });
        }}
      >
        <div>
          <label htmlFor="change-source" className="label">Source</label>
          <Dropdown
            id="change-source"
            field
            full
            ariaLabel="Source"
            selected={source}
            label={source ? `${source} (${from})` : "Choose a source"}
            items={inputs.map((input) => ({
              id: input.name,
              label: `${input.name} (${input.version})`,
              onSelect: () => setSource(input.name),
            }))}
          />
        </div>

        <div>
          <label htmlFor="change-to" className="label">New version</label>
          <input
            id="change-to"
            required
            className="field mt-1.5"
            value={to}
            onChange={(event) => setTo(event.target.value)}
            placeholder={`For example ${from}.1`}
          />
        </div>

        <div>
          <label htmlFor="change-reason" className="label">
            What changed <span className="font-normal text-ink-3">(optional)</span>
          </label>
          <input
            id="change-reason"
            className="field mt-1.5"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </div>
      </form>
    </Dialog>
  );
}

function ClarificationRegister({ register }) {
  const TONE = { answered: "success", skipped: "warning", open: "danger" };
  const LABEL = { answered: "Answered", skipped: "Skipped", open: "Open" };

  return (
    <ul className="m-0 flex list-none flex-col p-0">
      {register.map((row) => (
        <li
          key={row.id}
          className="border-b border-line py-3 first:pt-0 last:border-b-0 last:pb-0"
        >
          <div className="flex flex-wrap items-start justify-between gap-2">
            <p className="min-w-0 flex-1 basis-64 text-[13px] leading-5 font-medium text-ink">
              {row.label}
            </p>
            <span className="tag shrink-0" data-tone={TONE[row.state]}>
              {LABEL[row.state]}
            </span>
          </div>
          <dl className="mt-1.5 grid grid-cols-1 gap-x-4 gap-y-1 sm:grid-cols-[110px_minmax(0,1fr)]">
            <dt className="eyebrow">Decision</dt>
            <dd className="m-0 text-[13px] leading-5 text-ink-2">{row.decision}</dd>
            <dt className="eyebrow">Impact</dt>
            <dd className="m-0 text-[13px] leading-5 text-ink-2">{row.impact}</dd>
            <dt className="eyebrow">Recorded by</dt>
            <dd className="m-0 text-[13px] leading-5 text-ink-2">
              {row.state === "open" ? "—" : currentUser.name}
            </dd>
          </dl>
        </li>
      ))}
    </ul>
  );
}

/** The scope basis AIAE wrote down, so the BRD has a baseline to cite. */
function ScopeBasis({ section }) {
  const list = (title, items) => (
    <>
      <h4 className="mt-5 text-[13px] leading-5 font-semibold text-ink">{title}</h4>
      <StatementList items={items} className="mt-1.5" />
    </>
  );

  return (
    <>
      <h4 className="text-[13px] leading-5 font-semibold text-ink">Objective</h4>
      <p className="mt-1.5 text-[14px] leading-6 text-ink-2">{section.objective}</p>

      <h4 className="mt-5 text-[13px] leading-5 font-semibold text-ink">Scope basis</h4>
      <p className="mt-1.5 text-[14px] leading-6 text-ink-2">{section.scopeBasis}</p>

      {list("Exclusions", outOfScope)}
      {list("Constraints", section.constraints)}
      {list("Success measures", section.successMeasures)}
    </>
  );
}

/** Where a statement came from: a document, or the owner's own answer. */
function SourceChips({ sources = [] }) {
  if (sources.length === 0) return null;

  return (
    <span className="flex flex-wrap items-center gap-1.5">
      {sources.map((source) => {
        const answer = source.startsWith("Conversation answer");
        const Icon = answer ? ChatBubbleLeftEllipsisIcon : DocumentIcon;

        return (
          <span
            key={source}
            className="inline-flex max-w-[280px] items-center gap-1 rounded-full border border-line bg-n-25 py-0.5 pr-2 pl-1.5 text-[12px] leading-4 text-ink-3"
            title={source}
          >
            <Icon className="h-3 w-3 shrink-0" aria-hidden="true" {...ICON} />
            <span className="min-w-0 truncate">{source}</span>
          </span>
        );
      })}
    </span>
  );
}

/** Statements the package makes, each with the evidence behind it. */
function StatementList({ items, kind = null, className = "" }) {
  return (
    <ul className={`m-0 flex list-none flex-col gap-2.5 p-0 ${className}`}>
      {items.map((item) => {
        const statement = typeof item === "string" ? { text: item } : item;

        return (
          <li
            key={statement.text}
            className="flex gap-2 before:mt-2.5 before:h-1 before:w-1 before:shrink-0 before:rounded-full before:bg-n-400 before:content-['']"
          >
            <span className="flex min-w-0 flex-col gap-1">
              <span className="text-[14px] leading-6 text-ink-2">
                {kind && (
                  <span className="tag mr-2 align-middle" data-tone="warning">
                    {kind}
                  </span>
                )}
                {statement.text}
              </span>
              <SourceChips sources={statement.sources} />
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/** What is still unknown or undecided, and who is handling each one. */
function OpenItems({ items, pending, onRecord }) {
  if (items.length === 0) {
    return (
      <p className="text-[14px] leading-6 text-ink-2">
        No open items. Every question was answered and no gaps were found.
      </p>
    );
  }

  return (
    <>
      <ul className="m-0 flex list-none flex-col gap-2.5 p-0">
        {items.map((item) => {
          const record = pending[item.id];
          const done = isRecorded(record);
          const owner = personName(record?.ownerId);

          return (
            <li
              key={item.id}
              className="rounded-ctl border border-line bg-surface px-4 py-3"
            >
              <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-1.5">
                <p className="flex min-w-0 flex-1 basis-64 flex-wrap items-center gap-x-2 gap-y-1">
                  <span
                    className="tag shrink-0"
                    data-tone={item.label === "Gap" ? "warning" : "info"}
                  >
                    {item.label === "Skip" ? "Skipped" : item.label}
                  </span>
                  <span className="text-[14px] leading-5 font-semibold text-ink">
                    {item.title}
                  </span>
                </p>
                {done ? (
                  <span className="tag shrink-0" data-tone="success">
                    Owned
                  </span>
                ) : (
                  <span className="tag shrink-0" data-tone="warning">
                    No owner yet
                  </span>
                )}
              </div>

              {item.text && (
                <p className="mt-1 text-[13px] leading-5 text-ink-3">{item.text}</p>
              )}

              <div className="mt-2 flex flex-wrap items-center justify-between gap-x-4 gap-y-1.5">
                <SourceChips sources={item.sources} />
                {done ? (
                  <p className="text-[12px] leading-5 text-ink-2">
                    <span className="font-semibold text-ink">{owner}</span> · Next:{" "}
                    {record.action}
                    {record.priority ? ` · ${record.priority} priority` : ""}
                    {record.treatment ? ` · ${record.treatment}` : ""}
                  </p>
                ) : (
                  <button
                    type="button"
                    onClick={onRecord}
                    className="rounded-ctl text-[12px] leading-5 font-medium text-blue-700 underline-offset-2 hover:text-blue-800 hover:underline"
                  >
                    Record an owner on Understanding
                  </button>
                )}
              </div>
            </li>
          );
        })}
      </ul>
      <p className="mt-3 text-[12px] leading-5 text-ink-3">
        Approving this package does not resolve these items. They stay open until
        someone answers or decides them.
      </p>
    </>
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

function Section({ index, section, register, openItems, pending, onRecord }) {
  return (
    <section
      id={`cp-${section.id}`}
      aria-labelledby={`cp-${section.id}-title`}
      className="mt-2 scroll-mt-6 border-b border-line pb-6 last:border-b-0 last:pb-0"
    >
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="flex items-start gap-3">
          <span className="grid h-6 w-6 shrink-0 place-items-center rounded-xs bg-blue-50 text-[12px] leading-none font-semibold text-blue-700 tabular-nums">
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


      </div>

      <div className="mt-5 pl-0 sm:pl-9">
        {section.id === "scope" && <ScopeBasis section={section} />}
        {section.id === "register" && <ClarificationRegister register={register} />}
        {section.id === "open" && (
          <OpenItems items={openItems} pending={pending} onRecord={onRecord} />
        )}
        {section.id === "sources" && <SourceTable section={section} />}
        {section.id === "journeys" && <LeadFlow section={section} />}

        {section.id === "assumptions" && (
          <StatementList items={section.assumptions} kind="Assumption" />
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

              <span className="relative z-10 grid h-8 w-8 shrink-0 place-items-center rounded-full bg-primary text-[13px] leading-none font-semibold text-on-solid tabular-nums">
                {index + 1}
              </span>

              <div className="min-w-0 flex-1 rounded-ctl border border-line px-4 py-3">
                <p className="text-[14px] leading-5 font-semibold text-ink">
                  {item}
                </p>
                <p className="mt-1.5 flex flex-wrap items-center gap-2 text-[13px] leading-5 text-ink-3">
                  <span className="rounded-xs bg-blue-50 px-1.5 py-0.5 text-[11px] leading-4 font-semibold tracking-[0.04em] text-blue-700 uppercase">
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
