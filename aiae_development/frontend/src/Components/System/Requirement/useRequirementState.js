import { useCallback, useState } from "react";
import {
  directoryUsers,
  requirementDetails,
  requirementGate,
} from "../../../data/mockData";

/**
 * The Requirements stage is a working session: you review what AIAE drafted,
 * answer the questions it raised and edit wording. That work has to still be
 * here when you move back to Context and return, so it is kept per system for
 * the length of the session. Nothing is written to storage.
 */
const sessions = new Map();

/** Requirement ids that are already signed off when the stage is opened. */
const openingState = () =>
  requirementDetails.items.map((item) => ({
    ...item,
    pendingReview: false,
    revisedFrom: null,
    revisedBy: null,
    revisionNote: null,
    baseStatement: null,
    baseAcceptance: null,
    notes: [],
    evidence: item.evidence ?? null,
    removed: false,
  }));

const readSession = (systemId) => {
  if (!sessions.has(systemId)) {
    sessions.set(systemId, {
      items: openingState().map((item) => ({ ...item })),
      questions: requirementDetails.questions.map((question) => ({
        id: question.id,
        status: "open",
        answer: null,
        answerLabel: null,
      })),
      approved: null,
      /** Who has approved, by gate role. Approved once every role has. */
      signoffs: {},
    });
  }

  return sessions.get(systemId);
};

/** A requirement counts as reviewed once you have signed it off yourself. */
export const isReviewed = (item) =>
  item.status === "reviewed" || (item.status === "changed" && !item.pendingReview);

export const countRequirements = (items, questions) => {
  const reviewed = items.filter(isReviewed).length;
  const open = questions.filter((question) => question.status === "open").length;

  return {
    total: items.length,
    reviewed,
    pending: items.length - reviewed,
    questions: questions.length,
    open,
    resolved: questions.length - open,
  };
};

/**
 * Every open rule as it stands now: the wording AIAE drafted, plus whatever has
 * been decided about it. The page and the conversation both read the decision
 * from here, so the card and the chat can never disagree.
 */
export const currentDecisions = (records) =>
  requirementDetails.questions.map((definition) => {
    const record = records.find((question) => question.id === definition.id);

    return record ? { ...definition, ...record } : definition;
  });

const withItem = (items, id, change) =>
  items.map((item) => (item.id === id ? { ...item, ...change(item) } : item));

/** Keeps a full stop on a fragment before it is appended to a sentence. */
const endSentence = (text) => {
  const trimmed = String(text || "").trim();

  return /[.!?]$/.test(trimmed) ? trimmed : `${trimmed}.`;
};

/** Changing approved work sends the exact version back for review. */
const clearApproval = (current) => ({ ...current, approved: null, signoffs: {} });

/** Decisions may append to either the rule or its acceptance check. */
const effectFor = (option) =>
  typeof option.effect === "string"
    ? { field: "statement", text: option.effect }
    : {
        field: option.effect?.field === "acceptance" ? "acceptance" : "statement",
        text: option.effect?.append ?? option.effect?.text ?? "",
      };

/**
 * Holds the Requirements session for one system.
 *
 * Every mutation is pure — it returns the next state rather than editing the
 * one it was given — so the same result comes out whether React applies an
 * update once or twice.
 */
