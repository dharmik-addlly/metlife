import SignoffGate from "../SignoffGate";
import { requirementDetails, requirementGate } from "../../../data/mockData";

const plural = (count, word) => `${count} ${word}${count === 1 ? "" : "s"}`;

/** Approval G2: the way out of the Requirements stage. */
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
  return (
    <SignoffGate
      id="req-signoff"
      code={requirementGate.code}
      title="Approve requirements"
      approvedTitle="Requirements approved"
      intro={`Both owners approve this exact version. ${requirementDetails.approvesUnlock}`}
      approvedIntro={
        approved
          ? `Version ${approved.version} is locked. ${requirementDetails.approvesUnlock}`
          : ""
      }
      covers={[
        `${plural(total, "requirement")}, each with the check that proves it`,
        counts.open > 0
          ? `${resolved} of ${resolved + counts.open} decisions settled so far`
          : resolved === 0
            ? "No open decisions"
            : `${plural(resolved, "decision")} settled, with the chosen rule written into the requirement`,
        "The scope baseline: what is in, what is out, what it depends on",
      ]}
      checks={[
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
      ]}
      signers={requirementGate.signers}
      signoffs={signoffs}
      approved={Boolean(approved)}
      onSign={onSign}
      onRequestChanges={onRequestChanges}
      requestHint="Not right yet? Ask for changes. AIAE revises the requirements and both owners approve the new version."
      onContinue={onContinue}
      continueLabel={`Continue to ${requirementGate.unlocks}`}
      confirmDescription={`You are agreeing that these ${total} requirements and the check for each are right. After both owners approve, any change needs a new version.`}
      confirmNote={requirementDetails.approvesUnlock}
    />
  );
}
