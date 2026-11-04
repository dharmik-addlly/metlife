import { useNavigate } from "react-router-dom";
import {
  AdjustmentsHorizontalIcon,
  ArrowRightIcon,
  DocumentTextIcon,
  Square3Stack3DIcon,
} from "@heroicons/react/24/outline";
import {
  directoryUsers,
  repositoryBaseline,
  repositoryConnection,
  systemFiles,
  systemOverview,
  workspace,
} from "../../data/mockData";
import ProgressRing from "../../util/ProgressRing";
import { countedLifecycleModules } from "../../util/Common";
import { repositoryProgress } from "./Requirement/repositoryProgress";

const ICON = { strokeWidth: 1.75 };

export default function SystemOverview({
  system,
  moduleName,
  stageIndex,
  stageTotal,
  modulePercent,
  stages = [],
  completedStages = 0,
  upcomingStage = null,
  nextView = null,
  onViewFiles,
}) {
  const navigate = useNavigate();
  const repo = repositoryProgress.use(system.id);

  const { blueprint, deliverables, owners, nextStep } = systemOverview;
  const repository = repositoryConnection.repositories[0];

  const remaining = systemFiles.questionsTotal - systemFiles.questionsAnswered;
  const currentModule = countedLifecycleModules.find(
    (module) => module.label === moduleName,
  );

  /* The next thing to do follows the work: while the conversation is still
     open it is that, and once it is answered it is the stage in progress. */
  const inContext =
    stages.length === 0 || stages[0].percent < 100;

  const nextStepLabel = inContext
    ? `${nextStep.prefix} (${remaining} ${
        remaining === 1 ? "question" : "questions"
      })`
    : `Continue ${moduleName}`;

  const openNextStep = () =>
    navigate(
      inContext || !nextView
        ? `/systems/${system.id}/${nextStep.module}/${nextStep.view}`
        : `/systems/${system.id}/${nextView.module}/${nextView.view}`,
    );

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-5">
      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-ai-500"
              />
              System home · {workspace.regionName}
            </p>

            <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              {system.name}
            </h2>

            {system.summary && (
              <p className="mt-1.5 max-w-[660px] text-[13px] leading-5 text-ink-2">
                {system.summary}
              </p>
            )}

            <div className="mt-3 flex flex-wrap items-center gap-2">
              <span className="tag">
                <span
                  aria-hidden="true"
                  className="grid h-4 w-4 shrink-0 place-items-center rounded-xs bg-primary text-[10px] leading-none font-bold text-on-solid"
                >
                  {workspace.regionCode}
                </span>
                {workspace.regionName} · {system.stage}
              </span>
            </div>
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2 lg:flex">
            <Stat label="Progress" value={`${modulePercent}%`} />
            <Stat label="Stage" value={`${stageIndex}/${stageTotal}`} />
            <Stat
              label="Status"
              value={modulePercent >= 100 ? "Complete" : "In progress"}
              tone={modulePercent >= 100 ? "approved" : true}
            />
          </dl>
        </header>

        <section
          aria-label="Progress and next step"
          className="grid gap-5 border-t border-line px-5 py-5 sm:px-8 lg:grid-cols-[auto_minmax(0,1fr)_300px] lg:items-center lg:gap-8"
        >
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
                Stage {stageIndex} of {stageTotal} · {completedStages} complete
              </p>
              {currentModule?.stageId && (
                <p className="mt-0.5 text-xs leading-4 text-ink-3">
                  Flow stage {currentModule.stageId}
                  {currentModule.gateQuestion ? ` · ${currentModule.gateQuestion}` : ""}
                </p>
              )}
            </div>
          </div>

          <div className="min-w-0">
            <div
              role="img"
              aria-label={`Stage ${stageIndex} of ${stageTotal}: ${moduleName}`}
              className="flex gap-1"
            >
              {(stages.length ? stages : countedLifecycleModules).map((stage) => (
                <span
                  key={stage.id}
                  title={`${stage.label}${countedLifecycleModules.find((m) => m.id === stage.id)?.stageId ? ` (stage ${countedLifecycleModules.find((m) => m.id === stage.id).stageId})` : ""} · ${stage.percent ?? 0}%`}
                  className="h-1.5 min-w-0 flex-1 overflow-hidden rounded-full bg-n-100"
                >
                  <span
                    className="block h-full rounded-full bg-primary transition-[width] duration-500 ease-out"
                    style={{
                      width: `${Math.max(stage.percent ?? 0, stage.percent ? 4 : 0)}%`,
                    }}
                  />
                </span>
              ))}
            </div>

            <div className="mt-2 flex flex-wrap items-center justify-between gap-x-4 gap-y-0.5 text-xs leading-4 text-ink-3">
              <span>
                {completedStages} of {stageTotal} stages complete
              </span>
              {upcomingStage ? (
                <span>Next stage: {upcomingStage.label}</span>
              ) : (
                <span>All stages complete</span>
              )}
            </div>
          </div>

          <div className="w-full border-t border-line pt-5 lg:border-t-0 lg:border-l lg:pt-0 lg:pl-6">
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
          </div>
        </section>
      </article>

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
               onClick={onViewFiles}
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
                    onClick={() => navigate(`/systems/${system.id}/${item.to}`)}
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

            <div className="flex items-center justify-between gap-4 border-t border-line py-2.5">
              <dt className="text-[13px] leading-5 text-ink-3">
                {repositoryBaseline.title}
              </dt>
              <dd className="flex min-w-0 items-center gap-2 text-[13px] leading-5 font-semibold text-ink">
                <span
                  className={
                    repo.baselineVerified ? "text-success-700" : "text-warning-700"
                  }
                >
                  {repo.baselineVerified
                    ? repo.scope === "new"
                      ? repositoryBaseline.overviewStatus.notApplicable
                      : repositoryBaseline.overviewStatus.verified
                    : repo.status === "connected"
                      ? repositoryBaseline.overviewStatus.pending
                      : repositoryBaseline.overviewStatus.notConnected}
                </span>
                {!repo.baselineVerified && (
                  <button
                    type="button"
                    className="link-btn text-[12px]"
                    onClick={() =>
                      navigate(`/systems/${system.id}/requirements/review`)
                    }
                  >
                    {repo.status === "connected" ? "Record" : "Connect"}
                  </button>
                )}
              </dd>
            </div>
          </dl>

          <div className="mt-auto" />
        </section>
      </div>
    </div>
  );
}

function Stat({ label, value, tone = false }) {
  return (
    <div className="min-w-0 rounded-ctl border border-line bg-n-25 px-2 py-2 text-center sm:px-3 lg:min-w-[86px]">
      <dt className="eyebrow">{label}</dt>
      <dd className="mt-1">
        {tone ? (
          <span
            className={`inline-flex items-center gap-1 text-[12px] leading-5 font-semibold sm:gap-1.5 sm:text-[13px] ${
              tone === "approved" ? "text-success-700" : "text-warning-700"
            }`}
          >
            <span
              aria-hidden="true"
              className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                tone === "approved" ? "bg-success-600" : "bg-warning-500"
              }`}
            />
            {value}
          </span>
        ) : (
          <span className="text-[15px] leading-5 font-semibold text-ink tabular-nums">
            {value}
          </span>
        )}
      </dd>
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
