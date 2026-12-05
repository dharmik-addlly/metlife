import {
  ArrowPathIcon,
  CheckCircleIcon,
  ClockIcon,
  DocumentTextIcon,
  ExclamationCircleIcon,
  LockClosedIcon,
  XCircleIcon,
} from "@heroicons/react/24/outline";

const STATES = {
  approved: [CheckCircleIcon, "success"],
  active: [CheckCircleIcon, "success"],
  revoked: [XCircleIcon, "danger"],
  passed: [CheckCircleIcon, "success"],
  completed: [CheckCircleIcon, "success"],
  ready: [CheckCircleIcon, "success"],
  locked: [LockClosedIcon, "success"],
  "in-review": [ClockIcon, "warning"],
  "for-review": [ClockIcon, "warning"],
  pending: [ClockIcon, "warning"],
  running: [ClockIcon, "info"],
  "in-progress": [ClockIcon, "info"],
  working: [ClockIcon, "info"],
  "changes-requested": [ArrowPathIcon, "warning"],
  blocked: [ExclamationCircleIcon, "warning"],
  failed: [XCircleIcon, "danger"],
  "needs-attention": [ExclamationCircleIcon, "warning"],
};
const TONES = {
  success: "text-success-700",
  warning: "text-warning-700",
  danger: "text-danger-700",
  info: "text-blue-700",
  neutral: "text-ink-2",
};

export default function StatusIndicator({ status, label, tone, leading, className = "" }) {
  const key = String(status ?? "").toLowerCase().replace(/[ _]+/g, "-");
  const [Icon, defaultTone] = STATES[key] ?? [DocumentTextIcon, "neutral"];
  return (
    <span className={`inline-flex items-center gap-1.5 text-[13px] leading-5 font-medium ${TONES[tone ?? defaultTone] ?? TONES.neutral} ${className}`}>
      {leading ?? <Icon className="h-4 w-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />}
      <span>{label ?? status}</span>
    </span>
  );
}
