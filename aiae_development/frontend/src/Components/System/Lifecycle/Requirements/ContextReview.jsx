import { readEvidence } from "./contextEvidence.js";
import { bold } from "../Shared/reviewFormatting.js";
import { EvidenceList, ReviewDocument } from "../Shared/ReviewDocument.jsx";
import { useId, useMemo, useState } from "react";
import { BookOpenIcon } from "@heroicons/react/24/outline";
import LifecycleActions from "../Shared/LifecycleActions.jsx";
import Drawer from "../../../../util/Drawer.jsx";
import { contextDecisionText } from "../Shared/reviewNotes.js";
import { useGetConversationQuery } from "../Shared/state/contextApi.js";
import { canReadCitation } from "../../../../util/intake.js";
import { clarificationEvidence, clarificationSourceFiles, readClarificationList } from "./clarificationFields.js";

const followUpStatuses = {
  assumption: { label: "Assumption", tone: "warning" },
  conflict: { label: "Conflicting evidence", tone: "danger" },
  missing: { label: "Needs input", tone: "warning" },
  "open item": { label: "Decision needed", tone: "warning" },
};

function statementFromLine(line, aliases) {
  const { text, references } = readEvidence(line);
  const resolved = text.replace(/(?: +\[source \d+\])+ *$/g, (tail) => tail.replace(/\[source \d+\]/g, (key) => {
    const reference = aliases.get(key);
    if (!reference) return key;
    if (!references.some(({ id }) => id === reference.id)) {
      references.push({ ...reference, alias: key });
    }
    return "";
  }));
  const body = resolved.trim().replace(/^-\s+/, "");
  const statusMatch = body.match(/^\*\*([^*]+):\*\*\s*/);
  const status = statusMatch?.[1].toLowerCase();
  const badge = followUpStatuses[status];
  const evidenceLabel = ["source:", "reviewed understanding:", "formal answer:", "project note:"].includes(body.toLowerCase());
  const statement = status === "open item" ? contextDecisionText(line)
    : evidenceLabel && references.length ? "" : badge || status === "supported" ? body.slice(statusMatch[0].length) : body;
  const permission = status === "supported" && statement.match(/^Permission · (.+?) · (.+?) · (.+)$/);
  return {
    text: statement,
    openItem: status === "open item",
    permission: permission ? permission.slice(1) : null,
    badge,
    references,
  };
}

function PermissionRow({ fields, references, evidenceProps }) {
  return (
    <dl className="grid gap-2 text-ui sm:grid-cols-4">
      {["Role", "Action", "Scope"].map((label, index) => (
        <div key={label} className="min-w-0">
          <dt className="type-caption">{label}</dt>
          <dd className="wrap-anywhere">{fields[index]}</dd>
        </div>
      ))}
      <div className="min-w-0">
        <dt className="type-caption">Source</dt>
        <dd><EvidenceList evidence={references} {...evidenceProps} /></dd>
      </div>
    </dl>
  );
}

function AnswerDetails({ entry, files, onOpenFile, onClose }) {
  const { answer, question, label } = entry;
  const visible = files.filter((file) => canReadCitation(file) && (file.href || onOpenFile));
  const cited = clarificationSourceFiles(
    readClarificationList(question.question_source_references_text, question.source_references),
    visible, question.created_at,
  );
  const attached = visible.filter((file) => answer.artifact_ids?.includes(file.artifactId));
  return <Drawer title="Clarification answer" description={label} onClose={onClose} width={460}>
    <div className="space-y-5 text-ui [overflow-wrap:anywhere]">
      <div><h3 className="type-caption">Question</h3>
        <p className="mt-1 font-medium">{question.body}</p></div>
      <div className="rounded-ctl border border-line bg-n-25 p-3">
        <h3 className="type-caption">Saved answer</h3>
        <p className="mt-1 whitespace-pre-wrap">{answer.body}</p>
      </div>
      {question.question_reason && <div><h3 className="type-caption">Why we asked</h3>
        <p className="mt-1">{question.question_reason}</p></div>}
      {cited.length > 0 && <div><h3 className="type-caption">Question sources</h3>
        <EvidenceList evidence={cited} files={cited} onOpenFile={onOpenFile} /></div>}
      {attached.length > 0 && <div><h3 className="type-caption">Answer attachments</h3>
        <EvidenceList evidence={attached} files={attached} onOpenFile={onOpenFile} /></div>}
    </div>
  </Drawer>;
}

