import { useCallback, useEffect, useState } from "react";
import {
  ArrowRightIcon,
  ChatBubbleLeftRightIcon,
  CheckIcon,
  ChevronRightIcon,
  DocumentTextIcon,
  LockClosedIcon,
  LockOpenIcon,
  SparklesIcon,
} from "@heroicons/react/24/outline";
import Dialog from "../../../util/Dialog";
import Drawer from "../../../util/Drawer";
import Loader from "../../../util/Loader";
import { ScenarioGroup } from "../Plan/TestScenarios";
import {
  requirements as requirementList,
  testCasesScreen,
  testScenarios,
  userTesting,
} from "../../../data/mockData";
import {
  DRAFT_STEPS,
  casesFor,
  lockTestCases,
  testCasesProgress,
} from "./testCasesProgress";

const ICON = { strokeWidth: 1.75 };
const TICK = 620;

const { caseTypes } = testCasesScreen;
const TONES = Object.fromEntries(caseTypes.map((type) => [type.id, type.tone]));

const forRequirement = (code) =>
  testScenarios.scenarios.filter((scenario) => scenario.req === code);

const totalScenarios = testScenarios.scenarios.length;
const totalCases = totalScenarios * caseTypes.length;

const approvedWhen = (at) =>
  at
    ? `${new Date(at).toLocaleString("en-IN", {
        day: "numeric",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        timeZone: "Asia/Kolkata",
      })} IST`
    : "";

/** AIAE drafts the cases the first time the screen opens. */
function useCasesDraft(systemId) {
  const state = testCasesProgress.use(systemId);
  const running = !state.drafted;

  useEffect(() => {
    if (!running) return undefined;

    const timer = setInterval(() => {
      let done = false;

      testCasesProgress.write(systemId, (current) => {
        const draftStep = Math.min(current.draftStep + 1, DRAFT_STEPS);

        done = draftStep >= DRAFT_STEPS;
        return done
          ? { ...current, draftStep, drafted: true }
          : { ...current, draftStep };
      });

      if (done) clearInterval(timer);
    }, TICK);

    return () => clearInterval(timer);
  }, [running, systemId]);

  const stop = useCallback(
    () =>
      testCasesProgress.write(systemId, (current) => ({
        ...current,
        draftStep: DRAFT_STEPS,
        drafted: true,
      })),
    [systemId],
  );

  return { running, step: state.draftStep, stop, state };
}

function DraftingCases({ step, onStop }) {
  return (
    <div className="mx-auto max-w-[720px] px-4 py-6">
      <Loader
        title="Drafting the POC Test Specification"
        subtitle={`The test design agent works from the approved requirements — ${requirementList.length} requirements · ${totalScenarios} scenarios · ${totalCases} cases in total. QA reviews the expected results next.`}
        lines={testCasesScreen.draftSteps}
        current={step}
        onStop={onStop}
        agent={{
          title: testCasesScreen.agent.title,
          icon: SparklesIcon,
          desc: testCasesScreen.agent.desc,
        }}
      />
    </div>
  );
}

