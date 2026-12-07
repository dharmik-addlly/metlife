import assert from "node:assert/strict";
import test from "node:test";
import { createUuid } from "../src/util/createUuid.js";

test("creates a v4 UUID with only getRandomValues available", ({ mock }) => {
  mock.getter(globalThis, "crypto", () => ({
    getRandomValues: (bytes) => bytes.fill(0xff),
  }));

  assert.equal(createUuid(), "ffffffff-ffff-4fff-bfff-ffffffffffff");
});
