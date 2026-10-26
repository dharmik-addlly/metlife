import { useMemo, useState } from "react";
import {
  ArrowTrendingUpIcon,
  CalendarDaysIcon,
  CheckCircleIcon,
  ClockIcon,
} from "@heroicons/react/24/outline";
import { boardCapacity, boardColumns, boardSprints } from "../../data/mockData";
import Dropdown from "../../util/Dropdown";
import BoardCard, { Avatar } from "./BoardCard";
import { STATUS_TONE } from "./boardTones";

const ICON = { strokeWidth: 1.75 };

const fmtDate = (iso) =>
  new Intl.DateTimeFormat("en", { month: "short", day: "numeric" }).format(
    new Date(`${iso}T12:00:00`),
  );

const daysLeftOf = (sprint) => {
  const today = new Date("2026-10-23T12:00:00");
  const end = new Date(`${sprint.endISO}T12:00:00`);
  return Math.max(0, Math.round((end - today) / 86400000));
};

const loadTone = (ratio) =>
  ratio >= 1 ? "bg-danger-600" : ratio >= 0.7 ? "bg-warning-500" : "bg-success-600";

/** Sprint planning: the running iteration's capacity and where its work
    stands, plus the sprints on deck. The taskboard reads the same work items as
    the Board tab, so it is the compact form of them — a list to scan, not a
    second set of cards. */
