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
  referenceDocuments,
} from "../../data/mockData";
import Drawer from "../../util/Drawer";
import Dropdown from "../../util/Dropdown";
import PersonPicker from "../../util/PersonPicker";
import {
  INTAKE_STATUS,
  PERMISSIONS,
  PROVENANCE,
  REGIONS,
  asSource,
  intakeReasons,
  intakeRecord,
  newSource,
  reasonOf,
  statusOf,
} from "../../util/intake";

const ICON = { strokeWidth: 1.75 };

const ACCEPT = ".pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.csv,.txt";

const groupIcons = {
  doc: DocumentTextIcon,
  flow: ArrowsRightLeftIcon,
  database: CircleStackIcon,
  folder: FolderIcon,
};

export const EMPTY_FILES = {
  requirements: [],
  workflows: [],
  data: [],
  other: [],
};

const typeOf = (name) => {
  const ext = name.split(".").pop();
  return (ext && ext !== name ? ext : "file").toUpperCase();
};

const sizeOf = (bytes) =>
  bytes >= 1024 * 1024
    ? `${(bytes / 1024 / 1024).toFixed(1)} MB`
    : `${Math.max(1, Math.round(bytes / 1024))} KB`;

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

export function IntakeStatus({ source }) {
  const status = statusOf(source);
  const { label, tone } = INTAKE_STATUS[status];

  return (
    <span className="tag shrink-0" data-tone={tone}>
      {label}
    </span>
  );
}

