import {
  clarificationQuestions,
  directoryUsers,
} from "../../../data/mockData";
import { answerChoice, isAnswerComplete } from "./contextProgress";

/** The person's name for a directory id, or null when nobody is recorded. */
export const personName = (id) =>
  directoryUsers.find((person) => person.id === id)?.name ?? null;

/** An item is handled once someone owns it and the next step is written down. */
export const isRecorded = (record) =>
  Boolean(record?.ownerId && record?.action?.trim());

/**
 * Everything Understanding leaves open, in one list: questions the owner
 * skipped or was not sure about, and the gaps and decisions inside topics.
 * The Understanding page records who handles each one; the Context Package
 * reads the same records, so both pages always agree.
 */
export function collectItems(topics, answers) {
  const unknowns = clarificationQuestions
    .filter((question) => {
      const answer = answers[question.id];
      const choice = answerChoice(answer);
      return (
        isAnswerComplete(answer) && (choice === "Skip" || choice === "Not sure")
      );
    })
    .map((question) => ({
      id: `question:${question.id}`,
      label: answerChoice(answers[question.id]),
      title: question.question,
      text: question.ifSkipped
        ? `What AIAE does: ${question.ifSkipped}`
        : question.reason,
      sources: question.sourceReferences ?? [],
    }));

  const decisions = topics.flatMap((topic) => [
    ...(topic.conflict
      ? [
          {
            id: `${topic.id}:conflict`,
            topic: topic.label,
            label: "Decision",
            title: topic.conflict.title,
            text: topic.conflict.detail,
            sources: topic.sources,
          },
        ]
      : []),
    ...(topic.pending ?? []).map((item) => ({
      id: `${topic.id}:${item.id}`,
      topic: topic.label,
      label: item.kind === "gap" ? "Gap" : "Decision",
      title: item.text,
      text: null,
      sources: item.sources ?? [],
    })),
  ]);

  return { unknowns, decisions };
}
