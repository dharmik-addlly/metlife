import { useGetWorkspaceQuery } from "../../features/auth/authApi";
import { unwrapApi } from "../../features/auth/authUtils";
import { ROLE_LABELS } from "../../features/systems/systemMappers";
import { LoaderStatus } from "../../util/Loader";
import StatusIndicator from "../../util/StatusIndicator";
import { SettingsPanel } from "./SettingsPanel";

export default function AboutRegion() {
  const query = useGetWorkspaceQuery();
  const workspace = unwrapApi(query.currentData);
  if (!workspace && !query.isError) return <LoaderStatus title="Loading workspace details…" />;
  if (query.isError) return <div className="card p-5" role="alert">
    <p className="text-ui text-ink-2">Could not load workspace details.</p>
    <button type="button" className="btn btn--secondary mt-3" onClick={query.refetch}>Retry</button>
  </div>;
  const fields = [
    ["Workspace", workspace.workspace_key],
    ["Region", workspace.region_code],
    ["Environment", workspace.environment],
    ["Status", <StatusIndicator key="status" status={workspace.status} label={workspace.status} />],
    ["Your workspace role", ROLE_LABELS[workspace.current_user_role] ?? workspace.current_user_role],
  ];
  return <SettingsPanel title="Workspace details" description="Regional configuration and your workspace access.">
    <dl className="grid gap-x-8 px-5 py-2 sm:grid-cols-2">
      {fields.map(([label, value]) => <div key={label} className="border-b border-line py-4 last:border-b-0">
        <dt className="type-caption">{label}</dt>
        <dd className="mt-1 text-ui text-ink [overflow-wrap:anywhere]">{value}</dd>
      </div>)}
    </dl>
  </SettingsPanel>;
}
