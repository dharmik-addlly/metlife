/* eslint-disable react-refresh/only-export-components --
   The connection status the monitor rail reads lives here beside the view
   that lets people check and configure the sources. */
import { useEffect, useState } from "react";
import {
  ArrowPathIcon,
  ArrowRightIcon,
  CheckCircleIcon,
  CheckIcon,
  ChevronRightIcon,
  CircleStackIcon,
  ClockIcon,
  CpuChipIcon,
  DocumentTextIcon,
  ExclamationCircleIcon,
  ExclamationTriangleIcon,
  LockClosedIcon,
  MinusCircleIcon,
  PaperAirplaneIcon,
  ArrowsRightLeftIcon,
  ServerStackIcon,
  ShieldCheckIcon,
  SignalIcon,
} from "@heroicons/react/24/outline";
import Drawer from "../../../util/Drawer";
import Dialog from "../../../util/Dialog";
import Dropdown from "../../../util/Dropdown";
import { createSessionStore } from "../../../util/sessionStore";
import { monitoringConnections } from "../../../data/mockData";
import { handoverProgress } from "../Handover/Handover";

const ICON = { strokeWidth: 1.75 };

const SOURCE_ICONS = {
  database: CircleStackIcon,
  "file-text": DocumentTextIcon,
  activity: SignalIcon,
  send: PaperAirplaneIcon,
  "hand-off": ArrowsRightLeftIcon,
  bot: CpuChipIcon,
};

const ENVIRONMENT_OPTIONS = [
  { id: "production", label: "Production" },
  { id: "uat", label: "User testing" },
];

export const connectionsProgress = createSessionStore(() => ({
  sources: {},
  checkedAt: null,
  environmentConfigured: false,
}));

const catalog = () =>
  monitoringConnections.sources.map((source) => ({
    ...source,
    builtIn: Boolean(source.builtIn),
    status: source.status,
    mode: source.mode ?? null,
  }));

const sourceRows = (systemId) => {
  const state = connectionsProgress.read(systemId);
  return catalog().map((source) => ({
    ...source,
    ...(state.sources[source.id] ?? {}),
  }));
};

/** True once every required (non built-in) source is connected or available.
    The Monitor analysis views stay locked until this is true. */
export const connectionsReady = (systemId) =>
  sourceRows(systemId).every(
    (row) =>
      row.builtIn || ["connected", "available"].indexOf(row.status) !== -1,
  );

/** Reactive version of connectionsReady, so views re-render when it flips. */
export const useConnectionsReady = (systemId) => {
  connectionsProgress.use(systemId);

  return connectionsReady(systemId);
};

const sourceStatus = (row) => {
  if (row.status === "available")
    return { label: "Built in", tone: "success", icon: CheckCircleIcon };
  if (row.status === "connected")
    return {
      label: row.mode === "demo" ? "Demo connected" : "Connected",
      tone: row.mode === "demo" ? "info" : "success",
      icon: CheckCircleIcon,
    };
  if (row.status === "failed")
    return { label: "Check failed", tone: "danger", icon: ExclamationTriangleIcon };
  if (row.status === "needs-approval")
    return { label: "Approval needed", tone: "warning", icon: ClockIcon };
  if (row.status === "checking")
    return { label: "Checking…", tone: "info", icon: ArrowPathIcon };
  return { label: "Not connected", tone: "neutral", icon: MinusCircleIcon };
};

const readinessState = (rows) => {
  const missing = rows.filter(
    (row) =>
      !row.builtIn && ["connected", "available"].indexOf(row.status) === -1,
  );

  if (missing.length) {
    return {
      tone: "warning",
      icon: ExclamationCircleIcon,
      label: "Partial evidence",
      detail: missing.map((row) => `${row.name}: ${row.impact}`).join(" "),
      missing,
    };
  }

  return {
    tone: "success",
    icon: CheckCircleIcon,
    label: "Ready to analyse",
    detail: "All required evidence sources are available.",
    missing: [],
  };
};

const TONE_TEXT = {
  success: "text-success-700",
  warning: "text-warning-700",
  danger: "text-danger-700",
  info: "text-blue-700",
  neutral: "text-ink-3",
};

const TONE_BG = {
  success: "bg-success-50",
  warning: "bg-warning-50",
  info: "bg-blue-50",
  danger: "bg-danger-50",
  neutral: "bg-n-25",
};

