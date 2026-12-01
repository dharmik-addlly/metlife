import { systems, directoryUsers, understandingDocumentFor, contextPackageDocumentFor } from "../../../data/mockData";
import { statusOf } from "../../../util/intake";
import { answerChoice, answerLabel, isAnswerComplete } from "./contextProgress";

const originals = [
  ["asia-brd", "Asia_Lead_Management_BRD_v0.6_5th Nov_AG.docx", "Regional BRD", "Original regional draft"],
  ["validation-approach", "Market_Validation_Approach_v0.6_5th Nov_AG.docx", "Validation approach", "Original internal coordination guidance"],
  ["validation-request", "Market_Validation_Request_v0.6_5th Nov_AG.docx", "Market validation", "Original regional draft"],
  ["jp-brief", "Japan_Lead_Management_Business_Brief_SAMPLE.docx", "Japan business brief", "Derived working sample"],
  ["jp-journeys", "Japan_Customer_Journeys_SAMPLE.docx", "Japan journeys", "Derived working sample"],
  ["jp-contact", "Japan_Contact_and_Human_Review_SAMPLE.docx", "Contact and review", "Derived working sample"],
  ["jp-data", "Japan_Data_Inventory_SAMPLE.docx", "Data inventory", "Derived working sample"],
  ["jp-acceptance", "Japan_Acceptance_Cases_SAMPLE.docx", "Acceptance cases", "Derived working sample"],
  ["jp-review", "Japan_POC_Review_and_Open_Decisions_SAMPLE.docx", "POC review", "Derived working sample"],
];

export const personLabel = (id) => directoryUsers.find((person) => person.id === id)?.name ?? (id || "Not recorded");
export const clearResponse = (answer) => isAnswerComplete(answer) && !["Skip", "Not sure"].includes(answerChoice(answer));
const clone = (value) => JSON.parse(JSON.stringify(value));

export function contextSources(system, inputs) {
  const known = system.marketCode === "JP" ? originals.map(([id, name, label, provenance]) => ({ id, name, label, provenance })) : understandingDocumentFor(system.id).documents.map((doc) => ({ id: doc.id, name: doc.name, label: doc.name, provenance: "Reference input" }));
  const records = known.map((doc) => {
    const source = inputs.find((item) => item.name === doc.name);
    return { ...doc, inputId: source?.id ?? null, revision: source ? { size: source.size ?? null, lastModified: source.lastModified ?? null, hash: source.hash ?? source.sha256 ?? null, addedAt: source.addedAt ?? source.uploadedAt ?? null } : null, attached: Boolean(source), usable: source ? statusOf(source) === "accepted" : false, owner: source ? personLabel(source.ownerId) : "Not recorded", version: source?.version ?? null, permittedUse: source?.permittedUse || (source?.permission === "permitted" ? "Permitted for this review" : "Not recorded"), status: source ? statusOf(source) : "Catalogue reference; attachment not recorded", text: source?.text ?? null };
  });
  for (const source of inputs) if (!records.some((doc) => doc.name === source.name)) {
    // Legacy regional fixture names are not presented as Japan evidence.
    if (system.marketCode === "JP" && /^(IN_|PNBMetLife_)/.test(source.name) && !source.id?.startsWith("up-") && !source.file && !source.addedAt && !source.uploadedAt) continue;
    records.push({ id: source.id, name: source.name, label: source.name, provenance: "Recorded project input", attached: true, usable: statusOf(source) === "accepted", owner: personLabel(source.ownerId), version: source.version ?? null, permittedUse: source.permittedUse || (source.permission === "permitted" ? "Permitted for this review" : "Not recorded"), status: statusOf(source), text: source.text ?? null });
  }
  return records;
}