export default function useRequirementState(systemId) {
  const [state, setState] = useState(() => readSession(systemId));

  const update = useCallback(
    (mutate) => {
      setState((current) => {
        const next = mutate(current);
        sessions.set(systemId, next);
        return next;
      });
    },
    [systemId],
  );

  const items = state.items.filter((item) => !item.removed);
  const counts = countRequirements(items, state.questions);
  const percent = counts.total ? Math.round((counts.reviewed / counts.total) * 100) : 0;

  const reviewItem = useCallback(
    (id) =>
      update((current) => ({
        ...clearApproval(current),
        items: withItem(current.items, id, (item) => ({
          status: item.status === "changed" ? "changed" : "reviewed",
          pendingReview: false,
        })),
      })),
    [update],
  );

  const unreviewItem = useCallback(
    (id) =>
      update((current) => ({
        ...clearApproval(current),
        items: withItem(current.items, id, (item) =>
          item.status === "changed"
            ? { pendingReview: true }
            : { status: "drafted", pendingReview: false },
        ),
      })),
    [update],
  );

  const saveItemEdit = useCallback(
    (id, fields) =>
      update((current) => ({
        ...clearApproval(current),
        items: withItem(current.items, id, (item) => ({
          ...fields,
          revisedFrom: item.revisedFrom ?? {
            title: item.title,
            statement: item.statement,
            acceptance: item.acceptance,
          },
          status: "changed",
          pendingReview: false,
          revisedBy: "you",
          revisionNote: null,
        })),
      })),
    [update],
  );

  /**
   * Answering folds the chosen rule into the requirement it affects, so the
   * decision is visible in the rule itself rather than only in the decision box.
   */
  const answerQuestion = useCallback(
    (questionId, value) =>
      update((current) => {
        const definition = requirementDetails.questions.find(
          (question) => question.id === questionId,
        );
        const option = definition?.options.find(
          (choice) => choice.value === value,
        );

        if (!definition || !option) return current;

        const effect = effectFor(option);
        const baseKey =
          effect.field === "acceptance" ? "baseAcceptance" : "baseStatement";

        return {
          ...clearApproval(current),
          questions: current.questions.map((question) =>
            question.id === questionId
              ? {
                  ...question,
                  status: "answered",
                  answer: option.value,
                  answerLabel: option.label,
                }
              : question,
          ),
          items: withItem(current.items, definition.affects, (item) => {
            const base = item[baseKey] ?? item[effect.field];

            return {
              ...item,
              [baseKey]: base,
              [effect.field]: `${base} ${endSentence(effect.text)}`,
              notes: [
                ...item.notes.filter((note) => note.questionId !== questionId),
                { questionId, field: effect.field, text: endSentence(effect.text) },
              ],
            };
          }),
        };
      }),
    [update],
  );

  /** Taking a decision back undoes the rule it added. */
  const reopenQuestion = useCallback(
    (questionId) =>
      update((current) => {
        const definition = requirementDetails.questions.find(
          (question) => question.id === questionId,
        );

        if (!definition) return current;

        const record = current.questions.find(
          (question) => question.id === questionId,
        );
        const answered = definition.options.find(
          (option) => option.value === record?.answer,
        );
        const effect = effectFor(answered ?? definition.options[0] ?? {});
        const baseKey =
          effect.field === "acceptance" ? "baseAcceptance" : "baseStatement";

        return {
          ...clearApproval(current),
          questions: current.questions.map((question) =>
            question.id === questionId
              ? { ...question, status: "open", answer: null, answerLabel: null }
              : question,
          ),
          items: withItem(current.items, definition.affects, (item) => ({
            ...item,
            [effect.field]: item[baseKey] ?? item[effect.field],
            [baseKey]: null,
            notes: item.notes.filter(
              (note) => note.questionId !== questionId,
            ),
          })),
        };
      }),
    [update],
  );

  const duplicateItem = useCallback(
    (id) =>
      update((current) => {
        const source = current.items.find((item) => item.id === id);
        if (!source) return current;

        const numbers = current.items.map((item) =>
          Number(item.id.replace(/\D/g, "")),
        );
        const nextId = `REQ-${String(Math.max(...numbers) + 1).padStart(2, "0")}`;
        const copy = {
          ...source,
          id: nextId,
          title: `${source.title} (copy)`,
          status: "drafted",
          pendingReview: false,
          revisedFrom: null,
          revisedBy: null,
          revisionNote: null,
          baseStatement: null,
          notes: [],
          origin: "copy",
        };

        const items = [...current.items];
        items.splice(items.indexOf(source) + 1, 0, copy);

        return { ...clearApproval(current), items };
      }),
    [update],
  );

  const removeItem = useCallback(
    (id) =>
      update((current) => ({
        ...clearApproval(current),
        items: withItem(current.items, id, () => ({ removed: true })),
      })),
    [update],
  );

  const restoreItem = useCallback(
    (id) =>
      update((current) => ({
        ...clearApproval(current),
        items: withItem(current.items, id, () => ({ removed: false })),
      })),
    [update],
  );

  /** One person approves the exact current version, as in the prototype. */
  const approve = useCallback(
    (by) =>
      update((current) => {
        const counts = countRequirements(
          current.items.filter((item) => !item.removed),
          current.questions,
        );

        if (counts.pending > 0 || counts.open > 0) return current;

        const at = new Date().toISOString();

        return {
          ...current,
          signoffs: { business: { by, at } },
          approved: { by, version: requirementDetails.version, at },
        };
      }),
    [update],
  );

  /** A change request reopens the version so it cannot stay approved. */
  const requestChanges = useCallback(() => update(clearApproval), [update]);

  /** Owner and source evidence is saved on the requirement itself. */
  const saveItemEvidence = useCallback(
    (id, evidence) =>
      update((current) => ({
        ...current,
        items: withItem(current.items, id, () => ({ evidence })),
      })),
    [update],
  );

  /** One owner approves. When every owner has, the version is approved and locked. */
  const sign = useCallback(
    (roleId) =>
      update((current) => {
        const signer = requirementGate.signers.find((entry) => entry.id === roleId);
        if (!signer || current.signoffs[roleId]) return current;

        const by =
          directoryUsers.find((person) => person.id === signer.personId)?.name ??
          signer.role;
        const signoffs = {
          ...current.signoffs,
          [roleId]: { by, at: new Date().toISOString() },
        };
        const everyone = requirementGate.signers.every((entry) => signoffs[entry.id]);

        return {
          ...current,
          signoffs,
          approved: everyone
            ? {
                by: requirementGate.signers
                  .map((entry) => signoffs[entry.id].by)
                  .join(" and "),
                version: requirementDetails.version,
                at: new Date().toISOString(),
              }
            : null,
        };
      }),
    [update],
  );

  return {
    items,
    questions: state.questions,
    approved: state.approved,
    signoffs: state.signoffs,
    sign,
    counts,
    percent,
    reviewItem,
    unreviewItem,
    saveItemEdit,
    answerQuestion,
    reopenQuestion,
    duplicateItem,
    removeItem,
    restoreItem,
    approve,
    requestChanges,
    saveItemEvidence,
  };
}