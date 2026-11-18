import { useState } from "react";
import { PencilSquareIcon } from "@heroicons/react/24/outline";
import Dropdown from "../../../util/Dropdown";
import {
  directoryUsers,
  pendingPriorities,
  pendingTreatments,
} from "../../../data/mockData";
import { contextProgress } from "./contextProgress";
import { collectItems, isRecorded, personName } from "./pendingItems";

const ICON = { strokeWidth: 1.75 };
const NOT_RECORDED = "Not recorded";

export default function PendingInputs({ system, topics }) {
  const { pending, answers } = contextProgress.use(system.id);
  const [editingId, setEditingId] = useState(null);
  const { unknowns, decisions } = collectItems(topics, answers);
  const all = [...unknowns, ...decisions];
  const recorded = all.filter((item) => isRecorded(pending[item.id])).length;

  const save = (id, record) => {
    contextProgress.write(system.id, (current) => ({
      ...current,
      pending: { ...current.pending, [id]: record },
    }));
    setEditingId(null);
  };

  return (
    <section
      id="u-pending"
      aria-labelledby="u-pending-title"
      className="scroll-mt-28 border-t border-line bg-n-25 px-5 py-5 sm:px-6"
    >
      <header className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="min-w-0">
          <h2
            id="u-pending-title"
            className="text-[16px] leading-6 font-semibold text-ink"
          >
            Pending inputs and decisions
          </h2>
          <p className="mt-1 max-w-[640px] text-[13px] leading-5 text-ink-3">
            Recorded responsibilities keep draft work visible. They do not
            approve or release the work they affect.
          </p>
        </div>
        {all.length > 0 && (
          <span
            className="tag shrink-0"
            data-tone={recorded === all.length ? "success" : "warning"}
          >
            {recorded} of {all.length} have an owner and next action
          </span>
        )}
      </header>

      <PendingGroup
        title="Questionnaire unknowns"
        empty="No question was skipped or left as Not sure."
        items={unknowns}
        pending={pending}
        editingId={editingId}
        onEdit={setEditingId}
        onSave={save}
      />
      <PendingGroup
        title="Topic gaps and decisions"
        empty="No topic gaps or decisions are currently listed."
        items={decisions}
        pending={pending}
        editingId={editingId}
        onEdit={setEditingId}
        onSave={save}
      />
    </section>
  );
}

function PendingGroup({ title, empty, items, pending, editingId, onEdit, onSave }) {
  return (
    <div className="mt-5">
      <h3 className="eyebrow">{title}</h3>

      {items.length === 0 ? (
        <p className="mt-2 text-[13px] leading-5 text-ink-3">{empty}</p>
      ) : (
        <ul className="m-0 mt-2 flex list-none flex-col gap-2.5 p-0">
          {items.map((item) => (
            <PendingItem
              key={item.id}
              item={item}
              record={pending[item.id]}
              editing={editingId === item.id}
              onEdit={() => onEdit(item.id)}
              onCancel={() => onEdit(null)}
              onSave={(record) => onSave(item.id, record)}
            />
          ))}
        </ul>
      )}
    </div>
  );
}

function PendingItem({ item, record, editing, onEdit, onCancel, onSave }) {
  const done = isRecorded(record);
  const titleId = `pending-${item.id.replace(/[^a-z0-9]/gi, "-")}`;
  const fields = [
    ["Impact", record?.impact],
    ["Priority", record?.priority],
    ["Owner", personName(record?.ownerId)],
    ["Treatment", record?.treatment],
    ["Next action", record?.action],
  ];

  return (
    <li
      aria-labelledby={titleId}
      className="rounded-card border border-line bg-surface px-4 py-3.5"
    >
      <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2">
        <div className="min-w-0 flex-1">
          <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px] leading-4 text-ink-3">
            <span
              className="tag"
              data-tone={item.label === "Gap" ? "warning" : "info"}
            >
              {item.label}
            </span>
            {item.topic && <span>{item.topic}</span>}
          </p>
          <p
            id={titleId}
            className="mt-1.5 text-[14px] leading-5 font-semibold text-ink"
          >
            {item.title}
          </p>
          {item.text && (
            <p className="mt-0.5 text-[13px] leading-5 text-ink-3">{item.text}</p>
          )}
          <p className="mt-1 text-[12px] leading-5 text-ink-3">
            Source:{" "}
            {item.sources.length > 0
              ? item.sources.join(", ")
              : "Not covered by any document"}
          </p>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <span className="tag" data-tone={done ? "success" : "warning"}>
            {done ? "Owner and next action set" : "Needs owner and next action"}
          </span>
          {!editing && (
            <button
              type="button"
              className="btn btn--secondary btn--sm"
              onClick={onEdit}
              aria-label={`Edit pending input: ${item.title}`}
            >
              <PencilSquareIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              {record ? "Edit" : "Record"}
            </button>
          )}
        </div>
      </div>

      {editing ? (
        <PendingForm
          idPrefix={titleId}
          record={record}
          onSave={onSave}
          onCancel={onCancel}
        />
      ) : (
        <dl className="mt-3 grid grid-cols-1 gap-x-5 gap-y-2 border-t border-line pt-3 sm:grid-cols-2 lg:grid-cols-5">
          {fields.map(([label, value]) => (
            <div key={label} className="min-w-0">
              <dt className="eyebrow">{label}</dt>
              <dd
                className={`mt-0.5 text-[13px] leading-5 break-words ${
                  value ? "text-ink" : "text-ink-3"
                }`}
              >
                {value || NOT_RECORDED}
              </dd>
            </div>
          ))}
        </dl>
      )}
    </li>
  );
}

