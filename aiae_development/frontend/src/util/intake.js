import { directoryUsers, referenceIntake } from "../data/mockData.js";

/**
 * Stage 00 · Source intake.
 *
 * Intake records where a source came from and whether it may be used. It is
 * not an approval step: nobody signs anything here. A source is either usable
 * for context generation or held back with a reason.
 */

export const MAX_BYTES = 20 * 1024 * 1024;

const SUPPORTED = ["pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "csv", "txt"];
const UNSAFE = ["exe", "bat", "cmd", "com", "msi", "js", "jar", "ps1", "sh", "vbs", "scr"];

export const ACCEPT_ATTR = ".pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.csv,.txt";

export const typeOf = (name) => {
  const ext = name.split(".").pop();
  return (ext && ext !== name ? ext : "file").toUpperCase();
};

export const sizeOf = (bytes) =>
  bytes >= 1024 * 1024
    ? `${(bytes / 1024 / 1024).toFixed(1)} MB`
    : `${Math.max(1, Math.round(bytes / 1024))} KB`;

export const INTAKE_STATUS = {
  accepted: { label: "Accepted", tone: "success" },
  "needs-permission": { label: "Needs permission", tone: "warning" },
  rejected: { label: "Rejected", tone: "danger" },
  unreadable: { label: "Unreadable", tone: "danger" },
  returned: { label: "Returned to submitter", tone: undefined },
};

export const REGIONS = ["India", "APAC", "Global", "Other"];

export const PROVENANCE = [
  "Provided by the business",
  "Internal MetLife repository",
  "Regulator or industry body",
  "Third party",
  "Workshop or meeting notes",
];

export const PERMISSIONS = [
  { id: "permitted", label: "Permitted for this POC" },
  { id: "pending", label: "Not confirmed yet" },
  { id: "denied", label: "Not permitted" },
];

const extOf = (name) => {
  const ext = name.split(".").pop();
  return ext && ext !== name ? ext.toLowerCase() : "";
};

/** What the document guardrails say about a file, before anyone has looked. */
export function screenFile(file, allowedExtensions) {
  const ext = extOf(file.name);

  if (UNSAFE.includes(ext))
    return {
      guardrail: "rejected",
      reason: "Executables and scripts are not accepted.",
    };
  if (allowedExtensions ? !allowedExtensions.includes(`.${ext}`) : !SUPPORTED.includes(ext))
    return {
      guardrail: "rejected",
      reason: "This file type is not supported.",
    };
  if (file.size > MAX_BYTES)
    return { guardrail: "rejected", reason: "Larger than 20 MB." };
  if (file.size === 0)
    return { guardrail: "unreadable", reason: "The file is empty." };

  return { guardrail: "passed", reason: "" };
}

const today = () => new Date().toISOString().slice(0, 10);

/** A source as the intake record holds it, from a file the user picked. */
export function newSource(file, ownerId = "", allowedExtensions) {
  return {
    ...screenFile(file, allowedExtensions),
    ownerId,
    region: "India",
    version: "v1",
    date: today(),
    provenance: PROVENANCE[0],
    permission: "pending",
  };
}

/** A reference document with the intake fields it was registered with. */
export const asSource = (doc) => ({
  guardrail: "passed",
  reason: "",
  ...referenceIntake[doc.id],
  ...doc,
});

/** A file the person picked anywhere in the app, screened by the guardrails. */
export const uploadIdOf = (file) => `up-${file.name}-${file.size}`;

export function sourceFromUpload(file, ownerId = "", allowedExtensions) {
  return {
    id: uploadIdOf(file),
    name: file.name,
    type: typeOf(file.name),
    size: sizeOf(file.size),
    ...newSource(file, ownerId, allowedExtensions),
  };
}

/** Project attachments belong to their uploader, without a separate intake decision. */
export const asAttachment = (source, uploaderId) => ({
  ...source,
  ownerId: uploaderId,
  permission: "permitted",
  returned: false,
  returnReason: "",
});

/** One status per source. A failed guardrail outranks a missing permission. */
export function statusOf(source) {
  if (source.returned) return "returned";
  if (source.guardrail === "rejected") return "rejected";
  if (source.guardrail === "unreadable") return "unreadable";
  if (source.permission === "denied") return "rejected";
  if (source.permission !== "permitted") return "needs-permission";
  return "accepted";
}

export function reasonOf(source) {
  if (source.returned)
    return source.returnReason || source.reason || "Returned to submitter.";
  if (source.guardrail !== "passed" && source.reason) return source.reason;
  if (source.permission === "denied")
    return "Processing of this source is not permitted.";
  if (statusOf(source) === "needs-permission")
    return "Confirm that this source may be used for this POC.";
  return source.reason ?? "";
}

/** Only accepted sources are read when AIAE builds context. */
export const isUsable = (source) => statusOf(source) === "accepted";

export const ownerName = (ownerId) =>
  directoryUsers.find((u) => u.id === ownerId)?.name ?? "Not set";

/** A source can arrive from the mock reference set and the saved intake. */
export const uniqueSources = (sources) =>
  [...new Map(sources.map((source) => [source.id, source])).values()];

/** The reasons held-back sources are not usable, grouped so repeats collapse. */
export function intakeReasons(sources) {
  const grouped = new Map();

  sources.forEach((source) => {
    const status = statusOf(source);
    if (status === "accepted") return;

    const reason = reasonOf(source) || INTAKE_STATUS[status].label;
    const key = `${status}:${reason}`;
    const current = grouped.get(key) ?? { status, reason, count: 0 };
    current.count += 1;
    grouped.set(key, current);
  });

  return [...grouped.values()];
}

/** The Intake Record: counts and the sources that are held back. */
export function intakeRecord(sources) {
  const byStatus = { accepted: 0, "needs-permission": 0, rejected: 0, unreadable: 0, returned: 0 };
  const held = [];

  sources.forEach((source) => {
    const status = statusOf(source);
    byStatus[status] += 1;
    if (status !== "accepted") held.push({ source, status });
  });

  return { total: sources.length, usable: byStatus.accepted, byStatus, held };
}
