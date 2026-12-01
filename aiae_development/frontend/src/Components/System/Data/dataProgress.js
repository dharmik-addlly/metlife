import { dataSources } from "../../../data/mockData.js";
import { createSessionStore } from "../../../util/sessionStore.js";
import { lifecycleModules } from "../../../util/Common.js";

/**
 * The Data stage's progress, kept where the rail can read it.
 *
 * Each of the four steps is signed off separately, so the stage between them is
 * real: half approved is half of the stage. All four live outside the views so
 * moving between them does not lose the sign-off. Nothing is written to
 * storage.
 */
export const sourcesProgress = createSessionStore(() => ({
  added: [],
  /** Field sheets accepted for a source, by source id. */
  sheets: {},
  /** Owner and access set by a person, by source id. They override what AIAE found. */
  owners: {},
  access: {},
  /** Sources included in mapping. Null means the default: all of them. */
  selected: null,
  /** True once the sources are handed on to Field mapping, which locks them. */
  approved: false,
}));

/** How a source can be used, as the page words it. */
export const ACCESS_OPTIONS = [
  { id: "documented", label: "Schema documented", note: "AIAE reads the schema only" },
  { id: "sample", label: "Synthetic sample permitted", note: "A synthetic sample may be used" },
  { id: "unconfirmed", label: "Not confirmed", note: "Nobody has confirmed access yet" },
];

/** The systems as they stand: what AIAE found, plus what a person added or set. */
export const resolveSources = (state) => {
  const sheets = state.sheets ?? {};

  return [...dataSources.sources, ...state.added].map((source) => {
    const sheet = sheets[source.id];
    const merged = {
      ...source,
      owner: state.owners?.[source.id] ?? source.owner,
      access: state.access?.[source.id] ?? source.access ?? "unconfirmed",
    };

    if (!sheet) return merged;

    return {
      ...merged,
      cite: sheet.name,
      fromFile: true,
      fields: sheet.fields?.length ? sheet.fields : source.fields,
      fieldCount: sheet.fields?.length || source.fieldCount,
      sheetPending: sheet.pending,
    };
  });
};

/**
 * What a system still needs from a person before mapping can use it. A system
 * with nothing listed is ready, so there is nothing to click to confirm it.
 * A destination needs no field list yet: its columns come with the data model.
 */
export const sourceNeeds = (source) => {
  const needs = [];
  const hasFields = (source.fields?.length ?? 0) > 0 || Boolean(source.sheetPending);

  if (source.direction !== "out" && !hasFields) needs.push("fields");
  if (!source.owner) needs.push("owner");
  if (source.access === "unconfirmed") needs.push("access");

  return needs;
};



export const mappingProgress = createSessionStore(() => ({
  /** True once every owner has approved, which locks the mapping. */
  approved: false,
  /** Mappings the owner accepted, and conflicts the owner settled. */
  resolved: [],
  /** The precedence chosen for the consent conflict, if any. */
  resolution: null,
  /** Who accepted or settled each mapping, by mapping id: { by, at }. */
  log: {},
  /**
   * What was decided about a field with no mapping, by field reference:
   * { kind: "map", to } sends it to a target field, { kind: "leave-out", reason }
   * records why it is not used. Each carries who decided and when.
   */
  decisions: {},
  /** Who has approved, by gate role. */
  signoffs: {},
}));

export const flowProgress = createSessionStore(() => ({
  /** True once every owner has approved, which locks the flow. */
  approved: false,
  /** Who has approved, by gate role. */
  signoffs: {},
}));

/** The data model: its approval, and what Compliance did with the protection items. */
export const modelProgress = createSessionStore(() => ({
  /** True once every owner has approved, which locks the model. */
  approved: false,
  /** Who has approved, by gate role. */
  signoffs: {},
  /** Compliance's confirmation of the protection items: { by, at }, or null. */
  compliance: null,
  /** Items held back from that confirmation, by item id: { ownerId, action }. */
  held: {},
}));

/** The synthetic dataset and mock contracts, accepted by two named owners. */
export const syntheticProgress = createSessionStore(() => ({
  /** Who has accepted, by gate role. */
  signoffs: {},
  accepted: false,
}));

/** How much of the Data stage is done, as a share of the whole stage. */
export const dataStagePercent = (systemId) => {
  const sourceState = sourcesProgress.read(systemId);
  const sources = resolveSources(sourceState);
  const ready = sources.filter((source) => sourceNeeds(source).length === 0).length;
  const sourcePercent = sources.length ? Math.round((ready / sources.length) * 100) : 0;

  const mapping = mappingProgress.read(systemId);
  const flow = flowProgress.read(systemId);
  const model = modelProgress.read(systemId);
  const synthetic = syntheticProgress.read(systemId);

  const progress = {
    sources: sourceState.approved ? 100 : Math.min(sourcePercent, 99),
    mapping: mapping.approved ? 100 : 0,
    flow: flow.approved ? 100 : 0,
    model: model.approved ? 100 : 0,
    synthetic: synthetic.accepted ? 100 : 0,
  };
  // Only registered steps can hold up the next stage; hidden steps have no review path.
  const views = lifecycleModules.find((module) => module.id === "data").views;
  const values = views.map((view) => progress[view.id] ?? 0);
  const percent = values.reduce((sum, value) => sum + value, 0) / values.length;
  return values.every((value) => value === 100)
    ? 100
    : Math.min(Math.round(percent), 99);
};
