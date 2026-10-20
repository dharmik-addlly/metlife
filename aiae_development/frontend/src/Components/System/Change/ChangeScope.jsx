import { useState } from "react";
import {
  CheckCircleIcon,
  ChatBubbleLeftRightIcon,
  CircleStackIcon,
  PaperAirplaneIcon,
  SparklesIcon,
  CheckBadgeIcon,
} from "@heroicons/react/24/outline";
import Dialog from "../../../util/Dialog";
import Toast from "../../../util/Toast";
import { DecisionBar, LockedState, ProgressStrip } from "./changeShared";
import {
  afterText,
  answerQuestion,
  answeredCount,
  approveScope,
  approverIds,
  canDecide,
  defFor,
  fill,
  latest,
  names,
  openChange,
  personName,
  scopeApproved,
  sendScopeForApproval,
  useChanges,
} from "../../../util/changeKit";

const ICON = { strokeWidth: 1.75 };

// The same colours the test scenarios use for the same kinds of case: a path
// that works is green, one that must fail is red, an edge is amber. Compliance
// is a rule, not AI work, so it takes the plain information blue.
const TYPE_TONE = {
  happy: "success",
  negative: "danger",
  edge: "warning",
  compliance: "info",
};

function ScopeRows({ system, def, change, onAnswer }) {
  return (
    <ul className="flex list-none flex-col gap-2.5 p-0">
      {def.questions.map((question, index) => {
        const answer = change.answers?.[question.id];
        const option = question.options.find(
          (candidate) => candidate.value === answer,
        );

        return (
          <li
            key={question.id}
            className="rounded-ctl border border-line px-3.5 py-3"
          >
            <div className="flex items-start gap-2.5">
              {answer ? (
                <CheckCircleIcon
                  className="mt-0.5 h-4.5 w-4.5 shrink-0 text-success-600"
                  aria-hidden="true"
                  {...ICON}
                />
              ) : (
                <span
                  aria-hidden="true"
                  className="mt-0.5 grid h-4.5 w-4.5 shrink-0 place-items-center rounded-full border border-n-300 text-[10px] font-semibold text-ink-3"
                >
                  {index + 1}
                </span>
              )}
              <div className="min-w-0 flex-1">
                <p className="text-[13px] leading-5 font-medium text-ink">
                  {fill(system, change, question.text)}
                </p>
                <p className="mt-0.5 text-[12px] leading-4 text-ink-3">
                  {question.why}
                </p>

                {answer ? (
                  <p className="mt-2 text-[12px] leading-5 text-ink-2">
                    <span className="font-semibold text-ink">
                      Your answer:
                    </span>{" "}
                    {option ? option.label : answer}
                  </p>
                ) : (
                  <div className="mt-2 flex flex-wrap gap-2">
                    {question.options.map((candidate) => (
                      <button
                        key={candidate.value}
                        type="button"
                        onClick={() => onAnswer(question.id, candidate.value)}
                        className="rounded-full border border-line bg-surface px-3 py-1.5 text-left text-[12px] leading-4 font-medium text-ink-2 transition-colors duration-150 hover:border-blue-300 hover:bg-blue-25 hover:text-ink max-md:py-2.5 pointer-coarse:py-2.5"
                      >
                        {candidate.label}
                        {candidate.recommended && (
                          <span className="ml-1.5 text-[10px] font-semibold text-ai-700">
                            recommended
                          </span>
                        )}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

function WhatChanges({ system, def, change }) {
  return (
    <aside className="card flex flex-col gap-4 px-4 py-4 sm:px-5">
      <h2 className="card__title">What changes</h2>

      <section>
        <h3 className="flex items-center gap-2 text-[13px] leading-5 font-semibold text-ink">
          <span className="shrink-0 font-mono text-[12px] whitespace-nowrap text-blue-700">
            {def.diff.reqId}
          </span>
          {def.diff.reqTitle}
        </h3>
        <div className="mt-2 flex flex-col gap-2">
          <p className="rounded-ctl border border-line bg-n-25 px-3 py-2.5 text-[12px] leading-5 text-ink-2">
            <span className="eyebrow mr-1.5">Before</span>
            {def.diff.before}
          </p>
          <p className="rounded-ctl border border-blue-200 bg-blue-25 px-3 py-2.5 text-[12px] leading-5 text-ink">
            <span className="eyebrow mr-1.5 text-blue-700">After</span>
            {afterText(def, change)}
          </p>
        </div>
      </section>

      <section>
        <h3 className="text-[13px] leading-5 font-semibold text-ink">
          Flow step
        </h3>
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          {def.flow.map((step) => (
            <span key={step} className="tag" data-tone="info">
              {step}
            </span>
          ))}
        </div>
        <p className="mt-1.5 text-[12px] leading-5 text-ink-3">
          {def.flowNote}
        </p>
      </section>

      <section>
        <h3 className="text-[13px] leading-5 font-semibold text-ink">
          New scenarios
        </h3>
        <ul className="mt-1.5 flex list-none flex-col gap-2 p-0">
          {def.scenarios.map((scenario, index) => (
            <li key={scenario.text} className="flex items-start gap-2">
              <span className="font-mono text-[11px] leading-5 text-blue-700">
                {`SC-${String(index + 1).padStart(2, "0")}`}
              </span>
              <span className="min-w-0 flex-1 text-[12px] leading-5 text-ink-2">
                {scenario.text}
              </span>
              <span className="tag" data-tone={TYPE_TONE[scenario.type] ?? "info"}>
                {scenario.type}
              </span>
            </li>
          ))}
        </ul>
      </section>

      <section>
        <h3 className="text-[13px] leading-5 font-semibold text-ink">
          Stays the same
        </h3>
        <ul className="mt-1.5 flex list-none flex-col gap-1.5 p-0">
          {def.unchanged.map((item) => (
            <li
              key={item}
              className="flex items-start gap-2 text-[12px] leading-5 text-ink-2"
            >
              <CheckCircleIcon
                className="mt-0.5 h-3.5 w-3.5 shrink-0 text-success-600"
                aria-hidden="true"
                {...ICON}
              />
              {item}
            </li>
          ))}
        </ul>
      </section>

      <section>
        <h3 className="text-[13px] leading-5 font-semibold text-ink">
          Approves the scope
        </h3>
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          {approverIds(system, change.approverRoles).map((id) => (
            <span key={id} className="tag">
              {personName(id)}
            </span>
          ))}
        </div>
        <p className="mt-1.5 text-[12px] leading-5 text-ink-3">
          {def.complianceNote}
        </p>
      </section>
    </aside>
  );
}

export default function ChangeScope({ system, onChangeView, onOpenConversation }) {
  useChanges(system.id);
  const [confirming, setConfirming] = useState(false);
  const [toast, setToast] = useState(null);

  const open = openChange(system) || latest(system);

  if (!open) {
    return (
      <div className="mx-auto flex max-w-[1200px] flex-col gap-4">
        <LockedState
          reason="No change is in progress. Changes start from an AIAE suggestion in monitoring."
          onGo={() => onChangeView?.("overview", "monitor")}
          goLabel="Open monitoring"
        />
      </div>
    );
  }

  const def = defFor(system, open.recId);
  const answered = answeredCount(def, open);
  const all = answered === def.questions.length;
  const approved = scopeApproved(open);
  const can = canDecide(system, open.approverRoles);
  const approverNames = names(approverIds(system, open.approverRoles));

  const summary = fill(system, open, def.summary).split(/\n\s*\n/)[0];

  const onAnswer = (questionId, value) => {
    answerQuestion(system, open.id, questionId, value);
  };

  const approve = () => {
    approveScope(system, open.id);
    setConfirming(false);
    setToast({
      tone: "success",
      title: "Scope approved!",
      text: `AIAE builds Version ${open.workingVersion} in the test sandbox next.`,
    });
    onChangeView?.("build-test");
  };

  const send = () => {
    sendScopeForApproval(system, open.id);
    setToast({
      tone: "info",
      title: "Request recorded",
      text: "Building starts after the named approver decides.",
    });
  };

  let action;
  if (approved) {
    action = (
      <button
        type="button"
        className="btn btn--primary"
        onClick={() => onChangeView?.("build-test")}
      >
        Continue to build and test
      </button>
    );
  } else if (open.approvalPending) {
    action = (
      <button type="button" className="btn btn--approve" disabled>
        Waiting for {approverNames}
      </button>
    );
  } else if (can) {
    action = (
      <button
        type="button"
        className="btn btn--approve"
        onClick={() => setConfirming(true)}
        disabled={!all}
        title={all ? undefined : `Answer the ${def.questions.length} questions first.`}
      >
        <CheckBadgeIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
        Approve scope
      </button>
    );
  } else {
    action = (
      <button
        type="button"
        className="btn btn--primary"
        onClick={send}
        disabled={!all}
        title={all ? undefined : `Answer the ${def.questions.length} questions first.`}
      >
        <PaperAirplaneIcon
          className="h-4 w-4 shrink-0"
          aria-hidden="true"
          {...ICON}
        />
        Send for approval to {approverNames}
      </button>
    );
  }

  return (
    <div className="mx-auto flex max-w-[1200px] flex-col gap-4">
      <ProgressStrip system={system} change={open} />

      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 lg:grid-cols-[minmax(0,1fr)_360px]">
        <section className="card flex flex-col gap-3 px-4 py-4 sm:px-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="card__title">Agree the scope with AIAE</h2>
            <span
              className="tag"
              data-tone={all ? "success" : "info"}
            >
              {answered} of {def.questions.length} answered
            </span>
          </div>

          <p className="text-[13px] leading-6 text-ink-2">{summary}</p>

          <ScopeRows system={system} def={def} change={open} onAnswer={onAnswer} />

          <div className="flex flex-wrap items-center gap-2 border-t border-line pt-3">
            <button
              type="button"
              className={all ? "btn btn--secondary" : "btn btn--primary"}
              onClick={() => onOpenConversation?.()}
            >
              <ChatBubbleLeftRightIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              {all ? "Review the conversation" : "Answer in the conversation panel"}
            </button>
            <span className="text-[12px] leading-5 text-ink-3">
              {all
                ? `All ${def.questions.length} questions are answered. Check "What changes", then approve the scope below.`
                : "AIAE asks a few short questions to agree the scope. Answer them here, or in the Conversation panel."}
            </span>
          </div>
        </section>

        <WhatChanges system={system} def={def} change={open} />
      </div>

      <DecisionBar
        icon={approved ? CheckCircleIcon : SparklesIcon}
        status={approved ? "approved" : "ready"}
        title={
          approved
            ? "Scope approved"
            : all
              ? "Scope ready for approval"
              : `${answered} of ${def.questions.length} questions answered`
        }
        sub={
          approved
            ? `By ${personName(open.gates.scope.approvedBy)} · AIAE builds Version ${open.workingVersion} next.`
            : `${approverNames} approves. Version ${open.baseVersion} keeps running.`
        }
        actions={action}
      />

      {confirming && (
        <Dialog
          title={`Approve the scope of ${open.id}?`}
          description={`AIAE builds Version ${open.workingVersion} in the test sandbox and runs every scenario plus 3 new ones. Version ${open.baseVersion} keeps running.`}
          onClose={() => setConfirming(false)}
          footer={
            <>
              <button
                type="button"
                className="btn btn--secondary"
                onClick={() => setConfirming(false)}
              >
                Cancel
              </button>
              <button type="button" className="btn btn--approve" onClick={approve}>
                <CheckBadgeIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
                Approve scope
              </button>
            </>
          }
        >
          <div className="flex items-start gap-3 rounded-ctl border border-line bg-n-25 px-3.5 py-3">
            <CircleStackIcon
              className="mt-0.5 h-5 w-5 shrink-0 text-blue-700"
              aria-hidden="true"
              {...ICON}
            />
            <p className="text-[13px] leading-6 text-ink-2">
              {def.diff.reqId} changes, 3 new scenarios are added, and nothing
              else changes. Only affected reviews repeat after this.
            </p>
          </div>
        </Dialog>
      )}

      {toast && (
        <Toast
          tone={toast.tone}
          title={toast.title}
          text={toast.text}
          onClose={() => setToast(null)}
        />
      )}
    </div>
  );
}
