import { documentGroups, referenceDocuments } from "../../../data/mockData";
import { asSource, uniqueSources } from "../../../util/intake";
import { intakeProgress } from "../Intake/intakeProgress";
import { contextProgress } from "./contextProgress";
import { contextBasis, contextSystem, understandingFor, packageFor } from "./contextDocument";

const clone = (value) => JSON.parse(JSON.stringify(value));
export const contextInputs = (id) => uniqueSources([...documentGroups.flatMap((group) => (referenceDocuments[group.id] ?? []).map(asSource)), ...(intakeProgress.read(id).sources ?? [])]);
export function understandingApprovalFor(system, state, inputs) {
  const approval = state.understandingApproval;
  return state.analysisDone && approval?.basis === contextBasis(system, state, inputs) ? approval : null;
}
export function packageSnapshotFor(system, state, inputs) {
  const understanding = understandingApprovalFor(system, state, inputs);
  const snapshot = state.packageSnapshot;
  return understanding && snapshot?.understanding?.id === understanding.id && snapshot.basis === understanding.basis ? snapshot : null;
}
export function packageApprovalFor(system, state, inputs) {
  const snapshot = packageSnapshotFor(system, state, inputs);
  return snapshot?.approval?.packageId === snapshot?.id ? snapshot?.approval : null;
}

function changed(state, reason) {
  const saved = state.approved || state.understandingApproval?.version === state.version || state.packageSnapshot?.number === state.version;
  const version = state.version + (saved ? 1 : 0);
  return { ...state, approved: false, signoffs: [], version, staleReason: saved ? reason : state.staleReason ?? null, finished: state.finished.filter((id) => !["understanding", "package"].includes(id)), changes: saved ? [...state.changes, { version, reason, at: new Date().toISOString() }] : state.changes };
}

export function recordContextAnswer(id, questionId, answer) {
  contextProgress.write(id, (state) => state.answers[questionId] === answer ? state : { ...changed(state, "Clarification response changed"), answers: { ...state.answers, [questionId]: answer } });
}

export function refreshContextCurrentness(id) {
  const system = contextSystem(id);
  if (!system) return;
  contextProgress.write(id, (state) => {
    if (!state.understandingApproval || understandingApprovalFor(system, state, contextInputs(id))) return state;
    if (!state.approved && !state.finished.some((view) => ["understanding", "package"].includes(view)) && state.understandingApproval.version !== state.version && state.packageSnapshot?.number !== state.version) return state;
    return changed(state, "The source or response basis changed; review the current understanding again.");
  });
}

export function approveUnderstanding(id, by) {
  const system = contextSystem(id);
  const inputs = contextInputs(id);
  contextProgress.write(id, (state) => {
    if (!system || !state.analysisDone || understandingApprovalFor(system, state, inputs)) return state;
    const basis = contextBasis(system, state, inputs);
    const document = understandingFor(system, state, inputs);
    const at = new Date().toISOString();
    const approval = { id: crypto.randomUUID(), version: state.version, basis, document, by, at };
    const snapshot = { id: crypto.randomUUID(), projectId: id, number: state.version, basis, document: packageFor(document), understanding: clone(approval), createdAt: at, approval: null };
    return { ...state, approved: false, understandingApproval: approval, understandingHistory: [...(state.understandingHistory ?? []), approval], packageSnapshot: snapshot, packageHistory: [...(state.packageHistory ?? []), snapshot], staleReason: null, finished: [...new Set([...state.finished.filter((view) => view !== "package"), "understanding"])] };
  });
}

export function approvePackage(id, by) {
  const system = contextSystem(id);
  const inputs = contextInputs(id);
  contextProgress.write(id, (state) => {
    const snapshot = system && packageSnapshotFor(system, state, inputs);
    if (!snapshot) return state;
    const approval = { packageId: snapshot.id, version: snapshot.number, by, at: new Date().toISOString(), basis: snapshot.basis };
    const next = { ...snapshot, approval };
    return { ...state, approved: true, packageSnapshot: next, packageHistory: (state.packageHistory ?? []).map((item) => item.id === next.id ? next : item), finished: [...new Set([...state.finished, "package"])] };
  });
}

