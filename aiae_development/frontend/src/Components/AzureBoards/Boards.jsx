import { useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  PlusIcon,
  ClockIcon,
  UserPlusIcon,
  SparklesIcon,
  Squares2X2Icon,
  QueueListIcon,
  TrashIcon,
  ViewColumnsIcon,
  ChartPieIcon,
  RocketLaunchIcon,
  ClipboardDocumentListIcon,
  ArrowTopRightOnSquareIcon,
  ArrowPathIcon,
  LinkIcon,
} from "@heroicons/react/24/outline";
import {
  boardProject,
  aiTasksFor,
  boardColumns,
  boardMembers,
  boardLabels,
  boardSprints,
  boardBacklog,
  workItemTypes,
} from "../../data/mockData";
import FilterBar from "../../util/FilterBar";
import Dropdown from "../../util/Dropdown";
import Drawer from "../../util/Drawer";
import Dialog from "../../util/Dialog";
import Toast from "../../util/Toast";
import Backlog from "./Backlog";
import Sprints from "./Sprints";
import Reports from "./Reports";
import BoardCard, { Avatar, Priority, TypeChip } from "./BoardCard";
import { STATUS_TONE } from "./boardTones";
import { enablerStore, enablerTasks } from "../System/enablerProgress";
import { enablerNeeded } from "../../data/mockData";

const fmtDate = (iso) =>
  new Intl.DateTimeFormat("en", { month: "short", day: "numeric" }).format(
    new Date(`${iso}T12:00:00`),
  );

const sprintLabel = (id) => {
  const sprint = boardSprints.find((own) => own.id === id);
  return sprint ? `${sprint.name} · ${fmtDate(sprint.startISO)} – ${fmtDate(sprint.endISO)}` : "No sprint";
};

/** Resolve a backlog parent (feature or the epic) for the read-only field. */
const parentOf = (parentId) => {
  for (const epic of boardBacklog) {
    for (const feature of epic.children) {
      if (feature.id === parentId) return { key: feature.key, title: feature.title };
      const leaf = feature.children.find((child) => child.id === parentId);
      if (leaf) return { key: leaf.key, title: leaf.title };
    }
  }
  return null;
};

const ICON = { strokeWidth: 1.75 };

const TABS = [
  { id: "board", label: "Board", icon: ViewColumnsIcon },
  { id: "backlog", label: "Backlog", icon: ClipboardDocumentListIcon },
  { id: "sprints", label: "Sprints", icon: RocketLaunchIcon },
  { id: "reports", label: "Reports", icon: ChartPieIcon },
];

const filterFields = [
  {
    key: "q",
    type: "search",
    label: "Search tasks",
    placeholder: "Search by title, ID or label",
  },
  {
    key: "ticketOwner",
    type: "select",
    label: "Ticket owner",
    options: ["All tickets", "MetLife", "AIAE", "Team-created"],
  },
  {
    key: "status",
    type: "select",
    label: "Status",
    options: ["All statuses", ...boardColumns.map((column) => column.title)],
  },
  {
    key: "type",
    type: "select",
    label: "Type",
    options: ["All types", ...workItemTypes, "Enabler"],
  },
  {
    key: "label",
    type: "select",
    label: "Label",
    options: ["All labels", ...Object.keys(boardLabels)],
  },
  {
    key: "priority",
    type: "select",
    label: "Priority",
    options: ["All priorities", "Urgent", "High", "Normal", "Low"],
  },
  {
    key: "assignee",
    type: "select",
    label: "Assignee",
    options: ["Everyone", ...boardMembers.map((member) => member.name)],
  },
];

const defaultFilters = {
  q: "",
  ticketOwner: "All tickets",
  status: "All statuses",
  type: "All types",
  label: "All labels",
  priority: "All priorities",
  assignee: "Everyone",
};

/** The sprints a work item can still be put in, labelled with their dates. */
const openSprintItems = (onPick, { withNone = false } = {}) => [
  ...boardSprints
    .filter((sprint) => sprint.state !== "closed")
    .map((sprint) => ({
      id: sprint.id,
      label: sprintLabel(sprint.id),
      onSelect: () => onPick(sprint.id),
    })),
  ...(withNone ? [{ id: "none", label: "No sprint", onSelect: () => onPick(null) }] : []),
];

const PRIORITIES = ["Urgent", "High", "Normal", "Low"];

function Field({ label, children }) {
  return (
    <div>
      <span className="eyebrow">{label}</span>
      <div className="mt-1.5">{children}</div>
    </div>
  );
}

