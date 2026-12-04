import { lazy, Suspense, useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import axiosClient from "../../../app/api/axiosClient";
import { LoaderStatus, Spinner } from "../../../util/Loader";
import LiveBuildTasks from "../Build/LiveBuildTasks";
import LiveHandover from "../Handover/LiveHandover";
import { getErrorMessage, unwrapApi } from "../../../features/auth/authUtils";
import {
  useCreateAgentRunMutation,
  useCancelAgentRunMutation,
  useGetArtifactChangeRequestsQuery,
  useGetReviewVersionsQuery,
  useReviseTestCaseMutation,
  useEditPlanTaskMutation,
  useEditRequirementMutation,
  useGetRequirementWorkingDraftQuery,
  useSubmitRequirementWorkingDraftMutation,
} from "../../../features/context/contextApi";
import { roleLabel, titleizeKey } from "../../../features/systems/systemMappers";
import { useGetRepositoryConnectionQuery } from "../../../features/systems/systemsApi";
import { ContextReviewDocument, ReviewDocument, ReviewTable } from "./ReviewDocument";
import { DatasetReview, FinalTestReview, SourceSelection, TaskReview } from "./StageReview";
import { ArchitectureDiagram, DataFlowReview, MappingReview } from "./WorkflowDiagram";
import { backendStages, describeRun, isActiveRun, isApproved } from "./stages";

const SavedEntityDiagram = lazy(() => import("../Data/ERDiagram").then((module) => ({ default: module.SavedEntityDiagram })));

const title = (value) => titleizeKey(value).replace(/\bId\b/g, "ID");
const previewBase = (axiosClient.defaults.baseURL ?? "").replace(/\/$/, "");

function SavedContent({ value }) {
  if (value == null || value === "") return null;
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value !== "object") return <span className="whitespace-pre-wrap break-words">{value}</span>;
  if (Array.isArray(value)) {
    return <ul className="space-y-2">
      {value.map((item, index) => (
        <li key={index} className="rounded-ctl border border-line p-3">
          <SavedContent value={item} />
        </li>
      ))}
    </ul>;
  }
  return (
    <dl className="space-y-3">
      {Object.entries(value).filter(([key, item]) =>
        item != null && item !== "" && (!Array.isArray(item) || item.length) &&
        !["html", "source_zip", "archive", "schema_version", "prompt_version"].includes(key),
      ).map(([key, item]) => (
        <div key={key}>
          <dt className="mb-1 text-[13px] font-semibold text-ink">{title(key)}</dt>
          <dd className="text-[13px] leading-6 text-ink-2"><SavedContent value={item} /></dd>
        </div>
      ))}
    </dl>
  );
}

