import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  ArrowRightIcon,
  CheckIcon,
  DocumentIcon,
  ExclamationCircleIcon,
  Square2StackIcon,
  SparklesIcon,
} from "@heroicons/react/24/outline";
import Drawer from "../../../util/Drawer";
import Loader from "../../../util/Loader";
import { currentUser, requirementDetails } from "../../../data/mockData";
import { contextProgress } from "../Context/contextProgress";
import { currentDecisions, isReviewed } from "./useRequirementState";
import RequirementDetailDialog, {
  RequirementDiff,
} from "./RequirementDetailDialog";
import PageHeader from "../../Layout/PageHeader";

const ICON = { strokeWidth: 1.75 };
const TICK = 620;

/** Which Context Package version each system's requirements were drafted from. */
const preparedSystems = new Map();

/** What AIAE is doing the first time the stage is opened. */
function PreparingRequirements({ step }) {
  return (
    <Loader
      title="Preparing requirements"
      subtitle="Turning the approved context into capabilities, descriptions and acceptance criteria."
      lines={requirementDetails.prepareSteps}
      current={step}
      agent={{
        title: "Discovery agent",
        icon: SparklesIcon,
        desc: "Turns the approved Context Package into requirements a business owner can check",
      }}
    />
  );
}

/** One requirement as a tile: enough to choose it, not enough to drown the grid. */
function RequirementTile({ item, selected, onSelect }) {
  const type = item.type ?? "Functional";
  const priority = item.priority ?? "Must";
  const criteria = String(item.acceptance ?? "")
    .split(/\n+/)
    .map((line) => line.trim())
    .filter(Boolean).length;
  const tone = isReviewed(item)
    ? "bg-success-600"
    : item.status === "changed"
      ? "bg-warning-500"
      : "bg-line-strong";

  return (
    <button
      type="button"
      onClick={() => onSelect(item.id)}
      aria-current={selected ? "true" : undefined}
      className={`group relative flex min-h-[190px] flex-col overflow-hidden rounded-card border px-4 py-4 text-left transition-all duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ai-600 ${
        selected
          ? "border-blue-400 bg-blue-25 shadow-sm"
          : "border-line bg-surface hover:-translate-y-0.5 hover:border-line-strong hover:shadow-md"
      }`}
    >
      <span aria-hidden="true" className={`absolute inset-y-0 left-0 w-1 ${tone}`} />

      <span className="flex items-center gap-2 pl-1">
        <DocumentIcon
          className="h-4 w-4 shrink-0 text-ink-3"
          aria-hidden="true"
          {...ICON}
        />
        <span className="font-mono text-[11px] leading-4 font-semibold text-ink-2 tabular-nums">
          {item.id}
        </span>
        <ArrowRightIcon
          className="ml-auto h-4 w-4 shrink-0 text-ink-3 transition-transform duration-150 group-hover:translate-x-0.5 group-hover:text-primary"
          aria-hidden="true"
          {...ICON}
        />
      </span>

      <span className="mt-3 line-clamp-2 pl-1 text-[15px] leading-6 font-semibold text-ink">
        {item.title}
      </span>
      <span className="mt-1.5 line-clamp-2 pl-1 text-[13px] leading-5 text-ink-2">
        {item.statement}
      </span>

      <span className="mt-auto flex flex-wrap items-center gap-2 border-t border-line pl-1 pt-3 text-[12px] leading-4 text-ink-3">
        <span>
          {type} · {priority}
        </span>
        <span className="ml-auto tabular-nums">
          {criteria === 1 ? "1 criterion" : `${criteria} criteria`}
        </span>
      </span>
    </button>
  );
}

function formatApprovedAt(value, system) {
  if (!value) return "";

  try {
    return new Intl.DateTimeFormat("en-GB", {
      timeZone: system.marketCode === "JP" ? "Asia/Tokyo" : "Asia/Kolkata",
      dateStyle: "medium",
      timeStyle: "short",
    }).format(new Date(value));
  } catch {
    return "";
  }
}

/**
 * The Requirements stage: a card grid of what AIAE drafted, a detail drawer for
 * each rule, and one approval gate for the exact version.
 */
