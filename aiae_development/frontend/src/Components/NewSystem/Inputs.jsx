import { useRef, useState } from "react";
import {
  ArrowUpTrayIcon,
  ArrowsRightLeftIcon,
  CircleStackIcon,
  DocumentIcon,
  DocumentTextIcon,
  EyeIcon,
  FolderIcon,
  PencilSquareIcon,
  TrashIcon,
} from "@heroicons/react/24/outline";
import {
  documentGroups,
  documentRules,
} from "../../data/mockData";
import {
  ACCEPT_ATTR,
  asAttachment,
  reasonOf,
  sourceFromUpload,
  statusOf,
} from "../../util/intake";
import { createUuid } from "../../util/createUuid";
import {
  IntakeStatus,
} from "../System/Intake/SourceIntake";
import Drawer from "../../util/Drawer";
import PersonPicker from "../../util/PersonPicker";
import AttachedFilePreview from "./AttachedFilePreview";

const ACCEPT = ACCEPT_ATTR;

const ICON = { strokeWidth: 1.75 };

const groupIcons = {
  doc: DocumentTextIcon,
  flow: ArrowsRightLeftIcon,
  database: CircleStackIcon,
  folder: FolderIcon,
};

function DocumentDrawer({ file, onClose }) {
  const { tags = [], sections = [] } = file.preview ?? {};
  const [active, setActive] = useState(0);
  const bodyRef = useRef(null);
  const sectionRefs = useRef([]);

  const goTo = (i) => {
    setActive(i);

    const body = bodyRef.current;
    const section = sectionRefs.current[i];
    if (!body || !section) return;

    body.scrollTop +=
      section.getBoundingClientRect().top -
      body.getBoundingClientRect().top -
      8;
  };

  return (
    <Drawer
      title={file.name}
      description="Source document · read-only preview"
      onClose={onClose}
      bodyRef={bodyRef}
      header={
        file.preview ? (
          <>
            <div className="flex flex-wrap items-center gap-1.5">
              {tags.map((tag) => (
                <span key={tag} className="tag shrink-0">
                  {tag}
                </span>
              ))}
            </div>
            <p className="mt-2 text-[13px] text-ink-3">
              {file.size} · {sections.length}{" "}
              {sections.length === 1 ? "section" : "sections"}
            </p>
          </>
        ) : null
      }
      footer={
        <button type="button" className="btn btn--secondary" onClick={onClose}>
          Close
        </button>
      }
    >
      {!file.preview ? (
        <div className="py-10 text-center">
          <DocumentIcon
            className="mx-auto h-8 w-8 text-n-300"
            aria-hidden="true"
            {...ICON}
          />
          <p className="mt-3 text-[13px] leading-5 text-ink-2">
            No preview for this file.
          </p>
          <p className="mx-auto mt-1 max-w-[320px] text-[13px] leading-5 text-ink-3">
            Reference documents can be previewed here. Open the file to read it.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 sm:grid-cols-[180px_minmax(0,1fr)]">
          <nav
            aria-label="Sections"
            className="sm:sticky sm:top-0 sm:self-start"
          >
            <ol className="space-y-0.5">
              {sections.map((section, i) => (
                <li key={section.title}>
                  <button
                    type="button"
                    onClick={() => goTo(i)}
                    aria-current={i === active ? "true" : undefined}
                    className={`block w-full rounded-ctl px-2.5 py-2 text-left text-[13px] leading-5 transition-colors duration-150 ${
                      i === active
                        ? "bg-blue-50 font-semibold text-blue-700"
                        : "text-ink-2 hover:bg-n-50 hover:text-ink"
                    }`}
                  >
                    {i + 1}. {section.title}
                  </button>
                </li>
              ))}
            </ol>
          </nav>

          <div className="space-y-6">
            {sections.map((section, i) => (
              <section
                key={section.title}
                ref={(el) => {
                  sectionRefs.current[i] = el;
                }}
              >
                <h3 className="text-[15px] leading-6 font-semibold text-ink">
                  {section.title}
                </h3>
                <p className="mt-1.5 text-[13px] leading-6 text-ink-2">
                  {section.body}
                </p>
              </section>
            ))}
          </div>
        </div>
      )}
    </Drawer>
  );
}

