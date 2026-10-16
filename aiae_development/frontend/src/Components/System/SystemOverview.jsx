import { useNavigate } from "react-router-dom";
import {
  AdjustmentsHorizontalIcon,
  ArrowRightIcon,
  DocumentTextIcon,
  Square3Stack3DIcon,
} from "@heroicons/react/24/outline";
import {
  directoryUsers,
  repositoryConnection,
  systemFiles,
  systemOverview,
  workspace,
} from "../../data/mockData";
import ProgressRing from "../../util/ProgressRing";

const ICON = { strokeWidth: 1.75 };

export default function SystemOverview({
  system,
  moduleName,
  stageIndex,
  stageTotal,
  modulePercent,
}) {
  const navigate = useNavigate();

  const { blueprint, deliverables, owners, nextStep } = systemOverview;
  const repository = repositoryConnection.repositories[0];

  const remaining = systemFiles.questionsTotal - systemFiles.questionsAnswered;
  const nextStepLabel = `${nextStep.prefix} (${remaining} ${
    remaining === 1 ? "question" : "questions"
  })`;

  const openNextStep = () =>
    navigate(`/systems/${system.id}/${nextStep.module}/${nextStep.view}`);

  return (
    <div className="flex flex-col gap-6">
      <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div>
          <p className="eyebrow">System home</p>
          <h2 className="mt-2 text-[26px] leading-9 font-semibold tracking-[-0.022em] text-ink">
            {system.name}
          </h2>

          {system.summary && (
            <p className="mt-2 max-w-[660px] text-[14px] leading-6 text-ink-2">
              {system.summary}
            </p>
          )}

          <div className="mt-3 flex flex-wrap items-center gap-2">
            <span className="tag">
              <span
                aria-hidden="true"
                className="grid h-4 w-4 shrink-0 place-items-center rounded-xs bg-warning-50 text-[10px] leading-none font-bold text-warning-700"
              >
                {workspace.regionCode}
              </span>
              {workspace.regionName} · {system.stage}
            </span>
          </div>
        </div>

        <section aria-label="Progress and next step" className="card px-5 py-4">
          <div className="flex items-center gap-4">
            <ProgressRing
              percent={modulePercent}
              size={56}
              thickness={4}
              showValue
              label={`${modulePercent}% through ${moduleName}`}
            />

            <div className="min-w-0">
              <p className="text-xs leading-4 text-ink-3">Overall progress</p>
              <p className="mt-0.5 truncate text-[15px] leading-5 font-semibold text-ink">
                {moduleName}
              </p>
              <p className="text-xs leading-4 text-ink-3">
                Stage {stageIndex} of {stageTotal}
              </p>
            </div>
          </div>

          <div className="my-3.5 border-t border-line" />

          <p className="text-xs leading-4 text-ink-3">Your next step</p>
          <p className="mt-1 text-[14px] leading-5 font-semibold text-ink">
            {nextStepLabel}
          </p>

          <button
            type="button"
            className="btn btn--primary mt-3 w-full"
            onClick={openNextStep}
          >
            Continue
            <ArrowRightIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
          </button>
        </section>
      </div>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        <section className="card flex flex-col overflow-hidden">
          <PanelHead
            icon={AdjustmentsHorizontalIcon}
            title="System Blueprint & Rules"
            description="Core operational parameters agreed across discovery and requirements"
          />

          <dl className="px-5">
            {blueprint.rows.map((row) => (
              <div
                key={row.label}
                className="grid grid-cols-1 gap-x-4 gap-y-0.5 border-b border-line py-2.5 last:border-0 sm:grid-cols-[150px_minmax(0,1fr)]"
              >
                <dt className="text-[13px] leading-5 text-ink-3">
                  {row.label}
                </dt>
                <dd className="min-w-0 text-[13px] leading-5">
                  {row.mono ? (
                    <code className="rounded-xs bg-ai-50 px-1.5 py-0.5 text-ink-2">
                      {row.value}
                    </code>
                  ) : (
                    <span className="font-semibold text-ink">{row.value}</span>
                  )}
                  {row.suffix && (
                    <span className="text-ink-2"> {row.suffix}</span>
                  )}
                </dd>
              </div>
            ))}
          </dl>

          <div className="mt-auto flex flex-wrap items-center justify-between gap-3 border-t border-line bg-n-25 px-5 py-3">
            <p className="flex items-center gap-2 text-[12px] leading-4 text-ink-3">
              <DocumentTextIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Based on{" "}
              <span className="font-semibold text-ink-2">
                {blueprint.basedOn.documents} source documents
              </span>{" "}
              and{" "}
              <span className="font-semibold text-ink-2">
                {blueprint.basedOn.answers} clarification answers.
              </span>
            </p>

            <button
              type="button"
              className="link inline-flex shrink-0 items-center gap-1.5 text-[13px] font-medium whitespace-nowrap"
            >
              View files
              <ArrowRightIcon
                className="h-3.5 w-3.5 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
            </button>
          </div>
        </section>

        <section className="card flex flex-col overflow-hidden">
          <PanelHead
            icon={Square3Stack3DIcon}
            title="Deliverables & Governance"
            description="Signed-off specifications & ownership"
          />

          <ul className="flex flex-col gap-2 px-5 pt-4">
            {deliverables.map((item) => (
              <li key={item.id}>
                <div className="flex items-center gap-3 rounded-ctl border border-line bg-n-25 px-3 py-2.5">
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[13px] leading-5 font-semibold text-ink">
                      {item.title}
                    </p>
                    <p className="truncate text-xs leading-4 text-ink-3">
                      {item.detail}
                    </p>
                  </div>

                  <span className="tag shrink-0">{item.status}</span>

                  <button
                    type="button"
                    className="btn btn--secondary shrink-0 px-3 pointer-fine:md:h-8"
                  >
                    {item.action}
                  </button>
                </div>
              </li>
            ))}
          </ul>

          <dl className="mt-4 px-5">
            {owners.map((owner, index) => {
              const person = directoryUsers.find(
                (user) => user.id === owner.personId,
              );

              return (
                <div
                  key={owner.label}
                  className={`flex items-center justify-between gap-4 py-2.5 ${
                    index === 0 ? "border-t border-line" : ""
                  }`}
                >
                  <dt className="text-[13px] leading-5 text-ink-3">
                    {owner.label}
                  </dt>
                  <dd className="truncate text-[13px] leading-5 font-semibold text-ink">
                    {person?.name ?? "Unassigned"}
                  </dd>
                </div>
              );
            })}

            <div className="flex items-center justify-between gap-4 border-t border-line py-2.5">
              <dt className="text-[13px] leading-5 text-ink-3">Repository</dt>
              <dd className="min-w-0">
                <code
                  className="block truncate rounded-xs bg-n-100 px-1.5 py-0.5 text-[12px] leading-4 text-ink-2"
                  title={repository?.slug}
                >
                  {systemOverview.repositoryLabel}
                </code>
              </dd>
            </div>
          </dl>

          <div className="mt-auto" />
        </section>
      </div>
    </div>
  );
}

function PanelHead({ icon: Icon, title, description }) {
  return (
    <div className="flex items-start gap-3 border-b border-line px-5 py-4">
      <span
        aria-hidden="true"
        className="grid h-9 w-9 shrink-0 place-items-center rounded-ctl bg-ai-50 text-ai-600"
      >
        <Icon className="h-[18px] w-[18px]" {...ICON} />
      </span>

      <div className="min-w-0">
        <h3 className="text-[15px] leading-5 font-semibold text-ink">
          {title}
        </h3>
        <p className="mt-0.5 text-[13px] leading-5 text-ink-3">{description}</p>
      </div>
    </div>
  );
}