export function ContextReviewDocument({ value, files = [], onOpenFile, understandingId, understandingPath, systemId, conversationId,
  decisions, onOpenDecision }) {
  const anchor = useId();
  const byText = new Map(decisions?.map((note) => [note.text, note]));
  const [answerId, setAnswerId] = useState(null);
  const { currentData, isFetching, isError, refetch } = useGetConversationQuery(
    { systemId, conversationId },
    { skip: !conversationId || !systemId || !/\[Conversation answer\s+\|/.test(value), refetchOnMountOrArgChange: true },
  );
  const messages = isError ? undefined : currentData?.messages?.items;
  const answers = useMemo(() => clarificationEvidence(messages), [messages]);
  const selectedAnswer = answers.get(answerId);
  const openable = new Set(files.filter((file) => file.href || onOpenFile).map((file) => file.id));
  if (understandingId && understandingPath) openable.add(understandingId);
  const blocks = value.split(/^##\s+/m).slice(1);
  const aliases = new Map();
  const register = blocks.find((block) => block.startsWith("Source register\n"));
  for (const entry of register?.split("\n") ?? []) {
    const key = entry.match(/^- (?:Source|Formal answer|Project note): (\[source \d+\]) /)?.[1];
    const reference = readEvidence(entry).references[0];
    if (key && reference) aliases.set(key, reference);
  }
  const sections = blocks.map((section, index) => {
    const [heading, ...lines] = section.split("\n");
    return {
      heading: heading.trim(),
      id: `${anchor}-section-${index + 1}`,
      statements: lines.filter((line) => line.trim()).map((line) => statementFromLine(line, aliases)).map((row) => ({
        ...row,
        references: row.references.filter(({ id, name }) =>
          openable.has(id) || name === "Conversation answer" || name === "Conversation note"),
      })).filter((row) => row.text || row.references.length > 0),
    };
  }).filter(({ statements }) => statements.length > 0);
  if (!blocks.length) {
    return <section className="card p-6">
      <div className="mb-3 flex flex-wrap justify-end gap-2 empty:hidden"><LifecycleActions /></div>
      <ReviewDocument value={value} />
    </section>;
  }
  if (!sections.length) return null;
  const evidenceProps = {
    files, onOpenFile, understandingId, understandingPath, answers, onOpenAnswer: setAnswerId,
    answerFallback: isFetching ? "Loading answer…" : "Answer unavailable",
  };

  return (
    <div className="@container min-w-0">
      <div className="mb-3 flex flex-wrap justify-end gap-2 empty:hidden"><LifecycleActions /></div>
      {selectedAnswer && <AnswerDetails key={answerId} entry={selectedAnswer} files={files}
        onOpenFile={onOpenFile} onClose={() => setAnswerId(null)} />}
      {isError && <p role="alert" className="mb-3 text-ui text-danger-700">
        Clarification answers could not be loaded. <button type="button" className="link" onClick={refetch}>Retry</button>
      </p>}
      <div className="grid min-w-0 items-start gap-4 @min-[48rem]:grid-cols-[minmax(0,180px)_minmax(0,1fr)]">
        <nav aria-label="On this page" className="card min-w-0 p-4 @min-[48rem]:sticky @min-[48rem]:top-0 @min-[48rem]:max-h-[calc(100dvh-180px)] @min-[48rem]:overflow-y-auto">
          <p className="eyebrow">On this page</p>
          <ul className="mt-2 flex list-none flex-wrap gap-x-4 gap-y-1 p-0 @min-[48rem]:flex-col @min-[48rem]:gap-1">
            {sections.map(({ id, heading }) => (
              <li key={id} className="min-w-0 max-w-full">
                <a href={`#${id}`} className="block rounded-ctl px-2 py-1.5 text-[13px] leading-5 text-ink-2 [overflow-wrap:anywhere] hover:bg-blue-25 hover:text-primary-ink">
                  {heading === "Source register" ? "Sources" : heading}
                </a>
              </li>
            ))}
          </ul>
        </nav>

        <div className="min-w-0 space-y-3">
          {sections.map(({ id, heading, statements }) => {
            const evidence = [...new Map(statements.flatMap((item) => item.references).map((item) => [item.id, item])).values()];
            const rows = statements.filter((item) => item.text);
            const sourceRegister = heading === "Source register";
            // A section-wide list is sufficient only when every point cites the same sources.
            const sharedEvidence = rows.every((row) =>
              new Set(row.references.map((ref) => ref.id)).size === evidence.length);
            return (
              <section key={id} id={id} aria-labelledby={`${id}-title`}
                className="card scroll-mt-3 p-4 target:border-blue-300">
                <h3 id={`${id}-title`} className="type-section-title [overflow-wrap:anywhere]">
                  {sourceRegister ? "Sources" : heading}
                </h3>
                {rows.length > 0 && (
                  <ul className="mt-3 list-none divide-y divide-line p-0">
                    {rows.map((row, index) => {
                      const decision = row.openItem && byText.get(row.text);
                      return <li key={index} className="py-3 first:pt-0 last:pb-0">
                        {decision && onOpenDecision
                          ? <button type="button" className="tag mb-1.5 cursor-pointer hover:underline"
                            data-tone={decision.answer ? "success" : row.badge.tone}
                            onClick={() => onOpenDecision(decision)}>
                            {decision.answer ? "Answer saved" : row.badge.label}
                          </button>
                          : row.badge && <span className="tag mb-1.5" data-tone={row.badge.tone}>{row.badge.label}</span>}
                        {row.permission
                          ? <PermissionRow fields={row.permission} references={row.references} evidenceProps={evidenceProps} />
                          : <p className="max-w-[80ch] break-words type-paragraph">{bold(row.text)}</p>}
                        {!row.permission && !sharedEvidence && row.references.length > 0 && !sourceRegister && (
                          <details className="mt-1.5 text-[12px] text-ink-3">
                            <summary className="cursor-pointer">Sources for this point</summary>
                            <EvidenceList evidence={row.references} {...evidenceProps} />
                          </details>
                        )}
                      </li>;
                    })}
                  </ul>
                )}
                {sourceRegister && <EvidenceList evidence={evidence} {...evidenceProps} />}
                {!sourceRegister && evidence.length > 0 && (
                  <details className="mt-4 border-t border-line pt-3 text-[13px] text-ink-2">
                    <summary className="cursor-pointer font-medium">
                      <BookOpenIcon className="mr-1 inline h-4 w-4 text-ink-3" aria-hidden="true" />
                      {evidence.length} {evidence.length === 1 ? "source" : "sources"}
                    </summary>
                    <EvidenceList evidence={evidence} {...evidenceProps} />
                  </details>
                )}
              </section>
            );
          })}
        </div>
      </div>
    </div>
  );
}
