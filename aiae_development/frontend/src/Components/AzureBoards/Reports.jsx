import { useMemo } from "react";
import { boardColumns, boardSprints, workItemTypes } from "../../data/mockData";
import { BarChart, LineChart } from "../../util/charts";
import { STATUS_TONE } from "./boardTones";

const shortDay = (date) =>
  new Intl.DateTimeFormat("en", { month: "short", day: "numeric" }).format(date);
/** Reports for the boards view: how the running sprint is burning down,
    who carries the open work and what kinds of items make it up. */
export default function Reports({ tasks, members }) {
  const sprint =
    boardSprints.find((own) => own.state === "current") ?? boardSprints[0];
  const inSprint = useMemo(
    () => tasks.filter((task) => (task.sprintId ?? sprint.id) === sprint.id),
    [tasks, sprint.id],
  );

  const totalEffort = inSprint.reduce((sum, task) => sum + (task.effort || 0), 0);
  const doneEffort = inSprint
    .filter((task) => task.status === "Done")
    .reduce((sum, task) => sum + (task.effort || 0), 0);
  const openEffort = totalEffort - doneEffort;

  /** One point a day across the sprint. The ideal line burns it evenly; the
      actual line follows it to today and stops where the sprint is. */
  const burn = useMemo(() => {
    const start = new Date(`${sprint.startISO}T12:00:00`);
    const days =
      Math.round((new Date(`${sprint.endISO}T12:00:00`) - start) / 86400000) + 1;
    const labels = [];
    const ideal = [];
    const actual = [];
    for (let index = 0; index < days; index += 1) {
      const date = new Date(start.getTime() + index * 86400000);
      labels.push(shortDay(date));
      ideal.push(Math.round((totalEffort - (totalEffort / (days - 1)) * index) * 10) / 10);
      // The mock reads as if the sprint is a few days in, so the actual line
      // shows a burn to mid-sprint.
      if (index <= 5) {
        const spent = doneEffort * (index / 5);
        actual.push(Math.max(openEffort, Math.round((totalEffort - spent) * 10) / 10));
      }
    }
    return { labels, ideal, actual };
  }, [sprint, totalEffort, doneEffort, openEffort]);
  const workload = useMemo(
    () =>
      members
        .map((member) => ({
          label: member.name,
          value: inSprint
            .filter((task) => task.assigneeId === member.id && task.status !== "Done")
            .reduce((sum, task) => sum + (task.effort || 0), 0),
        }))
        .filter((row) => row.value > 0)
        .sort((a, b) => b.value - a.value),
    [members, inSprint],
  );

  const types = useMemo(
    () =>
      workItemTypes.map((type) => ({
        label: type,
        value: inSprint.filter((task) => task.type === type).length,
      })).filter((row) => row.value > 0),
    [inSprint],
  );

  return (
    <div className="space-y-4 px-5 pb-5 sm:px-6">
      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {boardColumns.map((column) => {
          const columnTasks = inSprint.filter(
            (task) => task.status === column.title,
          );
          return (
            <div key={column.id} className="rounded-card border border-line p-4">
              <p
                className={`inline-flex rounded-sm px-2 py-1 text-[10px] leading-none font-semibold ${
                  STATUS_TONE[column.title]
                }`}
              >
                {column.title}
              </p>
              <p className="mt-2 text-[24px] leading-8 font-semibold text-ink tabular-nums">
                {columnTasks.length}
              </p>
              <p className="text-[11px] leading-4 text-ink-3 tabular-nums">
                {columnTasks.reduce((sum, task) => sum + (task.effort || 0), 0)} points
              </p>
            </div>
          );
        })}
      </section>

      <section className="grid gap-4 xl:grid-cols-2">
        <div className="rounded-card border border-line p-4">
          <LineChart
            title={`${sprint.name} burndown — ${totalEffort} points`}
            labels={burn.labels}
            series={[
              { label: "Ideal", values: burn.ideal, color: "var(--n-400)" },
              { label: "Actual", values: burn.actual, color: "var(--primary)" },
            ]}
            unit="pts"
            height={220}
            xTitle="Sprint day"
          />
          <ul className="m-0 mt-2 flex list-none flex-wrap items-center gap-x-4 gap-y-1 p-0 text-[11px] leading-4 text-ink-3">
            {[
              ["Ideal", "var(--n-400)", "Even burn across the sprint"],
              ["Actual", "var(--primary)", "Points still open each day"],
            ].map(([name, color, hint]) => (
              <li key={name} className="flex items-center gap-1.5">
                <span aria-hidden="true" className="h-0.5 w-4 rounded-full" style={{ background: color }} />
                <span className="font-semibold text-ink-2">{name}</span>
                {hint}
              </li>
            ))}
          </ul>
        </div>
        <div className="rounded-card border border-line p-4">
          <BarChart
            title="Open effort by assignee"
            items={workload}
            unit="pts"
            orientation="horizontal"
            height={220}
          />
        </div>
        <div className="rounded-card border border-line p-4 xl:col-span-2">
          <BarChart
            title="Work items by type"
            items={types}
            height={200}
          />
        </div>
      </section>

      {inSprint.length === 0 && (
        <p className="rounded-card border border-dashed border-line p-6 text-center text-[12px] leading-5 text-ink-2">
          Nothing to report yet — the sprint has no work items.
        </p>
      )}
    </div>
  );
}
