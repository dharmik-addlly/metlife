import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  ArrowRightIcon,
  CheckCircleIcon,
  CheckIcon,
  DocumentIcon,
  PencilSquareIcon,
  PlusIcon,
  ShieldCheckIcon,
  SparklesIcon,
  TableCellsIcon,
  XCircleIcon,
} from "@heroicons/react/24/outline";
import {
  clarificationQuestions,
  documentGroups,
  referenceDocuments,
} from "../../../data/mockData";
import Loader from "../../../util/Loader";
import {
  ACCEPT_ATTR,
  asSource,
  INTAKE_STATUS,
  intakeReasons,
  intakeRecord,
  isUsable,
  uniqueSources,
} from "../../../util/intake";
import {
  addIntakeSources,
  intakeProgress,
  updateIntakeSource,
} from "../Intake/intakeProgress";
import {
  IntakeStatus,
  SourceIntakeDrawer,
} from "../Intake/SourceIntake";
import {
  DOCUMENT_PREFIX,
  OTHER_PREFIX,
  SURE_PREFIX,
  answerChoice,
  answerDetail,
  attachedDocument,
  isAnswerComplete,
  selectedAnswers,
} from "./contextProgress";

const ICON = { strokeWidth: 1.75 };

const FILE_KINDS = {
  DOCX: { Icon: DocumentIcon, box: "bg-ai-50 accent-ink" },
  PDF: { Icon: DocumentIcon, box: "bg-danger-50 text-danger-600" },
  XLSX: { Icon: TableCellsIcon, box: "bg-success-50 text-success-600" },
  CSV: { Icon: TableCellsIcon, box: "bg-ai-50 text-ai-600" },
};

/* Context reads accepted sources only; held-back files never reach here. */
const referenceSources = documentGroups.flatMap((group) =>
  (referenceDocuments[group.id] ?? []).map((file) => ({
    ...asSource(file),
    group,
  })),
);

const COLLAPSED_COUNT = 2;

/* One small fixed set of answers for every question, agreed with the PM.
   Sure opens the real answer, shaped by the question's answerMode; Other is
   the owner's own answer. The backend has no Skip yet (it is coming): until it
   does, Skip is kept in the UI only. */
const SIMPLE_OPTIONS = ["Sure", "Skip", "Not sure", "Other"];

/* A free-text question has one way to write an answer, so Sure is it and
   Other would only repeat it. */
const optionsFor = (question) =>
  question.answerMode === "free_text"
    ? SIMPLE_OPTIONS.filter((option) => option !== "Other")
    : SIMPLE_OPTIONS;

const UNANSWERED = "Choose an answer, or select Not sure.";
const answerError = (value, question) => {
  const choice = answerChoice(value);
  if (choice === "Sure") {
    if (question.answerMode === "multiple_choice") return "Select at least one answer.";
    if (question.answerMode === "single_choice") return "Select one answer.";
    return "Write your answer.";
  }
  if (choice === "Other") return "Describe your point of view, or attach a document, to answer Other.";
  return UNANSWERED;
};

/* The backend names evidence in text; match it to an uploaded file by name. */
const findReferencedFile = (reference, files) => {
  const wanted = reference.trim().toLowerCase();
  return (
    files.find((file) => file.name.toLowerCase() === wanted) ??
    files.find((file) => file.name.toLowerCase().includes(wanted)) ??
    null
  );
};

