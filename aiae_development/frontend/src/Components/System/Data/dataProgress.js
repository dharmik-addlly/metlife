import { dataSources } from "../../../data/mockData";
import { createSessionStore } from "../../../util/sessionStore";

/**
 * The systems AIAE walks in with already confirmed, so the stage starts part
 * signed off rather than blank.
 */
const confirmedUpFront = dataSources.sources
  .filter((source) => source.confirmed)
  .map((source) => source.id);

/**
 * The Data stage's progress, kept where the rail can read it.
 *
 * Each of the four steps is signed off separately, so the stage between them is
 * real: half approved is half of the stage. All four live outside the views so
 * moving between them does not lose the sign-off. Nothing is written to
 * storage.
 */
export const sourcesProgress = createSessionStore(() => ({
  confirmed: [...confirmedUpFront],
  added: [],
  /** Field sheets accepted for a source, by source id. */
  sheets: {},
  approved: false,
}));



export const mappingProgress = createSessionStore(() => ({
  approved: false,
  /** Conflict mappings the user settled. */
  resolved: [],
  /** The precedence chosen for the consent conflict, if any. */
  resolution: null,
}));

export const flowProgress = createSessionStore(() => ({ approved: false }));

/** The data model, and the protection items confirmed against it. */
export const modelProgress = createSessionStore(() => ({
  approved: false,
  protection: [],
}));

/** The synthetic dataset and mock contracts, accepted by two named owners. */
export const syntheticProgress = createSessionStore(() => ({
  signoffs: [],
  accepted: false,
}));

/** How much of the Data stage is done, as a share of the whole stage. */
export const dataStagePercent = (systemId) => {
  const sources = sourcesProgress.read(systemId);
  const sourceCount =
    sources.added.length + dataSources.sources.length;
  const sourcePercent = sourceCount
    ? Math.round((sources.confirmed.length / sourceCount) * 100)
    : 0;

  const mapping = mappingProgress.read(systemId);
  const flow = flowProgress.read(systemId);
  const model = modelProgress.read(systemId);
  const synthetic = syntheticProgress.read(systemId);

  return Math.round(
    (sourcePercent +
      (mapping.approved ? 100 : 0) +
      (flow.approved ? 100 : 0) +
      (model.approved ? 100 : 0) +
      (synthetic.accepted ? 100 : 0)) /
      5,
  );
};