function StatusChip({ status }) {
  const Icon = status.icon;
  return (
    <span className="tag" data-tone={status.tone === "neutral" ? undefined : status.tone}>
      <Icon className="h-3 w-3" aria-hidden="true" {...ICON} />
      {status.label}
    </span>
  );
}

function ConnectionRow({ row, onOpen }) {
  const status = sourceStatus(row);
  const Icon = SOURCE_ICONS[row.icon] ?? ServerStackIcon;
  const checking = row.status === "checking";

  return (
    <li>
      <button
        type="button"
        onClick={onOpen}
        className="flex w-full flex-wrap items-center gap-x-4 gap-y-2 border-t border-line px-5 py-3.5 text-left transition-colors duration-150 first:border-t-0 hover:bg-n-25 sm:px-6"
      >
        <span
          aria-hidden="true"
          className={`grid h-9 w-9 shrink-0 place-items-center rounded-ctl ${TONE_BG[status.tone] ?? "bg-n-25"} ${TONE_TEXT[status.tone] ?? "text-ink-3"}`}
        >
          <Icon className="h-[18px] w-[18px]" {...ICON} />
        </span>

        <span className="min-w-0 flex-[1_1_15rem]">
          <strong className="block text-[14px] leading-5 font-semibold text-ink">
            {row.name}
          </strong>
          <span className="block text-[12px] leading-5 text-ink-3">
            {row.provider}
          </span>
        </span>

        <span className="hidden min-w-0 flex-[1_1_18rem] md:block">
          <strong className="block text-[12px] leading-4 font-medium text-ink-3">
            Data read
          </strong>
          <span className="block text-[12px] leading-5 text-ink-2">
            {row.data}
          </span>
        </span>

        <span className="ml-auto flex shrink-0 items-center gap-3">
          <span className="flex flex-col items-end gap-1">
            <StatusChip status={status} />
            <span className="text-[11px] leading-4 text-ink-3">
              {row.builtIn ? "Available with every run" : "Read-only"}
            </span>
          </span>
          {checking ? (
            <ArrowPathIcon
              className="h-4 w-4 animate-spin text-ink-3"
              aria-hidden="true"
              {...ICON}
            />
          ) : (
            <ChevronRightIcon
              className="h-4 w-4 text-ink-3"
              aria-hidden="true"
              {...ICON}
            />
          )}
        </span>
      </button>
    </li>
  );
}

function ConnectionDrawer({ row, onClose, onConfigure, onCheck }) {
  const status = sourceStatus(row);
  const Icon = SOURCE_ICONS[row.icon] ?? ServerStackIcon;

  const rows = [
    { label: "Data read", value: row.data },
    { label: "Analysis enabled", value: row.analysis },
    { label: "Access", value: "Read-only, approved fields only" },
    { label: "Approval", value: "Regional data approval and release approval" },
    { label: "Owner", value: row.owner },
    {
      label: "Retention",
      value:
        "Approved regional retention; sensitive values are removed from evidence and traces",
    },
  ];

  return (
    <Drawer
      title={row.name}
      description={row.provider}
      width={560}
      onClose={onClose}
      footer={
        row.builtIn ? (
          <button type="button" className="btn btn--primary" onClick={onClose}>
            Close
          </button>
        ) : (
          <>
            <button
              type="button"
              className="btn btn--secondary"
              onClick={onCheck}
            >
              <ArrowPathIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Check sample source
            </button>
            <button
              type="button"
              className="btn btn--primary"
              onClick={onConfigure}
            >
              <ServerStackIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Configure live source
            </button>
          </>
        )
      }
    >
      <div className="flex flex-col gap-5">
        <div className="flex items-center gap-3">
          <span
            aria-hidden="true"
            className={`grid h-10 w-10 place-items-center rounded-ctl ${TONE_BG[status.tone] ?? "bg-n-25"} ${TONE_TEXT[status.tone] ?? "text-ink-3"}`}
          >
            <Icon className="h-5 w-5" {...ICON} />
          </span>
          <StatusChip status={status} />
        </div>

        <dl className="grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-2">
          {rows.map((item) => (
            <div key={item.label} className="min-w-0">
              <dt className="text-[11px] leading-4 font-medium tracking-[0.04em] text-ink-3 uppercase">
                {item.label}
              </dt>
              <dd className="mt-1 text-[13px] leading-5 text-ink-2">
                {item.value}
              </dd>
            </div>
          ))}
        </dl>

        <p className="rounded-ctl bg-n-25 px-4 py-3 text-[12px] leading-5 text-ink-3">
          AIAE reads this source for analysis only. It cannot change the source
          or its configuration.
        </p>
      </div>
    </Drawer>
  );
}

