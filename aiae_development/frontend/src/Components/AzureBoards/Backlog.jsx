import { useMemo, useState } from "react";
import {
  ChevronDownIcon,
  ChevronRightIcon,
  ChevronUpIcon,
} from "@heroicons/react/24/outline";
import { boardBacklog, boardSprints } from "../../data/mockData";
import Dropdown from "../../util/Dropdown";
import Dialog from "../../util/Dialog";
import { Avatar, TypeChip } from "./BoardCard";
import { STATUS_TONE } from "./boardTones";

const ICON = { strokeWidth: 1.75 };

/** Planned rows have no board state yet, so they get their own stamp. */
const STATE_TONE = { ...STATUS_TONE, Planned: "bg-n-100 text-ink-3" };

const sprintLabel = (id) =>
  boardSprints.find((sprint) => sprint.id === id)?.name ?? "—";

const fmtDate = (iso) =>
  new Intl.DateTimeFormat("en", { month: "short", day: "numeric" }).format(
    new Date(`${iso}T12:00:00`),
  );

/** A parent's state reads from its children: all Done → Done; anything
    resolved (board item exists) → In progress; otherwise Planned. */
const stateOf = (children) => {
  const states = children.map((child) => child.state);
  if (states.length && states.every((state) => state === "Done")) return "Done";
  if (states.some((state) => state !== "Planned")) return "In progress";
  return "Planned";
};

/** The project's backlog: epic → features → stories and tasks, in one list.
    Leaves whose key matches a board item show that item's live state; the
    planned ones (a future sprint) sit where they were committed. Order is
    the reader's own arrangement, held for the session. */
export default function Backlog({
  tasks,
  members = [],
  extras,
  order = {},
  onOrder,
  onCreate,
  onOpen,
}) {
  const [expanded, setExpanded] = useState(() =>
    boardBacklog.flatMap((epic) => [
      epic.id,
      ...epic.children.map((child) => child.id),
    ]),
  );
  const [newOpen, setNewOpen] = useState(false);

  const liveByKey = useMemo(
    () => new Map(tasks.map((task) => [task.key, task])),
    [tasks],
  );

  const toggle = (id) =>
    setExpanded((current) =>
      current.includes(id) ? current.filter((own) => own !== id) : [...current, id],
    );

  const move = (parentId, keys, fromKey, dir) => {
    const at = keys.indexOf(fromKey);
    const next = at + dir;
    if (at === -1 || next < 0 || next >= keys.length) return;
    const rest = keys.filter((key) => key !== fromKey);
    rest.splice(next, 0, fromKey);
    onOrder(parentId, rest);
  };

  /** A parent's children: the ones it declares, plus anything the session
      added beneath it. The reader's order wins for the keys it knows. */
  const childrenFor = (parent) => {
    const own = [
      ...parent.children,
      ...extras
        .filter((extra) => extra.parentId === parent.id)
        .map((extra) => extra.item),
    ];
    const wanted = order[parent.id];
    if (!wanted) return own;
    const byKey = new Map(own.map((child) => [child.key, child]));
    const ordered = wanted.map((key) => byKey.get(key)).filter(Boolean);
    const seen = new Set(ordered.map((child) => child.key));
    return [...ordered, ...own.filter((child) => !seen.has(child.key))];
  };

  const resolve = (nodes) =>
    nodes.map((node) => {
      if (node.children) {
        const children = resolve(childrenFor(node));
        return { ...node, children, state: stateOf(children) };
      }
      const live = liveByKey.get(node.key);
      return { ...node, live, state: live?.status ?? "Planned" };
    });

  const tree = resolve(boardBacklog);
  const featureCount = tree.reduce(
    (total, epic) => total + epic.children.length,
    0,
  );
  const itemCount = tree.reduce(
    (total, epic) =>
      total + epic.children.reduce((sum, feature) => sum + feature.children.length, 0),
    0,
  );

  return (
    <div className="px-5 pb-5 sm:px-6">
      <section className="overflow-hidden rounded-card border border-line">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-3">
          <div>
            <p className="text-[13px] leading-5 font-semibold text-ink">
              {tree.length} epic · {featureCount} features · {itemCount} items
            </p>
            <p className="mt-0.5 text-[11px] leading-4 text-ink-3">
              Epics to tasks, as the project's process defines them. Items on
              the board resolve their live state here.
            </p>
          </div>
          <button
            type="button"
            className="btn btn--secondary btn--sm"
            onClick={() => setNewOpen(true)}
          >
            New backlog item
          </button>
        </div>

        <div>
          {tree.map((epic) => (
            <div key={epic.id} className="border-b border-line last:border-0">
              <BranchRow
                node={epic}
                depth={0}
                expanded={expanded.includes(epic.id)}
                onToggle={() => toggle(epic.id)}
              />
              {expanded.includes(epic.id) &&
                epic.children.map((feature) => (
                  <div key={feature.id}>
                    <BranchRow
                      node={feature}
                      depth={1}
                      expanded={expanded.includes(feature.id)}
                      onToggle={() => toggle(feature.id)}
                    />
                    {expanded.includes(feature.id) &&
                      feature.children.map((child, index) => (
                        <LeafRow
                          key={child.key}
                          node={child}
                          members={members}
                          first={index === 0}
                          last={index === feature.children.length - 1}
                          onOpen={() => child.live && onOpen(child.live)}
                          onMove={(dir) => {
                            const keys = feature.children.map((leaf) => leaf.key);
                            move(feature.id, keys, child.key, dir);
                          }}
                        />
                      ))}
                  </div>
                ))}
            </div>
          ))}
        </div>
      </section>

      {newOpen && (
        <NewBacklogItemDialog
          features={boardBacklog[0]?.children ?? []}
          members={members}
          onClose={() => setNewOpen(false)}
          onCreate={(data) => {
            onCreate(data);
            setNewOpen(false);
            if (data.parentId && !expanded.includes(data.parentId)) toggle(data.parentId);
          }}
        />
      )}
    </div>
  );
}

