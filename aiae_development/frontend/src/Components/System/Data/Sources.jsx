import { useCallback, useMemo, useRef, useState } from "react";
import {
  ArrowRightIcon,
  ArrowRightOnRectangleIcon,
  ArrowUpTrayIcon,
  Bars3BottomLeftIcon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  ChevronDownIcon,
  DocumentIcon,
  EnvelopeIcon,
  ExclamationTriangleIcon,
  GlobeAltIcon,
  LockClosedIcon,
  PlusIcon,
  ShieldCheckIcon,
  TrashIcon,
} from "@heroicons/react/24/outline";
import Drawer from "../../../util/Drawer";
import {
  ACCESS_OPTIONS,
  resolveSources,
  sourceNeeds,
  sourcesProgress,
} from "./dataProgress";
import { directoryUsers, requirementDetails } from "../../../data/mockData";
import Dropdown from "../../../util/Dropdown";
import {
  addIntakeSources,
  updateIntakeSource,
} from "../Intake/intakeProgress";
import { SourceIntakeDrawer } from "../Intake/SourceIntake";
import { statusOf } from "../../../util/intake";

const ICON = { strokeWidth: 1.75 };

const SOURCE_ICON = {
  globe: GlobeAltIcon,
  shield: ShieldCheckIcon,
  mail: EnvelopeIcon,
  sms: ChatBubbleLeftRightIcon,
  handoff: ArrowRightOnRectangleIcon,
};

const SOURCE_TONE = {
  in: "bg-blue-50 text-blue-600",
  out: "bg-ai-50 text-ai-700",
  ref: "bg-n-100 text-ink-2",
};

const ROLE_LABEL = { in: "Ingestion", out: "Destination", ref: "Reference" };

/** What a system still needs, in the words the page uses. */
const NEED_LABEL = {
  fields: "its field list",
  owner: "an owner",
  access: "access confirmed",
};

const requirementTitle = (id) =>
  requirementDetails.items.find((item) => item.id === id)?.title ?? id;

const accessOf = (id) => ACCESS_OPTIONS.find((option) => option.id === id);

/** The grid every row and the column heads share, so they line up. */
const ROW_GRID =
  "lg:grid-cols-[minmax(0,2.4fr)_96px_minmax(0,1.1fr)_minmax(0,1.2fr)_minmax(0,1.5fr)_24px]";

function fieldsLabel(source) {
  const count = source.fields?.length ?? 0;

  if (count) return `${count} extracted`;
  if (source.sheetPending) return "Sheet attached";
  if (source.direction === "out") return "Columns later";
  if (source.fieldCount) return `${source.fieldCount} expected`;
  return "None yet";
}

/**
 * One system, as a row. It is ready when nothing is missing, so there is no
 * button to confirm it. Opening it shows where it came from, what needs it and
 * the two things only a person can set: who owns it and whether it can be used.
 */
