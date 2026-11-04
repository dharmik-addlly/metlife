import { createSessionStore } from "../../../util/sessionStore";
import { systemFiles } from "../../../data/mockData";
import { sourceFromUpload, uniqueSources } from "../../../util/intake";

const seedReturned = () =>
  [...(systemFiles.returnedSources || [])].map((source) => ({ ...source }));

export const intakeProgress = createSessionStore(() => ({
  sources: [],
  returned: seedReturned(),
}));

const asReturned = (source) => ({
  id: source.id,
  name: source.name,
  type: source.type,
  size: source.size,
  guardrail: source.guardrail === "passed" ? "rejected" : source.guardrail,
  reason:
    source.returnReason ||
    source.reason ||
    "Returned to submitter.",
  returned: true,
});

/**
 * Keep what the wizard recorded, so the Files panel and Context read the same
 * intake state after the system is created.
 */
export const saveIntake = (systemId, sources) => {
  const held = sources.filter((source) => source.returned);
  const usable = sources.filter((source) => !source.returned);

  intakeProgress.write(systemId, (current) => {
    const returned = [...(current.returned || [])];

    held.forEach((source) => {
      const next = asReturned(source);
      const index = returned.findIndex((item) => item.id === source.id);
      if (index === -1) returned.push(next);
      else returned[index] = next;
    });

    return { ...current, sources: usable, returned };
  });
};

/**
 * Screen files the person picked anywhere in the app and record them at
 * intake. The guardrails run here, before anything else sees the file: every
 * source gets its status from `statusOf` — rejected and unreadable files are
 * held back, the rest waits on a confirmed permission.
 */
export const addIntakeSources = (systemId, files, ownerId = "") => {
  const added = [...files].map((file) => sourceFromUpload(file, ownerId));

  intakeProgress.write(systemId, (current) => ({
    ...current,
    sources: uniqueSources([...(current.sources || []), ...added]),
  }));

  return added;
};

/**
 * Patch a recorded source (permission, owner, version…) everywhere it is read.
 * A file that lives only as a reference document is registered at intake on
 * first patch, so its corrected record survives everywhere it is read.
 */
export const updateIntakeSource = (systemId, id, patch, base) =>
  intakeProgress.write(systemId, (current) => {
    const sources = current.sources || [];
    const known = sources.some((source) => source.id === id);

    return {
      ...current,
      sources: known
        ? sources.map((source) =>
            source.id === id ? { ...source, ...patch } : source,
          )
        : base
          ? [...sources, { ...base, ...patch }]
          : sources,
      returned: (current.returned || []).map((source) =>
        source.id === id ? { ...source, ...patch } : source,
      ),
    };
  });

export const getReturnedSources = (systemId) =>
  intakeProgress.read(systemId).returned || [];
