import { createUuid } from "../../../../../util/createUuid.js";

async function submissionKey(prefix, command, scope) {
  // Non-local HTTP origins may only support the original random key.
  if (!globalThis.crypto.subtle) return createUuid();
  // Match the server's sorted object keys and retain the exact list order.
  const body = JSON.stringify([scope, command], (_, value) =>
    value && typeof value === "object" && !Array.isArray(value)
      ? Object.fromEntries(Object.keys(value).sort().map((key) => [key, value[key]]))
      : value);
  const digest = await globalThis.crypto.subtle.digest("SHA-256", new TextEncoder().encode(body));
  return prefix + "-" + Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

/** Bind identical submissions of one answer batch to the same durable run. */
export function clarificationSubmissionKey(command, previousRun) {
  if (command.action !== "submit_answers") return createUuid();
  const failed = previousRun?.action === command.action &&
    previousRun.conversation_id === command.conversation_id &&
    ["failed", "cancelled"].includes(previousRun.status);
  return submissionKey("answers", command, failed ? previousRun.id : null);
}

/** Only an approval for a specific pending artifact can be shared across tabs. */
export function lifecycleSubmissionKey(command, artifact, runs) {
  if (command.decision !== "approve" || !command.action.startsWith("decide_") ||
      !artifact?.artifact_id || artifact.revision == null || !artifact.conversation_id ||
      artifact.conversation_id !== command.conversation_id ||
      artifact.artifact_id !== (command.artifact_id ?? command.package_artifact_id) ||
      !artifact.approvals?.some((item) => item.status === "pending")) return createUuid();

  // A prior decision can leave this same artifact pending (another reviewer,
  // a failed handoff or a reopened review). A running submission is a duplicate.
  const settled = runs.filter((run) => run.action !== "chat" && !["queued", "running"].includes(run.status));
  // Lifecycle history is bounded. If the last decision aged out, bind this
  // snapshot to the latest settled workflow instead of an old initial key.
  const prior = settled.find((run) => run.action === command.action &&
    run.conversation_id === command.conversation_id && (run.data_design_step ?? null) === (command.step ?? null)) ?? settled[0];
  return submissionKey("approval", command, [artifact.revision, artifact.approvals, prior?.id]);
}
