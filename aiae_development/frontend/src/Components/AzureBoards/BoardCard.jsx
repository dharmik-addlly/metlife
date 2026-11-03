import {
  CalendarDaysIcon,
  ChatBubbleLeftRightIcon,
  EllipsisHorizontalIcon,
  PaperClipIcon,
  LockClosedIcon,
  SparklesIcon,
  UserIcon,
  FlagIcon,
  ArrowRightIcon,
} from "@heroicons/react/24/outline";
import { boardColumns, boardLabels, workItemTypeTone } from "../../data/mockData";
import Dropdown from "../../util/Dropdown";
import { PRIORITY_TONE } from "./boardTones";

const ICON = { strokeWidth: 1.75 };

export function Avatar({ member, size = "sm" }) {
  if (!member) return null;
  return (
    <span
      title={member.name}
      className={`inline-flex shrink-0 items-center justify-center rounded-full border border-surface font-semibold ${
        size === "lg" ? "h-9 w-9 text-[11px]" : "h-7 w-7 text-[10px]"
      }`}
      style={{ background: member.color, color: member.ink }}
    >
      {member.initials}
    </span>
  );
}

export function Priority({ value }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-sm border px-1.5 py-0.5 text-[10px] leading-4 font-semibold ${
        PRIORITY_TONE[value] || PRIORITY_TONE.Normal
      }`}
    >
      <FlagIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
      {value}
    </span>
  );
}

/** The process type the item carries: task, bug, story, feature or epic. */
export function TypeChip({ type }) {
  return (
    <span className="tag shrink-0" data-tone={workItemTypeTone[type] || "neutral"}>
      {type}
    </span>
  );
}

/** Who brought this work item onto the board: AIAE generated it as a
    lifecycle stage moved forward, or a person added it by hand. */
export function CreatedBadge({ task, members }) {
  if (task.source === "ai") {
    return (
      <span className="tag inline-flex shrink-0 items-center gap-1" data-tone="ai" title="Created by AIAE">
        <SparklesIcon className="h-3 w-3 shrink-0" aria-hidden="true" {...ICON} />
        AIAE
      </span>
    );
  }
  if (task.source === "metlife") {
    return (
      <span className="tag inline-flex shrink-0 items-center gap-1" data-tone="warning" title="Raised and owned by MetLife. Read-only here.">
        <LockClosedIcon className="h-3 w-3 shrink-0" aria-hidden="true" {...ICON} />
        MetLife
      </span>
    );
  }
  const member = members.find((m) => m.id === task.createdById || m.id === task.assigneeId);
  return (
    <span
      className="tag inline-flex shrink-0 items-center gap-1"
      data-tone="neutral"
      title={member ? `Created by ${member.name}` : "Created by the project team"}
    >
      <UserIcon className="h-3 w-3 shrink-0" aria-hidden="true" {...ICON} />
      {member ? member.name.split(" ")[0] : "Team"}
    </span>
  );
}

/** One kanban card. `dragHandlers` comes from the board view; without it the
    card is a plain click-through. `onMove` adds a menu that changes the card's
    status without dragging — the only way to move one with a finger.
    `compact` is the one-line form the sprint taskboard uses. */
export default function BoardCard({
  task,
  members,
  onOpen,
  onMove,
  dragHandlers,
  dropHint,
  compact = false,
}) {
  const assignee = members.find((member) => member.id === task.assigneeId);

  if (compact) {
    return (
      <button
        type="button"
        onClick={() => onOpen(task)}
        className="flex w-full min-w-0 cursor-pointer items-center gap-2.5 rounded-ctl border border-line bg-surface px-3 py-2 text-left shadow-xs transition hover:border-line-strong hover:shadow-sm max-md:py-3"
      >
        <span className="min-w-0 flex-1">
          <span className="flex items-center gap-1.5">
            <span className="font-mono text-[10px] leading-4 text-ink-3">{task.key}</span>
            {task.source === "ai" && (
              <SparklesIcon className="h-3 w-3 shrink-0 text-ai-600" aria-label="Created by AIAE" {...ICON} />
            )}
          </span>
          <span className="line-clamp-2 text-[12px] leading-4 font-semibold text-ink">
            {task.title}
          </span>
        </span>
        {task.effort > 0 && (
          <span
            title="Story points"
            className="grid h-5 min-w-5 shrink-0 place-items-center rounded-full bg-n-100 px-1 text-[10px] leading-none font-bold text-ink-2"
          >
            {task.effort}
          </span>
        )}
        <Avatar member={assignee} />
      </button>
    );
  }

  const menu = [
    { id: "open", label: "Open work item", onSelect: () => onOpen(task) },
    ...(onMove && task.source !== "metlife"
      ? [
          { id: "gap", divider: true },
          ...boardColumns
            .filter((column) => column.title !== task.status)
            .map((column) => ({
              id: column.id,
              label: `Move to ${column.title}`,
              icon: ArrowRightIcon,
              onSelect: () => onMove(task.id, column.title),
            })),
        ]
      : []),
  ];
  const dragProps = dragHandlers && task.source !== "metlife"
    ? {
        draggable: true,
        onDragStart: (event) => dragHandlers.onDragStart(event, task.id),
        onDragOver: (event) => dragHandlers.onDragOverCard(event, task),
        onDrop: (event) => dragHandlers.onDropCard(event, task),
        onDragEnd: () => dragHandlers.onDragOverCard(null, null),
      }
    : {};

  return (
    <article
      {...dragProps}
      onClick={() => onOpen(task)}
      className="group relative cursor-pointer rounded-card border border-line bg-surface p-3 shadow-xs transition hover:border-line-strong hover:shadow-sm"
    >
      {dragHandlers && dropHint?.id === task.id && (
        <span
          aria-hidden="true"
          className={`absolute right-0 left-0 z-10 h-0.5 rounded-full bg-blue-500 ${
            dropHint.after ? "-bottom-[5px]" : "-top-[5px]"
          }`}
        />
      )}
      <div className="flex items-start justify-between gap-2">
        <div className="flex min-w-0 flex-wrap items-center gap-1.5">
          <span className="font-mono text-[10px] leading-4 text-ink-3">{task.key}</span>
          <CreatedBadge task={task} members={members} />
        </div>
        {/* Shown on hover with a mouse; always there on touch, where there is no
            hover and nothing else would move the card. */}
        <span
          onClick={(event) => event.stopPropagation()}
          className="-mr-1 -mt-1 opacity-0 transition group-hover:opacity-100 focus-within:opacity-100 max-md:opacity-100 pointer-coarse:opacity-100"
        >
          <Dropdown
            iconOnly
            align="end"
            width={208}
            ariaLabel={`More options for ${task.title}`}
            className="icon-btn h-8 w-8"
            icon={() => <EllipsisHorizontalIcon className="h-4 w-4" aria-hidden="true" {...ICON} />}
            items={menu}
          />
        </span>
      </div>
      <h3 className="mt-1 text-[13px] leading-5 font-semibold text-ink">{task.title}</h3>
      {task.description && (
        <p className="mt-1.5 line-clamp-2 text-[11px] leading-4 text-ink-2">{task.description}</p>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-1.5">
        <TypeChip type={task.type} />
        <Priority value={task.priority} />
        {task.labels.map((label) => (
          <span key={label} className="tag" data-tone={boardLabels[label]?.tone || "neutral"}>
            {label}
          </span>
        ))}
      </div>
      <div className="mt-3 flex items-center justify-between gap-2 border-t border-line pt-2.5">
        <div className="flex min-w-0 items-center gap-3 text-[10px] leading-4 text-ink-3">
          <span className={`inline-flex items-center gap-1 ${task.dueSoon ? "text-danger-700" : ""}`}>
            <CalendarDaysIcon className="h-3.5 w-3.5" {...ICON} />
            {task.due}
          </span>
          {(task.comments?.length ?? 0) > 0 && (
            <span className="inline-flex items-center gap-1">
              <ChatBubbleLeftRightIcon className="h-3.5 w-3.5" {...ICON} />
              {task.comments.length}
            </span>
          )}
          {task.attachments > 0 && (
            <span className="inline-flex items-center gap-1">
              <PaperClipIcon className="h-3.5 w-3.5" {...ICON} />
              {task.attachments}
            </span>
          )}
        </div>
        {task.effort > 0 && (
          <span
            title="Story points"
            className="grid h-5 min-w-5 shrink-0 place-items-center rounded-full bg-n-100 px-1 text-[10px] leading-none font-bold text-ink-2"
          >
            {task.effort}
          </span>
        )}
        {task.source === "metlife" && task.owner ? (
          <span className="truncate text-[10px] leading-4 text-ink-3" title="MetLife owner">{task.owner}</span>
        ) : (
          <Avatar member={assignee} />
        )}
      </div>
    </article>
  );
}
