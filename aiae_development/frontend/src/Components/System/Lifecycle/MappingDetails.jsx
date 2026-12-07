import { useId } from "react";
import { titleizeKey } from "../../../features/systems/systemMappers";

function Value({ value }) {
  if (value == null || value === "") return <span className="text-ink-3">—</span>;
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (Array.isArray(value)) return value.length ? <ul className="m-0 list-disc space-y-1.5 pl-4">{value.map((item, index) => <li key={index}><Value value={item} /></li>)}</ul> : <span className="text-ink-3">—</span>;
  if (typeof value === "object") return <dl className="space-y-3">{Object.entries(value).map(([key, item]) => <div key={key}><dt className="text-[12px] font-medium text-ink-3">{titleizeKey(key)}</dt><dd className="mt-1"><Value value={item} /></dd></div>)}</dl>;
  return <span className="whitespace-pre-wrap [overflow-wrap:anywhere]">{String(value)}</span>;
}

function ExtraFields({ value, known }) {
  const extra = Object.fromEntries(Object.entries(value).filter(([key]) => !known.includes(key)));
  return Object.keys(extra).length ? <div className="mt-4 border-t border-line pt-4"><Value value={extra} /></div> : null;
}

function Entry({ label, children }) {
  return <div><dt className="text-[12px] leading-5 font-medium text-ink-3">{label}</dt><dd className="mt-1 text-[14px] leading-6 text-ink-2">{children}</dd></div>;
}

function References({ items = [] }) {
  return <details className="mt-4 border-t border-line pt-3">
    <summary className="cursor-pointer text-[12px] leading-5 font-medium text-ink-3">Source references</summary>
    <div className="mt-2 text-[13px] leading-6 text-ink-2"><Value value={items} /></div>
  </details>;
}

function Identifiers({ values = [] }) {
  return values.length ? <div className="flex flex-wrap gap-1.5">{values.map((id, index) => <span key={`${id}-${index}`} className="tag h-auto min-h-[22px] max-w-full whitespace-normal break-all py-0.5 font-mono leading-4">{id}</span>)}</div> : <Value value={values} />;
}

