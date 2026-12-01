import { useEffect, useRef, useState } from "react";
import { personLabel } from "./contextDocument";

function Journey({ steps }) {
  return <ol className="mt-5 list-none space-y-4 p-0">{steps.map((step, index) => <li key={`${index}-${step.title}`} className="grid grid-cols-[28px_minmax(0,1fr)] gap-3"><span className="grid h-7 w-7 place-items-center rounded-ctl bg-blue-25 text-[12px] font-semibold tabular-nums text-blue-800">{index + 1}</span><div><h4 className="text-[14px] leading-6 font-semibold text-ink">{step.title}</h4><p className="mt-1 text-[13px] leading-6 text-ink-2">{step.text}</p></div></li>)}</ol>;
}

function Pending({ items = [], responsibilities = {} }) {
  return <div className="mt-4 space-y-4">
    <p className="text-[13px] leading-6 text-ink-2">Working assumptions keep the brief reviewable. Approval does not settle an unanswered policy, permission or business rule.</p>
    {items.length ? items.map((item) => <section key={item.id} className="rounded-ctl border border-line bg-n-25 p-4"><h4 className="text-[14px] leading-6 font-semibold text-ink">{item.title}</h4><p className="mt-1 text-[12px] leading-5 text-ink-3">Response: {item.responses?.map((response) => response.label).join(" · ") || "Not recorded"}</p><p className="mt-2 text-[13px] leading-6 text-ink-2">{item.reason}</p><p className="mt-2 text-[13px] leading-6 text-ink-2"><strong className="font-semibold text-ink">Working basis: </strong>{item.workingBasis}</p><p className="mt-2 text-[13px] leading-6 text-ink-2"><strong className="font-semibold text-ink">Confirm next: </strong>{item.confirmNext}</p></section>) : <p className="text-[13px] leading-6 text-ink-2">No unanswered clarification responses remain. Recorded responses still require the appropriate market review before use.</p>}
    {Object.keys(responsibilities).length > 0 && <details className="rounded-ctl border border-line p-4"><summary className="cursor-pointer text-[13px] font-semibold text-ink">Recorded owners and next actions</summary><dl className="mt-3 space-y-3">{Object.entries(responsibilities).map(([id, record]) => <div key={id} className="border-t border-line pt-3 first:border-0 first:pt-0"><dt className="text-[12px] font-medium text-ink">{id.replace(/^question:/, "")}</dt><dd className="mt-1 text-[13px] leading-6 text-ink-2">{personLabel(record.ownerId)} · {record.action || "Next action not recorded"}{record.priority ? ` · ${record.priority}` : ""}{record.treatment ? ` · ${record.treatment}` : ""}</dd></div>)}</dl></details>}
  </div>;
}

function SourceRegister({ documents = [] }) {
  return <div className="mt-4 space-y-3"><p className="text-[13px] leading-6 text-ink-2">Document titles retain their source wording. A draft, derived sample or listed reference is not an approved market policy. Missing ownership, version or permitted-use metadata stays unrecorded.</p><div className="overflow-x-auto rounded-ctl border border-line" role="region" aria-label="Context source register" tabIndex={0}><table className="w-full min-w-[700px] text-left text-[12px] leading-5"><thead className="bg-n-25 text-ink-3"><tr>{["Document / provenance", "Owner / version", "Permitted use", "Availability"].map((title) => <th key={title} scope="col" className="px-4 py-3 font-semibold">{title}</th>)}</tr></thead><tbody>{documents.map((doc) => <tr key={doc.id} className="border-t border-line"><th scope="row" className="max-w-[300px] px-4 py-3 font-normal"><span className="block break-words font-medium text-ink">{doc.name}</span><span className="mt-1 block text-ink-3">{doc.provenance}</span></th><td className="px-4 py-3 text-ink-2">{doc.owner || "Not recorded"}<span className="mt-1 block text-ink-3">Version {doc.version || "not recorded"}</span></td><td className="max-w-[170px] px-4 py-3 text-ink-2">{doc.permittedUse || "Not recorded"}</td><td className="max-w-[160px] px-4 py-3 text-ink-3">{doc.status}</td></tr>)}</tbody></table></div><details className="rounded-ctl border border-line p-4"><summary className="cursor-pointer text-[13px] font-semibold text-ink">Available input details</summary><div className="mt-3 space-y-4">{documents.filter((doc) => doc.attached).length ? documents.filter((doc) => doc.attached).map((doc) => <section key={doc.id}><h4 className="break-words text-[13px] font-semibold text-ink">{doc.name}</h4><p className="mt-1 whitespace-pre-wrap text-[13px] leading-6 text-ink-2">{doc.text || "A text preview is not recorded for this input. No extraction or document approval is implied."}</p></section>) : <p className="text-[13px] leading-6 text-ink-2">No matching source attachments are recorded. Catalogue references have not been presented as processed inputs.</p>}</div></details></div>;
}

