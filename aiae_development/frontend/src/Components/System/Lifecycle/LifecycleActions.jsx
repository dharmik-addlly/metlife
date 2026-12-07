import { useContext } from "react";
import { LifecycleActionsContext } from "../../Layout/TabHeaderContext";

export default function LifecycleActions() {
  return useContext(LifecycleActionsContext);
}
