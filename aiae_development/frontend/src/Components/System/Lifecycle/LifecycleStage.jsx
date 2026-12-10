import { useSelector } from "react-redux";
import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowRightIcon, CodeBracketIcon } from "@heroicons/react/24/outline";
import axiosClient from "../../../app/api/axiosClient";
import ContentLoader, { ContentLoadingBoundary, ContentLoadingSkeleton, RunProgressPanel } from "../../../util/ContentLoader";
import { canApproveReview, canReview, namedReviewerIds } from "../../../features/context/reviewAuthority";
import useRunProgress from "../../../features/context/useRunProgress";
import { runProgressStep } from "../../../features/context/runProgress";
import { createUuid } from "../../../util/createUuid";
import PageHeader from "../../Layout/PageHeader";
import { LifecycleActionsContext } from "../../Layout/TabHeaderContext";
import PrototypeReview, { PrototypeFeedbackActions } from "./PrototypeReview";
import StatusIndicator from "../../../util/StatusIndicator";
import Dropdown from "../../../util/Dropdown";
import LiveBuildTasks from "../Build/LiveBuildTasks";
import BuildChecksReview from "../Build/BuildChecksReview";
import LiveHandover from "../Handover/LiveHandover";
import { selectAuthUser } from "../../../features/auth/authSlice";
import { getErrorMessage, unwrapApi } from "../../../features/auth/authUtils";
import {
  useCreateAgentRunMutation,
  useCancelAgentRunMutation,
  useGetArtifactChangeRequestsQuery,
  useGetReviewVersionsQuery,
  useGetReviewAnswersQuery,
  useReviseTestCaseMutation,
  useEditPlanTaskMutation,
  useEditRequirementMutation,
  useGetRequirementWorkingDraftQuery,
  useSubmitRequirementWorkingDraftMutation,
} from "../../../features/context/contextApi";
import { mapSystemMember, roleLabel, titleizeKey } from "../../../features/systems/systemMappers";
import { useGetRepositoryConnectionQuery } from "../../../features/systems/systemsApi";
import { ContextReviewDocument, ReviewDocument, ReviewTable } from "./ReviewDocument";
import { DatasetReview, FinalTestReview, SourceSelection, TaskReview } from "./StageReview";
import { ArchitectureDiagram, MappingReview } from "./WorkflowDiagram";
import DataFlowReview from "./DataFlowReview";
import { applyReviewAnswers } from "./reviewNoteAnswers";
import ReviewNotesSummary from "./ReviewNotesSummary";
import { reviewNoteTitles, reviewNoteGroups, supportsReviewNotes } from "./reviewNotes";
import { backendStages, dataDesignRunStep, dataDesignStepActivity, isActiveRun, isApproved, isBuildExecution, lifecycleViews, prerequisiteStep } from "./stages";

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

