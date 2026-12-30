import { createContext } from "react";

// UI portal destination for the current lifecycle view's description/controls.
export const TabHeaderContext = createContext(null);

// Content-level actions for review tables, diagrams, and preview toolbars.
export const LifecycleActionsContext = createContext(null);
