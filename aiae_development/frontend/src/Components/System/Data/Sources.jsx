import { useCallback, useMemo, useRef, useState } from "react";
import {
  ArrowRightIcon,
  ArrowRightOnRectangleIcon,
  ArrowUpTrayIcon,
  Bars3BottomLeftIcon,
  ChatBubbleLeftRightIcon,
  CheckIcon,
  DocumentIcon,
  EnvelopeIcon,
  ExclamationTriangleIcon,
  GlobeAltIcon,
  LockClosedIcon,
  PlusIcon,
  ShieldCheckIcon,
  SparklesIcon,
  TableCellsIcon,
} from "@heroicons/react/24/outline";
import Drawer from "../../../util/Drawer";
import { sourcesProgress } from "./dataProgress";
import { dataSources } from "../../../data/mockData";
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
};

const directionLabel = (source) =>
  source.direction === "out" ? "Destination" : "Ingestion Source";

function StatusChip({ confirmed, added }) {
  if (confirmed) {
    return (
      <span className="tag shrink-0" data-tone="success">
        <CheckIcon className="h-3 w-3 shrink-0" aria-hidden="true" {...ICON} />
        {added ? "Added by you" : "Confirmed"}
      </span>
    );
  }

  return (
    <span className="tag shrink-0" data-tone="ai">
      <SparklesIcon className="h-3 w-3 shrink-0" aria-hidden="true" {...ICON} />
      AI Discovered
    </span>
  );
}

function SchemaRow({ source, onViewFields, onUploadSheet, locked }) {
  const fieldCount = source.fields?.length || source.fieldCount || 0;
  const fieldLabel = source.fieldLabel ?? "fields";

  return (
    <div className="mt-3 flex flex-wrap items-center justify-between gap-x-3 gap-y-2 border-t border-line pt-3">
      <span className="flex items-center gap-1.5 text-[13px] leading-5 text-ink-2">
        {source.fromFile ? (
          <TableCellsIcon
            className="h-3.5 w-3.5 shrink-0 text-ink-3"
            aria-hidden="true"
            {...ICON}
          />
        ) : (
          <DocumentIcon
            className="h-3.5 w-3.5 shrink-0 text-ink-3"
            aria-hidden="true"
            {...ICON}
          />
        )}
        {source.sheetPending ? (
          <span>
            <strong className="font-semibold text-ink">Sheet attached</strong> ·
            AIAE extracts fields next
          </span>
        ) : source.fields?.length ? (
          <span>
            <strong className="font-semibold text-ink">
              {fieldCount} {fieldLabel}
            </strong>{" "}
            extracted
          </span>
        ) : fieldCount ? (
          <span>
            <strong className="font-semibold text-ink">
              {fieldCount} {fieldLabel}
            </strong>{" "}
            expected · sheet not uploaded
          </span>
        ) : (
          <span>No fields yet</span>
        )}
      </span>

      <div className="flex flex-wrap items-center gap-1">
        <button
          type="button"
          onClick={() => onViewFields(source)}
          className="btn btn--ghost btn--sm"
        >
          <Bars3BottomLeftIcon
            className="h-3.5 w-3.5 shrink-0"
            aria-hidden="true"
            {...ICON}
          />
          View fields
        </button>

        {!locked && (
          <button
            type="button"
            onClick={() => onUploadSheet(source)}
            className="btn btn--ghost btn--sm"
          >
            <ArrowUpTrayIcon
              className="h-3.5 w-3.5 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            {source.fromFile ? "Replace sheet" : "Upload sheet"}
          </button>
        )}
      </div>
    </div>
  );
}

