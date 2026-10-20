import { createSessionStore } from "./sessionStore";
import {
  CHANGE_PROGRESS_WEIGHTS,
  changeDefs,
  directoryUsers,
  manualChangeDef,
  systemSettings,
  testScenarios,
  testingRun,
} from "../data/mockData";

/**
 * changeKit — the governed change workspace's data layer.
 *
 * A change starts from an AIAE suggestion in monitoring. Version 1 keeps
 * running while the next version is scoped (a short conversation), built and
 * tested, then signed off through technical and business UAT and released by
 * the Deployment Owner. Everything lives in a session store so it survives
 * moving between the change views, and resets on reload like the rest of the
 * demo state.
 */

/** Statuses where the change is still in flight (one change at a time). */
export const OPEN_STATUSES = [
  "scoping",
  "building",
  "testing",
  "user-check",
  "ready",
];

/** The reference role keys, mapped to our system's approver roles. */
const ROLE_LABEL = {
  businessOwner: "Business Owner",
  compliance: "Business Owner",
  dataOwner: "Data Owner",
  opsOwner: "Operations Owner",
  deploymentOwner: "Deployment Owner",
  uatTech: "Technical UAT Approver",
  uatBiz: "Business UAT Approver",
  prReviewer: "Code Reviewer",
  designReviewer: "Design Reviewer",
};

/** Each system's change list, keyed by system id. */
const changes = createSessionStore(() => []);

/** Free-text definitions started from the "Ask for a change" box. */
const manualDefs = createSessionStore(() => ({}));

/** The suggestion id a change was last started from, so we can mark it. */
const startingRec = createSessionStore(() => null);

/** Build and test run state per change id: which phase and step we are on. */
const runs = createSessionStore(() => ({}));

/** The version each system is running, bumped when a change is released. */
const liveVersions = createSessionStore(() => ({ version: 1 }));

/** Which version monitoring is showing — defaults to the live one. */
const viewingVersions = createSessionStore(() => null);

export const firstId = (value) =>
  Array.isArray(value) ? value[0] : value;

export const personName = (id) => {
  const person = directoryUsers.find((entry) => entry.id === id);

  return person ? person.name : "the approver";
};

/** Approvers live in the system settings; this reads them by role label. */
const approverPersonId = (roleKey) => {
  const role = ROLE_LABEL[roleKey];
  const approvers = systemSettings?.people?.approvers;
  if (!role || !approvers) return null;

  const match = approvers.find((entry) => entry.role === role);

  return match?.personId ?? null;
};

export const approverIds = (system, roles) => {
  const ids = [];
  (roles || []).forEach((roleKey) => {
    const id = approverPersonId(roleKey);
    if (id && !ids.includes(id)) ids.push(id);
  });

  return ids;
};

export const names = (ids) => {
  const list = ids.map(personName);
  if (list.length > 1) {
    return `${list.slice(0, -1).join(", ")} and ${list[list.length - 1]}`;
  }

  return list[0] || "the approver";
};

/** The demo user may act for any reviewer role, so the flow never dead-ends. */
export const canDecide = (system, roles) =>
  approverIds(system, roles).length > 0;

export const scenarioInfo = (system) => {
  const existing = system?.scenarioCount || testScenarios.scenarios.length;

  return {
    existing,
    total: existing + 3,
    ids: [1, 2, 3].map((k) => `SC-${String(existing + k).padStart(2, "0")}`),
  };
};

/** The version a system is actually running — 1 until a change is released. */
export const liveVersionFor = (system) => liveVersions.read(system?.id).version;

/** Every version of a system that monitoring can show, newest first. */
export const versionsFor = (system) => {
  const live = liveVersionFor(system);
  const released = listFor(system).filter(
    (change) => change.status === "released",
  );

  const versions = [];

  for (let version = live; version >= 1; version -= 1) {
    const change = released.find((item) => item.workingVersion === version);

    versions.push({
      version,
      live: version === live,
      changeId: change ? change.id : null,
      title: change ? change.title : null,
    });
  }

  return versions;
};

/** Which version monitoring is currently showing, defaulting to the live one. */
export const viewingVersionFor = (system) =>
  viewingVersions.read(system?.id) ?? liveVersionFor(system);

export const setViewingVersion = (system, version) =>
  viewingVersions.write(system.id, version);