export default function LifecycleStage({ system, state, view, files, filesLoading, onOpenFile, onRequestChanges, onReviewNotes, onOpenReviewNotes, onOpenBuildDecisions, reviewAttachments = [], linkedRequirement, linkedTaskId }) {
  const user = useSelector(selectAuthUser);
  const latestArtifact = state.artifacts[view.kind];
  const [params, setParams] = useSearchParams();
  const selectedVersion = params.get("version");
  const olderRevision = Boolean(selectedVersion && selectedVersion !== String(latestArtifact?.revision));
  const currentIndex = backendStages.indexOf(state.current_stage);
  const stageIndex = backendStages.indexOf(view.stage);
  const active = state.runs.find((run) => run.action !== "chat" && isActiveRun(run));
  const isDataSources = view.kind === "data_source_catalog";
  const isHandover = Boolean(view.handover);
  const activeInView = !isDataSources && !isHandover && Boolean(active) && currentIndex === stageIndex &&
    (!view.step || dataDesignRunStep(active) === view.step);
  const historical = olderRevision || Boolean(selectedVersion && activeInView);
  const versionQuery = useGetReviewVersionsQuery({ systemId: system.id, kind: view.kind }, {
    skip: !latestArtifact,
  });
  const versions = versionQuery.currentData ?? [];
  const artifact = olderRevision ? versions.find((item) => String(item.revision) === selectedVersion) : latestArtifact;
  const artifactId = artifact?.artifact_id;
  const base = `/systems/${system.id}`;
  const navigate = useNavigate();
  const [document, setDocument] = useState(null);
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  const { pathname, search } = useLocation();
  const [showPreview, setShowPreview] = useState(new URLSearchParams(search).get("preview") === "expanded");
  const [visiblePrototypeScreen, setVisiblePrototypeScreen] = useState(null);
  const [approvalRunId, setApprovalRunId] = useState(null);
  const [submit] = useCreateAgentRunMutation();
  const [cancelRun, cancellingRun] = useCancelAgentRunMutation();
  const [editRequirement] = useEditRequirementMutation();
  const [reviseCase] = useReviseTestCaseMutation();
  const [editPlanTask] = useEditPlanTaskMutation();
  const [submitWorkingDraft, submittingDraft] = useSubmitRequirementWorkingDraftMutation();
  const isMapping = view.kind === "data_mapping_feasibility";
  const fitDiagram = ["data_flow_design", "entity_relationship_design", "architecture_design"].includes(view.kind);
  const sourceRun = state.runs.find((run) => run.action === "start_data_design");
  const sourceFiles = files.filter((file) => file.versionId === system.workingVersionId);
  const sourceInitialIds = artifact?.source_artifact_ids ?? sourceRun?.source_artifact_ids;
  const currentMapping = state.artifacts.data_mapping_feasibility?.approvals?.length > 0;
  const sourceEditable = !historical && currentIndex === stageIndex && !currentMapping && !active;
  const canOpenMapping = currentMapping || Boolean(active && dataDesignRunStep(active) === "mapping");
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
  const isBuild = view.kind === "build_candidate";
  const latest = isDataSources ? sourceRun : view.step
    ? state.runs.find((run) => dataDesignRunStep(run) === view.step)
    : stageActions
      ? state.runs.find((run) => (isBuild && isBuildExecution(run)) ||
          ["start", "revise", "decide"].some((action) => run.action === `${action}_${stageActions}`) ||
          (run.action === "retry_current_step" && latestArtifact?.conversation_id && run.conversation_id === latestArtifact.conversation_id))
      : state.runs[0];
  const busy = Boolean(active) || sending;
  const workingHere = sending || activeInView;
  const failedHere = !historical && !busy && currentIndex === stageIndex && latest?.status === "failed";
  const approved = isApproved(artifact);
  const reviewWaived = artifact?.approvals.some((item) => item.review_waived);
  const pending = artifact?.approvals.filter((item) => item.status === "pending") ?? [];
  const recordedApprovals = artifact?.approvals.filter((item) => item.status === "approved") ?? [];
  const decisions = artifact?.approvals.filter((item) => item.status !== "pending") ?? [];
  const hasPriorApproval = pending.length > 0 && recordedApprovals.length > 0;
  const changes = artifact?.approvals.some((item) => item.status === "changes_requested");
  const retryCaseRevision = isTestCases && failedHere && changes && latest?.conversation_id === artifact?.conversation_id &&
    ["decide_test_cases", "revise_test_cases", "retry_current_step"].includes(latest?.action);
  const eligible = hasPriorApproval ? [...pending, ...recordedApprovals] : pending;
  const reviewIsCurrent = !historical && currentIndex === stageIndex && view.action && artifact?.conversation_id && pending.length > 0;
  const canDecide = reviewIsCurrent && eligible.some((item) => canReview(item, user?.user_id, system.currentUserRoles));
  const canApprove = reviewIsCurrent && eligible.some((item) => canApproveReview(item, user, system.currentUserRoles));
  const prerequisite = !historical && view.action && !changes && pending.length > 0 && prerequisiteStep(state, view.stage);
  const reviewers = [...new Set(pending.flatMap(namedReviewerIds))];
  const reviewerName = (id) => {
    const member = system.raw?.owners?.find(({ user_id }) => user_id === id);
    return member ? mapSystemMember(member).name : "Assigned reviewer";
  };
  const decisionAuthor = (item) => item.approver_id ? reviewerName(item.approver_id) : roleLabel(item.role);
  const waitingOn = reviewers.length > 2 ? `${reviewers.length} assigned reviewers`
    : reviewers.length ? reviewers.map(reviewerName).join(" or ")
      : pending.map((item) => roleLabel(item.role)).join(" or ");
  const buildDetail = params.get("buildTab");
  const showBuildTasks = isBuild && !historical && isApproved(state.artifacts.implementation_plan);
  const waitingForDecision = isBuild && !historical && latest?.error_code === "build_decision_required" && latest?.status === "waiting_human";
  const buildNeedsDecision = waitingForDecision || isBuild && failedHere && latest.message?.startsWith("Build needs a decision");
  const buildFailureMessage = showBuildTasks && failedHere && !buildNeedsDecision
    ? latest.message || "Build stopped. See build activity for details." : undefined;
  const showFailureBanner = waitingForDecision || failedHere && !buildFailureMessage;
  const isApplicationTesting = view.kind === "final_test_report" && !isHandover;
  const testVersionQuery = isApplicationTesting && selectedVersion
    ? `?${new URLSearchParams({ version: selectedVersion })}` : "";
  const canRequestFollowUp = !historical && approved && Boolean(view.action) && !isHandover;
  const acceptsFeedback = Boolean(artifactId && (isRequirements || canRequestFollowUp));
  const canRequestChanges = !historical && (
    (acceptsFeedback && (approved || !busy)) || (!busy && !isHandover && canDecide && !changes)
  );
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
  const datasetDesignId = view.kind === "synthetic_dataset" ? artifact?.entity_design_artifact_id : undefined;
  const isPrototype = view.kind === "html_prototype";
  const saved = document?.artifactId === artifactId ? document : null;
  const retained = saved ?? (!historical && document?.kind === view.kind && document?.systemId === system.id && !document.error ? document : null);
  const hasPrototypePreview = isPrototype && Boolean(retained?.preview);
  const reviewScreen = isPrototype && saved && visiblePrototypeScreen?.artifactId === artifactId
    ? saved.data?.plan?.screens?.find((screen) => screen.screen_id === visiblePrototypeScreen.screenId)
    : null;
  const activity = useRunProgress(system.id, !historical && activeInView && !isBuild ? active?.id : undefined);
  const progressSteps = view.step ? dataDesignStepActivity(activity, view.step) : activity;
  const processing = !isBuild && !isDataSources && !isHandover && workingHere;
  const loadingDraft = isRequirements && showWorkingDraft && workingDraft.isFetching && !workingDraft.currentData;
  const loadingOutput = !isBuild && !isDataSources && !isHandover && Boolean(artifact) && !saved;
  const loadingHistory = historical && !artifact && versionQuery.isFetching;
  const showLoader = loadingOutput || loadingHistory || loadingDraft;
  const loaderTitle = loadingHistory ? "Loading version history…" : loadingDraft ? "Loading working draft…" : `Loading ${view.title.toLowerCase()}…`;
  const progressStep = activeInView ? runProgressStep(active) : "queued";
  const approvalRun = state.runs.find((run) => run.id === approvalRunId);
  const reviewContent = isRequirements && showWorkingDraft && workingDraft.currentData?.content
    ? workingDraft.currentData.content : saved?.data;

  const reviewAnswers = useGetReviewAnswersQuery({ systemId: system.id, artifactId }, {
    skip: !artifactId || !supportsReviewNotes(view.kind),
    pollingInterval: state.runs.some(isActiveRun) ? 1800 : 0,
    refetchOnMountOrArgChange: true,
  });
  const reviewRevision = artifact?.revision;
  const reviewSources = saved?.sources;
  const reviewGroups = useMemo(() => reviewContent != null && supportsReviewNotes(view.kind)
    ? applyReviewAnswers(reviewNoteGroups(reviewContent, view.kind, reviewSources), reviewAnswers.currentData ?? [], {
      kind: view.kind, title: view.title, revision: reviewRevision, draft: showWorkingDraft,
    }) : undefined, [reviewContent, view.kind, view.title, reviewSources, reviewAnswers.currentData, reviewRevision, showWorkingDraft]);

  useEffect(() => {
    if (!supportsReviewNotes(view.kind) || !onReviewNotes) return;
    onReviewNotes({ systemId: system.id, artifact_id: artifactId, revision: artifact?.revision,
      kind: view.kind, stage: view.stage, title: reviewNoteTitles[view.kind],
      draft: showWorkingDraft,
      loading: loadingOutput || loadingHistory || loadingDraft,
      groups: reviewGroups,
    });
  }, [onReviewNotes, system.id, artifactId, artifact?.revision, isRequirements, showWorkingDraft,
    loadingOutput, loadingHistory, loadingDraft, reviewGroups, view.kind, view.stage, view.title]);
  useEffect(() => () => onReviewNotes?.(null), [onReviewNotes]);

  useEffect(() => {
    const nextStep = lifecycleViews[view.next]?.step;
    const movedToNext = nextStep && dataDesignRunStep(approvalRun) === nextStep && isActiveRun(approvalRun);
    if (!historical && view.next && approvalRun && (approved || movedToNext)) {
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
    const designRequest = datasetDesignId
      ? axiosClient.get(`${base}/artifacts/${datasetDesignId}/content`, options).catch(() => null)
      : Promise.resolve(null);
    const previewRequest = isPrototype
      ? axiosClient.get(`${base}/prototypes/${artifactId}/preview`, options)
      : Promise.resolve(null);
    Promise.all([
      axiosClient.get(`${base}/artifacts/${artifactId}/content`, options),
      sourceRequest,
      previewRequest,
      designRequest,
    ])
      .then(([{ data }, sources, preview, design]) => {
        setDocument({ artifactId, kind: view.kind, systemId: system.id, data, sources: sources?.data.sources,
          preview: preview?.data, entities: design?.data.entities });
      })
      .catch((requestError) => {
        if (!controller.signal.aborted) {
          setDocument({ artifactId, kind: view.kind, systemId: system.id, error: getErrorMessage(requestError, "Could not load the saved artifact.") });
        }
      });
    return () => controller.abort();
  }, [artifactId, base, datasetDesignId, isDataSources, isHandover, isPrototype, sourceArtifactId, system.id, view.kind]);

  const command = async (payload) => {
    setError("");
    setSending(true);
    try {
      const run = await submit({
        systemId: system.id,
        command: payload,
        idempotencyKey: createUuid(),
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

  const revisionCommand = retryCaseRevision
    ? { action: "retry_current_step", conversation_id: artifact.conversation_id }
    : view.action === "final_tests"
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
    if (item?.id) link.set(isPrototype ? "screen" : isTestCases ? "case" : "requirement", item.id);
    if (item?.task_id) link.set("task", item.task_id);
    if (item?.support) link.set("section", item.support);
    else if (!item && (isRequirements || isTestCases)) link.set("section", isTestCases ? "Test cases" : "Requirements");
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
    section: item?.support,
    onView: item?.onView,
    task: item?.task_id ? item : undefined,
    draft,
    feedbackId,
    readOnly,
    comments: readOnly ? artifact.approvals
      .filter((item) => item.status === "changes_requested" && item.comment)
      .map((item) => ({ id: item.role, comment: item.comment })) : [],
    command: !readOnly && acceptsFeedback ? null : decisionPayload("request_changes"),
    reviseAfterRequest: !readOnly && !acceptsFeedback && currentIndex === stageIndex,
    canDraftRequirement: !readOnly && !historical && isRequirements && Boolean(item?.id) && canEditRequirements &&
      (approved || currentIndex === stageIndex),
    requirementsHref: canRequestFollowUp && view.kind === "implementation_plan" ? `${base}/requirements/review` : undefined,
    });
  };
  const requestPrototypeChanges = (screen) => {
    setShowPreview(false);
    openFeedback(screen ? { id: screen.screen_id, name: screen.title } : undefined);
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

  const reviewNotesSummary = !showLoader && <ReviewNotesSummary groups={reviewGroups}
    onOpen={onOpenReviewNotes ? (group) => onOpenReviewNotes({ stage: view.stage, artifactId, group }) : undefined} />;

  let output;
  if (isHandover) output = <LiveHandover base={base} buildId={build?.artifact_id} approved={approved} />;
  else if (saved?.error) output = <p role="alert" className="card p-5">{saved.error}</p>;
  else if (retained) {
    const { data } = retained;
    if (isPrototype && retained.preview) {
      output = (
        <PrototypeReview systemId={system.id} key={retained.artifactId} artifact={artifact} bundle={data} preview={retained.preview}
          screenId={params.get("screen")}
          expanded={showPreview} onToggleExpanded={() => setShowPreview((open) => !open)}
          onScreenChange={setVisiblePrototypeScreen}
          onRequest={saved && canRequestChanges ? requestPrototypeChanges : undefined} />
      );
    } else if (isRequirements || isTestCases) {
      const canEdit = isRequirements && !historical && canEditRequirements && !busy &&
        (approved || (currentIndex === stageIndex && (pending.length > 0 || changes)));
      const draftContent = workingDraft.currentData?.content;
      output = <ReviewTable key={artifactId} value={isRequirements ? reviewContent ?? data : data} cases={isTestCases}
        draftValue={draftContent} draftChanges={workingChanges} showChanges={showWorkingDraft}
        linkedId={params.get(isTestCases ? "case" : "requirement")}
        linkedRequirementId={linkedRequirement?.artifactId === artifactId ? linkedRequirement.item.id : undefined}
        reviewAttachments={reviewAttachments.filter((item) => item.artifactId === artifactId && item.revision === artifact.revision)}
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
      output = <MappingReview key={retained.artifactId} value={data} sources={retained.sources} />;
    } else if (view.kind === "data_flow_design") {
      output = <DataFlowReview key={artifactId} value={data} />;
    } else if (view.kind === "entity_relationship_design") {
      output = <Suspense fallback={<ContentLoadingBoundary active className="min-h-80" loader={<ContentLoader title="Loading ER diagram…" />}><ContentLoadingSkeleton /></ContentLoadingBoundary>}>
        <SavedEntityDiagram key={artifactId} value={data} />
      </Suspense>;
    } else if (view.kind === "architecture_design") {
      output = <ArchitectureDiagram key={artifactId} value={data} />;
    } else if (view.kind === "synthetic_dataset") {
      output = <DatasetReview value={data} entities={retained.entities} />;
    } else if (isPlan) {
      output = <TaskReview tasks={data.plan.tasks} summary={data.plan.summary}
        linkedTaskId={linkedTaskId}
        initialTaskId={new URLSearchParams(search).get("task")}
        onEdit={canEditPlan ? (taskId, patch) => editPlanTask({ systemId: system.id, artifactId, taskId, patch }).unwrap() : undefined}
        editDisabled={busy}
        onRequestChanges={canRequestChanges ? openFeedback : undefined} />;
    } else if (view.kind === "build_candidate") {
      output = !showBuildTasks ? <TaskReview tasks={data.task_results?.length ? data.task_results : data.project?.tasks ?? []} build /> : null;
    } else if (view.kind === "final_test_report") {
      output = <FinalTestReview value={data} />;
    } else {
      output = <section className="card px-6 py-5"><SavedContent value={data} /></section>;
    }
  }

  const buildingHere = isBuild && !historical && activeInView && isActiveRun(latest);
  const retryBuildAction = isBuild && !artifact && !repositoryNeeded && (failedHere || latest?.status === "cancelled") &&
    <button type="button" className="btn btn--primary" disabled={busy} onClick={start}>Retry Build</button>;
  const pageActions = (buildingHere ||
          (isBuild && !artifact && !repositoryNeeded && (failedHere || latest?.status === "cancelled")) ||
          (isHandover && approved && build) || latestArtifact) && <>
        {buildingHere &&
          <button type="button" className="btn btn--secondary" disabled={cancellingRun.isLoading} onClick={stop}>Stop Build</button>}
        {!showBuildTasks && retryBuildAction}
        {isHandover && approved && build && <a className="btn btn--primary"
          href={`${previewBase}${base}/builds/${build.artifact_id}/handover.zip`}>Download complete ZIP</a>}
        {latestArtifact && <div className="flex min-w-0 max-w-full flex-wrap items-center gap-3">
          <div className="min-w-0 max-w-full">
            <Dropdown field ariaLabel="Version history" className={`max-w-full ${isPrototype ? "w-28" : "w-[190px]"}`} width={224}
              label={activeInView && !selectedVersion ? "In progress" :
                `Version ${selectedVersion || latestArtifact.revision}${historical || isPrototype ? "" : " (latest)"}`}
              selected={selectedVersion || (activeInView ? "working" : String(latestArtifact.revision))}
              items={[
                ...(activeInView ? [{ revision: "working", label: "In progress" }] : []),
                { revision: latestArtifact.revision, label: `Version ${latestArtifact.revision} (${activeInView ? "saved" : "latest"})` },
                ...versions.filter((item) => item.revision !== latestArtifact.revision).map((item) => ({
                  revision: item.revision, label: `Version ${item.revision}${isApproved(item) ? " (approved)" : ""}`,
                })),
                ...(historical && !artifact ? [{ revision: selectedVersion, label: `Version ${selectedVersion}` }] : []),
              ].map(({ revision, label }) => ({ id: String(revision), label, onSelect: () => setParams((current) => {
                current.delete("draft");
                if (revision === "working" || (!activeInView && String(revision) === String(latestArtifact.revision))) current.delete("version");
                else current.set("version", String(revision));
                return current;
              }) }))} />
          </div>
          {versionQuery.isError && <button type="button" className="link text-sm" onClick={versionQuery.refetch}>Retry version history</button>}
        </div>}
        </>;

  return (
    <LifecycleActionsContext.Provider value={hasPrototypePreview && showPreview ? pageActions : null}>
    <section className={`mx-auto flex h-full min-h-0 w-full min-w-0 max-w-[1500px] flex-col overflow-hidden ${isDataSources ? "bg-canvas" : "bg-surface"}`}>
        <PageHeader compact localControls actions={hasPrototypePreview && showPreview ? null : pageActions}
          title={view.title}
          subtitle={view.description}
          children={(showFailureBanner || error) && <>
          {showFailureBanner && (
            <div className="mt-2 text-[13px]">
              <p role={waitingForDecision ? "status" : "alert"} className={waitingForDecision ? "text-ink" : "text-danger-700"}>
                {retryCaseRevision ? `The revision couldn’t be validated. Version ${artifact.revision} is still available.`
                  : buildNeedsDecision ? <>A project decision is needed. <button type="button" className="link" onClick={onOpenBuildDecisions}>View question</button></>
                  : isBuild ? latest.message || "Build stopped. See build activity for details."
                  : latest.message?.startsWith("Coding agent stalled") ? "Build stopped after repeated attempts without progress. The work so far is saved."
                    : latest.message || "The latest action could not finish."}
              </p>
              {!isDataSources && !isBuild && !artifact && view.start && !repositoryNeeded && <button type="button"
                className="btn btn--secondary mt-3" onClick={start}>Retry</button>}
              {isMapping && !artifact && <Link className="btn btn--secondary mt-3" to={`${base}/data/sources`}>Review source selection</Link>}
            </div>
          )}
          {error && <p className="mt-2 text-[13px]" role="status">{error}</p>}
          </>}
        />

      {processing && <RunProgressPanel key={active?.id ?? "submitting"}
        title={view.title} kind={view.kind} latest={progressSteps.at(-1)} step={progressStep}
        autoOpen={!latestArtifact} savedVersion={artifact?.revision}
        onViewVersion={latestArtifact && !selectedVersion ? () => setParams((current) => {
          current.delete("draft");
          current.set("version", String(latestArtifact.revision));
          return current;
        }) : undefined} />}

      {reviewNotesSummary}

      <div data-lifecycle-scroll={isDataSources ? undefined : ""} className={isDataSources
        ? "flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden"
        : `min-h-0 min-w-0 flex-1 overflow-y-auto ${hasPrototypePreview
          ? "flex flex-col"
          : `px-5 py-5 sm:px-8 sm:pb-6 ${fitDiagram || (showBuildTasks && buildDetail === "activity") ? "flex flex-col gap-5" : "space-y-5"}`}`}>

      {isRequirements && !historical && (workingChanges.length > 0 || showWorkingDraft) && !loadingDraft && (<section className="card flex flex-wrap items-start justify-between gap-3 px-5 py-4" aria-label="Requirements working draft">
          <div>
            <h3 className="text-sm font-semibold">Working draft</h3>
            <p className="hint mt-1">{`Based on Version ${artifact?.revision} · ${workingChanges.length} ${workingChanges.length === 1 ? "requirement" : "requirements"} changed`}</p>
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
        <section className="card p-5" aria-labelledby="build-repository-heading">
          <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex min-w-0 items-start gap-3">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-ctl bg-blue-25 text-primary-ink">
                <CodeBracketIcon className="h-5 w-5" aria-hidden="true" />
              </span>
              <div className="min-w-0">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-primary-ink">Setup required</p>
                <h3 id="build-repository-heading" className="type-section-title mt-1">Connect a repository to start building</h3>
                <p className="hint mt-1">Choose the GitHub repository where AIAE will implement your approved tasks.</p>
              </div>
            </div>
            <Link className="btn btn--primary shrink-0" to={`${base}/settings#system-settings-repository`}>
              Connect repository <ArrowRightIcon className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-line pt-3">
            {isApproved(state.artifacts.implementation_plan) && <StatusIndicator status="approved" label="Implementation plan approved" />}
            <p className="hint">Build starts automatically after connection.</p>
          </div>
        </section>
      )}
      {isDataSources && <SourceSelection key={system.workingVersionId} system={system} files={sourceFiles}
        loading={filesLoading} initialIds={sourceInitialIds} historical={historical}
        canUpload={!historical && system.status !== "archived" && Boolean(system.workingVersionId) &&
          (user?.is_workspace_admin || system.currentUserRoles.some((role) =>
            ["business_owner", "technical_owner", "data_owner", "qa_lead"].includes(role)))}
        editable={sourceEditable} busy={sending} onOpenFile={onOpenFile} onStartMapping={startMapping}
        mappingUrl={canOpenMapping ? `${base}/${view.next}` : null} />}
      {historical && !artifact && !versionQuery.isFetching && <p role="status" className="card px-6 py-5">This version is unavailable. Select another version above.</p>}
      {!isDataSources && !isHandover && !historical && !artifact && !workingHere && !failedHere && !repositoryNeeded && !showBuildTasks && (
        <section className="card px-6 py-5">
          <p className="hint">{currentIndex < stageIndex
            ? "This stage opens after the preceding approval."
            : currentIndex === stageIndex && view.start ? "This stage starts automatically when its prerequisites are ready."
              : isMapping ? "Choose the source files to start field mapping." : "There is no saved output for this stage yet."}</p>
          {isMapping && currentIndex === stageIndex && <Link className="btn btn--secondary mt-3" to={`${base}/data/sources`}>Choose source files</Link>}
        </section>
      )}
      {showLoader && !output && <div role="status"><p className="sr-only">{loaderTitle}</p><ContentLoadingSkeleton /></div>}
      {showBuildTasks && <LiveBuildTasks systemId={system.id} run={latest} candidate={saved?.data} showActivity={buildDetail === "activity"}
        failureMessage={buildFailureMessage}
        retryAction={retryBuildAction}
        onViewChange={(tab) => setParams((current) => {
          const next = new URLSearchParams(current);
          next.set("buildTab", tab);
          return next;
        }, { replace: true })} />}
      {output}
      {isBuild && historical && buildDetail === "activity" && <p className="hint" role="status">
        Live activity belongs to the working version. This version shows the saved tasks and checks.
      </p>}
      {isBuild && artifact && !saved?.error && !(showBuildTasks && buildDetail === "activity") && <details open={buildDetail === "checks" || undefined}
        className="rounded-card border border-line bg-surface">
        <summary className="cursor-pointer px-4 py-3 text-sm font-semibold text-ink">Validation results</summary>
        <div className="border-t border-line">
          <BuildChecksReview key={artifactId} value={saved?.data} loading={!saved} historical={historical}
            revision={artifact.revision} running={workingHere} />
        </div>
      </details>}

      {acceptsFeedback && !showWorkingDraft && (changeRequests.length > 0 || requestsError) && (
        <section className="card px-5 py-4">
          <h3 className="type-section-title">Change requests</h3>
          <p className="hint mt-1">Feedback on Version {artifact.revision}</p>
          {requestsError && <p className="hint mt-2" role="alert">
            Could not load saved requests. <button type="button" className="link" onClick={refreshRequests}>Retry</button>
          </p>}
          <ul className="mt-2 divide-y divide-line">
            {changeRequests.map((item) => {
              const itemId = item.comment.match(/^(REQ-\d+|TC-\d+|SCR-\d+) · /)?.[1];
              const screen = saved?.data?.plan?.screens?.find((entry) => entry.screen_id === itemId);
              return <li key={item.id} className="py-3">
                <p className="whitespace-pre-wrap break-words text-sm leading-6 text-ink">{item.comment}</p>
                <p className="hint mt-1">{new Date(item.created_at).toLocaleString(undefined, {
                  dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata",
                })}</p>
                {!historical && <button type="button" className="link mt-1 text-sm"
                  onClick={() => openFeedback(itemId ? { id: itemId, name: screen?.title } : undefined, false, "", item.id)}>
                  Open change request
                </button>}
              </li>;
            })}
          </ul>
        </section>
      )}

      </div>

      {showWorkingDraft && workingChanges.length > 0 && <footer className="shrink-0 z-10 flex flex-wrap items-center justify-between gap-3 rounded-b-card border-t border-line bg-surface px-4 py-3">
        <p className="hint">Submit these changes together as Version {artifact.revision + 1}.</p>
        {canEditRequirements && <button type="button" className="btn btn--primary" disabled={busy || submittingDraft.isLoading}
          onClick={submitDraft}>{busy || submittingDraft.isLoading ? "Submitting…" : "Submit for review"}</button>}
      </footer>}
      {artifact && !isDataSources && !showWorkingDraft && (artifact.approvals.length > 0 || view.next || isHandover) && (
        <footer className="shrink-0 z-10 rounded-b-card border-t border-line bg-surface px-4 py-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
              <StatusIndicator status={approved ? "approved" : changes ? "changes-requested" : historical ? "draft" : (isBuild || isApplicationTesting) && !artifact.approvals.length ? "needs-attention" : "for-review"}
                label={prerequisite ? "Waiting for an earlier stage" : approved ? (reviewWaived ? "Review not required" : "Approved") : changes ? "Changes requested" : historical ? "Previous draft" : (isBuild || isApplicationTesting) && !artifact.approvals.length ? (isBuild ? (saved?.data?.status === "checks_failed" ? "Build checks failed" : "Awaiting verification") : "Checks need attention") : "For review"} />
              {view.action && !prerequisite && !historical && !isHandover && pending.length > 0 && !hasPriorApproval && !changes && (
                <p className="hint">One approval required · {waitingOn}</p>
              )}
              {!isHandover && decisions.length === 1 && !reviewWaived && <p className="hint">{decisionAuthor(decisions[0])}</p>}
            </div>
            {!historical && <div className="ml-auto flex min-w-0 max-w-full flex-wrap justify-end gap-2 max-sm:[&>.btn]:px-2">
              {canRequestChanges && (isPrototype ? (!showPreview &&
                <PrototypeFeedbackActions screen={reviewScreen} onRequest={requestPrototypeChanges} />
              ) : (
                <button type="button" className="btn btn--secondary" onClick={() => openFeedback()}>Request changes</button>
              ))}
              {prerequisite && <Link className="btn btn--primary" to={`${base}/${prerequisite.path}`}>{prerequisite.label}</Link>}
              {canApprove && !changes && <button type="button" disabled={busy} className="btn btn--approve" onClick={() => command(decisionPayload("approve"))}>{view.kind === "context_package" ? "Approve Context package" : hasPriorApproval ? "Continue with existing approval" : "Approve"}</button>}
              {changes && view.action && !isHandover && (
                <button type="button" className="btn btn--secondary" onClick={() => openFeedback(undefined, true)}>View change request</button>
              )}
              {changes && !isRequirements && view.action && view.action !== "final_tests" && artifact.conversation_id && (
                <button type="button" className="btn btn--primary" disabled={busy} onClick={() => command(revisionCommand)}>{retryCaseRevision ? "Retry revision" : "Generate revision"}</button>
              )}
              {view.action === "final_tests" && (changes || (!approved && artifact.approvals.length === 0)) && (
                <button type="button" className="btn btn--primary" disabled={busy} onClick={start}>Rerun final tests</button>
              )}
              {approved && view.next && <Link className="btn btn--primary" to={`${base}/${view.next}${testVersionQuery}`}>
                {view.kind === "context_package" ? "Open business requirements" : view.next === "test/handover" ? "Open handover pack" : isBuild ? "Application testing" : "Continue"}
              </Link>}
              {isHandover && approved && build && <>
                <button type="button" className="btn btn--secondary" disabled={busy} onClick={delivery}>Deliver to development</button>
              </>}
            </div>}
          </div>
        </footer>
      )}
    </section>
    </LifecycleActionsContext.Provider>
  );
}