function SourceCard({
  source,
  confirmed,
  locked,
  onConfirm,
  onUnconfirm,
  onViewFields,
  onUploadSheet,
}) {
  const Icon = SOURCE_ICON[source.icon] ?? DocumentIcon;
  const tone = SOURCE_TONE[source.direction] ?? SOURCE_TONE.in;

  return (
    <article
      aria-labelledby={`source-${source.id}-name`}
      className={`flex flex-col rounded-card border bg-surface transition-colors duration-150 ${
        confirmed
          ? "border-success-200"
          : "border-line hover:border-line-strong"
      }`}
    >
      <header className="flex items-start gap-3 p-4">
        <span
          aria-hidden="true"
          className={`grid h-9 w-9 shrink-0 place-items-center rounded-ctl ${tone}`}
        >
          <Icon className="h-[18px] w-[18px]" {...ICON} />
        </span>

        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="text-[11px] leading-4 font-semibold tracking-[0.06em] text-ink-3 uppercase">
              {directionLabel(source)}
            </span>
            <StatusChip confirmed={confirmed} added={source.added} />
          </div>

          <h3
            id={`source-${source.id}-name`}
            className="mt-1 text-[15px] leading-6 font-semibold text-ink"
          >
            {source.name}
          </h3>
          <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
            {source.system}
            {source.table ? ` · ${source.table}` : ""}
          </p>
        </div>
      </header>

      <div className="px-4">
        <div className="flex flex-wrap items-center gap-2 border-t border-line pt-3">
          <span className="flex items-center gap-1.5 text-[13px] leading-5 text-ink-2">
            <DocumentIcon
              className="h-3.5 w-3.5 shrink-0 text-ink-3"
              aria-hidden="true"
              {...ICON}
            />
            Extracted from:
          </span>
          {source.cite ? (
            <span className="inline-flex items-center gap-1.5 rounded-xs bg-blue-50 px-2 py-1 text-[12px] leading-4 text-blue-800">
              <DocumentIcon
                className="h-3.5 w-3.5 shrink-0 text-blue-600"
                aria-hidden="true"
                {...ICON}
              />
              {source.cite}
            </span>
          ) : (
            <span className="text-[13px] leading-5 text-ink-3">
              Context documents
            </span>
          )}
        </div>

        <SchemaRow
          source={source}
          locked={locked}
          onViewFields={onViewFields}
          onUploadSheet={onUploadSheet}
        />

        {source.gap && (
          <p className="mt-3 flex items-start gap-2 rounded-ctl border border-warning-200 bg-warning-50 px-3 py-2.5 text-[13px] leading-5 text-ink-2">
            <ExclamationTriangleIcon
              className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning-600"
              aria-hidden="true"
              {...ICON}
            />
            {source.gap}
          </p>
        )}
      </div>

      <footer className="mt-auto flex flex-wrap items-center justify-between gap-2 border-t border-line px-4 py-3">
        <span className="text-[13px] leading-5 text-ink-3">
          {source.owner ? (
            <>
              Owner: <span className="text-ink-2">{source.owner}</span>
            </>
          ) : (
            <span className="text-ink-3">No assigned owner</span>
          )}
        </span>

        {!locked &&
          (confirmed ? (
            <button
              type="button"
              onClick={() => onUnconfirm(source.id)}
              className="btn btn--ghost btn--sm"
            >
              Undo
            </button>
          ) : (
            <button
              type="button"
              onClick={() => onConfirm(source.id)}
              className="btn btn--secondary btn--sm"
            >
              <CheckIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Confirm source
            </button>
          ))}
      </footer>
    </article>
  );
}


function SchemaHeading({ source }) {
  return (
    <p className="mb-3 text-[13px] leading-5 text-ink-2">
      {source.sheetPending
        ? `Sheet attached from ${source.cite ?? "your upload"}. AIAE will extract its columns next; confirm the source to continue.`
        : source.fields?.length
          ? `Fields extracted by AIAE from ${source.cite ?? "uploaded documents"}.`
          : "This system was identified in your documents, but its detailed field list has not been uploaded yet."}
    </p>
  );
}

