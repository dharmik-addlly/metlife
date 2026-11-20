import { useState } from "react";
import Dropdown from "../../../util/Dropdown";
import {
  CheckIcon,
  ChevronDownIcon,
  ExclamationTriangleIcon,
  LockClosedIcon,
} from "@heroicons/react/24/outline";
import { fieldMapping, mappingRequirements } from "../../../data/mockData";

const ICON = { strokeWidth: 1.75 };

const stamp = (at) =>
  new Date(at).toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    timeZone: "Asia/Kolkata",
  });

/** "Lead · Phone (E.164)": where a field lands, in words. */
const targetLabel = (ref) => {
  const [entityId, fieldId] = ref.split(".");
  const entity = fieldMapping.targets.find((item) => item.id === entityId);
  const field = entity?.fields.find((item) => item.id === fieldId);

  return entity && field ? `${entity.title} · ${field.label}` : ref;
};

const ruleOf = (id) => fieldMapping.transforms.find((rule) => rule.id === id);

const requirementsFor = (to) => mappingRequirements[to.split(".")[0]] ?? [];

function RequirementChips({ ids }) {
  if (!ids.length) return null;

  return (
    <span className="inline-flex flex-wrap items-center gap-1">
      {ids.map((id) => (
        <span
          key={id}
          title="The requirement this mapping serves"
          className="rounded-xs bg-n-100 px-1.5 py-0.5 font-mono text-[11px] leading-4 font-medium text-ink-2"
        >
          {id}
        </span>
      ))}
    </span>
  );
}

/** What was decided about a field with no mapping, and who decided it. */
function Decision({ decision, label, onUndo, locked }) {
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
      <span className="tag" data-tone={decision.kind === "map" ? "success" : "info"}>
        {decision.kind === "map" ? "Mapped" : "Left out"}
      </span>
      <span className="min-w-0 text-[13px] leading-5 text-ink">
        {decision.kind === "map" ? label(decision.to) : decision.reason}
      </span>
      <span className="text-[12px] leading-4 text-ink-3">
        {decision.by} · {stamp(decision.at)}
      </span>
      {!locked && (
        <button type="button" onClick={onUndo} className="btn btn--ghost btn--sm">
          Undo
        </button>
      )}
    </div>
  );
}

/**
 * Deciding a field that has no mapping: choose where it goes, or record why it
 * is not used. A reason is required, so "leave out" is a decision, not a skip.
 */
function Decide({ id, options, placeholder, leaveLabel, onDecide }) {
  const [leaving, setLeaving] = useState(false);
  const [reason, setReason] = useState("");

  return (
    <div className="flex min-w-0 flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <div className="min-w-0 max-w-[320px] flex-1">
          <Dropdown
            id={`${id}-pick`}
            field
            full
            ariaLabel={placeholder}
            label={placeholder}
            items={options.flatMap((group) =>
              group.items.map((item) => ({
                id: item.ref,
                label: item.label,
                detail: group.label,
                onSelect: () => onDecide({ kind: "map", to: item.ref }),
              })),
            )}
          />
        </div>
        {!leaving && (
          <button type="button" onClick={() => setLeaving(true)} className="btn btn--secondary btn--sm">
            {leaveLabel}
          </button>
        )}
      </div>

      {leaving && (
        <div className="flex flex-wrap items-center gap-2">
          <label htmlFor={`${id}-reason`} className="sr-only">
            Why
          </label>
          <input
            id={`${id}-reason`}
            className="field min-w-0 max-w-[420px] flex-1"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            placeholder="Why? For example: not needed for the POC"
          />
          <button
            type="button"
            disabled={!reason.trim()}
            onClick={() => onDecide({ kind: "leave-out", reason: reason.trim() })}
            className="btn btn--primary btn--sm"
          >
            Save
          </button>
          <button type="button" onClick={() => setLeaving(false)} className="btn btn--ghost btn--sm">
            Cancel
          </button>
        </div>
      )}
    </div>
  );
}

