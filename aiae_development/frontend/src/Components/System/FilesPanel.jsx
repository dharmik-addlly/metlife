import { useState } from "react";
import {
  ChevronDownIcon,
  ChatBubbleLeftEllipsisIcon,
  DocumentIcon,
  EyeIcon,
  MapIcon,
  PencilIcon,
  RectangleGroupIcon,
  Squares2X2Icon,
  TableCellsIcon,
  ViewColumnsIcon,
} from "@heroicons/react/24/outline";
import { systemFiles } from "../../data/mockData";
import Drawer from "../../util/Drawer";
import Collapse from "../../util/Collapse";
import { ownerName, reasonOf, statusOf, uniqueSources } from "../../util/intake";
import { intakeProgress } from "./Intake/intakeProgress";
import { IntakeRecord, IntakeStatus } from "../NewSystem/Inputs";

const ICON = { strokeWidth: 1.75 };

const FILE_KINDS = {
  DOCX: { Icon: DocumentIcon, box: "bg-blue-50 text-blue-600" },
  PDF: { Icon: DocumentIcon, box: "bg-danger-50 text-danger-600" },
  XLSX: { Icon: TableCellsIcon, box: "bg-success-50 text-success-600" },
  CSV: { Icon: TableCellsIcon, box: "bg-ai-50 text-ai-600" },
};

const OUTCOME_ICONS = {
  "Context summary": MapIcon,
  "Source register": RectangleGroupIcon,
  "Lead journey map": MapIcon,
  Requirements: PencilIcon,
  "Data mapping": ViewColumnsIcon,
  "Database design": Squares2X2Icon,
  "Architecture diagram": RectangleGroupIcon,
  "HTML prototype": EyeIcon,
  "Build plan": PencilIcon,
  "Test scenarios": ViewColumnsIcon,
  "Test report": DocumentIcon,
};