/** Fills the {…} placeholders every definition's text carries. */
export const fill = (system, change, text) => {
  if (!text) return "";

  let out = String(text);

  Object.keys(ROLE_LABEL).forEach((roleKey) => {
    out = out
      .split(`{${roleKey}}`)
      .join(personName(approverPersonId(roleKey)));
  });

  const info = scenarioInfo(system);
  const live = liveVersionFor(system);
  const base = change ? change.baseVersion : live;
  const next = change ? change.workingVersion : live + 1;

  return out
    .split("{v}")
    .join(String(next))
    .split("{base}")
    .join(String(base))
    .split("{existing}")
    .join(String(info.existing))
    .split("{total}")
    .join(String(info.total))
    .split("{newFrom}")
    .join(info.ids[0])
    .split("{newTo}")
    .join(info.ids[2])
    .split("{leads}")
    .join(String(system?.sampleLeads || testingRun.leads))
    .split("{env}")
    .join("India pilot");
};

/** The definition behind a change, or the manual one it was started from. */
export const defFor = (system, recId) => {
  const manual = manualDefs.read(system?.id || "manual");
  if (recId === "MANUAL" && manual) return manual;

  return changeDefs.find((def) => def.recId === recId) || null;
};

export const listFor = (system) => changes.read(system?.id);

export const byId = (system, id) =>
  listFor(system).find((change) => change.id === id) || null;

export const openChange = (system) => {
  const open = listFor(system).filter((change) =>
    OPEN_STATUSES.includes(change.status),
  );

  return open[open.length - 1] || null;
};

export const latest = (system) => {
  const list = listFor(system);

  return list[list.length - 1] || null;
};

export const answeredCount = (def, change) =>
  (def.questions || []).filter((question) => change?.answers?.[question.id])
    .length;

/** The "After" text, adjusted by any answer that changes it (q2 = hold). */
export const afterText = (def, change) => {
  let after = def.diff.after;

  Object.keys(def.diff.afterBy || {}).forEach((questionId) => {
    const answer = change?.answers?.[questionId];
    if (answer && def.diff.afterBy[questionId][answer]) {
      after = def.diff.afterBy[questionId][answer];
    }
  });

  return after;
};

export const scopeApproved = (change) =>
  change?.gates?.scope?.status === "approved";

export const testsPassed = (change) => Boolean(change?.results);

export const signedOff = (change) =>
  ["ready", "released", "rolled-back"].includes(change?.status);

export const review = (change, key) => change?.reviews?.[key] || "not-started";

export const stageDone = (change, key) =>
  ["approved", "passed"].includes(review(change, key));

export const viewFor = (change) => {
  if (!change) return "scope";

  return (
    {
      scoping: "scope",
      building: "build-test",
      testing: "build-test",
      "user-check": "user-check",
      ready: "release",
      released: "release",
      "rolled-back": "release",
    }[change.status] || "scope"
  );
};

const newGate = (key) => ({
  key,
  status: "locked",
  version: 1,
  approvedBy: null,
  role: null,
  approvedAt: null,
});

/** Change progress: Scope 25 · Build & test 35 · User check 25 · Release 15. */
export const progress = (system, change) => {
  const def = change ? defFor(system, change.recId) : null;
  const parts = { scope: 0, buildTest: 0, userCheck: 0, release: 0 };
  const weights = CHANGE_PROGRESS_WEIGHTS;

  if (!change || !def) return { parts, pct: 0 };

  const total = (def.questions || []).length || 1;
  parts.scope = scopeApproved(change)
    ? weights.scope
    : Math.round((answeredCount(def, change) / total) * (weights.scope - 5));

  if (testsPassed(change)) parts.buildTest = weights.buildTest;
  else if (scopeApproved(change)) {
    parts.buildTest = change.status === "testing" ? 20 : 8;
  }

  if (signedOff(change)) parts.userCheck = weights.userCheck;
  else if (change.status === "user-check") {
    const checks = def.userCheck || [];
    const passed = checks.filter(
      (check) => change.userCheck?.[check.id] === "passed",
    ).length;
    parts.userCheck = Math.round(
      (passed / Math.max(1, checks.length)) * (weights.userCheck - 5),
    );
  }

  if (["released", "rolled-back"].includes(change.status)) {
    parts.release = weights.release;
  }

  const pct =
    parts.scope + parts.buildTest + parts.userCheck + parts.release;

  return { parts, pct };
};

/** Starts a change from a suggestion, or returns the one already open. */
export const startChange = (system, recId) => {
  const open = openChange(system);
  if (open) return open;

  const def = defFor(system, recId) || changeDefs[0];
  if (!def) return null;

  const live = liveVersionFor(system);
  const list = listFor(system);
  const maxVersion = list.reduce(
    (max, change) => Math.max(max, change.workingVersion),
    live,
  );

  const change = {
    id: `CHG-${String(list.length + 1).padStart(2, "0")}`,
    recId: def.recId,
    origin: { type: "suggestion", recId: def.recId },
    title: def.title,
    approverRoles: (def.approverRoles || ["businessOwner"]).slice(),
    baseVersion: live,
    workingVersion: maxVersion + 1,
    status: "scoping",
    createdAt: Date.now(),
    updatedAt: Date.now(),
    answers: {},
    answerAt: {},
    thread: [],
    userCheck: {},
    results: null,
    reviews: {
      design: "not-started",
      code: "not-started",
      uatTech: "not-started",
      uatBiz: "not-started",
    },
    gates: {
      scope: { ...newGate("scope"), status: "not-ready" },
      release: newGate("release"),
    },
  };

  startingRec.write(system.id, def.recId);
  changes.write(system.id, (current) => [...current, change]);

  return change;
};

