import { useState } from "react";
import {
  ArrowRightIcon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  CheckIcon,
  ExclamationTriangleIcon,
  LockClosedIcon,
} from "@heroicons/react/24/outline";
import Dialog from "../../../util/Dialog";
import {
  directoryUsers,
  requirementDetails,
  requirementGate,
} from "../../../data/mockData";

const ICON = { strokeWidth: 1.75 };

const plural = (count, word) => `${count} ${word}${count === 1 ? "" : "s"}`;
const nameOf = (id) => directoryUsers.find((person) => person.id === id)?.name ?? "Not named";
const stamp = (iso) =>
  new Date(iso).toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Asia/Kolkata",
  });

/**
 * Approval G2: the way out of the Requirements stage.
 *
 * It says what the owners are agreeing to, what is still in the way, and who
 * has approved. Both owners approve the same version; the next stage opens only
 * when the last one does.
 */
export default function ApprovalGate({
  counts,
  total,
  resolved,
  signoffs,
  approved,
  onSign,
  onRequestChanges,
  onContinue,
}) {
  const [confirming, setConfirming] = useState(null);

  const checks = [
    {
      met: counts.pending === 0,
      label:
        counts.pending === 0
          ? `All ${total} requirements reviewed`
          : `${counts.reviewed} of ${total} requirements reviewed`,
    },
    {
      met: counts.open === 0,
      label:
        counts.open === 0
          ? "Every open decision has a rule"
          : `${plural(counts.open, "decision")} still to make`,
    },
  ];
  const ready = checks.every((check) => check.met);
  const signed = requirementGate.signers.filter((signer) => signoffs[signer.id]).length;
  const waiting = requirementGate.signers.filter((signer) => !signoffs[signer.id]);

  return (
    <section
      id="req-signoff"
      aria-labelledby="req-signoff-title"
      className="scroll-mt-28 overflow-hidden rounded-card border border-line bg-surface shadow-sm"
    >
      <header className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 border-b border-line bg-n-25 px-5 py-4 sm:px-6">
        <div className="min-w-0 flex-[1_1_20rem]">
          <p className="eyebrow">Approval {requirementGate.code}</p>
          <h2
            id="req-signoff-title"
            className="mt-1 text-[18px] leading-6 font-semibold text-ink"
          >
            {approved ? "Requirements approved" : "Approve requirements"}
          </h2>
          <p className="mt-1 max-w-[620px] text-[13px] leading-5 text-ink-3">
            {approved
              ? `Version ${approved.version} is locked. ${requirementDetails.approvesUnlock}`
              : `Both owners approve this exact version. ${requirementDetails.approvesUnlock}`}
          </p>
        </div>
        <span className="tag shrink-0" data-tone={approved ? "success" : "warning"}>
          {approved
            ? "Approved"
            : `${signed} of ${requirementGate.signers.length} approved`}
        </span>
      </header>

      <div className="grid gap-5 px-5 py-5 sm:px-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <div className="min-w-0">
          <p className="eyebrow">{approved ? "What was approved" : "What you are approving"}</p>
          <ul className="m-0 mt-2 flex list-none flex-col gap-2 p-0 text-[13px] leading-5 text-ink-2">
            <li className="flex gap-2">
              <CheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-success-600" aria-hidden="true" {...ICON} />
              {plural(total, "requirement")}, each with the check that proves it
            </li>
            <li className="flex gap-2">
              <CheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-success-600" aria-hidden="true" {...ICON} />
              {counts.open > 0
                ? `${resolved} of ${resolved + counts.open} decisions settled so far`
                : resolved === 0
                  ? "No open decisions"
                  : `${plural(resolved, "decision")} settled, with the chosen rule written into the requirement`}
            </li>
            <li className="flex gap-2">
              <CheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-success-600" aria-hidden="true" {...ICON} />
              The scope baseline: what is in, what is out, what it depends on
            </li>
          </ul>

          {!approved && (
            <>
              <p className="eyebrow mt-4">Before anyone can approve</p>
              <ul className="m-0 mt-2 flex list-none flex-col gap-1.5 p-0">
                {checks.map((check) => (
                  <li
                    key={check.label}
                    className={`flex items-start gap-2 text-[13px] leading-5 ${
                      check.met ? "text-ink-2" : "font-medium text-ink"
                    }`}
                  >
                    {check.met ? (
                      <CheckCircleIcon className="mt-0.5 h-4 w-4 shrink-0 text-success-600" aria-hidden="true" {...ICON} />
                    ) : (
                      <ExclamationTriangleIcon className="mt-0.5 h-4 w-4 shrink-0 text-warning-600" aria-hidden="true" {...ICON} />
                    )}
                    {check.label}
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>

        <div className="min-w-0">
          <p className="eyebrow">Approvals</p>
          <ul className="m-0 mt-2 flex list-none flex-col gap-2 p-0">
            {requirementGate.signers.map((signer) => {
              const record = signoffs[signer.id];

              return (
                <li
                  key={signer.id}
                  className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2 rounded-ctl border border-line px-3.5 py-3"
                >
                  <span className="min-w-0">
                    <span className="block text-[14px] leading-5 font-semibold text-ink">
                      {signer.role}
                    </span>
                    <span className="block text-[12px] leading-4 text-ink-3">
                      {nameOf(signer.personId)} · {signer.note}
                    </span>
                    {record && (
                      <span className="mt-1 block text-[12px] leading-4 text-success-700">
                        Approved {stamp(record.at)}
                      </span>
                    )}
                  </span>

                  {record ? (
                    <span className="tag shrink-0" data-tone="success">
                      Approved
                    </span>
                  ) : (
                    <button
                      type="button"
                      onClick={() => ready && setConfirming(signer)}
                      aria-disabled={!ready}
                      title={ready ? undefined : "Finish the checks first"}
                      className={`btn btn--approve btn--sm shrink-0 ${ready ? "" : "opacity-60"}`}
                    >
                      {ready ? (
                        <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                      ) : (
                        <LockClosedIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                      )}
                      Approve
                    </button>
                  )}
                </li>
              );
            })}
          </ul>

          {!approved && signed > 0 && waiting.length > 0 && (
            <p className="mt-2 text-[12px] leading-5 text-ink-3">
              Waiting for {waiting.map((signer) => signer.role).join(" and ")}.
            </p>
          )}
        </div>
      </div>

      <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-line bg-n-25 px-5 py-3.5 sm:px-6">
        {approved ? (
          <>
            <p className="text-[13px] leading-5 text-ink-2">
              Signed by {approved.by}. Any later change needs a new version and
              both approvals again.
            </p>
            <button type="button" onClick={onContinue} className="btn btn--primary">
              Continue to {requirementGate.unlocks}
              <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            </button>
          </>
        ) : (
          <>
            <p className="max-w-[460px] text-[12px] leading-5 text-ink-3">
              Not right yet? Ask for changes. AIAE revises the requirements and
              both owners approve the new version.
            </p>
            <button type="button" onClick={onRequestChanges} className="btn btn--secondary">
              <ChatBubbleLeftRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Request changes
            </button>
          </>
        )}
      </footer>

      {confirming && (
        <Dialog
          title={`Approve as ${confirming.role}?`}
          description={`You are agreeing that these ${total} requirements and the check for each are right. After both owners approve, any change needs a new version.`}
          onClose={() => setConfirming(null)}
          footer={
            <>
              <button type="button" onClick={() => setConfirming(null)} className="btn btn--ghost">
                Cancel
              </button>
              <button
                type="button"
                onClick={() => {
                  onSign(confirming.id);
                  setConfirming(null);
                }}
                className="btn btn--primary"
              >
                <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                Approve
              </button>
            </>
          }
        >
          <p className="text-[14px] leading-6 text-ink-2">
            {requirementDetails.approvesUnlock}
          </p>
        </Dialog>
      )}
    </section>
  );
}
