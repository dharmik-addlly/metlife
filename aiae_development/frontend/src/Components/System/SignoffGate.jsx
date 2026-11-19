import { useState } from "react";
import {
  ArrowRightIcon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  CheckIcon,
  ExclamationTriangleIcon,
  LockClosedIcon,
} from "@heroicons/react/24/outline";
import Dialog from "../../util/Dialog";
import { directoryUsers } from "../../data/mockData";

const ICON = { strokeWidth: 1.75 };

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
 * An approval gate: what is being agreed, what is still in the way, and who
 * has approved. Every named owner approves the same version; whatever comes
 * next opens only when the last one does.
 *
 *  - checks:   [{ met, label }] conditions that must hold before anyone approves.
 *  - covers:   sentences saying what the approval covers.
 *  - signers:  [{ id, role, note, personId }].
 *  - signoffs: { [signerId]: { at } } who has approved so far.
 */
export default function SignoffGate({
  id,
  code,
  title,
  approvedTitle,
  intro,
  approvedIntro,
  covers,
  checks,
  signers,
  signoffs,
  approved,
  onSign,
  onRequestChanges,
  requestHint,
  onContinue,
  continueLabel,
  confirmDescription,
  confirmNote,
}) {
  const [confirming, setConfirming] = useState(null);

  const ready = checks.every((check) => check.met);
  const signed = signers.filter((signer) => signoffs[signer.id]).length;
  const waiting = signers.filter((signer) => !signoffs[signer.id]);

  return (
    <section
      id={id}
      aria-labelledby={`${id}-title`}
      className="scroll-mt-28 overflow-hidden rounded-card border border-line bg-surface shadow-sm"
    >
      <header className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 border-b border-line bg-n-25 px-5 py-4 sm:px-6">
        <div className="min-w-0 flex-[1_1_20rem]">
          <p className="eyebrow">
            {/^G\s*\d/.test(code) ? `Approval ${code}` : code}
          </p>
          <h2
            id={`${id}-title`}
            className="mt-1 text-[18px] leading-6 font-semibold text-ink"
          >
            {approved ? approvedTitle : title}
          </h2>
          <p className="mt-1 max-w-[620px] text-[13px] leading-5 text-ink-3">
            {approved ? approvedIntro : intro}
          </p>
        </div>
        <span className="tag shrink-0" data-tone={approved ? "success" : "warning"}>
          {approved ? "Approved" : `${signed} of ${signers.length} approved`}
        </span>
      </header>

      <div className="grid gap-5 px-5 py-5 sm:px-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <div className="min-w-0">
          <p className="eyebrow">{approved ? "What was approved" : "What you are approving"}</p>
          <ul className="m-0 mt-2 flex list-none flex-col gap-2 p-0 text-[13px] leading-5 text-ink-2">
            {covers.map((line) => (
              <li key={line} className="flex gap-2">
                <CheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-success-600" aria-hidden="true" {...ICON} />
                {line}
              </li>
            ))}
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
            {signers.map((signer) => {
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
              Signed by{" "}
              {signers.map((signer) => nameOf(signer.personId)).join(" and ")}. Any
              later change needs a new version and both approvals again.
            </p>
            <button type="button" onClick={onContinue} className="btn btn--primary">
              {continueLabel}
              <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            </button>
          </>
        ) : (
          <>
            <p className="max-w-[460px] text-[12px] leading-5 text-ink-3">{requestHint}</p>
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
          description={confirmDescription}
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
          <p className="text-[14px] leading-6 text-ink-2">{confirmNote}</p>
        </Dialog>
      )}
    </section>
  );
}
