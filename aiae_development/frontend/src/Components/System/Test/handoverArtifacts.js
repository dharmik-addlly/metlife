import { buildPlan, dataModel, requirementDetails } from "../../../data/mockData";
import { sampleTables } from "../Data/syntheticPreview";
import { buildService, buildTasksFor } from "../Build/buildService";
import { contextProgress } from "../Context/contextProgress";
import { designProgress } from "../../Design/designProgress";
import { caseCatalogue } from "../Requirement/testCaseCatalogue";
import { testCasesProgress } from "../Requirement/testCasesProgress";
import { currentRun, currentApproval } from "./testingState";

export function download(name, content, type) {
  const blob = content instanceof Blob ? content : new Blob([content], { type });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url; link.download = name; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function sourceFiles(system, build) {
  const tasks = buildTasksFor(system);
  return [...new Map(tasks.flatMap((task) => build.tasks[task.id]?.files ?? buildService.getFiles(tasks, task.id)).map((file) => [file.id, file])).values()];
}

export function businessCases(system, requirements) {
  return caseCatalogue(system, requirements).allCases.map((item) => ({ id: item.id, scenario: item.scenarioTitle, requirement: item.req, preconditions: item.preconditions ?? "", steps: item.steps, inputs: item.inputs ?? "", expected: item.expected, actual: "", tester: "", signoff: "", status: "not-run" }));
}

export function uatCSV(system, requirements) {
  const quote = (value) => `"${String(value ?? "").replace(/^[=+@-]/, "'$&").replaceAll('"', '""')}"`;
  const rows = businessCases(system, requirements);
  return [["Test case", "Scenario", "Requirement", "Preconditions", "Steps", "Inputs", "Expected result", "Actual result", "Tester", "Sign-off", "Status"], ...rows.map((row) => [row.id, row.scenario, row.requirement, row.preconditions, row.steps.join("\n"), row.inputs, row.expected, row.actual, row.tester, row.signoff, "Not run"])].map((row) => row.map(quote).join(",")).join("\r\n");
}

export function evidenceSnapshot(system, build, state, requirements) {
  const run = currentRun(state, build);
  return { system: { id: system.id, name: system.name }, planVersion: buildPlan.version, executionScope: "Simulation", run, buildTaskChecks: buildTasksFor(system).map((task) => ({ taskId: task.id, title: task.title, requirements: task.reqs, checks: build.tasks[task.id]?.checks ?? [] })), productionCI: "Not run", businessUAT: "Not run", businessCases: businessCases(system, requirements), evidenceApproval: currentApproval(state.evidenceApproval, run), handoverApproval: currentApproval(state.handoverApproval, run), approvedDataset: null, sourceHash: null };
}

export function projectSnapshot(system, state, requirements) {
  return { system: { id: system.id, name: system.name, market: system.marketCode }, context: contextProgress.read(system.id), requirements: requirements?.items ?? requirementDetails.items, architecture: designProgress.read(system.id), erModel: dataModel, implementationPlan: { version: buildPlan.version, phases: buildPlan.phases, tasks: buildTasksFor(system) }, caseCatalogueApproval: testCasesProgress.read(system.id), evidenceApproval: state.evidenceApproval, handoverApproval: state.handoverApproval };
}

// A stored ZIP (UTF-8 names, CRC32) uses the browser's Blob API; no compression dependency.
function crc32(bytes) {
  let crc = 0xffffffff;
  for (const byte of bytes) {
    crc ^= byte;
    for (let bit = 0; bit < 8; bit++) crc = (crc >>> 1) ^ (0xedb88320 & -(crc & 1));
  }
  return (crc ^ 0xffffffff) >>> 0;
}

export function storedZIP(files) {
  const encoder = new TextEncoder();
  const local = [];
  const central = [];
  let offset = 0;
  for (const [path, text] of Object.entries(files)) {
    const name = encoder.encode(path);
    const content = encoder.encode(text);
    const crc = crc32(content);
    const header = new Uint8Array(30 + name.length);
    const view = new DataView(header.buffer);
    view.setUint32(0, 0x04034b50, true); view.setUint16(4, 20, true); view.setUint16(6, 0x0800, true);
    view.setUint16(12, 0x0021, true);
    view.setUint32(14, crc, true); view.setUint32(18, content.length, true); view.setUint32(22, content.length, true); view.setUint16(26, name.length, true); header.set(name, 30);
    const record = new Uint8Array(46 + name.length);
    const index = new DataView(record.buffer);
    index.setUint32(0, 0x02014b50, true); index.setUint16(4, 20, true); index.setUint16(6, 20, true); index.setUint16(8, 0x0800, true);
    index.setUint16(14, 0x0021, true);
    index.setUint32(16, crc, true); index.setUint32(20, content.length, true); index.setUint32(24, content.length, true); index.setUint16(28, name.length, true); index.setUint32(42, offset, true); record.set(name, 46);
    local.push(header, content); central.push(record); offset += header.length + content.length;
  }
  const size = central.reduce((total, record) => total + record.length, 0);
  const end = new Uint8Array(22);
  const view = new DataView(end.buffer);
  view.setUint32(0, 0x06054b50, true); view.setUint16(8, central.length, true); view.setUint16(10, central.length, true); view.setUint32(12, size, true); view.setUint32(16, offset, true);
  return new Blob([...local, ...central, end], { type: "application/zip" });
}

export function handoverZIP(system, build, state, requirements) {
  const files = {};
  for (const file of sourceFiles(system, build)) if (file.status !== "D") files[`sample-source/${file.dir}${file.name}`] = file.after ?? "";
  files["project/documents.json"] = JSON.stringify(projectSnapshot(system, state, requirements), null, 2);
  files["evidence/test-evidence.json"] = JSON.stringify(evidenceSnapshot(system, build, state, requirements), null, 2);
  files["data/er-sample-dataset.json"] = JSON.stringify({ scope: "Unapproved sample preview; not the dataset used by actual application tests", tables: sampleTables(dataModel, system.marketCode) }, null, 2);
  files["uat/business-uat.csv"] = uatCSV(system, requirements);
  files["manifest.json"] = JSON.stringify({ systemId: system.id, executionScope: "Simulation", included: Object.keys(files), source: "Sample source code", data: "ER-based sample data; not approved or executed", businessUAT: "Not run; actual results, tester and sign-off blank", unavailable: [{ artifact: "Interactive prototype", reason: "Awaiting backend preview" }, { artifact: "Approved test dataset", reason: "No approved dataset supplied" }], productionCI: "Not run" }, null, 2);
  return storedZIP(files);
}