function SetupDialog({ step, setStep, onClose, onFinish }) {
  const env = monitoringConnections.environment;
  const [environment, setEnvironment] = useState(env.environment);
  const steps = ["Environment", "Sources", "Check"];

  return (
    <Dialog
      title="Connect live environment"
      description="Production · India · Version 1"
      onClose={onClose}
      fit
      footer={
        <>
          <button
            type="button"
            className="btn btn--secondary"
            onClick={() => (step === 0 ? onClose() : setStep(step - 1))}
          >
            {step === 0 ? "Cancel" : "Back"}
          </button>
          {step < 2 ? (
            <button
              type="button"
              className="btn btn--primary"
              onClick={() => setStep(step + 1)}
            >
              Save and continue
              <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            </button>
          ) : (
            <button type="button" className="btn btn--primary" onClick={onFinish}>
              <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Save setup
            </button>
          )}
        </>
      }
    >
      <ol className="mb-5 flex list-none items-center gap-2 p-0">
        {steps.map((label, index) => (
          <li
            key={label}
            aria-current={index === step ? "step" : undefined}
            className="flex items-center gap-2"
          >
            <span
              className={`flex items-center gap-2 text-[13px] leading-5 ${
                index === step
                  ? "font-semibold text-ink"
                  : index < step
                    ? "text-ink-2"
                    : "text-ink-3"
              }`}
            >
              <span
                aria-hidden="true"
                className={`grid h-6 w-6 place-items-center rounded-full text-[12px] ${
                  index <= step ? "bg-primary text-on-solid" : "bg-n-100 text-ink-3"
                }`}
              >
                {index + 1}
              </span>
              {label}
            </span>
            {index < steps.length - 1 && (
              <ChevronRightIcon
                className="h-3.5 w-3.5 text-ink-3"
                aria-hidden="true"
                {...ICON}
              />
            )}
          </li>
        ))}
      </ol>

      <div className="mb-4 rounded-ctl bg-blue-50 px-4 py-3 text-[12px] leading-5 text-blue-800">
        Demo setup · No live environment is contacted. Use resource names and
        connection references only.
      </div>

      {step === 0 && (
        <div className="flex flex-col gap-4">
          <div>
            <label htmlFor="conn-url" className="label">
              Live application URL
            </label>
            <input
              id="conn-url"
              className="field mt-1.5"
              type="url"
              defaultValue={env.url}
            />
            <p className="hint mt-1.5">
              Use the deployed application address supplied by the Deployment
              Owner.
            </p>
          </div>
          <div>
            <label className="label">Environment</label>
            <Dropdown
              className="mt-1.5"
              label={
                ENVIRONMENT_OPTIONS.find(
                  (option) => option.id === environment,
                )?.label
              }
              ariaLabel="Environment"
              field
              full
              selected={environment}
              items={ENVIRONMENT_OPTIONS.map((option) => ({
                id: option.id,
                label: option.label,
                onSelect: () => setEnvironment(option.id),
              }))}
            />
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="conn-region" className="label">
                Region
              </label>
              <input
                id="conn-region"
                className="field mt-1.5"
                defaultValue={env.region}
                readOnly
              />
            </div>
            <div>
              <label htmlFor="conn-rg" className="label">
                Azure resource group
              </label>
              <input
                id="conn-rg"
                className="field mt-1.5"
                defaultValue={env.resourceGroup}
              />
            </div>
          </div>
          <div>
            <label htmlFor="conn-identity" className="label">
              Monitoring identity or connection reference
            </label>
            <input
              id="conn-identity"
              className="field mt-1.5"
              defaultValue={env.identity}
            />
            <p className="hint mt-1.5">
              Your cloud administrator grants this identity access to the
              selected resources. Store credentials in the approved vault.
            </p>
          </div>
        </div>
      )}

      {step === 1 && (
        <div className="flex flex-col gap-4">
          {monitoringConnections.setupFields.map((field) => (
            <div key={field.id}>
              <label htmlFor={`conn-${field.id}`} className="label">
                {field.label}
                {!field.required && (
                  <span className="ml-1.5 font-normal text-ink-3">Optional</span>
                )}
              </label>
              <input
                id={`conn-${field.id}`}
                className="field mt-1.5"
                defaultValue={env[field.id] ?? ""}
                placeholder={field.example}
              />
              <p className="hint mt-1.5">{field.hint}</p>
            </div>
          ))}
        </div>
      )}

      {step === 2 && (
        <div className="flex flex-col gap-4">
          <dl className="grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-2">
            {[
              { label: "Application", value: env.url },
              {
                label: "Environment",
                value:
                  ENVIRONMENT_OPTIONS.find((option) => option.id === environment)
                    ?.label ?? environment,
              },
              { label: "Region", value: env.region },
              { label: "Monitoring identity", value: env.identity },
            ].map((item) => (
              <div key={item.label} className="min-w-0">
                <dt className="text-[11px] leading-4 font-medium tracking-[0.04em] text-ink-3 uppercase">
                  {item.label}
                </dt>
                <dd className="mt-0.5 truncate text-[13px] leading-5 text-ink-2">
                  {item.value}
                </dd>
              </div>
            ))}
          </dl>
          <ul className="m-0 flex list-none flex-col gap-2 p-0">
            {monitoringConnections.readinessChecks.map((check) => (
              <li
                key={check.title}
                className="flex items-start gap-3 rounded-ctl border border-line px-4 py-3"
              >
                <CheckCircleIcon
                  className="mt-0.5 h-4 w-4 shrink-0 text-ink-3"
                  aria-hidden="true"
                  {...ICON}
                />
                <div className="min-w-0 flex-1">
                  <strong className="block text-[13px] leading-5 font-semibold text-ink">
                    {check.title}
                  </strong>
                  <p className="mt-0.5 text-[12px] leading-5 text-ink-2">
                    {check.body}
                  </p>
                </div>
                <span className="shrink-0 text-[11px] leading-5 text-ink-3">
                  Live check pending
                </span>
              </li>
            ))}
          </ul>
          <p className="text-[12px] leading-5 text-ink-3">
            Live checks run through the monitoring service after deployment.
            This demo can check the setup fields only.
          </p>
        </div>
      )}
    </Dialog>
  );
}

