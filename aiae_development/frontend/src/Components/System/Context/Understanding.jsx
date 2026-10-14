import { SparklesIcon } from "@heroicons/react/24/outline";
import EmptyState from "../../../util/EmptyState";

const ICON = { strokeWidth: 1.75 };

export default function Understanding() {
  return (
    <div className="mx-auto max-w-[900px]">
      <EmptyState
        icon={SparklesIcon}
        title="What AIAE understood"
        description="Every fact extracted from your documents, grouped by area and pointing back to the source it came from. Answer the clarification questions and this fills in."
        {...ICON}
      />
    </div>
  );
}
