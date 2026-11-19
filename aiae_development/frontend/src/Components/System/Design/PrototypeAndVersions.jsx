import { useState } from "react";
import {
  ArrowTopRightOnSquareIcon,
  ArrowRightIcon,
  ChartBarIcon,
  ChatBubbleLeftRightIcon,
  ClipboardDocumentListIcon,
  DocumentTextIcon,
  IdentificationIcon,
  ListBulletIcon,
  PencilSquareIcon,
  RectangleGroupIcon,
  ShieldCheckIcon,
  Squares2X2Icon,
  UserGroupIcon,
  SparklesIcon,
  ComputerDesktopIcon,
} from "@heroicons/react/24/outline";
import { prototypeScreens } from "../../../data/mockData";
import SignoffGate from "../SignoffGate";
import { prototypeProgress } from "../../Design/designProgress";

const ICON = { strokeWidth: 1.75 };

const CATEGORY_ICON = {
  "Security & access": ShieldCheckIcon,
  "Analytics & ops": ChartBarIcon,
  "Sales workspace": RectangleGroupIcon,
  "Customer 360": IdentificationIcon,
  "Customer intake": DocumentTextIcon,
  "Consent & privacy": ShieldCheckIcon,
  "Customer journey": Squares2X2Icon,
  "Audit ledger": ClipboardDocumentListIcon,
  "Sales CRM": UserGroupIcon,
  "New Category 1": SparklesIcon,
  "New Category 2": ComputerDesktopIcon,
};

const BAR = "h-2 rounded-full bg-n-200";

function ScreenFrame({ kind }) {
  const shapes = {
    signin: (
      <>
        <p className="mb-3 text-center text-[10px] font-semibold accent-ink">
          MetLife SSO
        </p>
        <div className={`${BAR} mx-auto w-4/5`} />
        <div className={`${BAR} mt-2 mx-auto w-4/5`} />
        <div className={`${BAR} mt-3 h-2.5 w-full accent-mark`} />
      </>
    ),
    chart: (
      <>
        <div className="grid grid-cols-3 gap-2">
          <div className="h-4 rounded bg-n-200" />
          <div className="h-4 rounded bg-n-200" />
          <div className="h-4 rounded bg-n-200" />
        </div>
        <div className="mt-3 flex flex-col gap-1.5">
          <div className="h-1.5 rounded-full accent-mark" style={{ width: "82%" }} />
          <div className="h-1.5 rounded-full accent-mark" style={{ width: "64%" }} />
          <div className="h-1.5 rounded-full accent-mark" style={{ width: "48%" }} />
          <div className="h-1.5 rounded-full bg-n-200" style={{ width: "36%" }} />
        </div>
      </>
    ),
    list: (
      <div className="flex gap-3">
        <div className="flex min-w-0 flex-1 flex-col gap-1.5">
          {[92, 84, 76, 68].map((width) => (
            <div
              key={width}
              className={BAR}
              style={{ width: `${width}%` }}
            />
          ))}
        </div>
        <div className="flex shrink-0 flex-col gap-1">
          {["SLA 4h", "SLA 8h", "SLA 12h", "SLA 24h"].map((sla) => (
            <span
              key={sla}
              className="rounded-xs bg-warning-50 px-1.5 py-0.5 text-[9px] font-medium text-warning-700"
            >
              {sla}
            </span>
          ))}
        </div>
      </div>
    ),
    profile: (
      <>
        <div className="flex items-center gap-3">
          <span className="grid h-8 w-8 place-items-center rounded-full accent-mark" />
          <div className="flex flex-1 flex-col gap-1">
            <div className={`${BAR} w-3/5`} />
            <div className="h-1.5 w-2/5 rounded-full bg-n-200" />
          </div>
        </div>
        <div className="mt-3 flex flex-col gap-1.5">
          <div className={`${BAR} w-full`} />
          <div className={`${BAR} w-2/3`} />
        </div>
      </>
    ),
    form: (
      <>
        <div className="flex flex-col gap-2">
          <div className={`${BAR} w-2/3`} />
          <div className={`${BAR} w-4/5`} />
          <div className={`${BAR} w-1/2`} />
          <div className={`${BAR} mt-1 h-2.5 w-full accent-mark`} />
        </div>
      </>
    ),
    toggles: (
      <>
        <div className="flex flex-col gap-2">
          {[88, 76, 84, 66].map((width) => (
            <div key={width} className="flex items-center gap-2">
              <div className={`${BAR} flex-1`} style={{ width: `${width}%` }} />
              <span className="h-2.5 w-5 shrink-0 rounded-full bg-success-600" />
            </div>
          ))}
        </div>
      </>
    ),
    thankyou: (
      <div className="flex flex-col items-center gap-3 pt-2">
        <span className="grid h-5 w-5 place-items-center rounded-full bg-success-600" />
        <div className={`${BAR} w-3/5`} />
      </div>
    ),
    timeline: (
      <div className="flex flex-col gap-1.5">
        <div className={`${BAR} w-full`} />
        <div className="flex items-center gap-1.5">
          <span className="h-1.5 w-1.5 rounded-full accent-mark" />
          <div className={`${BAR} flex-1`} />
        </div>
        <div className="flex items-center gap-1.5">
          <span className="h-1.5 w-1.5 rounded-full accent-mark" />
          <div className={`${BAR} w-3/5`} />
        </div>
        <div className="flex items-center gap-1.5">
          <span className="h-1.5 w-1.5 rounded-full accent-mark" />
          <div className={`${BAR} w-1/2`} />
        </div>
      </div>
    ),
    handoff: (
      <>
        <div className="flex flex-wrap gap-1.5">
          <span className="rounded-xs border border-line bg-surface px-2 py-1 text-[10px] font-medium text-ink-2">
            CRM Sync
          </span>
          <span className="rounded-xs border border-line bg-surface px-2 py-1 text-[10px] font-medium text-ink-2">
            Advisor
          </span>
        </div>
        <div className={`${BAR} mt-3 h-2.5 w-full accent-mark`} />
      </>
    ),
  };

  return (
    <div className="flex h-[96px] flex-col overflow-hidden rounded-ctl border border-dashed border-line bg-n-25 p-3">
      {shapes[kind] ?? shapes.form}
    </div>
  );
}

