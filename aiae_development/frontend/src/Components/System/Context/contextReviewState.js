import { isActiveRun, isApproved } from "../Lifecycle/stages.js";

/** Navigation follows actual document evidence, never a later lifecycle stage. */
export function contextReviewState(state) {
  const understanding = state?.artifacts?.understanding;
  const contextPackage = state?.artifacts?.context_package;
  const understandingApproved = Boolean(understanding?.approvals?.length) && isApproved(understanding);
  const packageApproved = Boolean(contextPackage?.approvals?.length) && isApproved(contextPackage);
  const relevant = (state?.runs ?? []).filter((run) => /^(?:start_context|submit_answers|decide_understanding|revise_understanding|revise_context_package|decide_context_package)$/.test(run.action));
  const active = relevant.find(isActiveRun);
  const latest = relevant[0];
  const base = { understandingApproved, packageApproved, packageAvailable: Boolean(contextPackage) };
  if (contextPackage) return { ...base, target: "package", label: packageApproved ? "View Context package" : "Review Context package", disabled: false, hint: packageApproved ? "The approved Context package is available." : "The Context package is ready for review.", packageHint: "" };
  if (!understandingApproved) return { ...base, target: "understanding", label: understanding ? "Review Understanding" : active ? "Preparing Understanding…" : "View Context status", disabled: !understanding && Boolean(active), hint: understanding ? "Review Understanding before preparing the Context package." : active ? "Understanding is being prepared from the project inputs." : "Understanding is not available yet.", packageHint: "The Context package becomes available after Understanding is approved and preparation finishes." };
  if (active) return { ...base, target: "understanding", label: "Preparing Context package…", disabled: true, hint: "Context package preparation is in progress.", packageHint: "Preparing the Context package from the approved Understanding." };
  const stopped = latest?.status === "failed" || latest?.status === "cancelled";
  return { ...base, target: "understanding", label: "View Context status", disabled: false, hint: stopped ? latest.message || latest.current_message || "Context package preparation could not finish." : "Understanding is approved. The Context package is not available yet.", packageHint: stopped ? "Context package preparation could not finish. Review the recorded status; no retry has been started." : "Understanding is approved. Waiting for the Context package to become available." };
}
