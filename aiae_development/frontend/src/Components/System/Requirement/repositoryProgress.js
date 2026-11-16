import { createSessionStore } from "../../../util/sessionStore";
import { systemSettings } from "../../../data/mockData";

/**
 * Where the system's code repository stands.
 *
 * Connected and verified are different things: a system created with "Connect
 * later" starts not connected, and even a connected repository has to have its
 * baseline verified before Requirements opens. Kept outside the views so the
 * wizard, the settings, the overview and the Requirements stage all read the
 * same answer. Nothing is written to storage.
 */
export const repositoryProgress = createSessionStore(() => ({
  status: "connected",
  connectedAt: systemSettings.repository.connectedAt,
  baselineVerified: false,
  verifiedAt: null,
  /** Every system is created new, so the baseline is always Not applicable. */
  scope: "new",
  naReason:
    "New system: all code is generated from the approved BRD; there is no existing code to baseline.",
}));

/** A moment as the market reads it, in India time. */
export const istStamp = (at = Date.now()) =>
  `${new Date(at).toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Asia/Kolkata",
  })} IST`;

export const connectRepository = (systemId) =>
  repositoryProgress.write(systemId, (current) => ({
    ...current,
    status: "connected",
    connectedAt: istStamp(),
  }));

/** "Connect later": the system exists, but nothing is connected or verified. */
export const skipRepository = (systemId) =>
  repositoryProgress.write(systemId, {
    status: "not-connected",
    connectedAt: null,
    baselineVerified: false,
    verifiedAt: null,
    scope: "new",
    naReason:
      "New system: all code is generated from the approved BRD; there is no existing code to baseline.",
  });

export const verifyBaseline = (systemId) =>
  repositoryProgress.write(systemId, (current) => ({
    ...current,
    baselineVerified: true,
    verifiedAt: istStamp(),
  }));

/** Why the baseline does not apply, recorded with the requirements baseline. */
export const recordBaselineDetails = (systemId, details) =>
  repositoryProgress.write(systemId, (current) => ({ ...current, ...details }));