function SourceRow({
  source,
  open,
  onToggle,
  locked,
  onViewFields,
  onUploadSheet,
  onOwner,
  onAccess,
  onRemove,
}) {
  const Icon = SOURCE_ICON[source.icon] ?? DocumentIcon;
  const tone = SOURCE_TONE[source.direction] ?? SOURCE_TONE.in;
  const needs = sourceNeeds(source);
  const ready = needs.length === 0;
  const access = accessOf(source.access);
  const panelId = `source-${source.id}-panel`;

  return (
    <li id={`source-${source.id}`} className="scroll-mt-28 border-b border-line last:border-b-0">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        aria-controls={panelId}
        className={`grid w-full grid-cols-[minmax(0,1fr)_24px] items-center gap-x-4 gap-y-2 px-4 py-3.5 text-left transition-colors duration-150 hover:bg-n-25 focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-ai-600 sm:px-5 ${ROW_GRID}`}
      >
        <span className="flex min-w-0 items-center gap-3">
          <span
            aria-hidden="true"
            className={`grid h-9 w-9 shrink-0 place-items-center rounded-ctl ${tone}`}
          >
            <Icon className="h-[18px] w-[18px]" {...ICON} />
          </span>
          <span className="min-w-0">
            <span className="block truncate text-[14px] leading-5 font-semibold text-ink">
              {source.name}
            </span>
            <span className="block truncate text-[12px] leading-4 text-ink-3">
              {source.system}
              {source.table ? ` · ${source.table}` : ""}
            </span>
            {ready ? null : (
              <span className="mt-0.5 flex items-center gap-1 text-[12px] leading-4 font-medium text-warning-700">
                <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-warning-500" />
                Needs {needs.map((need) => NEED_LABEL[need]).join(", ")}
              </span>
            )}
          </span>
        </span>

        <span className="order-last col-span-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[13px] leading-5 text-ink-2 lg:order-none lg:col-span-4 lg:grid lg:grid-cols-subgrid lg:items-center">
          <span className="text-[12px] leading-4 font-medium text-ink-3">
            {ROLE_LABEL[source.direction] ?? "Ingestion"}
          </span>
          <span>{fieldsLabel(source)}</span>
          <span className={source.owner ? "truncate" : "font-medium text-warning-700"}>
            {source.owner || "No owner"}
          </span>
          <span>
            <span
              className="tag"
              data-tone={source.access === "unconfirmed" ? "warning" : source.access === "sample" ? "success" : "info"}
            >
              {access?.label ?? "Not confirmed"}
            </span>
          </span>
        </span>

        <ChevronDownIcon
          aria-hidden="true"
          className={`h-4 w-4 shrink-0 text-ink-3 transition-transform duration-150 ${open ? "rotate-180" : ""}`}
          {...ICON}
        />
      </button>

      {open && (
        <div
          id={panelId}
          className="grid gap-5 border-t border-line bg-n-25 px-4 py-4 sm:px-5 lg:grid-cols-2"
        >
          <div className="min-w-0">
            <p className="eyebrow">Where AIAE found it</p>
            <p className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[13px] leading-5 text-ink-2">
              {source.cite ? (
                <span className="inline-flex items-center gap-1.5 rounded-xs bg-blue-50 px-2 py-1 text-[12px] leading-4 text-blue-800">
                  <DocumentIcon className="h-3.5 w-3.5 shrink-0 text-blue-600" aria-hidden="true" {...ICON} />
                  {source.cite}
                </span>
              ) : source.added ? (
                "Added by you"
              ) : (
                "Your documents"
              )}
            </p>

            {source.neededBy?.length > 0 && (
              <>
                <p className="eyebrow mt-3">Needed by</p>
                <ul className="m-0 mt-1.5 flex list-none flex-wrap gap-1.5 p-0">
                  {source.neededBy.map((id) => (
                    <li key={id}>
                      <span
                        title={requirementTitle(id)}
                        className="inline-flex items-center rounded-xs bg-n-100 px-2 py-1 font-mono text-[12px] leading-4 font-medium text-ink-2"
                      >
                        {id}
                      </span>
                    </li>
                  ))}
                </ul>
              </>
            )}

            {(source.gap || source.accessNote) && (
              <p className="mt-3 flex items-start gap-2 rounded-ctl border border-warning-200 bg-warning-50 px-3 py-2.5 text-[13px] leading-5 text-warning-700">
                <ExclamationTriangleIcon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning-600" aria-hidden="true" {...ICON} />
                {source.access === "unconfirmed" && source.accessNote ? source.accessNote : source.gap}
              </p>
            )}
          </div>

          <div className="min-w-0">
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="flex flex-col gap-1.5">
                <span className="text-[13px] leading-5 font-medium text-ink">Owner</span>
                <Dropdown
                  field
                  full
                  disabled={locked}
                  ariaLabel={`Owner of ${source.name}`}
                  label={source.owner || "Not named yet"}
                  selected={source.owner || "none"}
                  items={[
                    { id: "none", label: "Not named yet", onSelect: () => onOwner(source.id, "") },
                    ...directoryUsers.map((person) => ({
                      id: person.name,
                      label: person.name,
                      detail: person.title,
                      onSelect: () => onOwner(source.id, person.name),
                    })),
                  ]}
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <span className="text-[13px] leading-5 font-medium text-ink">Access</span>
                <Dropdown
                  field
                  full
                  disabled={locked}
                  ariaLabel={`Access to ${source.name}`}
                  label={access?.label ?? "Not confirmed"}
                  selected={source.access}
                  items={ACCESS_OPTIONS.map((option) => ({
                    id: option.id,
                    label: option.label,
                    detail: option.note,
                    onSelect: () => onAccess(source.id, option.id),
                  }))}
                />
              </div>
            </div>

            <div className="mt-3 flex flex-wrap items-center gap-1.5">
              <button type="button" onClick={() => onViewFields(source)} className="btn btn--secondary btn--sm">
                <Bars3BottomLeftIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                View fields
              </button>
              {!locked && (
                <button type="button" onClick={() => onUploadSheet(source)} className="btn btn--secondary btn--sm">
                  <ArrowUpTrayIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                  {source.fromFile ? "Replace field sheet" : "Upload field sheet"}
                </button>
              )}
              {!locked && source.added && (
                <button type="button" onClick={() => onRemove(source.id)} className="btn btn--ghost btn--sm">
                  <TrashIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                  Remove
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </li>
  );
}

function SchemaHeading({ source }) {
  return (
    <p className="mb-3 text-[13px] leading-5 text-ink-2">
      {source.sheetPending
        ? `Sheet attached from ${source.cite ?? "your upload"}. AIAE will extract its columns next.`
        : source.fields?.length
          ? `Fields extracted by AIAE from ${source.cite ?? "uploaded documents"}.`
          : "This system was identified in your documents, but its detailed field list has not been uploaded yet."}
    </p>
  );
}

const DIRECTION_OPTIONS = [
  { id: "in", label: "Ingestion Source (Leads come into AIAE)" },
  { id: "out", label: "Destination (Leads handed off / sent out)" },
  { id: "ref", label: "Reference Data (Lookup / Master codes)" },
];

/** Read the header row and one example row from a CSV field sheet. */
function fieldsFromCsv(text) {
  const rows = text.split(/\r?\n/).filter((row) => row.trim());
  if (rows.length < 2) return [];

  const cells = (row) =>
    row.split(",").map((cell) => cell.trim().replace(/^"|"$/g, ""));
  const headers = cells(rows[0]);
  const first = cells(rows[1]);

  return headers.filter(Boolean).map((header, index) => ({
    id:
      header
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "_")
        .replace(/^_+|_+$/g, "") || `field_${index + 1}`,
    label: header,
    type: "text",
    samples: first[index] ? [first[index]] : [],
  }));
}


function useDataSourceState(systemId) {
  const [state, setState] = useState(() => sourcesProgress.read(systemId));

  const update = useCallback(
    (mutate) => {
      const next = mutate(sourcesProgress.read(systemId));
      sourcesProgress.write(systemId, next);
      setState(next);
    },
    [systemId],
  );

  const sources = useMemo(() => resolveSources(state), [state]);
  const readyCount = sources.filter((source) => sourceNeeds(source).length === 0).length;

  const setOwner = useCallback(
    (sourceId, owner) =>
      update((current) => ({
        ...current,
        owners: { ...current.owners, [sourceId]: owner },
      })),
    [update],
  );

  const setAccess = useCallback(
    (sourceId, access) =>
      update((current) => ({
        ...current,
        access: { ...current.access, [sourceId]: access },
      })),
    [update],
  );

  const addSource = useCallback(
    (source) =>
      update((current) => ({
        ...current,
        added: [...current.added, { ...source, added: true }],
      })),
    [update],
  );

  const removeSource = useCallback(
    (sourceId) =>
      update((current) => ({
        ...current,
        added: current.added.filter((source) => source.id !== sourceId),
      })),
    [update],
  );

  const recordSheet = useCallback(
    (sourceId, sheet) =>
      update((current) => ({
        ...current,
        sheets: { ...(current.sheets || {}), [sourceId]: sheet },
      })),
    [update],
  );

  /** Hands the sources on to Field mapping. Mapping starts from this list, so it locks. */
  const continueToMapping = useCallback(
    () => update((current) => ({ ...current, approved: true, mapping: true })),
    [update],
  );

  return {
    sources,
    readyCount,
    locked: state.approved,
    setOwner,
    setAccess,
    addSource,
    removeSource,
    recordSheet,
    continueToMapping,
  };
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

function FieldsDrawer({ source, locked, onClose, onUploadSheet }) {
  const fields = source.fields ?? [];
  const fieldCount = fields.length || source.fieldCount || 0;

  return (
    <Drawer
      title={`${source.name} — Extracted Schema`}
      description={`${source.system}${source.table ? ` · ${source.table}` : ""} · ${
        source.sheetPending
          ? "extraction pending"
          : fields.length
            ? `${fieldCount} ${source.fieldLabel ?? "fields"}`
            : fieldCount
              ? `${fieldCount} ${source.fieldLabel ?? "fields"} expected`
              : "no fields yet"
      }`}
      onClose={onClose}
      footer={
        <>
          <button
            type="button"
            onClick={onClose}
            className="btn btn--secondary"
          >
            Close
          </button>
          {!locked && (
            <button
              type="button"
              onClick={onUploadSheet}
              className="btn btn--primary"
            >
              {source.fromFile ? "Replace field sheet" : "Upload field sheet"}
            </button>
          )}
        </>
      }
    >
      <SchemaHeading source={source} />

      {fields.length ? (
        <table className="w-full border-collapse text-left">
          <thead>
            <tr className="border-b border-line">
              <th scope="col" className="eyebrow py-2 pr-4">
                Field name
              </th>
              <th scope="col" className="eyebrow py-2 pr-4">
                Business label
              </th>
              <th scope="col" className="eyebrow py-2 pr-4">
                Type
              </th>
              <th scope="col" className="eyebrow py-2">
                Example values
              </th>
            </tr>
          </thead>
          <tbody>
            {fields.map((field) => (
              <tr
                key={field.id}
                className="border-b border-line last:border-b-0"
              >
                <td className="py-2.5 pr-4 font-mono text-[12px] whitespace-nowrap text-ink-2">
                  {field.id}
                </td>
                <td className="py-2.5 pr-4 text-[13px] leading-5 text-ink">
                  {field.label}
                  {field.pii && (
                    <span className="tag ml-2" data-tone="warning">
                      <LockClosedIcon
                        className="h-3 w-3 shrink-0"
                        aria-hidden="true"
                        {...ICON}
                      />
                      PII
                    </span>
                  )}
                </td>
                <td className="py-2.5 pr-4">
                  <span className="rounded-xs bg-n-100 px-1.5 py-0.5 font-mono text-[12px] text-ink-2">
                    {field.type}
                  </span>
                </td>
                <td className="py-2.5 font-mono text-[12px] whitespace-nowrap text-ink-2">
                  {field.samples?.[0] ?? "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : source.sheetPending ? (
        <p className="rounded-ctl border border-line bg-n-25 px-3.5 py-3 text-[13px] leading-5 text-ink-2">
          {source.cite ?? "A sheet"} is attached to this source. AIAE reads its
          columns in the next extraction step.
        </p>
      ) : (
        <p className="rounded-ctl border border-line bg-n-25 px-3.5 py-3 text-[13px] leading-5 text-ink-2">
          This system was identified in your documents, but its detailed field
          list has not been uploaded yet. Upload a field sheet (.csv, or .xlsx
          with extraction next) to supply its column definitions and example
          payloads.
        </p>
      )}
    </Drawer>
  );
}

/** The drawer behind "Add data source": naming a system AIAE has not seen. */
function AddSourceDrawer({ onClose, onAdd }) {
  const [form, setForm] = useState({
    name: "",
    system: "",
    direction: "in",
    table: "",
    owner: "",
  });

  const change = (field) => (event) =>
    setForm((current) => ({ ...current, [field]: event.target.value }));

  const submit = () => {
    if (!form.name.trim() || !form.system.trim()) return;

    onAdd({
      name: form.name.trim(),
      system: form.system.trim(),
      table: form.table.trim(),
      direction: form.direction,
      owner: form.owner,
      access: "unconfirmed",
      fields: [],
    });
  };

  const field = (label, node) => (
    <label className="flex flex-col gap-1.5">
      <span className="text-[13px] leading-5 font-medium text-ink">
        {label}
      </span>
      {node}
    </label>
  );

  return (
    <Drawer
      title="Add business data source"
      description="Add an upstream ingestion source, external service, or downstream destination."
      onClose={onClose}
      width={520}
      footer={
        <>
          <button
            type="button"
            onClick={onClose}
            className="btn btn--secondary"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={submit}
            disabled={!form.name.trim() || !form.system.trim()}
            className="btn btn--primary"
          >
            Add source
          </button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        {field(
          "System / Source name",
          <input
            type="text"
            className="field"
            placeholder="e.g. Telephony / IVR Logs"
            value={form.name}
            onChange={change("name")}
          />,
        )}

        {field(
          "System platform",
          <input
            type="text"
            className="field"
            placeholder="e.g. Genesys Cloud, Oracle, PostgreSQL"
            value={form.system}
            onChange={change("system")}
          />,
        )}

        {field(
          "Direction / Role",
          <Dropdown
            label={
              DIRECTION_OPTIONS.find((option) => option.id === form.direction)
                ?.label
            }
            ariaLabel="Direction / Role"
            field
            full
            selected={form.direction}
            items={DIRECTION_OPTIONS.map((option) => ({
              id: option.id,
              label: option.label,
              onSelect: () =>
                change("direction")({ target: { value: option.id } }),
            }))}
          />,
        )}

        {field(
          "Owner",
          <Dropdown
            field
            full
            ariaLabel="Owner"
            label={form.owner || "Not named yet"}
            selected={form.owner || "none"}
            items={[
              {
                id: "none",
                label: "Not named yet",
                onSelect: () => change("owner")({ target: { value: "" } }),
              },
              ...directoryUsers.map((person) => ({
                id: person.name,
                label: person.name,
                detail: person.title,
                onSelect: () => change("owner")({ target: { value: person.name } }),
              })),
            ]}
          />,
        )}
        {field(
          "Table or API endpoint name",
          <input
            type="text"
            className="field"
            placeholder="e.g. T_CALL_LOGS or /api/v1/leads"
            value={form.table}
            onChange={change("table")}
          />,
        )}
      </div>
    </Drawer>
  );
}

export default function Sources({ system, onRequestChanges, onContinueToMapping }) {
  const systemId = system?.id ?? "sys-001";
  const {
    sources,
    readyCount,
    locked,
    setOwner,
    setAccess,
    addSource,
    removeSource,
    recordSheet,
    continueToMapping,
  } = useDataSourceState(systemId);
  const [openFields, setOpenFields] = useState(null);
  const [adding, setAdding] = useState(false);
  const [sheetSource, setSheetSource] = useState(null);
  const [uploadTarget, setUploadTarget] = useState(null);
  const [uploadFile, setUploadFile] = useState(null);
  const parsedFields = useRef(null);
  const sheetRef = useRef(null);

  /* The systems that need something open first, so the work is in view. */
  const [open, setOpen] = useState(() =>
    Object.fromEntries(
      resolveSources(sourcesProgress.read(systemId))
        .filter((source) => sourceNeeds(source).length > 0)
        .map((source) => [source.id, true]),
    ),
  );
  const toggle = (id) => setOpen((current) => ({ ...current, [id]: !current[id] }));

  const total = sources.length;
  const waiting = sources.filter((source) => sourceNeeds(source).length > 0);
  const allReady = waiting.length === 0 && total > 0;

  const openUpload = (source) => {
    setUploadTarget(source);
    sheetRef.current?.click();
  };

  const screenSheet = (event) => {
    const picked = [...event.target.files];
    if (!picked.length) {
      event.target.value = "";
      return;
    }

    const file = picked[0];
    const added = addIntakeSources(systemId, picked, "dir-001");
    setSheetSource(added[0] ?? null);
    setUploadFile(file);
    parsedFields.current = null;

    if (/\.csv$/i.test(file.name)) {
      file.text().then((text) => {
        parsedFields.current = fieldsFromCsv(text);
      });
    }

    event.target.value = "";
  };

  const updateSheet = (id, patch) => {
    updateIntakeSource(systemId, id, patch);
    setSheetSource((current) =>
      current && current.id === id ? { ...current, ...patch } : current,
    );
  };

  /** Keep the accepted sheet with the source it was uploaded for. */
  const closeSheet = async () => {
    if (sheetSource && uploadTarget && uploadFile && statusOf(sheetSource) === "accepted") {
      let fields = parsedFields.current;
      if (fields == null && /\.csv$/i.test(uploadFile.name)) {
        fields = fieldsFromCsv(await uploadFile.text());
      }

      recordSheet(uploadTarget.id, {
        name: uploadFile.name,
        fields: fields ?? [],
        pending: !(fields && fields.length),
        at: Date.now(),
      });
    }

    setSheetSource(null);
    setUploadTarget(null);
    setUploadFile(null);
    parsedFields.current = null;
  };

  const jumpTo = (id) => {
    setOpen((current) => ({ ...current, [id]: true }));
    document
      .getElementById(`source-${id}`)
      ?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  const viewedSource = openFields
    ? sources.find((source) => source.id === openFields.id) ?? openFields
    : null;

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-ai-500" />
              AIAE Data · Sources and mapping
            </p>
            <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              Source systems
              <span className="tag ml-2 align-middle" data-tone="info">Reference only</span>
            </h2>
            <p className="mt-1.5 max-w-[680px] text-[13px] leading-5 text-ink-2">
              AIAE found {total} systems in your requirements and documents. Check
              that the list is complete, that each system has an owner and a field
              list, and that its data can be used. Then move on to mapping. AIAE
              reads schemas only; the data it designs and tests with is synthetic.
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2 lg:flex">
            <Stat label="Systems" value={total} />
            <Stat label="Ready" value={`${readyCount}/${total}`} />
            <Stat
              label="Need input"
              value={waiting.length}
              tone={waiting.length === 0 ? "approved" : true}
            />
          </dl>
        </header>

        <section className="px-5 pt-5 pb-5 sm:px-6">
          {locked ? (
            <p role="status" className="mb-4 flex items-center gap-2 rounded-ctl border border-line bg-n-25 px-3.5 py-2.5 text-[13px] leading-5 text-ink-2">
              <LockClosedIcon className="h-4 w-4 shrink-0 text-ink-3" aria-hidden="true" {...ICON} />
              These systems are locked while Field mapping is under way. Request
              changes to reopen them.
            </p>
          ) : allReady ? (
            <p role="status" className="mb-4 flex items-center gap-2 rounded-ctl border border-success-200 bg-success-50 px-3.5 py-2.5 text-[13px] leading-5 font-medium text-success-700">
              <CheckCircleIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              All {total} systems are ready for mapping.
            </p>
          ) : (
            <div role="status" className="mb-4 rounded-ctl border border-warning-200 bg-warning-50 px-3.5 py-3">
              <p className="flex items-center gap-2 text-[13px] leading-5 font-semibold text-warning-700">
                <ExclamationTriangleIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                {waiting.length} {waiting.length === 1 ? "system needs" : "systems need"} your input before mapping
              </p>
              <ul className="m-0 mt-1.5 flex list-none flex-col gap-0.5 p-0">
                {waiting.map((source) => (
                  <li key={source.id} className="text-[13px] leading-5 text-ink-2">
                    <button
                      type="button"
                      onClick={() => jumpTo(source.id)}
                      className="rounded-ctl font-medium text-blue-700 underline-offset-2 hover:text-blue-800 hover:underline"
                    >
                      {source.name}
                    </button>
                    {" · "}needs {sourceNeeds(source).map((need) => NEED_LABEL[need]).join(", ")}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="flex flex-wrap items-end justify-between gap-3">
            <div className="min-w-0">
              <h3 className="text-[15px] leading-6 font-semibold text-ink">
                Systems AIAE found
                <span className="ml-2 text-[13px] font-medium text-ink-3 tabular-nums">{total}</span>
              </h3>
              <p className="text-[13px] leading-5 text-ink-3">
                Open a system to see where it came from and what needs it, and to
                set its owner and access.
              </p>
            </div>
            {!locked && (
              <button type="button" onClick={() => setAdding(true)} className="btn btn--secondary btn--sm">
                <PlusIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                Add data source
              </button>
            )}
          </div>

          <div className="mt-3 overflow-hidden rounded-card border border-line bg-surface">
            <div
              aria-hidden="true"
              className={`hidden gap-x-4 border-b border-line bg-n-25 px-5 py-2 lg:grid ${ROW_GRID}`}
            >
              <span className="eyebrow">System</span>
              <span className="eyebrow">Role</span>
              <span className="eyebrow">Fields</span>
              <span className="eyebrow">Owner</span>
              <span className="eyebrow">Access</span>
              <span />
            </div>

            <ul className="m-0 list-none p-0">
              {sources.map((source) => (
                <SourceRow
                  key={source.id}
                  source={source}
                  open={Boolean(open[source.id])}
                  onToggle={() => toggle(source.id)}
                  locked={locked}
                  onViewFields={setOpenFields}
                  onUploadSheet={openUpload}
                  onOwner={setOwner}
                  onAccess={setAccess}
                  onRemove={removeSource}
                />
              ))}
            </ul>
          </div>
        </section>

        <footer className="flex flex-col gap-3 border-t border-line bg-n-25 px-5 py-4 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0">
            <p className="text-[13px] leading-5 font-semibold text-ink">
              {locked
                ? "Handed on to Field mapping"
                : allReady
                  ? "Ready for Field mapping"
                  : `${waiting.length} of ${total} systems still need input`}
            </p>
            <p className="mt-0.5 max-w-[520px] text-[13px] leading-5 text-ink-3">
              {locked
                ? "Mapping starts from this list."
                : "Mapping starts from this list of systems. The Data Owner and Business Owner approve sources and mapping together, once mapping is done."}
            </p>
          </div>

          <div className="flex shrink-0 flex-col gap-2 sm:flex-row">
            <button type="button" onClick={onRequestChanges} className="btn btn--secondary">
              <ChatBubbleLeftRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Request changes
            </button>
            <button
              type="button"
              aria-disabled={!locked && !allReady}
              title={!locked && !allReady ? "Resolve the systems that need input first" : undefined}
              onClick={() => {
                if (!locked && !allReady) return;
                if (!locked) continueToMapping();
                onContinueToMapping();
              }}
              className={`btn btn--primary ${!locked && !allReady ? "opacity-60" : ""}`}
            >
              Continue to Field mapping
              <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            </button>
          </div>
        </footer>
      </article>

      <input
        ref={sheetRef}
        type="file"
        accept=".csv,.xlsx,.xls"
        className="sr-only"
        aria-label="Upload a field sheet"
        onChange={screenSheet}
      />

      {viewedSource && (
        <FieldsDrawer
          source={viewedSource}
          locked={locked}
          onClose={() => setOpenFields(null)}
          onUploadSheet={() => {
            setOpenFields(null);
            openUpload(viewedSource);
          }}
        />
      )}

      {sheetSource && (
        <SourceIntakeDrawer
          file={sheetSource}
          onChange={updateSheet}
          onClose={closeSheet}
        />
      )}

      {adding && (
        <AddSourceDrawer
          onClose={() => setAdding(false)}
          onAdd={(source) => {
            addSource({
              ...source,
              id: `src-added-${Date.now()}`,
              icon: "globe",
            });
            setAdding(false);
          }}
        />
      )}
    </div>
  );
}
