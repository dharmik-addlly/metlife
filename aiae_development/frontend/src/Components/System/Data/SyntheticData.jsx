import { useState } from "react";
import { ArrowDownTrayIcon, ShieldCheckIcon, ChevronDownIcon, DocumentTextIcon, ExclamationTriangleIcon } from "@heroicons/react/24/outline";
import { Link } from "react-router-dom";
import {
  dataModel,
  requirements as requirementList,
  syntheticData,
  testScenarios,
} from "../../../data/mockData";
import { mappingProgress, syntheticProgress } from "./dataProgress";
import { testCasesProgress } from "../Requirement/testCasesProgress";
import { fieldOrigin } from "./modelOrigin";
import SignoffGate from "../SignoffGate";

const ICON = { strokeWidth: 1.75 };

/**
 * The synthetic dataset and the mock contracts: the test data for the cases.
 * Designed and versioned here and accepted by the Data Owner and the Business
 * Owner once the cases are locked; Build only loads it.
 */
export default function SyntheticData({ system, onRequestChanges, onContinueToDesign }) {
  const { signoffs: given, accepted } = syntheticProgress.use(system.id);
  const casesLocked = Boolean(testCasesProgress.use(system.id).locked);
  const decisions = mappingProgress.use(system.id).decisions ?? {};
  const signoffs = given ?? {};

  const { banner, entities, preview, contracts, gate, version } = syntheticData;
  const total = entities.reduce((sum, entity) => sum + entity.count, 0);
  const [view, setView] = useState("datasets");
  const [selectedEntity, setSelectedEntity] = useState("lead");
  const [expandedRequirement, setExpandedRequirement] = useState(null);
  const [expandedContract, setExpandedContract] = useState(null);
  const selected = entities.find((entity) => entity.id === selectedEntity) ?? entities[0];

  /* Every table in the data model has rows, and every scenario has the data it needs. */
  const missingTables = dataModel.entities.filter(
    (table) => !entities.some((entity) => entity.id === table.id && entity.count > 0),
  );
  const uncovered = testScenarios.scenarios.filter((scenario) => !scenario.data?.trim());
  const covered = testScenarios.scenarios.length - uncovered.length;

  /* A column built on a field with no source is a placeholder until it has one. */
  const whatsapp = fieldOrigin("consent", { id: "whatsapp_template_consent" }, decisions);
  const whatsappPlaceholder = whatsapp.kind === "held" || whatsapp.kind === "none";

  const downloadPreview = () => {
    const columns = [
      ["Lead ID", "id"],
      ["Age", "age"],
      ["Language", "language"],
      ["Consent", "consent"],
      ["DND", "dnd"],
      ["Score", "score"],
      ["Segment", "segment"],
      ["Created", "created"],
    ];
    const escape = (value) => `"${String(value).replaceAll('"', '""')}"`;
    const csv = [
      columns.map(([label]) => label).join(","),
      ...preview.map((row) => columns.map(([, key]) => escape(row[key] ?? "")).join(",")),
    ].join("\n");
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `synthetic-leads-${version}-preview.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  /** One owner accepts. When every owner has, the dataset is accepted and locked. */
  const sign = (roleId) =>
    syntheticProgress.write(system.id, (current) => {
      if (current.signoffs?.[roleId]) return current;

      const next = {
        ...(current.signoffs ?? {}),
        [roleId]: { at: new Date().toISOString() },
      };

      return {
        ...current,
        signoffs: next,
        accepted: gate.signers.every((signer) => next[signer.id]),
      };
    });

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <article className="card overflow-hidden px-0 py-0">
        <header className="border-b border-line px-4 py-5 sm:px-6 sm:py-6">
          <div className="flex flex-col justify-between gap-5 lg:flex-row lg:items-start">
            <div className="min-w-0">
              <p className="flex items-center gap-2 text-[11px] font-semibold tracking-[0.07em] text-ai-700 uppercase">
                <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-ai-500" />
                AIAE Data Design · Synthetic data package
              </p>
              <h2 className="mt-2 flex flex-wrap items-center gap-2 text-[22px] leading-8 font-semibold tracking-[-0.02em] text-ink sm:text-[24px]">
                Synthetic data and mock contracts
                <span className="tag" data-tone={accepted ? "success" : "ai"}>
                  {accepted ? "Accepted" : "Draft"} · {version}
                </span>
              </h2>
              <p className="mt-1 max-w-[680px] text-[13px] leading-5 text-ink-2">
                Review the generated tables, check scenario coverage and simulated services, then accept the test data.
              </p>
            </div>
            <dl className="grid grid-cols-3 gap-2 lg:shrink-0">
              {[
                ["Version", version],
                ["Records", total.toLocaleString("en-IN")],
                ["Scenarios covered", `${covered}/${testScenarios.scenarios.length}`],
              ].map(([label, value]) => (
                <div key={label} className="min-w-0 rounded-ctl border border-line bg-n-25 px-2 py-2 text-center sm:min-w-[90px] sm:px-3">
                  <dt className="eyebrow">{label}</dt>
                  <dd className="mt-1 text-[15px] font-semibold leading-5 text-ink tabular-nums">{value}</dd>
                </div>
              ))}
            </dl>
          </div>
          <div className="mt-4 flex items-start gap-2 border-t border-line pt-3">
            <ShieldCheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-primary-ink" aria-hidden="true" {...ICON} />
            <div className="min-w-0">
              <p className="text-[13px] font-medium text-ink">{banner.title}</p>
              <p className="mt-0.5 text-[12px] leading-5 text-ink-3">{banner.body}</p>
            </div>
          </div>
        </header>

        <nav role="tablist" aria-label="Synthetic data sections" className="flex gap-5 overflow-x-auto border-b border-line px-4 sm:gap-7 sm:px-6">
          {[
            { id: "datasets", label: "Datasets", count: entities.length },
            { id: "scenarios", label: "Scenario coverage", count: testScenarios.scenarios.length },
            { id: "contracts", label: "Mock contracts", count: contracts.length },
          ].map((tab) => (
            <button
              key={tab.id}
              type="button"
              role="tab"
              id={`synthetic-tab-${tab.id}`}
              aria-selected={view === tab.id}
              aria-controls={`synthetic-panel-${tab.id}`}
              onClick={() => setView(tab.id)}
              className={`flex shrink-0 items-center gap-2 border-b-2 px-1 py-3 text-[13px] font-medium transition-colors sm:text-[14px] ${view === tab.id ? "border-primary font-semibold text-primary-ink" : "border-transparent text-ink-3 hover:text-ink"}`}
            >
              {tab.label}
              <span className="rounded-full bg-n-100 px-2 py-0.5 text-[11px] text-ink-2 tabular-nums">{tab.count}</span>
            </button>
          ))}
        </nav>

        {view === "datasets" && (
          <section role="tabpanel" id="synthetic-panel-datasets" aria-labelledby="synthetic-tab-datasets" className="min-w-0 px-4 py-5 sm:px-6 sm:py-6">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="text-[16px] font-semibold leading-6 text-ink">Generated datasets</h3>
                <p className="mt-0.5 text-[13px] leading-5 text-ink-3">Select a table to inspect its record count and available sample data.</p>
              </div>
              <span className="tag" data-tone="info">{entities.length} model tables</span>
            </div>
            {whatsappPlaceholder && (
              <div role="status" className="mt-4 flex gap-2 border-y border-line py-3 text-[13px] leading-5">
                <ExclamationTriangleIcon className="mt-0.5 h-4 w-4 shrink-0 text-warning-600" aria-hidden="true" {...ICON} />
                <p className="text-ink-2">
                  <span className="font-semibold text-ink">WhatsApp consent has no source yet.</span>{" "}
                  {whatsapp.text.replace(/\.?$/, ".")} The WhatsApp consent values in the Consent rows are placeholders until it does.
                </p>
              </div>
            )}
            <ul className="mt-4 grid list-none grid-cols-1 gap-2 p-0 sm:grid-cols-2 xl:grid-cols-3">
              {entities.map((entity) => (
                <li key={entity.id} className="min-w-0">
                  <button
                    type="button"
                    onClick={() => setSelectedEntity(entity.id)}
                    aria-pressed={selected?.id === entity.id}
                    className={`flex h-full w-full flex-col rounded-ctl border px-4 py-3 text-left transition-colors ${selected?.id === entity.id ? "border-blue-300 bg-blue-25" : "border-line bg-surface hover:bg-n-25"}`}
                  >
                    <span className="flex w-full items-baseline justify-between gap-3">
                      <span className={`text-[13px] leading-5 font-semibold ${selected?.id === entity.id ? "text-primary-ink" : "text-ink"}`}>{entity.label}</span>
                      <span className="shrink-0 text-[16px] leading-5 font-semibold text-ink tabular-nums">{entity.count.toLocaleString("en-IN")}</span>
                    </span>
                    <span className="mt-1 text-[12px] leading-4 text-ink-3">{entity.note}</span>
                    {entity.id === "consent" && whatsappPlaceholder && <span className="tag mt-2 self-start" data-tone="warning">WhatsApp values are placeholders</span>}
                  </button>
                </li>
              ))}
            </ul>

            <div className="mt-6 border-t border-line pt-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="text-[16px] font-semibold leading-6 text-ink">{selected?.label} · Dataset preview</h3>
                  <p className="mt-0.5 text-[12px] leading-5 text-ink-3">
                    {selectedEntity === "lead"
                      ? `${preview.length} of ${selected?.count ?? 400} lead rows shown · Generated sample records`
                      : `${selected?.count.toLocaleString("en-IN")} generated records · Row preview not provided for this table`}
                  </p>
                </div>
                {selectedEntity === "lead" && (
                  <button type="button" onClick={downloadPreview} className="btn btn--secondary btn--sm">
                    <ArrowDownTrayIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                    Download preview (CSV)
                  </button>
                )}
              </div>
              {selectedEntity === "lead" ? (
                <div className="mt-3 max-w-full overflow-x-auto rounded-ctl border border-line">
                  <table className="w-full min-w-[690px] border-collapse text-left">
                    <thead>
                      <tr className="border-b border-line bg-n-25">
                        {["Lead", "Age", "Language", "Consent", "DND", "Score", "Segment", "Created"].map((label) => (
                          <th key={label} scope="col" className="eyebrow whitespace-nowrap px-3 py-2">{label}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {preview.map((row) => (
                        <tr key={row.id} className="border-b border-line last:border-b-0 hover:bg-n-25">
                          <td className="px-3 py-2.5 font-mono text-[12px] text-ink-2">{row.id}</td>
                          <td className="px-3 py-2.5 text-[13px] text-ink">{row.age}</td>
                          <td className="px-3 py-2.5 text-[13px] text-ink">{row.language || <span className="tag" data-tone="warning">Not set</span>}</td>
                          <td className="px-3 py-2.5 font-mono text-[12px] text-ink-2">{row.consent}</td>
                          <td className="px-3 py-2.5 text-[13px] text-ink">{row.dnd ? "Yes" : "No"}</td>
                          <td className="px-3 py-2.5 text-[13px] font-semibold text-ink tabular-nums">{row.score}</td>
                          <td className="px-3 py-2.5 text-[13px] text-ink-2">{row.segment}</td>
                          <td className="px-3 py-2.5 font-mono text-[12px] text-ink-2">{row.created}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div className="mt-3 flex items-start gap-3 rounded-ctl border border-line bg-n-25 px-4 py-4">
                  <DocumentTextIcon className="h-5 w-5 shrink-0 text-ink-3" aria-hidden="true" {...ICON} />
                  <div>
                    <p className="text-[13px] font-medium text-ink">No sample rows supplied for {selected?.label}</p>
                    <p className="mt-1 text-[12px] leading-5 text-ink-3">{selected?.note} This package currently provides detailed preview rows for the Lead dataset only.</p>
                  </div>
                </div>
              )}
            </div>
          </section>
        )}

        {view === "scenarios" && (
          <section role="tabpanel" id="synthetic-panel-scenarios" aria-labelledby="synthetic-tab-scenarios" className="min-w-0 px-4 py-5 sm:px-6 sm:py-6">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="text-[16px] font-semibold leading-6 text-ink">Test data by scenario</h3>
                <p className="mt-0.5 max-w-[690px] text-[13px] leading-5 text-ink-3">The records placed on purpose for each scenario, read from the test cases, so no scenario is left without data.</p>
              </div>
              <span className="tag" data-tone={uncovered.length ? "warning" : "success"}>{covered}/{testScenarios.scenarios.length} covered</span>
            </div>
            <div className="mt-4 flex flex-col gap-2">
              {requirementList.map((requirement) => {
                const scenarios = testScenarios.scenarios.filter((scenario) => scenario.req === requirement.code);
                const expanded = expandedRequirement === requirement.id;
                return (
                  <section key={requirement.id} className="overflow-hidden rounded-ctl border border-line">
                    <button
                      type="button"
                      onClick={() => setExpandedRequirement(expanded ? null : requirement.id)}
                      aria-expanded={expanded}
                      aria-controls={`synthetic-scenarios-${requirement.id}`}
                      className={`flex w-full items-center gap-3 px-3 py-3 text-left transition-colors sm:px-4 ${expanded ? "bg-blue-25" : "bg-surface hover:bg-n-25"}`}
                    >
                      <span className="shrink-0 rounded-xs border border-line bg-n-50 px-1.5 py-0.5 font-mono text-[11px] text-ink-2">{requirement.code}</span>
                      <span className="min-w-0 flex-1 text-[13px] font-semibold leading-5 text-ink">{requirement.title}</span>
                      <span className="shrink-0 text-[12px] text-ink-3 tabular-nums">{scenarios.length} cases</span>
                      <ChevronDownIcon className={`h-4 w-4 shrink-0 text-ink-3 transition-transform ${expanded ? "rotate-180" : ""}`} aria-hidden="true" {...ICON} />
                    </button>
                    {expanded && (
                      <ul id={`synthetic-scenarios-${requirement.id}`} className="m-0 list-none border-t border-line p-0">
                        {scenarios.length ? scenarios.map((scenario) => (
                          <li key={scenario.id} className="flex flex-wrap items-start gap-x-3 gap-y-1 border-b border-line px-3 py-3 last:border-b-0 sm:px-4">
                            <Link to={`/systems/${system.id}/data/cases`} title="Open the test cases for this scenario" className="shrink-0 font-mono text-[12px] font-semibold leading-5 text-blue-700 hover:underline">{scenario.id}</Link>
                            <span className="min-w-0 flex-[1_1_15rem] text-[13px] leading-5 text-ink-2">{scenario.title}</span>
                            <span className="max-w-full break-all rounded-xs border border-ai-200 bg-blue-50 px-1.5 py-0.5 font-mono text-[12px] leading-4 text-blue-700">{scenario.data}</span>
                          </li>
                        )) : <li className="px-4 py-3 text-[13px] text-ink-3">No scenarios listed for this requirement.</li>}
                      </ul>
                    )}
                  </section>
                );
              })}
            </div>
          </section>
        )}

        {view === "contracts" && (
          <section role="tabpanel" id="synthetic-panel-contracts" aria-labelledby="synthetic-tab-contracts" className="min-w-0 px-4 py-5 sm:px-6 sm:py-6">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="text-[16px] font-semibold leading-6 text-ink">Mock contracts</h3>
                <p className="mt-0.5 max-w-[700px] text-[13px] leading-5 text-ink-3">The stand-ins the POC runs against. No real service is called. Open a contract to inspect its simulated failures and requirements.</p>
              </div>
              <span className="tag">{contracts.length} contracts</span>
            </div>
            <ul className="m-0 mt-4 flex list-none flex-col gap-2 p-0">
              {contracts.map((contract) => {
                const expanded = expandedContract === contract.id;
                return (
                  <li key={contract.id} className="overflow-hidden rounded-ctl border border-line">
                    <button type="button" onClick={() => setExpandedContract(expanded ? null : contract.id)} aria-expanded={expanded} aria-controls={`synthetic-contract-${contract.id}`} className={`flex w-full items-center gap-3 px-3 py-3 text-left transition-colors sm:px-4 ${expanded ? "bg-blue-25" : "bg-surface hover:bg-n-25"}`}>
                      <span className="min-w-0 flex-1">
                        <span className="block text-[13px] font-semibold leading-5 text-ink">{contract.title}</span>
                        <span className="mt-0.5 block text-[12px] leading-5 text-ink-3">{contract.detail}</span>
                      </span>
                      <span className="tag shrink-0">{contract.kind}</span>
                      <ChevronDownIcon className={`h-4 w-4 shrink-0 text-ink-3 transition-transform ${expanded ? "rotate-180" : ""}`} aria-hidden="true" {...ICON} />
                    </button>
                    {expanded && (
                      <div id={`synthetic-contract-${contract.id}`} className="grid gap-4 border-t border-line bg-n-25 px-3 py-3 sm:grid-cols-2 sm:px-4">
                        <div>
                          <p className="eyebrow">Can simulate</p>
                          <div className="mt-2 flex flex-wrap gap-1.5">
                            {contract.failures.map((failure) => <span key={failure} className="tag" data-tone="warning">{failure}</span>)}
                          </div>
                        </div>
                        <div>
                          <p className="eyebrow">Linked requirements</p>
                          <div className="mt-2 flex flex-wrap gap-1.5">
                            {contract.reqs.length > 3 ? <span className="text-[13px] text-ink-2">Every requirement</span> : contract.reqs.map((id) => <span key={id} className="rounded-xs bg-n-100 px-2 py-1 font-mono text-[12px] text-ink-2">{id}</span>)}
                          </div>
                        </div>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          </section>
        )}

        <div className="border-t border-line bg-n-25 p-4 sm:p-6">
          <SignoffGate
            id="synthetic-signoff"
            code={gate.code}
            title="Accept the synthetic data"
            approvedTitle={`Synthetic dataset ${version} accepted`}
            intro={`The Data Owner and the Business Owner accept that this data stands for real behaviour without being real. Acceptance versions the dataset and opens ${gate.unlocks}.`}
            approvedIntro={`Build loads this exact dataset. A change needs a new version and a new acceptance. ${gate.unlocks} is next.`}
            covers={[
              `${total.toLocaleString("en-IN")} records across all ${dataModel.entities.length} tables of the data model`,
              `Test data for ${covered} of ${testScenarios.scenarios.length} scenarios`,
              `${contracts.length} mock contracts, each with the failures it can simulate`,
              ...(whatsappPlaceholder
                ? ["WhatsApp consent values are placeholders until the field has a source"]
                : []),
            ]}
            checks={[
              {
                met: casesLocked,
                label: casesLocked
                  ? "Test cases locked"
                  : "Test cases are not locked yet",
              },
              {
                met: missingTables.length === 0,
                label:
                  missingTables.length === 0
                    ? "Every table in the data model has data"
                    : `${missingTables.length} tables in the data model have no data`,
              },
              {
                met: uncovered.length === 0,
                label:
                  uncovered.length === 0
                    ? "Every scenario has test data"
                    : `${uncovered.length} scenarios have no test data`,
              },
            ]}
            signers={gate.signers}
            signoffs={signoffs}
            approved={Boolean(accepted)}
            onSign={sign}
            onRequestChanges={onRequestChanges}
            requestHint="Not right yet? Ask for changes. AIAE revises the dataset and both owners accept the new version."
            onContinue={onContinueToDesign}
            continueLabel={`Continue to ${gate.unlocks}`}
            confirmDescription="You are agreeing that this synthetic dataset and its mock contracts are right for testing. After both owners accept, a change needs a new version."
            confirmNote={`Accepting versions the dataset and opens ${gate.unlocks}.`}
          />
        </div>
      </article>
    </div>
  );
}