/** The Intake Record: what is usable, and what is held back and why. */
export function IntakeRecord({ sources }) {
  const { total, usable, byStatus } = intakeRecord(sources);
  const reasons = intakeReasons(sources);
  const held = total - usable;

  const counts = [
    ["Accepted", byStatus.accepted],
    ["Needs permission", byStatus["needs-permission"]],
    ["Rejected", byStatus.rejected],
    ["Unreadable", byStatus.unreadable],
    ["Returned", byStatus.returned],
  ];

  return (
    <div className="mt-3.5 rounded-ctl border border-line bg-n-25 px-4 py-3">
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
        <p className="text-[13px] leading-5 font-semibold text-ink">
          Intake record
        </p>
        <dl className="flex flex-wrap items-center gap-x-5 gap-y-1">
          {counts.map(([label, count]) => (
            <div key={label} className="flex items-center gap-1.5">
              <dt className="text-[12px] leading-4 text-ink-3">{label}</dt>
              <dd className="text-[13px] leading-5 font-semibold text-ink tabular-nums">
                {count}
              </dd>
            </div>
          ))}
        </dl>
      </div>
      <p className="mt-1.5 text-[12px] leading-4 text-ink-3">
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
                {INTAKE_STATUS[item.status].label}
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

function SourceDrawer({ file, onChange, onClose }) {
  const set = (key) => (e) => onChange(file.id, { [key]: e.target.value });
  const reason = reasonOf(file);

  const select = (id, label, key, options) => {
    const choices = options.map((option) => ({
      id: option.id ?? option,
      label: option.label ?? option,
    }));
    const current = choices.find((option) => option.id === file[key]);

    return (
      <div>
        <label htmlFor={id} className="label">
          {label}
        </label>
        <div className="mt-1.5">
          <Dropdown
            id={id}
            field
            full
            ariaLabel={label}
            selected={file[key]}
            label={current?.label ?? "Choose"}
            items={choices.map((choice) => ({
              ...choice,
              onSelect: () => onChange(file.id, { [key]: choice.id }),
            }))}
          />
        </div>
      </div>
    );
  };

  return (
    <Drawer
      title="Source details"
      description={file.name}
      onClose={onClose}
      header={
        <div className="flex flex-wrap items-center gap-2">
          <IntakeStatus source={file} />
          {reason && <p className="text-[13px] text-ink-2">{reason}</p>}
        </div>
      }
      footer={
        <button type="button" className="btn btn--primary" onClick={onClose}>
          Done
        </button>
      }
    >
      <div className="space-y-5">
        <div>
          <span className="label">Source owner</span>
          <div className="mt-1.5">
            <PersonPicker
              personId={file.ownerId}
              onChange={(id) => onChange(file.id, { ownerId: id })}
              placeholder="Choose the source owner"
              labelledBy="Source owner"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
          {select("source-region", "Region", "region", REGIONS)}
          <div>
            <label htmlFor="source-version" className="label">
              Version
            </label>
            <input
              id="source-version"
              className="field mt-1.5"
              value={file.version}
              onChange={set("version")}
            />
          </div>
        </div>

        <div>
          <label htmlFor="source-date" className="label">
            Document date
          </label>
          <input
            id="source-date"
            type="date"
            className="field mt-1.5"
            value={file.date}
            onChange={set("date")}
          />
        </div>

        {select("source-provenance", "Where it came from", "provenance", PROVENANCE)}
        {select(
          "source-permission",
          "Permission to process",
          "permission",
          PERMISSIONS,
        )}
        <p className="hint">
          A source needs a confirmed permission before AIAE reads it. This is a
          record, not an approval.
        </p>
      </div>
    </Drawer>
  );
}

function ReturnDrawer({ file, onConfirm, onClose }) {
  const [reason, setReason] = useState(
    file.returnReason || (file.guardrail !== "passed" ? reasonOf(file) : ""),
  );

  return (
    <Drawer
      title="Return to submitter"
      description={file.name}
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn btn--secondary" onClick={onClose}>
            Cancel
          </button>
          <button
            type="button"
            className="btn btn--primary"
            disabled={!reason.trim()}
            onClick={() => onConfirm(reason.trim())}
          >
            Return file
          </button>
        </>
      }
    >
      <div className="space-y-4">
        <p className="text-[13px] leading-5 text-ink-2">
          The submitter gets the file back with this reason. The source stays
          held back from context until a corrected file is added.
        </p>
        <div>
          <label htmlFor="return-reason" className="label">
            Reason for the submitter
          </label>
          <textarea
            id="return-reason"
            className="field mt-1.5"
            rows={4}
            autoFocus
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            placeholder="Explain what needs fixing before this can be used."
          />
        </div>
      </div>
    </Drawer>
  );
}

function FileRow({
  file,
  onRemove,
  onPreview,
  onDetails,
  onConfirm,
  onReturn,
  onRestore,
}) {
  const status = statusOf(file);
  const reason = reasonOf(file);

  return (
    <li className="flex items-center gap-3 border-b border-line px-4 py-3 last:border-0 hover:bg-blue-25">
      <DocumentIcon
        className="h-5 w-5 shrink-0 text-ink-3"
        aria-hidden="true"
        {...ICON}
      />

      <button
        type="button"
        onClick={() => onPreview(file)}
        className="min-w-0 flex-1 text-left"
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

      {file.reference && <span className="tag shrink-0">Reference</span>}
      <IntakeStatus source={file} />

      <span className="flex shrink-0 items-center gap-0.5">
        {status === "needs-permission" && (
          <button
            type="button"
            className="btn btn--secondary btn--sm"
            onClick={() => onConfirm(file.id)}
          >
            Confirm permission
          </button>
        )}
        {status === "returned" ? (
          <button
            type="button"
            className="btn btn--secondary btn--sm"
            onClick={() => onRestore(file.id)}
          >
            Restore
          </button>
        ) : (
          status !== "accepted" && (
            <button
              type="button"
              className="btn btn--secondary btn--sm"
              onClick={() => onReturn(file)}
            >
              Return
            </button>
          )
        )}
        <button
          type="button"
          aria-label={`Source details for ${file.name}`}
          title="Source details"
          className="icon-btn"
          onClick={() => onDetails(file)}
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
    </li>
  );
}

function DocumentGroups({
  files,
  onAdd,
  onRemove,
  onUpdate,
  onAddReferences,
  footer,
}) {
  const [preview, setPreview] = useState(null);
  const [details, setDetails] = useState(null);
  const [returning, setReturning] = useState(null);
  const [target, setTarget] = useState(null);
  const pickerRef = useRef(null);

  const groups = documentGroups.map((group) => ({
    group,
    docs: files[group.id] ?? [],
  }));
  const all = groups.flatMap(({ docs }) => docs);
  const total = all.length;

  const choose = (groupId) => {
    setTarget(groupId);
    pickerRef.current?.click();
  };

  const picked = (event) => {
    const chosen = [...event.target.files];
    if (chosen.length) onAdd(target, chosen);
    event.target.value = "";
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

        <button
          type="button"
          className="btn btn--secondary btn--sm"
          onClick={onAddReferences}
        >
          <ArrowUpTrayIcon
            className="h-4 w-4 shrink-0"
            aria-hidden="true"
            {...ICON}
          />
          Add reference documents
        </button>
      </div>

      {total > 0 && <IntakeRecord sources={all} />}

      <input
        ref={pickerRef}
        type="file"
        multiple
        accept={ACCEPT}
        onChange={picked}
        className="sr-only"
        tabIndex={-1}
      />

      <div className="mt-3.5 grid grid-cols-1 gap-3 lg:grid-cols-2">
        {groups.map(({ group, docs }) => {
          const GroupIcon = groupIcons[group.icon];

          return (
            <div key={group.id} className="card overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line bg-n-25 px-4 py-3">
                <span className="flex min-w-0 items-center gap-2.5">
                  <span className="grid h-8 w-8 shrink-0 place-items-center rounded-[7px] bg-blue-50 text-blue-600">
                    <GroupIcon
                      className="h-4 w-4"
                      aria-hidden="true"
                      {...ICON}
                    />
                  </span>
                  <span className="text-[13px] font-semibold text-ink">
                    {group.title}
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

              {docs.length === 0 ? (
                <p className="px-4 py-4 text-[13px] text-ink-3">No files</p>
              ) : (
                <ul>
                  {docs.map((file) => (
                    <FileRow
                      key={file.id}
                      file={file}
                      onRemove={onRemove}
                      onPreview={setPreview}
                      onDetails={(f) => setDetails(f.id)}
                      onConfirm={(id) => onUpdate(id, { permission: "permitted" })}
                      onReturn={(f) => setReturning(f)}
                      onRestore={(id) =>
                        onUpdate(id, {
                          returned: false,
                          permission: "pending",
                        })
                      }
                    />
                  ))}
                </ul>
              )}
            </div>
          );
        })}
      </div>

      <div className="mt-3.5 flex flex-wrap items-center justify-between gap-3">
        <p className="text-[13px] leading-5 text-ink-3">{documentRules}</p>
        {footer}
      </div>

      {preview && (
        <DocumentDrawer file={preview} onClose={() => setPreview(null)} />
      )}

      {details && all.some((f) => f.id === details) && (
        <SourceDrawer
          file={all.find((f) => f.id === details)}
          onChange={onUpdate}
          onClose={() => setDetails(null)}
        />
      )}

      {returning && (
        <ReturnDrawer
          file={returning}
          onConfirm={(reason) => {
            onUpdate(returning.id, { returned: true, returnReason: reason });
            setReturning(null);
          }}
          onClose={() => setReturning(null)}
        />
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
  files,
  onFilesChange,
  footer,
}) {
  const addReferences = () =>
    onFilesChange((prev) =>
      Object.fromEntries(
        Object.entries({ ...EMPTY_FILES, ...prev }).map(([group, list]) => [
          group,
          [
            ...list,
            ...referenceDocuments[group]
              .filter((s) => !list.some((f) => f.id === s.id))
              .map(asSource),
          ],
        ]),
      ),
    );

  const addFiles = (groupId, picked) =>
    onFilesChange((prev) => ({
      ...prev,
      [groupId]: [
        ...(prev[groupId] ?? []),
        ...picked.map((f) => ({
          id: `up-${f.name}-${f.size}`,
          name: f.name,
          type: typeOf(f.name),
          size: sizeOf(f.size),
          ...newSource(f, owner),
        })),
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

  const updateFile = (id, patch) =>
    onFilesChange((prev) =>
      Object.fromEntries(
        Object.entries(prev).map(([key, list]) => [
          key,
          list.map((f) => (f.id === id ? { ...f, ...patch } : f)),
        ]),
      ),
    );

  return (
    <>
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <div>
          <label htmlFor="system-name" className="label">
            System name
          </label>
          <input
            id="system-name"
            className="field mt-1.5"
            value={name}
            onChange={(e) => onNameChange(e.target.value)}
            placeholder="Name this system"
            autoFocus
          />
        </div>

        <div>
          <span className="label">System owner</span>
          <div className="mt-1.5">
            <PersonPicker
              personId={owner}
              onChange={onOwnerChange}
              placeholder="Choose a system owner"
              labelledBy="System owner"
            />
          </div>
          <p className="hint mt-1.5">Choose a person from this workspace.</p>
        </div>
      </div>

      <div className="mt-5">
        <label htmlFor="system-description" className="label">
          Description <span className="font-normal text-ink-3">(optional)</span>
        </label>
        <textarea
          id="system-description"
          className="field mt-1.5"
          rows={3}
          value={description}
          onChange={(e) => onDescriptionChange(e.target.value)}
          placeholder="Purpose of this system"
        />
      </div>

      <div className="rule my-6" />

      <DocumentGroups
        files={files}
        onAdd={addFiles}
        onRemove={removeFile}
        onUpdate={updateFile}
        onAddReferences={addReferences}
        footer={footer}
      />
    </>
  );
}