function TaskDrawer({ task, members, onClose, onSave, onDelete }) {
  const [draft, setDraft] = useState(task);
  const [newComment, setNewComment] = useState("");

  // AIAE-generated items belong to the lifecycle; only hand-added tasks can
  // be removed from the board.
  const deletable = task.source === "person";
  const assignee = members.find((member) => member.id === draft.assigneeId);
  const parent = draft.parentId ? parentOf(draft.parentId) : null;
  const update = (key, value) => setDraft((current) => ({ ...current, [key]: value }));
  const addComment = () => {
    if (!newComment.trim()) return;
    update("comments", [...(draft.comments ?? []), { authorId: null, at: "Just now", text: newComment.trim() }]);
    setNewComment("");
  };

  return (
    <Drawer
      title="Edit work item"
      description={`${draft.key} · ${draft.type}`}
      width={520}
      onClose={onClose}
      footer={
        <>
          {deletable && (
            <button type="button" className="btn btn--danger mr-auto" onClick={() => onDelete(draft)}>
              <TrashIcon className="h-4 w-4" {...ICON} />
              Delete task
            </button>
          )}
          {draft.url && (
            <a href={draft.url} target="_blank" rel="noreferrer" className="btn btn--secondary">
              <ArrowTopRightOnSquareIcon className="h-4 w-4" {...ICON} />
              Azure DevOps
            </a>
          )}
          <button type="button" className="btn btn--secondary" onClick={onClose}>Cancel</button>
          <button type="button" className="btn btn--primary" onClick={() => onSave(draft)}>Save changes</button>
        </>
      }
    >
      <div className="space-y-5">
        <label className="block">
          <span className="eyebrow">Title</span>
          <input className="field mt-1.5" value={draft.title} onChange={(event) => update("title", event.target.value)} />
        </label>
        <label className="block">
          <span className="eyebrow">Description</span>
          <textarea rows={4} className="field mt-1.5 resize-y" value={draft.description} onChange={(event) => update("description", event.target.value)} />
        </label>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Status">
            <Dropdown ariaLabel="Status" label={draft.status} field full selected={draft.status} items={boardColumns.map((column) => ({ id: column.title, label: column.title, onSelect: () => update("status", column.title) }))} />
          </Field>
          <Field label="Type">
            <Dropdown ariaLabel="Type" label={draft.type} field full selected={draft.type} items={workItemTypes.map((type) => ({ id: type, label: type, onSelect: () => update("type", type) }))} />
          </Field>
          <Field label="Priority">
            <Dropdown ariaLabel="Priority" label={draft.priority} field full selected={draft.priority} items={PRIORITIES.map((priority) => ({ id: priority, label: priority, onSelect: () => update("priority", priority) }))} />
          </Field>
          <Field label="Sprint">
            <Dropdown ariaLabel="Sprint" label={sprintLabel(draft.sprintId)} field full selected={draft.sprintId ?? "none"} items={openSprintItems((id) => update("sprintId", id), { withNone: true })} />
          </Field>
          <Field label="Assignee">
            <Dropdown ariaLabel="Assignee" label={assignee?.name || "Unassigned"} field full selected={draft.assigneeId} items={members.map((member) => ({ id: member.id, label: member.name, onSelect: () => update("assigneeId", member.id) }))} />
          </Field>
          <label className="block">
            <span className="eyebrow">Effort (story points)</span>
            <input type="number" min={0} max={99} className="field mt-1.5" value={draft.effort || 0} onChange={(event) => update("effort", Number(event.target.value) || 0)} />
          </label>
          <label className="block">
            <span className="eyebrow">Due date</span>
            <input type="date" className="field mt-1.5" value={draft.dueISO} onChange={(event) => update("dueISO", event.target.value)} />
          </label>
          <Field label="Parent">
            <div className="rounded-ctl border border-line bg-n-25 px-3 py-2.5 text-[12px] leading-4 text-ink-2">
              {parent ? <><span className="font-mono text-[10px] text-ink-3">{parent.key}</span> &middot; {parent.title}</> : "—"}
            </div>
          </Field>
        </div>

        <div>
          <span className="eyebrow">Labels</span>
          <div className="mt-2 flex flex-wrap gap-2">
            {Object.keys(boardLabels).map((label) => (
              <label key={label} className="inline-flex cursor-pointer items-center gap-1.5 rounded-ctl border border-line px-2.5 py-1.5 text-[12px] text-ink-2 max-md:py-2.5">
                <input type="checkbox" className="check" checked={draft.labels.includes(label)} onChange={(event) => update("labels", event.target.checked ? [...draft.labels, label] : draft.labels.filter((item) => item !== label))} />
                {label}
              </label>
            ))}
          </div>
        </div>

        <div>
          <span className="eyebrow">Comments</span>
          <ul className="m-0 mt-2 flex list-none flex-col gap-3 p-0">
            {(draft.comments ?? []).map((comment, index) => {
              const author = members.find((member) => member.id === comment.authorId);
              return (
                <li key={index} className="flex gap-2.5">
                  {author ? <Avatar member={author} size="lg" /> : <span title="You" className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-n-100 text-[11px] font-semibold text-ink-2">You</span>}
                  <div className="min-w-0 flex-1 rounded-ctl border border-line bg-n-25 px-3 py-2.5">
                    <p className="text-[11px] leading-4"><span className="font-semibold text-ink">{author ? author.name : "You"}</span><span className="ml-2 text-ink-3">{comment.at}</span></p>
                    <p className="mt-1 text-[12px] leading-5 text-ink-2">{comment.text}</p>
                  </div>
                </li>
              );
            })}
            {(draft.comments ?? []).length === 0 && <li className="text-[12px] leading-5 text-ink-3">No comments yet.</li>}
          </ul>
          <div className="mt-3 flex gap-2">
            <input value={newComment} onChange={(event) => setNewComment(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); addComment(); } }} placeholder="Add a comment…" aria-label="Add a comment" className="field min-w-0 flex-1" />
            <button type="button" className="btn btn--secondary" onClick={addComment}>Add</button>
          </div>
        </div>

        <div className="rounded-ctl border border-line bg-n-25 p-3">
          <p className="text-[12px] font-semibold text-ink">Activity</p>
          <p className="mt-1 text-[12px] leading-5 text-ink-2">{draft.activity || "Task created by the project team."}</p>
          {draft.attachments > 0 && <p className="mt-1 text-[12px] leading-5 text-ink-2">{draft.attachments} attachment{draft.attachments === 1 ? "" : "s"} on this item.</p>}
        </div>
      </div>
    </Drawer>
  );
}