/** One mapping out of a source field: where it goes, by what rule, and what to do about it. */
function EdgeLine({ edge, logged, locked, onAccept, onOpen }) {
  const rule = (edge.via ?? []).map(ruleOf).filter(Boolean);

  return (
    <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-1.5">
      <div className="min-w-0 flex-[1_1_16rem]">
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] leading-5 text-ink">
          <span aria-hidden="true" className="text-ink-3">→</span>
          <span className="font-medium">{targetLabel(edge.to)}</span>
          <RequirementChips ids={requirementsFor(edge.to)} />
        </p>
        {rule.length > 0 && (
          <p className="mt-0.5 text-[12px] leading-4 text-ink-3">
            Rule: {rule.map((item) => item.title).join(", ")}
          </p>
        )}
        {logged && (
          <p className="mt-0.5 text-[12px] leading-4 text-ink-3">
            Reviewed by {logged.by} · {stamp(logged.at)}
          </p>
        )}
      </div>

      <div className="flex shrink-0 flex-wrap items-center gap-1.5">
        {edge.status === "conflict" ? (
          <span className="tag" data-tone="danger">Conflict</span>
        ) : edge.status === "suggested" ? (
          <span className="tag" data-tone="ai">AI · {edge.confidence}%</span>
        ) : (
          <span className="tag" data-tone="success">Confirmed</span>
        )}

        {edge.status === "suggested" && !locked && (
          <button type="button" onClick={() => onAccept(edge)} className="btn btn--secondary btn--sm">
            <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            Accept
          </button>
        )}
        <button
          type="button"
          onClick={() => onOpen(edge)}
          className={`btn btn--sm ${edge.status === "conflict" && !locked ? "btn--secondary" : "btn--ghost"}`}
        >
          {edge.status === "conflict" && !locked ? "Resolve" : "Details"}
        </button>
      </div>
    </div>
  );
}

/**
 * Every source field, system by system, with where it goes and what is left to
 * decide. The diagram is the overview; this is where each field is settled.
 */