/** One screen in the version. */
function ScreenCard({ screen, onRequestChange, onPreview }) {
  const Icon = CATEGORY_ICON[screen.category] ?? Squares2X2Icon;

  return (
    <article className="group/screen card card--flush flex cursor-pointer flex-col overflow-hidden transition-all duration-150 hover:accent-hairline hover:shadow-md">
      <header className="flex items-center gap-2 border-b border-line px-4 py-3">
        <span className="grid h-6 w-6 shrink-0 place-items-center rounded-ctl bg-n-100 text-ink-2">
          <Icon className="h-3.5 w-3.5" {...ICON} />
        </span>
        <h3 className="eyebrow min-w-0 flex-1 truncate">{screen.category}</h3>
        <span className="tag shrink-0">{prototypeScreens.version} screen</span>
      </header>

      <div className="flex flex-1 flex-col gap-3 px-4 py-3">
        <p className="flex items-center gap-1.5 font-mono text-[11px] text-ink-3">
          <span aria-hidden="true">•••</span>
          {screen.path}
        </p>

        <button
          type="button"
          title={`Preview ${screen.title}`}
          onClick={() => onPreview?.(screen)}
          className="relative block w-full cursor-pointer rounded-ctl"
        >
          <ScreenFrame kind={screen.frame} />

          <span className="pointer-events-none absolute inset-0 flex items-center justify-center gap-1.5 rounded-ctl bg-ink/90 text-[12px] font-semibold text-surface opacity-0 transition-opacity duration-150 group-hover/screen:opacity-100">
            <ArrowTopRightOnSquareIcon
              className="h-3.5 w-3.5"
              aria-hidden="true"
              {...ICON}
            />
            Preview Screen
          </span>
        </button>

        <div>
          <div className="flex items-start justify-between gap-2">
            <h4 className="text-[14px] leading-5 font-semibold text-ink">
              {screen.title}
            </h4>
            <span className="mt-px shrink-0 rounded-xs border border-line bg-n-50 px-1.5 py-0.5 font-mono text-[10px] leading-4 text-ink-3">
              {screen.path}
            </span>
          </div>
          <p className="mt-1 text-[12px] leading-5 text-ink-2">{screen.about}</p>
        </div>
      </div>

      <footer className="flex items-center justify-between gap-2 border-t border-line px-4 py-3">
        <button
          type="button"
          onClick={() => onRequestChange?.(screen)}
          className="btn btn--secondary btn--sm"
        >
          <PencilSquareIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
          Request change
        </button>

        <button
          type="button"
          title={`Preview ${screen.title}`}
          onClick={() => onPreview?.(screen)}
          className="btn btn--secondary btn--sm"
        >
          <ArrowTopRightOnSquareIcon
            className="h-3.5 w-3.5"
            aria-hidden="true"
            {...ICON}
          />
          Preview
        </button>
      </footer>
    </article>
  );
}

