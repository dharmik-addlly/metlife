import PreviewButton from "../../../util/PreviewButton";
import { detailKey, reviewDetailTabs } from "../../../util/reviewWorkspace";
import { showDockPane } from "../../../util/dockedPanels";
import { useCallback, useContext, useEffect, useId, useMemo, useState } from "react";
import { BookOpenIcon, ChatBubbleLeftRightIcon, DocumentTextIcon, PencilSquareIcon } from "@heroicons/react/24/outline";
import { Link, useParams, useSearchParams } from "react-router-dom";
import RequirementEditor from "./RequirementEditor";
import TestCaseEditor from "./TestCaseEditor";
import TestCaseSummary from "./TestCaseSummary";
import BoundedTable from "./BoundedTable";
import LifecycleActions from "./LifecycleActions";
import ReviewFindings from "./ReviewFindings";
import RequestChangesButton from "./RequestChangesButton";
import { requirementDetails, requirementPriorities } from "./requirementPriorities";
import Drawer from "../../../util/Drawer";
import FilterBar from "../../../util/FilterBar";
import { requirementNotes } from "./requirementNotes";
import { contextDecisionText } from "./reviewNotes";
import { SettingsPanel, SettingsTable } from "../../settings/SettingsPanel";
import { TabHeaderContext } from "../../Layout/TabHeaderContext";
import { titleizeKey } from "../../../features/systems/systemMappers";
import { useGetConversationQuery } from "../../../features/context/contextApi";
import { canReadCitation } from "../../../util/intake";
import { clarificationEvidence, clarificationSourceFiles, readClarificationList } from "../Context/clarificationFields";
import { conversationBlocks } from "./conversationBlocks";
import { savedRevisionLink } from "./stages";

const bold = (line) => line.split(/(\*\*[^*]+\*\*)/g).map((part, index) =>
  part.startsWith("**") ? <strong key={index}>{part.slice(2, -2)}</strong> : part,
);

function readBusinessUAT(value) {
  if (!value) return null;
  let uat;
  try { uat = JSON.parse(value); } catch { return null; }
  return typeof uat?.scenario === "string" && Array.isArray(uat.steps) &&
    uat.steps.every((step) => typeof step === "string") && typeof uat.expected_result === "string" ? uat : null;
}

function BusinessUAT({ value, summary }) {
  const uat = readBusinessUAT(value);
  if (!uat) return <p>Business UAT details are unavailable.</p>;
  return <section className="space-y-2 border-l-2 border-line pl-3" aria-label="Business UAT">
    <h4 className="font-semibold">Business UAT</h4>
    {uat.scenario !== summary && <p><strong>Scenario</strong> {uat.scenario}</p>}
    <ol className="list-decimal space-y-1 pl-5">
      {uat.steps.map((step, index) => <li key={index}>{step.replace(/^\s*\d+[.)]\s+/, "")}</li>)}
    </ol>
    <p><strong>Expected result</strong> {uat.expected_result}</p>
  </section>;
}

function revealScenario(node) {
  if (!node) return;
  // The dock sets the drawer width on mount, which can rewrap earlier stories.
  const frame = requestAnimationFrame(() => node.scrollIntoView({ block: "start", inline: "nearest", behavior: "instant" }));
  return () => cancelAnimationFrame(frame);
}

export function ReviewDocument({ value, caseSummary, scenarioId }) {
  return (
    <div className="space-y-2 break-words type-paragraph">
      {value.split("\n").filter((line) => line.trim()).map((line, index) => {
        if (line.startsWith("# ")) return <h3 key={index} className="type-section-title">{line.slice(2)}</h3>;
        if (line.startsWith("## ")) return <h3 key={index} className="border-b border-line pt-4 pb-2 type-section-title">{line.slice(3)}</h3>;
        if (line.startsWith("### ")) {
          const highlighted = scenarioId && line.startsWith(`### ${scenarioId} · `);
          return <h4 key={index} ref={highlighted ? revealScenario : undefined} aria-current={highlighted || undefined}
            className={`pt-2 font-semibold ${highlighted ? "bg-warning-50 text-warning-700" : "text-ink"}`}>{line.slice(4)}</h4>;
        }
        if (line.startsWith("- **Business UAT:** ")) return <BusinessUAT key={index} value={line.slice("- **Business UAT:** ".length)} summary={caseSummary} />;
        if (line.startsWith("- ")) return <p key={index} className="border-l-2 border-line pl-3">{bold(line.slice(2))}</p>;
        return <p key={index}>{bold(line)}</p>;
      })}
    </div>
  );
}

