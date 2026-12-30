export const requestKey = (request) => [request.artifactId, request.revision,
  request.feedbackId ?? request.item?.id ?? request.task?.task_id ?? request.section ?? "all"].join(":");

export const requestLabel = (request) => request.item
  ? [request.item.id, request.item.title, request.revisionMode === "appearance_only" && "Appearance only"].filter(Boolean).join(" · ")
  : request.task ? [request.task.task_id, request.task.title].filter(Boolean).join(" · ")
    : request.section ?? request.title;

export function attachChangeRequest(panel, request) {
  const previous = panel?.kind === "chat" ? panel.attachments ?? (panel.request ? [panel.request] : []) : [];
  // Attachments share the artifact version being reviewed and its approval action.
  const compatible = previous.filter((item) => item.artifactId === request.artifactId &&
    item.revision === request.revision && Boolean(item.readOnly) === Boolean(request.readOnly));
  const attachments = compatible.some((item) => requestKey(item) === requestKey(request))
    ? compatible.map((item) => requestKey(item) === requestKey(request) ? request : item)
    : [...compatible, request];
  return { ...(panel?.kind === "chat" ? panel : {}), kind: "chat", stage: request.stage, attachments, request };
}

export function combineChangeRequests(attachments) {
  if (!attachments.length) return undefined;
  const latest = attachments.at(-1);
  if (attachments.length === 1) return { ...latest, attachments };
  return { ...latest, attachments, item: undefined, task: undefined, section: undefined, revisionMode: undefined,
    title: `${attachments.length} attached items`, canDraftRequirement: false,
    attachmentPrefix: `${attachments.map((item) => item.revisionMode === "appearance_only" ? requestLabel(item) : item.item?.id ?? item.task?.task_id ?? item.section ?? item.title).join(", ")} · `,
    comments: attachments.flatMap((item) => item.comments ?? []),
  };
}

export function removeChangeRequest(panel, key) {
  const attachments = key == null ? [] : (panel.attachments ?? [panel.request]).filter((item) => requestKey(item) !== key);
  return { ...panel, attachments, request: attachments.at(-1), returnTo: undefined };
}

export const detailKey = (selection) => selection.support ?? selection.id;

export function reviewDetailTabs(attachments) {
  const tabs = attachments.map((request) => request.item ? { id: request.item.id }
    : { support: request.section ?? request.title });
  return tabs.filter((tab, index) => tabs.findIndex((item) => detailKey(item) === detailKey(tab)) === index);
}

export function revisionTargets(kind, data) {
  if (!data) return [];
  switch (kind) {
    case "data_mapping_feasibility":
      return (data.mappings ?? []).map((row) => ({ id: row.mapping_id,
        name: [row.source_field, row.target_field].filter(Boolean).join(" → ") }));
    case "entity_relationship_design":
      return (data.entities ?? []).map((entity) => ({ id: entity.entity_id, name: entity.name }));
    case "architecture_design":
      return (data.views ?? []).filter((view) => ["infrastructure", "ai"].includes(view.kind))
        .map((view) => ({ id: view.kind, name: view.title }));
    case "data_flow_design": {
      const workflows = new Map((data.workflows ?? []).flatMap((view) =>
        (view.scenario_ids ?? []).map((id) => [id, view.label])));
      return (data.scenario_paths ?? []).map(({ scenario_id: id }) => ({ id, name: workflows.get(id) }));
    }
    default:
      return [];
  }
}

export function selectedRevision(request, notes, documents) {
  if (notes.length || documents.length || (request.attachments?.length ?? 1) !== 1) return {};
  const id = request.item?.id ?? request.task?.task_id;
  return id ? { target_id: id, ...(request.revisionMode && { revision_mode: request.revisionMode }) } : {};
}