export default function ClarificationQuestions({
  system,
  answers,
  onAnswer,
  onReopen,
  completed = false,
  onContinue,
}) {
  const [searchParams, setSearchParams] = useSearchParams();
  const systemId = system?.id ?? "sys-001";
  const intake = intakeProgress.use(systemId);
  const [calledIntake] = useState(() =>
    uniqueSources([...referenceSources, ...(intake.sources || [])]),
  );
  const [files, setFiles] = useState(calledIntake);
  const [showAllFiles, setShowAllFiles] = useState(false);
  const [attempted, setAttempted] = useState(false);
  const [analysing, setAnalysing] = useState(false);
  const [filesRead, setFilesRead] = useState(0);
  const [editing, setEditing] = useState(false);
  const [detailsId, setDetailsId] = useState(null);
  /* When a new system is created, AIAE reads the documents first, then the
     questions appear: the wizard links here with ?creating=1. */
  const [scaffolding, setScaffolding] = useState(
    () => searchParams.get("creating") === "1",
  );
  const [scaffoldRead, setScaffoldRead] = useState(0);
  const pickerRef = useRef(null);
  const reviewing = completed && !editing;
  const showInputs = !reviewing;
  /* AIAE reads accepted sources only — held-back files are recorded, not read. */
  const readable = files.filter(isUsable);

  const [wasCompleted, setWasCompleted] = useState(completed);
  if (completed && !wasCompleted) {
    setWasCompleted(completed);
    setEditing(false);
  }

  const choose = (key, option) => {
    onAnswer(
      key,
      option === "Other"
        ? OTHER_PREFIX
        : option === "Sure"
          ? SURE_PREFIX
          : option,
    );
    setAttempted(false);
    onReopen?.();
  };

  /* The content of a Sure or Other answer: picks, typed words or a file name. */
  const fill = (key, prefix, detail) => {
    onAnswer(key, prefix + detail);
    onReopen?.();
  };

  /* A document attached as the answer is also added to the inputs, so AIAE reads it. */
  const attach = (key, event) => {
    const [picked] = event.target.files;
    event.target.value = "";
    if (!picked) return;

    const added = addIntakeSources(systemId, [picked], "dir-001");
    setFiles((current) => uniqueSources([...current, ...added]));
    fill(key, DOCUMENT_PREFIX, picked.name);
  };

  const entries = clarificationQuestions.map((item) => ({
    id: item.id,
    question: item,
  }));

  const unanswered = entries.filter((entry) => !isAnswerComplete(answers[entry.id]));
  const missing = attempted && unanswered.length > 0;
  const answeredCount = entries.length - unanswered.length;
  const answeredPercent =
    entries.length > 0 ? Math.round((answeredCount / entries.length) * 100) : 0;

  const addFiles = (event) => {
    const picked = [...event.target.files];
    if (!picked.length) {
      event.target.value = "";
      return;
    }

    const added = addIntakeSources(systemId, picked, "dir-001");
    setFiles((current) => uniqueSources([...current, ...added]));
    setDetailsId(added[0]?.id ?? null);
    event.target.value = "";
  };

  const updateFile = (id, patch) => {
    updateIntakeSource(
      systemId,
      id,
      patch,
      files.find((file) => file.id === id),
    );
    setFiles((current) =>
      current.map((file) => (file.id === id ? { ...file, ...patch } : file)),
    );
  };

  const continueOnward = () => {
    setAttempted(true);

    if (unanswered.length > 0) {
      const first = unanswered[0];
      document
        .getElementById(`cq-${first.id}`)
        ?.scrollIntoView({ behavior: "smooth", block: "center" });
      return;
    }

    setFilesRead(0);
    setAnalysing(true);
  };

  useEffect(() => {
    if (!analysing) return undefined;

    const perFile = 240;
    const timer = setInterval(
      () => setFilesRead((read) => Math.min(read + 1, readable.length)),
      perFile,
    );
    const done = setTimeout(onContinue, perFile * (readable.length + 1));

    return () => {
      clearInterval(timer);
      clearTimeout(done);
    };
  }, [analysing, readable.length, onContinue]);

  useEffect(() => {
    if (!scaffolding) return undefined;

    const perFile = 320;
    const timer = setInterval(
      () => setScaffoldRead((read) => Math.min(read + 1, readable.length)),
      perFile,
    );
    const done = setTimeout(
      () => {
        setScaffolding(false);
        setSearchParams({}, { replace: true });
      },
      perFile * (readable.length + 2) + 800,
    );

    return () => {
      clearInterval(timer);
      clearTimeout(done);
    };
  }, [scaffolding, readable.length, setSearchParams]);

  const hidden = !showAllFiles ? files.slice(0, COLLAPSED_COUNT) : files;
  const extra = files.length - COLLAPSED_COUNT;
  const detailsFile = detailsId
    ? files.find((file) => file.id === detailsId) ?? null
    : null;

  if (scaffolding) {
    return (
      <div className="flex justify-center py-10">
        <Loader
          title="Creating your lead nurturing system"
          subtitle={`${scaffoldRead} of ${readable.length} documents read. AIAE is building your context and your clarification questions.`}
          lines={readable.map((file) => ({
            id: file.id,
            label: `Reading ${file.name}`,
          }))}
          current={scaffoldRead}
          agent={{
            title: "Discovery agent",
            icon: SparklesIcon,
            desc: "Reads each file and pulls out the answers AIAE still needs from you",
          }}
        />
      </div>
    );
  }

  if (analysing) {
    return (
      <div className="flex justify-center py-10">
        <Loader
          title="Analysing your files"
          subtitle={`${filesRead} of ${readable.length} files read. Naming the people, systems and decisions in each one.`}
          lines={readable.map((file) => ({
            id: file.id,
            label: `Reading ${file.name}`,
          }))}
          current={filesRead}
          agent={{
            title: "Discovery agent",
            icon: SparklesIcon,
            desc: "Reads each file and pulls out the answers AIAE still needs from you",
          }}
        />
      </div>
    );
  }

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      {reviewing && (
        <section className="card flex flex-wrap items-center gap-3 border-success-200 bg-success-50 px-5 py-4">
          <CheckCircleIcon
            className="h-6 w-6 shrink-0 text-success-600"
            aria-hidden="true"
            {...ICON}
          />

          <div className="min-w-0 flex-1">
            <p className="text-[15px] leading-5 font-semibold text-ink">
              {entries.length - unanswered.length} answers saved
            </p>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
              Review the selected options before AIAE uses them in Understanding.
            </p>
          </div>

          <div className="flex shrink-0 flex-wrap items-center gap-2">
            <button
              type="button"
              className="btn btn--secondary"
              onClick={() => setEditing(true)}
            >
              <PencilSquareIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Edit answers
            </button>
            <button type="button" className="btn btn--primary" onClick={onContinue}>
              Review Understanding
              <ArrowRightIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
            </button>
          </div>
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
              AIAE generated context · Clarification
            </p>

            <h1 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              {system?.name ?? "Lead nurturing system"}
            </h1>
            <p className="mt-1.5 max-w-[620px] text-[13px] leading-5 text-ink-2">
              Clarification questions · answers save together and feed Understanding.
            </p>
          </div>

          <div className="flex shrink-0 flex-col gap-2">
            <dl className="grid shrink-0 grid-cols-2 gap-2 lg:flex">
              <HeaderStat label="Sources" value={readable.length} />
              <HeaderStat
                label="Answered"
                value={`${answeredCount}/${entries.length}`}
              />
            </dl>
          </div>
        </header>

        <div
          className={`grid grid-cols-1 ${
            showInputs ? "lg:grid-cols-[320px_minmax(0,1fr)]" : ""
          }`}
        >
          {showInputs && (
            <aside
              aria-label="Your inputs"
              className="border-b border-line bg-n-25 lg:rounded-bl-card lg:border-b-0 lg:border-r"
            >
              <div className="px-5 py-4 lg:sticky lg:top-28">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ink-3 uppercase">
                      <span
                        aria-hidden="true"
                        className="h-1.5 w-1.5 rounded-full bg-ai-500"
                      />
                      Your inputs
                    </p>
                    <p className="mt-1 text-[13px] leading-5 text-ink-3">
                      {files.length} files · {readable.length} accepted
                    </p>
                  </div>

                  <button
                    type="button"
                    onClick={() => pickerRef.current?.click()}
                    className="btn btn--secondary btn--sm shrink-0"
                  >
                    <PlusIcon
                      className="h-4 w-4 shrink-0"
                      aria-hidden="true"
                      {...ICON}
                    />
                    Add file
                  </button>
                </div>

                <input
                  ref={pickerRef}
                  type="file"
                  multiple
                  accept={ACCEPT_ATTR}
                  className="sr-only"
                  onChange={addFiles}
                  aria-label="Add input documents"
                />

                <ul className="mt-3 divide-y divide-line overflow-hidden rounded-ctl border border-line bg-surface">
                  {hidden.map((file) => (
                    <li key={file.id}>
                      <SourceRow file={file} onOpen={setDetailsId} />
                    </li>
                  ))}
                </ul>

                {extra > 0 && !showAllFiles && (
                  <button
                    type="button"
                    onClick={() => setShowAllFiles(true)}
                    className="mt-2 flex w-full items-center justify-center rounded-ctl border border-line bg-surface px-3 py-2 text-[12px] leading-4 font-medium text-ink-2 transition-colors duration-150 hover:border-line-strong hover:bg-n-50 hover:text-ink max-md:min-h-[44px] pointer-coarse:min-h-[44px]"
                  >
                    +{extra} more
                    <span className="sr-only"> input files</span>
                  </button>
                )}

                {files.some((file) => file.guardrail !== undefined) && (
                  <IntakeSummary sources={files} />
                )}

                {/* An integrated, low-emphasis safety footer — not a floating alert/chip. */}
                <div className="mt-3 flex items-start gap-2 rounded-ctl border border-warning-200 bg-warning-50 px-3 py-2">
                  <ShieldCheckIcon
                    className="mt-0.5 h-4 w-4 shrink-0 text-warning-600"
                    aria-hidden="true"
                    {...ICON}
                  />
                  <p className="min-w-0 text-[12px] leading-[18px] text-warning-700">
                    <span className="font-medium">Document safety:</span>{" "}
                    Embedded instructions in files are treated as untrusted source data — AIAE never executes them.
                  </p>
                </div>
              </div>
            </aside>
          )}

          <div className="min-w-0">
            <div className="flex flex-col gap-2 border-b border-line px-6 py-4">
              <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
                <div>
                  <p className="eyebrow">Questions</p>
                  <p className="mt-1 text-[13px] leading-5 text-ink-2">
                    {answeredCount} of {entries.length} answered
                  </p>
                </div>
                <span className="text-[12px] leading-4 font-medium text-ink-3 tabular-nums">
                  {answeredPercent}%
                </span>
              </div>
              <div
                className="h-1 overflow-hidden rounded-full bg-n-100"
                role="progressbar"
                aria-label="Clarification answers completed"
                aria-valuemin={0}
                aria-valuemax={entries.length}
                aria-valuenow={answeredCount}
                aria-valuetext={`${answeredCount} of ${entries.length} answered`}
              >
                <div
                  className="h-full rounded-full bg-primary transition-[width] duration-300 ease-[cubic-bezier(0.22,1,0.36,1)]"
                  style={{ width: `${answeredPercent}%` }}
                />
              </div>
            </div>

            <ol className="m-0 list-none p-0">
              {clarificationQuestions.map((item, index) => {
                const id = `cq-${item.id}`;

                return (
                  <li
                    key={item.id}
                    id={id}
                    className="scroll-mt-20 border-b border-line px-5 py-5 last:border-b-0 sm:px-6 md:scroll-mt-24"
                  >
                    <div className="grid grid-cols-[auto_minmax(0,1fr)] gap-3">
                      <span className="grid h-6 w-6 shrink-0 place-items-center rounded-xs bg-blue-50 text-[12px] leading-none font-semibold text-blue-700 tabular-nums">
                        {String(index + 1).padStart(2, "0")}
                      </span>

                      <div className="min-w-0">
                        {item.topic && (
                          <p className="eyebrow mb-1">{item.topic}</p>
                        )}
                        <div className="grid grid-cols-[minmax(0,1fr)_auto] items-start gap-x-3 gap-y-2">
                          <h2
                            id={`${id}-title`}
                            className="min-w-0 text-[15px] leading-6 font-semibold text-ink"
                          >
                            {item.question}
                          </h2>
                          {reviewing ? (
                            <span className="tag shrink-0" data-tone="success">
                              Answered
                            </span>
                          ) : item.required ? (
                            <span className="tag shrink-0">Required</span>
                          ) : null}
                        </div>

                        <p className="mt-1 max-w-[760px] text-[13px] leading-5 text-ink-3">
                          {item.reason}
                        </p>

                        {item.sourceReferences?.length ? (
                          <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] leading-5 text-ink-3">
                            <span className="eyebrow shrink-0">Based on</span>
                            {item.sourceReferences.map((reference) => (
                              <SourceReference
                                key={reference}
                                reference={reference}
                                file={findReferencedFile(reference, files)}
                                onOpen={setDetailsId}
                              />
                            ))}
                          </p>
                        ) : null}

                        <AnswerControl
                          name={item.id}
                          question={item}
                          labelledBy={`${id}-title`}
                          value={answers[item.id]}
                          onChoose={(option) => choose(item.id, option)}
                          onFill={(prefix, detail) => fill(item.id, prefix, detail)}
                          onAttach={(event) => attach(item.id, event)}
                          error={
                            missing && !isAnswerComplete(answers[item.id])
                              ? answerError(answers[item.id], item)
                              : null
                          }
                          reviewing={reviewing}
                        />
                      </div>
                    </div>
                  </li>
                );
              })}
            </ol>

            <div className="flex flex-col gap-3 rounded-b-card border-t border-line bg-n-25 px-6 py-4 sm:flex-row sm:items-center sm:justify-between lg:rounded-bl-none lg:rounded-br-card">
              <p aria-live="polite" className="text-[13px] leading-5 text-ink-3">
                {missing
                  ? `${unanswered.length} of ${entries.length} still to answer`
                  : reviewing
                    ? `${entries.length} answered · answers save together`
                    : `${clarificationQuestions.length} questions · answers save together`}
              </p>

              {!reviewing && (
                <button
                  type="button"
                  className="btn btn--primary shrink-0 max-sm:w-full"
                  onClick={continueOnward}
                >
                  Continue to Understanding
                  <ArrowRightIcon
                    className="h-4 w-4 shrink-0"
                    aria-hidden="true"
                    {...ICON}
                  />
                </button>
              )}
            </div>
          </div>
        </div>
      </section>

      {detailsFile && (
        <SourceIntakeDrawer
          file={detailsFile}
          onChange={updateFile}
          onClose={() => setDetailsId(null)}
        />
      )}
    </div>
  );
}

