import assert from "node:assert/strict";
import test from "node:test";
import { setImmediate } from "node:timers/promises";
import {
  feedbackEpoch, installWorkflowFeedback, setFeedbackAccount, subscribeFeedback,
} from "../src/features/notifications/workflowFeedback.js";

test("a previous account's late poll cannot clear a new stop confirmation", async (t) => {
  const previous = Promise.withResolvers();
  const polling = Promise.withResolvers();
  const current = Promise.withResolvers();
  let onResponse, readingFirst = true;
  const client = { interceptors: {
    request: { use() {} },
    response: { use(fn) { onResponse = fn; } },
  } };
  installWorkflowFeedback(client, async () => {
    if (!readingFirst) {
      current.resolve();
      return { status: "cancelled" };
    }
    readingFirst = false;
    polling.resolve();
    return previous.promise;
  });
  const replies = [];
  const unsubscribe = subscribeFeedback(message => replies.push(message.title));
  t.after(() => { unsubscribe(); setFeedbackAccount(null); });
  const stop = () => onResponse({
    config: { url: "/systems/project/agent-runs/same-run/cancel", method: "post", feedbackEpoch: feedbackEpoch() },
    data: { id: "same-run" },
  });
  setFeedbackAccount("first");
  stop();
  await polling.promise;
  setFeedbackAccount("second");
  stop();
  previous.resolve({ status: "cancelled" });
  await current.promise;
  await setImmediate();
  assert.deepEqual(replies, ["Stop requested", "Stop requested", "Run stopped"]);
});
