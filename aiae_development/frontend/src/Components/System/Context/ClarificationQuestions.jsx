import { useEffect, useState } from "react";
import { useLocation, useSearchParams } from "react-router-dom";
import {
  ArrowRightIcon,
  CheckCircleIcon,
  ChevronDownIcon,
  DocumentIcon,
  FolderIcon,
  PencilSquareIcon,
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
import InfoButton from "../../../util/InfoButton";
import { asSource, isUsable, uniqueSources } from "../../../util/intake";
import { intakeProgress } from "../Intake/intakeProgress";
import FilePreview from "../FilePreview";
import PageHeader from "../../Layout/PageHeader";
import {
  OTHER_PREFIX,
  SURE_PREFIX,
  answerChoice,
  answerDetail,
  isAnswerComplete,
} from "./contextProgress";

const ICON = { strokeWidth: 1.75 };

const FILE_KINDS = {
  DOCX: { Icon: DocumentIcon, box: "bg-ai-50 accent-ink" },
  PDF: { Icon: DocumentIcon, box: "bg-danger-50 text-danger-600" },
  XLSX: { Icon: TableCellsIcon, box: "bg-success-50 text-success-600" },
  CSV: { Icon: TableCellsIcon, box: "bg-ai-50 text-ai-600" },
};

/* Context reads accepted sources only; held-back files never reach here. */
const referenceSources = () =>
  documentGroups.flatMap((group) =>
    (referenceDocuments[group.id] ?? []).map((file) => ({
      ...asSource(file),
      group,
    })),
  );


const UNANSWERED = "Write your answer or select Skip.";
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

export default function ClarificationQuestions(props) {
  return <ClarificationQuestionsContent key={props.system?.id ?? "sys-001"} {...props} />;
}

function ClarificationQuestionsContent({
  system,
  answers,
  onAnswer,
  onReopen,
  completed = false,
  onContinue,
  editAnswers = false,
}) {
  const [searchParams, setSearchParams] = useSearchParams();
  const location = useLocation();
  const systemId = system?.id ?? "sys-001";
  const intake = intakeProgress.use(systemId);
  const [calledIntake] = useState(() =>
    uniqueSources([...referenceSources(), ...(intake.sources || [])]),
  );
  const [files] = useState(calledIntake);
  const [attempted, setAttempted] = useState(false);
  const [analysing, setAnalysing] = useState(false);
  const [filesRead, setFilesRead] = useState(0);
  const [editing, setEditing] = useState(
    () => editAnswers || location.state?.editAnswers === true,
  );
  const [previewId, setPreviewId] = useState(null);
  /* When a new system is created, AIAE reads the documents first, then the
     questions appear: the wizard links here with ?creating=1. */
  const [scaffolding, setScaffolding] = useState(
    () => searchParams.get("creating") === "1",
  );
  const [scaffoldRead, setScaffoldRead] = useState(0);
  const reviewing = completed && !editing;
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

  const entries = clarificationQuestions.map((item) => ({
    id: item.id,
    question: item,
  }));

  const complete = (value) => value === "Skip" || isAnswerComplete(value);
  const unanswered = entries.filter((entry) => !complete(answers[entry.id]));
  const missing = attempted && unanswered.length > 0;
  const answeredCount = entries.length - unanswered.length;

  /* One entry per document cited anywhere in the question set. Chips open the
     same read-only file preview used elsewhere in the system. */
  const questionSources = [
    ...new Set(entries.flatMap((entry) => entry.question.sourceReferences ?? [])),
  ]
    .map((reference) => findReferencedFile(reference, files))
    .filter(Boolean)
    .filter(
      (file, index, all) => all.findIndex((item) => item.id === file.id) === index,
    );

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

  const previewFile = previewId
    ? files.find((file) => file.id === previewId) ?? null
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
    <div className="mx-auto flex w-full min-w-0 max-w-[1500px] flex-col gap-4">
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
              Edit latest answers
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
        <PageHeader
          eyebrow="Context · Clarification"
          title="Confirm the starting details"
          subtitle={`Answer these ${entries.length} questions about your current process. Use Skip for anything not known.`}
          stats={[
            { label: "Questions", value: entries.length },
            { label: "Answered", value: answeredCount },
            { label: "Remaining", value: unanswered.length, tone: unanswered.length > 0 ? "warning" : "approved" },
          ]}
        />
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-line bg-n-25 px-5 py-3 sm:px-6">
          <div className="min-w-0 flex-1 max-w-[360px]">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-3" aria-live="polite">
              <span className="font-medium text-ink">{answeredCount} of {entries.length} responses</span>
              <span>{reviewing ? "Saved" : "Not saved yet"}</span>
            </div>
            <div className="mt-2 h-1 overflow-hidden rounded-full bg-n-100" role="progressbar" aria-label="Clarification responses" aria-valuemin={0} aria-valuemax={entries.length || 1} aria-valuenow={answeredCount}>
              <div className="h-full rounded-full bg-primary transition-[width] duration-300" style={{ width: `${entries.length ? answeredCount / entries.length * 100 : 0}%` }} />
            </div>
          </div>
          {!reviewing && <button type="button" className="btn btn--primary" onClick={continueOnward}>Save and continue <ArrowRightIcon className="h-4 w-4" /></button>}
        </div>

        <details className="border-b border-line bg-n-25">
          <summary className="flex cursor-pointer list-none items-center gap-2 px-5 py-3 text-[13px] leading-5 font-semibold text-ink sm:px-6 [&::-webkit-details-marker]:hidden">
            <FolderIcon className="h-4 w-4 shrink-0 text-ink-3" aria-hidden="true" {...ICON} />
            Question source
            <span className="tag">{questionSources.length}</span>
            <ChevronDownIcon className="ml-auto h-4 w-4 shrink-0 text-ink-3" aria-hidden="true" {...ICON} />
          </summary>
          <div className="border-t border-line px-5 py-3 sm:px-6">
            {questionSources.length ? (
              <div className="flex flex-wrap gap-2" aria-label="Question sources">
                {questionSources.map((file) => (
                  <SourceReference
                    key={file.id}
                    reference={file.name}
                    file={file}
                    onOpen={setPreviewId}
                  />
                ))}
              </div>
            ) : (
              <p className="text-[13px] leading-5 text-ink-3">
                No documents are cited by these questions.
              </p>
            )}
          </div>
        </details>

        <div>
          <div className="min-w-0">
            <ol className="m-0 list-none p-0">
              {entries.map(({question: item}, index) => {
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
                        <h2 id={`${id}-title`} className="text-[15px] leading-6 font-semibold text-ink">{item.question}</h2>
                        <p className="mt-1 max-w-[760px] text-[13px] leading-5 text-ink-3">
                          {item.reason}
                        </p>

                        {item.sourceReferences?.length ? (
                          <details className="mt-2 text-[12px] leading-5 text-ink-3">
                            <summary className="cursor-pointer">References ({item.sourceReferences.length})</summary>
                            <div className="mt-1 flex flex-wrap gap-3">
                            {item.sourceReferences.map((reference) => (
                              <SourceReference
                                key={reference}
                                reference={reference}
                                file={findReferencedFile(reference, files)}
                                onOpen={setPreviewId}
                              />
                            ))}
                            </div>
                          </details>
                        ) : null}

                        <AnswerControl
                          name={item.id}
                          question={item}
                          labelledBy={`${id}-title`}
                          value={answers[item.id]}
                          onChoose={(option) => choose(item.id, option)}
                          onFill={(prefix, detail) => fill(item.id, prefix, detail)}
                          error={
                            missing && !complete(answers[item.id])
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

            <div className="flex flex-col gap-3 rounded-b-card border-t border-line bg-n-25 px-6 py-4 sm:flex-row sm:items-center sm:justify-between ">
              <p aria-live="polite" className="text-[13px] leading-5 text-ink-3">
                {missing
                  ? `${unanswered.length} of ${entries.length} still to answer`
                  : reviewing
                    ? `${entries.length} answered · answers save together`
                    : "Type an answer or skip each question. Answers save together."}
              </p>

              {!reviewing && (
                <div className="flex shrink-0 flex-wrap gap-2">
                  {completed && (
                    <button
                      type="button"
                      className="btn btn--secondary"
                      onClick={() => {
                        setEditing(false);
                        setAttempted(false);
                      }}
                    >
                      Cancel
                    </button>
                  )}
                  <button type="button" className="btn btn--primary" onClick={continueOnward}>
                    Save and continue
                    <ArrowRightIcon className="h-4 w-4" aria-hidden="true" />
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      </section>

      {previewFile && (
        <FilePreview file={previewFile} onClose={() => setPreviewId(null)} />
      )}
    </div>
  );
}

function AnswerControl({ name, question, labelledBy, value, onChoose, onFill, error, reviewing }) {
  const choice = answerChoice(value);
  const skipped = value === "Skip" || choice === "Skip";
  const detail = answerDetail(value) || "";
  const errorId = `cq-${name}-error`;
  return (
    <div className="mt-3">
      <div role="group" aria-labelledby={labelledBy} className="flex gap-2">
        <button type="button" disabled={reviewing} aria-pressed={!skipped} className={`btn btn--sm ${!skipped ? "btn--primary" : "btn--secondary"}`} onClick={() => { if (skipped) onChoose("Sure"); }}>Answer</button>
        <button type="button" disabled={reviewing} aria-pressed={skipped} className={`btn btn--sm ${skipped ? "btn--primary" : "btn--secondary"}`} onClick={() => onChoose("Skip")}>Skip</button>
      </div>
      {!skipped && <div className="mt-3 max-w-[720px]">
        <div className="flex items-center justify-between gap-2">
          <label className="label" htmlFor={`cq-${name}-detail`}>Your answer</label>
          <InfoButton
            title={question.topic || "Why this question"}
            what={question.reason}
            action={question.answerHint}
            next={question.ifSkipped}
            whatLabel="Why this matters"
            actionLabel="How to answer"
            nextLabel="If you skip"
          />
        </div>
        <textarea id={`cq-${name}-detail`} rows={3} className="field mt-1.5 min-h-[80px] w-full resize-y" placeholder="Type your answer here..." value={detail} readOnly={reviewing} onChange={(event) => onFill(SURE_PREFIX, event.target.value)} aria-invalid={!!error} aria-describedby={`cq-${name}-hint${error ? ` ${errorId}` : ""}`} />
        <p id={`cq-${name}-hint`} className="hint mt-1.5">{question.answerHint || question.reason}</p>
      </div>}
      {skipped && <p className="hint mt-2">Skipped</p>}
      {error && <ErrorLine id={errorId}>{error}</ErrorLine>}
    </div>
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
