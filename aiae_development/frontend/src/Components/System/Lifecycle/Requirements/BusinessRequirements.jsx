import { ReviewTable } from "../Shared/ReviewDocument.jsx";

export default function BusinessRequirements(props) {
  return <ReviewTable {...props} />;
}

export function RequirementWorkingDraft({ revision, changes, showing, onToggle }) {
  return <section className="card flex flex-wrap items-start justify-between gap-3 px-5 py-4" aria-label="Requirements working draft">
    <div>
      <h3 className="text-sm font-semibold">Working draft</h3>
      <p className="hint mt-1">{`Based on Version ${revision} · ${changes.length} ${changes.length === 1 ? "requirement" : "requirements"} changed`}</p>
      {showing && changes.length > 0 && <ul className="mt-3 space-y-2 text-sm">
        {changes.map((change) => <li key={change.requirement_id}>
          <strong>{change.requirement_id} · {change.title}</strong><p className="hint">{change.summary}</p>
        </li>)}
      </ul>}
    </div>
    <button type="button" className="btn btn--secondary" onClick={onToggle}>
      {showing ? `View Version ${revision}` : "Open working draft"}
    </button>
  </section>;
}
