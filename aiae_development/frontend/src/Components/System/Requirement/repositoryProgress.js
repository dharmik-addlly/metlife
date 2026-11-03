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
  /** "existing" code is baselined; "new" generated code records Not applicable. */
  scope: null,
  naReason: "",
  branch: "development",
  commit: "",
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
    scope: null,
    naReason: "",
    branch: "development",
    commit: "",
  });

export const verifyBaseline = (systemId) =>
  repositoryProgress.write(systemId, (current) => ({
    ...current,
    baselineVerified: true,
    verifiedAt: istStamp(),
  }));

/** The first choice: is there existing code to baseline at all? */
export const chooseBaselineScope = (systemId, scope) =>
  repositoryProgress.write(systemId, (current) => ({ ...current, scope }));

/** What the baseline was read from, or why it does not apply. */
export const recordBaselineDetails = (systemId, details) =>
  repositoryProgress.write(systemId, (current) => ({ ...current, ...details }));
