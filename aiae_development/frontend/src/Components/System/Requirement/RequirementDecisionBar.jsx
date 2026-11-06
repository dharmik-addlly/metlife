import { useState } from "react";
import {
  CheckIcon,
  ChatBubbleLeftRightIcon,
  ChevronDownIcon,
  ExclamationTriangleIcon,
  LockClosedIcon,
} from "@heroicons/react/24/outline";
import Dialog from "../../../util/Dialog";
import { requirementDetails } from "../../../data/mockData";

const ICON = { strokeWidth: 1.75 };

/** "1 open question" reads better than "1 open questions". */
const plural = (count, word) => `${count} ${word}${count === 1 ? "" : "s"}`;

/**
 * The way out of the stage.
 *
 * Approval is what unlocks the next one, so it stays closed until every
 * requirement is signed off and every open question has a rule behind it.
 */
export default function RequirementDecisionBar({
  counts,
  approved,
  onApprove,
  onRequestChanges,
  onContinue,
}) {
  const [blockingOpen, setBlockingOpen] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);

  const readiness = [
    {
      label:
        counts.pending === 0
          ? `All ${counts.total} requirements reviewed`
          : `${counts.reviewed} of ${counts.total} requirements reviewed`,
      met: counts.pending === 0,
    },
    {
      label:
        counts.open === 0
          ? "Open questions resolved"
          : `${plural(counts.open, "open question")} to resolve`,
      met: counts.open === 0,
    },
  ];
  const met = readiness.filter((entry) => entry.met).length;
  const ready = met === readiness.length;

  const summary =
    counts.pending === 0 && counts.open === 0
      ? "Ready for approval · approving unlocks Data"
      : `${counts.reviewed} of ${counts.total} requirements reviewed` +
        (counts.open ? ` · ${plural(counts.open, "open question")}` : "");

  if (approved) {
    return (
      <section className="mx-5 mb-5 rounded-card border border-success-200 bg-success-50 px-5 py-4 sm:mx-6 sm:mb-6 sm:px-6">
        <div className="flex flex-wrap items-center gap-3">
          <CheckIcon
            className="h-5 w-5 shrink-0 text-success-600"
            aria-hidden="true"
            {...ICON}
          />
          <div className="min-w-0 flex-[1_1_14rem]">
            <p className="text-[14px] leading-6 font-semibold text-ink">
              Approved by {approved.by} · Version {approved.version}
            </p>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
              These requirements are locked. {requirementDetails.approvesUnlock}
            </p>
          </div>

          <button
            type="button"
            onClick={onContinue}
            className="btn btn--primary btn--sm shrink-0"
          >
            Continue to data
          </button>
        </div>
      </section>
    );
  }

  return (
    <>
      <section className="mx-5 mb-5 overflow-hidden rounded-card border border-line bg-surface shadow-sm sm:mx-6 sm:mb-6">
        <div className="flex flex-col gap-3 px-5 py-4 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex min-w-0 items-start gap-3">
            <span
              aria-hidden="true"
              className={`mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-full text-[12px] leading-none font-semibold tabular-nums ${
                ready
                  ? "bg-success-200 text-success-700"
                  : "bg-n-100 text-ink-2"
              }`}
            >
              {met}/{readiness.length}
            </span>

            <div className="min-w-0">
              <p className="text-[14px] leading-6 font-semibold text-ink">
                {summary}
              </p>
              <p className="mt-0.5 text-[13px] leading-5 text-ink-3">
                Approved by the Business Owner and the Technical Lead
              </p>

              <button
                type="button"
                onClick={() => setBlockingOpen(true)}
                className="link mt-1 inline-flex items-center gap-1 text-[13px] leading-5 font-medium"
              >
                What&apos;s blocking?
                <ChevronDownIcon
                  className="h-3.5 w-3.5 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
              </button>
            </div>
          </div>

          <div className="flex shrink-0 flex-col gap-2 sm:flex-row lg:items-center">
            <button
              type="button"
              onClick={onRequestChanges}
              className="btn btn--secondary"
            >
              <ChatBubbleLeftRightIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Request changes
            </button>

            <button
              type="button"
              onClick={() => setConfirmOpen(true)}
              aria-disabled={!ready}
              className="btn btn--approve"
            >
              {ready ? (
                <CheckIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
              ) : (
                <LockClosedIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
              )}
              Approve requirements
            </button>
          </div>
        </div>
      </section>

      {blockingOpen && (
        <Dialog
          title="What’s blocking approval"
          description="Both of these need to be finished before the requirements can be approved."
          onClose={() => setBlockingOpen(false)}
          footer={
            <button
              type="button"
              onClick={() => setBlockingOpen(false)}
              className="btn btn--primary"
            >
              Close
            </button>
          }
        >
          <ul className="flex list-none flex-col gap-2 p-0">
            {readiness.map((entry) => (
              <li
                key={entry.label}
                className="flex items-start gap-2.5 rounded-ctl border border-line bg-n-25 px-3.5 py-3"
              >
                {entry.met ? (
                  <CheckIcon
                    className="mt-0.5 h-4 w-4 shrink-0 text-success-600"
                    aria-hidden="true"
                    {...ICON}
                  />
                ) : (
                  <ExclamationTriangleIcon
                    className="mt-0.5 h-4 w-4 shrink-0 text-warning-600"
                    aria-hidden="true"
                    {...ICON}
                  />
                )}
                <span className="text-[14px] leading-6 text-ink">
                  {entry.label}
                </span>
              </li>
            ))}
          </ul>

          <p className="mt-4 text-[13px] leading-5 text-ink-3">
            {requirementDetails.approvesUnlock}
          </p>
        </Dialog>
      )}

      {confirmOpen && (
        <Dialog
          title="Approve these requirements?"
          description={`Check that the ${counts.total} requirements and their acceptance checks are right. After you approve, any change needs a new approval.`}
          onClose={() => setConfirmOpen(false)}
          footer={
            <>
              <button
                type="button"
                onClick={() => setConfirmOpen(false)}
                className="btn btn--ghost"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => {
                  onApprove(requirementDetails.businessOwner);
                  setConfirmOpen(false);
                }}
                className="btn btn--primary"
              >
                <CheckIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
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
    </>
  );
}