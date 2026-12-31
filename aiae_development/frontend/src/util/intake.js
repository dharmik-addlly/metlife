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

export const INTAKE_STATUS = {
  replaced: { label: "Replaced" },
  accepted: { label: "Accepted", tone: "success" },
  "needs-permission": { label: "Needs permission", tone: "warning" },
  rejected: { label: "Rejected", tone: "danger" },
  unreadable: { label: "Unreadable", tone: "danger" },
  returned: { label: "Returned to submitter", tone: undefined },
};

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

/** One status per source. A failed guardrail outranks a missing permission. */
export function statusOf(source) {
  if (source.returned) return "returned";
  if (source.guardrail === "rejected") return "rejected";
  if (source.guardrail === "unreadable") return "unreadable";
  if (source.permission === "denied") return "rejected";
  if (source.permission !== "permitted") return "needs-permission";
  return source.superseded ? "replaced" : "accepted";
}

/** Only accepted sources are read when AIAE builds context. */
export const isUsable = (source) => statusOf(source) === "accepted";

/** An earlier answer may still cite an accessible document that was replaced. */
export const canReadCitation = (source) => ["accepted", "replaced"].includes(statusOf(source));
