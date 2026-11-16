import { createSessionStore } from "../../util/sessionStore";
import { enablerRecords, enablerStage04Needs } from "../../data/mockData";

const EXPIRING_DAYS = 14;
const day = (value) => new Date(`${value}T00:00:00`).getTime();
const today = () => new Date().toISOString().slice(0, 10);

/**
 * The enabler readiness record, per system. Every stage reads it — the sidebar
 * badge, the Build gate, the preview and the SAD — so it lives outside the
 * views. Nothing is written to storage.
 */
export const enablerStore = createSessionStore(() => ({
  baseline: { confirmed: false, by: null, at: null },
  records: enablerRecords,
}));

/** Granted or verified access past its expiry date is expired, whatever was saved. */
export const statusOf = (record) =>
  (record.status === "granted" || record.status === "verified") &&
  record.expiry &&
  day(record.expiry) < day(today())
    ? "expired"
    : record.status;

const isExpiring = (record) => {
  const left = (day(record.expiry) - day(today())) / 86400000;
  return Boolean(record.expiry) && statusOf(record) !== "expired" && left <= EXPIRING_DAYS;
};

export function enablerSummary(records) {
  const verified = records.filter((r) => statusOf(r) === "verified").length;

  return {
    total: records.length,
    verified,
    open: records.length - verified,
    expiring: records.filter(isExpiring).length,
    expired: records.filter((r) => statusOf(r) === "expired").length,
  };
}

/** The records an activity is waiting on: only these pause it. */
export const blockersFor = (records, needed) =>
  records.filter((r) => r.needed === needed && statusOf(r) !== "verified");

/** Stage 04 writes the exact needs of the approved architecture into the record. */
export const addStage04Needs = (systemId) =>
  enablerStore.write(systemId, (current) =>
    current.records.some((r) => r.source === "stage04")
      ? current
      : { ...current, records: [...current.records, ...enablerStage04Needs] },
  );

const BOARD_COLUMN = {
  "not-raised": "To do",
  requested: "In progress",
  granted: "In review",
  verified: "Done",
  expired: "To do",
};

const shortDate = (iso) =>
  iso
    ? new Intl.DateTimeFormat("en", { month: "short", day: "numeric" }).format(
        new Date(`${iso}T12:00:00`),
      )
    : "No date";

/**
 * The record as Azure Boards shows it: read-only work items owned by MetLife.
 * Status comes from the record, never the other way round, so the board cannot
 * move an item and the two can never disagree.
 */
export const enablerTasks = (records) =>
  records.map((record) => {
    const status = statusOf(record);
    const open = status !== "verified";

    return {
      id: `enabler-${record.id}`,
      key: record.id,
      recordId: record.id,
      title: record.title,
      description: record.ticket
        ? `${record.summary} MetLife ticket ${record.ticket}.`
        : record.summary,
      type: "Enabler",
      status: BOARD_COLUMN[status],
      enablerStatus: status,
      priority: status === "expired" ? "Urgent" : open && record.needed === "build" ? "High" : "Normal",
      owner: record.owner,
      assigneeId: undefined,
      labels: [],
      due: shortDate(record.targetDate),
      dueISO: record.targetDate,
      dueSoon: open && Boolean(record.targetDate) && day(record.targetDate) < day(today()),
      effort: 0,
      sprintId: null,
      parentId: null,
      attachments: 0,
      comments: [],
      source: "metlife",
      activity: "Raised and owned by MetLife. Read-only here: update it in Enabler readiness.",
      url: null,
      record,
    };
  });