/** A MetLife access ticket, read-only: MetLife raises and owns it, and
    Enabler readiness is where it is recorded and updated. */
function EnablerItemDrawer({ task, onClose, systemId }) {
  const navigate = useNavigate();
  const { record } = task;
  const rows = [
    ["Status", task.enablerStatus.replace("-", " ")],
    ["Needed before", enablerNeeded[record.needed]],
    ["MetLife ticket", record.ticket],
    ["Checklist action", record.action],
    ["Named MetLife owner", record.owner],
    ["Support team", record.team],
    ["Scope", record.scope],
    ["Target date", record.targetDate],
    ["Escalation path", record.escalation],
    ["Grant evidence", record.evidence],
    ["Verification result", record.verification],
    ["Expiry", record.expiry],
  ];

  return (
    <Drawer
      title="MetLife work item"
      description={`${task.key} · ${task.title}`}
      width={520}
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn btn--secondary" onClick={onClose}>Close</button>
          <button type="button" className="btn btn--primary" onClick={() => navigate(`/systems/${systemId}/enablers`)}>
            Open in Enabler readiness
          </button>
        </>
      }
    >
      <div className="space-y-5">
        <div className="banner" data-tone="info">
          <p className="text-[12px] leading-5 text-ink-2">{task.activity}</p>
        </div>
        <p className="text-[13px] leading-5 text-ink-2">{record.summary}</p>
        <dl className="grid grid-cols-1 gap-x-4 gap-y-3 sm:grid-cols-2">
          {rows.map(([label, value]) => (
            <div key={label} className="min-w-0">
              <dt className="eyebrow">{label}</dt>
              <dd className="mt-1 break-words text-[13px] leading-5 text-ink first-letter:uppercase">{value || "Not recorded yet"}</dd>
            </div>
          ))}
        </dl>
      </div>
    </Drawer>
  );
}

