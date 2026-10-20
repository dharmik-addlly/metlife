import { useState } from "react";
import {
  ArrowRightIcon,
  CheckCircleIcon,
  PaperAirplaneIcon,
  CheckBadgeIcon,
} from "@heroicons/react/24/outline";
import Toast from "../../../util/Toast";
import { DecisionBar, LockedState, ProgressStrip } from "./changeShared";
import {
  approverIds,
  defFor,
  latest,
  openChange,
  personName,
  recordUatPass,
  sendUatRequests,
  signOff,
  signedOff,
  stageDone,
  testsPassed,
  useChanges,
} from "../../../util/changeKit";

const ICON = { strokeWidth: 1.75 };

const TESTER_LABEL = {
  uatTech: "Technical UAT",
  uatBiz: "Business UAT",
};

export default function ChangeUserCheck({ system, onChangeView }) {
  useChanges(system.id);
  const [toast, setToast] = useState(null);

  const change = openChange(system) || latest(system);

  if (!change) {
    return (
      <div className="mx-auto flex max-w-[1200px] flex-col gap-4">
        <LockedState
          reason="No change is in progress. Changes start from an AIAE suggestion in monitoring."
          onGo={() => onChangeView?.("overview", "monitor")}
          goLabel="Open monitoring"
        />
      </div>
    );
  }

  const def = defFor(system, change.recId);

  if (!testsPassed(change)) {
    return (
      <div className="mx-auto flex max-w-[1200px] flex-col gap-4">
        <ProgressStrip system={system} change={change} />
        <LockedState
          reason="The user check opens when build and test have passed."
          onGo={() => onChangeView?.("build-test")}
          goLabel="Go to build and test"
        />
      </div>
    );
  }

  if (!stageDone(change, "code")) {
    return (
      <div className="mx-auto flex max-w-[1200px] flex-col gap-4">
        <ProgressStrip system={system} change={change} />
        <LockedState
          reason="UAT opens after PR & code review approval."
          onGo={() => onChangeView?.("build-test")}
          goLabel="Go to build and test"
        />
      </div>
    );
  }

  const checks = def.userCheck || [];
  const passed = checks.filter(
    (check) => change.userCheck?.[check.id] === "passed",
  ).length;
  const done = signedOff(change);

  const action = done ? (
    <button
      type="button"
      className="btn btn--primary"
      onClick={() => onChangeView?.("release")}
    >
      Continue to release
      <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
    </button>
  ) : passed === checks.length ? (
    <button
      type="button"
      className="btn btn--approve"
      onClick={() => {
        signOff(system, change.id);
        setToast({
          tone: "success",
          title: "Change signed off",
          text: "Release is next.",
        });
      }}
    >
      <CheckBadgeIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
      Sign off change
    </button>
  ) : (
    <button
      type="button"
      className="btn btn--primary"
      onClick={() => {
        sendUatRequests(system, change.id);
        setToast({
          tone: "info",
          title: "UAT requests recorded",
          text: "The named testers record each result.",
        });
      }}
    >
      <PaperAirplaneIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
      Send to named UAT testers
    </button>
  );

  return (
    <div className="mx-auto flex max-w-[1200px] flex-col gap-4">
      <ProgressStrip system={system} change={change} />

      <section className="card flex flex-col gap-3 px-4 py-4 sm:px-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="card__title">
            Changed step only · {checks.length} checks
          </h2>
          <span className="text-[12px] leading-4 text-ink-3">
            {passed} of {checks.length} passed
          </span>
        </div>

        <ul className="flex list-none flex-col gap-2.5 p-0">
          {checks.map((check) => {
            const status = change.userCheck?.[check.id] || "todo";
            const testerId = approverIds(system, [check.tester])[0];

            return (
              <li
                key={check.id}
                className="flex flex-wrap items-center gap-3 rounded-ctl border border-line px-3.5 py-3"
              >
                <div className="min-w-0 flex-1">
                  <span className="block font-mono text-[11px] leading-4 text-blue-700">
                    {TESTER_LABEL[check.tester] ?? check.tester} · {check.id}
                  </span>
                  <span className="block text-[13px] leading-5 font-medium text-ink">
                    {check.text}
                  </span>
                  <span className="block text-[12px] leading-4 text-ink-3">
                    Expected: {check.expected}
                  </span>
                </div>

                <span className="tag">{personName(testerId)}</span>

                {status === "passed" ? (
                  <span className="tag" data-tone="success">
                    <CheckCircleIcon
                      className="h-3 w-3"
                      aria-hidden="true"
                      {...ICON}
                    />
                    Passed
                  </span>
                ) : (
                  <button
                    type="button"
                    className="btn btn--secondary btn--sm"
                    onClick={() =>
                      recordUatPass(system, change.id, check.id, check.tester)
                    }
                  >
                    Record pass
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      </section>

      <DecisionBar
        icon={done ? CheckCircleIcon : CheckBadgeIcon}
        status={done ? "approved" : "ready"}
        title={
          done
            ? "Change signed off"
            : passed === checks.length
              ? "Both checks passed"
              : "Waiting for the testers"
        }
        sub={
          done
            ? `Signed off by ${personName(change.signedOffBy)}.`
            : "Sign off when the changed step works as agreed."
        }
        actions={action}
      />

      {toast && (
        <Toast
          tone={toast.tone}
          title={toast.title}
          text={toast.text}
          onClose={() => setToast(null)}
        />
      )}
    </div>
  );
}