const followUpStatuses = {
  assumption: { label: "Assumption", tone: "warning" },
  conflict: { label: "Conflicting evidence", tone: "danger" },
  missing: { label: "Needs input", tone: "warning" },
  "open item": { label: "Decision needed", tone: "warning" },
};

const referencePattern =
  /\[((?:\\.|[^\\\]\n])+?)\s+\|\s+([\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12})\]/gi;

function readEvidence(value) {
  const references = new Map();
  const text = value.replace(referencePattern, (_, rawName, id) => {
    const name = rawName.replace(/\\([`*_<>()[\]])/g, "$1").trim();
    references.set(id, { id, name });
    return "";
  });
  return { text, references: [...references.values()] };
}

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

function EvidenceList({ evidence, files = [], onOpenFile, understandingId, understandingPath, answers, onOpenAnswer, answerFallback = "Clarification answer" }) {
  return (
    <ul className="mt-2 flex min-w-0 max-w-full list-none flex-wrap gap-2 p-0">
      {evidence.map(({ id, name, alias }) => {
        const file = files.find((item) => item.id === id);
        const answer = name === "Conversation answer" && answers?.get(id);
        const className = "inline-flex min-w-0 max-w-full items-start gap-1.5 rounded-md border border-line bg-surface px-2.5 py-1.5 text-left text-[13px] [overflow-wrap:anywhere]";
        const fileLabel = file && <>
          <DocumentTextIcon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span className="min-w-0 [overflow-wrap:anywhere]" title={file.name}>
            {alias ?? file.name}
          </span>
        </>;
        return (
          <li key={id} className="min-w-0 max-w-full">
            {answer ? (
              <button type="button" aria-haspopup="dialog" onClick={() => onOpenAnswer(id)}
                className={`${className} text-primary-ink hover:bg-blue-25`}>
                <ChatBubbleLeftRightIcon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span className="min-w-0">{answer.label}</span>
              </button>
            ) : file?.href ? (
              <Link to={file.href} className={`${className} text-primary-ink hover:bg-blue-25`}>
                {fileLabel}
              </Link>
            ) : file ? (
              <button type="button" onClick={() => onOpenFile(file)} className={`${className} text-primary-ink hover:bg-blue-25`}>
                {fileLabel}
              </button>
            ) : id === understandingId && understandingPath ? (
              <Link to={understandingPath} className={`${className} text-primary-ink hover:bg-blue-25`}>Reviewed understanding</Link>
            ) : (
              <span className={className}><span className="min-w-0">{name === "Conversation answer" ? answerFallback : name}</span></span>
            )}
          </li>
        );
      })}
    </ul>
  );
}

export function GroundedReply({ body, files, onOpenFile, summary, primarySourceId }) {
  const { systemId } = useParams();
  const { text, references: allReferences } = readEvidence(body);
  const references = summary ? allReferences.filter(({ id }) => id !== primarySourceId) : allReferences;
  const answer = summary ?? (references.length
    ? text.replace(/^\s*\*{0,2}Sources:\*{0,2}\s*$/gim, "").replace(/ +([.,;])/g, "$1").trim()
    : text);
  const blocks = conversationBlocks(answer);
  const versionFiles = references.flatMap(({ id, name }) => {
    const href = savedRevisionLink(systemId, name);
    return href ? [{ id, name, href }] : [];
  });
  const evidenceFiles = [...versionFiles, ...(files ?? [])];
  return <>
    <div className={`space-y-2 leading-6 [overflow-wrap:anywhere] ${summary ? "text-[15px] text-ink" : "text-sm text-ink-2"}`}>
      {blocks.map((block, index) => <ReplyBlock key={index} block={block} />)}
    </div>
    {references.length > 0 && (summary ? <details className="text-xs text-ink-2">
      <summary className="w-fit cursor-pointer">Supporting sources ({references.length})</summary>
      <EvidenceList evidence={references} files={evidenceFiles} onOpenFile={onOpenFile} />
    </details> : <div className="mt-3 border-t border-line pt-2">
      <p className="hint font-medium">Sources</p>
      <EvidenceList evidence={references} files={evidenceFiles} onOpenFile={onOpenFile} />
    </div>)}
  </>;
}

function ReplyBlock({ block }) {
  if (block.type === "suggestion") {
    return <div className="my-1 min-w-0 rounded-ctl border border-line bg-n-25">
      <p className="px-3 pt-3 pb-2 text-sm leading-5 font-medium text-ink">{bold(block.question)}</p>
      <div className="border-t border-line px-3 py-2.5">
        <p className="mb-1 text-xs leading-4 font-semibold text-ink-2">Suggested answer</p>
        <p className="text-sm leading-[1.375rem] text-ink">{bold(block.answer)}</p>
      </div>
    </div>;
  }
  if (block.type === "heading") {
    const Title = block.level <= 2 ? "h3" : "h4";
    return <Title className="mt-4 text-sm leading-5 font-semibold text-ink first:mt-0">{bold(block.text)}</Title>;
  }
  if (block.items) {
    const List = block.type === "ordered" ? "ol" : "ul";
    return <List start={List === "ol" ? block.start : undefined}
      className={`space-y-1 pl-5 ${List === "ol" ? "list-decimal" : "list-disc"}`}>
      {block.items.map((item, index) => <li key={index}>{bold(item)}</li>)}
    </List>;
  }
  if (block.type === "code") {
    const label = block.language === "mermaid" ? "Diagram source" : "Code block";
    const code = <pre className="max-h-64 overflow-auto overscroll-contain rounded-ctl border border-line bg-n-25 p-3 text-xs leading-5"
      tabIndex={0} aria-label={label}><code>{block.lines}</code></pre>;
    return block.language === "mermaid" || block.lines.split("\n").length > 8
      ? <details><summary className="cursor-pointer py-1 font-medium text-primary-ink">{label}</summary>{code}</details>
      : code;
  }
  if (block.type === "table") {
    const table = <div className="max-h-64 min-w-0 max-w-full overflow-auto overscroll-contain rounded-ctl border border-line"
      role="region" aria-label="Table in AIAE reply" tabIndex={0}>
      <table className="w-full border-collapse text-left text-xs leading-5">
        <thead className="sticky top-0 bg-n-25 text-ink"><tr>
          {block.header.map((cell, index) => <th scope="col" key={index} className="border-b border-line px-2.5 py-2 font-semibold whitespace-nowrap">{bold(cell)}</th>)}
        </tr></thead>
        <tbody className="divide-y divide-line">
          {block.rows.map((row, rowIndex) => <tr key={rowIndex}>
            {row.map((cell, colIndex) => <td key={colIndex} className="min-w-20 px-2.5 py-2 align-top">{bold(cell)}</td>)}
          </tr>)}
        </tbody>
      </table>
    </div>;
    return block.rows.length > 8 ? <details>
      <summary className="cursor-pointer py-1 font-medium text-primary-ink">View table · {block.rows.length} rows</summary>{table}
    </details> : table;
  }
  return <p>{bold(block.text)}</p>;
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

const parseField = (body, field) =>
  body.split("\n").find((line) => line.startsWith(`- **${field}:** `))?.slice(field.length + 8);

function caseRow(row) {
  const field = (key) => parseField(row.body, key);
  return {
    ...row,
    audience: field("Audience"),
    mandatory: field("Mandatory"),
    workflow: field("Business workflow"),
    uat: field("Audience") === "business" && readBusinessUAT(field("Business UAT")),
    blocked: /^- Blocked until:/m.test(row.body),
  };
}

function CaseFilters({ rows, filters, onChange }) {
  const workflows = [...new Set(rows.map((row) => row.workflow).filter(Boolean))].sort();
  const fields = [
    {
      key: "audience", label: "Audience", type: "select", wide: true,
      options: [{ id: "", label: "All audiences" }, { id: "business", label: "Business" }, { id: "technical", label: "Technical" }],
    },
    {
      key: "mandatory", label: "Mandatory or optional", type: "select", wide: true,
      options: [{ id: "", label: "All cases" }, { id: "Yes", label: "Mandatory" }, { id: "No", label: "Optional" }],
    },
    {
      key: "workflow", label: "Business workflow", type: "select", wide: true,
      options: [{ id: "", label: "All workflows" }, ...workflows],
    },
  ];
  const clear = () => onChange({});
  return <>
    {Object.values(filters).some(Boolean) && (
      <button type="button" className="link-btn hidden text-[13px] @sm:inline-flex" onClick={clear}>Clear filters</button>
    )}
    <FilterBar fields={fields} value={filters} width={340}
      onChange={(key, value) => onChange({ ...filters, [key]: value })} onClear={clear} />
  </>;
}

function BusinessCaseDetails({ row, summary }) {
  const setup = row.body.indexOf("- **Preconditions:**");
  const steps = row.body.indexOf("- **Steps:**");
  if (setup < 0 || steps < setup) return <ReviewDocument value={row.body} caseSummary={summary} />;
  const metadata = row.body.slice(0, setup).replace(/^- \*\*Business UAT:\*\* .*$/m, "");
  return <div className="space-y-4">
    <ReviewDocument value={row.body.slice(setup, steps)} />
    <BusinessUAT value={parseField(row.body, "Business UAT")} summary={summary} />
    <details className="border-t border-line pt-3">
      <summary className="cursor-pointer font-semibold text-primary-ink">Technical steps and traceability</summary>
      <ReviewDocument value={metadata + row.body.slice(steps)} />
    </details>
  </div>;
}

const readScenario = (match) => ({
  scenario_id: match[1],
  title: match[2],
  given: parseField(match[3], "Given"),
  when: parseField(match[3], "When"),
  then: parseField(match[3], "Then"),
});

function reviewSections(value) {
  return value.split(/^## /m).slice(1).map((section) => {
    const lineEnd = section.indexOf("\n") < 0 ? section.length : section.indexOf("\n");
    const heading = section.slice(0, lineEnd);
    const [id, ...name] = heading.split(" · ");
    return { id, name: name.join(" · "), heading, body: section.slice(lineEnd + 1) };
  });
}

function ReviewRowDetails({ row, cases, caseReviewStatus, scenarioId }) {
  if (!cases) return <>
    <h3 className="type-section-title mb-4">{row.name}</h3>
    <ReviewDocument value={requirementDetails(row.body)} scenarioId={scenarioId} />
  </>;
  const description = parseField(row.body, "Description") || row.uat?.scenario || row.name;
  const body = row.body.replace(/^- \*\*Description:\*\* .*$/m, "");
  return <>
    <TestCaseSummary name={row.name} description={description} reviewStatus={caseReviewStatus} />
    {row.uat ? <BusinessCaseDetails key={row.id} row={{ ...row, body }} summary={description} />
      : <ReviewDocument value={body} />}
  </>;
}

export function ReviewTable({ value, artifact, cases = false, caseReviewStatus, draftValue, draftChanges = [], showChanges, onEdit, onDelete, caseActionsDisabled = false, onRequestChanges, linkedId, linkedRequirementId, reviewAttachments = [] }) {
  const tabHeader = useContext(TabHeaderContext);
  const [searchParams] = useSearchParams();
  const linkedSupport = searchParams.get("section");
  const detailId = linkedId || (!linkedSupport ? linkedRequirementId : undefined);
  const [selection, setDetailSelection] = useState(() => detailId ? { id: detailId, editing: false }
    : linkedSupport ? { support: linkedSupport } : null);
  const detailTabs = reviewDetailTabs(reviewAttachments);
  const setSelection = useCallback((next) => {
    setDetailSelection(next);
    showDockPane("details");
  }, []);
  useEffect(() => {
    if (!detailId && !linkedSupport) return;
    const timer = setTimeout(() => setDetailSelection(detailId ? { id: detailId, editing: false } : { support: linkedSupport }), 0);
    return () => clearTimeout(timer);
  }, [detailId, linkedSupport]);
  const sections = reviewSections(value);
  const [filters, setFilters] = useState({});
  const isRow = (section) => (cases ? /^TC-\d+$/ : /^REQ-\d+$/).test(section.id);
  const rows = sections.filter(isRow).map((row) => cases ? caseRow(row) : row);
  const appendices = sections.filter((section) => !isRow(section));
  const selected = rows.find((row) => row.id === selection?.id);
  const noteSections = appendices.filter((section) => /^(assumptions|open questions)$/i.test(section.heading.trim()));
  const sourceSection = appendices.find((section) => /^evidence source$/i.test(section.heading.trim()));
  const overviewTitle = cases ? "Test cases" : "Requirements";
  const repeatsTab = Boolean(tabHeader?.title &&
    overviewTitle.toLowerCase() === tabHeader.title.trim().toLowerCase());
  const support = selection?.support === overviewTitle
    ? { heading: overviewTitle, body: value, overview: true }
    : noteSections.find((section) => section.heading === selection?.support);
  const notes = support?.overview ? [] : requirementNotes(support?.body);
  const editingRow = selection?.editing && draftValue
    ? reviewSections(draftValue).find((row) => row.id === selection.id) ?? selected : selected;
  const besideConversation = Boolean(selected && selected.id === linkedRequirementId);
  const draftChange = (id) => draftChanges.find((change) => change.requirement_id === id);
  const select = (row, editing = false) => setSelection({ id: row.id, editing, changeId: draftChange(row.id)?.change_id ?? null });
  const editable = (row) => onEdit && (cases ||
    (parseField(row.body, "Description") && requirementPriorities[parseField(row.body, "Priority")]));
  const editorOpen = selection?.editing || selection?.deleting;
  const caseActionHint = caseActionsDisabled ? "Wait for the active project run to finish." : undefined;
  const finishEdit = async (row, patch) => {
    if (selection.deleting) await onDelete(row);
    else await onEdit(row, cases ? patch : { ...patch, draft_change_id: selection.changeId });
    setSelection(null);
  };
  const editorRow = (row) => ({
    ...row,
    priority: parseField(row.body, "Priority"),
    description: row.body.match(/^- \*\*Description:\*\* ([\s\S]*?)(?=^- \*\*Evidence:\*\*)/m)?.[1].trim() ??
      parseField(row.body, "Description"),
    scenarios: [...row.body.matchAll(/^### (REQ-\d+-SC-\d+) · [^\n]*? · ([^\n]+)\n([\s\S]*?)(?=^### |(?![\s\S]))/gm)]
      .map(readScenario).filter(({ given, when, then }) => given && when && then),
  });
  const findings = !cases && <ReviewFindings artifact={artifact} label="Unresolved business requirements issues"
    renderKey={(key, scenarioId) => {
      const story = rows.find(({ id }) => id === key || key.startsWith(id + "-SC-"));
      const reference = scenarioId && scenarioId !== key ? `${key} · ${scenarioId}` : key;
      return story ? <button type="button" className="link text-left" aria-label={`View affected story ${reference}`}
        onClick={() => setSelection({ id: story.id, scenarioId })}>{reference} · {story.name}</button> : reference;
    }} />;
  if (!rows.length) return <section className="card p-6">{findings}<div className="mb-4 flex flex-wrap items-center justify-between gap-3 empty:hidden">{!repeatsTab && <h3 className="font-semibold">{overviewTitle}</h3>}<LifecycleActions /></div><ReviewDocument value={value} /></section>;
  const visible = cases ? rows.filter((row) =>
    Object.entries(filters).every(([key, filter]) => !filter || row[key] === filter)) : rows;
  const tableRows = visible.map((row) => {
    const type = parseField(row.body, cases ? "Category" : "Type");
    const priority = parseField(row.body, "Priority");
    const badge = requirementPriorities[priority];
    const recommendation = !cases && parseField(row.body, "AIAE recommendation");
    const count = (row.body.match(/^### REQ-\d+-SC-\d+/gm) ?? []).length;
    return (
      <tr key={row.id} className="border-b border-line last:border-0 hover:bg-blue-25">
        <th scope="row" className="px-5 py-3 text-left">
          <p className="text-[14px] leading-5 font-semibold text-ink">{row.uat?.scenario || row.name}</p>
          <span className="mt-1 block font-mono text-[12px] leading-4 font-normal text-ink-3">{row.id}{row.workflow && ` · ${row.workflow}`}</span>
          {row.blocked && <span className="tag mt-1" data-tone="warning">Blocked</span>}
          {showChanges && draftChange(row.id) && <span className="tag mt-1" data-tone="info">Changed</span>}
        </th>
        <td className="px-5 py-3 text-[13px] text-ink-2">{type ? titleizeKey(type) : "—"}</td>
        {cases && <td className="px-5 py-3 text-[13px] text-ink-2">
          {row.audience ? titleizeKey(row.audience) : "—"}
          <span className="block text-xs text-ink-3">{row.mandatory === "Yes" ? "Mandatory" : row.mandatory === "No" ? "Optional" : "—"}</span>
        </td>}
        {!cases && <td className="px-5 py-3 text-[13px] text-ink-2">
          {priority ? <span className="tag" data-tone={badge?.tone}>{badge?.label ?? titleizeKey(priority)}</span> : "—"}
          {recommendation && <span className="mt-1 block text-xs text-ink-3" title={recommendation}>AIAE suggested</span>}
        </td>}
        <td className="px-5 py-3 text-[13px] text-ink-2">{cases ? parseField(row.body, "Requirements") ?? "—" : `${count} ${count === 1 ? "check" : "checks"}`}</td>
        <td className="px-5 py-3 text-[13px] text-ink-2"><div className="flex items-center justify-end gap-1 whitespace-nowrap">
          <PreviewButton label="View details" name={row.id} ariaLabel={`View details for ${row.id}`} onClick={() => select(row)} />
          {editable(row) && <button type="button" className="icon-btn" aria-label={`Edit ${row.id}`} onClick={() => select(row, true)}
            disabled={caseActionsDisabled} title={caseActionHint}>
            <PencilSquareIcon className="h-4 w-4" aria-hidden="true" />
          </button>}
        </div></td>
      </tr>
    );
  });
  return (
    <>
      {cases ? <SettingsPanel title="Test cases" description={
        <span aria-live="polite" aria-atomic="true" className="tabular-nums">
          {visible.length !== rows.length && `${visible.length} of `}{rows.length} {rows.length === 1 ? "test case" : "test cases"}
        </span>}
        className="@container [&_thead_th:last-child]:text-right [&>div:first-child]:items-center"
        actions={<><CaseFilters rows={rows} filters={filters} onChange={setFilters} /><LifecycleActions /></>}>
        {visible.length ? <BoundedTable noun={visible.length === 1 ? "test case" : "test cases"} fillViewport><SettingsTable head={["Test case", "Type", "Audience", "Requirements", "Actions"]}>{tableRows}</SettingsTable></BoundedTable>
          : <p role="status" className="p-5 text-ink-2">No test cases match these filters.</p>}
      </SettingsPanel> : <section aria-label="Business requirements" className="card overflow-hidden [&_thead_th:last-child]:text-right">
        {findings}
        <div className="flex flex-wrap justify-end gap-2 border-b border-line px-4 py-3 empty:hidden">
          <LifecycleActions />
        </div>
        <BoundedTable noun="requirements" fillViewport><SettingsTable head={["Requirement", "Type", "Priority", "Acceptance criteria", "Actions"]}>
          {tableRows}
        </SettingsTable></BoundedTable>
      </section>}
      {cases ? appendices.map((section) => (
        <details key={section.heading} className="card p-4">
          <summary className="cursor-pointer font-semibold">{section.heading}</summary>
          <div className="mt-2"><ReviewDocument value={section.body} /></div>
        </details>
      )) : appendices.filter((section) => !noteSections.includes(section) && section !== sourceSection).map((section) => (
        <section key={section.heading} className="card px-5 py-4">
          <h3 className="text-[13px] leading-5 font-semibold text-ink">{section.heading}</h3>
          <div className="mt-2"><ReviewDocument value={section.body} /></div>
        </section>
      ))}
      {(support || selected) && (
        <Drawer reviewDetails title={support ? support.heading : selection.deleting ? "Delete test case" : selection.editing
          ? cases ? "Edit test case" : "Edit requirement"
          : cases ? "Test case details" : "Requirement details"}
          description={selected?.id} onClose={() => setSelection(null)}
          besidePanel={besideConversation}
          header={detailTabs.length > 0 ? <div role="tablist" aria-label="Review details" className="flex gap-1 overflow-x-auto">
            {detailTabs.map((tab) => <button key={detailKey(tab)} type="button" role="tab"
              aria-selected={detailKey(tab) === detailKey(selection)}
              onClick={() => setSelection({ ...tab, editing: false, deleting: false })}
              className={`shrink-0 rounded-ctl px-3 py-2 text-[12px] font-medium ${detailKey(tab) === detailKey(selection)
                ? "bg-blue-25 text-primary-ink" : "text-ink-2 hover:bg-n-25"}`}>
              {tab.support ?? tab.id}
            </button>)}
          </div> : undefined}
          footer={support ? (onRequestChanges ? <RequestChangesButton
            onClick={() => onRequestChanges({ support: support.heading, onView: () => setSelection({ support: support.heading }) })} /> : undefined) : !editorOpen && (editable(selected) || onRequestChanges || onDelete) ? <>
            {onDelete && <button type="button" className="btn btn--secondary mr-auto text-danger-700"
              disabled={caseActionsDisabled} title={caseActionHint}
              onClick={() => setSelection({ id: selected.id, deleting: true })}>Delete</button>}
            {onRequestChanges && <RequestChangesButton
              onClick={() => onRequestChanges({ ...selected, onView: () => setSelection({ id: selected.id }) })} />}
            {editable(selected) && <button type="button" className="btn btn--primary" onClick={() => select(selected, true)}
              disabled={caseActionsDisabled} title={caseActionHint}>{cases ? "Edit test case" : "Edit requirement"}</button>}
          </> : undefined}>
          {support ? <>
            {notes.length ? <ol className="m-0 list-none divide-y divide-line p-0">
              {notes.map((note, index) => <li key={index} className="flex items-start gap-3 py-4 first:pt-0 last:pb-0">
                <span className="grid h-7 min-w-8 shrink-0 place-items-center rounded-ctl bg-blue-25 px-1.5 text-[12px] font-semibold text-blue-800">{/^open questions$/i.test(support.heading.trim()) ? `Q${index + 1}` : index + 1}</span>
                <p className="min-w-0 whitespace-pre-wrap break-words type-paragraph">{bold(note)}</p>
              </li>)}
            </ol> : <ReviewDocument value={support.body} />}
          </> : <>
          {editorOpen && cases ? <TestCaseEditor row={selected} deleting={selection.deleting}
            onSave={finishEdit} onCancel={() => select(selected)} />
            : selection.editing && editable(selected) ? <RequirementEditor row={editorRow(editingRow)}
            onSave={finishEdit}
            onCancel={() => select(selected)} />
            : <ReviewRowDetails row={selected} cases={cases} caseReviewStatus={caseReviewStatus} scenarioId={selection.scenarioId} />}
          </>}
        </Drawer>
      )}
    </>
  );
}
