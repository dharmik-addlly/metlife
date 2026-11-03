import { createSessionStore } from "../../../util/sessionStore";
import { systemFiles } from "../../../data/mockData";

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

export const getReturnedSources = (systemId) =>
  intakeProgress.read(systemId).returned || [];
