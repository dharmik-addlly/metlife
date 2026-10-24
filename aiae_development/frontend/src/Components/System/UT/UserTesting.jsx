/* eslint-disable react-refresh/only-export-components */
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowTopRightOnSquareIcon,
  CheckIcon,
  ChevronDownIcon,
  ClipboardDocumentIcon,
  ExclamationTriangleIcon,
  InformationCircleIcon,
  MinusCircleIcon,
  RocketLaunchIcon,
  ShieldCheckIcon,
} from "@heroicons/react/24/outline";
import Loader from "../../../util/Loader";
import { createSessionStore } from "../../../util/sessionStore";
import { useDevMode } from "../../../hooks/useDevMode";
import { userTesting } from "../../../data/mockData";
import { evidenceProgress } from "../Test/EvidenceReport";

const ICON = { strokeWidth: 1.75 };

const DEPLOY_TICK = 1100;

export const uatProgress = createSessionStore(() => ({
  deploying: false,
  step: 0,
  deployed: false,
  deployedAt: null,
  expiresAt: null,
  cases: {},
  signedOff: false,
  signedOffAt: null,
}));

export const uatStagePercent = (systemId) => {
  const state = uatProgress.read(systemId);
  if (state.signedOff) return 100;
  if (!state.deployed) return 0;
  const total = userTesting.scenarios.length * CASE_PLAN.length;
  const recorded = Object.keys(state.cases ?? {}).length;
  return Math.round(25 + 50 * (recorded / total));
};

const fmtDateTime = (ms) =>
  new Date(ms).toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });

const fmtDate = (ms) =>
  new Date(ms).toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });

const CASE_PLAN = [
  { key: "positive", label: "Positive", title: "Expected path" },
  { key: "negative", label: "Negative", title: "Invalid input" },
  { key: "boundary", label: "Boundary", title: "At the limit" },
  { key: "edge", label: "Edge", title: "Unusual but valid" },
];

const FILTERS = [
  { id: "todo", label: "To do" },
  { id: "failed", label: "Failed" },
  { id: "passed", label: "Passed" },
  { id: "all", label: "All cases" },
];

const screenLabel = (screenId) => {
  for (const group of userTesting.screenGroups) {
    const screen = group.screens.find((entry) => entry.id === screenId);
    if (screen) return screen.label;
  }
  return screenId;
};

const testerFor = (role) =>
  userTesting.testers.find((tester) => tester.key === role) ??
  userTesting.testers[0];

const casesFor = (scenario) =>
  CASE_PLAN.map((plan, index) => ({
    ...plan,
    id: `${scenario.id}-T${index + 1}`,
    steps:
      index === 0
        ? scenario.steps
        : [
            `Run the ${plan.title.toLowerCase()} case on the ${screenLabel(
              scenario.screen,
            )}`,
            "Compare what happens with the expected behaviour",
            "Record what you saw",
          ],
    expected:
      index === 0
        ? scenario.expected
        : plan.key === "negative"
          ? "The invalid action is blocked safely and the reason is recorded."
          : plan.key === "boundary"
            ? "The limit behaves exactly as agreed: nothing above it is allowed."
            : "The unusual input is handled without an error screen.",
  }));

/** pending · passed · failed · needs-feedback (failed without a comment). */
const caseState = (record) => {
  if (!record) return "pending";
  if (record.outcome !== "failed") return "passed";
  return record.comment?.trim() ? "failed" : "needs-feedback";
};

const seededCases = (deployedAt) => {
  const cases = {};

  userTesting.scenarios.forEach((scenario, index) => {
    const seed = userTesting.seed[scenario.id];
    if (seed === "not-started") return;

    casesFor(scenario).forEach((testCase, caseIndex) => {
      const failed = seed === "failed" && caseIndex === 0;
      cases[testCase.id] = {
        actual: failed
          ? (scenario.failObserved ?? scenario.observed)
          : scenario.observed,
        comment: failed ? (userTesting.feedback[scenario.id] ?? "") : "",
        outcome: failed ? "failed" : "passed",
        completedAt:
          deployedAt -
          (userTesting.scenarios.length - index) * 60000 +
          caseIndex * 900,
      };
    });
  });

  return cases;
};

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

