/* eslint-disable react-refresh/only-export-components --
The handover job is one screen: the store the release lifecycle reads lives
here beside the view that writes it. */
import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  ArrowRightIcon,
  CheckCircleIcon,
  CheckIcon,
  ClipboardDocumentIcon,
  DocumentArrowDownIcon,
  ExclamationTriangleIcon,
  InformationCircleIcon,
  RocketLaunchIcon,
} from "@heroicons/react/24/outline";
import Loader from "../../../util/Loader";
import Drawer from "../../../util/Drawer";
import ProgressRing from "../../../util/ProgressRing";
import { createSessionStore } from "../../../util/sessionStore";
import { useDevMode } from "../../../hooks/useDevMode";
import { directoryUsers, handover, systemSettings } from "../../../data/mockData";
import { uatProgress } from "../UT/UserTesting";

const ICON = { strokeWidth: 1.75 };

const PREP_TICK = 1000;
const RELEASE_TICK = 1100;

export const handoverProgress = createSessionStore(() => ({
  preparing: false,
  prepStep: 0,
  prepared: false,
  reviewed: {},
  releasing: false,
  releaseStep: 0,
  released: false,
  releasedAt: null,
  approvedAt: null,
  approvedBy: null,
}));

export const handoverStagePercent = (systemId) => {
  const state = handoverProgress.read(systemId);
  if (state.released) return 100;
  const total = handover.documents.length;
  const reviewed = handover.documents.filter(
    (doc) => state.reviewed[doc.id],
  ).length;
  return Math.round((reviewed / total) * 80);
};

const fmtDateTime = (ms) =>
  new Date(ms).toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });

const personById = (id) => directoryUsers.find((user) => user.id === id) ?? null;

const ownerFor = (ownerKey) => {
  const entry = handover.people.find((person) => person.key === ownerKey);
  return entry ? personById(entry.dir) : null;
};

const roleFor = (ownerKey) =>
  handover.people.find((person) => person.key === ownerKey)?.role ?? "";

const deploymentOwner = ownerFor("deploymentOwner");

/** Fills {system}, {v}, {branch} and the named roles in a document body. */
const fill = (text) => {
  if (!text) return "";
  let out = String(text);

  handover.people.forEach((person) => {
    const user = personById(person.dir);
    out = out.split(`{${person.key}}`).join(user ? user.name : person.role);
  });

  return out
    .split("{system}")
    .join(systemSettings.general.shortName)
    .split("{v}")
    .join(String(handover.version))
    .split("{branch}")
    .join(systemSettings.repository.workingBranch);
};

