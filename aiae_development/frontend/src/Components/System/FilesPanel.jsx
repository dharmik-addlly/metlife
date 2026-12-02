import { useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  ArrowUpTrayIcon,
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
import {
  ACCEPT_ATTR,
  ownerName,
  reasonOf,
  statusOf,
  uniqueSources,
} from "../../util/intake";
import {
  addIntakeSources,
  intakeProgress,
  updateIntakeSource,
} from "./Intake/intakeProgress";
import { IntakeStatus, SourceIntakeDrawer } from "./Intake/SourceIntake";
import {
  useGetSourceCategoriesQuery,
  useUploadArtifactMutation,
} from "../../features/systems/systemsApi";
import { inferSourceCategory } from "../../features/systems/sourceCategories";
import { unwrapApi } from "../../features/auth/authUtils";
import { useToast } from "../ToastNotifications";

const ICON = { strokeWidth: 1.75 };

const FILE_KINDS = {
  DOCX: { Icon: DocumentIcon, box: "bg-blue-50 text-blue-600" },
  PDF: { Icon: DocumentIcon, box: "bg-danger-50 text-danger-600" },
  XLSX: { Icon: TableCellsIcon, box: "bg-success-50 text-success-600" },
  CSV: { Icon: TableCellsIcon, box: "bg-ai-50 text-ai-600" },
};

const OUTCOME_ICONS = {
  "Objective and scope basis": MapIcon,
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
  const [detailsId, setDetailsId] = useState(null);
  const pickerRef = useRef(null);
  const [uploadArtifact] = useUploadArtifactMutation();
  const { data: categoryData } = useGetSourceCategoriesQuery();
  const categories = unwrapApi(categoryData) ?? [];
  const { notify } = useToast();
  const returned = intake.returned || [];
  const allFiles = uniqueSources([
    ...files,
    ...(intake.sources || []),
    ...returned,
  ]);
  const acceptedCount = allFiles.filter((file) => statusOf(file) === "accepted").length;
  const returnedCount = returned.length;
  const otherCount = Math.max(0, allFiles.length - acceptedCount - returnedCount);
  const detailsFile = detailsId
    ? allFiles.find((file) => file.id === detailsId) ?? null
    : null;

  const toggle = (key) =>
    setOpen((current) => ({ ...current, [key]: !current[key] }));

  /* Guardrails run before a file enters the project: screen it, record the
     intake source, then open the Source details drawer with its status. The
     bytes are uploaded to the governed artifact store at the same time. */
  const addDocuments = async (event) => {
    const picked = [...event.target.files];
    event.target.value = "";
    if (!picked.length) return;

    const added = addIntakeSources(system.id, picked, "dir-001");
    setDetailsId(added[0]?.id ?? null);

    const results = await Promise.allSettled(
      picked.map((file) => {
        const category = inferSourceCategory(file.name, categories);
        if (!category) {
          return Promise.reject(
            new Error(`No source category accepts ${file.name}.`),
          );
        }
        return uploadArtifact({
          systemId: system.id,
          file,
          sourceCategoryKey: category,
        }).unwrap();
      }),
    );

    const failed = results.filter((result) => result.status === "rejected");
    if (failed.length) {
      notify({
        level: "warning",
        category: "Context",
        title: "Some documents were not uploaded",
        detail: `${failed.length} of ${picked.length} could not be stored. Check the file type, then add them again.`,
      });
    } else {
      notify({
        level: "success",
        category: "Context",
        title: "Documents uploaded",
        detail: `${picked.length} ${picked.length === 1 ? "document is" : "documents are"} now part of this project.`,
      });
    }
  };

  const updateFile = (id, patch) =>
    updateIntakeSource(
      system.id,
      id,
      patch,
      allFiles.find((file) => file.id === id),
    );

  return (
    <Drawer
      width={400}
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
                <FileRow key={file.id} file={file} onPreview={onPreview} onDetails={setDetailsId} />
              ))}
            </ul>

            <input
              ref={pickerRef}
              type="file"
              multiple
              accept={ACCEPT_ATTR}
              className="sr-only"
              onChange={addDocuments}
              aria-label="Add documents"
              tabIndex={-1}
            />

            <button
              type="button"
              onClick={() => pickerRef.current?.click()}
              className="mt-2 flex w-full items-center justify-center gap-2 rounded-ctl border border-dashed border-line-strong bg-n-25 px-3 py-2.5 text-[13px] leading-5 font-medium text-ink-2 transition-colors duration-150 hover:border-ai-300 hover:bg-ai-25 hover:text-ai-800"
            >
              <ArrowUpTrayIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Add documents
            </button>
            <p className="mt-1 text-[11px] leading-4 text-ink-3">
              AIAE checks file type and size at intake. Held-back files are recorded, not read.
            </p>

            <div className="mt-4 min-w-0 rounded-ctl border border-line bg-n-25 p-3">
              <p className="text-[12px] font-semibold text-ink">Intake summary</p>
              <div className="mt-2 flex flex-wrap gap-x-4 gap-y-2 text-[12px] text-ink-2">
                <span><strong className="font-semibold text-success-700">{acceptedCount}</strong> Accepted</span>
                {returnedCount > 0 && (
                  <span><strong className="font-semibold text-ink">{returnedCount}</strong> Returned</span>
                )}
                {otherCount > 0 && (
                  <span><strong className="font-semibold text-ink">{otherCount}</strong> Other statuses</span>
                )}
              </div>
              {returnedCount > 0 && (
                <p className="mt-2 text-[12px] leading-5 text-ink-2 break-words">
                  Returned files are held back from context until a corrected version is provided.
                </p>
              )}
              <p className="mt-1 text-[11px] leading-4 text-ink-3">
                AIAE uses accepted sources for context.
              </p>
            </div>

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

      {detailsFile &&
        createPortal(
          <SourceIntakeDrawer
            file={detailsFile}
            onChange={updateFile}
            onClose={() => setDetailsId(null)}
          />,
          document.body,
        )}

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

