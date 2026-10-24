/** Accent tones the boards share: priority stamps and status chips. Kept in
    their own module so component files stay fast-refresh friendly. */
export const PRIORITY_TONE = {
  Urgent: "text-danger-700 bg-danger-50 border-danger-200",
  High: "text-warning-700 bg-warning-50 border-warning-200",
  Normal: "text-blue-700 bg-blue-50 border-blue-100",
  Low: "text-ink-3 bg-n-50 border-line",
};

export const STATUS_TONE = {
  "To do": "bg-n-100 text-ink-2",
  "In progress": "bg-blue-50 text-blue-800",
  "In review": "bg-ai-50 text-ai-700",
  Done: "bg-success-50 text-success-700",
};
