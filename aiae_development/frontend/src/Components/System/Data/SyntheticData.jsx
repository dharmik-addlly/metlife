import {
  ArrowRightIcon,
  CheckCircleIcon,
  CheckIcon,
  ShieldCheckIcon,
} from "@heroicons/react/24/outline";
import { directoryUsers, syntheticData } from "../../../data/mockData";
import { syntheticProgress } from "./dataProgress";

const ICON = { strokeWidth: 1.75 };

const nameOf = (personId) =>
  directoryUsers.find((user) => user.id === personId)?.name ?? "Not named";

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
 * Stage 03 output: the synthetic dataset and the mock contracts. Designed and
 * versioned here and accepted once by the Data Owner and Business Owner; Build
 * only loads it.
 */
export default function SyntheticData({ system, onApprove, onContinueToDesign }) {
  const { signoffs, accepted } = syntheticProgress.use(system.id);
  const { banner, entities, distributions, fixtures, contracts, gate, version } =
    syntheticData;
  const total = entities.reduce((sum, entity) => sum + entity.count, 0);

  const sign = (signerId) => {
    const next = signoffs.includes(signerId) ? signoffs : [...signoffs, signerId];

    syntheticProgress.write(system.id, (current) => ({ ...current, signoffs: next }));
    if (gate.signers.every((signer) => next.includes(signer.id))) onApprove?.();
  };

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      {accepted && (
        <section className="flex flex-wrap items-center gap-3 rounded-card border border-success-200 bg-success-50 px-4 py-3.5">
          <CheckCircleIcon className="h-5 w-5 shrink-0 text-success-600" aria-hidden="true" {...ICON} />
          <div className="min-w-0 flex-1 basis-48">
            <p className="text-[14px] leading-6 font-semibold text-ink">
              Synthetic dataset {version} accepted
            </p>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
              Build loads this exact dataset. A change needs a new version and a new acceptance.
            </p>
          </div>
          <button type="button" onClick={onContinueToDesign} className="btn btn--primary btn--sm shrink-0 max-sm:w-full">
            Continue to Design
            <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          </button>
        </section>
      )}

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
              ["Fixtures", fixtures.length],
            ].map(([label, value]) => (
              <div key={label} className="min-w-0 rounded-ctl border border-line bg-n-25 px-2 py-2 text-center sm:px-3 lg:min-w-[86px]">
                <dt className="eyebrow">{label}</dt>
                <dd className="mt-1 text-[15px] leading-5 font-semibold text-ink tabular-nums">{value}</dd>
              </div>
            ))}
          </dl>
        </header>

        <Block title="Dataset" intro="Volumes by entity, all generated.">
          <ul className="m-0 grid list-none grid-cols-1 gap-2 p-0 sm:grid-cols-2">
            {entities.map((entity) => (
              <li key={entity.id} className="rounded-ctl border border-line px-4 py-3">
                <span className="flex items-baseline justify-between gap-3">
                  <span className="text-[13px] leading-5 font-semibold text-ink">{entity.label}</span>
                  <span className="text-[15px] leading-5 font-semibold text-ink tabular-nums">
                    {entity.count.toLocaleString("en-IN")}
                  </span>
                </span>
                <span className="block text-[12px] leading-4 text-ink-3">{entity.note}</span>
              </li>
            ))}
          </ul>
        </Block>

        <Block title="Distributions" intro="The shape the generated values follow, so the data represents real behaviour without being real.">
          <dl className="m-0 rounded-ctl border border-line">
            {distributions.map((item, index) => (
              <div key={item.field} className={`flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 px-4 py-2.5 ${index ? "border-t border-line" : ""}`}>
                <dt className="text-[13px] leading-5 text-ink-3">{item.field}</dt>
                <dd className="m-0 text-[13px] leading-5 font-medium text-ink">{item.shape}</dd>
              </div>
            ))}
          </dl>
        </Block>

        <Block title="Edge-case fixtures" intro="Records placed on purpose at the limits the test cases check.">
          <ul className="m-0 grid list-none grid-cols-1 gap-2 p-0 sm:grid-cols-2">
            {fixtures.map((fixture) => (
              <li key={fixture.id} className="rounded-ctl border border-line px-4 py-3">
                <span className="block text-[13px] leading-5 font-semibold text-ink">{fixture.title}</span>
                <span className="block text-[12px] leading-4 text-ink-3">{fixture.detail}</span>
              </li>
            ))}
          </ul>
        </Block>

        <Block title="Mock contracts" intro="Consent, permission and integration stubs the POC runs against. No real service is called.">
          <ul className="m-0 flex list-none flex-col gap-2 p-0">
            {contracts.map((contract) => (
              <li key={contract.id} className="flex flex-wrap items-start justify-between gap-2 rounded-ctl border border-line px-4 py-3">
                <span className="min-w-0 flex-1 basis-64">
                  <span className="block text-[13px] leading-5 font-semibold text-ink">{contract.title}</span>
                  <span className="block text-[12px] leading-4 text-ink-3">{contract.detail}</span>
                </span>
                <span className="tag shrink-0">{contract.kind}</span>
              </li>
            ))}
          </ul>
        </Block>

        {!accepted && (
          <section className="border-t border-line bg-n-25 px-5 py-4 sm:px-8">
            <p className="text-[13px] leading-5 font-semibold text-ink">{gate.question}</p>
            <p className="mt-0.5 text-[12px] leading-4 text-ink-3">
              Both owners accept it. Acceptance versions the dataset and unlocks Design.
            </p>
            <ul className="m-0 mt-3 grid list-none grid-cols-1 gap-2 p-0 sm:grid-cols-2">
              {gate.signers.map((signer) => (
                <li key={signer.id} className="flex items-center justify-between gap-3 rounded-ctl border border-line bg-surface px-3 py-2.5">
                  <span className="min-w-0">
                    <span className="block text-[13px] leading-5 font-semibold text-ink">{signer.role}</span>
                    <span className="block truncate text-[12px] leading-4 text-ink-3">{nameOf(signer.personId)}</span>
                  </span>
                  {signoffs.includes(signer.id) ? (
                    <span className="tag shrink-0" data-tone="success">Accepted</span>
                  ) : (
                    <button type="button" onClick={() => sign(signer.id)} className="btn btn--approve btn--sm shrink-0">
                      <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                      Accept
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </section>
        )}
      </article>
    </div>
  );
}