export function requestContextChanges(id, kind, message, by) {
  contextProgress.write(id, (state) => ({ ...changed(state, `${kind === "understanding" ? "Understanding" : "Context package"} changes requested`), understandingApproval: null, changeRequests: [...(state.changeRequests ?? []), { kind, message, by, at: new Date().toISOString() }] }));
}

export function exportContextPackage(snapshot) {
  const blob = new Blob([JSON.stringify({ schema: "aiae.context.package.v1", package: snapshot }, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a"); link.href = url; link.download = `aiae-context-${snapshot.projectId}-v${snapshot.number}.json`; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function readContextExport(value, systemId) {
  const saved = value?.schema === "aiae.context.package.v1" && value.package;
  if (!saved || saved.projectId !== systemId || !Number.isInteger(saved.number) || saved.number < 1 || !saved.document || !Array.isArray(saved.document.sections) || saved.document.sections.length !== 5) throw new Error("Choose a valid Context Package JSON export for this project.");
  const scalar = (item) => ["string", "number", "boolean"].includes(typeof item) ? String(item) : "";
  const pairs = (items) => Array.isArray(items) ? items.filter((item) => item && typeof item === "object").slice(0, 100).map((item) => ({ id: scalar(item.id), title: scalar(item.title), text: scalar(item.text), label: scalar(item.label) })) : [];
  const documents = (items) => Array.isArray(items) ? items.filter((item) => item && typeof item.name === "string").slice(0, 200).map((item) => ({ ...Object.fromEntries(["id", "name", "label", "provenance", "owner", "version", "permittedUse", "status"].map((key) => [key, scalar(item[key]) || (key === "version" ? null : "Not recorded")])), attached: item.attached === true, text: typeof item.text === "string" ? item.text : null })) : [];
  const pending = (items) => Array.isArray(items) ? items.slice(0, 100).map((item) => ({ id: scalar(item?.id), title: scalar(item?.title), reason: scalar(item?.reason), workingBasis: scalar(item?.workingBasis), confirmNext: scalar(item?.confirmNext), responses: pairs(item?.responses) })) : [];
  const block = (item) => {
    if (!item || typeof item.id !== "string" || typeof item.title !== "string") throw new Error("This export has an invalid document section.");
    return { id: item.id, title: item.title, paragraphs: Array.isArray(item.paragraphs) ? item.paragraphs.filter((text) => typeof text === "string") : [], sources: Array.isArray(item.sources) ? item.sources.filter((text) => typeof text === "string") : [], responses: pairs(item.responses), details: pairs(item.details), steps: pairs(item.steps), documents: documents(item.documents), pending: pending(item.pending) };
  };
  const sections = saved.document.sections.map((section) => ({ ...block(section), blocks: Array.isArray(section.blocks) ? section.blocks.slice(0, 20).map(block) : [] }));
  const approval = saved.approval && typeof saved.approval.by === "string" && typeof saved.approval.at === "string" ? { by: saved.approval.by, at: saved.approval.at, version: saved.number } : null;
  const responsibilities = saved.document.responsibilities && typeof saved.document.responsibilities === "object" && !Array.isArray(saved.document.responsibilities) ? Object.fromEntries(Object.entries(saved.document.responsibilities).slice(0, 200).map(([id, record]) => [id, Object.fromEntries(["ownerId", "action", "priority", "treatment", "impact"].map((key) => [key, scalar(record?.[key])]))])) : {};
  return { projectId: systemId, number: saved.number, document: { title: "Context package", sections, documents: documents(saved.document.documents), pending: pending(saved.document.pending), responsibilities }, approval, createdAt: scalar(saved.createdAt) };
}
