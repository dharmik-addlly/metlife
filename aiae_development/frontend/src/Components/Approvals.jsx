import { useState } from "react";
import { CheckBadgeIcon, InboxIcon } from "@heroicons/react/24/outline";
import EmptyState from "../util/EmptyState";

/** TEMPORARY — stand-in until approvals arrive from the API. */
const tabs = [
  { id: "for-you", label: "For you", count: 0 },
  { id: "others", label: "Waiting for others", count: 0 },
  { id: "completed", label: "Completed", count: 0 },
];

const emptyCopy = {
  "for-you": {
    title: "No approvals waiting",
    description: "Decisions assigned to you will appear here.",
  },
  others: {
    title: "Nothing waiting on others",
    description:
      "Requests you have sent for approval are listed here while they are being reviewed.",
  },
  completed: {
    title: "Nothing completed yet",
    description:
      "Approved and returned decisions are kept here as your audit trail.",
  },
};

export default function Approvals() {
  const [tab, setTab] = useState("for-you");
  const copy = emptyCopy[tab];

  return (
    <div className="flex flex-col gap-5">
      <header>
        <h1 className="text-[26px] leading-9 font-semibold tracking-[-0.022em] text-ink">
          Approvals
        </h1>
        <p className="mt-2 text-[15px] leading-6 text-ink-2">
          Review decisions across this workspace.
        </p>
      </header>

      <div
        role="tablist"
        aria-label="Approvals"
        className="flex gap-1 border-b border-line"
      >
        {tabs.map((t) => {
          const active = tab === t.id;

          return (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setTab(t.id)}
              className={`-mb-px flex items-center gap-2 border-b-2 px-3 py-2.5 text-sm transition-colors duration-150 ${
                active
                  ? "border-primary font-semibold text-ink"
                  : "border-transparent font-medium text-ink-2 hover:text-ink"
              }`}
            >
              {t.label}
              <span
                className={`grid h-5 min-w-5 place-items-center rounded-full px-1 text-[11px] font-bold ${
                  active ? "bg-primary text-on-solid" : "bg-n-100 text-ink-2"
                }`}
              >
                {t.count}
              </span>
            </button>
          );
        })}
      </div>

      <EmptyState
        icon={tab === "completed" ? CheckBadgeIcon : InboxIcon}
        title={copy.title}
        description={copy.description}
        action={{ label: "View systems", to: "/systems" }}
      />
    </div>
  );
}