/** Starts a change from free text ("Ask for a change"). */
export const startManualChange = (system, summary) => {
  const open = openChange(system);
  if (open) return open;

  manualDefs.write(system.id, manualChangeDef(summary));

  return startChange(system, "MANUAL");
};

const patchChange = (system, changeId, patch) =>
  changes.write(system.id, (list) =>
    list.map((change) =>
      change.id === changeId
        ? { ...change, ...patch, updatedAt: Date.now() }
        : change,
    ),
  );

export const answerQuestion = (system, changeId, questionId, value) =>
  patchChange(system, changeId, {
    answers: { ...(byId(system, changeId)?.answers || {}), [questionId]: value },
    answerAt: { ...(byId(system, changeId)?.answerAt || {}), [questionId]: Date.now() },
  });

/** Records the scope decision and moves the change into build. */
export const approveScope = (system, changeId) => {
  const change = byId(system, changeId);
  if (!change) return;

  const roles = change.approverRoles || ["businessOwner"];
  const ids = approverIds(system, roles);

  patchChange(system, changeId, {
    status: "building",
    approvalPending: false,
    reviews: { ...change.reviews, design: "approved" },
    gates: {
      ...change.gates,
      scope: {
        ...change.gates.scope,
        status: "approved",
        approvedBy: ids[0] || null,
        role: roles[0],
        approvedAt: Date.now(),
        version: change.workingVersion,
      },
    },
  });
};

/** Sends the scope to the named approvers instead of approving it here. */
export const sendScopeForApproval = (system, changeId) => {
  const change = byId(system, changeId);
  if (!change) return;

  patchChange(system, changeId, {
    approvalPending: true,
    gates: {
      ...change.gates,
      scope: { ...change.gates.scope, status: "awaiting" },
    },
  });
};

export const approveDesign = (system, changeId) => {
  const change = byId(system, changeId);
  if (!change) return;

  patchChange(system, changeId, {
    status: "building",
    reviews: { ...change.reviews, design: "approved" },
  });
};

export const sendDesignForApproval = (system, changeId) => {
  const change = byId(system, changeId);
  if (!change) return;

  patchChange(system, changeId, {
    reviews: { ...change.reviews, design: "awaiting" },
  });
};

/** Records the automated test results once build and test finish. */
export const recordResults = (system, changeId) => {
  const change = byId(system, changeId);
  if (!change) return;

  const info = scenarioInfo(system);

  patchChange(system, changeId, {
    status: "user-check",
    results: {
      passed: info.total,
      total: info.total,
      existing: info.existing,
      added: 3,
      at: Date.now(),
    },
    reviews: { ...change.reviews, code: "ready" },
    userCheck: Object.fromEntries(
      (defFor(system, change.recId)?.userCheck || []).map((check) => [
        check.id,
        change.userCheck?.[check.id] || "todo",
      ]),
    ),
  });
};

export const sendForCodeReview = (system, changeId) => {
  const change = byId(system, changeId);
  if (!change) return;

  patchChange(system, changeId, {
    reviews: { ...change.reviews, code: "awaiting" },
  });
};

export const approveCode = (system, changeId) => {
  const change = byId(system, changeId);
  if (!change) return;

  patchChange(system, changeId, {
    reviews: { ...change.reviews, code: "approved" },
  });
};

export const sendUatRequests = (system, changeId) => {
  const change = byId(system, changeId);
  if (!change) return;

  const def = defFor(system, change.recId);
  const userCheck = { ...change.userCheck };
  (def?.userCheck || []).forEach((check) => {
    if (userCheck[check.id] !== "passed") userCheck[check.id] = "awaiting";
  });

  patchChange(system, changeId, {
    userCheck,
    reviews: {
      ...change.reviews,
      uatTech: stageDone(change, "uatTech") ? "passed" : "awaiting",
      uatBiz: stageDone(change, "uatBiz") ? "passed" : "awaiting",
    },
  });
};