function CaseChip({ state }) {
  if (state === "passed") {
    return (
      <span className="tag shrink-0" data-tone="success">
        <CheckIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
        Passed
      </span>
    );
  }

  if (state === "failed") {
    return (
      <span className="tag shrink-0" data-tone="danger">
        <MinusCircleIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
        Failed
      </span>
    );
  }

  if (state === "needs-feedback") {
    return (
      <span className="tag shrink-0" data-tone="warning">
        <ExclamationTriangleIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
        Needs feedback
      </span>
    );
  }

  return <span className="tag shrink-0">To do</span>;
}

function CaseForm({ testCase, record, onSave }) {
  const [actual, setActual] = useState(record?.actual ?? "");
  const [comment, setComment] = useState(record?.comment ?? "");
  const [outcome, setOutcome] = useState(record?.outcome ?? "");
  const [error, setError] = useState("");

  const save = () => {
    if (!actual.trim()) {
      setError("Enter the actual result.");
      return;
    }
    if (outcome !== "passed" && outcome !== "failed") {
      setError("Select Pass or Fail.");
      return;
    }
    if (outcome === "failed" && !comment.trim()) {
      setError("Add feedback for a failed test case.");
      return;
    }
    setError("");
    onSave({
      actual: actual.trim(),
      comment: comment.trim(),
      outcome,
    });
  };

  const pick = (value) => {
    setOutcome(value);
    setError("");
  };

  return (
    <div className="flex flex-col gap-3 border-t border-line px-5 py-4 sm:px-6">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block">
          <span className="label">Actual result</span>
          <textarea
            className="field"
            rows={3}
            value={actual}
            placeholder="What you saw when you ran the case"
            onChange={(event) => {
              setActual(event.target.value);
              setError("");
            }}
          />
        </label>
        <label className="block">
          <span className="label">
            Comment or feedback (required for a failed case)
          </span>
          <textarea
            className="field"
            rows={3}
            value={comment}
            placeholder="Why it failed, or anything the team should know"
            onChange={(event) => {
              setComment(event.target.value);
              setError("");
            }}
          />
        </label>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div
          className="flex items-center gap-4"
          role="radiogroup"
          aria-label={`Result for ${testCase.id}`}
        >
          <label className="flex cursor-pointer items-center gap-2 text-[13px] leading-5 text-ink-2">
            <input
              type="radio"
              name={`result-${testCase.id}`}
              value="passed"
              checked={outcome === "passed"}
              onChange={() => pick("passed")}
              className="check"
            />
            Pass
          </label>
          <label className="flex cursor-pointer items-center gap-2 text-[13px] leading-5 text-ink-2">
            <input
              type="radio"
              name={`result-${testCase.id}`}
              value="failed"
              checked={outcome === "failed"}
              onChange={() => pick("failed")}
              className="check"
            />
            Fail
          </label>
        </div>

        <div className="flex items-center gap-3">
          {record && (
            <span className="text-[12px] leading-5 text-ink-3">
              Recorded by you · {fmtDateTime(record.completedAt)}
            </span>
          )}
          <button type="button" className="btn btn--sm btn--primary" onClick={save}>
            {record ? "Update result" : "Save result"}
          </button>
        </div>
      </div>

      {error && (
        <p
          role="alert"
          className="flex items-center gap-1.5 text-[13px] leading-5 text-danger-700"
        >
          <ExclamationTriangleIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          {error}
        </p>
      )}
    </div>
  );
}

