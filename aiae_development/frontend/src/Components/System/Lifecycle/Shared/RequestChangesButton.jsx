import { PaperClipIcon } from "@heroicons/react/24/outline";

export function RequestChangesIcon() {
  return <PaperClipIcon className="h-4 w-4 shrink-0" aria-hidden="true" strokeWidth={1.75} />;
}

export default function RequestChangesButton({ onClick, disabled }) {
  return (
    <button type="button" className="btn btn--secondary" disabled={disabled} onClick={onClick}>
      <RequestChangesIcon />
      Request changes
    </button>
  );
}
