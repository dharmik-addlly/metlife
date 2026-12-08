import { createContext } from "react";

// UI portal destination for the current lifecycle view's description/controls.
export const TabHeaderContext = createContext(null);

// Legacy action slots stay empty when the page header owns the shared controls.
export const LifecycleActionsContext = createContext(null);
