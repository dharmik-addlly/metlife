import { ReviewTable } from "../Shared/ReviewDocument.jsx";

export default function TestCases(props) {
  return <ReviewTable {...props} cases />;
}

export function TestCoverageNotice({ coverage }) {
  const { blocked, deferred } = coverage;
  if (!blocked.length && !deferred.length) return null;
  return <section className="card space-y-3 px-5 py-4" aria-label="Test coverage">
    {blocked.length > 0 && <>
      <h2 className="type-section-title">Blocking approval · {blocked.length} required {blocked.length === 1 ? "scenario" : "scenarios"}</h2>
      <ul className="list-disc space-y-2 pl-5">{blocked.map(({ scenario_id, cases }) =>
        <li key={scenario_id}><strong>{scenario_id}</strong>{cases.length ? cases.map(item =>
          <div key={item.case_id}>{item.case_id} · {item.title}<br />{item.reasons.join(" ") || "This scenario needs a mandatory, runnable test."}</div>
        ) : <div>No test covers this scenario. Request a case linked to this ID.</div>}</li>)}</ul>
    </>}
    {deferred.length > 0 && <details open>
      <summary className="cursor-pointer font-semibold">Deferred optional tests ({deferred.length})</summary>
      <p className="hint my-2">These tests can run once their prerequisites are met. You can approve the test plan if all required scenarios are covered.</p>
      <ul className="list-disc space-y-2 pl-5">{deferred.map(item =>
        <li key={item.case_id}><strong>{item.case_id}</strong> · {item.title}
          <div className="hint">{item.scenario_ids.join(", ")}</div><div>{item.reasons.join(" ")}</div></li>)}</ul>
    </details>}
  </section>;
}
