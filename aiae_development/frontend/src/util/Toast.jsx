import { CheckCircleIcon, XMarkIcon } from "@heroicons/react/24/outline";
import { useExit } from "./useExit";

const ICON = { strokeWidth: 1.75 };

const TONE_ICON = {
  success: CheckCircleIcon,
};

/**
 * A short-lived confirmation, shown once something the user asked for has
 * happened. It says what changed rather than repeating the button they pressed.
 */
export default function Toast({ tone = "info", title, text, onClose: close }) {
  const [closing, onClose] = useExit(close, 170);
  const Icon = TONE_ICON[tone] ?? CheckCircleIcon;

  return (
    <aside
      role="status"
      aria-live="polite"
      data-closing={closing || undefined}
      className={`toast fixed right-4 bottom-4 z-[80] w-[320px] rounded-card border p-4 shadow-lg ${
        tone === "success"
          ? "border-success-200 bg-surface"
          : "border-line bg-surface"
      }`}
    >
      <div className="flex items-start gap-2.5">
        <Icon
          className={`mt-0.5 h-4 w-4 shrink-0 ${
            tone === "success" ? "text-success-600" : "text-ink-3"
          }`}
          aria-hidden="true"
          {...ICON}
        />

        <div className="min-w-0 flex-1">
          <p className="text-[13px] leading-5 font-semibold text-ink">{title}</p>
          {text && (
            <p className="mt-0.5 text-[12px] leading-4 text-ink-3">{text}</p>
          )}
        </div>

        <button
          type="button"
          onClick={onClose}
          className="icon-btn h-6 w-6 shrink-0"
          aria-label="Dismiss"
        >
          <XMarkIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
        </button>
      </div>
    </aside>
  );
}