const stages = [
  ["Engage traffic and audiences", "Record permitted campaign, source and advisor attribution."],
  ["Convert traffic into an enquiry", "Capture the requested action and contact purpose."],
  ["Capture, validate and identify the lead", "Use confirmed identifiers; hold uncertain or conflicting matches for review."],
  ["Qualify, segment and score", "Apply only agreed qualification rules and retain the reason for each decision."],
  ["Allocate or route the lead", "Respect the confirmed advisor ownership, capacity and reassignment rules."],
  ["Make initial contact", "Check current permission, purpose, contact limits and required review before contact."],
  ["Conduct needs analysis and advice", "Keep regulated advice and suitability decisions within approved human controls."],
  ["Track proposal, application and policy sale", "Record application and policy outcomes separately from advisor handoff."],
  ["Follow up non-converted or dormant leads", "Apply agreed pause, closure, revival and re-contact rules."],
  ["Support existing-customer opportunities and retention", "Use only permitted customer, policy and servicing information."],
  ["Measure attribution and outcomes", "Use agreed definitions without counting an advisor handoff as a policy sale."],
];

const definitions = [
  ["overview", "What we are developing", [1], "Develop a Japan Digital Hybrid lead-management application connecting digital enquiries with identification, qualification, advisor engagement, applications and policy outcomes. The regional draft also describes dormant leads and existing-customer opportunities. This is a proposed business understanding for review; recorded Japan responses determine the local scope.", "Current acquisition channels remain unconfirmed; no additional entry channel is assumed.", "Confirm the entry channels and business purposes used in Japan.", ["asia-brd", "jp-brief"]],
  ["objectives", "Business objectives and success measures", [6, 12], "Connect acquisition, engagement and advisor activity to application and policy outcomes. Definitions and attribution need agreement before comparing conversion or cost. No numerical baseline, improvement target or approved Japan measure is inferred from the regional draft.", "Reporting measures, process gaps and improvement targets remain unconfirmed.", "Confirm measure definitions, baselines, manual work and exceptions.", ["asia-brd", "validation-request"]],
  ["people", "People and responsibilities", [8], "Customers provide enquiries and preferences. Advisors handle agreed consultation and advice steps; distribution and operations manage allocation and follow-up. Business, data, compliance and technology reviewers validate the rules and connections in their remit. AI assistance does not transfer accountability for advice or policy acceptance.", "Allocation, ownership, response expectations and reassignment remain unconfirmed.", "Confirm advisor ownership, allocation and follow-up responsibilities.", ["asia-brd", "jp-contact"]],
  ["scope", "Release scope and boundaries", [2], "The regional Digital Hybrid draft describes new prospects and existing customers; it excludes partner, bancassurance and offline-only distribution from that regional scope. Japan must confirm applicable stages, products and channels. Neither a regional draft nor an earlier POC establishes production access or Japan approval.", "Existing-customer journeys and differences from new prospects remain unconfirmed.", "Confirm first-release coverage and the distinct existing-customer journeys.", ["asia-brd", "jp-brief"]],
  ["behaviour", "End-to-end application behaviour", [], "The reference business flow contains eleven stages. Their presence in this document does not approve each stage for release; market responses and review establish inclusion and local variations.", "", "", ["asia-brd", "jp-journeys"]],
  ["data", "Data and integration contracts", [4, 10], "Proposed records cover lead/source attribution, customer identity, purpose and channel permission, engagement, qualification, advisor allocation, reviews, applications, policy outcomes and audit history. Confirm field meanings, trusted identifiers and update contracts before connecting systems; the physical ER model is reviewed in Data Design.", "Use local or synthetic records. Production-system access and duplicate-matching rules are not assumed; uncertain matches require review.", "Confirm the systems, identifiers, duplicate handling and integration contracts.", ["asia-brd", "jp-data"]],
  ["contact", "Contact timing and follow-up", [3, 9], "Confirm permitted contact channels and purpose-specific rules: time zone, contact window, frequency, stop events and resumption. A POC schedule is not an approved market schedule. Withdrawal, customer replies, advisor ownership and application outcomes must be considered before another contact is queued.", "No contact schedule or follow-up limit is assumed. Unknown or withdrawn permission cannot authorise contact.", "Confirm channel and purpose permissions, contact limits, stop events and re-contact rules.", ["validation-request", "jp-contact"]],
  ["human", "Human review and AI boundaries", [5], "Confirm the raw permission-field dictionary before interpreting source flags. Earlier POC review gates are historical reference only. Japan decides which actions require individual human review and which may use pre-approved journeys. No additional automated authority is inferred.", "Current automation and human approval requirements remain unconfirmed.", "Confirm accountability and required reviews for advice, acceptance, communication, scoring and routing.", ["jp-contact", "validation-request"]],
  ["handoff", "Qualification, advisor handoff and policy outcomes", [7, 11], "Confirm whether to consume an existing score or permit recalculation; an earlier configurable POC score is not a universal readiness threshold. Advisor receipt, application submitted, application accepted and policy sold are distinct states. The source, timing and linkage of outcome updates need agreement.", "No readiness threshold or policy-feedback connection is assumed.", "Confirm readiness criteria and how application and policy outcomes return to the lead process.", ["jp-journeys", "jp-review"]],
  ["acceptance", "Acceptance and evidence", [], "Proposed checks cover uncertain identities, permission withdrawal, required review, contact limits, routing, application feedback, existing-customer triggers and attribution. A sample acceptance document is a proposal, not completed testing. Record pass/fail evidence against the implemented version.", "", "", ["jp-acceptance"]],
  ["sources", "Source basis", [], "Original regional drafts, internal coordination guidance and derived Japan working samples have different provenance. None establishes approved Japan policy. Catalogue references are not treated as attached, processed or approved evidence unless a matching project input is actually recorded and permitted.", "", "", ["asia-brd", "validation-approach", "validation-request"]],
];