function PendingForm({ idPrefix, record, onSave, onCancel }) {
  const [draft, setDraft] = useState({
    impact: record?.impact ?? "",
    priority: record?.priority ?? "",
    ownerId: record?.ownerId ?? "",
    treatment: record?.treatment ?? "",
    action: record?.action ?? "",
  });
  const set = (key) => (event) =>
    setDraft((current) => ({ ...current, [key]: event.target.value }));
  const pick = (key, value) =>
    setDraft((current) => ({ ...current, [key]: value }));

  const submit = (event) => {
    event.preventDefault();
    onSave({
      ...draft,
      impact: draft.impact.trim(),
      action: draft.action.trim(),
    });
  };

  return (
    <form
      onSubmit={submit}
      className="mt-3 grid grid-cols-1 gap-3 border-t border-line pt-3 sm:grid-cols-2"
    >
      <div className="sm:col-span-2">
        <label htmlFor={`${idPrefix}-impact`} className="label">
          Impact
        </label>
        <input
          id={`${idPrefix}-impact`}
          className="field mt-1.5"
          value={draft.impact}
          onChange={set("impact")}
          placeholder="What work is affected?"
        />
      </div>

      <div>
        <label htmlFor={`${idPrefix}-owner`} className="label">
          Accountable person
        </label>
        <div className="mt-1.5">
          <Dropdown
            id={`${idPrefix}-owner`}
            field
            full
            ariaLabel="Accountable person"
            label={
              directoryUsers.find((person) => person.id === draft.ownerId)?.name ??
              NOT_RECORDED
            }
            selected={draft.ownerId || "none"}
            items={[
              { id: "none", label: NOT_RECORDED, onSelect: () => pick("ownerId", "") },
              ...directoryUsers.map((person) => ({
                id: person.id,
                label: person.name,
                detail: person.title,
                onSelect: () => pick("ownerId", person.id),
              })),
            ]}
          />
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div>
          <label htmlFor={`${idPrefix}-priority`} className="label">
            Priority
          </label>
          <div className="mt-1.5">
            <Dropdown
              id={`${idPrefix}-priority`}
              field
              full
              ariaLabel="Priority"
              label={draft.priority || NOT_RECORDED}
              selected={draft.priority || "none"}
              items={[
                { id: "none", label: NOT_RECORDED, onSelect: () => pick("priority", "") },
                ...pendingPriorities.map((value) => ({
                  id: value,
                  label: value,
                  onSelect: () => pick("priority", value),
                })),
              ]}
            />
          </div>
        </div>
        <div>
          <label htmlFor={`${idPrefix}-treatment`} className="label">
            Treatment
          </label>
          <div className="mt-1.5">
            <Dropdown
              id={`${idPrefix}-treatment`}
              field
              full
              ariaLabel="Treatment"
              label={draft.treatment || NOT_RECORDED}
              selected={draft.treatment || "none"}
              items={[
                { id: "none", label: NOT_RECORDED, onSelect: () => pick("treatment", "") },
                ...pendingTreatments.map((value) => ({
                  id: value,
                  label: value,
                  onSelect: () => pick("treatment", value),
                })),
              ]}
            />
          </div>
        </div>
      </div>

      <div className="sm:col-span-2">
        <label htmlFor={`${idPrefix}-action`} className="label">
          Next action
        </label>
        <input
          id={`${idPrefix}-action`}
          className="field mt-1.5"
          value={draft.action}
          onChange={set("action")}
          placeholder="How will this be resolved?"
        />
      </div>

      <div className="flex flex-wrap gap-2 sm:col-span-2">
        <button type="submit" className="btn btn--primary btn--sm">
          Save pending input
        </button>
        <button type="button" className="btn btn--secondary btn--sm" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}
