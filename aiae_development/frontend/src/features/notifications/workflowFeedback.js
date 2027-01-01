import { sourceEvidenceFailure } from "../../Components/System/Lifecycle/Shared/state/runProgress.js";
import { waitForRun } from "../../Components/System/Lifecycle/Shared/state/streamHealth.js";
import { unwrapApi as unwrap } from "../auth/authUtils.js";
import { savedChoiceText } from "../../Components/System/Lifecycle/Requirements/clarificationFields.js";

// Feedback belongs to the initiating account, never to background query refreshes.
const listeners = new Set();
let account;
let epoch = 0;
const tracked = new Map();
export function setFeedbackAccount(value) {
  if (account === value) return;
  account = value;
  epoch += 1;
  for (const { controller } of tracked.values()) controller.abort();
  tracked.clear();
  if (typeof window !== "undefined") window.dispatchEvent(new Event("aiae:feedback-reset"));
}
export const feedbackEpoch = () => epoch;
export function subscribeFeedback(listener) { listeners.add(listener); return () => listeners.delete(listener); }
export function publishFeedback(message, requestEpoch = epoch) {
  if (!account || requestEpoch !== epoch) return;
  for (const listener of listeners) listener(message);
}
function workflowChanged() {
  if (typeof window !== "undefined") window.dispatchEvent(new Event("aiae:workflow-changed"));
}
const body = (config) => {
  try { return typeof config.data === "string" ? JSON.parse(config.data) : config.data ?? {}; }
  catch { return {}; }
};
const success = (title, level = "success") => ({ title, level, category: "Project" });

