import InfoButton from "../../../../util/InfoButton.jsx";

export default function BuildViewTabs({ idPrefix, view, onChange, showActivity = true }) {
  return <div className="flex min-w-0 items-center gap-1 border-b border-line">
    <div role="tablist" aria-label="Code build views"
      className="flex min-w-0 gap-1 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
      {[{ id: "tasks", label: "Tasks" }, ...(showActivity ? [{ id: "activity", label: "Build activity" }] : []), { id: "checks", label: "Validation results" }].map(({ id, label }) => {
        const selected = view === id;
        return <button key={id} id={`${idPrefix}-tab-${id}`} type="button" role="tab" aria-selected={selected}
          aria-controls={`${idPrefix}-panel-${id}`} tabIndex={selected ? 0 : -1}
          onClick={() => onChange(id)}
          onKeyDown={(event) => {
            if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
            event.preventDefault();
            const tabs = [...event.currentTarget.parentElement.querySelectorAll('[role="tab"]')];
            const index = tabs.indexOf(event.currentTarget);
            const next = event.key === "Home" ? 0 : event.key === "End" ? tabs.length - 1
              : (index + (event.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
            tabs[next].focus(); tabs[next].click();
          }}
          className={`-mb-px shrink-0 border-b-2 px-3 py-3 text-sm whitespace-nowrap transition-colors duration-150 sm:py-2.5 ${selected
            ? "border-primary font-semibold text-ink" : "border-transparent font-medium text-ink-2 hover:text-ink"}`}>
          {label}
        </button>;
      })}
    </div>
    <InfoButton title="Validation results"
      what="Saved test results and code review findings for this project’s generated code build. The latest baseline summarizes the most recent standard test run; check history includes earlier runs and negative controls used to check that tests detect problems."
      action="Review the test counts and findings, then use View details on a run to inspect its results, original output, and technical details."
      next="Use these results to support your build approval. Application testing is the next lifecycle step." />
  </div>;
}