function FileRow({
  file,
  onRemove,
  onPreview,
  onReplace,
}) {
  const status = statusOf(file);
  const reason = reasonOf(file);

  return (
    <li className="flex flex-wrap items-center gap-3 border-b border-line px-4 py-3 last:border-0 hover:bg-blue-25">
      <DocumentIcon
        className="h-5 w-5 shrink-0 text-ink-3"
        aria-hidden="true"
        {...ICON}
      />

      <button
        type="button"
        onClick={() => onPreview(file)}
        className="min-w-0 flex-[1_1_120px] text-left"
        title={`Preview ${file.name}`}
      >
        <span className="block truncate text-[13px] leading-5 font-semibold text-ink">
          {file.name}
        </span>
        <span className="block text-xs leading-4 text-ink-3">
          {file.type} · {file.size}
        </span>
        {status !== "accepted" && reason && (
          <span className="mt-0.5 block text-xs leading-4 text-ink-2">
            {reason}
          </span>
        )}
      </button>

      <span className="ml-auto flex max-w-full shrink-0 flex-wrap items-center justify-end gap-2">
        {file.reference && <span className="tag shrink-0">Reference</span>}
        <IntakeStatus source={file} />
        <span className="flex shrink-0 items-center gap-0.5">
          <button
            type="button"
            aria-label={`Replace ${file.name}`}
            title="Replace document"
            className="icon-btn"
            onClick={() => onReplace(file)}
          >
            <PencilSquareIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
          </button>
          <button
            type="button"
            aria-label={`Preview ${file.name}`}
            className="icon-btn"
            onClick={() => onPreview(file)}
          >
            <EyeIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
          </button>
          <button
            type="button"
            aria-label={`Remove ${file.name}`}
            className="icon-btn"
            onClick={() => onRemove(file.id)}
          >
            <TrashIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
          </button>
        </span>
      </span>
    </li>
  );
}

function DocumentGroups({
  files,
  onAdd,
  onRemove,
  onReplace,
  footer,
}) {
  const [preview, setPreview] = useState(null);
  const [fileError, setFileError] = useState("");
  const [target, setTarget] = useState(null);
  const pickerRef = useRef(null);
  const replacementRef = useRef(null);
  const replacementId = useRef(null);

  const groups = documentGroups.map((group) => ({
    group,
    docs: files[group.id] ?? [],
  }));
  const all = groups.flatMap(({ docs }) => docs);
  const total = all.length;

  const choose = (groupId) => {
    setFileError("");
    setTarget(groupId);
    pickerRef.current?.click();
  };

  const picked = (event) => {
    const chosen = [...event.target.files];
    if (chosen.length) {
      onAdd(target, chosen);
    }
    event.target.value = "";
  };

  const replace = (event) => {
    const file = event.target.files[0];
    if (file && replacementId.current) {
      const error = onReplace(replacementId.current, file);
      setFileError(error);
      if (!error && preview?.id === replacementId.current) setPreview(null);
    }
    event.target.value = "";
    replacementId.current = null;
  };

  return (
    <section aria-labelledby="documents-heading">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3
            id="documents-heading"
            className="text-[15px] leading-5 font-semibold text-ink"
          >
            Documents
          </h3>
          <p className="mt-0.5 text-[13px] leading-5 text-ink-3">
            {total === 0
              ? "Nothing added yet."
              : `${total} ${total === 1 ? "item" : "items"} added`}
          </p>
        </div>

      </div>

      {fileError && <p role="alert" className="mt-3 text-[13px] text-danger-700">{fileError}</p>}

      <input
        ref={pickerRef}
        type="file"
        multiple
        accept={ACCEPT}
        onChange={picked}
        className="sr-only"
        tabIndex={-1}
      />
      <input ref={replacementRef} type="file" accept={ACCEPT} onChange={replace}
        aria-label="Replace document" className="sr-only" tabIndex={-1} />

      <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2">
        {groups.map(({ group, docs }) => {
          const GroupIcon = groupIcons[group.icon];

          return (
            <div key={group.id} className="overflow-hidden border border-line">
              <div className="flex flex-wrap items-center justify-between gap-2 bg-n-25 px-3 py-3">
                <span className="flex min-w-0 items-center gap-2.5">
                  <span className="grid h-8 w-8 shrink-0 place-items-center rounded-[7px] bg-blue-50 text-blue-600">
                    <GroupIcon
                      className="h-4 w-4"
                      aria-hidden="true"
                      {...ICON}
                    />
                  </span>
                  <span className="min-w-0">
                    <span className="block text-[13px] font-semibold text-ink">{group.title}</span>
                    {docs.length === 0 && <span className="mt-0.5 block text-[12px] text-ink-3">No files</span>}
                  </span>

                  {docs.length > 0 && (
                    <span className="grid h-5 min-w-5 place-items-center rounded-full bg-n-200 px-1.5 text-[11px] leading-none font-bold text-ink-2">
                      {docs.length}
                    </span>
                  )}
                </span>

                <button
                  type="button"
                  className="btn btn--secondary btn--sm"
                  onClick={() => choose(group.id)}
                >
                  <ArrowUpTrayIcon
                    className="h-4 w-4 shrink-0"
                    aria-hidden="true"
                    {...ICON}
                  />
                  Upload documents
                </button>
              </div>

              {docs.length > 0 && (
                <ul className="border-t border-line">
                  {docs.map((file) => (
                    <FileRow
                      key={file.id}
                      file={file}
                      onRemove={(id) => {
                        if (preview?.id === id) setPreview(null);
                        setFileError("");
                        onRemove(id);
                      }}
                      onPreview={setPreview}
                      onReplace={(file) => {
                        setFileError("");
                        replacementId.current = file.id;
                        replacementRef.current?.click();
                      }}
                    />
                  ))}
                </ul>
              )}
            </div>
          );
        })}
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-[13px] leading-5 text-ink-3">{documentRules}</p>
        {footer}
      </div>

      {preview && (
        preview._file
          ? <AttachedFilePreview key={preview.id} file={preview} onClose={() => setPreview(null)} />
          : <DocumentDrawer file={preview} onClose={() => setPreview(null)} />
      )}
    </section>
  );
}

