import { ArrowDownTrayIcon, ShieldCheckIcon } from "@heroicons/react/24/outline";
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

function Block({ title, intro, children }) {
  return (
    <section className="border-t border-line px-5 py-6 sm:px-8">
      <h3 className="text-[16px] leading-6 font-semibold text-ink">{title}</h3>
      {intro && <p className="mt-0.5 text-[13px] leading-5 text-ink-3">{intro}</p>}
      <div className="mt-3">{children}</div>
    </section>
  );
}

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
        <header className="flex flex-col gap-5 px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-ai-500" />
              AIAE Data Design · Synthetic data package
            </p>
            <h2 className="mt-2 flex flex-wrap items-center gap-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              Synthetic data and mock contracts
              <span className="tag" data-tone={accepted ? "success" : "ai"}>
                {accepted ? "Accepted" : "Draft"} · {version}
              </span>
            </h2>
            <div className="banner mt-3" data-tone="info">
              <div className="flex items-start gap-2">
                <ShieldCheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-primary-ink" aria-hidden="true" {...ICON} />
                <div>
                  <p className="text-[13px] font-semibold text-ink">{banner.title}</p>
                  <p className="mt-1 text-[12px] leading-5 text-ink-2">{banner.body}</p>
                </div>
              </div>
            </div>
          </div>
          <dl className="grid shrink-0 grid-cols-3 gap-2 lg:flex">
            {[
              ["Version", version],
              ["Records", total.toLocaleString("en-IN")],
              ["Scenarios covered", `${covered}/${testScenarios.scenarios.length}`],
            ].map(([label, value]) => (
              <div key={label} className="min-w-0 rounded-ctl border border-line bg-n-25 px-2 py-2 text-center sm:px-3 lg:min-w-[86px]">
                <dt className="eyebrow">{label}</dt>
                <dd className="mt-1 text-[15px] leading-5 font-semibold text-ink tabular-nums">{value}</dd>
              </div>
            ))}
          </dl>
        </header>

        <Block
          title="Dataset"
          intro="One row for each table in the data model, all generated, with the model's own names."
        >
          {whatsappPlaceholder && (
            <p role="status" className="m-0 mb-3 flex items-start gap-2 rounded-ctl border border-warning-200 bg-warning-50 px-3.5 py-2.5 text-[13px] leading-5 text-warning-700">
              <span aria-hidden="true" className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-warning-500" />
              <span>
                <strong className="font-semibold">WhatsApp consent has no source yet.</strong>{" "}
                {whatsapp.text.replace(/\.?$/, ".")} The WhatsApp consent values in the Consent rows are placeholders until it does.
              </span>
            </p>
          )}
          <ul className="m-0 grid list-none grid-cols-1 gap-2 p-0 sm:grid-cols-2 xl:grid-cols-3">
            {entities.map((entity) => (
              <li key={entity.id} className="rounded-ctl border border-line px-4 py-3">
                <span className="flex items-baseline justify-between gap-3">
                  <span className="text-[13px] leading-5 font-semibold text-ink">{entity.label}</span>
                  <span className="text-[15px] leading-5 font-semibold text-ink tabular-nums">
                    {entity.count.toLocaleString("en-IN")}
                  </span>
                </span>
                <span className="block text-[12px] leading-4 text-ink-3">{entity.note}</span>
                {entity.id === "consent" && whatsappPlaceholder && (
                  <span className="tag mt-1.5" data-tone="warning">
                    WhatsApp values are placeholders
                  </span>
                )}
              </li>
            ))}
          </ul>
        </Block>

        <Block title="Dataset preview" intro="Generated sample rows, to show the shape without exposing real customer data.">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-[12px] leading-4 text-ink-3">
              {preview.length} of {entities.find((entity) => entity.id === "lead")?.count ?? 400} lead rows shown
            </p>
            <button type="button" onClick={downloadPreview} className="btn btn--secondary btn--sm">
              <ArrowDownTrayIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Download preview (CSV)
            </button>
          </div>
          <div className="mt-3 overflow-x-auto rounded-ctl border border-line">
            <table className="w-full border-collapse text-left">
              <thead>
                <tr className="border-b border-line bg-n-25">
                  {["Lead", "Age", "Language", "Consent", "DND", "Score", "Segment", "Created"].map((label) => (
                    <th key={label} scope="col" className="eyebrow px-3 py-2">
                      {label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {preview.map((row) => (
                  <tr key={row.id} className="border-b border-line last:border-b-0">
                    <td className="px-3 py-2.5 font-mono text-[12px] text-ink-2">{row.id}</td>
                    <td className="px-3 py-2.5 text-[13px] text-ink">{row.age}</td>
                    <td className="px-3 py-2.5 text-[13px] text-ink">
                      {row.language ? row.language : <span className="tag" data-tone="warning">Not set</span>}
                    </td>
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
        </Block>

        <Block
          title="Test data by scenario"
          intro="The records placed on purpose for each scenario, read from the test cases, so no scenario is left without data."
        >
          <div className="flex flex-col gap-4">
            {requirementList.map((requirement) => {
              const scenarios = testScenarios.scenarios.filter(
                (scenario) => scenario.req === requirement.code,
              );

              return (
                <div key={requirement.id}>
                  <p className="m-0 flex flex-wrap items-center gap-2 text-[13px] leading-5 font-semibold text-ink">
                    <span className="rounded-xs border border-line bg-n-50 px-1.5 py-0.5 font-mono text-[11px] leading-4 text-ink-2">
                      {requirement.code}
                    </span>
                    {requirement.title}
                  </p>
                  <ul className="m-0 mt-1.5 flex list-none flex-col overflow-hidden rounded-ctl border border-line p-0">
                    {scenarios.map((scenario) => (
                      <li
                        key={scenario.id}
                        className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-line px-3.5 py-2 last:border-b-0"
                      >
                        <Link
                          to={`/systems/${system.id}/data/cases`}
                          title="Open the test cases for this scenario"
                          className="shrink-0 font-mono text-[12px] leading-5 font-semibold text-blue-700 hover:underline"
                        >
                          {scenario.id}
                        </Link>
                        <span className="min-w-0 flex-[1_1_16rem] text-[13px] leading-5 text-ink-2">
                          {scenario.title}
                        </span>
                        <span className="rounded-xs border border-ai-200 bg-blue-50 px-1.5 py-0.5 font-mono text-[12px] leading-4 text-blue-700">
                          {scenario.data}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              );
            })}
          </div>
        </Block>

        <Block
          title="Mock contracts"
          intro="The stand-ins the POC runs against. No real service is called. Each says which failures it can simulate, because the failure and recovery cases make a dependency fail on purpose."
        >
          <ul className="m-0 flex list-none flex-col gap-2 p-0">
            {contracts.map((contract) => (
              <li key={contract.id} className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 rounded-ctl border border-line px-4 py-3">
                <span className="min-w-0 flex-[1_1_20rem]">
                  <span className="block text-[13px] leading-5 font-semibold text-ink">{contract.title}</span>
                  <span className="block text-[12px] leading-5 text-ink-3">{contract.detail}</span>
                  <span className="mt-1.5 flex flex-wrap items-center gap-1.5">
                    <span className="eyebrow">Can simulate</span>
                    {contract.failures.map((failure) => (
                      <span key={failure} className="tag" data-tone="warning">
                        {failure}
                      </span>
                    ))}
                  </span>
                </span>
                <span className="flex shrink-0 flex-col items-end gap-1.5">
                  <span className="tag">{contract.kind}</span>
                  <span className="flex flex-wrap justify-end gap-1">
                    {contract.reqs.length > 3 ? (
                      <span className="text-[12px] leading-4 text-ink-3">Every requirement</span>
                    ) : (
                      contract.reqs.map((id) => (
                        <span
                          key={id}
                          title="A requirement whose cases use this"
                          className="rounded-xs bg-n-100 px-1.5 py-0.5 font-mono text-[11px] leading-4 font-medium text-ink-2"
                        >
                          {id}
                        </span>
                      ))
                    )}
                  </span>
                </span>
              </li>
            ))}
          </ul>
        </Block>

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