export default function RequirementReview({
  system,
  requirements,
  onOpenContextPackage,
  onMakeDecision,
  onRequestChanges,
  onContinue,
}) {
  const {
    items,
    questions,
    approved,
    counts,
    reviewItem,
    unreviewItem,
    saveItemEdit,
    saveItemEvidence,
    approve,
    requestChanges,
  } = requirements;

  const [searchParams, setSearchParams] = useSearchParams();
  const [preparing, setPreparing] = useState(
    () => !preparedSystems.has(system.id),
  );
  const [step, setStep] = useState(0);
  const [requestOpen, setRequestOpen] = useState(false);
  const [approvalOpen, setApprovalOpen] = useState(false);
  const [requestText, setRequestText] = useState("");
  const [changeRequest, setChangeRequest] = useState(null);
  const [compareId, setCompareId] = useState(null);

  const contextVersion = contextProgress.use(system.id).version;

  useEffect(() => {
    if (!preparing) return undefined;

    const timer = setInterval(
      () => setStep((current) => Math.min(current + 1, requirementDetails.prepareSteps.length)),
      TICK,
    );
    const done = setTimeout(
      () => {
        preparedSystems.set(system.id, contextVersion);
        setPreparing(false);
      },
      TICK * (requirementDetails.prepareSteps.length + 1),
    );

    return () => {
      clearInterval(timer);
      clearTimeout(done);
    };
  }, [preparing, system.id, contextVersion]);

  if (preparing) return <PreparingRequirements step={step} />;

  const locked = Boolean(approved);
  const decisions = currentDecisions(questions);
  const selectedId = searchParams.get("req");
  const selectedItem = items.find((item) => item.id === selectedId);
  const compareItem = items.find((item) => item.id === compareId);
  const contextChanged = contextVersion > (preparedSystems.get(system.id) ?? 1);

  const blockers = [];
  if (counts.pending > 0) {
    blockers.push(
      `${counts.pending} requirement${counts.pending === 1 ? "" : "s"} still need review`,
    );
  }
  if (counts.open > 0) {
    blockers.push(
      `${counts.open} decision${counts.open === 1 ? "" : "s"} still need an answer`,
    );
  }

  const openDetail = (id) => setSearchParams({ req: id });
  const closeDetail = () => setSearchParams({}, { replace: true });

  const openCompare = (id) => {
    setCompareId(id);
    closeDetail();
  };

  const submitRequest = () => {
    const message = requestText.trim();
    if (!message) return;

    requestChanges();
    setChangeRequest(message);
    setRequestText("");
    setRequestOpen(false);
    onRequestChanges(message);
  };

  const approvedAt = formatApprovedAt(approved?.at, system);

  return (
    <div className="mx-auto flex w-full min-w-0 max-w-[1500px] flex-col gap-4">
      {contextChanged && (
        <section role="status" className="banner" data-tone="warning">
          <div className="flex flex-wrap items-center gap-3">
            <div className="min-w-0 flex-1 basis-64">
              <p className="text-[13px] font-semibold text-ink">
                The approved context needs attention
              </p>
              <p className="mt-1 text-[12px] leading-5 text-ink-2">
                Version {contextVersion} of the Context Package was approved after
                these requirements were drafted. Review it, then check these
                requirements again.
              </p>
            </div>
            <button
              type="button"
              className="btn btn--secondary btn--sm shrink-0"
              onClick={onOpenContextPackage}
            >
              Review context
            </button>
          </div>
        </section>
      )}

      {approved && (
        <section role="status" className="banner" data-tone="success">
          <div className="flex flex-wrap items-center gap-3">
            <div className="min-w-0 flex-1 basis-64">
              <p className="text-[13px] font-semibold text-ink">
                Approved by {approved.by} · Version {approved.version}
                {approvedAt ? ` · ${approvedAt}` : ""}
              </p>
              <p className="mt-1 text-[12px] leading-5 text-ink-2">
                These exact requirements were approved. Confirm the data sources
                next.
              </p>
            </div>
            <button
              type="button"
              className="btn btn--primary btn--sm shrink-0"
              onClick={onContinue}
            >
              Continue to data sources
              <ArrowRightIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
            </button>
          </div>
        </section>
      )}

      {changeRequest && !approved && (
        <section role="status" className="banner" data-tone="ai">
          <p className="text-[13px] font-semibold text-ink">Changes requested</p>
          <p className="mt-1 text-[12px] leading-5 text-ink-2">
            {changeRequest} The version is back in draft until you approve a new
            one.
          </p>
        </section>
      )}

      <article className="card overflow-hidden">
        <PageHeader
          eyebrow="Requirements · Review & approve"
          title="Requirements"
          subtitle="Define what to build, with clear descriptions and acceptance criteria."
          stats={[
            { label: "Total", value: counts.total },
            { label: "Reviewed", value: counts.reviewed },
            { label: "Pending", value: counts.pending, tone: counts.pending > 0 ? "warning" : "approved" },
            { label: "Open decisions", value: counts.open, tone: counts.open > 0 ? "warning" : "approved" },
          ]}
          approvalStatus={approved ? "approved" : "in-review"}
          approvalLabel={approved ? "Approved" : requirementDetails.status}
          approvalVersion={requirementDetails.version}
          approvalBy={approved?.by}
          approvalAt={approved?.at}
          system={system}
          extraActions={
            <button
              type="button"
              onClick={onOpenContextPackage}
              className="btn btn--ghost btn--sm"
            >
              <Square2StackIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Context package
            </button>
          }
        />

        <div className="flex flex-wrap items-center gap-2 border-b border-line bg-n-25 px-5 py-3 sm:px-6">
          <span className="eyebrow">Version {requirementDetails.version}</span>
          <span className="text-[13px] leading-5 text-ink-2">
            {approved
              ? "Current approved version"
              : contextChanged
                ? "Draft · inputs changed"
                : "Current draft"}
          </span>
        </div>

        <div className="px-5 py-5 sm:px-6">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div className="min-w-0">
              <h2 className="text-[20px] leading-7 font-semibold text-ink">
                {counts.total} requirements
              </h2>
              <p className="mt-1 text-[13px] leading-5 text-ink-2">
                Review each requirement’s description, business rules and
                acceptance criteria.
              </p>
            </div>
            {!locked && blockers.length > 0 && (
              <p className="flex max-w-[420px] items-start gap-1.5 text-[12px] leading-5 text-warning-700">
                <ExclamationCircleIcon
                  className="mt-0.5 h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
                {blockers.join(" · ")}.
              </p>
            )}
          </div>

          {items.length ? (
            <div
              aria-label="Requirements"
              className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4"
            >
              {items.map((item) => (
                <RequirementTile
                  key={item.id}
                  item={item}
                  selected={item.id === selectedId}
                  onSelect={openDetail}
                />
              ))}
            </div>
          ) : (
            <div className="mt-4 rounded-card border border-dashed border-line-strong bg-surface px-6 py-10 text-center">
              <p className="text-[15px] leading-6 font-semibold text-ink">
                No requirements in this version
              </p>
              <p className="mt-1 text-[13px] leading-5 text-ink-3">
                Request changes to add the capabilities you need.
              </p>
              <button
                type="button"
                onClick={() => setRequestOpen(true)}
                className="btn btn--secondary btn--sm mt-4"
              >
                Request changes
              </button>
            </div>
          )}
        </div>

        <footer
          id="req-signoff"
          className="flex flex-wrap items-center gap-3 border-t border-line bg-surface px-5 py-4 sm:px-6"
        >
          <div className="min-w-0 flex-1 basis-64">
            <p className="text-[14px] leading-5 font-semibold text-ink">
              {approved ? "Requirements approved" : "Review and approve"}
            </p>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
              Version {requirementDetails.version} · {counts.total} requirements
              {approved ? ` · Approved by ${approved.by}` : ""}
            </p>
          </div>

          {!approved && (
            <>
              <button
                type="button"
                onClick={() => setRequestOpen(true)}
                className="btn btn--secondary"
              >
                Request changes
              </button>
              <button
                type="button"
                onClick={() => setApprovalOpen(true)}
                disabled={blockers.length > 0}
                className="btn btn--approve"
              >
                <CheckIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
                Approve
              </button>
            </>
          )}
        </footer>
      </article>

      {selectedItem && (
        <RequirementDetailDialog
          item={selectedItem}
          requirements={items}
          decision={decisions.find((question) => question.affects === selectedItem.id)}
          locked={locked}
          version={requirementDetails.version}
          onClose={closeDetail}
          onReview={reviewItem}
          onUnreview={unreviewItem}
          onSaveEdit={saveItemEdit}
          onMakeDecision={(decision) => {
            closeDetail();
            onMakeDecision(decision);
          }}
          onRequestChanges={() => {
            closeDetail();
            setRequestOpen(true);
          }}
          onCompare={openCompare}
          onSaveEvidence={saveItemEvidence}
          onGoto={openDetail}
        />
      )}

      {approvalOpen && (
        <Drawer
          title="Approve requirements"
          description={`Requirements · Version ${requirementDetails.version}`}
          onClose={() => setApprovalOpen(false)}
          footer={
            <>
              <button type="button" className="btn btn--ghost" onClick={() => setApprovalOpen(false)}>
                Cancel
              </button>
              <button
                type="button"
                className="btn btn--approve"
                disabled={blockers.length > 0 || locked}
                onClick={() => {
                  approve(currentUser.name);
                  setApprovalOpen(false);
                }}
              >
                Approve
              </button>
            </>
          }
        >
          <p className="text-[14px] leading-6 text-ink-2">
            Confirm that these {items.length} requirements and their acceptance criteria are ready.
            Approval locks this version. {requirementDetails.approvesUnlock}
          </p>
        </Drawer>
      )}

      {compareItem?.revisedFrom && (
        <Drawer
          title={`${compareItem.id} · what changed`}
          description="Removed words are struck through; new words are underlined."
          width={800}
          onClose={() => setCompareId(null)}
          footer={
            <>
              <button
                type="button"
                onClick={() => {
                  reviewItem(compareItem.id);
                  setCompareId(null);
                }}
                className="btn btn--primary"
              >
                <CheckIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
                Looks right
              </button>
              <button
                type="button"
                onClick={() => setCompareId(null)}
                className="btn btn--ghost"
              >
                Close
              </button>
            </>
          }
        >
          <RequirementDiff
            before={compareItem.revisedFrom}
            after={{
              title: compareItem.title,
              statement: compareItem.statement,
              acceptance: compareItem.acceptance,
            }}
          />
        </Drawer>
      )}

      {requestOpen && (
        <Drawer
          title="Request changes"
          description={`Requirements · Version ${requirementDetails.version}`}
          header={
            <div className="banner" data-tone="info">
              <p className="text-[13px] font-semibold text-ink">
                Request changes · Requirements
              </p>
            </div>
          }
          footer={
            <>
              <button
                type="button"
                onClick={() => {
                  setRequestOpen(false);
                  setRequestText("");
                }}
                className="btn btn--ghost"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={submitRequest}
                disabled={!requestText.trim()}
                className="btn btn--primary"
              >
                Send request
              </button>
            </>
          }
          onClose={() => {
            setRequestOpen(false);
            setRequestText("");
          }}
        >
          <p className="m-0 text-[13px] leading-5 text-ink-2">
            Describe the affected requirement and the correction. AIAE revises
            only the impacted requirements and preserves their IDs and history.
          </p>

          <label className="mt-4 flex flex-col gap-1.5">
            <span className="text-[13px] leading-5 font-medium text-ink">
              Changes requested for Requirements
            </span>
            <textarea
              rows={6}
              value={requestText}
              onChange={(event) => setRequestText(event.target.value)}
              placeholder="Describe what needs to change…"
              className="field min-h-[140px] resize-y"
            />
          </label>

          <p className="mt-3 text-[12px] leading-5 text-ink-3">
            Your message will be saved as a change request for this item.
          </p>
        </Drawer>
      )}
    </div>
  );
}