function UatSheet({ onClose }) {
  const { uat, drafts } = testCasesScreen;
  const [tab, setTab] = useState(drafts[0].id);
  const draft = drafts.find((item) => item.id === tab);

  /* SIT and QA sheets are the locked cases of their types; UAT keeps the
     business acceptance rows. None of them has been run. */
  const rows =
    tab === "uat"
      ? userTesting.scenarios.map((row) => ({
          id: row.id,
          req: row.req,
          title: row.title,
          expected: row.expected,
          who: uat.roleLabels[row.role] ?? "UAT tester",
        }))
      : testScenarios.scenarios.flatMap((scenario) =>
          casesFor(scenario)
            .filter((testCase) => draft.types.includes(testCase.type))
            .map((testCase) => ({
              id: testCase.id,
              req: scenario.req,
              title: `${scenario.title} · ${testCase.title}`,
              expected: testCase.expected,
              who: `MetLife ${draft.label} tester`,
            })),
        );

  return (
    <Drawer
      title={uat.title}
      description={uat.chip}
      width={760}
      onClose={onClose}
      footer={
        <button type="button" onClick={onClose} className="btn btn--primary">
          Close
        </button>
      }
    >
      <div className="banner" data-tone="warning">
        <p className="text-[13px] leading-5 text-ink-2">{uat.banner}</p>
      </div>

      <div role="tablist" aria-label="Draft sheets" className="mt-4 inline-flex gap-1 rounded-ctl border border-line p-1">
        {drafts.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={tab === item.id}
            onClick={() => setTab(item.id)}
            className={`rounded-sm px-3 py-1.5 text-[12px] font-medium ${tab === item.id ? "bg-blue-50 text-blue-800" : "text-ink-3 hover:text-ink"}`}
          >
            {item.label}
          </button>
        ))}
      </div>
      <p className="mt-2 text-[12px] leading-5 text-ink-3">
        {draft.blurb} <span className="tag">Draft — not executed</span>
      </p>

      <div className="mt-3 overflow-x-auto rounded-ctl border border-line">
        <table className="w-full min-w-[640px] border-collapse text-left">
          <thead className="bg-n-25 text-[11px] text-ink-3">
            <tr>
              {["Case", "Requirement", "What is checked", "Expected result", "Tester", "Result"].map(
                (heading) => (
                  <th key={heading} className="px-3 py-3 font-medium">
                    {heading}
                  </th>
                ),
              )}
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {rows.map((row) => (
              <tr key={row.id} className="align-top">
                <td className="px-3 py-3 font-mono text-[11px] text-ink-2">{row.id}</td>
                <td className="px-3 py-3">
                  <span className="rounded-xs border border-line bg-n-50 px-1.5 py-0.5 font-mono text-[10px] text-ink-2">
                    {row.req}
                  </span>
                </td>
                <td className="px-3 py-3 text-[12px] leading-5 text-ink">{row.title}</td>
                <td className="px-3 py-3 text-[12px] leading-5 text-ink-2">{row.expected}</td>
                <td className="px-3 py-3 text-[12px] leading-5 text-ink-2">{row.who}</td>
                <td className="px-3 py-3">
                  <span className="tag">Not executed</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Drawer>
  );
}

/**
 * The cases AIAE drafted for every requirement, which the QA Lead approves and
 * locks. Lives in Data now, after the requirement baseline is approved.
 */
export default function TestCases({
  system,
  requirements,
  onApprove,
  onRequestChanges,
  onContinue,
}) {
  const { running, step, stop, state } = useCasesDraft(system.id);
  const [openReq, setOpenReq] = useState(null);
  const [uatOpen, setUatOpen] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);

  if (running) return <DraftingCases step={step} onStop={stop} />;

  const { lock, gate, uat, approver } = testCasesScreen;
  const locked = state.locked;
  const requirementsApproved = Boolean(requirements?.approved);

  const open = requirementList.find((requirement) => requirement.id === openReq);
  const openScenarios = open ? forRequirement(open.code) : [];

  const subtitle = locked
    ? testCasesScreen.subtitle.locked
    : requirementsApproved
      ? testCasesScreen.subtitle.ready
      : testCasesScreen.subtitle.waiting;

  const readiness = [
    { label: "Requirements approved", ok: requirementsApproved },
    {
      label: `Cases drafted for every requirement (${requirementList.length} of ${requirementList.length})`,
      ok: true,
    },
    { label: `All ${caseTypes.length} required case types exist for every scenario`, ok: true },
    { label: "Consent, permission, failure and recovery are explicit", ok: true },
  ];
  const met = readiness.filter((item) => item.ok).length;

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <h2 className="flex flex-wrap items-center gap-2 text-[22px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              {testCasesScreen.title}
              <span className="tag" data-tone={locked ? "success" : "ai"}>
                {locked ? "Locked" : "AI Draft"}
              </span>
            </h2>
            <p className="mt-1.5 max-w-[560px] text-[13px] leading-5 text-ink-2">{subtitle}</p>
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2">
            {[
              { label: "Requirements", value: requirementList.length },
              { label: "Scenarios", value: totalScenarios },
              { label: "Cases", value: totalCases },
            ].map((stat) => (
              <div
                key={stat.label}
                className="min-w-0 rounded-ctl border border-line bg-n-25 px-2 py-2 text-center sm:min-w-[86px] sm:px-3"
              >
                <dt className="eyebrow max-sm:tracking-[0.02em]">{stat.label}</dt>
                <dd className="mt-1 text-[15px] leading-5 font-semibold text-ink tabular-nums">
                  {stat.value}
                </dd>
              </div>
            ))}
          </dl>
        </header>

        <div className="flex flex-col gap-4 px-5 py-5 sm:px-6">
          <div
            className="banner"
            data-tone={locked ? "success" : "ai"}
            data-locked={locked}
          >
            <div className="flex items-start gap-2">
              {locked ? (
                <LockClosedIcon className="mt-0.5 h-4 w-4 shrink-0 text-success-700" aria-hidden="true" {...ICON} />
              ) : (
                <LockOpenIcon className="mt-0.5 h-4 w-4 shrink-0 text-ai-600" aria-hidden="true" {...ICON} />
              )}
              <div className="min-w-0">
                <p className="text-[13px] leading-5 font-semibold text-ink">
                  {locked ? lock.lockedTitle : lock.openTitle}
                </p>
                <p className="mt-0.5 text-[12px] leading-5 text-ink-2">
                  {locked
                    ? `${lock.lockedBody} Approved by ${approver.name} · ${approver.role} · Version ${testCasesScreen.version} · ${approvedWhen(state.lockedAt)}.`
                    : lock.openBody}
                </p>
              </div>
            </div>
          </div>

          <ul
            aria-label="Case coverage"
            className="m-0 grid list-none grid-cols-2 gap-2 p-0 sm:grid-cols-4 xl:grid-cols-7"
          >
            {caseTypes.map((type) => (
              <li
                key={type.id}
                className="rounded-ctl border border-line bg-n-25 px-3 py-2.5"
              >
                <strong className="block text-[17px] leading-6 font-semibold text-ink tabular-nums">
                  {totalScenarios}
                </strong>
                <span className="tag mt-1" data-tone={type.tone}>
                  {type.label}
                </span>
              </li>
            ))}
          </ul>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-y border-line px-5 py-3 sm:px-6">
          <h3 className="text-[14px] leading-5 font-semibold text-ink">Cases by requirement</h3>
          <p className="text-[13px] leading-5 text-ink-3">
            Open a requirement to read its scenarios and cases.
          </p>
        </div>

        <ul className="m-0 grid list-none gap-3 px-5 py-5 sm:px-6 lg:grid-cols-2">
          {requirementList.map((requirement) => {
            const scenarios = forRequirement(requirement.code);

            return (
              <li key={requirement.id} className="flex">
                <button
                  type="button"
                  onClick={() => setOpenReq(requirement.id)}
                  className="card card--flush flex min-w-0 flex-1 cursor-pointer flex-col gap-2 px-4 py-4 text-left transition-colors duration-150 hover:accent-hairline"
                >
                  <span className="flex items-center justify-between gap-3">
                    <span className="rounded-xs border border-line bg-n-50 px-1.5 py-0.5 font-mono text-[10px] leading-4 text-ink-2">
                      {requirement.code}
                    </span>
                    <ChevronRightIcon className="h-4 w-4 shrink-0 text-ink-3" aria-hidden="true" {...ICON} />
                  </span>

                  <strong className="text-[15px] leading-5 font-semibold text-ink">
                    {requirement.title}
                  </strong>

                  <span className="flex flex-wrap items-center gap-2 text-[13px] leading-5 text-ink-2">
                    {scenarios.length} scenarios · {scenarios.length * caseTypes.length} cases
                    {locked && (
                      <span className="tag" data-tone="success">
                        <LockClosedIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
                        Locked
                      </span>
                    )}
                  </span>

                  <span className="flex flex-wrap gap-1 pt-1">
                    {caseTypes.map((type) => (
                      <span key={type.id} className="tag" data-tone={type.tone}>
                        {type.label}
                      </span>
                    ))}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>

        <section className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-5 py-4 sm:px-6">
          <div className="min-w-0 flex-[1_1_20rem]">
            <h3 className="flex flex-wrap items-center gap-2 text-[14px] leading-5 font-semibold text-ink">
              {uat.title}
              {locked && (
                <span className="tag" data-tone="warning">
                  {uat.chip}
                </span>
              )}
            </h3>
            <p className="mt-1 max-w-[640px] text-[12px] leading-5 text-ink-3">
              {locked ? uat.lockedBody : uat.pendingBody}
            </p>
          </div>

          {locked && (
            <button type="button" className="btn btn--secondary btn--sm" onClick={() => setUatOpen(true)}>
              <DocumentTextIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
              View draft sheet
            </button>
          )}
        </section>

        {locked ? (
          <section className="border-t border-line bg-success-50 px-5 py-4 sm:px-8">
            <div className="flex flex-wrap items-center gap-3">
              <CheckIcon className="h-5 w-5 shrink-0 text-success-600" aria-hidden="true" {...ICON} />
              <div className="min-w-0 flex-[1_1_14rem]">
                <p className="text-[14px] leading-6 font-semibold text-ink">
                  Approved by {approver.name} · Version {testCasesScreen.version}
                </p>
                <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
                  These cases and their expected results are locked. Synthetic data is next.
                </p>
              </div>
              <button type="button" onClick={onContinue} className="btn btn--primary btn--sm shrink-0">
                Continue to synthetic data
                <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              </button>
            </div>
          </section>
        ) : (
          <section className="flex flex-col gap-3 border-t border-line bg-n-25 px-5 py-4 sm:px-8 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex min-w-0 items-start gap-3">
              <span
                aria-hidden="true"
                className={`mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-full text-[12px] leading-none font-semibold tabular-nums ${
                  met === readiness.length ? "bg-success-200 text-success-700" : "bg-n-100 text-ink-2"
                }`}
              >
                {met}/{readiness.length}
              </span>
              <div className="min-w-0">
                <p className="text-[14px] leading-6 font-semibold text-ink">
                  {requirementsApproved ? gate.summary.ready : gate.summary.needsRequirements}
                </p>
                <p className="mt-0.5 text-[13px] leading-5 text-ink-3">
                  {requirementsApproved
                    ? `You're approving as ${approver.role} · ${approver.name}`
                    : gate.lockedReason}
                </p>
              </div>
            </div>

            <div className="flex shrink-0 flex-col gap-2 sm:flex-row">
              <button type="button" onClick={onRequestChanges} className="btn btn--secondary">
                <ChatBubbleLeftRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                Request changes
              </button>
              <button
                type="button"
                className="btn btn--approve"
                disabled={!requirementsApproved}
                title={requirementsApproved ? undefined : gate.lockedReason}
                onClick={() => setConfirmOpen(true)}
              >
                <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                {gate.action}
              </button>
            </div>
          </section>
        )}
      </article>

      {open && (
        <Drawer
          title={`${open.code} · ${open.title}`}
          description={`${openScenarios.length} test scenarios. Each scenario has ${caseTypes
            .map((type) => type.label)
            .join(", ")} cases.${locked ? " Expected results are locked." : ""}`}
          width={680}
          onClose={() => setOpenReq(null)}
          footer={
            <button type="button" onClick={() => setOpenReq(null)} className="btn btn--primary">
              Close
            </button>
          }
        >
          <div className="flex flex-col gap-3">
            {openScenarios.map((scenario, index) => (
              <ScenarioGroup
                key={scenario.id}
                scenario={scenario}
                open={index === 0}
                cases={casesFor(scenario)}
                tones={TONES}
              />
            ))}
          </div>
        </Drawer>
      )}

      {uatOpen && <UatSheet onClose={() => setUatOpen(false)} />}

      {confirmOpen && (
        <Dialog
          title={gate.confirmTitle}
          description={`Approving locks ${totalCases} cases and their expected results. A coding agent cannot change them to pass.`}
          onClose={() => setConfirmOpen(false)}
          footer={
            <>
              <button type="button" onClick={() => setConfirmOpen(false)} className="btn btn--ghost">
                Cancel
              </button>
              <button
                type="button"
                className="btn btn--primary"
                onClick={() => {
                  setConfirmOpen(false);
                  lockTestCases(system.id);
                  onApprove?.();
                }}
              >
                <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                Approve and lock
              </button>
            </>
          }
        >
          <ul className="m-0 flex list-none flex-col gap-2 p-0">
            {gate.startsNext.map((line) => (
              <li key={line} className="flex items-start gap-2 text-[13px] leading-5 text-ink-2">
                <CheckIcon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-success-600" aria-hidden="true" {...ICON} />
                <span>{line}</span>
              </li>
            ))}
          </ul>
        </Dialog>
      )}
    </div>
  );
}
