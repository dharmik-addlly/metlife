import { createContext } from "react";

// Fullscreen details belong to one canvas. Other open drawers stay in the page dock.
export const DiagramNodeDetails = createContext(null);

// Presentation state only: chat and details share one dock without remounting.
const listeners = new Set();
let conversation = null;
let snapshot = { hasDetails: false, hasChat: false, front: "details", chatLabel: "Conversation" };

function publish(changes) {
  const next = { ...snapshot, ...changes };
  if (Object.keys(next).every((key) => next[key] === snapshot[key])) return;
  snapshot = next;
  listeners.forEach((listener) => listener());
}

export const subscribeDock = (listener) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};
export const getDockSnapshot = () => snapshot;
export const getDockConversation = () => conversation;
export const setDockDetails = (hasDetails) => publish({ hasDetails });
export const setDockChatLabel = (request) => publish({ chatLabel: request ? "Request chat" : "Conversation" });
export const showDockPane = (front) => publish({ front });

export function registerDockConversation(node, request, sideBySide = false) {
  const entry = { node, sideBySide };
  conversation = entry;
  publish({ hasChat: true, front: "chat", chatLabel: request ? "Request chat" : "Conversation" });
  return () => {
    if (conversation !== entry) return;
    const restoreFocus = node.contains(document.activeElement);
    conversation = null;
    publish({ hasChat: false, front: "details" });
    if (restoreFocus) document.querySelector('.workspace-drawer[data-active="true"] button[aria-label="Close"]')?.focus();
  };
}