function FileRow({ file, onPreview, onDetails }) {
  const { Icon, box } = FILE_KINDS[file.type] ?? FILE_KINDS.DOCX;

  return (
    <li className="min-w-0 rounded-ctl border border-transparent px-2 py-2 transition-colors duration-150 hover:border-line hover:bg-n-50">
      <div className="flex min-w-0 items-start gap-2.5">
        <span
          aria-hidden="true"
          className={`grid h-8 w-8 shrink-0 place-items-center rounded-ctl ${box}`}
        >
          <Icon className="h-4 w-4" {...ICON} />
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate text-[13px] leading-5 font-semibold text-ink" title={file.name}>
            {file.name}
          </p>
          <p className="truncate text-[11px] leading-4 text-ink-3">
            {ownerName(file.ownerId)} · {file.version} · {file.region}
          </p>
        </div>
      </div>

      <div className="mt-2 flex min-w-0 items-center justify-between gap-2 pl-[42px]">
        <div className="min-w-0 shrink overflow-hidden">
          <IntakeStatus source={file} />
        </div>
        <span className="flex shrink-0 items-center gap-1">
          <button
            type="button"
            onClick={() => onDetails(file.id)}
            title="Source details"
            aria-label={`Source details for ${file.name}`}
            className="icon-btn h-8 w-8"
          >
            <PencilIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
          </button>
          <button
            type="button"
            onClick={() => onPreview(file)}
            title="Preview uploaded document"
            aria-label={`Preview ${file.name}`}
            className="btn btn--preview inline-flex h-8 shrink-0 items-center gap-1 px-2.5 text-[12px]"
          >
            <EyeIcon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" {...ICON} />
            Preview
          </button>
        </span>
      </div>
      {statusOf(file) !== "accepted" && reasonOf(file) && (
        <p className="mt-1.5 pl-[42px] text-[11px] leading-4 text-ink-2 break-words">
          {reasonOf(file)}
        </p>
      )}
    </li>
  );
}