function NewTaskDialog({ onClose, onCreate, members }) {
  const sprints = boardSprints.filter((sprint) => sprint.state !== "closed");
  const [title, setTitle] = useState("");
  const [status, setStatus] = useState("To do");
  const [type, setType] = useState("Task");
  const [sprintId, setSprintId] = useState(sprints[0]?.id ?? null);
  const [effort, setEffort] = useState(0);
  const [assigneeId, setAssigneeId] = useState(members[0]?.id || "");
  const [priority, setPriority] = useState("Normal");

  return (
    <Dialog
      title="Create a work item"
      description="It joins the board straight away and syncs to Azure DevOps once the project is linked."
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn btn--secondary" onClick={onClose}>Cancel</button>
          <button type="submit" form="new-task-form" className="btn btn--primary">Create task</button>
        </>
      }
    >
      <form
        id="new-task-form"
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (title.trim()) onCreate({ title: title.trim(), status, type, sprintId, effort, assigneeId, priority });
        }}
      >
        <label className="block">
          <span className="eyebrow">Title</span>
          <input autoFocus required value={title} onChange={(event) => setTitle(event.target.value)} placeholder="What needs to get done?" className="field mt-1.5" />
        </label>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Status">
            <Dropdown ariaLabel="Status" label={status} field full selected={status} items={boardColumns.map((column) => ({ id: column.title, label: column.title, onSelect: () => setStatus(column.title) }))} />
          </Field>
          <Field label="Type">
            <Dropdown ariaLabel="Type" label={type} field full selected={type} items={["Task", "Bug"].map((item) => ({ id: item, label: item, onSelect: () => setType(item) }))} />
          </Field>
          <Field label="Sprint">
            <Dropdown ariaLabel="Sprint" label={sprintLabel(sprintId)} field full selected={sprintId} items={openSprintItems(setSprintId)} />
          </Field>
          <label className="block">
            <span className="eyebrow">Effort (story points)</span>
            <input type="number" min={0} max={99} value={effort} onChange={(event) => setEffort(Number(event.target.value) || 0)} className="field mt-1.5" />
          </label>
          <Field label="Priority">
            <Dropdown ariaLabel="Priority" label={priority} field full selected={priority} items={PRIORITIES.map((item) => ({ id: item, label: item, onSelect: () => setPriority(item) }))} />
          </Field>
          <Field label="Assignee">
            <Dropdown ariaLabel="Assignee" label={members.find((member) => member.id === assigneeId)?.name || "Unassigned"} field full selected={assigneeId} items={members.map((member) => ({ id: member.id, label: member.name, onSelect: () => setAssigneeId(member.id) }))} />
          </Field>
        </div>
      </form>
    </Dialog>
  );
}

const ago = (then) => {
  const minutes = Math.max(0, Math.round((Date.now() - then) / 60000));
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  return `${Math.round(minutes / 60)} h ago`;
};

/** The project's link to Azure DevOps: which organisation and project it reads,
    when it last synced, and a way to refresh or open it there. A project with no
    link yet says so instead, because everything below it is then AIAE's own. */