const dataSourceProgress = sourcesProgress;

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
  const [state, setState] = useState(() => dataSourceProgress.read(systemId));

  const update = useCallback(
    (mutate) => {
      const next = mutate(dataSourceProgress.read(systemId));
      dataSourceProgress.write(systemId, next);
      setState(next);
    },
    [systemId],
  );

  const sources = useMemo(
    () => {
      const sheets = state.sheets ?? {};
      return [...dataSources.sources, ...state.added].map((source) => {
        const sheet = sheets[source.id];
        if (!sheet) return source;

        return {
          ...source,
          cite: sheet.name,
          fromFile: true,
          fields: sheet.fields?.length ? sheet.fields : source.fields,
          fieldCount: sheet.fields?.length || source.fieldCount,
          sheetPending: sheet.pending,
        };
      });
    },
    [state.added, state.sheets],
  );
  const confirmed = sources.filter(
    (source) => source.added || state.confirmed.includes(source.id),
  ).length;
  const allConfirmed = confirmed === sources.length && sources.length > 0;

  const confirmSource = useCallback(
    (sourceId) =>
      update((current) =>
        current.confirmed.includes(sourceId)
          ? current
          : { ...current, confirmed: [...current.confirmed, sourceId] },
      ),
    [update],
  );

  const unconfirmSource = useCallback(
    (sourceId) =>
      update((current) => ({
        ...current,
        confirmed: current.confirmed.filter((id) => id !== sourceId),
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

  const recordSheet = useCallback(
    (sourceId, sheet) =>
      update((current) => ({
        ...current,
        sheets: { ...(current.sheets || {}), [sourceId]: sheet },
      })),
    [update],
  );

  const approveAndStartMapping = useCallback(
    () =>
      update((current) => ({
        ...current,
        confirmed: sources.map((source) => source.id),
        approved: true,
        mapping: true,
      })),
    [update, sources],
  );

  const beginMapping = useCallback(
    () =>
      update((current) =>
        current.mapping ? current : { ...current, mapping: true },
      ),
    [update],
  );

  return {
    sources,
    confirmed,
    allConfirmed,
    approved: state.approved,
    beginMapping,
    percent: sources.length
      ? Math.round((confirmed / sources.length) * 100)
      : 0,
    isConfirmed: (source) =>
      source.added === true || state.confirmed.includes(source.id),
    confirmSource,
    unconfirmSource,
    addSource,
    recordSheet,
    approveAndStartMapping,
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
          columns in the next extraction step; confirm the source to continue.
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
      owner: "",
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
    confirmed,
    allConfirmed,
    approved,
    isConfirmed,
    confirmSource,
    unconfirmSource,
    addSource,
    recordSheet,
    approveAndStartMapping,
    beginMapping,
  } = useDataSourceState(systemId);

  const [openFields, setOpenFields] = useState(null);
  const [adding, setAdding] = useState(false);
  const [sheetSource, setSheetSource] = useState(null);
  const [uploadTarget, setUploadTarget] = useState(null);
  const [uploadFile, setUploadFile] = useState(null);
  const parsedFields = useRef(null);
  const sheetRef = useRef(null);

  const locked = approved;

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

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-ai-500"
              />
              AIAE Data Design · Phase 3
            </p>

            <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              Source schemas
              <span className="tag ml-2 align-middle" data-tone="info">Reference only</span>
            </h2>
            <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
              Discovered from your documents · {sources.length} business data
              systems identified. AIAE reads these schemas only; the data it
              designs and tests with is synthetic, in Synthetic data.
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2 lg:flex">
            <Stat label="Systems" value={sources.length} />
            <Stat label="Confirmed" value={`${confirmed}/${sources.length}`} />
            <Stat
              label="Status"
              value={approved ? "Approved" : allConfirmed ? "Confirmed" : "Draft"}
              tone={approved || allConfirmed ? "approved" : true}
            />
          </dl>
        </header>

        <section className="border-t border-line px-5 pt-6 pb-6 sm:px-8">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="text-[15px] leading-4 font-semibold text-ink">
                  Discovered Systems
                </span>
                <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-n-100 text-[12px] leading-none font-semibold text-ink-2 tabular-nums">
                  {sources.length}
                </span>
              </div>
              <p className="mt-1 text-[13px] leading-5 text-ink-2">
                Review schemas extracted from documents, upload missing field
                sheets (.xlsx/.csv), and confirm each system.
              </p>
            </div>

            {!approved && (
              <button
                type="button"
                onClick={() => setAdding(true)}
                className="btn btn--secondary btn--sm"
              >
                <PlusIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
                Add data source
              </button>
            )}
          </div>

          <div className="mt-4 grid grid-cols-1 gap-3 lg:grid-cols-2">
            {sources.map((source) => (
              <SourceCard
                key={source.id}
                source={source}
                confirmed={isConfirmed(source)}
                locked={locked}
                onConfirm={confirmSource}
                onUnconfirm={unconfirmSource}
                onViewFields={setOpenFields}
                onUploadSheet={openUpload}
              />
            ))}
          </div>
        </section>

        <footer className="flex flex-col gap-3 border-t border-line px-5 py-4 sm:px-8 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0">
            <p className="text-[13px] leading-5 font-semibold text-ink">
              {approved
                ? "Data sources approved"
                : allConfirmed
                  ? "All sources confirmed"
                  : "Review & sign off"}
            </p>
            <p className="mt-0.5 max-w-[420px] text-[13px] leading-5 text-ink-3">
              {approved
                ? `All ${confirmed} data systems verified and locked. Ready for Field Mapping.`
                : allConfirmed
                  ? "Approve to lock these data sources and start Field Mapping."
                  : "Confirm each source, or approve all to lock them and start Field Mapping."}
            </p>
          </div>

          <div className="flex shrink-0 flex-col gap-2 sm:flex-row">
            {!approved && (
              <button
                type="button"
                onClick={onRequestChanges}
                className="btn btn--secondary"
              >
                <ChatBubbleLeftRightIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
                Request changes
              </button>
            )}

            {approved ? (
              <button
                type="button"
                onClick={() => {
                  beginMapping();
                  onContinueToMapping();
                }}
                className="btn btn--primary"
              >
                Continue to Field Mapping
                <ArrowRightIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
              </button>
            ) : (
              <button
                type="button"
                onClick={() => {
                  approveAndStartMapping();
                  onContinueToMapping();
                }}
                className="btn btn--approve"
              >
                <CheckIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
                Approve sources &amp; continue
                <ArrowRightIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
              </button>
            )}
          </div>
        </footer>
      </article>

      <input
        ref={sheetRef}
        type="file"
        accept=".xlsx,.xls,.csv"
        className="sr-only"
        aria-label="Upload field sheet"
        onChange={screenSheet}
      />

      {sheetSource && (
        <SourceIntakeDrawer
          file={sheetSource}
          onChange={updateSheet}
          onClose={closeSheet}
        />
      )}

      {openFields && (
        <FieldsDrawer
          source={openFields}
          locked={locked}
          onClose={() => setOpenFields(null)}
          onUploadSheet={() => {
            setOpenFields(null);
            openUpload(openFields);
          }}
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