export default function UserTesting({
  system,
  onRequestChanges,
  onApproveUat,
}) {
  const navigate = useNavigate();
  const ev = evidenceProgress.use(system.id);
  const state = uatProgress.use(system.id);
  const { on: devMode } = useDevMode();
  const [filter, setFilter] = useState("all");
  const [copied, setCopied] = useState(false);

  /* In dev mode the release counts as approved, so arriving here sets the test
     app up straight away instead of pointing back at the evidence report. */
  const releaseApproved =
    devMode || Boolean(ev.businessAt && ev.technicalAt);

  /* The test app is set up once the evidence report has both approvals. */
  useEffect(() => {
    if (!releaseApproved || state.deployed || state.deploying) return;
    uatProgress.write(system.id, (current) => ({
      ...current,
      deploying: true,
      step: 0,
    }));
  }, [releaseApproved, state.deployed, state.deploying, system.id]);

  useEffect(() => {
    if (!state.deploying) return undefined;

    const timer = setInterval(() => {
      let finished = false;

      uatProgress.write(system.id, (current) => {
        const next = Math.min(
          current.step + 1,
          userTesting.deploySteps.length,
        );
        finished = next >= userTesting.deploySteps.length;
        const deployedAt = finished
          ? (current.deployedAt ?? Date.now())
          : current.deployedAt;

        return {
          ...current,
          step: next,
          deploying: !finished,
          deployed: finished ? true : current.deployed,
          deployedAt,
          expiresAt: finished
            ? (current.expiresAt ??
              deployedAt + userTesting.expiryDays * 86400000)
            : current.expiresAt,
          cases: finished
            ? current.deployed
              ? current.cases
              : seededCases(deployedAt)
            : current.cases,
        };
      });

      if (finished) clearInterval(timer);
    }, DEPLOY_TICK);

    return () => clearInterval(timer);
  }, [state.deploying, system.id]);

  const rows = useMemo(
    () =>
      userTesting.scenarios.map((scenario) => {
        const list = casesFor(scenario);
        const states = list.map((testCase) =>
          caseState(state.cases[testCase.id]),
        );
        const recorded = states.filter((entry) => entry !== "pending").length;

        return {
          scenario,
          list,
          states,
          recorded,
          complete: recorded === list.length,
        };
      }),
    [state.cases],
  );

  const totalCases = rows.reduce((sum, row) => sum + row.list.length, 0);
  const recordedCount = rows.reduce((sum, row) => sum + row.recorded, 0);
  const passedCount = rows.reduce(
    (sum, row) => sum + row.states.filter((entry) => entry === "passed").length,
    0,
  );
  const failedCount = rows.reduce(
    (sum, row) =>
      sum +
      row.states.filter(
        (entry) => entry === "failed" || entry === "needs-feedback",
      ).length,
    0,
  );
  const needsFeedbackCount = rows.reduce(
    (sum, row) =>
      sum + row.states.filter((entry) => entry === "needs-feedback").length,
    0,
  );

  const percent = Math.round((recordedCount / totalCases) * 100);
  const ready = recordedCount === totalCases && needsFeedbackCount === 0;
  const signedOff = Boolean(state.signedOff);

  const filterCount = (id) =>
    rows.reduce((sum, row) => {
      if (id === "all") return sum + row.list.length;
      if (id === "todo")
        return sum + row.states.filter((entry) => entry === "pending").length;
      if (id === "failed")
        return sum +
          row.states.filter(
            (entry) => entry === "failed" || entry === "needs-feedback",
          ).length;
      return sum + row.states.filter((entry) => entry === "passed").length;
    }, 0);

  const matchesFilter = (entry) => {
    if (filter === "all") return true;
    if (filter === "todo") return entry === "pending";
    if (filter === "failed")
      return entry === "failed" || entry === "needs-feedback";
    return entry === "passed";
  };

  const visibleRows = rows
    .map((row) => ({
      ...row,
      visible: row.list
        .map((testCase, index) => ({ testCase, state: row.states[index], index }))
        .filter((entry) => matchesFilter(entry.state)),
    }))
    .filter((row) => row.visible.length > 0);

  const saveCase = (testCase, values) =>
    uatProgress.write(system.id, (current) => ({
      ...current,
      cases: {
        ...current.cases,
        [testCase.id]: { ...values, completedAt: Date.now() },
      },
    }));

  const approve = () => {
    uatProgress.write(system.id, (current) => ({
      ...current,
      signedOff: true,
      signedOffAt: Date.now(),
    }));
    onApproveUat?.();
  };

  const copyUrl = async () => {
    try {
      await navigator.clipboard.writeText(userTesting.liveUrl);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  if (!releaseApproved) {
    return (
      <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
        <section className="card flex flex-col gap-3 px-5 py-6 sm:px-6">
          <span className="grid h-9 w-9 place-items-center rounded-ctl bg-blue-50 text-blue-700">
            <InformationCircleIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
          </span>
          <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
            <span
              aria-hidden="true"
              className="h-1.5 w-1.5 rounded-full bg-ai-500"
            />
            AIAE User testing · Release
          </p>
          <h1 className="text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
            The test release has not been approved yet
          </h1>
          <p className="max-w-[64ch] text-[13px] leading-5 text-ink-2">
            User testing starts after the evidence report is approved by the
            business owner and the technical UAT approver. Once both approve,
            the isolated test app is set up automatically and your testers get
            the live URL.
          </p>
          <div>
            <button
              type="button"
              className="btn btn--primary"
              onClick={() => navigate(`/systems/${system.id}/test/evidence`)}
            >
              Open the evidence report
            </button>
          </div>
        </section>
      </div>
    );
  }

  if (state.deploying) {
    const current =
      userTesting.deploySteps[
        Math.min(state.step, userTesting.deploySteps.length - 1)
      ];

    return (
      <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
        <Loader
          title="Setting up the user testing system"
          subtitle={`${state.step} of ${userTesting.deploySteps.length} · ${current?.label ?? "Preparing the test app"}`}
          lines={userTesting.deploySteps.map((step) => ({
            id: step.id,
            label: step.label,
          }))}
          current={state.step}
          onStop={() => {}}
          agent={{
            title: "Test app setup agent",
            icon: RocketLaunchIcon,
            desc: `Publishing prototype v${userTesting.protoVersion} as an isolated test app with ${userTesting.datasetLabel}`,
          }}
        />
      </div>
    );
  }

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      {signedOff && (
        <section
          className="banner flex flex-wrap items-center justify-between gap-3 px-5 py-4"
          data-tone="success"
        >
          <div className="flex items-start gap-3">
            <ShieldCheckIcon
              className="mt-0.5 h-5 w-5 shrink-0 text-success-700"
              aria-hidden="true"
              {...ICON}
            />
            <div>
              <p className="text-[14px] leading-6 font-semibold text-ink">
                User testing signed off · Version 1 ready for handover
              </p>
              <p className="text-[13px] leading-5 text-ink-2">
                Signed off {fmtDateTime(state.signedOffAt)} · all{" "}
                {totalCases} test cases have a recorded result.
              </p>
            </div>
          </div>
          <button
            type="button"
            className="btn btn--primary"
            onClick={() =>
              navigate(`/systems/${system.id}/handover/readiness`)
            }
          >
            Go to Handover
          </button>
        </section>
      )}

      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-ai-500"
              />
              AIAE User testing · Release
            </p>

            <div className="mt-2 flex flex-wrap items-center gap-2">
              <span className="tag" data-tone="info">
                Staging Environment
              </span>
              <span className="tag" data-tone="success">
                Isolated Test Sandbox
              </span>
              <span className="tag" data-tone="info">
                {userTesting.datasetLabel}
              </span>
              <span className="tag">Prototype v{userTesting.protoVersion}</span>
              <span className="tag" data-tone="warning">
                Expires {fmtDate(state.expiresAt)}
              </span>
            </div>

            <h1 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              User testing system
            </h1>
            <p className="mt-1.5 max-w-[68ch] text-[13px] leading-5 text-ink-2">
              Testers open the live URL, follow each case on screen and record
              what they see. Sign-off prepares the handover documents. Testers
              work on sample data only; nothing a customer can reach.
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2 lg:flex">
            <Stat label="Recorded" value={`${recordedCount}/${totalCases}`} />
            <Stat label="Passed" value={passedCount} />
            <Stat
              label="Status"
              value={signedOff ? "Signed off" : ready ? "Ready" : "In progress"}
              tone={signedOff || ready ? "approved" : true}
            />
          </dl>
        </header>

        <section className="border-t border-line px-5 pt-5 pb-5 sm:px-6">
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="uat-url" className="sr-only">
              Test app URL
            </label>
            <input
              id="uat-url"
              className="field min-w-0 flex-1 font-mono"
              readOnly
              value={userTesting.liveUrl}
            />
            <button type="button" className="btn btn--secondary" onClick={copyUrl}>
              {copied ? (
                <CheckIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
              ) : (
                <ClipboardDocumentIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
              )}
              {copied ? "Copied" : "Copy link"}
            </button>
            <a
              className="btn btn--primary"
              href={userTesting.liveUrl}
              target="_blank"
              rel="noreferrer"
            >
              Open test system
              <ArrowTopRightOnSquareIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
            </a>
          </div>

          <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[12px] leading-5 text-ink-3">
            <span>{userTesting.dateLabel}</span>
            <span>
              Testers:{" "}
              {userTesting.testers
                .map((tester) => `${tester.name} (${tester.role.split(" · ")[0]})`)
                .join(", ")}
            </span>
          </p>
        </section>

        <section className="border-t border-line px-5 py-5 sm:px-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-[15px] leading-5 font-semibold text-ink">
                Test cases
              </h2>
              <p className="mt-0.5 text-[13px] leading-5 text-ink-3">
                {recordedCount} of {totalCases} recorded · {passedCount} passed ·{" "}
                {failedCount} failed
              </p>
            </div>
            <span className="tag" data-tone="success">
              {percent}%
            </span>
          </div>

          <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-n-100">
            <div
              className="h-full rounded-full bg-success-600 transition-[width] duration-300"
              style={{ width: `${percent}%` }}
            />
          </div>

          {needsFeedbackCount > 0 && (
            <p className="mt-2 flex items-center gap-1.5 text-[13px] leading-5 text-warning-700">
              <ExclamationTriangleIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              {needsFeedbackCount} failed test case
              {needsFeedbackCount === 1 ? "" : "s"} still need feedback before
              sign-off
            </p>
          )}

          <div
            className="mt-3 flex flex-wrap gap-1.5"
            role="group"
            aria-label="Filter test cases"
          >
            {FILTERS.map((entry) => (
              <button
                key={entry.id}
                type="button"
                aria-pressed={filter === entry.id}
                onClick={() => setFilter(entry.id)}
                className={`btn btn--sm ${filter === entry.id ? "btn--primary" : "btn--secondary"}`}
              >
                {entry.label} ({filterCount(entry.id)})
              </button>
            ))}
          </div>
        </section>
      </article>

      {visibleRows.length === 0 ? (
        <section className="card flex flex-col items-start gap-2 px-5 py-6 sm:px-6">
          <p className="text-[14px] leading-6 font-semibold text-ink">
            No test cases match this filter
          </p>
          <p className="text-[13px] leading-5 text-ink-2">
            Every test case has a recorded result and failed cases carry
            feedback.
          </p>
          <button
            type="button"
            className="btn btn--sm btn--secondary"
            onClick={() => setFilter("all")}
          >
            Show all cases
          </button>
        </section>
      ) : (
        visibleRows.map((row) => {
          const tester = testerFor(row.scenario.role);

          return (
            <article key={row.scenario.id} className="card overflow-hidden px-0 py-0">
              <header className="flex flex-wrap items-start justify-between gap-3 border-b border-line px-5 py-4 sm:px-6">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-[13px] leading-5 text-blue-700">
                      {row.scenario.id}
                    </span>
                    <span className="tag" data-tone="info">
                      {row.scenario.req}
                    </span>
                    <h2 className="text-[15px] leading-6 font-semibold text-ink">
                      {row.scenario.title}
                    </h2>
                  </div>
                  <p className="mt-1 text-[13px] leading-5 text-ink-2">
                    {screenLabel(row.scenario.screen)} · {row.recorded} of{" "}
                    {row.list.length} cases recorded
                  </p>
                  <div className="mt-2 flex items-center gap-2">
                    <span className="avatar avatar--20 shrink-0">
                      {tester.initials}
                    </span>
                    <span className="text-[12px] leading-5 text-ink-3">
                      {tester.name} · {tester.role}
                    </span>
                  </div>
                </div>

                <div className="flex flex-col items-start gap-2 sm:items-end">
                  <span
                    className="tag shrink-0"
                    data-tone={row.complete ? "success" : "info"}
                  >
                    {row.complete
                      ? "All recorded"
                      : `${row.recorded} of ${row.list.length} recorded`}
                  </span>
                  <div className="flex items-center gap-1" aria-hidden="true">
                    {row.states.map((entry, index) => (
                      <span
                        key={row.list[index].id}
                        className={`h-1.5 w-7 rounded-full ${
                          entry === "passed"
                            ? "bg-success-600"
                            : entry === "failed"
                              ? "bg-danger-600"
                              : entry === "needs-feedback"
                                ? "bg-warning-600"
                                : "bg-n-200"
                        }`}
                      />
                    ))}
                  </div>
                </div>
              </header>

              <details className="group border-b border-line">
                <summary className="flex cursor-pointer list-none items-center justify-between px-5 py-3 text-[13px] leading-5 font-semibold text-ink transition-colors duration-150 hover:bg-n-25 sm:px-6 [&::-webkit-details-marker]:hidden">
                  Verification steps ({row.scenario.steps.length})
                  <ChevronDownIcon
                    className="h-4 w-4 text-ink-3 transition-transform duration-150 group-open:rotate-180"
                    aria-hidden="true"
                    {...ICON}
                  />
                </summary>
                <ol className="m-0 flex list-decimal flex-col gap-1.5 px-5 pb-4 pl-10 text-[13px] leading-5 text-ink-2 sm:px-6 sm:pl-12">
                  {row.scenario.steps.map((step) => (
                    <li key={step}>{step}</li>
                  ))}
                </ol>
              </details>

              <ul className="m-0 flex list-none flex-col p-0">
                {row.visible.map(({ testCase, state: entry, index }) => (
                  <li
                    key={testCase.id}
                    className={index > 0 ? "border-t border-line" : undefined}
                  >
                    <details
                      className="group/case"
                      open={entry === "needs-feedback"}
                    >
                      <summary className="flex cursor-pointer list-none items-center gap-3 px-5 py-3.5 transition-colors duration-150 group-open/case:bg-n-25 sm:px-6 [&::-webkit-details-marker]:hidden">
                        <CaseChip state={entry} />
                        <span className="hidden w-[150px] shrink-0 sm:block">
                          <span className="block font-mono text-[12px] leading-5 text-blue-700">
                            {testCase.id}
                          </span>
                          <span className="block truncate text-[12px] leading-4 text-ink-3">
                            {testCase.label}
                          </span>
                        </span>
                        <span className="min-w-0 flex-1">
                          <strong className="block text-[14px] leading-5 font-semibold text-ink">
                            {testCase.title}
                          </strong>
                          <span className="block truncate text-[12px] leading-4 text-ink-3 sm:hidden">
                            {testCase.label}
                          </span>
                        </span>
                        <ChevronDownIcon
                          className="h-4 w-4 shrink-0 text-ink-3 transition-transform duration-150 group-open/case:rotate-180"
                          aria-hidden="true"
                          {...ICON}
                        />
                      </summary>

                      <div className="flex flex-col gap-4 px-5 pb-4 sm:px-6">
                        <div>
                          <p className="label">Steps to follow</p>
                          <ol className="m-0 flex list-decimal flex-col gap-1.5 pl-5 text-[13px] leading-5 text-ink-2">
                            {testCase.steps.map((step) => (
                              <li key={step}>{step}</li>
                            ))}
                          </ol>
                        </div>

                        <div className="grid gap-3 sm:grid-cols-2">
                          <div className="rounded-ctl border border-line bg-n-25 px-3 py-2.5">
                            <p className="label">Expected result</p>
                            <p className="text-[13px] leading-5 text-ink">
                              {testCase.expected}
                            </p>
                          </div>
                          <div
                            className={`rounded-ctl border px-3 py-2.5 ${
                              entry === "passed"
                                ? "border-success-200 bg-success-50"
                                : entry === "failed" || entry === "needs-feedback"
                                  ? "border-danger-200 bg-danger-50"
                                  : "border-line bg-n-25"
                            }`}
                          >
                            <p className="label">Actual result</p>
                            <p className="text-[13px] leading-5 text-ink">
                              {state.cases[testCase.id]?.actual ??
                                "Not recorded yet."}
                            </p>
                          </div>
                        </div>
                      </div>

                      <CaseForm
                        key={`${testCase.id}-${state.cases[testCase.id]?.completedAt ?? "new"}`}
                        testCase={testCase}
                        record={state.cases[testCase.id]}
                        onSave={(values) => saveCase(testCase, values)}
                      />
                    </details>
                  </li>
                ))}
              </ul>
            </article>
          );
        })
      )}

      {!signedOff && (
        <section className="card flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <div className="flex items-start gap-3">
            <span className="grid h-8 w-8 shrink-0 place-items-center rounded-ctl bg-success-50 text-success-700">
              <ShieldCheckIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
            </span>
            <div>
              <p className="text-[14px] leading-6 font-semibold text-ink">
                {ready
                  ? "All test cases are complete"
                  : `${recordedCount} of ${totalCases} test cases completed`}
              </p>
              <p className="text-[13px] leading-5 text-ink-3">
                {ready
                  ? "Every test case has a manual result and failed cases have feedback."
                  : needsFeedbackCount > 0
                    ? `${needsFeedbackCount} failed test case${needsFeedbackCount === 1 ? "" : "s"} still need feedback before sign-off.`
                    : "Testers record a result for every case before sign-off."}
              </p>
            </div>
          </div>

          <div className="flex flex-col gap-2 sm:flex-row">
            <button
              type="button"
              className="btn btn--secondary"
              onClick={onRequestChanges}
            >
              Request changes
            </button>
            <button
              type="button"
              className="btn btn--approve"
              disabled={!ready}
              title={
                ready
                  ? undefined
                  : "Every test case needs a result and failed cases need feedback"
              }
              onClick={approve}
            >
              Approve user testing
            </button>
          </div>
        </section>
      )}
    </div>
  );
}
