/* eslint-disable react-refresh/only-export-components --
The evidence job is one screen: the store the report lifecycle reads lives
here beside the view that writes it. */
import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { useDevMode } from "../../../hooks/useDevMode";
import {
  ArrowRightIcon,
  CheckCircleIcon,
  CheckIcon,
  ChevronDownIcon,
  ChevronRightIcon,
  DocumentArrowDownIcon,
  ExclamationTriangleIcon,
  InformationCircleIcon,
  LinkIcon,
  ShieldCheckIcon,
} from "@heroicons/react/24/outline";
import Loader from "../../../util/Loader";
import { CandidateCard } from "../CandidateCard";
import { createSessionStore } from "../../../util/sessionStore";
import {
  candidate,
  requirements,
  testScenarios,
  testingRun,
  CASES_PER_SCENARIO,
} from "../../../data/mockData";
import {
  EvidenceDrawer,
  StatusChip,
  failingScenarioId,
  issueFixed,
  testingProgress,
} from "./Testing";
import { finalTestingProgress } from "./FinalSystemTesting";
import { finalCheckTotals } from "./testFixtures";

const ICON = { strokeWidth: 1.75 };
const TOTAL_SCENARIOS = testScenarios.scenarios.length;
const TOTAL_CASES = TOTAL_SCENARIOS * CASES_PER_SCENARIO;
const totalReqs = () => requirements.length;

/** What the evidence job does, in order, before the report appears. */
const EVIDENCE_STEPS = [
  {
    id: "collect",
    label: `Collecting ${TOTAL_SCENARIOS} scenario results and ${TOTAL_CASES} test cases from Run 1`,
  },
  {
    id: "coverage",
    label: "Writing requirement coverage and recorded development evidence",
  },
  {
    id: "record",
    label: "Recording the evidence report for the exact candidate",
  },
];
const EVIDENCE_TICK = 950;

export const evidenceProgress = createSessionStore(() => ({
  creating: false,
  step: 0,
  createdAt: null,
  announced: false,
}));

const fmtDateTime = (ms) =>
  new Date(ms).toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });

const readinessChecks = [
  { label: "All scenarios passed or accepted" },
  { label: "No unresolved failed scenarios" },
  { label: "Final system testing recorded" },
  { label: "Evidence report created" },
];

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