function Stat({ label, value, tone = false }) {
  return (
    <div className="min-w-0 rounded-ctl border border-line bg-n-25 px-2 py-2 text-center sm:px-3 lg:min-w-[86px]">
      <dt className="eyebrow">{label}</dt>
      <dd className="mt-1">
        {tone ? (
          <span
            className={`inline-flex items-center gap-1 text-[12px] leading-5 font-semibold sm:gap-1.5 sm:text-[13px] ${
              tone === "approved" ? "text-success-700" : "text-warning-700"
            }`}
          >
            <span
              aria-hidden="true"
              className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                tone === "approved" ? "bg-success-600" : "bg-warning-500"
              }`}
            />
            {value}
          </span>
        ) : (
          <span className="text-[15px] leading-5 font-semibold text-ink tabular-nums">
            {value}
          </span>
        )}
      </dd>
    </div>
  );
}

function DocumentDrawer({ doc, reviewed, onToggleReviewed, onClose }) {
  return (
    <Drawer
      title={doc.name}
      description={doc.lead ? fill(doc.lead) : undefined}
      onClose={onClose}
      width={640}
      footer={
        <>
          <button type="button" className="btn btn--ghost" onClick={onClose}>
            Close
          </button>
          <button
            type="button"
            className={reviewed ? "btn btn--secondary" : "btn btn--approve"}
            onClick={() => onToggleReviewed(!reviewed)}
          >
            <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            {reviewed ? "Reopen for review" : "Mark reviewed"}
          </button>
        </>
      }
    >
      <div className="flex flex-col gap-5">
        <div className="flex flex-wrap items-center gap-3">
          {ownerFor(doc.ownerKey) && (
            <span className="flex items-center gap-2">
              <span className="avatar avatar--20 shrink-0">
                {ownerFor(doc.ownerKey).initials}
              </span>
              <span className="text-[13px] leading-5 text-ink-2">
                {ownerFor(doc.ownerKey).name} · {roleFor(doc.ownerKey)}
              </span>
            </span>
          )}
          <span className="font-mono text-[12px] leading-5 text-ink-3">
            {doc.id}-v{handover.version}.pdf
          </span>
        </div>

        {reviewed && (
          <p
            className="banner flex items-center gap-2 px-4 py-2.5 text-[13px] leading-5 font-semibold text-success-700"
            data-tone="success"
          >
            <CheckCircleIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            Reviewed
          </p>
        )}

        {doc.sections.map((section) => {
          const lines = fill(section.body)
            .split("\n")
            .filter((line) => line.length);
          const isList = lines.every((line) => line.startsWith("- "));

          return (
            <section key={section.title}>
              <h3 className="text-[14px] leading-6 font-semibold text-ink">
                {fill(section.title)}
              </h3>
              {isList ? (
                <ul className="m-0 mt-1.5 flex list-disc flex-col gap-1 pl-5 text-[13px] leading-5 text-ink-2">
                  {lines.map((line) => (
                    <li key={line}>{line.replace("- ", "")}</li>
                  ))}
                </ul>
              ) : (
                lines.map((line) => (
                  <p
                    key={line}
                    className="mt-1.5 text-[13px] leading-6 text-ink-2"
                  >
                    {line}
                  </p>
                ))
              )}
            </section>
          );
        })}
      </div>
    </Drawer>
  );
}

function DocumentRow({ doc, reviewed, onOpen, onToggleReviewed }) {
  const owner = ownerFor(doc.ownerKey);

  return (
    <div className="flex flex-wrap items-center gap-3 border-t border-line px-5 py-3.5 transition-colors duration-150 hover:bg-n-25 sm:px-6">
      <span
        aria-hidden="true"
        className="grid h-9 w-9 shrink-0 place-items-center rounded-ctl bg-n-25 text-ink-3"
      >
        <DocumentArrowDownIcon className="h-4 w-4" {...ICON} />
      </span>

      <div className="min-w-0 flex-[1_1_14rem]">
        <strong className="block text-[14px] leading-5 font-semibold text-ink">
          {doc.name}
        </strong>
        <span className="block text-[12px] leading-5 text-ink-3">
          {owner ? `${owner.name} · ${roleFor(doc.ownerKey)}` : ""} ·{" "}
          <span className="font-mono">
            {doc.id}-v{handover.version}.pdf
          </span>
        </span>
      </div>

      <button
        type="button"
        className="btn btn--sm btn--secondary max-sm:ml-12"
        onClick={onOpen}
      >
        <ClipboardDocumentIcon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" {...ICON} />
        Open
      </button>

      <label className="flex cursor-pointer items-center gap-2 text-[13px] leading-5 text-ink-2">
        <input
          type="checkbox"
          className="check"
          checked={reviewed}
          onChange={(event) => onToggleReviewed(event.target.checked)}
        />
        Reviewed
      </label>
    </div>
  );
}

export default function Handover({ system, onRequestChanges, onApproveHandover }) {
  const location = useLocation();
  const navigate = useNavigate();
  const uat = uatProgress.use(system.id);
  const state = handoverProgress.use(system.id);
  const { on: devMode } = useDevMode();
  const [openDoc, setOpenDoc] = useState(null);

  /* In dev mode user testing counts as signed off, so arriving here prepares
     the release documents straight away instead of pointing back at UAT. */
  const signedOff = devMode || Boolean(uat.signedOff);

  /* The release documents are prepared once user testing is signed off. */
  useEffect(() => {
    if (!signedOff || state.prepared || state.preparing) return;
    handoverProgress.write(system.id, (current) => ({
      ...current,
      preparing: true,
      prepStep: 0,
    }));
  }, [signedOff, state.prepared, state.preparing, system.id]);

  useEffect(() => {
    if (location.state?.startHandover !== true || state.prepared || state.preparing)
      return;
    handoverProgress.write(system.id, (current) => ({
      ...current,
      preparing: true,
      prepStep: 0,
    }));
  }, [location.state, state.prepared, state.preparing, system.id]);

  useEffect(() => {
    if (!state.preparing) return undefined;

    const timer = setInterval(() => {
      let finished = false;

      handoverProgress.write(system.id, (current) => {
        const next = Math.min(current.prepStep + 1, handover.prepSteps.length);
        finished = next >= handover.prepSteps.length;

        return {
          ...current,
          prepStep: next,
          preparing: !finished,
          prepared: finished ? true : current.prepared,
        };
      });

      if (finished) clearInterval(timer);
    }, PREP_TICK);

    return () => clearInterval(timer);
  }, [state.preparing, system.id]);

  useEffect(() => {
    if (!state.releasing) return undefined;

    const timer = setInterval(() => {
      let finished = false;

      handoverProgress.write(system.id, (current) => {
        const next = Math.min(current.releaseStep + 1, handover.releaseSteps.length);
        finished = next >= handover.releaseSteps.length;

        return {
          ...current,
          releaseStep: next,
          releasing: !finished,
          released: finished ? true : current.released,
          releasedAt: finished ? (current.releasedAt ?? Date.now()) : current.releasedAt,
        };
      });

      if (finished) clearInterval(timer);
    }, RELEASE_TICK);

    return () => clearInterval(timer);
  }, [state.releasing, system.id]);

  const toggleReviewed = (docId, reviewed) =>
    handoverProgress.write(system.id, (current) => ({
      ...current,
      reviewed: { ...current.reviewed, [docId]: reviewed },
    }));

  const approve = () => {
    handoverProgress.write(system.id, (current) => ({
      ...current,
      approvedAt: Date.now(),
      approvedBy: deploymentOwner?.id ?? null,
      releasing: true,
      releaseStep: 0,
    }));
    onApproveHandover?.();
  };

  const reviewedCount = handover.documents.filter(
    (doc) => state.reviewed[doc.id],
  ).length;
  const totalDocs = handover.documents.length;
  const ready = reviewedCount === totalDocs;
  const released = Boolean(state.released);

  if (!signedOff) {
    return (
      <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
        <section className="card flex flex-col gap-3 px-5 py-6 sm:px-6">
          <span className="grid h-9 w-9 place-items-center rounded-ctl bg-blue-50 text-blue-700">
            <InformationCircleIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
          </span>
          <h1 className="text-[16px] leading-6 font-semibold text-ink">
            User testing has not been signed off yet
          </h1>
          <p className="max-w-[64ch] text-[14px] leading-6 text-ink-2">
            The handover package is drafted after user testing is signed off.
            Once the testers approve every test case, AIAE prepares the release
            documents for review.
          </p>
          <div>
            <button
              type="button"
              className="btn btn--primary"
              onClick={() => navigate(`/systems/${system.id}/uat/testing`)}
            >
              Open user testing
            </button>
          </div>
        </section>
      </div>
    );
  }

  if (state.preparing) {
    const current = handover.prepSteps[
      Math.min(state.prepStep, handover.prepSteps.length - 1)
    ];

    return (
      <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
        <Loader
          title="Preparing go live documents"
          subtitle={`${state.prepStep} of ${handover.prepSteps.length} · ${current?.label ?? "Preparing documents"}`}
          lines={handover.prepSteps.map((step) => ({ id: step.id, label: step.label }))}
          current={state.prepStep}
          onStop={() => {}}
          agent={{
            title: "Release agent",
            icon: RocketLaunchIcon,
            desc: `Drafting the ${totalDocs} release documents from the approved work and the evidence report`,
          }}
        />
      </div>
    );
  }

  if (state.releasing) {
    const current = handover.releaseSteps[
      Math.min(state.releaseStep, handover.releaseSteps.length - 1)
    ];

    return (
      <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
        <Loader
          title={`Handing over Version ${handover.version}`}
          subtitle={`${state.releaseStep} of ${handover.releaseSteps.length} · ${current?.label ?? "Releasing"}`}
          lines={handover.releaseSteps.map((step) => ({
            id: step.id,
            label: fill(step.label),
          }))}
          current={state.releaseStep}
          onStop={() => {}}
          agent={{
            title: "Release agent",
            icon: RocketLaunchIcon,
            desc: `Recording Version ${handover.version} and linking live monitoring for this system`,
          }}
        />
      </div>
    );
  }

  if (released) {
    return (
      <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
        <section className="card flex flex-col gap-4 px-5 py-6 sm:px-6">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">

          <div className="flex min-w-0 items-start gap-3 sm:gap-4">
            <span className="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-success-50 text-success-700">
              <CheckCircleIcon className="h-6 w-6" aria-hidden="true" {...ICON} />
            </span>
            <div className="min-w-0">
              <p className="eyebrow text-success-700">Handover approved</p>
              <h1 className="mt-0.5 text-[17px] leading-6 font-semibold text-ink">
                Version {handover.version} is ready in Monitoring
              </h1>
              <p className="mt-1 text-[13px] leading-5 text-ink-2">
                Approved by {deploymentOwner?.name ?? "the Deployment Owner"} ·
                Deployment Owner
                {state.releasedAt
                  ? ` · ${fmtDateTime(state.releasedAt)}`
                  : ""}
              </p>
            </div>
          </div>
          <button
              type="button"
              className="btn btn--primary w-full shrink-0 sm:w-auto"
              onClick={() => navigate(`/systems/${system.id}/monitor/connections`)}>
              Open monitoring connections
          </button>
          </div>
        </section>

        {/* ── Release record ─── */}
        <article className="card overflow-hidden px-0 py-0">
          <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
            <div className="min-w-0">
              <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
                <span
                  aria-hidden="true"
                  className="h-1.5 w-1.5 rounded-full bg-ai-500"
                />
                AIAE Handover · Release record
              </p>

              <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
                Version {handover.version} go-live
              </h2>
              <p className="mt-1.5 max-w-[68ch] text-[13px] leading-5 text-ink-2">
                {handover.wholeProgramme}. This record keeps the approved release
                documents, the people who own them and the branch the version
                was built from.
              </p>
            </div>

            <dl className="grid shrink-0 grid-cols-3 gap-2 lg:flex">
              <Stat label="Version" value={handover.version} />
              <Stat label="Documents" value={totalDocs} />
              <Stat label="Status" value="Released" tone="approved" />
            </dl>
          </header>

          <dl className="px-5 sm:px-6">
            {[
              {
                label: "Released at",
                value: state.releasedAt ? fmtDateTime(state.releasedAt) : "—",
              },
              {
                label: "Approved by",
                value: `${
                  deploymentOwner?.name ?? "Not assigned"
                } · Deployment Owner`,
              },
              { label: "Version", value: `Version ${handover.version}` },
              {
                label: "Branch",
                value: systemSettings.repository.workingBranch,
                mono: true,
              },
              {
                label: "Repository",
                value: systemSettings.repository.repository,
                mono: true,
              },
              {
                label: "Programme",
                value: handover.wholeProgramme,
              },
            ].map((row) => (
              <div
                key={row.label}
                className="grid grid-cols-1 gap-x-4 gap-y-0.5 border-b border-line py-2.5 last:border-0 sm:grid-cols-[160px_minmax(0,1fr)]"
              >
                <dt className="text-[13px] leading-5 text-ink-3">{row.label}</dt>
                <dd className="min-w-0 text-[13px] leading-5">
                  {row.mono ? (
                    <code className="rounded-xs bg-ai-50 px-1.5 py-0.5 text-ink-2">
                      {row.value}
                    </code>
                  ) : (
                    <span className="font-semibold text-ink">{row.value}</span>
                  )}
                </dd>
              </div>
            ))}
          </dl>
        </article>

        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          {/* ── Released documents ─── */}
          <article className="card overflow-hidden px-0 py-0">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-5 py-4 sm:px-6">
              <div className="min-w-0">
                <h3 className="text-[15px] leading-5 font-semibold text-ink">
                  Released documents
                </h3>
                <p className="mt-0.5 text-[13px] leading-5 text-ink-3">
                  The {totalDocs} files approved for this release.
                </p>
              </div>
              <span className="text-[13px] leading-5 text-ink-3 tabular-nums">
                {totalDocs} files
              </span>
            </div>

            <ul className="m-0 flex list-none flex-col p-0">
              {handover.documents.map((doc) => {
                const owner = ownerFor(doc.ownerKey);

                return (
                  <li
                    key={doc.id}
                    className="flex flex-wrap items-center gap-3 border-b border-line px-5 py-3.5 last:border-0 sm:px-6"
                  >
                    <span
                      aria-hidden="true"
                      className="grid h-9 w-9 shrink-0 place-items-center rounded-ctl bg-success-50 text-success-700"
                    >
                      <CheckIcon className="h-4 w-4" {...ICON} />
                    </span>

                    <div className="min-w-0 flex-[1_1_14rem]">
                      <strong className="block text-[14px] leading-5 font-semibold text-ink">
                        {doc.name}
                      </strong>
                      <span className="block text-[12px] leading-5 text-ink-3">
                        {owner ? `${owner.name} · ${roleFor(doc.ownerKey)}` : ""} ·{" "}
                        <span className="font-mono">
                          {doc.id}-v{handover.version}.pdf
                        </span>
                      </span>
                    </div>

                    <button
                      type="button"
                      className="btn btn--sm btn--secondary max-sm:ml-12"
                      onClick={() => setOpenDoc(doc)}
                    >
                      <ClipboardDocumentIcon
                        className="h-3.5 w-3.5 shrink-0"
                        aria-hidden="true"
                        {...ICON}
                      />
                      Open
                    </button>
                  </li>
                );
              })}
            </ul>
          </article>

          <div className="flex flex-col gap-4">
            {/* ── Ownership ─── */}
            <article className="card overflow-hidden px-0 py-0">
              <div className="border-b border-line px-5 py-4 sm:px-6">
                <h3 className="text-[15px] leading-5 font-semibold text-ink">
                  Ownership after go-live
                </h3>
                <p className="mt-0.5 text-[13px] leading-5 text-ink-3">
                  Who owns each part of the live system from now on.
                </p>
              </div>

              <ul className="m-0 flex list-none flex-col p-0">
                {handover.people.map((person) => {
                  const user = personById(person.dir);

                  return (
                    <li
                      key={person.key}
                      className="flex items-center gap-3 border-b border-line px-5 py-3 last:border-0 sm:px-6"
                    >
                      <span className="avatar avatar--32 shrink-0">
                        {user?.initials ?? "—"}
                      </span>

                      <div className="min-w-0 flex-1">
                        <p className="truncate text-[13px] leading-5 font-semibold text-ink">
                          {user?.name ?? person.role}
                        </p>
                        <p className="truncate text-[12px] leading-4 text-ink-3">
                          {person.role}
                        </p>
                      </div>
                    </li>
                  );
                })}
              </ul>
            </article>

            {/* ── What happens next ─── */}
            <article className="card overflow-hidden px-0 py-0">
              <div className="border-b border-line px-5 py-4 sm:px-6">
                <h3 className="text-[15px] leading-5 font-semibold text-ink">
                  What happens next
                </h3>
                <p className="mt-0.5 text-[13px] leading-5 text-ink-3">
                  Steps recorded when Version {handover.version} was released.
                </p>
              </div>

              <ol className="m-0 flex list-none flex-col p-0">
                {handover.releaseSteps.map((step, index) => (
                  <li
                    key={step.id}
                    className="flex items-start gap-3 border-b border-line px-5 py-3 last:border-0 sm:px-6"
                  >
                    <span
                      aria-hidden="true"
                      className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full bg-success-50 text-[11px] leading-none font-semibold text-success-700 tabular-nums"
                    >
                      {index + 1}
                    </span>
                    <p className="min-w-0 text-[13px] leading-5 text-ink-2">
                      {fill(step.label)}
                    </p>
                  </li>
                ))}
              </ol>
            </article>
          </div>
        </div>

        {/* ── Next stage ─── */}
        <section className="card flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <div className="min-w-0">
            <p className="m-0 text-[14px] leading-6 font-semibold text-ink">
              Next stage · Monitoring
            </p>
            <p className="mt-0.5 mb-0 text-[13px] leading-5 text-ink-3">
              Connect the live channels so system health and campaign
              performance start reporting for Version {handover.version}.
            </p>
          </div>

          <button
            type="button"
            onClick={() => navigate(`/systems/${system.id}/monitor/connections`)}
            className="btn btn--primary w-full shrink-0 sm:w-auto"
          >
            Open monitoring connections
            <ArrowRightIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
          </button>
        </section>

        {openDoc && (
          <DocumentDrawer
            doc={openDoc}
            reviewed={Boolean(state.reviewed[openDoc.id])}
            onToggleReviewed={(reviewed) => toggleReviewed(openDoc.id, reviewed)}
            onClose={() => setOpenDoc(null)}
          />
        )}
      </div>
    );
  }

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-ai-500"
              />
              AIAE Handover · Release
            </p>

            <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              Production handover
            </h2>
            <p className="mt-1.5 max-w-[68ch] text-[13px] leading-5 text-ink-2">
              Review the {totalDocs} release documents. Approval records Version{" "}
              {handover.version} and opens monitoring setup for this system.
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2 lg:flex">
            <Stat label="Reviewed" value={`${reviewedCount}/${totalDocs}`} />
            <Stat label="Version" value={handover.version} />
            <Stat
              label="Status"
              value={ready ? "Ready" : "In review"}
              tone={ready ? "approved" : true}
            />
          </dl>
        </header>

        <section className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-5 pt-6 pb-6 sm:px-8">
          <div className="min-w-0">
            <h3 className="text-[15px] leading-5 font-semibold text-ink">
              Release documents
            </h3>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-3">
              Open each file, check the content, then mark it reviewed.
            </p>
          </div>
          <span className="text-[13px] leading-5 text-ink-3 tabular-nums">
            {totalDocs} of {totalDocs} files · {reviewedCount} reviewed
          </span>
        </section>

        {handover.documents.map((doc) => (
          <DocumentRow
            key={doc.id}
            doc={doc}
            reviewed={Boolean(state.reviewed[doc.id])}
            onOpen={() => setOpenDoc(doc)}
            onToggleReviewed={(reviewed) => toggleReviewed(doc.id, reviewed)}
          />
        ))}
      </article>

      {/* ── Approval gate bar, in flow under the documents ─── */}
      <section className="card flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <div className="flex min-w-0 items-start gap-3">
          <ProgressRing
            percent={(reviewedCount / totalDocs) * 100}
            size={32}
            tone={ready ? "success" : "blue"}
            showValue
          />
          <div className="min-w-0">
            <p className="m-0 text-[14px] leading-6 font-semibold text-ink">
              {ready
                ? `All ${totalDocs} release documents reviewed`
                : `${reviewedCount} of ${totalDocs} documents reviewed`}
            </p>
            <p className="mt-0.5 mb-0 text-[13px] leading-5 text-ink-3">
              You&apos;re approving as Deployment Owner ·{" "}
              {deploymentOwner?.name ?? "Not assigned"}
            </p>
          </div>
        </div>

        <div className="flex shrink-0 flex-col gap-2 sm:flex-row">
          <button
            type="button"
            onClick={onRequestChanges}
            className="btn btn--secondary"
          >
            Request changes
          </button>
          <button
            type="button"
            onClick={approve}
            disabled={!ready}
            title={
              ready
                ? undefined
                : "Every release document must be reviewed first"
            }
            className="btn btn--approve max-sm:h-auto max-sm:min-h-10 max-sm:py-2 max-sm:text-center max-sm:whitespace-normal"
          >
            <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            Approve handover and continue to monitoring
          </button>
        </div>
      </section>

      {!ready && (
        <p className="flex items-center gap-1.5 px-1 text-[13px] leading-5 text-warning-700">
          <ExclamationTriangleIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          {totalDocs - reviewedCount} release document
          {totalDocs - reviewedCount === 1 ? "" : "s"} still to review before
          approval.
        </p>
      )}

      {openDoc && (
        <DocumentDrawer
          doc={openDoc}
          reviewed={Boolean(state.reviewed[openDoc.id])}
          onToggleReviewed={(reviewed) => toggleReviewed(openDoc.id, reviewed)}
          onClose={() => setOpenDoc(null)}
        />
      )}
    </div>
  );
}