export default function Sprints({ tasks, members, onOpen }) {
  const current =
    boardSprints.find((sprint) => sprint.state === "current") ?? boardSprints[0];
  const [sprintId, setSprintId] = useState(current.id);
  const sprint = boardSprints.find((own) => own.id === sprintId) ?? current;

  /** Person-created items default into the current sprint unless a sprint
      was picked at creation time. */
  const inSprint = tasks.filter(
    (task) => (task.sprintId ?? current.id) === sprint.id,
  );

  const totalEffort = inSprint.reduce((sum, task) => sum + (task.effort || 0), 0);
  const doneEffort = inSprint
    .filter((task) => task.status === "Done")
    .reduce((sum, task) => sum + (task.effort || 0), 0);
  const openEffort = totalEffort - doneEffort;

  const capacity = useMemo(
    () => (boardCapacity[sprint.id] ?? []).map((entry) => {
      const member = members.find((own) => own.id === entry.memberId);
      const assigned = inSprint
        .filter((task) => task.assigneeId === entry.memberId && task.status !== "Done")
        .reduce((sum, task) => sum + (task.effort || 0), 0);
      return { ...entry, member, assigned };
    }),
    [sprint.id, members, inSprint],
  );

  return (
    <div className="px-5 pb-5 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-3 pb-1">
        <div>
          <h2 className="text-[15px] leading-6 font-semibold text-ink">{sprint.name}</h2>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] leading-4 text-ink-3">
            <span className="inline-flex items-center gap-1">
              <CalendarDaysIcon className="h-3.5 w-3.5" {...ICON} />
              {fmtDate(sprint.startISO)} – {fmtDate(sprint.endISO)}
            </span>
            <span
              className={`rounded-sm px-2 py-0.5 text-[10px] leading-none font-semibold ${
                sprint.state === "current"
                  ? "bg-success-50 text-success-700"
                  : sprint.state === "closed"
                    ? "bg-n-100 text-ink-3"
                    : "bg-blue-50 text-blue-800"
              }`}
            >
              {sprint.state === "current" ? "Current" : sprint.state === "closed" ? "Closed" : "Planned"}
            </span>
            {sprint.state === "current" && (
              <span className="inline-flex items-center gap-1">
                <ClockIcon className="h-3.5 w-3.5" {...ICON} />
                {daysLeftOf(sprint)} days left
              </span>
            )}
          </p>
        </div>
        <div className="w-full max-w-64 sm:w-64">
          <Dropdown
            ariaLabel="Sprint"
            label={sprint.name}
            field
            full
            selected={sprint.id}
            items={boardSprints.map((own) => ({
              id: own.id,
              label: `${own.name} · ${fmtDate(own.startISO)} – ${fmtDate(own.endISO)}`,
              onSelect: () => setSprintId(own.id),
            }))}
          />
        </div>
      </div>

      <div className="grid gap-4 pt-3 xl:grid-cols-2">
        <section className="rounded-card border border-line p-4">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-[13px] leading-5 font-semibold text-ink">Capacity</h3>
            <p className="text-[11px] leading-4 text-ink-3 tabular-nums">
              {doneEffort}/{totalEffort} pts done · {openEffort} open
            </p>
          </div>
          <ul className="mt-3 space-y-3">
            {capacity.map(({ member, capacity: days, assigned, daysOff }) => (
              <li key={member?.id ?? daysOff} className="flex items-center gap-3">
                <Avatar member={member} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-baseline justify-between gap-2">
                    <p className="truncate text-[12px] leading-4 font-medium text-ink">
                      {member?.name ?? "Unassigned"}
                    </p>
                    <p className="shrink-0 text-[11px] leading-4 text-ink-3 tabular-nums">
                      {assigned}/{days * 2} pts
                      <span className="ml-1.5 text-ink-3/70">{daysOff}d off</span>
                    </p>
                  </div>
                  <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-n-100">
                    <div
                      className={`h-full rounded-full transition-all duration-300 ${loadTone(assigned / (days * 2))}`}
                      style={{
                        width: `${Math.min(100, (assigned / (days * 2)) * 100)}%`,
                      }}
                    />
                  </div>
                </div>
              </li>
            ))}
            {capacity.length === 0 && (
              <li className="text-[12px] leading-5 text-ink-2">
                No capacity recorded for this sprint.
              </li>
            )}
          </ul>
        </section>

        <section className="rounded-card border border-line p-4">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-[13px] leading-5 font-semibold text-ink">Where the sprint stands</h3>
            <ArrowTrendingUpIcon className="h-4 w-4 text-ink-3" {...ICON} />
          </div>
          <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {boardColumns.map((column) => {
              const columnTasks = inSprint.filter(
                (task) => task.status === column.title,
              );
              return (
                <div key={column.id} className="rounded-ctl bg-n-25 p-3">
                  <p
                    className={`inline-flex rounded-sm px-2 py-1 text-[10px] leading-none font-semibold ${
                      STATUS_TONE[column.title]
                    }`}
                  >
                    {column.title}
                  </p>
                  <p className="mt-2 text-[20px] leading-7 font-semibold text-ink tabular-nums">
                    {columnTasks.length}
                  </p>
                  <p className="text-[10px] leading-4 text-ink-3">
                    {columnTasks.reduce((sum, task) => sum + (task.effort || 0), 0)} pts
                  </p>
                </div>
              );
            })}
          </div>
          <p className="mt-3 flex items-center gap-1.5 text-[11px] leading-4 text-ink-2">
            <CheckCircleIcon className="h-3.5 w-3.5 shrink-0 text-success-600" {...ICON} />
            {totalEffort > 0
              ? `${Math.round((doneEffort / totalEffort) * 100)}% of the sprint's points are done.`
              : "No work items planned yet."}
          </p>
        </section>
      </div>

      <section className="mt-4 rounded-card border border-line p-4">
        <h3 className="text-[13px] leading-5 font-semibold text-ink">Taskboard</h3>
        <div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {boardColumns.map((column) => {
            const columnTasks = inSprint.filter(
              (task) => task.status === column.title,
            );
            return (
              <div key={column.id} className="flex flex-col">
                <div className="mb-2 flex items-center justify-between gap-2 px-1">
                  <p className="flex items-center gap-2 text-[11px] leading-4 font-semibold tracking-wide text-ink-2 uppercase">
                    <span aria-hidden="true" className={`h-2 w-2 rounded-full ${column.dot}`} />
                    {column.title}
                  </p>
                  <span className="text-[10px] leading-4 text-ink-3 tabular-nums">
                    {columnTasks.length}
                  </span>
                </div>
                <div
                  className={`flex min-h-16 flex-1 flex-col gap-2 rounded-ctl border p-2 ${
                    columnTasks.length ? "border-line bg-n-25" : "border-dashed border-line"
                  }`}
                >
                  {columnTasks.map((task) => (
                    <BoardCard
                      key={task.key}
                      task={task}
                      members={members}
                      onOpen={onOpen}
                      compact
                    />
                  ))}
                  {columnTasks.length === 0 && (
                    <p className="grid flex-1 place-items-center p-2 text-center text-[11px] leading-4 text-ink-3">
                      Nothing in {column.title.toLowerCase()}.
                    </p>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}
