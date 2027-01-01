import { useSyncExternalStore } from "react";
import { connectedRun, subscribeStreams } from "./streamHealth.js";

export default function useConnectedRun(systemId) {
  return useSyncExternalStore(subscribeStreams, () => connectedRun(systemId), () => null);
}