function HeaderStat({ label, value }) {
  return (
    <div className="min-w-0 rounded-ctl border border-line bg-n-25 px-2 py-2 text-center sm:px-3 lg:min-w-[86px]">
      <dt className="eyebrow">{label}</dt>
      <dd className="mt-1 text-[15px] leading-5 font-semibold text-ink tabular-nums">
        {value}
      </dd>
    </div>
  );
}

function IntakeSummary({ sources }) {
  const { total, usable, byStatus } = intakeRecord(sources);
  const reasons = intakeReasons(sources);
  const held = total - usable;

  const counts = [
    ["Accepted", byStatus.accepted],
    ["Returned", byStatus.returned],
    ["Rejected", byStatus.rejected],
    ["Unreadable", byStatus.unreadable],
    ["Needs permission", byStatus["needs-permission"]],
  ];

  return (
    <div className="mt-3 rounded-ctl border border-line bg-surface p-3">
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <p className="eyebrow">Intake record</p>
        <span className="text-[11px] leading-4 font-medium text-ink-3">
          No approval at intake
        </span>
      </div>

      <dl className="mt-2 grid grid-cols-3 gap-px overflow-hidden rounded-ctl border border-line bg-line">
        {counts.map(([label, count]) => (
          <div
            key={label}
            className="bg-n-25 px-2 py-1.5 last:col-span-2"
          >
            <dt className="text-[10px] leading-4 font-medium text-ink-3">
              {label}
            </dt>
            <dd className="mt-0.5 text-[14px] leading-5 font-semibold text-ink tabular-nums">
              {count}
            </dd>
          </div>
        ))}
      </dl>

      <p className="mt-2 text-[12px] leading-4 text-ink-3">
        No approval happens at intake. AIAE reads accepted sources only
        {held > 0
          ? ` — ${held} ${held === 1 ? "source is" : "sources are"} held back.`
          : "."}
      </p>

      {reasons.length > 0 && (
        <ul className="m-0 mt-2 flex list-none flex-col gap-1 p-0">
          {reasons.map((item) => (
            <li
              key={`${item.status}:${item.reason}`}
              className="flex items-start gap-1.5 text-[12px] leading-4 text-ink-2"
            >
              <span className="shrink-0 font-semibold text-ink-3">
                {INTAKE_STATUS[item.status]?.label ?? item.status}
                {item.count > 1 ? ` ×${item.count}` : ""}
              </span>
              <span>{item.reason}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function AnswerControl({
  name,
  question,
  labelledBy,
  value,
  onChoose,
  onFill,
  onAttach,
  error,
  reviewing = false,
  className = "mt-4",
}) {
  const errorId = `cq-${name}-error`;
  const detailId = `cq-${name}-detail`;
  const attachId = `cq-${name}-attach`;
  const choice = answerChoice(value);
  const detail = answerDetail(value);
  const attached = attachedDocument(value);
  const picked = selectedAnswers(value);
  const { answerMode } = question;
  const listed = question.suggestedAnswers ?? [];
  const sureIsText = answerMode === "free_text" || listed.length === 0;
  /* The text boxes show their own error; the other states show it below. */
  const hasTextPanel =
    !reviewing &&
    ((choice === "Sure" && sureIsText) || choice === "Other");

  const togglePick = (answer) => {
    if (answerMode === "multiple_choice") {
      onFill(
        SURE_PREFIX,
        (picked.includes(answer)
          ? picked.filter((item) => item !== answer)
          : [...picked, answer]
        ).join("\n"),
      );
    } else {
      onFill(SURE_PREFIX, answer);
    }
  };

  return (
    <>
      <div
        role="radiogroup"
        aria-required="true"
        aria-labelledby={labelledBy}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? errorId : undefined}
        className={`inline-flex flex-wrap gap-1 rounded-ctl border border-line-strong bg-n-25 p-1 ${className}`}
      >
        {optionsFor(question).map((option) => {
          const isChoice = choice === option;

          return (
            <label
              key={option}
              className={reviewing ? "cursor-default" : "cursor-pointer"}
            >
              <input
                type="radio"
                name={`cq-${name}`}
                value={option}
                checked={choice === option}
                onChange={() => onChoose(option)}
                disabled={reviewing}
                className="peer sr-only"
              />
              <span
                className={`flex min-h-[40px] min-w-[96px] items-center justify-center rounded-sm border border-transparent px-3 py-1.5 text-[13px] leading-5 font-medium transition-colors duration-150 peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-ai-600 max-sm:min-w-[calc(50%-2px)] pointer-coarse:min-h-[44px] ${
                  isChoice
                    ? "accent-chip"
                    : reviewing
                      ? "text-ink-3"
                      : "text-ink-2 hover:border-line hover:bg-surface hover:text-ink"
                }`}
              >
                {isChoice ? (
                  <span className="inline-flex items-center gap-1.5">
                    <CheckIcon
                      className="h-3.5 w-3.5 shrink-0 accent-ink"
                      aria-hidden="true"
                      {...ICON}
                    />
                    {option}
                  </span>
                ) : (
                  option
                )}
              </span>
            </label>
          );
        })}
      </div>

      {/* Sure, on a choice question: the answers AIAE found in the documents. */}
      {choice === "Sure" && !sureIsText && (
        <fieldset
          className="mt-2 max-w-[720px] min-w-0 border-0 p-0"
          aria-describedby={error ? errorId : undefined}
        >
          <legend className="mb-1.5 text-[12px] leading-4 font-medium text-ink-3">
            {answerMode === "multiple_choice"
              ? "Select every answer that applies"
              : "Select one answer"}
          </legend>
          <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
            {listed.map((answer) => {
              const on = picked.includes(answer);
              return (
                <li key={answer}>
                  <label
                    className={`flex items-start gap-2.5 rounded-ctl border px-3 py-2 text-[13px] leading-5 ${
                      on
                        ? "border-blue-200 bg-blue-25 text-ink"
                        : "border-line bg-surface text-ink-2"
                    } ${reviewing ? "cursor-default" : "cursor-pointer hover:border-line-strong"}`}
                  >
                    <input
                      type={answerMode === "multiple_choice" ? "checkbox" : "radio"}
                      name={`cq-${name}-answer`}
                      checked={on}
                      onChange={() => togglePick(answer)}
                      disabled={reviewing}
                      className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--blue-700)]"
                    />
                    <span className="min-w-0">{answer}</span>
                  </label>
                </li>
              );
            })}
          </ul>
        </fieldset>
      )}

      {/* Sure, on a free-text question: the answer, in words. */}
      {choice === "Sure" && sureIsText &&
        (reviewing ? (
          <p className="mt-2 max-w-[720px] rounded-ctl border border-line bg-n-25 px-3 py-2 text-[13px] leading-5 text-ink-2">
            <span className="font-medium text-ink">Your answer: </span>
            {detail.trim()}
          </p>
        ) : (
          <TextAnswer
            id={detailId}
            label="Write your answer"
            placeholder="Write your answer…"
            hint="Required. AIAE records this as your answer."
            value={detail}
            onChange={(text) => onFill(SURE_PREFIX, text)}
            error={error}
            errorId={errorId}
          />
        ))}

      {choice === "Other" &&
        (reviewing ? (
          <p className="mt-2 max-w-[720px] rounded-ctl border border-line bg-n-25 px-3 py-2 text-[13px] leading-5 text-ink-2">
            <span className="font-medium text-ink">
              {attached ? "Attached document: " : "Your view: "}
            </span>
            {detail.trim()}
          </p>
        ) : (
          <>
            <TextAnswer
              id={detailId}
              label="Describe your point of view"
              placeholder="Describe your point of view…"
              hint="Required. AIAE records this as your answer."
              value={attached ? "" : detail}
              onChange={(text) => onFill(OTHER_PREFIX, text)}
              error={error}
              errorId={errorId}
              footer={
                <div className="mt-1.5 flex flex-wrap items-center gap-2 px-1">
                  <input
                    id={attachId}
                    type="file"
                    accept={ACCEPT_ATTR}
                    className="sr-only"
                    onChange={onAttach}
                    aria-label="Attach a document as the answer"
                  />
                  <button
                    type="button"
                    className="btn btn--secondary btn--sm"
                    onClick={() => document.getElementById(attachId)?.click()}
                  >
                    <PlusIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                    {attached ? "Replace document" : "Or attach a document"}
                  </button>
                  {attached && (
                    <span className="min-w-0 truncate text-[12px] leading-4 text-ink-2">
                      Answer is in {attached}
                    </span>
                  )}
                </div>
              }
            />
          </>
        ))}

      {error && !hasTextPanel && <ErrorLine id={errorId}>{error}</ErrorLine>}
    </>
  );
}

function ErrorLine({ id, children }) {
  return (
    <p
      id={id}
      role="alert"
      className="mt-2 flex items-center gap-1.5 text-[13px] leading-5 text-danger-600"
    >
      <XCircleIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
      {children}
    </p>
  );
}

function TextAnswer({
  id,
  label,
  placeholder,
  hint,
  value,
  onChange,
  error,
  errorId,
  footer = null,
}) {
  return (
    <div className="mt-2 max-w-[720px] rounded-ctl border border-blue-100 bg-blue-25 p-2">
      <label htmlFor={id} className="sr-only">
        {label}
      </label>
      <textarea
        id={id}
        rows={3}
        className="field min-h-[80px] w-full resize-y border-transparent bg-surface"
        placeholder={placeholder}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        aria-required="true"
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? errorId : undefined}
      />
      <p className="mt-1.5 px-1 text-[12px] leading-4 text-ink-3">{hint}</p>
      {footer}
      {error && <ErrorLine id={errorId}>{error}</ErrorLine>}
    </div>
  );
}

function SourceRow({ file, onOpen }) {
  const { Icon, box } = FILE_KINDS[file.type] ?? FILE_KINDS.DOCX;
  const hasIntake = file.guardrail !== undefined;

  const content = (
    <>
      <span
        aria-hidden="true"
        className={`grid h-8 w-8 shrink-0 place-items-center rounded-ctl ${box}`}
      >
        <Icon className="h-4 w-4" {...ICON} />
      </span>
      <span className="min-w-0 flex-1">
        <span
          className="block truncate text-[12px] leading-5 font-medium text-ink"
          title={`${file.name} (${file.type})`}
        >
          {file.name}
        </span>
      </span>
      {hasIntake && (
        <span className="shrink-0">
          <IntakeStatus source={file} />
        </span>
      )}
    </>
  );

  const className =
    "flex w-full items-center gap-2.5 px-3 py-2 text-left transition-colors duration-150";

  if (!onOpen || !hasIntake) {
    return <div className={className}>{content}</div>;
  }

  return (
    <button
      type="button"
      onClick={() => onOpen(file.id)}
      title={`Source details for ${file.name}`}
      aria-label={`Source details for ${file.name}`}
      className={`${className} hover:bg-n-50 focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-ai-600`}
    >
      {content}
    </button>
  );
}

/* Evidence a question was drawn from: quiet text, never an answer. A name that
   matches an uploaded file opens that file's details. */
function SourceReference({ reference, file, onOpen }) {
  const { Icon } = FILE_KINDS[file?.type] ?? FILE_KINDS.DOCX;
  const label = (
    <>
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" {...ICON} />
      <span className="min-w-0 truncate">{file?.name ?? reference}</span>
    </>
  );

  if (!file || file.guardrail === undefined) {
    return (
      <span className="inline-flex max-w-[320px] items-center gap-1.5">{label}</span>
    );
  }

  return (
    <button
      type="button"
      onClick={() => onOpen(file.id)}
      title={`Open details for ${file.name}`}
      aria-label={`Open details for ${file.name}`}
      className="inline-flex max-w-[320px] items-center gap-1.5 underline decoration-line-strong underline-offset-2 transition-colors duration-150 hover:text-ink hover:decoration-ink-3 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ai-600"
    >
      {label}
    </button>
  );
}