export default function LifecycleStage({ system, state, view, files, filesLoading, onFiles, onOpenFile, onRequestChanges, linkedRequirement, linkedTaskId }) {
  const latestArtifact = state.artifacts[view.kind];
  const [params, setParams] = useSearchParams();
  const selectedVersion = params.get("version");
  const historical = Boolean(selectedVersion && selectedVersion !== String(latestArtifact?.revision));
  const versionQuery = useGetReviewVersionsQuery({ systemId: system.id, kind: view.kind }, {
    skip: !latestArtifact || (!view.action && !selectedVersion),
  });
  const versions = versionQuery.currentData ?? [];
  const artifact = historical ? versions.find((item) => String(item.revision) === selectedVersion) : latestArtifact;
  const artifactId = artifact?.artifact_id;
  const base = `/systems/${system.id}`;
  const navigate = useNavigate();
  const [document, setDocument] = useState(null);
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  const { pathname, search } = useLocation();
  const [showPreview, setShowPreview] = useState(new URLSearchParams(search).get("preview") === "expanded");
  const [approvalRunId, setApprovalRunId] = useState(null);
  const [submit] = useCreateAgentRunMutation();
  const [cancelRun, cancellingRun] = useCancelAgentRunMutation();
  const [editRequirement] = useEditRequirementMutation();
  const [reviseCase] = useReviseTestCaseMutation();
  const [editPlanTask] = useEditPlanTaskMutation();
  const [submitWorkingDraft, submittingDraft] = useSubmitRequirementWorkingDraftMutation();
  const currentIndex = backendStages.indexOf(state.current_stage);
  const stageIndex = backendStages.indexOf(view.stage);
  const active = state.runs.find(isActiveRun);
  const isDataSources = view.kind === "data_source_catalog";
  const isMapping = view.kind === "data_mapping_feasibility";
  const sourceRun = state.runs.find((run) => run.action === "start_data_design");
  const isRequirements = view.kind === "requirement_baseline";
  const isTestCases = view.kind === "test_case_baseline";
  const isPlan = view.kind === "implementation_plan";
  const workingDraft = useGetRequirementWorkingDraftQuery({ systemId: system.id, artifactId }, {
    skip: !isRequirements || !artifactId || historical,
  });
  const workingChanges = workingDraft.currentData?.changes ?? [];
  const showWorkingDraft = isRequirements && !historical && Boolean(artifactId) && params.get("draft") === artifactId;
  const toggleWorkingDraft = (open) => setParams((current) => {
    if (open) {
      current.set("draft", artifactId);
      current.delete("version");
    } else current.delete("draft");
    return current;
  });
  const stageActions = {
    requirement_baseline: "requirements",
    test_case_baseline: "test_cases",
    implementation_plan: "planning",
    build_candidate: "build",
  }[view.kind];
  const latest = isDataSources ? sourceRun : stageActions
    ? state.runs.find((run) => ["start", "revise", "decide"].some((action) => run.action === `${action}_${stageActions}`))
    : state.runs[0];
  const busy = Boolean(active) || sending;
  const workingHere = sending || (!isDataSources && Boolean(active) && currentIndex === stageIndex);
  const failedHere = !historical && !busy && currentIndex === stageIndex && latest?.status === "failed";
  const approved = isApproved(artifact);
  const pending = artifact?.approvals.filter((item) => item.status === "pending") ?? [];
  const recordedApprovals = artifact?.approvals.filter((item) => item.status === "approved") ?? [];
  const hasPriorApproval = pending.length > 0 && recordedApprovals.length > 0;
  const changes = artifact?.approvals.some((item) => item.status === "changes_requested");
  const eligible = hasPriorApproval ? [...pending, ...recordedApprovals] : pending;
  const canDecide = Boolean(!historical && currentIndex === stageIndex && view.action && artifact?.conversation_id && pending.length &&
    eligible.some((item) => system.currentUserRoles.includes(item.role)));
  const isBuild = view.kind === "build_candidate";
  const showBuildTasks = isBuild && !historical && isApproved(state.artifacts.implementation_plan);
  const buildNeedsDecision = isBuild && failedHere && latest.message?.startsWith("Build needs a decision");
  const isHandover = view.title === "Handover";
  const canRequestFollowUp = !historical && approved && Boolean(view.action) && !isHandover;
  const acceptsFeedback = Boolean(artifactId && (isRequirements || canRequestFollowUp));
  const canRequestChanges = !historical && (acceptsFeedback || (!isHandover && canDecide && !busy && !changes));
  const canEditRequirements = system.currentUserRoles.some((role) => role === "business_owner" || role === "technical_owner");
  const canEditCases = isTestCases && !historical && currentIndex >= stageIndex &&
    system.currentUserRoles.some((role) => role === "business_owner" || role === "qa_lead");
  const canEditPlan = isPlan && !historical && currentIndex >= stageIndex && canEditRequirements;
  const { currentData: repositoryData } = useGetRepositoryConnectionQuery(system.id, {
    skip: !isBuild || currentIndex !== stageIndex,
  });
  const repositoryNeeded = isBuild && currentIndex === stageIndex && unwrapApi(repositoryData)?.connected === false;
  const {
    currentData: changeRequests = [],
    isError: requestsError,
    refetch: refreshRequests,
  } = useGetArtifactChangeRequestsQuery(
    { systemId: system.id, artifactId },
    { skip: !acceptsFeedback },
  );
  const build = state.artifacts.build_candidate;
  const sourceArtifactId = view.kind === "data_mapping_feasibility"
    ? state.artifacts.data_source_catalog?.artifact_id : undefined;
  const isPrototype = view.kind === "html_prototype";
  const saved = document?.artifactId === artifactId ? document : null;
  const approvalRun = state.runs.find((run) => run.id === approvalRunId);

  useEffect(() => {
    if (approved && !historical && view.next && approvalRun) {
      navigate(`${base}/${view.next}`);
    }
  }, [approvalRun, approved, base, historical, navigate, view.next]);

  useEffect(() => {
    if (!artifactId || isHandover || isDataSources) return;
    const controller = new AbortController();
    const options = { signal: controller.signal };
    const sourceRequest = sourceArtifactId
      ? axiosClient.get(`${base}/artifacts/${sourceArtifactId}/content`, options).catch(() => null)
      : Promise.resolve(null);
    const previewRequest = isPrototype
      ? axiosClient.get(`${base}/prototypes/${artifactId}/preview`, options)
      : Promise.resolve(null);
    Promise.all([
      axiosClient.get(`${base}/artifacts/${artifactId}/content`, options),
      sourceRequest,
      previewRequest,
    ])
      .then(([{ data }, sources, preview]) => {
        setDocument({ artifactId, data, sources: sources?.data.sources, preview: preview?.data });
      })
      .catch((requestError) => {
        if (!controller.signal.aborted) {
          setDocument({ artifactId, error: getErrorMessage(requestError, "Could not load the saved artifact.") });
        }
      });
    return () => controller.abort();
  }, [artifactId, base, isDataSources, isHandover, isPrototype, sourceArtifactId]);

  const command = async (payload) => {
    setError("");
    setSending(true);
    try {
      const run = await submit({
        systemId: system.id,
        command: payload,
        idempotencyKey: crypto.randomUUID(),
      }).unwrap();
      if (payload.decision === "approve") setApprovalRunId(run.id);
      return true;
    } catch (requestError) {
      setError(getErrorMessage(requestError, "Could not start this action."));
      return false;
    } finally {
      setSending(false);
    }
  };

  const decisionPayload = (decision) => ({
    action: `decide_${view.action}`,
    [view.idKey ?? "artifact_id"]: artifactId,
    conversation_id: artifact.conversation_id,
    decision,
    ...(view.step && { step: view.step }),
  });

  const start = () => command({ action: view.start });

  const startMapping = async (sourceArtifactIds) => {
    const conversationId = state.artifacts.requirement_baseline?.conversation_id;
    if (await command({
      action: view.start,
      source_artifact_ids: sourceArtifactIds,
      ...(conversationId && { conversation_id: conversationId }),
    })) navigate(`${base}/${view.next}`);
  };

  const stop = async () => {
    setError("");
    try {
      await cancelRun({ systemId: system.id, runId: latest.id }).unwrap();
    } catch (cause) {
      setError(getErrorMessage(cause, "Could not stop Build."));
    }
  };

  const revisionCommand = view.action === "final_tests"
    ? { action: view.start }
    : {
      action: `revise_${view.action}`,
      conversation_id: artifact?.conversation_id,
      ...(view.step && { step: view.step }),
    };

  const delivery = async () => {
    setSending(true);
    setError("");
    try {
      await axiosClient.post(`${base}/builds/${build.artifact_id}/delivery`);
      setError("Development delivery completed.");
    } catch (requestError) {
      setError(getErrorMessage(requestError, "Could not deliver to the connected repository."));
    } finally {
      setSending(false);
    }
  };

  const openFeedback = (item, readOnly = false, draft = "", feedbackId) => {
    const link = new URLSearchParams({ version: artifact.revision });
    if (item?.id) link.set(isTestCases ? "case" : "requirement", item.id);
    if (item?.task_id) link.set("task", item.task_id);
    const subjectHref = `${pathname}?${link}`;
    link.delete("version");
    onRequestChanges({
    stage: view.stage,
    kind: view.kind,
    title: view.title,
    artifactId,
    revision: artifact.revision,
    href: subjectHref,
    revisionHref: link.size ? `${pathname}?${link}` : pathname,
    item: item?.id ? { id: item.id, title: item.name } : undefined,
    task: item?.task_id ? item : undefined,
    draft,
    feedbackId,
    readOnly,
    comments: readOnly ? artifact.approvals
      .filter((item) => item.status === "changes_requested" && item.comment)
      .map((item) => ({ id: item.role, comment: item.comment })) : [],
    command: !readOnly && acceptsFeedback ? null : decisionPayload("request_changes"),
    revisionCommand: !canRequestFollowUp && (!acceptsFeedback || readOnly) && currentIndex === stageIndex ? revisionCommand : null,
    canDraftRequirement: !readOnly && !historical && isRequirements && Boolean(item?.id) && canEditRequirements &&
      (approved || currentIndex === stageIndex),
    requirementsHref: canRequestFollowUp && view.kind === "implementation_plan" ? `${base}/requirements/review` : undefined,
    });
  };

  const saveRequirement = async (row, patch) => {
    await editRequirement({ systemId: system.id, artifactId, requirementId: row.id, patch }).unwrap();
    toggleWorkingDraft(true);
  };

  const saveCase = (row, patch) => reviseCase({
    systemId: system.id, artifactId, caseId: row.id, patch,
  }).unwrap();

  const submitDraft = async () => {
    setError("");
    try {
      await submitWorkingDraft({ systemId: system.id, artifactId }).unwrap();
    } catch (cause) {
      setError(getErrorMessage(cause, "Could not submit the working draft."));
    }
  };

  let output;
  if (isHandover) output = <LiveHandover base={base} buildId={build?.artifact_id} approved={approved} />;
  else if (saved?.error) output = <p role="alert" className="card p-5">{saved.error}</p>;
  else if (saved) {
    const { data } = saved;
    if (isPrototype && saved.preview) {
      output = (
        <section className={`card overflow-hidden ${showPreview ? "fixed inset-3 z-[60] flex flex-col shadow-xl sm:inset-8" : ""}`}>
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3">
            <h3 className="font-semibold">Prototype v{artifact.revision}</h3>
            <div className="flex flex-wrap items-center gap-2">
              <button type="button" className="btn" onClick={() => setShowPreview((open) => !open)}>
                {showPreview ? "Exit expanded preview" : "Expand preview"}
              </button>
              <Link to={`${pathname}?preview=expanded`} target="_blank" rel="noopener noreferrer" className="btn btn--secondary">
                Open in new tab
              </Link>
            </div>
          </div>
          <iframe title="Interactive prototype" sandbox="allow-scripts allow-forms"
            className={`w-full bg-surface ${showPreview ? "min-h-0 flex-1" : "h-[65vh]"}`}
            srcDoc={saved.preview} />
        </section>
      );
    } else if (isRequirements || isTestCases) {
      const canEdit = isRequirements && !historical && canEditRequirements && !busy &&
        (approved || (currentIndex === stageIndex && (pending.length > 0 || changes)));
      const draftContent = workingDraft.currentData?.content;
      output = <ReviewTable key={artifactId} value={showWorkingDraft && draftContent ? draftContent : data} cases={isTestCases}
        draftValue={draftContent} draftChanges={workingChanges} showChanges={showWorkingDraft}
        linkedId={params.get(isTestCases ? "case" : "requirement")}
        linkedRequirementId={linkedRequirement?.artifactId === artifactId ? linkedRequirement.item.id : undefined}
        onEdit={canEditCases ? saveCase : canEdit ? saveRequirement : undefined}
        onDelete={canEditCases ? saveCase : undefined}
        caseActionsDisabled={isTestCases && busy}
        onRequestChanges={!showWorkingDraft && canRequestChanges ? openFeedback : undefined} />;
    } else if (typeof data === "string" && view.stage === "context") {
      output = <ContextReviewDocument value={data} files={files} onOpenFile={onOpenFile}
        understandingId={state.artifacts.understanding?.artifact_id}
        understandingPath={`${base}/context/understanding`} />;
    } else if (typeof data === "string") {
      output = <section className="card px-6 py-5"><ReviewDocument value={data} /></section>;
    } else if (isMapping) {
      output = <><MappingReview value={data} sources={saved.sources} />
        <details className="card p-5"><summary className="cursor-pointer font-semibold">Mapping details</summary>
          <div className="mt-3"><SavedContent value={data} /></div></details></>;
    } else if (view.kind === "data_flow_design") {
      output = <DataFlowReview key={artifactId} value={data} />;
    } else if (view.kind === "entity_relationship_design") {
      output = <Suspense fallback={<LoaderStatus title="Loading ER diagram…" />}>
        <SavedEntityDiagram key={artifactId} value={data} />
      </Suspense>;
    } else if (view.kind === "architecture_design") {
      output = <ArchitectureDiagram key={artifactId} value={data} />;
    } else if (view.kind === "synthetic_dataset") {
      output = <DatasetReview value={data} />;
    } else if (isPlan) {
      output = <TaskReview tasks={data.plan.tasks} summary={data.plan.summary}
        openDecisions={state.current_stage === "build" ? [] : data.plan.open_decisions} linkedTaskId={linkedTaskId}
        initialTaskId={new URLSearchParams(search).get("task")}
        onEdit={canEditPlan ? (taskId, patch) => editPlanTask({ systemId: system.id, artifactId, taskId, patch }).unwrap() : undefined}
        editDisabled={busy}
        onRequestChanges={canRequestChanges ? openFeedback : undefined} />;
    } else if (view.kind === "build_candidate") {
      output = <>
        <p className="hint" role="status">{title(data.status)}</p>
        {!showBuildTasks && <TaskReview tasks={data.task_results?.length ? data.task_results : data.project.tasks} build />}
        <details className="card p-5"><summary className="cursor-pointer font-semibold">Build checks</summary>
          <div className="mt-3"><SavedContent value={data.checks} /></div></details>
      </>;
    } else if (view.kind === "final_test_report") {
      output = <FinalTestReview value={data} />;
    } else {
      output = <section className="card px-6 py-5"><SavedContent value={data} /></section>;
    }
  }

  return (
    <section className="mx-auto max-w-[1500px] space-y-5">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-[26px] leading-tight font-semibold tracking-tight text-ink">{view.title}</h2>
          {view.description && <p className="mt-2 text-[14px] leading-6 text-ink-2">{view.description}</p>}
          {workingHere && artifact && <p role="status" className="hint mt-2 flex items-center gap-2">
            <Spinner size={14} />
            {active ? describeRun(active) : "Saving your action…"}
          </p>}
          {failedHere && (
            <div className="mt-2 text-[13px]">
              <p role="alert" className="text-danger-700">
                {buildNeedsDecision ? "Build needs an answer before it can finish the affected work."
                  : isBuild && latest.error_code === "provider_invalid_response" ? "Build stopped because the AI output could not be validated."
                  : latest.message?.startsWith("Coding agent stalled") ? "Build stopped after repeated attempts without progress. The work so far is saved."
                    : latest.message || "The latest action could not finish."}
              </p>
              {!isDataSources && !isBuild && !artifact && view.start && !repositoryNeeded && <button type="button"
                className="btn btn--secondary mt-3" onClick={start}>Retry</button>}
              {isMapping && !artifact && <Link className="btn btn--secondary mt-3" to={`${base}/data/sources`}>Review source selection</Link>}
            </div>
          )}
          {error && <p className="mt-2 text-[13px]" role="status">{error}</p>}
        </div>
        {isBuild && latest && ["start_build", "revise_build"].includes(latest.action) && isActiveRun(latest) &&
          <button type="button" className="btn btn--secondary" disabled={cancellingRun.isLoading} onClick={stop}>Stop Build</button>}
        {isBuild && !artifact && !repositoryNeeded && (failedHere || latest?.status === "cancelled") &&
          <button type="button" className="btn btn--primary" disabled={busy} onClick={start}>Retry Build</button>}
        {isHandover && approved && build && <a className="btn btn--primary"
          href={`${previewBase}${base}/builds/${build.artifact_id}/handover.zip`}>Download complete ZIP</a>}
        {latestArtifact && (view.action || selectedVersion) && <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-2 text-sm font-medium">
            <span>Version history</span>
            <select className="field" value={historical ? selectedVersion : String(latestArtifact.revision)}
              onChange={(event) => setParams((current) => {
                current.delete("draft");
                if (event.target.value === String(latestArtifact.revision)) current.delete("version");
                else current.set("version", event.target.value);
                return current;
              })}>
              <option value={latestArtifact.revision}>Version {latestArtifact.revision} (latest)</option>
              {versions.filter((item) => item.revision !== latestArtifact.revision).map((item) => (
                <option key={item.revision} value={item.revision}>Version {item.revision}{isApproved(item) ? " (approved)" : ""}</option>
              ))}
              {historical && !artifact && <option value={selectedVersion}>Version {selectedVersion}</option>}
            </select>
          </label>
          {!showWorkingDraft && artifact?.approvals.length > 0 && <span className="tag" data-tone={approved ? "success" : changes ? "warning" : undefined}>
            {approved ? "Approved" : changes ? "Changes requested" : historical ? "Previous draft" : "For review"}
          </span>}
          {versionQuery.isError && <button type="button" className="link text-sm" onClick={versionQuery.refetch}>Retry version history</button>}
        </div>}
      </header>

      {isRequirements && !historical && (workingChanges.length > 0 || showWorkingDraft) && (
        <section className="card flex flex-wrap items-start justify-between gap-3 px-5 py-4" aria-label="Requirements working draft">
          <div>
            <h3 className="text-sm font-semibold">Working draft</h3>
            <p className="hint mt-1">{workingDraft.isFetching && !workingDraft.currentData ? "Loading draft…" :
              `Based on Version ${artifact?.revision} · ${workingChanges.length} ${workingChanges.length === 1 ? "requirement" : "requirements"} changed`}</p>
            {showWorkingDraft && workingChanges.length > 0 && <ul className="mt-3 space-y-2 text-sm">
              {workingChanges.map((change) => <li key={change.requirement_id}>
                <strong>{change.requirement_id} · {change.title}</strong><p className="hint">{change.summary}</p>
              </li>)}
            </ul>}
          </div>
          <button type="button" className="btn btn--secondary" onClick={() => toggleWorkingDraft(!showWorkingDraft)}>
            {showWorkingDraft ? `View Version ${artifact?.revision}` : "Open working draft"}
          </button>
        </section>
      )}
      {isRequirements && workingDraft.isError && <p role="alert" className="hint">
        Could not load the working draft. <button type="button" className="link" onClick={workingDraft.refetch}>Retry</button>
      </p>}

      {repositoryNeeded && (
        <section className="card flex flex-wrap items-center justify-between gap-3 px-5 py-4">
          <div>
            <h3 className="text-sm font-semibold">Development repository</h3>
            <p className="hint mt-1">Build starts automatically once the project’s GitHub repository is connected.</p>
          </div>
          <Link className="btn btn--secondary" to={`${base}/settings#system-settings-repository`}>Repository settings</Link>
        </section>
      )}
      {isDataSources && (
        <>
          <SourceSelection files={files.filter((file) => file.versionId === system.workingVersionId)}
            loading={filesLoading} initialIds={artifact?.source_artifact_ids ?? sourceRun?.source_artifact_ids}
            editable={currentIndex === stageIndex && !state.artifacts.data_mapping_feasibility && !active}
            busy={sending} onFiles={onFiles} onStart={startMapping} />
          {(state.artifacts.data_mapping_feasibility || isActiveRun(sourceRun ?? {})) && (
            <Link className="btn btn--primary" to={`${base}/${view.next}`}>Open field mapping</Link>
          )}
        </>
      )}
      {historical && !artifact && (versionQuery.isFetching
        ? <LoaderStatus title="Loading version history…" />
        : <p role="status" className="card px-6 py-5">This version is unavailable. Select another version above.</p>)}
      {!isHandover && !historical && !artifact && workingHere && <LoaderStatus title={`Preparing ${view.title.toLowerCase()}`}
        subtitle={active ? describeRun(active) : "Submitting action…"} />}
      {!isDataSources && !isHandover && !historical && !artifact && !workingHere && !failedHere && !repositoryNeeded && !showBuildTasks && (
        <section className="card px-6 py-5">
          <p className="hint">{currentIndex < stageIndex
            ? "This stage opens after the preceding approval."
            : currentIndex === stageIndex && view.start ? "This stage starts automatically when its prerequisites are ready."
              : isMapping ? "Choose the source files to start field mapping." : "There is no saved output for this stage yet."}</p>
          {isMapping && currentIndex === stageIndex && <Link className="btn btn--secondary mt-3" to={`${base}/data/sources`}>Choose source files</Link>}
        </section>
      )}
      {!isDataSources && artifact && !output && <LoaderStatus title="Loading saved output…" />}
      {showBuildTasks && <LiveBuildTasks systemId={system.id} run={latest} candidate={saved?.data} />}
      {output}

      {acceptsFeedback && !showWorkingDraft && (changeRequests.length > 0 || requestsError) && (
        <section className="card px-5 py-4">
          <h3 className="text-[15px] font-semibold">Change requests</h3>
          <p className="hint mt-1">Feedback on Version {artifact.revision}</p>
          {requestsError && <p className="hint mt-2" role="alert">
            Could not load saved requests. <button type="button" className="link" onClick={refreshRequests}>Retry</button>
          </p>}
          <ul className="mt-2 divide-y divide-line">
            {changeRequests.map((item) => {
              const requirementId = item.comment.match(/^(REQ-\d+|TC-\d+) · /)?.[1];
              return <li key={item.id} className="py-3">
                <p className="whitespace-pre-wrap break-words text-sm leading-6 text-ink">{item.comment}</p>
                <p className="hint mt-1">{new Date(item.created_at).toLocaleString(undefined, {
                  dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata",
                })}</p>
                {!historical && <button type="button" className="link mt-1 text-sm"
                  onClick={() => openFeedback(requirementId ? { id: requirementId } : undefined, false, "", item.id)}>
                  Open change request
                </button>}
              </li>;
            })}
          </ul>
        </section>
      )}

      {showWorkingDraft && workingChanges.length > 0 && <footer className="card sticky bottom-0 z-10 flex flex-wrap items-center justify-between gap-3 px-5 py-4">
        <p className="hint">Submit these changes together as Version {artifact.revision + 1}.</p>
        {canEditRequirements && <button type="button" className="btn btn--primary" disabled={busy || submittingDraft.isLoading}
          onClick={submitDraft}>{busy || submittingDraft.isLoading ? "Submitting…" : "Submit for review"}</button>}
      </footer>}
      {artifact && !isDataSources && !showWorkingDraft && (artifact.approvals.length > 0 || view.next || isHandover) && (
        <footer className="card sticky bottom-0 z-10 px-5 py-4 shadow-[0_-4px_16px_rgba(12,31,57,0.06)] sm:px-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="min-w-0 space-y-1">
              <h3 className="text-sm font-semibold">
                {isHandover ? "Handover" : approved ? "Approved" : `Review ${view.title.toLowerCase()}`}
              </h3>
              {!isHandover && pending.length > 0 && !hasPriorApproval && !changes && (
                <p className="hint">One approval required · {pending.map((item) => roleLabel(item.role)).join(" or ")}</p>
              )}
              {!isHandover && artifact.approvals.filter((item) => item.status !== "pending").map((item) => (
                <p key={item.role} className="hint">{roleLabel(item.role)} · {title(item.status)}{item.comment && ` · ${item.comment}`}</p>
              ))}
            </div>
            {!historical && <div className="flex flex-wrap gap-2">
              {canRequestChanges && <>
                <button type="button" className="btn btn--secondary" onClick={() => openFeedback()}>Request changes</button>
              </>}
              {canDecide && !changes && !busy && <button type="button" className="btn btn--approve" onClick={() => command(decisionPayload("approve"))}>{hasPriorApproval ? "Continue with existing approval" : "Approve"}</button>}
              {changes && view.action && !isHandover && (
                <button type="button" className="btn btn--secondary" onClick={() => openFeedback(undefined, true)}>View change request</button>
              )}
              {changes && !isRequirements && view.action && view.action !== "final_tests" && artifact.conversation_id && (
                <button type="button" className="btn btn--primary" disabled={busy} onClick={() => command(revisionCommand)}>Generate revision</button>
              )}
              {view.action === "final_tests" && (changes || (!approved && artifact.approvals.length === 0)) && (
                <button type="button" className="btn btn--primary" disabled={busy} onClick={start}>Rerun final tests</button>
              )}
              {approved && view.next && (
                <Link className="btn btn--primary" to={`${base}/${view.next}`}>
                  {view.next === "test/handover" ? "Open handover" : isBuild ? "Application Testing & Handover" : "Continue"}
                </Link>
              )}
              {isHandover && approved && build && <>
                <button type="button" className="btn btn--secondary" disabled={busy} onClick={delivery}>Deliver to development</button>
              </>}
            </div>}
          </div>
        </footer>
      )}
    </section>
  );
}