function Block({ block }) {
  return <div className="space-y-3">{block.paragraphs?.map((text, index) => <p key={index} className="whitespace-pre-line text-[14px] leading-7 text-ink-2">{text}</p>)}{block.details?.map((detail, index) => <section key={index} className="pt-1"><h4 className="text-[14px] leading-6 font-semibold text-ink">{detail.title}</h4><p className="mt-1 whitespace-pre-line text-[14px] leading-7 text-ink-2">{detail.text}</p></section>)}{block.responses?.length > 0 && <div className="space-y-4 border-l-2 border-blue-200 pl-4">{block.responses.map((response) => <section key={response.id}><h4 className="text-[12px] leading-5 font-semibold text-blue-800">Saved market response · {response.title}</h4><p className="mt-1 whitespace-pre-line text-[14px] leading-7 text-ink">{response.text}</p></section>)}</div>}{block.sources?.length > 0 && <p className="text-[12px] leading-5 text-ink-3">Reference basis: {block.sources.join(" · ")}. Availability is recorded in the source register.</p>}</div>;
}

export default function ContextDocumentView({ document, kind }) {
  const sections = kind === "understanding" ? [...document.sections, { id: "pending", title: "What still needs confirmation", pending: document.pending }, { id: "documents", title: "Documents used", documents: document.documents }] : document.sections;
  const [active, setActive] = useState(sections[0]?.id);
  const jumping = useRef(null);
  const prefix = `context-${kind}-`;
  const sectionIds = sections.map((section) => section.id).join("|");
  useEffect(() => {
    const update = () => {
      if (jumping.current) return;
      const ids = sectionIds.split("|");
      let seen = ids[0];
      for (const id of ids) if ((window.document.getElementById(prefix + id)?.getBoundingClientRect().top ?? Infinity) <= 150) seen = id;
      const last = window.document.getElementById(prefix + ids.at(-1));
      if (last && last.getBoundingClientRect().bottom <= innerHeight + 4) seen = ids.at(-1);
      setActive((current) => current === seen ? current : seen);
    };
    const frame = requestAnimationFrame(update);
    window.document.addEventListener("scroll", update, { capture: true, passive: true });
    window.addEventListener("resize", update);
    return () => { cancelAnimationFrame(frame); clearTimeout(jumping.current); window.document.removeEventListener("scroll", update, true); window.removeEventListener("resize", update); };
  }, [prefix, sectionIds]);
  const jump = (id) => { setActive(id); clearTimeout(jumping.current); jumping.current = setTimeout(() => { jumping.current = null; }, 800); window.document.getElementById(prefix + id)?.scrollIntoView({ block: "start", behavior: "smooth" }); };
  const contents = <ol className="m-0 list-none space-y-1 p-0">{sections.map((section, index) => <li key={section.id}><button type="button" onClick={() => jump(section.id)} aria-current={active === section.id ? "location" : undefined} className={`flex w-full items-start gap-2 rounded-ctl px-2 py-2 text-left text-[12px] leading-5 ${active === section.id ? "bg-blue-25 font-semibold text-blue-800" : "text-ink-2 hover:bg-n-100"}`}><span className="w-5 shrink-0 tabular-nums">{index + 1}.</span><span>{section.title}</span></button></li>)}</ol>;
  return <div className="grid min-w-0 grid-cols-1 lg:grid-cols-[220px_minmax(0,1fr)] xl:grid-cols-[240px_minmax(0,1fr)]">
    <details className="border-b border-line px-5 py-4 lg:hidden"><summary className="cursor-pointer text-[13px] font-semibold text-ink">On this page</summary><nav aria-label="On this page" className="mt-3">{contents}</nav></details>
    <aside className="hidden min-w-0 border-r border-line lg:block"><nav aria-label="On this page" className="sticky top-28 max-h-[calc(100dvh-140px)] overflow-y-auto px-4 py-5"><p className="eyebrow mb-3">On this page</p>{contents}</nav></aside>
    <article className="mx-auto w-full min-w-0 max-w-[880px] px-5 sm:px-8 lg:px-9">
      {sections.map((section, index) => <section key={section.id} id={prefix + section.id} className="scroll-mt-36 border-b border-line py-7 last:border-0 [overflow-wrap:anywhere]"><h3 className="mb-3 text-[17px] leading-7 font-semibold tracking-[-0.01em] text-ink">{index + 1}. {section.title}</h3><Block block={section} />{section.blocks?.map((block, blockIndex) => <section key={block.id ?? blockIndex} className="mt-6 first:mt-0"><h4 className="mb-2 text-[14px] leading-6 font-semibold text-ink">{block.title}</h4><Block block={block} /></section>)}{section.id === "behaviour" && document.steps?.length > 0 && <Journey steps={document.steps} />}{section.steps?.length > 0 && <Journey steps={section.steps} />}{section.pending && <Pending items={section.pending} responsibilities={document.responsibilities} />}{section.documents && <SourceRegister documents={section.documents} />}</section>)}
    </article>
  </div>;
}