export default function Inputs({
  name,
  onNameChange,
  description,
  onDescriptionChange,
  owner,
  onOwnerChange,
  people,
  files,
  uploaderId,
  onFilesChange,
  footer,
}) {
  const addFiles = (groupId, picked) =>
    onFilesChange((prev) => ({
      ...prev,
      [groupId]: [
        ...(prev[groupId] ?? []),
        ...picked.map((f) => ({ ...asAttachment(sourceFromUpload(f), uploaderId), id: createUuid(), _file: f })),
      ],
    }));

  const removeFile = (id) =>
    onFilesChange((prev) =>
      Object.fromEntries(
        Object.entries(prev).map(([key, list]) => [
          key,
          list.filter((f) => f.id !== id),
        ]),
      ),
    );

  const replaceFile = (id, file) => {
    const replacement = { ...asAttachment(sourceFromUpload(file), uploaderId), id, _file: file };
    if (replacement.guardrail !== "passed") return `${file.name}: ${reasonOf(replacement)}`;
    onFilesChange((prev) =>
      Object.fromEntries(
        Object.entries(prev).map(([key, list]) => [
          key,
          list.map((f) => (f.id === id ? replacement : f)),
        ]),
      ),
    );
    return "";
  };

  return (
    <>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div>
          <label htmlFor="project-name" className="label">
            Project name
          </label>
          <input
            id="project-name"
            maxLength={160}
            className="field mt-1.5"
            value={name}
            onChange={(e) => onNameChange(e.target.value)}
            placeholder="Name this project"
            autoFocus
          />
        </div>

        <div>
          <span className="label">Project owner</span>
          <div className="mt-1.5">
            <PersonPicker
              personId={owner}
              onChange={onOwnerChange}
              people={people}
              placeholder="Choose a project owner"
              labelledBy="Project owner"
            />
          </div>
          <p className="hint mt-1.5">Choose a person from this workspace.</p>
        </div>
      </div>

      <div className="mt-4">
        <label htmlFor="project-description" className="label">
          Description <span className="font-normal text-ink-3">(optional)</span>
        </label>
        <textarea
          id="project-description"
          maxLength={4000}
          className="field mt-1.5 min-h-[72px]"
          rows={2}
          value={description}
          onChange={(e) => onDescriptionChange(e.target.value)}
          placeholder="Purpose of this project"
        />
      </div>

      <div className="rule my-5" />

      <DocumentGroups
        files={Object.fromEntries(Object.entries(files).map(([group, list]) => [
          group, list.map((file) => asAttachment(file, uploaderId)),
        ]))}
        onAdd={addFiles}
        onRemove={removeFile}
        onReplace={replaceFile}
        footer={footer}
      />
    </>
  );
}
