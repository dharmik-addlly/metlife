import assert from "node:assert/strict";
import test from "node:test";
import { AxiosHeaders } from "axios";
import { canReplayAgentRun } from "../src/app/api/agentRunReplay.js";

const config = {
  method: "post", url: "/systems/project/agent-runs", aiaeAuthEpoch: 1,
  headers: new AxiosHeaders({ "idempotency-key": "same-command" }),
};

test("only an uncertain agent submission may be replayed once in the same session", () => {
  const network = { code: "ERR_NETWORK", config };
  for (const code of ["ERR_NETWORK", "ECONNABORTED", "ETIMEDOUT"]) {
    assert.equal(canReplayAgentRun({ code, config }, 1), true);
  }
  assert.equal(canReplayAgentRun(network, 2), false);
  assert.equal(canReplayAgentRun({ code: "ERR_CANCELED", config }, 1), false);
  for (const invalid of [
    { signal: AbortSignal.abort() }, { aiaeRunReplayed: true }, { withCredentials: false },
    { headers: new AxiosHeaders() }, { headers: new AxiosHeaders({ "Idempotency-Key": "   " }) },
    { headers: new AxiosHeaders({ "Idempotency-Key": "same", Authorization: "test" }) },
    { method: "get" }, { url: "/systems/project/agent-runs/other/cancel" },
    { url: "/auth/login" }, { url: "/systems/project/files" },
  ]) {
    assert.equal(canReplayAgentRun({ ...network, config: { ...config, ...invalid } }, 1), false);
  }
});

test("never replay policy failures, conflicts, server backoff or unknown errors", () => {
  for (const status of [400, 401, 403, 409, 422, 429, 500, 502, 503, 504]) {
    assert.equal(canReplayAgentRun({ config, response: { status } }, 1), [502, 503, 504].includes(status));
  }
  assert.equal(canReplayAgentRun({ config, response: { status: 503, headers: { "retry-after": "2" } } }, 1), false);
  assert.equal(canReplayAgentRun({}, 1), false);
});
