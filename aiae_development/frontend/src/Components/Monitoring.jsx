import {
  PresentationChartLineIcon,
  PlusIcon,
} from "@heroicons/react/24/outline";
import EmptyState from "../util/EmptyState";
import { systems, workspace } from "../data/mockData";

const ICON = { strokeWidth: 1.75 };

export default function Monitoring() {
  /** Systems with monitoring switched on. Empty until a system is released. */
  const inUse = systems.filter((s) => s.stage === "Live");

  return (
    <div className="flex flex-col gap-5">
      <header>
        <h1 className="text-[26px] leading-9 font-semibold tracking-[-0.022em] text-ink">
          Monitoring
        </h1>
        <p className="mt-2 text-[15px] leading-6 text-ink-2">
          Lead nurturing systems in {workspace.regionName} ·{" "}
          {workspace.workspaceName}. Only this workspace is shown.
        </p>
      </header>

      <section>
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-[15px] leading-5 font-semibold text-ink">
              In use <span className="text-ink-3">· {inUse.length}</span>
            </h2>
            <p className="mt-1 text-[13px] leading-5 text-ink-3">
              Connect evidence sources separately for each system.
            </p>
          </div>

          <button type="button" className="btn btn--secondary" disabled>
            <PlusIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            Manage connections
          </button>
        </div>

        <div className="mt-4">
          {inUse.length === 0 ? (
            <EmptyState
              icon={PresentationChartLineIcon}
              title="No systems in use"
              description="Monitoring data appears after release. You can connect the evidence sources now."
              action={{ label: "View systems", to: "/systems" }}
            />
          ) : (
            <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {inUse.map((s) => (
                <li key={s.id} className="card px-5 py-4">
                  <p className="text-sm font-semibold text-ink">{s.name}</p>
                  <p className="mt-1 text-[13px] text-ink-3">{s.stage}</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
    </div>
  );
}