import { useState } from "react";
import { PlusIcon } from "@heroicons/react/24/outline";
import ChatLogo from "../../../util/ChatLogo.jsx";
import Drawer from "../../../util/Drawer.jsx";
import Dropdown from "../../../util/Dropdown.jsx";
import { useGetConversationsQuery, useGetProjectChangeRequestsQuery } from "../Lifecycle/Shared/state/contextApi.js";
import { isProjectConversation, isProjectWideConversation, projectConversation, separateConversation } from "./projectConversation.js";
import { stageLabel } from "../../../features/systems/systemMappers.js";

export default function ConversationHistory({ system, stages, onClose, onStartNew, onSelect, onSelectRequest }) {
  const [stage, setStage] = useState("");
  const conversations = useGetConversationsQuery({ systemId: system.id, limit: 100 }, { refetchOnMountOrArgChange: true });
  const feedback = useGetProjectChangeRequestsQuery(system.id, { refetchOnMountOrArgChange: true });
  const records = [
    ...(conversations.currentData?.items ?? []).filter((item) => isProjectConversation(item.view_key)),
    ...(feedback.currentData ?? []),
  ].filter((item) => !stage || item.stage_key === stage || isProjectWideConversation(item.view_key))
    .sort((a, b) => b.created_at.localeCompare(a.created_at));
  const loading = (conversations.isFetching && !conversations.currentData) || (feedback.isFetching && !feedback.currentData);
  const error = conversations.isError || feedback.isError;

  return (
    <Drawer width={520} title="Conversation history" description={system.name} onClose={onClose}>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <label className="text-sm font-medium">
          Stage
          <div className="mt-1"><Dropdown field ariaLabel="Stage" selected={stage}
            label={stages.find((item) => item.key === stage)?.label ?? "All stages"}
            items={[{ key: "", label: "All stages" }, ...stages].map(({ key, label }) => ({
              id: key, label, onSelect: () => setStage(key),
            }))} /></div>
        </label>
        <button type="button" onClick={onStartNew} className="btn btn--secondary">
          <PlusIcon className="h-4 w-4" aria-hidden="true" /> New conversation
        </button>
      </div>
      {error && <p role="alert" className="hint mb-3">
        Could not load all history. <button type="button" className="link" onClick={() => {
          if (conversations.isError) void conversations.refetch();
          if (feedback.isError) void feedback.refetch();
        }}>Retry</button>
      </p>}
      {loading && <p role="status" className="hint">Loading conversation history…</p>}
      {!loading && !error && records.length === 0 && (
        <div className="flex flex-col items-center gap-3 py-10 text-center">
          <ChatLogo className="h-12 w-12" />
          <p className="text-sm font-semibold">{stage ? "No history for this stage yet" : "No conversations or change requests yet"}</p>
        </div>
      )}
      <ul className="flex list-none flex-col gap-2 p-0">
        {records.map((item) => (
          <li key={item.id}>
            <button type="button" onClick={() => item.artifact_id ? onSelectRequest(item) : onSelect(item)}
              className="w-full rounded-ctl border border-line px-3 py-2.5 text-left hover:border-line-strong hover:bg-n-25">
              <span className="block text-xs text-ink-3">
                {item.view_key === projectConversation ? "Project conversation"
                  : item.view_key === separateConversation ? "Separate conversation"
                    : `${stageLabel(item.stage_key)} · ${item.artifact_id
                      ? `Change request · Version ${item.revision}` : "Conversation"}`}
              </span>
              <span className="my-1 line-clamp-2 break-words text-sm font-semibold text-ink">
                {item.comment ?? item.resolution_summary ?? (isProjectWideConversation(item.view_key)
                  ? system.name : `${stageLabel(item.stage_key)} conversation`)}
              </span>
              <span className="block text-xs text-ink-3">
                {new Date(item.created_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" })}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </Drawer>
  );
}
