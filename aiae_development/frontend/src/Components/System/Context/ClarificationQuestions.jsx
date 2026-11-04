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
  isUsable,
  uniqueSources,
} from "../../../util/intake";
import {
  addIntakeSources,
  intakeProgress,
  updateIntakeSource,
} from "../Intake/intakeProgress";
import {
  IntakeRecord,
  IntakeStatus,
  SourceIntakeDrawer,
} from "../Intake/SourceIntake";
import {
  OTHER_PREFIX,
  answerChoice,
  isAnswerComplete,
  otherNote,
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

/* One small fixed set of answers for every question, agreed with the PM. */
const SIMPLE_OPTIONS = ["Sure", "Skip", "Not sure", "Other"];

const UNANSWERED = "Choose an answer, or select Not sure.";
const OTHER_MISSING = "Describe your point of view to answer Other.";
const answerError = (value) =>
  answerChoice(value) === "Other" ? OTHER_MISSING : UNANSWERED;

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
  /* AIAE reads accepted sources only — held-back files are recorded, not read. */
  const readable = files.filter(isUsable);

  const [wasCompleted, setWasCompleted] = useState(completed);
  if (completed && !wasCompleted) {
    setWasCompleted(completed);
    setEditing(false);
  }

  const choose = (key, option) => {
    onAnswer(key, option === "Other" ? OTHER_PREFIX : option);
    setAttempted(false);
    onReopen?.();
  };

  const note = (key, text) => {
    onAnswer(key, OTHER_PREFIX + text);
    onReopen?.();
  };

  const groups = clarificationQuestions.flatMap((item) => [
    { id: item.id, question: item },
    ...(item.groups ?? []).map((group) => ({
      id: `${item.id}:${group.id}`,
      question: item,
      group,
    })),
  ]);

  const unanswered = groups.filter((entry) => !isAnswerComplete(answers[entry.id]));
  const missing = attempted && unanswered.length > 0;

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
      {!reviewing && (
        <section
          aria-label="Your inputs"
          className="card overflow-hidden"
        >
          <div className="flex flex-wrap items-center gap-2 px-4 py-3">
            <span
              aria-hidden="true"
              className="h-2 w-2 shrink-0 rounded-full bg-ai-500"
            />
            <span className="shrink-0 text-[13px] leading-5 text-ink-2">
              Your inputs
            </span>

            <ul className="flex min-w-0 flex-wrap items-center gap-2">
              {hidden.map((file) => (
                <li key={file.id}>
                  <FileChip file={file} onOpen={setDetailsId} />
                </li>
              ))}

              {extra > 0 && !showAllFiles && (
                <li>
                  <button
                    type="button"
                    onClick={() => setShowAllFiles(true)}
                    className="rounded-full border border-line bg-surface px-3 py-1 text-[12px] leading-4 text-ink-2 max-md:py-2.5 pointer-coarse:py-2.5 transition-colors duration-150 hover:border-line-strong hover:bg-n-50 hover:text-ink"
                  >
                    +{extra} more
                    <span className="sr-only"> input files</span>
                  </button>
                </li>
              )}
            </ul>

            <button
              type="button"
              onClick={() => pickerRef.current?.click()}
              className="link ml-auto inline-flex shrink-0 items-center gap-1 text-[13px] font-medium"
            >
              <PlusIcon
                className="h-3.5 w-3.5 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Add file
            </button>

            <input
              ref={pickerRef}
              type="file"
              multiple
              accept={ACCEPT_ATTR}
              className="sr-only"
              onChange={addFiles}
              aria-label="Add input documents"
            />
          </div>

          {files.some((file) => file.guardrail !== undefined) && (
            <div className="border-t border-line px-4 pb-4">
              <IntakeRecord sources={files} />
            </div>
          )}

          {/* An integrated, low-emphasis safety footer — not a floating alert/chip. */}
          <div className="flex items-start gap-2 border-t border-warning-200 bg-warning-50 px-4 py-2.5">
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
        </section>
      )}

      {reviewing && (
        <section className="card flex flex-wrap items-center gap-3 border-success-200 bg-success-50 px-5 py-4">
          <CheckCircleIcon
            className="h-6 w-6 shrink-0 text-success-600"
            aria-hidden="true"
            {...ICON}
          />

          <div className="min-w-0 flex-1">
            <p className="text-[15px] leading-5 font-semibold text-ink">
              {groups.length - unanswered.length} answers saved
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

      <section className="card overflow-hidden">
        <ol className="m-0 list-none p-0">
          {clarificationQuestions.map((item, index) => {
            const id = `cq-${item.id}`;

            return (
              <li
                key={item.id}
                id={id}
                className="scroll-mt-20 border-b md:scroll-mt-48 border-line px-5 py-5 last:border-b-0 sm:px-6"
              >
                <div className="flex items-start gap-3">
                  <span className="grid h-6 w-6 shrink-0 place-items-center rounded-xs bg-n-100 text-[12px] leading-none font-semibold text-ink-2 tabular-nums">
                    {index + 1}
                  </span>

                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-1">
                      <h2
                        id={`${id}-title`}
                        className="text-[14px] leading-5 font-semibold text-ink"
                      >
                        {item.question}
                      </h2>
                      {reviewing ? (
                        <span className="tag shrink-0" data-tone="success">
                          Answered
                        </span>
                      ) : (
                        <span className="tag shrink-0">Required</span>
                      )}
                    </div>

                    <p className="mt-1 text-[13px] leading-5 text-ink-3">
                      {item.why}
                    </p>

                    {item.sources?.length ? (
                      <ul className="mt-3 flex flex-wrap gap-2">
                        {item.sources.map((sourceId) => {
                          const file = files.find(
                            (entry) => entry.id === sourceId,
                          );
                          return file ? (
                            <li key={sourceId}>
                              <FileChip file={file} onOpen={setDetailsId} />
                            </li>
                          ) : null;
                        })}
                      </ul>
                    ) : null}

                    <OptionRow
                      name={item.id}
                      labelledBy={`${id}-title`}
                      value={answers[item.id]}
                      onChoose={(option) => choose(item.id, option)}
                      onNote={(text) => note(item.id, text)}
                      error={
                        missing && !isAnswerComplete(answers[item.id])
                          ? answerError(answers[item.id])
                          : null
                      }
                      reviewing={reviewing}
                    />

                    {item.groups?.map((group) => {
                      const key = `${item.id}:${group.id}`;

                      return (
                        <div key={group.id} className="mt-4">
                          <p
                            id={`cq-${key}-title`}
                            className="text-[13px] leading-5 font-semibold text-ink-2"
                          >
                            {group.label}
                          </p>

                          <OptionRow
                            className="mt-2"
                            name={key}
                            labelledBy={`cq-${key}-title`}
                            value={answers[key]}
                            onChoose={(option) => choose(key, option)}
                            onNote={(text) => note(key, text)}
                            error={
                              missing && !isAnswerComplete(answers[key])
                                ? answerError(answers[key])
                                : null
                            }
                            reviewing={reviewing}
                          />
                        </div>
                      );
                    })}
                  </div>
                </div>
              </li>
            );
          })}
        </ol>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line bg-n-25 px-5 py-3.5 sm:px-6">
          <p aria-live="polite" className="text-[13px] leading-5 text-ink-3">
            {missing
              ? `${unanswered.length} of ${groups.length} still to answer`
              : reviewing
                ? `${groups.length} answered · answers save together`
                : `${clarificationQuestions.length} questions · answers save together`}
          </p>

          {!reviewing && (
            <button
              type="button"
              className="btn btn--primary"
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

function OptionRow({
  name,
  labelledBy,
  value,
  onChoose,
  onNote,
  error,
  reviewing = false,
  className = "mt-3",
}) {
  const errorId = `cq-${name}-error`;
  const noteId = `cq-${name}-note`;
  const choice = answerChoice(value);
  const noteText = otherNote(value);

  return (
    <>
      <div
        role="radiogroup"
        aria-required="true"
        aria-labelledby={labelledBy}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? errorId : undefined}
        className={`flex flex-wrap gap-2 ${className}`}
      >
        {SIMPLE_OPTIONS.map((option) => {
          const isChoice = reviewing && choice === option;

          return (
            <label key={option} className="cursor-pointer">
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
                className={`block rounded-full border border-line bg-surface px-3 py-1.5 text-[13px] leading-5 transition-colors duration-150 peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-ai-600 ${
                  isChoice
                    ? "accent-chip"
                    : reviewing
                      ? "border-line bg-n-25 text-ink-3"
                      : "pickable text-ink-2 hover:border-line-strong hover:bg-n-50 hover:text-ink"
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

      {choice === "Other" &&
        (reviewing ? (
          <p className="mt-2 max-w-[72ch] rounded-ctl border border-line bg-n-25 px-3 py-2 text-[13px] leading-5 text-ink-2">
            <span className="font-medium text-ink">Your view: </span>
            {noteText.trim()}
          </p>
        ) : (
          <div className="mt-2 max-w-[720px]">
            <label htmlFor={noteId} className="sr-only">
              Describe your point of view
            </label>
            <textarea
              id={noteId}
              rows={3}
              className="field min-h-[80px] w-full resize-y"
              placeholder="Describe your point of view…"
              value={noteText}
              onChange={(event) => onNote(event.target.value)}
              aria-required="true"
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? errorId : undefined}
            />
            <p className="mt-1 text-[12px] leading-4 text-ink-3">
              Required — AIAE records this as your answer.
            </p>
          </div>
        ))}

      {error && (
        <p
          id={errorId}
          role="alert"
          className="mt-2 flex items-center gap-1.5 text-[13px] leading-5 text-danger-600"
        >
          <XCircleIcon
            className="h-4 w-4 shrink-0"
            aria-hidden="true"
            {...ICON}
          />
          {error}
        </p>
      )}
    </>
  );
}

function FileChip({ file, onOpen }) {
  const { Icon, box } = FILE_KINDS[file.type] ?? FILE_KINDS.DOCX;
  const hasIntake = file.guardrail !== undefined;

  const chip = (
    <>
      <span
        aria-hidden="true"
        className={`grid h-6 w-6 shrink-0 place-items-center rounded-full ${box}`}
      >
        <Icon className="h-3.5 w-3.5" {...ICON} />
      </span>
      <span
        className="min-w-0 truncate text-[12px] leading-4 text-ink-2"
        title={file.name}
      >
        {file.name}
      </span>
      {hasIntake && (
        <span className="shrink-0">
          <IntakeStatus source={file} />
        </span>
      )}
    </>
  );

  const className =
    "inline-flex max-w-[320px] items-center gap-2 rounded-full border border-line bg-surface py-1 pr-3 pl-1";

  if (!onOpen || !hasIntake) {
    return <span className={className}>{chip}</span>;
  }

  return (
    <button
      type="button"
      onClick={() => onOpen(file.id)}
      title={`Source details for ${file.name}`}
      aria-label={`Source details for ${file.name}`}
      className={`${className} transition-colors duration-150 hover:border-line-strong hover:bg-n-50`}
    >
      {chip}
    </button>
  );
}
