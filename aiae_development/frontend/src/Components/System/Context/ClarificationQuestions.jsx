import { useEffect, useRef, useState } from "react";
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
import { asSource, isUsable, uniqueSources } from "../../../util/intake";
import { intakeProgress } from "../Intake/intakeProgress";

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

const UNANSWERED = "Choose an answer, or select Not sure.";

export default function ClarificationQuestions({
  system,
  answers,
  onAnswer,
  onReopen,
  completed = false,
  onContinue,
}) {
  const intake = intakeProgress.use(system?.id);
  const uploaded = uniqueSources([
    ...referenceSources,
    ...(intake.sources || []),
  ]).filter(isUsable);
  const [files, setFiles] = useState(uploaded);
  const [showAllFiles, setShowAllFiles] = useState(false);
  const [attempted, setAttempted] = useState(false);
  const [analysing, setAnalysing] = useState(false);
  const [filesRead, setFilesRead] = useState(0);
  const [editing, setEditing] = useState(false);
  const pickerRef = useRef(null);
  const reviewing = completed && !editing;

  const [wasCompleted, setWasCompleted] = useState(completed);
  if (completed && !wasCompleted) {
    setWasCompleted(completed);
    setEditing(false);
  }

  const choose = (key, option) => {
    onAnswer(key, option);
    setAttempted(false);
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

  const unanswered = groups.filter((entry) => !answers[entry.id]);
  const missing = attempted && unanswered.length > 0;

  const addFiles = (event) => {
    const added = [...event.target.files].map((file) => ({
      id: `local-${file.name}-${file.size}`,
      name: file.name,
      type: file.name.split(".").toUpperCase(),
      size: `${Math.max(1, Math.round(file.size / 1024))} KB`,
    }));

    if (added.length) setFiles((current) => [...current, ...added]);
    event.target.value = "";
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
      () => setFilesRead((read) => Math.min(read + 1, files.length)),
      perFile,
    );
    const done = setTimeout(onContinue, perFile * (files.length + 1));

    return () => {
      clearInterval(timer);
      clearTimeout(done);
    };
  }, [analysing, files.length, onContinue]);

  const hidden = !showAllFiles ? files.slice(0, COLLAPSED_COUNT) : files;
  const extra = files.length - COLLAPSED_COUNT;

  if (analysing) {
    return (
      <div className="flex justify-center py-10">
        <Loader
          title="Analysing your files"
          subtitle={`${filesRead} of ${files.length} files read. Naming the people, systems and decisions in each one.`}
          lines={files.map((file) => ({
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
                  <FileChip file={file} />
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
              className="sr-only"
              onChange={addFiles}
              aria-label="Add input documents"
              />
          </div>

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
                              <FileChip file={file} />
                            </li>
                          ) : null;
                        })}
                      </ul>
                    ) : null}

                    <OptionRow
                      name={item.id}
                      labelledBy={`${id}-title`}
                      options={item.options}
                      value={answers[item.id]}
                      onChoose={(option) => choose(item.id, option)}
                      error={missing && !answers[item.id] ? UNANSWERED : null}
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
                            options={group.options}
                            value={answers[key]}
                            onChoose={(option) => choose(key, option)}
                            error={missing && !answers[key] ? UNANSWERED : null}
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
    </div>
  );
}

function OptionRow({
  name,
  labelledBy,
  options,
  value,
  onChoose,
  error,
  reviewing = false,
  className = "mt-3",
}) {
  const errorId = `cq-${name}-error`;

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
        {options.map((option) => {
          const isChoice = reviewing && value === option;

          return (
            <label key={option} className="cursor-pointer">
              <input
                type="radio"
                name={`cq-${name}`}
                value={option}
                checked={value === option}
                onChange={() => onChoose(option)}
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

function FileChip({ file }) {
  const { Icon, box } = FILE_KINDS[file.type] ?? FILE_KINDS.DOCX;

  return (
    <span className="inline-flex max-w-[220px] items-center gap-2 rounded-full border border-line bg-surface py-1 pr-3 pl-1">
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
    </span>
  );
}
