export const projectConversation = "project-conversation";
export const separateConversation = "project-conversation:separate";

export const isProjectWideConversation = (viewKey) =>
  viewKey === projectConversation || viewKey === separateConversation;

export const isProjectConversation = (viewKey) =>
  viewKey === projectConversation || Boolean(viewKey?.startsWith(`${projectConversation}:`));