const questionWorkingBasis = [
  "Acquisition channels remain unconfirmed; no additional entry channel is assumed.",
  "Existing-customer journeys and differences from new prospects remain unconfirmed.",
  "Hold contact when channel or purpose permission is unknown or withdrawn. No contact window or frequency is assumed.",
  "Use local or synthetic records; production source, customer, policy and servicing access is not assumed.",
  "Current automation and required human approvals remain unconfirmed; no additional automated authority is assumed.",
  "Reporting definitions, baselines and targets remain unconfirmed.",
  "Advisor-readiness criteria remain unconfirmed; no threshold is assumed.",
  "Advisor allocation, ownership, response expectations and reassignment remain unconfirmed.",
  "Follow-up, stop and re-contact rules remain unconfirmed; no schedule is assumed.",
  "Duplicate matching and conflict resolution remain unconfirmed; uncertain matches need review.",
  "The source, timing and linkage of application and policy updates remain unconfirmed.",
  "Manual tasks, process delays and exceptions remain unconfirmed; no improvement target is assumed.",
];

export function understandingFor(system, state, inputs) {
  const legacy = understandingDocumentFor(system.id);
  const documents = contextSources(system, inputs);
  const questions = legacy.questions;
  const sections = system.marketCode === "JP" ? definitions.map(([id, title, numbers, body, workingBasis, confirmNext, refs]) => ({ id, title, paragraphs: [body], questionIds: numbers.map((number) => `jp-cq-${String(number).padStart(2, "0")}`), workingBasis, confirmNext, sources: refs.map((ref) => documents.find((doc) => doc.id === ref)).filter(Boolean).map((doc) => doc.label) })) : legacy.sections.filter((section) => !["confirmation", "documents"].includes(section.id)).map((section) => ({ id: section.id, title: section.title, paragraphs: [section.body], details: section.topics?.map((topic) => ({ title: topic.label, text: topic.statement })), questionIds: [], sources: section.sources }));
  for (const section of sections) {
    const related = questions.filter((question) => section.questionIds.includes(question.id));
    section.responses = related.filter((question) => clearResponse(state.answers?.[question.id])).map((question) => ({ id: question.id, title: question.question, text: answerLabel(state.answers[question.id]) }));
  }
  if (system.marketCode !== "JP") {
    const responseSection = sections.find((section) => section.id === "overview");
    responseSection.responses = questions.filter((question) => clearResponse(state.answers?.[question.id])).map((question) => ({ id: question.id, title: question.question, text: answerLabel(state.answers[question.id]) }));
  }
  const pending = system.marketCode === "JP" ? sections.flatMap((section) => {
    const missing = questions.filter((question) => section.questionIds.includes(question.id) && !clearResponse(state.answers?.[question.id]));
    return missing.length ? [{ id: section.id, title: section.title, reason: missing.map((question) => question.reason).join(" "), responses: missing.map((question) => ({ id: question.id, label: answerChoice(state.answers?.[question.id]) || "Not recorded" })), workingBasis: missing.map((question) => questionWorkingBasis[Number(question.id.slice(-2)) - 1]).join(" "), confirmNext: missing.map((question) => question.question).join(" ") }] : [];
  }) : questions.filter((question) => !clearResponse(state.answers?.[question.id])).map((question) => ({ id: question.id, title: question.topic || question.question, reason: question.reason, responses: [{ id: question.id, label: answerChoice(state.answers?.[question.id]) || "Not recorded" }], workingBasis: question.ifSkipped || "This rule remains unconfirmed; no permission or market approval is assumed.", confirmNext: question.question }));
  const localStages = system.marketCode === "JP" ? stages.map(([title, text]) => ({ title, text })) : (contextPackageDocumentFor(system.id).legacy.sections.find((section) => section.id === "journeys")?.steps ?? []).map((title) => ({ title, text: "Proposed market flow; confirm against the recorded responses and agreed release scope." }));
  return clone({ title: "Overall understanding", systemId: system.id, marketCode: system.marketCode, sections, steps: localStages, pending, documents, answers: state.answers ?? {}, responsibilities: state.pending ?? {} });
}