/** Each level steps in a little less on a phone, where the row has no width to
    spare, and the full amount from tablet up. */
const INDENT = "ps-[calc(12px+var(--depth)*14px)] md:ps-[calc(16px+var(--depth)*28px)]";

function BranchRow({ node, depth, expanded, onToggle }) {
  const done = node.children.filter((child) => child.state === "Done").length;

  return (
    <div
      className={`flex cursor-pointer flex-wrap items-center gap-x-2 gap-y-1 border-b border-line py-2.5 pe-3 transition-colors duration-150 hover:bg-n-25 md:flex-nowrap md:pe-4 ${INDENT}`}
      style={{ "--depth": depth }}
      onClick={onToggle}
      role="button"
      tabIndex={0}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onToggle();
        }
      }}
      aria-expanded={expanded}
    >
      {expanded ? (
        <ChevronDownIcon className="h-4 w-4 shrink-0 text-ink-3" aria-hidden="true" {...ICON} />
      ) : (
        <ChevronRightIcon className="h-4 w-4 shrink-0 text-ink-3" aria-hidden="true" {...ICON} />
      )}
      <TypeChip type={node.type} />
      <span className="shrink-0 font-mono text-[10px] leading-4 text-ink-3 md:w-14">
        {node.key}
      </span>
      <span className="min-w-0 text-[13px] leading-5 font-semibold text-ink max-md:order-last max-md:basis-full md:flex-1 md:truncate">
        {node.title}
      </span>
      <span className="ml-auto shrink-0 text-[11px] leading-4 font-medium text-ink-3 tabular-nums md:ml-0">
        {done}/{node.children.length} done
      </span>
      <span
        className={`shrink-0 rounded-sm px-2 py-1 text-[10px] leading-none font-semibold ${
          STATE_TONE[node.state] || STATE_TONE.Planned
        }`}
      >
        {node.state}
      </span>
    </div>
  );
}

