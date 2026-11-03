import { createSessionStore } from "../../../util/sessionStore";

/**
 * What MetLife has reported after handoff, per system, and the corrections it
 * leads to. AIAE records these; it does not decide any of them. Kept outside
 * the views so the sidebar, the handoff package and Boards read the same state.
 * Nothing is written to storage.
 */
export const metlifeProgress = createSessionStore(() => ({
  records: {},
  pr: { decision: null, reference: "", reason: "" },
  defects: [],
  uat: { results: {}, limitations: "", accepted: false },
  corrections: [],
}));

/** The steps of a correction, in order. A finished correction is past the last. */
export const CORRECTION_STEPS = [
  { id: "scope", label: "Correction scope" },
  { id: "fix", label: "Fix on feature branch" },
  { id: "recheck", label: "Development re-check" },
  { id: "candidate", label: "Updated candidate and PR" },
  { id: "retest", label: "MetLife retest status" },
];

export const recordOf = (state, id) => ({
  ticket: "",
  owner: "",
  status: "Not started",
  evidence: "",
  ...state.records[id],
});

export const setRecord = (systemId, id, patch) =>
  metlifeProgress.write(systemId, (current) => ({
    ...current,
    records: { ...current.records, [id]: { ...recordOf(current, id), ...patch } },
  }));

export const addDefect = (systemId, defect) =>
  metlifeProgress.write(systemId, (current) => ({
    ...current,
    defects: [
      ...current.defects,
      { id: `DF-${current.defects.length + 1}`, correctionId: null, ...defect },
    ],
  }));

/** An applicable POC correction is the only thing that sends AIAE back to Build. */
export const startCorrection = (systemId, defectId) =>
  metlifeProgress.write(systemId, (current) => {
    const id = `C-${current.corrections.length + 1}`;

    return {
      ...current,
      defects: current.defects.map((defect) =>
        defect.id === defectId ? { ...defect, correctionId: id } : defect,
      ),
      corrections: [
        ...current.corrections,
        { id, defectId, step: 0, scope: "", branch: `feature/correction-${current.corrections.length + 1}`, checks: false, merged: false, rechecked: false, version: null, commit: null, retest: "Not requested" },
      ],
    };
  });

export const updateCorrection = (systemId, id, patch) =>
  metlifeProgress.write(systemId, (current) => ({
    ...current,
    corrections: current.corrections.map((item) =>
      item.id === id ? { ...item, ...patch } : item,
    ),
  }));

/** Corrections still in progress. */
export const openCorrections = (state) =>
  state.corrections.filter((item) => item.step < CORRECTION_STEPS.length);
