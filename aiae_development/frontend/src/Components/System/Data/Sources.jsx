import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowRightOnRectangleIcon,
  ArrowUpTrayIcon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  ChevronRightIcon,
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
import { directoryUsers } from "../../../data/mockData";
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

const ROLE_LABEL = { in: "Source", out: "Destination", ref: "Reference" };

/** What a system still needs, in the words the page uses. */
const NEED_LABEL = {
  fields: "its field list",
  owner: "an owner",
  access: "access confirmed",
};

const accessOf = (id) => ACCESS_OPTIONS.find((option) => option.id === id);

function fieldCountLabel(source) {
  const count = source.fields?.length ?? 0;
  return count ? `${count} ${count === 1 ? "field" : "fields"}` : "No fields supplied";
}

/**
 * One system as a card. The checkbox selects it for mapping; the rest of the
 * card opens the drawer. The card itself never expands.
 */
function SourceCard({ source, selected, disabled, onToggleSelected, onOpen }) {
  const Icon = SOURCE_ICON[source.icon] ?? DocumentIcon;
  const tone = SOURCE_TONE[source.direction] ?? SOURCE_TONE.in;
  const subtitle = `${source.system}${source.table ? ` · ${source.table}` : ""}`;

  return (
    <li
      id={`source-${source.id}`}
      className={`relative min-w-0 scroll-mt-28 rounded-card border bg-surface transition-colors ${
        selected ? "border-ai-300 shadow-sm" : "border-line hover:border-line-strong"
      }`}
    >
      <label
        className={`absolute left-3 top-4 z-10 grid h-11 w-11 place-items-center rounded-ctl ${
          disabled ? "cursor-not-allowed opacity-60" : "cursor-pointer hover:bg-n-50"
        }`}
      >
        <input
          type="checkbox"
          checked={selected}
          disabled={disabled}
          onChange={() => onToggleSelected(source.id)}
          aria-label={`Include ${source.name}`}
          className="h-5 w-5 accent-ai-600"
        />
        <span className="sr-only">Include {source.name}</span>
      </label>

      <button
        type="button"
        onClick={() => onOpen(source)}
        aria-haspopup="dialog"
        className="group flex min-h-[168px] w-full flex-col rounded-card py-4 pr-4 pl-14 text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ai-600"
      >
        <span className="flex min-w-0 items-start gap-3">
          <span
            aria-hidden="true"
            className={`grid h-9 w-9 shrink-0 place-items-center rounded-ctl ${tone}`}
          >
            <Icon className="h-[18px] w-[18px]" {...ICON} />
          </span>
          <span className="min-w-0 flex-1">
            <span className="block text-[14px] leading-5 font-semibold text-ink break-words">
              {source.name}
            </span>
            <span
              title={subtitle}
              className="mt-1 line-clamp-2 block min-h-[36px] text-[12px] leading-[18px] text-ink-2 break-words"
            >
              {subtitle}
            </span>
          </span>
          <ChevronRightIcon
            aria-hidden="true"
            className="mt-1 h-4 w-4 shrink-0 text-ink-3 transition-transform duration-150 group-hover:translate-x-0.5 group-hover:text-primary"
            {...ICON}
          />
        </span>

        <span className="mt-auto flex items-center justify-between gap-3 border-t border-line pt-3 text-[12px] leading-[18px] text-ink-3">
          <span>{ROLE_LABEL[source.direction] ?? "Source"}</span>
          <span className="shrink-0">{fieldCountLabel(source)}</span>
        </span>
      </button>
    </li>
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

  const selectedIds = useMemo(() => {
    const ids = state.selected ?? sources.map((source) => source.id);
    return ids.filter((id) => sources.some((source) => source.id === id));
  }, [sources, state.selected]);

  const toggleSelected = useCallback(
    (sourceId) =>
      update((current) => {
        const ids = current.selected ?? resolveSources(current).map((source) => source.id);
        return {
          ...current,
          selected: ids.includes(sourceId)
            ? ids.filter((id) => id !== sourceId)
            : [...ids, sourceId],
        };
      }),
    [update],
  );

  const setSelection = useCallback(
    (checked) =>
      update((current) => ({
        ...current,
        selected: checked ? resolveSources(current).map((source) => source.id) : [],
      })),
    [update],
  );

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
        selected: current.selected ? [...current.selected, source.id] : current.selected,
      })),
    [update],
  );

  const removeSource = useCallback(
    (sourceId) =>
      update((current) => ({
        ...current,
        added: current.added.filter((source) => source.id !== sourceId),
        selected: current.selected?.filter((id) => id !== sourceId) ?? null,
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
    selectedIds,
    readyCount,
    locked: state.approved,
    toggleSelected,
    setSelection,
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

/**
 * The source card opens here. The field list mirrors the prototype's card
 * panel; owner and access stay here because they feed mapping readiness.
 */
function SourceDetailDrawer({
  source,
  locked,
  onClose,
  onOwner,
  onAccess,
  onUploadSheet,
  onRemove,
}) {
  const fields = source.fields ?? [];
  const access = accessOf(source.access);

  return (
    <Drawer
      title={source.name}
      description={`${source.system}${source.table ? ` · ${source.table}` : ""} · ${
        ROLE_LABEL[source.direction] ?? "Source"
      }`}
      width={620}
      onClose={onClose}
      footer={
        <button type="button" onClick={onClose} className="btn btn--secondary">
          Close
        </button>
      }
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="tag" data-tone="info">
          {ROLE_LABEL[source.direction] ?? "Source"}
        </span>
        <span className="tag" data-tone="info">
          {fieldCountLabel(source)}
        </span>
      </div>

      <section className="mt-5">
        <h3 className="eyebrow">Fields</h3>
        {fields.length ? (
          <ul className="m-0 mt-2 grid list-none gap-2 p-0">
            {fields.map((field) => (
              <li
                key={field.id}
                className="rounded-ctl border border-line bg-n-25 px-3 py-2.5"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-[12px] font-semibold text-ink">
                    {field.id}
                  </span>
                  <span className="rounded-xs bg-n-100 px-1.5 py-0.5 font-mono text-[11px] text-ink-2">
                    {field.type || "Type not specified"}
                  </span>
                </div>
                <p className="mt-1 text-[13px] leading-5 text-ink-2">
                  {field.label || "Meaning not supplied"}
                </p>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-2 rounded-ctl border border-line bg-n-25 px-3.5 py-3 text-[13px] leading-5 text-ink-2">
            No field definitions supplied for this source.
          </p>
        )}
      </section>

      <section className="mt-5">
        <h3 className="eyebrow">Review and access</h3>
        <div className="mt-2 grid gap-3 sm:grid-cols-2">
          <label className="flex flex-col gap-1.5">
            <span className="text-[13px] leading-5 font-medium text-ink">
              Owner
            </span>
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
          </label>
          <label className="flex flex-col gap-1.5">
            <span className="text-[13px] leading-5 font-medium text-ink">
              Access
            </span>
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
          </label>
        </div>
      </section>

      {!locked && (
        <div className="mt-5 flex flex-wrap items-center gap-2 border-t border-line pt-4">
          <button
            type="button"
            onClick={onUploadSheet}
            className="btn btn--secondary btn--sm"
          >
            <ArrowUpTrayIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            {source.fromFile ? "Replace field sheet" : "Upload field sheet"}
          </button>
          {source.added && (
            <button
              type="button"
              onClick={() => onRemove(source.id)}
              className="btn btn--ghost btn--sm"
            >
              <TrashIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Remove
            </button>
          )}
        </div>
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
    selectedIds,
    readyCount,
    locked,
    toggleSelected,
    setSelection,
    setOwner,
    setAccess,
    addSource,
    removeSource,
    recordSheet,
    continueToMapping,
  } = useDataSourceState(systemId);
  const [selectedSourceId, setSelectedSourceId] = useState(null);
  const [adding, setAdding] = useState(false);
  const [sheetSource, setSheetSource] = useState(null);
  const [uploadTarget, setUploadTarget] = useState(null);
  const [uploadFile, setUploadFile] = useState(null);
  const parsedFields = useRef(null);
  const sheetRef = useRef(null);
  const selectAllRef = useRef(null);

  const openSource = useCallback((source) => setSelectedSourceId(source.id), []);
  const selectedSource = selectedSourceId
    ? sources.find((source) => source.id === selectedSourceId) ?? null
    : null;

  const total = sources.length;
  const selectedSources = sources.filter((source) => selectedIds.includes(source.id));
  const waiting = selectedSources.filter((source) => sourceNeeds(source).length > 0);
  const allSelected = total > 0 && selectedIds.length === total;
  const readyToMap = selectedSources.length > 0 && waiting.length === 0;

  useEffect(() => {
    if (selectAllRef.current) {
      selectAllRef.current.indeterminate =
        selectedIds.length > 0 && selectedIds.length < total;
    }
  }, [selectedIds.length, total]);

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
              <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-ai-500" />
              AIAE Data · Sources and mapping
            </p>
            <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              Source systems
              <span className="tag ml-2 align-middle" data-tone="info">{total}</span>
            </h2>
            <p className="mt-1.5 max-w-[680px] text-[13px] leading-5 text-ink-2">
              Select the sources to include in field mapping.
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
          ) : readyToMap ? (
            <p role="status" className="mb-4 flex items-center gap-2 rounded-ctl border border-success-200 bg-success-50 px-3.5 py-2.5 text-[13px] leading-5 font-medium text-success-700">
              <CheckCircleIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              All {selectedSources.length} selected systems are ready for mapping.
            </p>
          ) : waiting.length ? (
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
                      onClick={() => openSource(source)}
                      className="rounded-ctl font-medium text-blue-700 underline-offset-2 hover:text-blue-800 hover:underline"
                    >
                      {source.name}
                    </button>
                    {" · "}needs {sourceNeeds(source).map((need) => NEED_LABEL[need]).join(", ")}
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <p role="status" className="mb-4 rounded-ctl border border-warning-200 bg-warning-50 px-3.5 py-2.5 text-[13px] leading-5 font-medium text-warning-700">
              Select at least one source to include in field mapping.
            </p>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="min-w-0">
              <h3 className="text-[15px] leading-6 font-semibold text-ink">
                Source systems
                <span className="ml-2 text-[13px] font-medium text-ink-3 tabular-nums">{total}</span>
              </h3>
              <p className="text-[13px] leading-5 text-ink-3">
                Select a source to see its fields in a drawer. Uncheck one to
                leave it out of mapping.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <label
                className={`flex min-h-11 items-center gap-2 text-[13px] leading-5 text-ink-2 ${
                  locked ? "cursor-not-allowed opacity-60" : "cursor-pointer"
                }`}
              >
                <input
                  ref={selectAllRef}
                  type="checkbox"
                  checked={allSelected}
                  disabled={locked}
                  onChange={(event) => setSelection(event.target.checked)}
                  aria-label="Select all sources"
                  className="h-5 w-5 accent-ai-600"
                />
                Select all
              </label>
              {!locked && (
                <button type="button" onClick={() => setAdding(true)} className="btn btn--secondary btn--sm">
                  <PlusIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                  Add data source
                </button>
              )}
            </div>
          </div>

          <ul
            aria-label="Source systems"
            className="m-0 mt-3 grid list-none grid-cols-1 gap-3 p-0 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4"
          >
            {sources.map((source) => (
              <SourceCard
                key={source.id}
                source={source}
                selected={selectedIds.includes(source.id)}
                disabled={locked}
                onToggleSelected={toggleSelected}
                onOpen={openSource}
              />
            ))}
          </ul>
        </section>

        <footer className="flex flex-col gap-3 border-t border-line bg-n-25 px-5 py-4 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0">
            <p className="text-[13px] leading-5 font-semibold text-ink">Review sources</p>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
              {selectedIds.length} of {total} selected · Field mapping is next
            </p>
            {!locked && waiting.length > 0 && (
              <p className="mt-1 max-w-[520px] text-[12px] leading-5 text-warning-700">
                {waiting[0].name} needs {sourceNeeds(waiting[0]).map((need) => NEED_LABEL[need]).join(", ")}
              </p>
            )}
          </div>

          <div className="flex shrink-0 flex-col gap-2 sm:flex-row">
            <button type="button" onClick={onRequestChanges} className="btn btn--secondary">
              <ChatBubbleLeftRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Request changes
            </button>
            <button
              type="button"
              aria-disabled={!locked && !readyToMap}
              title={
                !locked && !readyToMap
                  ? selectedIds.length === 0
                    ? "Select at least one source to approve"
                    : "Resolve the systems that need input first"
                  : undefined
              }
              onClick={() => {
                if (!locked && !readyToMap) return;
                if (!locked) continueToMapping();
                onContinueToMapping();
              }}
              className={`btn btn--primary ${!locked && !readyToMap ? "opacity-60" : ""}`}
            >
              Approve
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

      {selectedSource && (
        <SourceDetailDrawer
          source={selectedSource}
          locked={locked}
          onClose={() => setSelectedSourceId(null)}
          onOwner={setOwner}
          onAccess={setAccess}
          onUploadSheet={() => {
            const target = selectedSource;
            setSelectedSourceId(null);
            openUpload(target);
          }}
          onRemove={(id) => {
            removeSource(id);
            setSelectedSourceId(null);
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
