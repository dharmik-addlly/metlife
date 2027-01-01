import useConnectedRun from "./useConnectedRun.js";
import { contextApi } from "./contextApi.js";

// A run stream cannot report a different collaborator starting a new run.
const RECONCILE_MS = 120000;

function lifecyclePollingInterval({ currentData: data, error }, projectStatus, connectedId) {
  if (error) return 30000;
  const active = data?.runs?.filter((run) => (run.status === "queued" && !run.deferred) || run.status === "running");
  // Allow a normal EventSource reconnect (~3s) to replay before polling.
  if (active?.length) return active.every(run => run.id === connectedId) ? RECONCILE_MS : 4000;
  if (["paused", "archived", "deleted"].includes(projectStatus)) return 0;
  const approvals = data?.artifacts?.final_test_report?.approvals;
  const reachedFinalTesting = ["test", "uat", "release", "live", "monitoring"].includes(data?.current_stage);
  if (reachedFinalTesting && approvals?.length && approvals.every((approval) => approval.status === "approved")) return 0;
  return RECONCILE_MS;
}

export default function useLifecycle(systemId, projectStatus) {
  const connectedId = useConnectedRun(systemId);
  const endpoint = contextApi.endpoints.getLifecycle;
  const state = endpoint.useQueryState(systemId, { skip: !systemId });
  // RTK caches positive callback intervals until another response arrives.
  // A numeric option reschedules immediately when the stream opens or drops.
  const { refetch } = endpoint.useQuerySubscription(systemId, {
    skip: !systemId,
    pollingInterval: lifecyclePollingInterval(state, projectStatus, connectedId),
    skipPollingIfUnfocused: true,
    refetchOnFocus: true,
    refetchOnReconnect: true,
    refetchOnMountOrArgChange: 30,
  });
  return { ...state, refetch };
}