function ReorderButtons({ node, first, last, onMove, className = "" }) {
  const base =
    "grid place-items-center border border-line bg-surface text-ink-2 hover:bg-n-100 disabled:pointer-events-none disabled:opacity-40";

  return (
    <span className={className}>
      <button
        type="button"
        aria-label={`Move ${node.key} up`}
        disabled={first}
        onClick={(event) => {
          event.stopPropagation();
          onMove(-1);
        }}
        className={`${base} h-5 w-5 rounded-t-sm max-lg:h-9 max-lg:w-9 max-lg:rounded-s-ctl max-lg:rounded-e-none`}
      >
        <ChevronUpIcon className="h-3 w-3 max-lg:h-4 max-lg:w-4" aria-hidden="true" {...ICON} />
      </button>
      <button
        type="button"
        aria-label={`Move ${node.key} down`}
        disabled={last}
        onClick={(event) => {
          event.stopPropagation();
          onMove(1);
        }}
        className={`${base} -mt-px h-5 w-5 rounded-b-sm max-lg:mt-0 max-lg:-ms-px max-lg:h-9 max-lg:w-9 max-lg:rounded-s-none max-lg:rounded-e-ctl`}
      >
        <ChevronDownIcon className="h-3 w-3 max-lg:h-4 max-lg:w-4" aria-hidden="true" {...ICON} />
      </button>
    </span>
  );
}

function LeafRow({ node, depth = 2, members, first, last, onOpen, onMove }) {
  const live = node.live;
  const clickable = Boolean(live);
  const member = members.find(
    (item) => item.id === (live?.assigneeId ?? node.assigneeId),
  );

  return (
    <div
      onClick={onOpen}
      role={clickable ? "button" : undefined}
      tabIndex={clickable ? 0 : undefined}
      onKeyDown={(event) => {
        if (clickable && (event.key === "Enter" || event.key === " ")) {
          event.preventDefault();
          onOpen();
        }
      }}
      aria-disabled={!clickable}
      title={clickable ? "Open work item" : "Planned — not yet on the board"}
      className={`group relative flex flex-wrap items-center gap-x-2 gap-y-1.5 border-b border-line py-2 pe-3 last:border-0 md:flex-nowrap md:pe-4 ${INDENT} ${
        clickable ? "cursor-pointer transition-colors duration-150 hover:bg-n-25" : ""
      }`}
      style={{ "--depth": depth }}
    >
      <span className="hidden w-4 shrink-0 md:block" aria-hidden="true" />
      <TypeChip type={node.type} />
      <span className="shrink-0 font-mono text-[10px] leading-4 text-ink-3 md:w-14">
        {node.key}
      </span>
      <span
        className={`min-w-0 text-[13px] leading-5 max-md:order-last max-md:basis-full md:flex-1 md:truncate ${
          clickable ? "text-ink" : "text-ink-2"
        }`}
      >
        {node.title}
      </span>
      <span className="ml-auto flex shrink-0 justify-end md:ml-0">
        <Avatar member={member} />
      </span>
      <span className="w-6 shrink-0 text-right text-[11px] leading-4 text-ink-3 tabular-nums md:w-8">
        {node.effort || ""}
      </span>
      <span className="hidden w-20 shrink-0 text-right text-[11px] leading-4 text-ink-3 md:block">
        {sprintLabel(live?.sprintId ?? node.sprintId)}
      </span>
      <span
        className={`shrink-0 rounded-sm px-2 py-1 text-center text-[10px] leading-none font-semibold md:w-20 ${
          STATE_TONE[node.state] || STATE_TONE.Planned
        }`}
      >
        {node.state}
      </span>

      {/* From desktop up the reorder buttons appear on hover; on a tablet there
          is no hover, so they sit at the end of the row. A phone row has no room
          for them beside its title, so reordering is left to larger screens. */}
      <ReorderButtons
        node={node}
        first={first}
        last={last}
        onMove={onMove}
        className="absolute top-1/2 -right-1 flex -translate-y-1/2 flex-col opacity-0 transition group-hover:opacity-100 focus-within:opacity-100 max-lg:hidden"
      />
      <ReorderButtons
        node={node}
        first={first}
        last={last}
        onMove={onMove}
        className="hidden shrink-0 md:flex lg:hidden"
      />
    </div>
  );
}