export default function FilesPanel({ system, files, onClose, onPreview }) {
  const [open, setOpen] = useState({
    inputs: true,
    created: false,
    decisions: false,
  });
  const intake = intakeProgress.use(system.id);
  const returned = intake.returned || [];
  const allFiles = uniqueSources([
    ...files,
    ...(intake.sources || []),
    ...returned,
  ]);
  const toggle = (key) =>
    setOpen((current) => ({ ...current, [key]: !current[key] }));

  return (
    <Drawer
      width={360}
      title="Files"
      description={system.name}
      onClose={onClose}
      bodyClassName="px-0 py-0"
    >
      <section className="border-b border-line py-4">
        <SectionHead
          open={open.inputs}
          onToggle={() => toggle("inputs")}
          label="Your inputs"
          count={allFiles.length}
        />

        <Collapse open={open.inputs}>
          <div className="px-4 pb-1">
            <p className="text-[12px] leading-4 text-ink-3">
              Documents you added
            </p>

            <ul className="mt-2 flex list-none flex-col gap-1 p-0">
              {allFiles.map((file) => (
                <FileRow key={file.id} file={file} onPreview={onPreview} />
              ))}
            </ul>

            <IntakeRecord sources={allFiles} />

            {returned.length > 0 && (
              <div className="mt-4">
                <p className="text-[12px] leading-4 text-ink-3">
                  Returned to submitter
                </p>
                <ul className="mt-2 flex list-none flex-col gap-2 p-0">
                  {returned.map((file) => (
                    <li
                      key={file.id}
                      className="rounded-ctl border border-line px-3 py-2"
                    >
                      <span
                        className="block truncate text-[13px] leading-5 font-semibold text-ink"
                        title={file.name}
                      >
                        {file.name}
                      </span>
                      <span className="block text-[12px] leading-4 text-ink-2">
                        {reasonOf(file)}
                      </span>
                      <span className="block text-[12px] leading-4 text-ink-3">
                        Held back from context. Send a corrected file to include it.
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <div className="mt-4 border-t border-line pt-4">
              <p className="text-[12px] leading-4 text-ink-3">Your answers</p>

              <div className="mt-2 flex items-center gap-3">
                <span
                  aria-hidden="true"
                  className="grid h-8 w-8 shrink-0 place-items-center rounded-ctl bg-n-100 text-n-600"
                >
                  <ChatBubbleLeftEllipsisIcon className="h-4 w-4" {...ICON} />
                </span>
                <p className="text-[13px] leading-5 text-ink-2">
                  <span className="font-semibold text-ink">
                    {systemFiles.questionsAnswered} of{" "}
                    {systemFiles.questionsTotal}
                  </span>{" "}
                  questions answered
                </p>
              </div>
            </div>
          </div>
        </Collapse>
      </section>

      <section className="border-b border-line py-4">
        <SectionHead
          open={open.created}
          onToggle={() => toggle("created")}
          label="Created by AIAE"
          count={`0 of ${systemFiles.createdTotal}`}
        />

        <Collapse open={open.created}>
          <div className="px-4">
            <p className="text-[13px] leading-5 text-ink-3">
              Nothing yet. AIAE adds each document here as it creates it.
            </p>

            <p className="mt-4 text-[12px] leading-4 font-semibold text-ink-2 underline">
              Coming next
            </p>

            <ul className="mt-2 flex list-none flex-col gap-0.5 p-0">
              {systemFiles.upcoming.map((item) => {
                const ItemIcon = OUTCOME_ICONS[item.title] ?? DocumentIcon;

                return (
                  <li key={item.id}>
                    <div className="flex items-start gap-2.5 rounded-ctl py-1.5 pl-1">
                      <span
                        aria-hidden="true"
                        className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-ctl border border-dashed border-line text-n-400"
                      >
                        <ItemIcon className="h-3.5 w-3.5" {...ICON} />
                      </span>

                      <span className="min-w-0">
                        <span
                          className={`block truncate text-[13px] leading-5 ${
                            item.next ? "font-semibold text-ink" : "text-ink-2"
                          }`}
                        >
                          {item.title}
                        </span>
                        <span className="block text-[12px] leading-4 text-ink-3">
                          Created in {item.module}
                        </span>
                      </span>
                    </div>
                  </li>
                );
              })}
            </ul>
          </div>
        </Collapse>
      </section>

      <section className="py-4">
        <SectionHead
          open={open.decisions}
          onToggle={() => toggle("decisions")}
          label="Decisions"
          count={systemFiles.decisions.length}
        />

        <Collapse open={open.decisions}>
          <p className="px-4 text-[13px] leading-5 text-ink-3">
            {systemFiles.decisions.length
              ? "Decisions recorded for this system."
              : "No decisions recorded yet."}
          </p>
        </Collapse>
      </section>
    </Drawer>
  );
}

function SectionHead({ open, onToggle, label, count }) {
  const content = (
    <>
      {onToggle && (
        <ChevronDownIcon
          className={`h-3.5 w-3.5 shrink-0 text-n-500 transition-transform duration-150 ${
            open ? "" : "-rotate-90"
          }`}
          aria-hidden="true"
          {...ICON}
        />
      )}
      <span className="min-w-0 flex-1 truncate text-left">{label}</span>
      <span className="shrink-0 text-[12px] leading-4 text-ink-3 tabular-nums">
        {count}
      </span>
    </>
  );

  return onToggle ? (
    <button
      type="button"
      onClick={onToggle}
      aria-expanded={open}
      className="flex w-full items-center gap-1.5 px-4 pb-2 text-[13px] font-semibold text-ink transition-colors duration-150 hover:text-blue-700"
    >
      {content}
    </button>
  ) : (
    <div className="flex w-full items-center gap-1.5 px-4 pb-2 text-[13px] font-semibold text-ink">
      {content}
    </div>
  );
}

function FileRow({ file, onPreview }) {
  const { Icon, box } = FILE_KINDS[file.type] ?? FILE_KINDS.DOCX;

  return (
    <li className="flex items-center gap-2.5 rounded-ctl px-1 py-1.5 transition-colors duration-150 hover:bg-n-50">
      <span
        aria-hidden="true"
        className={`grid h-8 w-8 shrink-0 place-items-center rounded-ctl ${box}`}
      >
        <Icon className="h-4 w-4" {...ICON} />
      </span>

      <span className="min-w-0 flex-1">
        <span
          className="block truncate text-[13px] leading-5 font-semibold text-ink"
          title={file.name}
        >
          {file.name}
        </span>
        <span className="block truncate text-[12px] leading-4 text-ink-3">
          {ownerName(file.ownerId)} · {file.version} · {file.region}
        </span>
        {statusOf(file) !== "accepted" && (
          <span className="mt-0.5 block text-[11px] leading-4 text-ink-2">
            {reasonOf(file)}
          </span>
        )}
      </span>

      <IntakeStatus source={file} />

      <button
        type="button"
        onClick={() => onPreview(file)}
        title="Preview uploaded document"
        aria-label={`Preview ${file.name}`}
        className="btn btn--preview shrink-0 px-2.5 text-[12px] max-sm:w-10 max-sm:px-0 pointer-fine:sm:h-8"
      >
        <EyeIcon
          className="h-3.5 w-3.5 shrink-0"
          aria-hidden="true"
          {...ICON}
        />
        <span className="max-sm:sr-only">Preview</span>
      </button>
    </li>
  );
}
