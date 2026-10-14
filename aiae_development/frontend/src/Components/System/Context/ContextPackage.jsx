import { FolderOpenIcon } from "@heroicons/react/24/outline";
import EmptyState from "../../../util/EmptyState";

const ICON = { strokeWidth: 1.75 };


export default function ContextPackage() {
  return (
    <div className="mx-auto max-w-[900px]">
      <EmptyState
        icon={FolderOpenIcon}
        title="Context package"
        description="The agreed starting point for this system — blueprint, sources, decisions and open questions — gathered for review and approval."
        {...ICON}
      />
    </div>
  );
}