function NewBacklogItemDialog({ features, members, onClose, onCreate }) {
  const sprints = boardSprints.filter((sprint) => sprint.state !== "closed");
  const [title, setTitle] = useState("");
  const [type, setType] = useState("User Story");
  const [parentId, setParentId] = useState(features[0]?.id ?? "");
  const [sprintId, setSprintId] = useState(sprints[0]?.id ?? "");
  const [effort, setEffort] = useState(3);
  const [assigneeId, setAssigneeId] = useState(members[0]?.id ?? "");
  const [priority, setPriority] = useState("Normal");
  const parent = features.find((feature) => feature.id === parentId);
  const sprint = sprints.find((own) => own.id === sprintId);

  return (
    <Dialog
      title="Add to the backlog"
      description="Pick where it sits in the hierarchy and which sprint it is planned for."
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn btn--secondary" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" form="new-backlog-form" className="btn btn--primary">
            Add item
          </button>
        </>
      }
    >
      <form
        id="new-backlog-form"
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (title.trim())
            onCreate({ title: title.trim(), type, parentId, sprintId, effort, assigneeId, priority });
        }}
      >
        <label className="block">
          <span className="eyebrow">Title</span>
          <input
            autoFocus
            required
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder="What needs to get done?"
            className="field mt-1.5"
          />
        </label>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <span className="eyebrow">Type</span>
            <div className="mt-1.5">
              <Dropdown
                ariaLabel="Type"
                label={type}
                field
                full
                selected={type}
                items={["User Story", "Task", "Feature"].map((option) => ({
                  id: option,
                  label: option,
                  onSelect: () => setType(option),
                }))}
              />
            </div>
          </div>
          <div>
            <span className="eyebrow">Sprint</span>
            <div className="mt-1.5">
              <Dropdown
                ariaLabel="Sprint"
                label={sprint ? `${sprint.name} (${fmtDate(sprint.startISO)} – ${fmtDate(sprint.endISO)})` : "—"}
                field
                full
                selected={sprintId}
                items={sprints.map((own) => ({
                  id: own.id,
                  label: `${own.name} (${fmtDate(own.startISO)} – ${fmtDate(own.endISO)})`,
                  onSelect: () => setSprintId(own.id),
                }))}
              />
            </div>
          </div>
          <div className="sm:col-span-2">
            <span className="eyebrow">Under feature</span>
            <div className="mt-1.5">
              <Dropdown
                ariaLabel="Parent feature"
                label={parent ? `${parent.key} · ${parent.title}` : "—"}
                field
                full
                selected={parentId}
                items={features.map((feature) => ({
                  id: feature.id,
                  label: `${feature.key} · ${feature.title}`,
                  onSelect: () => setParentId(feature.id),
                }))}
              />
            </div>
          </div>
          <label className="block">
            <span className="eyebrow">Effort (points)</span>
            <input
              type="number"
              min={0}
              max={99}
              value={effort}
              onChange={(event) => setEffort(Number(event.target.value) || 0)}
              className="field mt-1.5"
            />
          </label>
          <div>
            <span className="eyebrow">Priority</span>
            <div className="mt-1.5">
              <Dropdown
                ariaLabel="Priority"
                label={priority}
                field
                full
                selected={priority}
                items={["Urgent", "High", "Normal", "Low"].map((option) => ({
                  id: option,
                  label: option,
                  onSelect: () => setPriority(option),
                }))}
              />
            </div>
          </div>
          <div className="sm:col-span-2">
            <span className="eyebrow">Assignee</span>
            <div className="mt-1.5">
              <Dropdown
                ariaLabel="Assignee"
                label={members.find((member) => member.id === assigneeId)?.name || "Unassigned"}
                field
                full
                selected={assigneeId}
                items={members.map((member) => ({
                  id: member.id,
                  label: member.name,
                  onSelect: () => setAssigneeId(member.id),
                }))}
              />
            </div>
          </div>
        </div>
      </form>
    </Dialog>
  );
}