export default function PrototypeAndVersions({
  system,
  onRequestChanges,
  onApprove,
  onContinueToPlan,
  approved = false,
}) {
  const [filter, setFilter] = useState("all");
  const [feedback, setFeedback] = useState("");
  const [comments, setComments] = useState([]);
  const prototypeState = prototypeProgress.use(system?.id);
  const signoffs = prototypeState.signoffs ?? {};

  const signers = [
    { id: "business-owner", role: "Business Owner", note: "Confirms the approved experience and outcomes", personId: "dir-001" },
    { id: "technical-owner", role: "Technical Owner", note: "Confirms the screens can be built as approved", personId: "dir-003" },
  ];

  const signPrototype = (roleId) => {
    let complete = false;
    prototypeProgress.write(system.id, (current) => {
      if (current.signoffs?.[roleId]) return current;
      const next = { ...(current.signoffs ?? {}), [roleId]: { at: new Date().toISOString() } };
      complete = signers.every((signer) => next[signer.id]);
      return { ...current, signoffs: next, approved: complete };
    });
    if (complete) onApprove?.();
  };

  const addComment = () => {
    const text = feedback.trim();
    if (!text) return;
    setComments((current) => [...current, { text, at: new Date().toISOString() }]);
    setFeedback("");
  };

  const groups = [
    { id: "all", label: "All screens" },
    ...prototypeScreens.groups,
  ];

  const countFor = (id) =>
    id === "all"
      ? prototypeScreens.screens.length
      : prototypeScreens.screens.filter(
          (screen) => screen.group === id || screen.alsoFor?.includes(id),
        ).length;

  const shown =
    filter === "all"
      ? prototypeScreens.screens
      : prototypeScreens.screens.filter(
          (screen) => screen.group === filter || screen.alsoFor?.includes(filter),
        );

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-4 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <h2 className="flex flex-wrap items-center gap-2 text-[22px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              Prototype {prototypeScreens.version} screens
              <span className="tag" data-tone="ai">
                AI Draft
              </span>
            </h2>
            <p className="mt-1.5 max-w-[560px] text-[13px] leading-5 text-ink-2">
              Preview every customer, advisor, and manager screen. Request
              changes or approve the complete version below.
            </p>
          </div>

          <button type="button" className="btn btn--secondary shrink-0">
            <ArrowTopRightOnSquareIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            Open full prototype
          </button>
        </header>

        <div
          role="group"
          aria-label="Filter screens"
          className="flex flex-wrap gap-2 border-b border-line px-5 py-3 sm:px-6"
        >
          {groups.map((group) => (
            <button
              key={group.id}
              type="button"
              onClick={() => setFilter(group.id)}
              aria-pressed={filter === group.id}
              className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-[13px] font-medium transition-colors duration-150 max-md:py-2.5 pointer-coarse:py-2.5 ${
                filter === group.id
                  ? "accent-chip"
                  : "border-line bg-surface text-ink-2 hover:border-line-strong hover:text-ink"
              }`}
            >
              {group.label}
              <span className="text-[12px] tabular-nums opacity-70">
                {countFor(group.id)}
              </span>
            </button>
          ))}
        </div>

        <div className="grid gap-4 px-5 py-5 sm:px-6 lg:grid-cols-2 xl:grid-cols-3">
          {shown.map((screen) => (
            <ScreenCard
              key={screen.id}
              screen={screen}
              onRequestChange={() => onRequestChanges?.(screen)}
            />
          ))}
        </div>

        <footer className="flex flex-col gap-3 border-t border-line px-5 py-4 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0">
            {approved ? (
              <>
                <p className="text-[14px] leading-6 font-semibold text-ink">
                  Design approved · Phase 4 complete
                </p>
                <p className="mt-0.5 max-w-[520px] text-[13px] leading-5 text-ink-3">
                  Architecture and Prototype {prototypeScreens.version} are signed
                  off. The Build plan and Test scenarios are being created.
                </p>
              </>
            ) : (
              <>
                <p className="text-[13px] leading-5 font-semibold text-ink">
                  Review Prototype {prototypeScreens.version}
                </p>
                <p className="mt-0.5 max-w-[520px] text-[13px] leading-5 text-ink-3">
                  Preview the screens above. Request changes or approve the
                  complete prototype version.
                </p>
              </>
            )}
          </div>

          {approved ? (
            <button
              type="button"
              onClick={onContinueToPlan}
              className="btn btn--primary shrink-0 max-sm:w-full"
            >
              Continue to Plan
              <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            </button>
          ) : (
            <button
              type="button"
              onClick={() => document.getElementById("prototype-signoff")?.scrollIntoView({ behavior: "smooth" })}
              className="btn btn--secondary shrink-0"
            >
              Go to sign-off
              <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            </button>
          )}
        </footer>

        <section className="border-t border-line px-5 py-5 sm:px-6">
          <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_304px]">
            <div className="rounded-card border border-line bg-surface">
              <header className="flex items-center justify-between gap-3 border-b border-line px-5 py-4"><div><p className="eyebrow">CONNECT THE EXPERIENCE</p><h3 className="mt-1 text-[18px] font-semibold text-ink">Requirement coverage</h3></div><span className="tag">{prototypeScreens.screens.length} linked</span></header>
              <div className="divide-y divide-line px-5">{prototypeScreens.screens.slice(0, 6).map((screen, index) => <div key={screen.id} className="flex flex-wrap items-start justify-between gap-3 py-3"><div><p className="text-[12px] font-semibold text-ai-700">REQ-{String(index + 1).padStart(2, "0")}</p><p className="mt-0.5 text-[13px] font-medium text-ink">{screen.title}</p></div><span className="tag" data-tone="success">Linked</span></div>)}</div>
            </div>
            <aside className="overflow-hidden rounded-card border border-line bg-surface">
              <header className="bg-n-800 px-5 py-5 text-white"><p className="text-[11px] font-semibold tracking-[0.06em] text-n-200 uppercase">LOCAL DESIGN REVIEW</p><h3 className="mt-2 text-[18px] font-semibold">From screens to sign-off</h3><p className="mt-2 text-[12px] leading-5 text-n-200">Review the experience, check coverage, then sign the current Design version.</p></header>
              <div className="px-5">{[["Review component notes","Architecture",RectangleGroupIcon],["Review AI choices","AI architecture",SparklesIcon],["Screen prototype","Interactive preview",ComputerDesktopIcon]].map(([label,detail,Icon]) => <div key={label} className="flex items-center gap-3 border-b border-line py-4"><span className="grid h-8 w-8 shrink-0 place-items-center rounded-ctl bg-ai-50 text-ai-700"><Icon className="h-4 w-4" {...ICON} /></span><div><p className="text-[13px] font-semibold text-ink">{label}</p><p className="mt-0.5 text-[11px] text-ink-3">{detail}</p></div></div>)}</div>
              <div className="border-t border-line bg-n-25 px-5 py-4"><p className="flex items-center gap-2 text-[12px] text-ink-2"><ListBulletIcon className="h-4 w-4" {...ICON} />Requirement coverage</p><p className="mt-1 text-[16px] font-semibold text-ink">Illustrative links</p></div>
            </aside>
          </div>
        </section>

        <section className="border-t border-line px-5 py-5 sm:px-6">
          <header className="flex items-center justify-between gap-3"><div><p className="eyebrow">REVIEW FEEDBACK</p><h3 className="mt-1 text-[18px] font-semibold text-ink">Comments &amp; resolutions</h3></div><span className="tag" data-tone={comments.length ? "warning" : undefined}>{comments.length ? `${comments.length} open` : "No open comments"}</span></header>
          {comments.length === 0 ? <p className="mt-3 text-[13px] text-ink-3">No feedback to resolve. Use the field below to add a mock review comment.</p> : <div className="mt-3 divide-y divide-line">{comments.map((comment,index)=><article key={`${comment.at}-${index}`} className="py-3"><p className="text-[13px] text-ink-2">{comment.text}</p></article>)}</div>}
          <div className="mt-4 grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto]"><textarea value={feedback} onChange={(event)=>setFeedback(event.target.value)} rows={2} placeholder="Describe what needs to change or be confirmed." className="w-full resize-none rounded-ctl border border-line bg-surface px-3 py-2 text-[13px] text-ink" /><button type="button" onClick={addComment} disabled={!feedback.trim()} className="btn btn--secondary sm:self-end"><ChatBubbleLeftRightIcon className="h-4 w-4" {...ICON} />Add comment</button></div>
        </section>

        <div id="prototype-signoff" className="border-t border-line bg-n-25 p-4 sm:p-6">
          <SignoffGate
            id="prototype-signoff-gate"
            code="G8 · prototype"
            title="Approve the prototype"
            approvedTitle={`Prototype ${prototypeScreens.version} approved`}
            intro="The Business Owner and Technical Owner approve the exact prototype version, requirement coverage and comments together."
            approvedIntro="This exact prototype version is approved. A later change needs a revised version and both approvals again."
            covers={[`${prototypeScreens.screens.length} connected prototype screens`, "Customer, advisor and manager journeys", "Requirement and screen coverage", "Review comments and open decisions"]}
            checks={[{ met: prototypeScreens.screens.length > 0, label: "Prototype screens are available for review" }, { met: true, label: "Mock requirement coverage is prepared" }, { met: true, label: "No blocking prototype decisions remain" }]}
            signers={signers}
            signoffs={signoffs}
            approved={Boolean(prototypeState.approved || approved)}
            onSign={signPrototype}
            onRequestChanges={onRequestChanges}
            requestHint="Not right yet? Request changes. AIAE revises the mock prototype and both owners approve the new version."
            onContinue={onContinueToPlan}
            continueLabel="Continue to Plan"
            confirmDescription="You are approving this exact prototype version and its mock coverage. After both owners approve, changes need a revised prototype version."
            confirmNote="Approving locks this mock prototype version and continues the Design stage."
          />
        </div>
      </article>
    </div>
  );
}