export default function MappingDetails({ value }) {
  const prefix = useId();
  const extra = Object.entries(value).filter(([key]) => !["design_rationale", "target_entities", "mappings", "unmapped_fields", "feature_feasibility", "unresolved_questions"].includes(key));
  const sections = [
    ["rationale", "Design rationale"], ["targets", "Target entities"], ["rules", "Mapping rules"],
    ["unmapped", "Unmapped fields"], ["feasibility", "Feature feasibility"], ["questions", "Unresolved questions"],
    ...extra.map(([key]) => [key, titleizeKey(key)]),
  ];
  const heading = (id) => `${prefix}-${id}`;
  const panel = "card min-w-0 scroll-mt-4 px-5 py-5 sm:px-6 sm:py-6 [overflow-wrap:anywhere]";
  const sectionTitle = "mb-4 text-[17px] leading-6 font-semibold text-ink";
  return <div className="grid min-w-0 items-start gap-5 xl:grid-cols-[190px_minmax(0,1fr)]">
    <nav aria-label="On this page" className="card sticky top-4 hidden p-4 xl:block">
      <p className="eyebrow mb-2">On this page</p>
      <ul className="m-0 list-none space-y-1 p-0">{sections.map(([id, label]) => <li key={id}><a href={`#${heading(id)}`} className="block rounded-ctl px-2 py-1.5 text-[13px] leading-5 text-ink-2 hover:bg-blue-25 hover:text-primary-ink">{label}</a></li>)}</ul>
    </nav>
    <div className="mx-auto w-full min-w-0 max-w-[900px] space-y-4">
      <section id={heading("rationale")} className={panel}><h3 className={sectionTitle}>Design rationale</h3><div className="text-[14px] leading-7 text-ink-2"><Value value={value.design_rationale} /></div></section>
      <section id={heading("targets")} className={panel}>
        <h3 className={sectionTitle}>Target entities</h3>
        {(value.target_entities ?? []).map((entity) => <article key={entity.entity_id} className="border-t border-line py-5 first:border-0 first:pt-0 last:pb-0">
          <div className="flex flex-wrap items-center gap-2"><h4 className="text-[15px] font-semibold text-ink">{entity.name}</h4><span className="font-mono text-[12px] text-ink-3">{entity.entity_id}</span></div>
          <p className="mt-2 text-[14px] leading-7 text-ink-2">{entity.purpose}</p>
          <dl className="mt-4 divide-y divide-line">{(entity.fields ?? []).map((field) => <div key={field.name} className="py-3 first:pt-0 last:pb-0">
            <dt className="flex flex-wrap items-center gap-x-3 gap-y-1"><span className="text-[14px] font-semibold text-ink">{field.name}</span><span className="text-[12px] text-ink-3">{field.data_type}</span><span className="text-[12px] text-ink-3">{field.required ? "Required" : "Optional"}</span></dt>
            <dd className="mt-1 text-[14px] leading-7 text-ink-2"><Value value={field.business_meaning} /><ExtraFields value={field} known={["name", "business_meaning", "data_type", "required"]} /></dd>
          </div>)}</dl>
          <ExtraFields value={entity} known={["entity_id", "name", "purpose", "fields"]} />
        </article>)}
        {value.target_entities?.length === 0 && <Value value={value.target_entities} />}
      </section>
      <section id={heading("rules")} className={panel}>
        <h3 className={sectionTitle}>Mapping rules</h3>
        <div className="divide-y divide-line">{(value.mappings ?? []).map((mapping, index) => <details key={mapping.mapping_id} open={index === 0} className="py-4 first:pt-0 last:pb-0">
          <summary className="cursor-pointer text-[14px] leading-6 text-ink marker:text-ink-3"><span className="ml-1 font-mono text-[12px] text-ink-3">{mapping.mapping_id}</span><span className="ml-3 font-semibold">{mapping.source_field} → {mapping.target_field}</span><span className="tag ml-2">{titleizeKey(mapping.status ?? "")}</span></summary>
          <dl className="mt-4 space-y-4">
            <Entry label="Source"><span className="font-mono text-[12px] text-ink-3">{mapping.source_id}</span><span className="ml-2">{mapping.source_field}</span></Entry>
            <Entry label="Target"><span className="font-mono text-[12px] text-ink-3">{mapping.target_entity_id}</span><span className="ml-2">{mapping.target_field}</span></Entry>
            <Entry label="Transformation"><Value value={mapping.transformation} /></Entry>
            <Entry label="Null handling"><Value value={mapping.null_handling} /></Entry>
            <Entry label="Requirements"><Identifiers values={mapping.requirement_ids} /></Entry>
          </dl>
          <References items={mapping.source_references} />
          <ExtraFields value={mapping} known={["mapping_id", "source_id", "source_field", "target_entity_id", "target_field", "transformation", "null_handling", "status", "requirement_ids", "source_references"]} />
        </details>)}</div>
        {value.mappings?.length === 0 && <Value value={value.mappings} />}
      </section>
      <section id={heading("unmapped")} className={panel}>
        <h3 className={sectionTitle}>Unmapped fields</h3>
        <ul className="m-0 list-none divide-y divide-line p-0">{(value.unmapped_fields ?? []).map((field, index) => <li key={`${field.source_id}-${field.source_field}-${index}`} className="py-4 first:pt-0 last:pb-0"><div className="flex flex-wrap items-center gap-2"><h4 className="text-[14px] font-semibold text-ink">{field.source_field}</h4><span className="font-mono text-[12px] text-ink-3">{field.source_id}</span></div><p className="mt-2 text-[14px] leading-7 text-ink-2">{field.reason}</p><ExtraFields value={field} known={["source_id", "source_field", "reason"]} /></li>)}</ul>
        {value.unmapped_fields?.length === 0 && <Value value={value.unmapped_fields} />}
      </section>
      <section id={heading("feasibility")} className={panel}>
        <h3 className={sectionTitle}>Feature feasibility</h3>
        <div className="divide-y divide-line">{(value.feature_feasibility ?? []).map((feature, index) => <details key={`${feature.requirement_id}-${index}`} open={index === 0} className="py-4 first:pt-0 last:pb-0">
          <summary className="cursor-pointer text-[14px] leading-6 text-ink marker:text-ink-3"><span className="ml-1 font-mono text-[12px] text-ink-3">{feature.requirement_id}</span><span className="ml-3 font-semibold">{feature.feature}</span><span className="tag ml-2">{titleizeKey(feature.status ?? "")}</span></summary>
          <dl className="mt-4 space-y-4"><Entry label="Data dependency"><p>{titleizeKey(feature.data_dependency ?? "")}</p><Value value={feature.data_dependency_rationale} /></Entry><Entry label="Feasible scope"><Value value={feature.feasible_scope} /></Entry><Entry label="Limitations"><Value value={feature.limitations} /></Entry><Entry label="Additional data needed"><Value value={feature.additional_data_needed} /></Entry><Entry label="Mappings"><Identifiers values={feature.mapping_ids} /></Entry></dl>
          <ExtraFields value={feature} known={["requirement_id", "feature", "data_dependency", "data_dependency_rationale", "status", "feasible_scope", "limitations", "additional_data_needed", "mapping_ids"]} />
        </details>)}</div>
        {value.feature_feasibility?.length === 0 && <Value value={value.feature_feasibility} />}
      </section>
      <section id={heading("questions")} className={panel}>
        <h3 className={sectionTitle}>Unresolved questions</h3>
        {value.unresolved_questions?.length ? <ol className="m-0 list-none space-y-4 p-0">{value.unresolved_questions.map((question, index) => <li key={index} className="flex items-start gap-3"><span className="shrink-0 rounded-ctl bg-blue-25 px-2 py-1 text-[12px] font-semibold text-blue-800">Q{index + 1}</span><div className="min-w-0 text-[14px] leading-7 text-ink-2"><Value value={question} /></div></li>)}</ol> : <Value value={value.unresolved_questions} />}
      </section>
      {extra.map(([key, item]) => <section key={key} id={heading(key)} className={panel}><h3 className={sectionTitle}>{titleizeKey(key)}</h3><div className="text-[14px] leading-7 text-ink-2"><Value value={item} /></div></section>)}
    </div>
  </div>;
}
