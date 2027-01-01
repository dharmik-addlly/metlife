import assert from "node:assert/strict";
import test from "node:test";
import { connectedRun, runInterval, setStreamHealth, signalRunUpdate, streamInterval, waitForRun } from "../../src/Components/System/Lifecycle/Shared/state/streamHealth.js";

test("only live runs can reduce background polling", () => {
  const first = {}, next = {};
  setStreamHealth("one", "a", first, true);
  setStreamHealth("one", "b", next, true);
  setStreamHealth("one", "a", first, false);
  assert.equal(connectedRun("one"), "b");
  assert.equal(connectedRun("two"), null);
  assert.equal(runInterval("b", { id: "a" }, 1800), 1800);
  assert.equal(streamInterval([{ id: "b" }], "b", 2000), 10000);
  assert.equal(streamInterval([{ id: "a" }, { id: "b" }], "b", 2000), 2000);
  assert.equal(streamInterval([], "b", 2000), 0);
  setStreamHealth("one", "b", next, false);
  assert.equal(connectedRun("one"), null);
});

test("disconnect and logout wake feedback without waiting for polling", { timeout: 500 }, async () => {
  const source = {}, controller = new AbortController();
  setStreamHealth("project", "run", source, true);
  const pending = waitForRun(controller.signal, "run", true);
  setStreamHealth("project", "run", source, false);
  await pending;
  const aborted = waitForRun(controller.signal, "run", false);
  controller.abort();
  await aborted;
});

test("only a milestone for the tracked run wakes live decision feedback", { timeout: 500 }, async () => {
  const source = {}, controller = new AbortController();
  let woke = false;
  const pending = waitForRun(controller.signal, "approval", false).then(() => { woke = true; });
  setStreamHealth("project", "approval", source, true);
  signalRunUpdate("other");
  await Promise.resolve();
  assert.equal(woke, false);
  signalRunUpdate("approval");
  await pending;
  assert.equal(connectedRun("project"), "approval");
  setStreamHealth("project", "approval", source, false);
});

test("a replacement stream wakes the displaced run even before the old stream closes", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const first = {}, next = {}, controller = new AbortController();
  t.after(() => { controller.abort(); setStreamHealth("project", "second", next, false); });
  setStreamHealth("project", "first", first, true);
  let woke = false;
  const pending = waitForRun(controller.signal, "first", true).then(() => { woke = true; });
  setStreamHealth("project", "second", next, true);
  await Promise.resolve();
  assert.equal(woke, true);
  await pending;
});
