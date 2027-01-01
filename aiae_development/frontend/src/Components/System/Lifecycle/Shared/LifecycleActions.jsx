import { useContext } from "react";
import { LifecycleActionsContext } from "../../../Layout/TabHeaderContext.js";

export default function LifecycleActions() {
  return useContext(LifecycleActionsContext);
}
