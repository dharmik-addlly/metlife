import { createContext } from "react";

// UI portal destination for the current lifecycle view's description/controls.
export const TabHeaderContext = createContext(null);

// Shared actions rendered once by the active lifecycle page's own tools row.
export const LifecycleActionsContext = createContext(null);