function ConnectionStrip({ project, syncedAt, syncing, onRefresh }) {
  const path = project.url
    ? decodeURIComponent(new URL(project.url).pathname).replace(/^\//, "").replace(/\//g, " / ")
    : null;

  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 border-b border-line bg-n-25 px-5 py-2.5 text-[12px] leading-5 sm:px-6">
      <span className="tag" data-tone={project.url ? "info" : "neutral"}>
        <LinkIcon className="h-3 w-3 shrink-0" aria-hidden="true" {...ICON} />
        Azure DevOps
      </span>

      {project.url ? (
        <>
          <span className="min-w-0 truncate text-ink-2">{path}</span>
          <span className="inline-flex items-center gap-1.5 text-ink-3">
            <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-success-600" />
            {syncing ? "Syncing…" : `Synced ${ago(syncedAt)}`}
          </span>
          <span className="flex-1" />
          <button
            type="button"
            onClick={onRefresh}
            disabled={syncing}
            className="btn btn--ghost btn--sm"
          >
            <ArrowPathIcon className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`} aria-hidden="true" {...ICON} />
            Refresh
          </button>
          <a href={project.url} target="_blank" rel="noreferrer" className="link inline-flex items-center gap-1 font-medium">
            Open in Azure DevOps
            <ArrowTopRightOnSquareIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
          </a>
        </>
      ) : (
        <span className="text-ink-2">
          Not linked yet — items here stay in AIAE until this system's Azure DevOps project is connected.
        </span>
      )}
    </div>
  );
}

/** The board of one project. Opened from a system, the project is that
    system's and the progress is live; the workspace hub passes the project it
    switched to and the progress read for that system. */
function Boards({ project: projectProp, moduleProgress = {}, systemId }) {
  const project = projectProp ?? boardProject;
  const [filters, setFilters] = useState(defaultFilters);
  const [tab, setTab] = useState("board");
  const [view, setView] = useState("board");
  const [selectedTask, setSelectedTask] = useState(null);
  const [newTaskOpen, setNewTaskOpen] = useState(false);
  const [draggedTask, setDraggedTask] = useState(null);
  const [toast, setToast] = useState("");
  const [userTasks, setUserTasks] = useState([]);
  const [overrides, setOverrides] = useState({});
  const [order, setOrder] = useState(null);
  const [dropHint, setDropHint] = useState(null);
  const [backlogExtras, setBacklogExtras] = useState([]);
  const [backlogOrder, setBacklogOrder] = useState({});
  const setFilter = (key, value) => setFilters((current) => ({ ...current, [key]: value }));
  const toastTimer = useRef(null);
  const taskCounter = useRef(0);
  const say = (message) => {
    setToast(message);
    window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast(""), 2600);
  };

  /** The link to the Azure DevOps project, and when it was last read. Both
      come from the connection once the API is wired; until then a refresh just
      re-stamps the time. */
  const [syncedAt, setSyncedAt] = useState(() => Date.now() - 2 * 60000);
  const [syncing, setSyncing] = useState(false);
  const refresh = () => {
    if (syncing) return;
    setSyncing(true);
    window.setTimeout(() => {
      setSyncing(false);
      setSyncedAt(Date.now());
    }, 900);
  };

  /** AIAE's items come straight from the lifecycle state; only items the
      team touched (moved, edited) live in overrides. */
  const aiTasks = useMemo(() => aiTasksFor(moduleProgress), [moduleProgress]);
  const combinedTasks = useMemo(
    () => [...aiTasks, ...userTasks].map((task) => overrides[task.id] ?? task),
    [aiTasks, userTasks, overrides],
  );

  /** MetLife's access tickets, read from Enabler readiness. They sit on the
      board and list only: they are not sprint work, so the backlog, sprints
      and reports leave them out. */
  const { records: enablerRecords } = enablerStore.use(systemId);
  const enablerItems = useMemo(() => enablerTasks(enablerRecords), [enablerRecords]);
  const boardItems = useMemo(() => [...combinedTasks, ...enablerItems], [combinedTasks, enablerItems]);

  /** Free drag-and-drop: the board keeps the order the reader arranged,
      whatever the columns are, and newly generated items join at the end. */
  const tasks = useMemo(() => {
    if (!order) return boardItems;
    const byId = new Map(boardItems.map((task) => [task.id, task]));
    const ordered = order.map((id) => byId.get(id)).filter(Boolean);
    const seen = new Set(ordered.map((task) => task.id));
    for (const task of boardItems) if (!seen.has(task.id)) ordered.push(task);
    return ordered;
  }, [order, boardItems]);

  const assigneeId = boardMembers.find((member) => member.name === filters.assignee)?.id;

  const filteredTasks = useMemo(() => tasks.filter((task) => {
    const q = filters.q.trim().toLowerCase();
    return (!q || `${task.title} ${task.key} ${task.description} ${task.labels.join(" ")}`.toLowerCase().includes(q))
      && (filters.ticketOwner === "All tickets"
        || (filters.ticketOwner === "MetLife" && task.source === "metlife")
        || (filters.ticketOwner === "Team-created" && task.source === "person")
        || (filters.ticketOwner === "AIAE" && task.source !== "metlife" && task.source !== "person"))
      && (filters.status === "All statuses" || task.status === filters.status)
      && (filters.type === "All types" || task.type === filters.type)
      && (filters.label === "All labels" || task.labels.includes(filters.label))
      && (filters.priority === "All priorities" || task.priority === filters.priority)
      && (!assigneeId || task.assigneeId === assigneeId);
  }), [tasks, filters, assigneeId]);

  const counts = useMemo(() => Object.fromEntries(boardColumns.map((column) => [column.title, filteredTasks.filter((task) => task.status === column.title).length])), [filteredTasks]);

  /** Move a card to a column (status) at a position: `beforeId` is the item
      to land in front of, or null to land at the end of that column. */
  const moveTask = (taskId, status, beforeId = null) => {
    const task = tasks.find((item) => item.id === taskId);
    if (!task) return;
    if (task.source === "metlife") {
      setDraggedTask(null);
      say("MetLife owns this item. Update it in Enabler readiness.");
      return;
    }
    const idList = order ?? tasks.map((item) => item.id);
    const rest = idList.filter((id) => id !== taskId);
    let nextOrder;
    if (beforeId) {
      const at = rest.indexOf(beforeId);
      nextOrder = at === -1 ? [...rest, taskId] : [...rest.slice(0, at), taskId, ...rest.slice(at)];
    } else {
      // No target card: land after the last item already in this column.
      let insertAt = rest.length;
      for (let i = rest.length - 1; i >= 0; i -= 1) {
        const item = tasks.find((entry) => entry.id === rest[i]);
        if (item && item.status === status) { insertAt = i + 1; break; }
      }
      nextOrder = [...rest.slice(0, insertAt), taskId, ...rest.slice(insertAt)];
    }
    setOrder(nextOrder);
    setOverrides((current) => ({ ...current, [taskId]: { ...task, status } }));
    setDraggedTask(null);
    say("Task moved");
  };

  /** Insertion feedback while dragging: the line shows where the card will
      land — above or below the hovered card. */
  const onDragOverCard = (event, task) => {
    if (!event) { setDropHint(null); return; }
    event.preventDefault();
    event.stopPropagation();
    if (!draggedTask || draggedTask === task.id) return;
    const rect = event.currentTarget.getBoundingClientRect();
    const after = event.clientY > rect.top + rect.height / 2;
    setDropHint((current) => (current?.id === task.id && current?.after === after ? current : { id: task.id, after }));
  };

  const onDropCard = (event, task) => {
    event.preventDefault();
    event.stopPropagation();
    if (!draggedTask || draggedTask === task.id) { setDropHint(null); return; }
    const after = dropHint?.id === task.id ? dropHint.after : false;
    const idList = order ?? tasks.map((item) => item.id);
    const rest = idList.filter((id) => id !== draggedTask);
    const at = rest.indexOf(task.id);
    const beforeId = after ? (rest[at + 1] ?? null) : task.id;
    moveTask(draggedTask, task.status, beforeId);
    setDropHint(null);
  };

  const createTask = ({ title, status, type, sprintId, effort, assigneeId, priority }) => {
    const nextNumber = Math.max(0, ...tasks.map((task) => Number(task.key.split("-").pop()) || 0), ...backlogExtras.map((extra) => Number(extra.item.key.split("-").pop()) || 0)) + 1;
    const now = new Date();
    const dueISO = new Date(now.getTime() + 7 * 86400000).toISOString().slice(0, 10);
    const due = fmtDate(dueISO);
    const task = { id: `task-new-${(taskCounter.current += 1)}`, key: `${project.key}-${String(nextNumber).padStart(3, "0")}`, title, description: "", status, type, sprintId, effort, priority, assigneeId, source: "person", labels: [], due, dueISO, dueSoon: false, comments: [], attachments: 0, parentId: null, url: null, activity: "Created just now." };
    setUserTasks((current) => [task, ...current]);
    setNewTaskOpen(false);
    say("Task created");
  };

  const deleteTask = (task) => {
    setUserTasks((current) => current.filter((item) => item.id !== task.id));
    setOverrides((current) => {
      if (!current[task.id]) return current;
      const next = { ...current };
      delete next[task.id];
      return next;
    });
    setSelectedTask(null);
    say("Task deleted");
  };

  const saveTask = (updatedTask) => {
    const due = updatedTask.dueISO ? fmtDate(updatedTask.dueISO) : "No date";
    if (userTasks.some((task) => task.id === updatedTask.id)) {
      setUserTasks((current) => current.map((task) => task.id === updatedTask.id ? { ...updatedTask, due } : task));
    } else {
      setOverrides((current) => ({ ...current, [updatedTask.id]: { ...updatedTask, due } }));
    }
    setSelectedTask(null);
    say("Changes saved");
  };

  const createBacklogItem = (data) => {
    // New backlog rows join the planned tail of the numbering: the seeded
    // placeholders run to LNS-904, so the first session addition is 905.
    const nextNumber = Math.max(
      904,
      ...backlogExtras.map((extra) => Number(extra.item.key.split("-").pop()) || 0),
    ) + 1;
    const key = `${project.key}-${nextNumber}`;
    setBacklogExtras((current) => [
      ...current,
      {
        id: `extra-${Date.now()}`,
        parentId: data.parentId,
        item: {
          key,
          type: data.type,
          title: data.title,
          effort: data.effort,
          sprintId: data.sprintId,
          assigneeId: data.assigneeId,
          priority: data.priority,
        },
      },
    ]);
    say("Backlog item added");
  };

  const currentSprint = boardSprints.find((sprint) => sprint.state === "current");

  return (
    <div className="mx-auto flex max-w-[1600px] flex-col gap-4">
      <section className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-4 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2 text-[12px] leading-4 text-ink-3"><span>Project</span><span aria-hidden="true">/</span><span className="text-ink-2">{project.name}</span></div>
            <div className="mt-2 flex flex-wrap items-center gap-2.5">
              <span className="grid h-9 w-9 place-items-center rounded-ctl bg-blue-50 text-blue-700"><Squares2X2Icon className="h-5 w-5" {...ICON} /></span>
              <h1 className="text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">{project.name}</h1>
              <span className="tag" data-tone="success"><span className="mr-1 inline-block h-1.5 w-1.5 rounded-full bg-success-600" />Active</span>
            </div>
            <p className="mt-1.5 max-w-2xl text-[13px] leading-5 text-ink-2">{project.description}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex -space-x-2">{boardMembers.slice(0, 4).map((member) => <span key={member.id} className="rounded-full ring-2 ring-surface"><Avatar member={member} size="lg" /></span>)}<button type="button" title="Invite team member" className="grid h-9 w-9 place-items-center rounded-full border border-dashed border-line-strong bg-n-25 text-ink-2 hover:bg-blue-50 hover:text-blue-700"><UserPlusIcon className="h-4 w-4" {...ICON} /></button></div>
            <button type="button" className="btn btn--primary" onClick={() => setNewTaskOpen(true)}><PlusIcon className="h-4 w-4" {...ICON} /> New task</button>
          </div>
        </header>

        <ConnectionStrip
          project={project}
          syncedAt={syncedAt}
          syncing={syncing}
          onRefresh={refresh}
        />

        <div className="flex flex-col gap-3 px-5 py-3.5 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex min-w-0 flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
            <nav
              role="tablist"
              aria-label="Board pages"
              className="grid w-full grid-cols-4 gap-1 rounded-ctl border border-line p-1 sm:inline-flex sm:w-auto"
            >
              {TABS.map(({ id, label, icon: Icon }) => (
                <button
                  key={id}
                  type="button"
                  role="tab"
                  aria-selected={tab === id}
                  onClick={() => setTab(id)}
                  className={`inline-flex items-center justify-center gap-1.5 rounded-sm px-2.5 py-2.5 text-[12px] font-medium sm:py-1.5 pointer-coarse:py-2.5 ${tab === id ? "bg-blue-50 text-blue-800" : "text-ink-3 hover:text-ink"}`}
                >
                  <Icon className="hidden h-4 w-4 sm:block" {...ICON} />
                  {label}
                </button>
              ))}
            </nav>

            {/* Filtering reads the board's items only, so it appears with them. */}
            {tab === "board" && (
              <FilterBar
                fields={filterFields}
                value={filters}
                onChange={setFilter}
                onClear={() => setFilters(defaultFilters)}
              />
            )}
          </div>

          {tab === "board" && (
            <div className="flex items-center gap-1 self-start rounded-ctl border border-line p-1">
              {[
                ["board", "Kanban", Squares2X2Icon],
                ["list", "List", QueueListIcon],
              ].map(([id, label, Icon]) => (
                <button
                  key={id}
                  type="button"
                  aria-pressed={view === id}
                  onClick={() => setView(id)}
                  className={`inline-flex items-center gap-1.5 rounded-sm px-2.5 py-2.5 text-[12px] font-medium sm:py-1.5 pointer-coarse:py-2.5 ${view === id ? "bg-blue-50 text-blue-800" : "text-ink-3 hover:text-ink"}`}
                >
                  <Icon className="h-4 w-4" {...ICON} />
                  {label}
                </button>
              ))}
            </div>
          )}
        </div>

        {!tasks.length && tab === "board" && (
          <div className="mx-5 mb-5 rounded-card border border-dashed border-line-strong bg-n-25 px-6 py-8 text-center sm:mx-6">
            <h2 className="text-[15px] leading-6 font-semibold text-ink">No work items yet</h2>
            <p className="mx-auto mt-1 max-w-md text-[13px] leading-5 text-ink-2">
              AIAE creates work items automatically as the lifecycle moves forward —
              finishing a stage like Context or Requirements adds its items to this
              board. Anything added with "New task" shows up right away.
            </p>
          </div>
        )}
        {tab === "board" && view === "board" && (
          <div className="grid grid-cols-1 items-start gap-3 px-5 pb-5 sm:px-6 md:grid-cols-2 xl:grid-cols-4">
            {boardColumns.map((column, columnIndex) => {
              const columnTasks = filteredTasks.filter((task) => task.status === column.title);
              const isBacklog = columnIndex === 0;
              return <section key={column.id} onDragOver={(event) => event.preventDefault()} onDrop={() => draggedTask && moveTask(draggedTask, column.title)} className={`min-w-0 rounded-card border border-line bg-n-50/80 p-2.5 transition ${draggedTask ? "hover:border-blue-300 hover:bg-blue-25" : ""}`}>
                <header className="flex items-center justify-between gap-2 px-1 pb-3 pt-1">
                  <div className="flex min-w-0 items-center gap-2"><span className={`h-2 w-2 rounded-full ${column.dot}`} /><h3 className="truncate text-[13px] font-semibold text-ink">{column.title}</h3><span className="rounded-sm bg-n-100 px-1.5 py-0.5 text-[10px] font-semibold text-ink-3">{counts[column.title] || 0}</span></div>
                  {isBacklog && <button type="button" aria-label={`Add task to ${column.title}`} onClick={() => { setNewTaskOpen(true); }} className="icon-btn h-7 w-7"><PlusIcon className="h-4 w-4" {...ICON} /></button>}
                </header>
                <div className="flex min-h-[170px] flex-col gap-2" onDragOver={(event) => event.preventDefault()} onDrop={() => draggedTask && moveTask(draggedTask, column.title)}>
                  {columnTasks.map((task) => <BoardCard key={task.key} task={task} members={boardMembers} onOpen={setSelectedTask} onMove={moveTask} dropHint={dropHint} dragHandlers={{ onDragStart: (event, id) => { event.dataTransfer.setData("text/plain", id); setDraggedTask(id); }, onDragOverCard, onDropCard }} />)}
                  {!columnTasks.length && <div className="grid min-h-[112px] place-items-center rounded-ctl border border-dashed border-line-strong px-3 text-center text-[11px] text-ink-3">Drop a task here</div>}
                  {isBacklog && <button type="button" onClick={() => setNewTaskOpen(true)} className="flex w-full items-center justify-center gap-1.5 rounded-ctl border border-dashed border-transparent py-2 text-[11px] font-medium text-ink-3 transition hover:border-line-strong hover:bg-surface hover:text-ink-2"><PlusIcon className="h-3.5 w-3.5" {...ICON} />Add task</button>}
                </div>
              </section>;
            })}
          </div>
        )}
        {tab === "board" && view === "list" && (
          <div className="px-5 pb-5 sm:px-6">
            <section className="overflow-hidden rounded-card border border-line">
              <div className="overflow-x-auto"><table className="w-full min-w-[900px] border-collapse text-left"><thead className="bg-n-25"><tr>{["Work item", "Type", "Status", "Priority", "Assignee", "Sprint", "Due date", "Activity"].map((heading) => <th key={heading} className="border-b border-line px-4 py-3 text-[10px] font-semibold tracking-wide text-ink-3 uppercase">{heading}</th>)}</tr></thead><tbody>{filteredTasks.map((task) => { const member = boardMembers.find((item) => item.id === task.assigneeId); return <tr key={task.key} onClick={() => setSelectedTask(task)} className="cursor-pointer border-b border-line last:border-0 hover:bg-n-25"><td className="px-4 py-3"><span className="block font-mono text-[10px] text-ink-3">{task.key}</span><span className="mt-0.5 block text-[12px] font-semibold text-ink">{task.title}</span></td><td className="px-4 py-3"><TypeChip type={task.type} /></td><td className="px-4 py-3"><span className={`rounded-sm px-2 py-1 text-[10px] font-semibold ${STATUS_TONE[task.status]}`}>{task.status}</span></td><td className="px-4 py-3"><Priority value={task.priority} /></td><td className="px-4 py-3"><span className="flex items-center gap-2 text-[12px] text-ink-2"><Avatar member={member} />{member?.name || task.owner || "Unassigned"}</span></td><td className="px-4 py-3 text-[11px] text-ink-2">{sprintLabel(task.sprintId)}</td><td className={`px-4 py-3 text-[11px] ${task.dueSoon ? "font-semibold text-danger-700" : "text-ink-2"}`}>{task.due}</td><td className="px-4 py-3 text-[11px] text-ink-3">{(task.comments?.length ?? 0) > 0 ? `${task.comments.length} comments · ` : ""}{task.attachments} files</td></tr>; })}</tbody></table></div>
              {!filteredTasks.length && <p className="py-10 text-center text-[13px] text-ink-3">No tasks match these filters.</p>}
            </section>
          </div>
        )}
        {tab === "backlog" && (
          <Backlog
            tasks={combinedTasks}
            members={boardMembers}
            extras={backlogExtras}
            order={backlogOrder}
            onOrder={setBacklogOrder}
            onCreate={createBacklogItem}
            onOpen={setSelectedTask}
          />
        )}
        {tab === "sprints" && (
          <Sprints tasks={combinedTasks} members={boardMembers} onOpen={setSelectedTask} />
        )}
        {tab === "reports" && (
          <Reports tasks={combinedTasks} members={boardMembers} />
        )}

        <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-5 py-3 text-[11px] text-ink-3">
          <span className="inline-flex items-center gap-1.5"><SparklesIcon className="h-4 w-4 text-ai-500" {...ICON} />AIAE generates items from lifecycle progress · items marked MetLife are read from Enabler readiness · your changes stay in this session</span>
          <span className="inline-flex items-center gap-1.5"><ClockIcon className="h-3.5 w-3.5" {...ICON} />{currentSprint ? `${currentSprint.name} ends ${fmtDate(currentSprint.endISO)}` : "No sprint running"}</span>
        </footer>
      </section>

      {selectedTask?.source === "metlife" && <EnablerItemDrawer task={selectedTask} onClose={() => setSelectedTask(null)} systemId={systemId} />}
      {selectedTask && selectedTask.source !== "metlife" && <TaskDrawer task={selectedTask} members={boardMembers} onClose={() => setSelectedTask(null)} onSave={saveTask} onDelete={deleteTask} />}
      {newTaskOpen && <NewTaskDialog members={boardMembers} onClose={() => setNewTaskOpen(false)} onCreate={createTask} />}
      {toast && <Toast tone="success" title={toast} onClose={() => setToast("")} />}
    </div>
  );
}

export default Boards
