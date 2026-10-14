import { useRef, useState } from "react";
import {
  ArrowRightIcon,
  DocumentIcon,
  PlusIcon,
  TableCellsIcon,
  XCircleIcon,
} from "@heroicons/react/24/outline";
import {
  clarificationQuestions,
  documentGroups,
  referenceDocuments,
} from "../../../data/mockData";

const ICON = { strokeWidth: 1.75 };

const FILE_KINDS = {
  DOCX: { Icon: DocumentIcon, box: "bg-blue-50 text-blue-600" },
  PDF: { Icon: DocumentIcon, box: "bg-danger-50 text-danger-600" },
  XLSX: { Icon: TableCellsIcon, box: "bg-success-50 text-success-600" },
  CSV: { Icon: TableCellsIcon, box: "bg-ai-50 text-ai-600" },
};

const uploaded = documentGroups.flatMap((group) =>
  (referenceDocuments[group.id] ?? []).map((file) => ({ ...file, group })),
);

const COLLAPSED_COUNT = 2;

const UNANSWERED = "Choose an answer, or select Not sure.";

export default function ClarificationQuestions({ onContinue }) {
  const [files, setFiles] = useState(uploaded);
  const [showAllFiles, setShowAllFiles] = useState(false);
  const [answers, setAnswers] = useState({});
  const [attempted, setAttempted] = useState(false);
  const pickerRef = useRef(null);

  const choose = (key, option) =>
    setAnswers((current) => ({ ...current, [key]: option }));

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

    onContinue();
  };

  const hidden = !showAllFiles ? files.slice(0, COLLAPSED_COUNT) : files;
  const extra = files.length - COLLAPSED_COUNT;

  return (
    <div className="mx-auto flex max-w-[900px] flex-col gap-4">
      <section
        aria-label="Your inputs"
        className="card flex flex-wrap items-center gap-2 px-4 py-3"
      >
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
                className="rounded-full border border-line bg-surface px-3 py-1 text-[12px] leading-4 text-ink-2 transition-colors duration-150 hover:border-line-strong hover:bg-n-50 hover:text-ink"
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
      </section>

      <section className="card overflow-hidden">
        <ol className="m-0 list-none p-0">
          {clarificationQuestions.map((item, index) => {
            const id = `cq-${item.id}`;

            return (
              <li
                key={item.id}
                id={id}
                className="scroll-mt-48 border-b border-line px-5 py-5 last:border-b-0 sm:px-6"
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
                      <span className="tag shrink-0">Required</span>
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
              : `${clarificationQuestions.length} questions · answers save together`}
          </p>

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
        {options.map((option) => (
          <label key={option} className="cursor-pointer">
            <input
              type="radio"
              name={`cq-${name}`}
              value={option}
              checked={value === option}
              onChange={() => onChoose(option)}
              className="peer sr-only"
            />
            <span className="block rounded-full border border-line bg-surface px-3 py-1.5 text-[13px] leading-5 text-ink-2 transition-colors duration-150 hover:border-line-strong hover:bg-n-50 hover:text-ink peer-checked:border-blue-500 peer-checked:bg-blue-50 peer-checked:font-semibold peer-checked:text-blue-800 peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-blue-600">
              {option}
            </span>
          </label>
        ))}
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
