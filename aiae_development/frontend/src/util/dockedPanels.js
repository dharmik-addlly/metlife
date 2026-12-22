// Presentation state only: chat and details share one dock without remounting.
const listeners = new Set();
let conversation = null;
let snapshot = { hasDetails: false, hasChat: false, front: "details", chatLabel: "Conversation", fullscreenHost: null };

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

// Detail drawers join the fullscreen dialog so its stacking and focus scope
// include the selected node or field's information.
export function registerFullscreenDiagram(host) {
  publish({ fullscreenHost: host });
  return () => {
    if (snapshot.fullscreenHost === host) publish({ fullscreenHost: null });
  };
}

export function registerDockConversation(node, close, request) {
  const entry = { node, close };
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

export function closeDockConversation() {
  if (!conversation) return false;
  conversation.close();
  return true;
}