export default function EvidenceReport({ system, onEvidenceRecorded }) {
  const location = useLocation();
  const navigate = useNavigate();
  const { on: devMode } = useDevMode();
  const run = testingProgress.use(system.id);
  const final = finalTestingProgress.use(system.id);
  const ev = evidenceProgress.use(system.id);
  const [evidenceScenario, setEvidenceScenario] = useState(null);
  const [copied, setCopied] = useState(false);
  const [activeSection, setActiveSection] = useState("summary");
  const [expandedRequirement, setExpandedRequirement] = useState(null);

  const resolved = run.issue?.status === "resolved";
  const accepted = run.issue?.status === "accepted";
  const decisionMade = issueFixed(run);
  const ready = run.done && decisionMade;

  /* The report is written once the run and its decision are complete. In dev
     mode the report is created on arrival, the same way Requirements prepares
     its view rather than sending you to another screen first. */
  useEffect(() => {
    if (ev.createdAt || ev.creating) return;
    if (location.state?.startEvidence === true || devMode) {
      evidenceProgress.write(system.id, (current) => ({
        ...current,
        creating: true,
        step: 0,
      }));
    }
  }, [location.state, devMode, ev.createdAt, ev.creating, system.id]);

  useEffect(() => {
    if (!ev.creating) return undefined;
    const timer = setInterval(() => {
      let finished = false;
      evidenceProgress.write(system.id, (current) => {
        const next = Math.min(current.step + 1, EVIDENCE_STEPS.length);
        finished = next >= EVIDENCE_STEPS.length;
        return {
          ...current,
          step: next,
          creating: !finished,
          createdAt: finished
            ? current.createdAt ?? Date.now()
            : current.createdAt,
        };
      });
      if (finished) clearInterval(timer);
    }, EVIDENCE_TICK);
    return () => clearInterval(timer);
  }, [ev.creating, system.id]);

  const startCreating = () =>
    evidenceProgress.write(system.id, (current) => ({
      ...current,
      creating: true,
      step: 0,
    }));

  /* Stage 11 has no approval gate: recording the report completes Test. The
     callback only announces that record once, even after in-app revisits. */
  useEffect(() => {
    if (!ev.createdAt || ev.announced) return;
    evidenceProgress.write(system.id, (current) => ({
      ...current,
      announced: true,
    }));
    onEvidenceRecorded?.();
  }, [ev.createdAt, ev.announced, system.id, onEvidenceRecorded]);

  const finalTotals = finalCheckTotals(final.done);
  const reportUrl =
    typeof window === "undefined"
      ? `/systems/${system.id}/test/evidence`
      : `${window.location.origin}/systems/${system.id}/test/evidence?candidate=${encodeURIComponent(candidate.version)}`;

  /* One scenario still carries its failure into the report until it is
     resolved; an accepted issue keeps the failure and shows the reason. */
  const sc04Status = resolved ? "passed" : accepted ? "accepted" : "failed";
  const scenarioStatus = (scenario) =>
    scenario.id === failingScenarioId && run.done ? sc04Status : "passed";
  const scenarioPassed = (scenario) => scenarioStatus(scenario) === "passed";

  const passedScenarios = ready
    ? testScenarios.scenarios.filter(scenarioPassed).length
    : 0;
  const passedCases = ready
    ? passedScenarios * CASES_PER_SCENARIO + (sc04Status === "accepted" ? CASES_PER_SCENARIO - 1 : 0)
    : 0;

  const reqRows = requirements.map((requirement) => {
    const scenarios = testScenarios.scenarios.filter(
      (scenario) => scenario.req === requirement.code,
    );
    return {
      code: requirement.code,
      title: requirement.title,
      scenarios,
      allPassed: scenarios.every(scenarioPassed),
    };
  });

  const coveredReqs = ready ? reqRows.filter((row) => row.allPassed).length : 0;
  const resultsAvailable = Boolean(ready);
  const reportReadyForHandover = Boolean(ready && final.done && ev.createdAt);
  const sections = [
    { id: "summary", label: "Validation summary" },
    { id: "final", label: "Final system testing" },
    { id: "coverage", label: "Requirement coverage" },
    { id: "evidence", label: "Scenario evidence" },
    { id: "handover", label: "Limitations" },
  ];

  const readiness = readinessChecks.map((check) => {
    if (check.label === "All scenarios passed or accepted") return { ...check, ok: ready };
    if (check.label === "No unresolved failed scenarios") return { ...check, ok: decisionMade };
    if (check.label === "Final system testing recorded") return { ...check, ok: final.done };
    if (check.label === "Evidence report created") return { ...check, ok: Boolean(ev.createdAt) };
    return { ...check, ok: false };
  });
  const passedChecks = readiness.filter((r) => r.ok).length;

  const downloadSummary = () => {
    const lines = [
      `Evidence report · Version 1`,
      `${system.name}`,
      `${testingRun.versionLabel} · created ${ev.createdAt ? fmtDateTime(ev.createdAt) : "—"}`,
      `Scenarios passed: ${resultsAvailable ? `${passedScenarios}/${TOTAL_SCENARIOS}` : "not available"}`,
      `Plan test cases: ${resultsAvailable ? `${passedCases}/${TOTAL_CASES}` : "not available"}`,
      `Requirements covered: ${resultsAvailable ? `${coveredReqs}/${totalReqs()}` : "not available"}`,
      `Leads tested: ${testingRun.leads} ${testingRun.datasetLabel}`,
      run.issue
        ? `Issue: ${testingRun.issue.id} · ${testingRun.issue.title} · ${
            resolved
              ? "resolved and re-tested"
              : accepted
                ? `accepted — ${run.issue.acceptReason ?? ""}`
                : "open"
          }`
        : `Issue: none`,
      `Environment: ${testingRun.environment.map((row) => `${row.label} ${row.value}`).join(" · ")}`,
      `Final system testing: ${finalTotals.passed}/${finalTotals.total} AIAE checks passed · ${finalTotals.metlifeOpen} MetLife-owned check groups not run`,
      `Approved controls: ${testingRun.safety.join(" · ")}`,
      ``,
      `Recorded: ${ev.createdAt ? fmtDateTime(ev.createdAt) : "—"} · AIAE development validation; no separate approval gate after G9 Build Review`,
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `evidence-report-${system.id}-v1.txt`;
    link.click();
    URL.revokeObjectURL(url);
  };

  const copyHandoverLink = async () => {
    try {
      await navigator.clipboard.writeText(reportUrl);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  /* Nothing to report until the run and its decision exist. In dev mode the
     report is shown anyway, so the screen can be built behind its gate. */
  if (!run.done && !devMode) {
    return (
      <div className="mx-auto flex max-w-[720px] flex-col gap-4">
        <article className="card px-5 py-6 sm:px-6">
          <span className="tag" data-tone="info">
            <InformationCircleIcon
              className="h-3 w-3"
              aria-hidden="true"
              {...ICON}
            />
            Evidence report
          </span>
          <h1 className="mt-3 mb-0 text-[18px] leading-7 font-semibold text-ink">
            The test run has not finished
          </h1>
          <p className="mt-1 mb-4 text-[13px] leading-5 text-ink-2">
            The evidence report for {testingRun.versionLabel} is created after
            the run finishes and every failed scenario has your decision.
          </p>
          <button
            type="button"
            onClick={() =>
              navigate(`/systems/${system.id}/test/running`, {
                state: { startTesting: true },
              })
            }
            className="btn btn--primary"
          >
            Go to testing
            <ArrowRightIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
          </button>
        </article>
      </div>
    );
  }

  if (!decisionMade && !devMode) {
    return (
      <div className="mx-auto flex max-w-[720px] flex-col gap-4">
        <div className="banner flex flex-wrap items-center gap-3" data-tone="warning">
          <ExclamationTriangleIcon
            className="h-5 w-5 shrink-0 text-warning-700"
            aria-hidden="true"
            {...ICON}
          />
          <div className="min-w-0 flex-[1_1_16rem]">
            <p className="text-[14px] leading-6 font-semibold text-ink">
              1 scenario needs your decision
            </p>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
              {testingRun.issue.id} · {testingRun.issue.title}. Resolve or
              accept it on the testing screen before the evidence report is
              created.
            </p>
          </div>
          <button
            type="button"
            onClick={() => navigate(`/systems/${system.id}/test/running`)}
            className="btn btn--secondary shrink-0"
          >
            Review failed scenario
            <ChevronRightIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
          </button>
        </div>
      </div>
    );
  }

  /* The report is the last view, so it only opens after final validation. */
  if (!final.done && !devMode) {
    return (
      <div className="mx-auto flex max-w-[720px] flex-col gap-4">
        <article className="card px-5 py-6 sm:px-6">
          <span className="tag" data-tone="info">
            <InformationCircleIcon
              className="h-3 w-3"
              aria-hidden="true"
              {...ICON}
            />
            Evidence report
          </span>
          <h1 className="mt-3 mb-0 text-[18px] leading-7 font-semibold text-ink">
            Finish final system testing first
          </h1>
          <p className="mt-1 mb-4 text-[13px] leading-5 text-ink-2">
            The report collects task results and final validation together, so
            it is created after the whole-system checks are recorded.
          </p>
          <button
            type="button"
            onClick={() => navigate(`/systems/${system.id}/test/final`)}
            className="btn btn--primary"
          >
            Go to final system testing
            <ArrowRightIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
          </button>
        </article>
      </div>
    );
  }

  if (ev.creating) {
    return (
      <div className="mx-auto flex max-w-[720px] flex-col gap-4">
        <Loader
          title="Writing the evidence report…"
          subtitle={`${testingRun.versionLabel} · ${TOTAL_SCENARIOS} scenarios · ${TOTAL_CASES} test cases`}
          agent={{
            title: "Testing agent",
            icon: ShieldCheckIcon,
            desc: "Collating development results, coverage and limitations into one read-only record.",
          }}
          lines={EVIDENCE_STEPS}
          current={ev.step}
        />
      </div>
    );
  }

  if (!ev.createdAt) {
    return (
      <div className="mx-auto flex max-w-[720px] flex-col gap-4">
        <article className="card px-5 py-6 sm:px-6">
          <span className="tag" data-tone="success">
            <CheckIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
            Ready
          </span>
          <h1 className="mt-3 mb-0 text-[18px] leading-7 font-semibold text-ink">
            Create the evidence report
          </h1>
          <p className="mt-1 mb-4 text-[13px] leading-5 text-ink-2">
            All {TOTAL_SCENARIOS} scenarios and {TOTAL_CASES} test cases are
            decided. The report collects the results, coverage, issue history
            and known limitations into one read-only record.
          </p>
          <button
            type="button"
            onClick={startCreating}
            className="btn btn--primary"
          >
            <DocumentArrowDownIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            Create evidence report
          </button>
        </article>
      </div>
    );
  }

  /* The report is read-only. Its sections are navigated like Context Package. */
  return (
    <div className="mx-auto flex w-full max-w-[1500px] min-w-0 flex-col gap-4 pb-6">
      <article className="card min-w-0 overflow-hidden px-0 py-0">
        <header className="border-b border-line px-4 py-5 sm:px-6 lg:px-7">
          <div className="flex flex-col justify-between gap-5 lg:flex-row lg:items-start">
            <div className="min-w-0">
              <p className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.06em] text-ai-700">
                <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-ai-500" />
                AIAE Test · Evidence report
              </p>
              <h1 className="mt-2 break-words text-[22px] font-semibold leading-8 tracking-[-0.02em] text-ink sm:text-[26px]">{system.name}</h1>
              <p className="mt-1 text-[13px] leading-5 text-ink-2">
                {testingRun.versionLabel} · Recorded {fmtDateTime(ev.createdAt)} · {testingRun.leads} synthetic leads
              </p>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <span className="tag" data-tone={reportReadyForHandover ? "success" : "warning"}>
                  {reportReadyForHandover ? "Recorded · ready for handover" : "Recorded · validation incomplete"}
                </span>
                <span className="text-[12px] leading-5 text-ink-3">Development validation only · Not SIT, QA or UAT</span>
              </div>
            </div>
            <div className="flex min-w-0 flex-col gap-2 lg:items-end">
              <dl className="grid w-full grid-cols-3 gap-2 sm:w-auto">
                <Stat label="Scenarios" value={resultsAvailable ? `${passedScenarios}/${TOTAL_SCENARIOS}` : "—"} />
                <Stat label="Test cases" value={resultsAvailable ? `${passedCases}/${TOTAL_CASES}` : "—"} />
                <Stat label="Requirements" value={resultsAvailable ? `${coveredReqs}/${totalReqs()}` : "—"} />
              </dl>
              <button type="button" onClick={downloadSummary} className="btn btn--secondary btn--sm w-full justify-center sm:w-auto">
                <DocumentArrowDownIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                Download summary
              </button>
            </div>
          </div>
        </header>

        <div className="grid min-w-0 grid-cols-1 lg:grid-cols-[250px_minmax(0,1fr)] xl:grid-cols-[265px_minmax(0,1fr)]">
          <aside className="min-w-0 border-b border-line bg-surface lg:border-b-0 lg:border-r">
            <nav aria-label="Evidence report contents" className="min-w-0 px-4 py-4 sm:px-6 lg:sticky lg:top-24 lg:px-5 lg:py-5">
              <p className="eyebrow mb-3">Contents</p>
              <ol className="-mx-1 flex min-w-0 list-none gap-1.5 overflow-x-auto px-1 pb-2 lg:mx-0 lg:grid lg:grid-cols-1 lg:gap-0.5 lg:overflow-visible lg:px-0 lg:pb-0">
                {sections.map((section, index) => {
                  const selected = activeSection === section.id;
                  return (
                    <li key={section.id} className="shrink-0 lg:min-w-0">
                      <button type="button" onClick={() => setActiveSection(section.id)} aria-current={selected ? "step" : undefined}
                        className={`flex min-h-10 w-full items-center gap-2.5 rounded-ctl px-2 py-2 text-left text-[13px] leading-5 transition-colors ${selected ? "bg-blue-25 font-semibold text-blue-800" : "text-ink-2 hover:bg-n-100 hover:text-ink"}`}>
                        <span className={`grid h-6 w-6 shrink-0 place-items-center rounded-xs text-[12px] font-semibold tabular-nums ${selected ? "bg-primary text-on-solid" : "bg-n-100 text-ink-2"}`}>
                          {index + 1}
                        </span>
                        <span className="min-w-0 flex-1 whitespace-nowrap lg:whitespace-normal">{section.label}</span>
                      </button>
                    </li>
                  );
                })}
              </ol>
            </nav>
          </aside>

          <div className="min-w-0 px-4 py-5 sm:px-6 lg:px-7" role="region" aria-label={sections.find((item) => item.id === activeSection)?.label}>
            {activeSection === "summary" && (
              <section className="flex min-w-0 flex-col gap-5">
                <div>
                  <p className="eyebrow">01 · Validation summary</p>
                  <h2 className="mt-1 text-[18px] font-semibold leading-7 text-ink">Development validation outcome</h2>
                  <p className="mt-1 text-[13px] leading-6 text-ink-2">This report records the evidence for the exact tested candidate. It does not certify formal SIT, QA or UAT.</p>
                </div>
                <div className="rounded-card border border-line px-4 py-4">
                  <div className="flex items-start gap-3">
                    {resultsAvailable ? <CheckCircleIcon className="mt-0.5 h-5 w-5 shrink-0 text-success-700" {...ICON} /> : <InformationCircleIcon className="mt-0.5 h-5 w-5 shrink-0 text-warning-700" {...ICON} />}
                    <div className="min-w-0">
                      <h3 className="text-[14px] font-semibold text-ink">{resultsAvailable ? `${passedScenarios} of ${TOTAL_SCENARIOS} scenarios passed` : "Run results are not available"}</h3>
                      <p className="mt-1 text-[13px] leading-5 text-ink-2">
                        {resultsAvailable ? `${passedCases} of ${TOTAL_CASES} test cases passed. ${coveredReqs} of ${totalReqs()} requirements have all scenarios passed.` : "The evidence record is visible, but the underlying development test run has not been completed or its decision is pending. Results cannot be confirmed."}
                      </p>
                    </div>
                  </div>
                </div>
                {run.issue && (resolved || accepted) && (
                  <div className="rounded-ctl border border-line bg-n-25 px-4 py-3">
                    <h3 className="text-[13px] font-semibold text-ink">{testingRun.issue.id} · {resolved ? "Resolved and re-tested" : "Accepted without a fix"}</h3>
                    <p className="mt-1 text-[13px] leading-5 text-ink-2">{resolved ? "The failed case passed after the approved fix and re-test." : run.issue.acceptReason || "The acceptance reason is recorded with the report."}</p>
                  </div>
                )}
                <div className="border-t border-line pt-4">
                  <h3 className="text-[14px] font-semibold text-ink">Tested candidate</h3>
                  <p className="mt-1 text-[12px] leading-5 text-ink-3">{testingRun.versionLabel} · {fmtDateTime(ev.createdAt)} · {testingRun.leads} synthetic leads</p>
                  <div className="mt-3"><CandidateCard note="Every result in this report is associated with this candidate and commit." /></div>
                </div>
                <div className="rounded-ctl border border-line bg-n-25 px-4 py-3">
                  <p className="text-[13px] font-semibold text-ink">Evidence record · no additional approval gate</p>
                  <p className="mt-1 text-[12px] leading-5 text-ink-2">{passedChecks} of {readiness.length} evidence readiness checks met. G9 approval is handled at Build Review; this page only records the results and limitations.</p>
                </div>
              </section>
            )}

            {activeSection === "final" && (
              <section className="flex flex-col gap-4">
                <div>
                  <p className="eyebrow">02 · Final system testing</p>
                  <h2 className="mt-1 text-[18px] font-semibold text-ink">Recorded checks by owner</h2>
                  <p className="mt-1 text-[13px] leading-5 text-ink-2">AIAE development checks are distinct from MetLife-owned SIT, QA and UAT responsibilities.</p>
                </div>
                <div className="grid gap-2 sm:grid-cols-2">
                  <div className="rounded-ctl border border-line bg-n-25 px-4 py-3">
                    <p className="eyebrow">AIAE checks</p>
                    <p className="mt-1 text-[17px] font-semibold text-ink">{final.done ? `${finalTotals.passed}/${finalTotals.total} passed` : "Not run"}</p>
                  </div>
                  <div className="rounded-ctl border border-line bg-n-25 px-4 py-3">
                    <p className="eyebrow">MetLife-owned checks</p>
                    <p className="mt-1 text-[17px] font-semibold text-ink">{finalTotals.metlifeOpen} not run</p>
                  </div>
                </div>
                <ul className="m-0 flex list-none flex-col gap-2 p-0">
                  {finalTotals.rows.map((row) => (
                    <li key={row.id} className="flex flex-wrap items-center justify-between gap-2 rounded-ctl border border-line px-3 py-3">
                      <div className="min-w-0">
                        <p className="text-[13px] font-semibold text-ink">{row.label}</p>
                        <p className="text-[12px] text-ink-3">{row.owner}</p>
                      </div>
                      <span className="tag" data-tone={row.status === "passed" ? "success" : undefined}>
                        {row.status === "passed" ? `${row.passed}/${row.total} passed` : row.status === "not-run" ? "Not run · MetLife SIT/QA" : "Not run"}
                      </span>
                    </li>
                  ))}
                </ul>
              </section>
            )}

            {activeSection === "coverage" && (
              <section className="flex flex-col gap-4">
                <div>
                  <p className="eyebrow">03 · Requirement coverage</p>
                  <h2 className="mt-1 text-[18px] font-semibold text-ink">Coverage against approved requirements</h2>
                  <p className="mt-1 text-[13px] text-ink-2">{totalReqs()} requirements · {TOTAL_SCENARIOS} linked scenarios</p>
                </div>
                <ul className="m-0 flex list-none flex-col divide-y divide-line rounded-ctl border border-line p-0">
                  {reqRows.map((row) => (
                    <li key={row.code} className="flex flex-wrap items-center justify-between gap-2 px-3 py-3">
                      <div className="flex min-w-0 items-center gap-2">
                        <span className="tag shrink-0" data-tone="ai">{row.code}</span>
                        <span className="min-w-0 text-[13px] leading-5 text-ink">{row.title}</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="text-[12px] text-ink-3">{row.scenarios.length} scenarios</span>
                        {resultsAvailable ? (row.allPassed ? <StatusChip status="passed" /> : <span className="tag" data-tone="warning">Accepted risk</span>) : <span className="tag">Not verified</span>}
                      </div>
                    </li>
                  ))}
                </ul>
              </section>
            )}

            {activeSection === "evidence" && (
              <section className="flex flex-col gap-4">
                <div>
                  <p className="eyebrow">04 · Scenario evidence</p>
                  <h2 className="mt-1 text-[18px] font-semibold text-ink">Evidence by requirement</h2>
                  <p className="mt-1 text-[13px] leading-5 text-ink-2">Expand a requirement and select a scenario to inspect its recorded evidence.</p>
                  {!resultsAvailable && <p className="mt-2 text-[12px] text-warning-700">The development test run is not available. Scenario definitions are shown for reference; verification evidence cannot be confirmed.</p>}
                </div>
                <div className="overflow-hidden rounded-card border border-line">
                  {reqRows.map((row) => {
                    const expanded = expandedRequirement === row.code;
                    return (
                      <section key={row.code} className="border-b border-line last:border-b-0">
                        <button type="button" aria-expanded={expanded} onClick={() => setExpandedRequirement(expanded ? null : row.code)}
                          className="flex min-h-12 w-full items-center gap-3 px-3 py-3 text-left transition-colors hover:bg-n-25 sm:px-4">
                          <span className="tag shrink-0" data-tone="ai">{row.code}</span>
                          <span className="min-w-0 flex-1 text-[13px] font-medium leading-5 text-ink">{row.title}</span>
                          <span className="shrink-0 text-[12px] text-ink-3">{row.scenarios.length} scenarios</span>
                          <ChevronDownIcon className={`h-4 w-4 shrink-0 text-ink-3 transition-transform ${expanded ? "rotate-180" : ""}`} {...ICON} />
                        </button>
                        {expanded && (
                          <ul className="m-0 list-none border-t border-line bg-n-25 p-2 sm:p-3">
                            {row.scenarios.map((scenario) => (
                              <li key={scenario.id}>
                                <button type="button" disabled={!resultsAvailable} onClick={() => setEvidenceScenario(scenario)}
                                  className="flex min-h-11 w-full items-center gap-3 rounded-ctl px-2 py-2 text-left hover:bg-surface disabled:cursor-not-allowed disabled:opacity-60">
                                  <code className="shrink-0 font-mono text-[12px] text-blue-700">{scenario.id}</code>
                                  <span className="min-w-0 flex-1 text-[13px] text-ink">{scenario.title}</span>
                                  {resultsAvailable && <span className="tag" data-tone={scenarioPassed(scenario) ? "success" : "warning"}>{scenarioPassed(scenario) ? "Passed" : "Accepted risk"}</span>}
                                  <ChevronRightIcon className="h-4 w-4 shrink-0 text-ink-3" {...ICON} />
                                </button>
                              </li>
                            ))}
                          </ul>
                        )}
                      </section>
                    );
                  })}
                </div>
              </section>
            )}

            {activeSection === "handover" && (
              <section className="flex flex-col gap-5">
                <div>
                  <p className="eyebrow">05 · Limitations</p>
                  <h2 className="mt-1 text-[18px] font-semibold text-ink">Validation boundaries</h2>
                  <p className="mt-1 text-[13px] leading-5 text-ink-2">This report covers development validation on synthetic data, not formal SIT, QA or UAT.</p>
                </div>
                <ol className="m-0 list-none divide-y divide-line rounded-ctl border border-line p-0">
                  {testingRun.limitations.map((item) => (
                    <li key={item.id} className="flex gap-3 px-3 py-3 text-[13px] leading-5">
                      <code className="shrink-0 text-[12px] text-ink-3">{item.id}</code>
                      <span className="text-ink-2">{item.text}</span>
                    </li>
                  ))}
                </ol>

              </section>
            )}

            <div className="mt-7 flex items-center justify-between gap-3 border-t border-line pt-4">
              <span className="text-[12px] text-ink-3">Section {sections.findIndex((item) => item.id === activeSection) + 1} of {sections.length}</span>
              <div className="flex gap-2">
                <button type="button" className="btn btn--secondary btn--sm" disabled={activeSection === sections[0].id} onClick={() => setActiveSection(sections[sections.findIndex((item) => item.id === activeSection) - 1].id)}>Previous</button>
                <button type="button" className="btn btn--secondary btn--sm" disabled={activeSection === sections[sections.length - 1].id} onClick={() => setActiveSection(sections[sections.findIndex((item) => item.id === activeSection) + 1].id)}>Next</button>
              </div>
            </div>
          </div>
        </div>
      </article>

      {/* Handover is a first-class final action, not hidden inside the contents navigation. */}
      <section id="handover-link" aria-labelledby="handover-link-title" className="card scroll-mt-24 min-w-0 overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-3 border-b border-line px-4 py-4 sm:flex-row sm:items-start sm:justify-between sm:px-6">
          <div className="min-w-0">
            <p className="eyebrow">HANDOVER</p>
            <h2 id="handover-link-title" className="mt-1 text-[17px] font-semibold leading-6 text-ink">Hand over to MetLife</h2>
            <p className="mt-1 max-w-[800px] text-[13px] leading-5 text-ink-2">
              Share the read-only evidence report for the exact tested candidate, including the results, limitations and outstanding responsibilities.
            </p>
          </div>
          <span className="tag w-fit shrink-0" data-tone={reportReadyForHandover ? "success" : "warning"}>
            {reportReadyForHandover ? "Ready for handover" : "Validation incomplete"}
          </span>
        </header>
        <div className="px-4 py-4 sm:px-6">
          {reportReadyForHandover ? (
            <div className="flex min-w-0 flex-col gap-2 sm:flex-row sm:items-center">
              <label className="sr-only" htmlFor="handover-report-url">Handover link</label>
              <input
                id="handover-report-url"
                type="text"
                readOnly
                value={reportUrl}
                onFocus={(event) => event.target.select()}
                className="min-w-0 flex-1 rounded-ctl border border-line bg-n-25 px-3 py-2 font-mono text-[12px] leading-5 text-ink-2"
              />
              <button type="button" onClick={copyHandoverLink} className="btn btn--primary btn--sm justify-center">
                <LinkIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                {copied ? "Link copied" : "Copy link"}
              </button>
              <a href={reportUrl} target="_blank" rel="noreferrer" className="btn btn--secondary btn--sm justify-center">
                Open link <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              </a>
            </div>
          ) : (
            <div className="flex items-start gap-2 rounded-ctl border border-line bg-n-25 px-3 py-3">
              <InformationCircleIcon className="mt-0.5 h-4 w-4 shrink-0 text-ink-3" aria-hidden="true" {...ICON} />
              <p className="text-[13px] leading-5 text-ink-2">
                The handover link becomes available once the development-test decision and final system testing are recorded. The current report is not yet ready to share as completed evidence.
              </p>
            </div>
          )}
          <p className="mt-3 text-[11px] leading-5 text-ink-3">
            This prototype link is local; nothing is transmitted. AIAE does not run SIT, QA or UAT, and no additional approval gate follows G9 Build Review.
          </p>
        </div>
      </section>

      {evidenceScenario && resultsAvailable && (
        <EvidenceDrawer scenario={evidenceScenario} failed={evidenceScenario.id === failingScenarioId && !resolved && !accepted} onClose={() => setEvidenceScenario(null)} />
      )}
    </div>
  );
}
