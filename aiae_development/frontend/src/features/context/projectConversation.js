const projectConversation = "project-conversation";

export const projectConversationViewKey = (sectionKind) =>
  sectionKind ? `${projectConversation}:${sectionKind}` : projectConversation;

export const isProjectConversation = (viewKey) =>
  viewKey === projectConversation || Boolean(viewKey?.startsWith(`${projectConversation}:`));