export default function MappingList({
  groups,
  edges,
  decisions,
  log,
  requiredTargets,
  targetOptions,
  sourceOptions,
  locked,
  onAccept,
  onOpen,
  onDecide,
  onUndo,
}) {
  const [onlyOpen, setOnlyOpen] = useState(false);

  const edgesFrom = (ref) => edges.filter((edge) => edge.from === ref);
  const fieldOpen = (ref) => {
    const mine = edgesFrom(ref);
    if (mine.length === 0) return !decisions[ref];
    return mine.some((edge) => edge.status === "suggested" || edge.status === "conflict");
  };

  const sourceLabel = (ref) => {
    const [groupId, fieldId] = ref.split(".");
    const group = groups.find((item) => item.id === groupId);
    const field = group?.fields.find((item) => item.id === fieldId);

    return group && field ? `${group.title} · ${field.label}` : ref;
  };

  return (
    <div className="px-5 py-5 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-[640px] text-[13px] leading-5 text-ink-3">
          Every source field and where it lands. Accept AIAE&rsquo;s matches, settle
          conflicts, and decide the fields that have no target.
        </p>
        <label className="flex cursor-pointer items-center gap-2 text-[13px] leading-5 text-ink-2">
          <input
            type="checkbox"
            checked={onlyOpen}
            onChange={(event) => setOnlyOpen(event.target.checked)}
            className="h-4 w-4 accent-[var(--blue-700)]"
          />
          Only what needs a decision
        </label>
      </div>

      <div className="mt-4 flex flex-col gap-3">
        {groups.map((group) => {
          const rows = group.fields.filter((field) => !onlyOpen || fieldOpen(`${group.id}.${field.id}`));
          const openCount = group.fields.filter((field) => fieldOpen(`${group.id}.${field.id}`)).length;

          if (onlyOpen && rows.length === 0) return null;

          return (
            <details key={group.id} open className="group overflow-hidden rounded-card border border-line bg-surface">
              <summary className="flex cursor-pointer list-none flex-wrap items-center gap-x-3 gap-y-1 border-b border-line bg-n-25 px-4 py-3">
                <span className="text-[14px] leading-5 font-semibold text-ink">{group.title}</span>
                <span className="text-[12px] leading-4 text-ink-3">
                  {group.fields.length} fields
                </span>
                {group.added && <span className="tag" data-tone="info">Added on Sources</span>}
                {openCount > 0 ? (
                  <span className="tag" data-tone="warning">{openCount} to decide</span>
                ) : (
                  <span className="tag" data-tone="success">All settled</span>
                )}
                <ChevronDownIcon
                  className="ml-auto h-4 w-4 shrink-0 text-ink-3 transition-transform duration-150 group-open:rotate-180"
                  aria-hidden="true"
                  {...ICON}
                />
              </summary>

              {group.fields.length === 0 ? (
                <p className="px-4 py-3 text-[13px] leading-5 text-ink-3">
                  No fields yet. Add a field sheet on the Sources tab and they will appear here.
                </p>
              ) : (
                <ul className="m-0 list-none p-0">
                  {rows.map((field) => {
                    const ref = `${group.id}.${field.id}`;
                    const mine = edgesFrom(ref);
                    const decision = decisions[ref];

                    return (
                      <li
                        key={field.id}
                        id={`field-${group.id}-${field.id}`}
                        className="grid gap-x-4 gap-y-2 border-b border-line px-4 py-3 last:border-b-0 lg:grid-cols-[minmax(0,230px)_minmax(0,1fr)]"
                      >
                        <div className="min-w-0">
                          <p className="flex flex-wrap items-center gap-x-2 text-[13px] leading-5 font-semibold text-ink">
                            {field.label}
                            {field.pii && (
                              <span className="tag" data-tone="warning">
                                <LockClosedIcon className="h-3 w-3 shrink-0" aria-hidden="true" {...ICON} />
                                PII
                              </span>
                            )}
                          </p>
                          <p className="font-mono text-[12px] leading-4 text-ink-3">
                            {field.id} · {field.type}
                          </p>
                        </div>

                        <div className="flex min-w-0 flex-col gap-2.5">
                          {mine.map((edge) => (
                            <EdgeLine
                              key={edge.id}
                              edge={edge}
                              logged={log[edge.id]}
                              locked={locked}
                              onAccept={onAccept}
                              onOpen={onOpen}
                            />
                          ))}

                          {mine.length === 0 &&
                            (decision ? (
                              <Decision
                                decision={decision}
                                label={targetLabel}
                                locked={locked}
                                onUndo={() => onUndo(ref)}
                              />
                            ) : (
                              <>
                                <p className="flex items-center gap-1.5 text-[13px] leading-5 font-medium text-warning-700">
                                  <ExclamationTriangleIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                                  No target yet
                                </p>
                                {!locked && (
                                  <Decide
                                    id={`decide-${group.id}-${field.id}`}
                                    options={targetOptions}
                                    placeholder="Choose a target field…"
                                    leaveLabel="Leave out"
                                    onDecide={(next) => onDecide(ref, next)}
                                  />
                                )}
                              </>
                            ))}
                        </div>
                      </li>
                    );
                  })}
                </ul>
              )}
            </details>
          );
        })}

        {requiredTargets.length > 0 && (!onlyOpen || requiredTargets.some((item) => !decisions[item.ref])) && (
          <section className="overflow-hidden rounded-card border border-danger-200 bg-surface">
            <header className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-danger-200 bg-danger-50 px-4 py-3">
              <ExclamationTriangleIcon className="h-4 w-4 shrink-0 text-danger-600" aria-hidden="true" {...ICON} />
              <h3 className="text-[14px] leading-5 font-semibold text-danger-700">
                Required fields with no source
              </h3>
              <span className="text-[12px] leading-4 text-danger-700">
                The data model needs these. Nothing feeds them yet.
              </span>
            </header>
            <ul className="m-0 list-none p-0">
              {requiredTargets
                .filter((item) => !onlyOpen || !decisions[item.ref])
                .map((item) => {
                  const decision = decisions[item.ref];

                  return (
                    <li
                      key={item.ref}
                      className="grid gap-x-4 gap-y-2 border-b border-line px-4 py-3 last:border-b-0 lg:grid-cols-[minmax(0,230px)_minmax(0,1fr)]"
                    >
                      <div className="min-w-0">
                        <p className="flex flex-wrap items-center gap-x-2 text-[13px] leading-5 font-semibold text-ink">
                          {item.label}
                          <RequirementChips ids={requirementsFor(item.ref)} />
                        </p>
                        <p className="text-[12px] leading-4 text-ink-3">{item.system}</p>
                      </div>
                      <div className="flex min-w-0 flex-col gap-2">
                        <p className="text-[13px] leading-5 text-ink-2">{item.why}</p>
                        {decision ? (
                          <Decision
                            decision={decision}
                            label={sourceLabel}
                            locked={locked}
                            onUndo={() => onUndo(item.ref)}
                          />
                        ) : (
                          !locked && (
                            <Decide
                              id={`decide-${item.ref.replace(".", "-")}`}
                              options={sourceOptions}
                              placeholder="Use a source field…"
                              leaveLabel="Hold, with a reason"
                              onDecide={(next) => onDecide(item.ref, next)}
                            />
                          )
                        )}
                      </div>
                    </li>
                  );
                })}
            </ul>
          </section>
        )}
      </div>
    </div>
  );
}