// Settings and people already own their feedback locally; do not duplicate it.
function mutationFeedback(config, data) {
  const path = config.url?.split(/[?#]/)[0] ?? "";
  const method = config.method?.toUpperCase();
  if (!method || ["GET", "HEAD", "OPTIONS"].includes(method) || config.toastContext === false) return null;
  if (/\/github\/pat$/.test(path)) return success(config.toastContext?.title || "Repository connected");
  if (/\/build\/decisions$/.test(path)) return success("Decision answer saved");
  if (/\/artifacts\/[^/]+\/change-requests$/.test(path)) return success("Change request submitted");
  if (/\/working-draft\/items\/[^/]+$/.test(path)) return success("Working draft saved");
  if (/\/working-draft\/submit$/.test(path)) return success("Working draft submitted for processing", "info");
  if (/\/test-cases\/[^/]+\/items\/[^/]+$/.test(path)) return success(method === "DELETE" ? "Test case removed from the new revision" : "Test case updated. A new section revision needs review.");
  if (/\/implementation-plans\/[^/]+\/tasks\/[^/]+$/.test(path)) return success("Implementation task updated");
  if (/\/reopen$/.test(path)) return success("Section reopened for review", "warning");
  if (/\/prepare-uat$/.test(path)) return success("Business UAT sheet prepared");
  if (/\/deliver(?:y)?$/.test(path)) {
    const receipt = unwrap(data);
    return receipt?.status === "merged" ? success("Delivered to development") : success("Delivery needs attention. Review the delivery details.", "warning");
  }
  if (/\/agent-runs\/[^/]+\/cancel$/.test(path)) return { ...success("Stop requested", "info"), key: `run:${unwrap(data)?.id}` };
  return null;
}

const reviewKinds = {
  decide_context_package: ["context_package", "Context review"],
  decide_requirements: ["requirement_baseline", "Business requirements"],
  decide_architecture: ["architecture_design", "Architecture"],
  decide_test_cases: ["test_case_baseline", "Test cases"],
  decide_prototype: ["html_prototype", "Interactive prototype"],
  decide_synthetic_data: ["synthetic_dataset", "Synthetic test data"],
  decide_planning: ["implementation_plan", "Implementation plan"],
  decide_build: ["build_candidate", "Code build"],
  decide_final_tests: ["final_test_report", "Application testing"],
};
const dataKinds = {
  mapping: ["data_mapping_feasibility", "Field mapping"],
  flow: ["data_flow_design", "Data flow"],
  model: ["entity_relationship_design", "ER diagram"],
};
async function conversationMessages(client, url, options, answers) {
  const pageAt = async (offset) => unwrap((await client.get(url, {
    ...options, params: { message_limit: 100, message_offset: offset },
  })).data).messages;
  const first = await pageAt(0);
  if (!first?.items?.length || first.items.length >= first.total) return first?.items ?? [];
  // Backend pages are ascending. Read the newest answers first and stop once
  // every question has a response. Verify sender, timestamp and text below.
  const missing = new Set(answers?.map(answer => answer.question_id));
  const pages = [];
  for (let offset = Math.floor((first.total - 1) / 100) * 100; offset > 0 && missing.size; offset -= 100) {
    const page = await pageAt(offset);
    for (const message of page.items) {
      if (message.sender_type === "user") missing.delete(message.reply_to_message_id);
    }
    pages.push(page.items);
  }
  return first.items.concat(...pages.reverse());
}
function canSlowPoll(confirmed, deciding, answering) {
  return confirmed || !(deciding || answering);
}

async function readProgress(readQuery, systemId, runId, checkApproval, signal) {
  const lifecycle = checkApproval ? await readQuery("getLifecycle", systemId) : null;
  if (signal.aborted) throw signal.reason;
  const run = lifecycle?.runs?.find(item => item.id === runId)
    ?? await readQuery("getAgentRun", { systemId, runId });
  return { lifecycle, run };
}

async function savedApprovals(readQuery, lifecycle, command, systemId, kind) {
  const artifactId = command.artifact_id ?? command.package_artifact_id;
  const current = Object.values(lifecycle.artifacts ?? {}).find(item => item.artifact_id === artifactId);
  if (current || !kind) return current?.approvals ?? [];
  const versions = await readQuery("getReviewVersions", { systemId, kind });
  return versions.find(item => item.artifact_id === artifactId)?.approvals ?? [];
}

// The poll and its stop request belong to a single account and run.
function trackRun(runId, stopping) {
  const existing = tracked.get(runId);
  if (existing) {
    if (stopping) existing.stopping = true;
    return null;
  }
  const tracker = { controller: new AbortController(), stopping };
  tracked.set(runId, tracker);
  return tracker;
}

async function followRun(client, config, submission, readQuery) {
  const command = body(config);
  const runId = submission?.id;
  const systemBase = config.url.split("/agent-runs")[0];
  const systemId = systemBase.split("/").at(-1);
  const deciding = ["approve", "request_changes"].includes(command.decision);
  const approving = command.decision === "approve";
  const answering = command.action === "submit_answers";
  const stopping = /\/cancel$/.test(config.url);
  const intentional = config.toastContext?.intentional;
  const [kind, section] = (command.action === "decide_data_design" ? dataKinds[command.step] : reviewKinds[command.action]) ?? [];
  if (!runId || !(deciding || answering || stopping || intentional)) return;
  const tracker = trackRun(runId, stopping);
  if (!tracker) return;
  const { controller } = tracker;
  const ownEpoch = config.feedbackEpoch;
  const options = { signal: controller.signal, toastContext: false };
  let confirmed = false;
  let acknowledged = false;
  const key = `run:${runId}`;
  try {
    // Let the submitting mutation invalidate its tags first, then join the same request.
    await new Promise(resolve => setTimeout(resolve, 0));
    for (let attempt = 0; attempt < 1200 && !controller.signal.aborted; attempt += 1) {
      const { run, lifecycle } = await readProgress(readQuery, systemId, runId, !confirmed && deciding, controller.signal);
      if (controller.signal.aborted) break;
      if (lifecycle) {
        // Check the committed approval even when a later generation step fails.
        const approvals = await savedApprovals(readQuery, lifecycle, command, systemId, kind);
        if (controller.signal.aborted) break;
        if (approvals.some((item) => item.status === (approving ? "approved" : "changes_requested") && item.approver_id === account)) {
          confirmed = true;
          publishFeedback(success(!approving ? "Change request submitted" : approvals.every((item) => item.status === "approved") ? `${config.toastContext?.section || section || "Section"} approved` : "Your approval was recorded; another approval is still required."), ownEpoch);
          workflowChanged();
        }
      }
      if (!confirmed && answering && command.conversation_id) {
        const messages = await conversationMessages(client, `${systemBase}/conversations/${command.conversation_id}`, options, command.answers);
        controller.signal.throwIfAborted();
        const latestAnswers = new Map();
        for (const message of messages) {
          if (message.sender_type === "user" && message.reply_to_message_id) {
            latestAnswers.set(message.reply_to_message_id, message);
          }
        }
        if (command.answers?.length && command.answers.every((answer) => {
          const message = latestAnswers.get(answer.question_id);
          const expected = answer.not_sure ? "Not sure" : answer.custom_answer?.trim()
            ?? (answer.selected_answers?.length ? savedChoiceText(answer.selected_answers, answer.selection_condition) : "Answer provided in attached document.");
          return message?.sender_id === account && message.body.trim() === expected &&
            (!run.created_at || Date.parse(message.created_at) >= Date.parse(run.created_at));
        })) {
          confirmed = true;
          publishFeedback({ ...success("Answers saved"), key }, ownEpoch);
          workflowChanged();
        }
      }
      if (["completed", "failed", "cancelled", "waiting_human"].includes(run.status)) {
        if (run.status === "cancelled" && tracker.stopping) publishFeedback({ ...success("Run stopped", "info"), key }, ownEpoch);
        else if (run.status === "failed") {
          const detail = sourceEvidenceFailure(run);
          publishFeedback({
            ...(confirmed ? {} : { key }), level: "error", category: "Workflow",
            title: confirmed ? "Your change was saved, but the next workflow step needs attention."
              : detail ? "Source review paused" : "The requested action could not finish. Review the section and try again.",
            ...(detail ? { detail } : {}),
          }, ownEpoch);
        }
        else if (!confirmed && (deciding || answering)) {
          // Do not claim success without the saved business record.
          publishFeedback(success("Processing finished. Check the section for the saved result.", "info"), ownEpoch);
        }
        workflowChanged();
        break;
      }
      if (answering && !confirmed && !acknowledged) {
        acknowledged = true;
        publishFeedback({ ...success("Answers submitted. Processing your update.", "info"), key }, ownEpoch);
      }
      await waitForRun(controller.signal, runId, canSlowPoll(confirmed, deciding, answering));
    }
  } catch {
    // A polling failure is not proof that the action failed; inline queries and
    // persistent notifications retain recovery and can be refreshed normally.
  } finally {
    if (tracked.get(runId) === tracker) tracked.delete(runId);
  }
}

export function installWorkflowFeedback(client, readQuery) {
  client.interceptors.request.use((config) => {
    config.feedbackEpoch ??= epoch;
    return config;
  });
  client.interceptors.response.use((response) => {
    const config = response.config;
    if (config.feedbackHandled) return response;
    config.feedbackHandled = true;
    if (config.feedbackEpoch !== epoch) return response;
    const message = mutationFeedback(config, response.data);
    if (message) publishFeedback(message, config.feedbackEpoch);
    if (/\/agent-runs(?:\/[^/]+\/cancel)?$/.test(config.url) && config.toastContext !== false) {
      const command = body(config);
      if (config.toastContext?.intentional && !command.decision && command.action !== "submit_answers") publishFeedback({ ...success("Request queued", "info"), key: `run:${unwrap(response.data)?.id}` }, config.feedbackEpoch);
      void followRun(client, config, unwrap(response.data), readQuery);
    }
    return response;
  }, (error) => {
    const config = error.config;
    if (config && !config.feedbackHandled && config.feedbackEpoch === epoch && !error.__CANCEL__ && (mutationFeedback(config) || config.responseType === "blob" || (/\/systems\/[^/]+$/.test(config.url) && /^(patch|delete)$/i.test(config.method)) || config.toastContext?.intentional || ["approve", "request_changes"].includes(body(config).decision) || body(config).action === "submit_answers")) {
      config.feedbackHandled = true;
      const status = error.response?.status;
      publishFeedback({ category: "Project", level: [403, 409].includes(status) ? "warning" : "error", title: status === 403 ? "You no longer have permission for this action." : status === 409 ? "This section changed. Reload before continuing." : config.responseType === "blob" ? "Could not retrieve this file. Try again." : "Could not save this action. Review the details and try again." }, config.feedbackEpoch);
    }
    return Promise.reject(error);
  });
}
