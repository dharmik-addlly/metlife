import StatusIndicator from "../../../../util/StatusIndicator.jsx";

export default function TestCaseSummary({ name, description, reviewStatus }) {
  return <section aria-label="Test case summary" className="mb-4 space-y-3 border-b border-line pb-4">
    <h3 className="type-section-title break-words">{name}</h3>
    <dl className="space-y-3">
      {description && description !== name && <div>
        <dt className="type-caption">Description</dt>
        <dd className="mt-1 whitespace-pre-wrap break-words type-paragraph">{description}</dd>
      </div>}
      <div>
        <dt className="type-caption">Review status</dt>
        <dd className="mt-1">{reviewStatus
          ? <StatusIndicator {...reviewStatus} />
          : <span className="type-paragraph text-ink-2">Not recorded</span>}</dd>
      </div>
    </dl>
  </section>;
}