export function contextBasis(system, state, inputs) {
  return JSON.stringify({ systemId: system.id, version: state.version, answers: state.answers ?? {}, pending: state.pending ?? {}, sources: contextSources(system, inputs), recordedInputs: inputs.map((source) => ({ id: source.id, name: source.name, version: source.version, size: source.size, lastModified: source.lastModified, hash: source.hash ?? source.sha256, addedAt: source.addedAt ?? source.uploadedAt, ownerId: source.ownerId, permission: source.permission, guardrail: source.guardrail, text: source.text })) });
}

export function packageFor(understanding) {
  const pick = (...ids) => understanding.sections.filter((section) => ids.includes(section.id));
  return { title: "Context package", systemId: understanding.systemId, marketCode: understanding.marketCode, documents: understanding.documents, pending: understanding.pending, responsibilities: understanding.responsibilities, answers: understanding.answers, sections: [
    { id: "summary", title: "Business summary", blocks: pick("overview", "objectives", "scope") },
    { id: "documents", title: "Documents used / source register", documents: understanding.documents },
    { id: "journey", title: "How a lead moves", paragraphs: ["The agreed release follows the reviewed journey; unresolved local rules remain open."], steps: understanding.steps },
    { id: "pending", title: "What still needs confirmation", pending: understanding.pending },
    { id: "operation", title: "How the system will work", blocks: [
      { id: "journey-overview", title: "Journey overview", paragraphs: pick("behaviour").flatMap((item) => item.paragraphs) },
      { ...pick("people", "human")[0], id: "team", title: "Team and AI responsibilities", paragraphs: pick("people", "human").flatMap((item) => item.paragraphs), responses: pick("people", "human").flatMap((item) => item.responses) },
      { ...pick("handoff")[0], title: "Lead follow-up and advisor rules", paragraphs: pick("handoff").flatMap((item) => item.paragraphs), responses: pick("handoff").flatMap((item) => item.responses) },
      { ...pick("contact")[0], title: "Permission and contact safeguards" },
      { ...pick("data")[0], title: "Information and system connections" },
      { ...pick("acceptance")[0], title: "Checks and handover" },
    ] },
  ] };
}

export const contextSystem = (id) => systems.find((system) => system.id === id);