export const recordUatPass = (system, changeId, checkId, role) => {
  const change = byId(system, changeId);
  if (!change) return;

  patchChange(system, changeId, {
    userCheck: { ...change.userCheck, [checkId]: "passed" },
    reviews: { ...change.reviews, [role]: "passed" },
  });
};

export const signOff = (system, changeId) => {
  const change = byId(system, changeId);
  if (!change) return;

  patchChange(system, changeId, {
    status: "ready",
    signedOffAt: Date.now(),
    signedOffBy: approverIds(system, ["businessOwner"])[0] || null,
    gates: {
      ...change.gates,
      release: { ...change.gates.release, status: "ready" },
    },
  });
};

export const requestRelease = (system, changeId) => {
  const change = byId(system, changeId);
  if (!change) return;

  patchChange(system, changeId, {
    gates: {
      ...change.gates,
      release: { ...change.gates.release, status: "awaiting" },
    },
  });
};

export const releaseChange = (system, changeId) => {
  const change = byId(system, changeId);
  if (!change) return;

  const by = approverIds(system, ["deploymentOwner"])[0] || null;

  patchChange(system, changeId, {
    status: "released",
    releasedAt: Date.now(),
    gates: {
      ...change.gates,
      release: {
        ...change.gates.release,
        status: "approved",
        approvedBy: by,
        approvedAt: Date.now(),
        version: change.workingVersion,
      },
    },
  });

  liveVersions.write(system.id, { version: change.workingVersion });
  viewingVersions.write(system.id, null);
};

export const rollback = (system, changeId) => {
  const change = byId(system, changeId);
  if (!change) return;

  patchChange(system, changeId, {
    status: "rolled-back",
    rolledBackAt: Date.now(),
  });
};

/** The suggestion a change came from, so the suggestion can show its state. */
export const startedRec = (system) => {
  const value = startingRec.read(system?.id);
  const change = openChange(system) || latest(system);

  return change ? change.recId : value;
};

/** Answering a scope question from a chip in the conversation panel. */
export const answerScope = (system, changeId, questionId, value) =>
  answerQuestion(system, changeId, questionId, value);

/** Typed text answers the next open scope question, or becomes a chat bubble. */
export const sendScopeMessage = (system, changeId, text) => {
  const change = byId(system, changeId);
  if (!change) return false;

  const def = defFor(system, change.recId);
  const question = (def.questions || []).find(
    (candidate) => !change.answers?.[candidate.id],
  );

  if (question) {
    answerQuestion(system, changeId, question.id, text);
    return true;
  }

  changes.write(system.id, (list) =>
    list.map((item) =>
      item.id === changeId
        ? {
          ...item,
          thread: [
            ...(item.thread || []),
            { id: `m-${(item.thread || []).length}-u`, role: "user", text },
            {
              id: `m-${(item.thread || []).length}-a`,
              role: "assistant",
              text: "Noted. The scope is ready to approve whenever you are.",
            },
          ],
          updatedAt: Date.now(),
        }
        : item,
    ),
  );

  return true;
};

const EMPTY_RUN = {
  phase: "idle",
  step: 0,
  buildDone: false,
  testDone: false,
};

export const runFor = (systemId, changeId) =>
  runs.read(systemId)[changeId] || EMPTY_RUN;

/** Marks the build phase started (called once when Build & test opens). */
export const startRun = (systemId, changeId) =>
  runs.write(systemId, (current) => ({
    ...current,
    [changeId]: { ...EMPTY_RUN, phase: "building", step: 0 },
  }));

/** Steps the build/test animation on; records results when testing finishes. */
export const advanceRun = (systemId, changeId, buildSteps, testSteps, system) => {
  const run = runFor(systemId, changeId);

  runs.write(systemId, (current) => {
    const next = { ...run };

    if (!next.buildDone) {
      next.step += 1;
      if (next.step >= buildSteps) {
        next.buildDone = true;
        next.step = 0;
        next.phase = "testing";
      }
    } else if (!next.testDone) {
      next.step += 1;
      if (next.step >= testSteps) {
        next.testDone = true;
        next.phase = "done";
      }
    }

    return { ...current, [changeId]: next };
  });

  const after = runFor(systemId, changeId);
  if (after.testDone) {
    const change = byId(system, changeId);
    if (change && !change.results) recordResults(system, changeId);
  }
};

export const useChanges = (systemId) => changes.use(systemId);
export const useChangeRun = (systemId) => runs.use(systemId);
export const useLiveVersion = (systemId) => liveVersions.use(systemId);
export const useViewingVersion = (systemId) => viewingVersions.use(systemId);

/** How much of the Change module is done, for the sidebar stage line. */
export const changeStagePercent = (system) => {
  const change = openChange(system) || latest(system);
  if (!change) return 0;

  return progress(system, change).pct;
};
