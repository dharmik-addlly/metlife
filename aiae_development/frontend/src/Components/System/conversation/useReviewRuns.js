import { useCallback, useState } from "react";
import { createUuid } from "../../../util/createUuid.js";
import { getErrorMessage } from "../../../features/auth/authUtils.js";
import { composeReviewBatch, composeReviewReply } from "../Lifecycle/Shared/reviewNoteAnswers.js";
import { reviewNoteContext } from "../Lifecycle/Requirements/requirementNotes.js";

function forArtifact(job, artifact) {
  return job.artifactId === artifact?.artifact_id && job.revision === artifact.revision
    && job.draft === Boolean(artifact.draft);
}

function suggestionRequest(note) {
  return composeReviewReply(reviewNoteContext([note]), "Suggest one answer to this question.");
}

// A completed suggestion can arrive while the panel is closed. Match the
// original request and its linked reply before offering it as a draft.
export function savedSuggestions(artifact, groups = [], messages, jobs) {
  if (artifact?.kind !== "context_package" || !messages?.length) return [];
  const requests = new Map();
  const replies = new Map();
  for (const message of messages) {
    if (message.sender_type === "user") requests.set(message.body, message);
    if (message.sender_type === "agent" && message.reply_to_message_id) {
      replies.set(message.reply_to_message_id, message);
    }
  }
  const suggestions = [];
  for (const note of groups.flatMap((group) => group.notes)) {
    if (note.answer) continue;
    const request = suggestionRequest({ ...note, artifactTitle: artifact.title, revision: artifact.revision });
    const sent = requests.get(request);
    const reply = sent && replies.get(sent.id);
    if (!reply) continue;
    const local = jobs.findLast((job) => job.intent === "suggest" && job.noteIds[0] === note.id);
    // A retry in another session can supersede an earlier error in this panel.
    // Keep pending requests and errors from attempts newer than the saved reply.
    if (local && (!local.error || !(Date.parse(sent.created_at) > Date.parse(local.createdAt)))) continue;
    suggestions.push({ key: reply.id, intent: "suggest", noteIds: [note.id], body: reply.body });
  }
  return suggestions;
}

function reviewOutcome(job, run, turns, messageId, replyId) {
  if (run.status !== "completed") {
    return { error: run.status === "cancelled" ? "Request stopped." : run.current_message || "The request could not finish. Try again." };
  }
  const sentId = messageId ?? turns.findLast((turn) =>
    turn.sender_type === "user" && turn.body === job.bodySent)?.id;
  const response = turns.find((turn) => turn.sender_type === "agent" &&
    ((replyId && turn.id === replyId) || (sentId && turn.reply_to_message_id === sentId)));
  const body = response?.body;
  if (!body) return { error: "Could not verify the result. Check Chat before submitting again." };
  if (job.intent === "suggest") return { body };
  if (!/^Answers? saved\./.test(body)) return { error: body };
  return { body, saved: true, changeRunId: response.change_run_id, requirement: response.requirement_change };
}

// Submit immediately to the durable conversation queue. Follow one stream at a
// time, in click order, even when the HTTP acknowledgements arrive out of order.
export function useReviewRuns(artifact) {
  const [jobs, setJobs] = useState([]);
  const active = jobs.find((job) => job.pending);
  const scoped = jobs.filter((job) => forArtifact(job, artifact));
  const update = useCallback((key, values) => {
    setJobs((current) => current.map((job) => {
      if (job.key !== key) return job;
      const updated = { ...job, ...values };
      if (!updated.pending) delete updated.bodySent;
      return updated;
    }));
  }, []);
  const finish = useCallback((job, run, turns, messageId, replyId) => {
    update(job.key, { pending: false, ...reviewOutcome(job, run, turns, messageId, replyId) });
  }, [update]);

  async function submit(entries, intent, startChat) {
    const [{ note }] = entries;
    const noteIds = entries.map((item) => item.note.id);
    const items = entries.map(({ note: item, text }) => intent === "suggest"
      ? suggestionRequest(item)
      : composeReviewReply(reviewNoteContext([item]), text.trim()));
    const key = createUuid();
    const bodySent = composeReviewBatch(items);
    const job = {
      key, noteIds, intent, bodySent, pending: true,
      artifactId: note.artifactId, draft: note.draft, revision: note.revision,
    };
    setJobs((current) => [
      // Keep the latest confirmed save visible while an update is pending.
      // Falling back to an older receipt would clear unrelated drafts again.
      ...current.filter((prev) => prev.pending || !forArtifact(prev, artifact) ||
        prev.intent !== intent || prev.saved || !prev.noteIds.some((id) => noteIds.includes(id))),
      job,
    ]);
    if (items.some((item) => item.length > 10000)) {
      update(key, { pending: false, error: "Use a shorter answer." });
      return;
    }
    try {
      const run = await startChat(bodySent, intent, note.draft ? undefined : note.artifactId, artifact.kind);
      update(key, { runId: run.id, createdAt: run.created_at });
    } catch (err) {
      update(key, { pending: false, error: getErrorMessage(err, "Could not send this request. Try again.") });
    }
  }
  return { active, scoped, submit, finish, clear: () => setJobs([]) };
}
