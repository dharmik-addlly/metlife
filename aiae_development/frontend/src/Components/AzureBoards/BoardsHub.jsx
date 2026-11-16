import { Navigate, useParams } from "react-router-dom";
import { InboxArrowDownIcon } from "@heroicons/react/24/outline";
import { boardProjectFor, systems } from "../../data/mockData";
import Boards from "./Boards";
import useBoardProgress from "./useBoardProgress";
import EmptyState from "../../util/EmptyState";

/**
 * The workspace's Azure Boards.
 *
 * A project per system, opened from the navigation. Which project is showing
 * follows the system switcher in the top bar — the same switcher every page
 * reads — so there is no second one here. Inside a system the route already
 * carries the project, so the board there shows that system's work only.
 */
export default function BoardsHub() {
  const { systemId } = useParams();

  const activeSystem =
    systems.find((system) => system.id === systemId) ?? systems[0];
  const progress = useBoardProgress(activeSystem?.id);

  if (!activeSystem) {
    return (
      <article className="card overflow-hidden px-0 py-0">
        <div className="px-5 py-10 sm:px-6">
          <EmptyState
            icon={InboxArrowDownIcon}
            title="No boards yet"
            description="Every system gets its own Azure Boards project. Create a system to open its board."
            action={{ label: "View systems", to: "/systems" }}
          />
        </div>
      </article>
    );
  }

  // Put the chosen system in the URL, so the top bar labels the board after it.
  if (!systemId) {
    return <Navigate to={`/boards/${activeSystem.id}`} replace />;
  }

  return <Boards project={boardProjectFor(activeSystem)} moduleProgress={progress} systemId={activeSystem.id} />;
}