export default function Connections({ system, onContinue }) {
  const state = connectionsProgress.use(system.id);
  const handover = handoverProgress.use(system.id);
  const rows = sourceRows(system.id);
  const [openId, setOpenId] = useState(null);
  const [setupStep, setSetupStep] = useState(null);

  const openRow = rows.find((row) => row.id === openId) ?? null;
  const readiness = readinessState(rows);
  const ready = readiness.missing.length === 0;
  const available = rows.filter(
    (row) => !row.builtIn && ["connected", "available"].indexOf(row.status) !== -1,
  ).length;
  const required = rows.filter((row) => !row.builtIn).length;

  const setSourceStatus = (id, status) =>
    connectionsProgress.write(system.id, (current) => ({
      ...current,
      sources: {
        ...current.sources,
        [id]: { ...(current.sources[id] ?? {}), status },
      },
      checkedAt: status === "checking" ? current.checkedAt : Date.now(),
    }));

  const checkSource = (id) => {
    setSourceStatus(id, "checking");
    window.setTimeout(() => setSourceStatus(id, "connected"), 1100);
  };

  useEffect(() => {
    if (setupStep === null) return undefined;
    const onKey = (event) => {
      if (event.key === "Escape") setSetupStep(null);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [setupStep]);

  const configure = (id) => {
    setOpenId(null);
    setSetupStep(0);
    if (id) setSourceStatus(id, "connected");
  };

  return (
    <div className="mx-auto flex max-w-[1200px] flex-col gap-4">
      {handover.released && (
        <div
          className="banner flex flex-wrap items-center gap-3"
          data-tone="success"
        >
          <CheckCircleIcon
            className="h-5 w-5 shrink-0 text-success-700"
            aria-hidden="true"
            {...ICON}
          />
          <div className="min-w-0 flex-[1_1_16rem]">
            <p className="text-[14px] leading-6 font-semibold text-ink">
              Handover complete for {system.name}
            </p>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
              Version 1 handover approved. Connect the deployed environment to
              begin live monitoring.
            </p>
          </div>
          <span className="tag shrink-0" data-tone="success">
            <CheckIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
            Version 1 approved
          </span>
        </div>
      )}

      <article className="card flex flex-wrap items-center gap-4 px-5 py-4 sm:px-6">
        <span
          aria-hidden="true"
          className="grid h-11 w-11 shrink-0 place-items-center rounded-ctl bg-blue-50 text-blue-700"
        >
          <ServerStackIcon className="h-6 w-6" {...ICON} />
        </span>
        <div className="min-w-0 flex-[1_1_18rem]">
          <h2 className="text-[15px] leading-6 font-semibold text-ink">
            Live environment
          </h2>
          <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
            {monitoringConnections.environment.url}
          </p>
          <span className="mt-1 block text-[12px] leading-4 text-ink-3">
            {state.environmentConfigured
              ? "Setup saved · live checks pending"
              : "Not configured · India"}
          </span>
        </div>
        <button
          type="button"
          className="btn btn--primary shrink-0"
          onClick={() => setSetupStep(0)}
        >
          <ServerStackIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          {state.environmentConfigured
            ? "Edit environment setup"
            : "Connect live environment"}
        </button>
      </article>

      <article className="card flex flex-wrap items-center gap-4 px-5 py-4 sm:px-6">
        <span
          aria-hidden="true"
          className={`grid h-11 w-11 shrink-0 place-items-center rounded-ctl ${TONE_BG[readiness.tone]} ${TONE_TEXT[readiness.tone]}`}
        >
          <readiness.icon className="h-6 w-6" {...ICON} />
        </span>
        <div className="min-w-0 flex-[1_1_20rem]">
          <h2 className="text-[15px] leading-6 font-semibold text-ink">
            {readiness.label}
          </h2>
          <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
            Sample evidence only. {readiness.detail} Live checks are pending.
          </p>
        </div>
        {ready ? (
          <button
            type="button"
            className="btn btn--primary ml-auto shrink-0"
            onClick={() => onContinue?.()}
          >
            Continue to Overview
            <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          </button>
        ) : (
          <span className="ml-auto shrink-0 text-[13px] leading-5 text-ink-3">
            {available} of {required} sources available
          </span>
        )}
      </article>

      <article className="card overflow-hidden px-0 py-0">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line px-5 py-4 sm:px-6">
          <div className="min-w-0">
            <h2 className="text-[15px] leading-6 font-semibold text-ink">
              Sample evidence sources
            </h2>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-3">
              Demo data for this system. Live source checks remain pending until
              a monitoring service is connected.
            </p>
          </div>
        </div>

        <ul className="m-0 list-none p-0">
          {rows.map((row) => (
            <ConnectionRow
              key={row.id}
              row={row}
              onOpen={() => setOpenId(row.id)}
            />
          ))}
        </ul>
      </article>

      <article className="card flex flex-wrap items-start gap-4 px-5 py-4 sm:px-6">
        <span
          aria-hidden="true"
          className="grid h-11 w-11 shrink-0 place-items-center rounded-ctl bg-n-25 text-ink-3"
        >
          <ShieldCheckIcon className="h-6 w-6" {...ICON} />
        </span>
        <div className="min-w-0 flex-[1_1_24rem]">
          <h2 className="text-[15px] leading-6 font-semibold text-ink">
            Monitoring boundaries
          </h2>
          <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
            Read-only access · approved fields only · India region · approved
            retention · sensitive values removed from evidence and traces.
          </p>
          <p className="mt-2 flex items-start gap-2 text-[13px] leading-5 text-ink-3">
            <LockClosedIcon
              className="mt-0.5 h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            AIAE can analyse and propose an action. It cannot restart services,
            change capacity or apply repairs.
          </p>
        </div>
      </article>

      {openRow && (
        <ConnectionDrawer
          row={openRow}
          onClose={() => setOpenId(null)}
          onConfigure={() => configure(openRow.id)}
          onCheck={() => checkSource(openRow.id)}
        />
      )}

      {setupStep !== null && (
        <SetupDialog
          step={setupStep}
          setStep={setSetupStep}
          onClose={() => setSetupStep(null)}
          onFinish={() => {
            connectionsProgress.write(system.id, (current) => ({
              ...current,
              environmentConfigured: true,
            }));
            setSetupStep(null);
          }}
        />
      )}
    </div>
  );
}
