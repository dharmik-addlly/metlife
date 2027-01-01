import { sourceEvidenceFailure } from "./state/runProgress.js";
import useConnectedRun from "./state/useConnectedRun.js";
import { streamInterval } from "./state/streamHealth.js";
import { approvalBlocker, stageReview, reviewRecovery, reviewStatus, reviewSubmission } from "./stageReviewState.js";
import useStageDocument from "./useStageDocument.js";
import ApprovalAction from "./ApprovalAction.jsx";
import { formatElapsed } from "../../../../util/useElapsed.js";
import { isTechnicalBuildPause, technicalBuildReason } from "../Build/buildPresentation.js";
import { useSelector } from "react-redux";
import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowRightIcon, ChatBubbleLeftRightIcon, CodeBracketIcon, ChevronDownIcon, ClockIcon, ExclamationTriangleIcon } from "@heroicons/react/24/outline";
import Dropdown from "../../../../util/Dropdown.jsx";
import { revisionTargets } from "../../../../util/reviewWorkspace.js";
import RequestChangesButton from "./RequestChangesButton.jsx";
import axiosClient from "../../../../app/api/axiosClient.js";
import ContentLoader, { ContentLoadingBoundary, ContentLoadingSkeleton } from "../../../../util/ContentLoader.jsx";
import { canEditSection } from "./state/reviewAuthority.js";
import { lifecycleSubmissionKey } from "./state/submissionKeys.js";
import PageHeader from "../../../Layout/PageHeader.jsx";
import { LifecycleActionsContext } from "../../../Layout/TabHeaderContext.js";
import PrototypeReview, { PrototypeFeedbackActions } from "../Validation/InteractivePrototype.jsx";
import StatusIndicator from "../../../../util/StatusIndicator.jsx";
import VersionHistory from "./VersionHistory.jsx";
import EmptyState from "../../../../util/EmptyState.jsx";
import Drawer from "../../../../util/Drawer.jsx";
import { useToast } from "../../../ToastNotifications.jsx";
import BuildViewTabs from "../Build/BuildViewTabs.jsx";
import { selectAuthUser } from "../../../../features/auth/authSlice.js";
import { getErrorMessage, unwrapApi } from "../../../../features/auth/authUtils.js";
import { useCreateAgentRunMutation, useCancelAgentRunMutation, useGetArtifactChangeRequestsQuery, useGetBuildDecisionsQuery, useGetReviewVersionsQuery, useGetReviewAnswersQuery, useReviseTestCaseMutation, useEditPlanTaskMutation, useEditRequirementMutation, useGetRequirementWorkingDraftQuery, useSubmitRequirementWorkingDraftMutation, useRetryPendingBuildMutation } from "./state/contextApi.js";
import { titleizeKey } from "../../../../features/systems/systemMappers.js";
import { useGetRepositoryConnectionQuery } from "../../../../features/systems/systemsApi.js";
import { ContextReviewDocument } from "../Requirements/ContextReview.jsx";
import { ReviewDocument } from "./ReviewDocument.jsx";
import BusinessRequirements, { RequirementWorkingDraft } from "../Requirements/BusinessRequirements.jsx";
import TestCases, { TestCoverageNotice } from "../Validation/TestCases.jsx";
import { DatasetReview } from "../Validation/SyntheticTestData.jsx";
import { FinalTestReview } from "../Handover/ApplicationTesting.jsx";
import { SourceSelection } from "../Design/DataSources.jsx";
import { TaskReview } from "../Build/ImplementationPlan.jsx";
import { MappingReview } from "../Design/FieldMapping.jsx";
import { applyReviewAnswers } from "./reviewNoteAnswers.js";
import ReviewNotesSummary from "./ReviewNotesSummary.jsx";
import { reviewNoteTitles, reviewNoteGroups, supportsReviewNotes } from "./reviewNotes.js";
import { backendStages, dataDesignRunStep, isActiveRun, isApproved, isBuildExecution, isStageFailure, latestStageRun, lifecycleViews } from "./stages.js";

const DataFlowReview = lazy(() => import("../Design/DataFlow.jsx"));
const SavedEntityDiagram = lazy(() => import("../Design/ERDiagram.jsx").then((module) => ({ default: module.SavedEntityDiagram })));
const loadArchitectureDiagram = () => import("../Design/Architecture.jsx").then((module) => ({ default: module.ArchitectureDiagram }));
const ArchitectureDiagram = lazy(loadArchitectureDiagram);
const LiveBuildTasks = lazy(() => import("../Build/CodeBuild.jsx"));
const BuildValidationResults = lazy(() => import("../Build/BuildChecksReview.jsx").then((module) => ({ default: module.BuildValidationResults })));
const LiveHandover = lazy(() => import("../Handover/Handover.jsx"));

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

function reviewFailureState({ historical, busy, currentIndex, stageIndex, latest, review, artifact, isTestCases }) {
  const coverageBlocker = review.testBlocker || (artifact?.test_coverage &&
    "Resolve blocked scenarios or approve an explicit exception before test approval.");
  const failedHere = !historical && !busy && currentIndex === stageIndex &&
    isStageFailure(latest, review.answerArtifactId, coverageBlocker, artifact?.conversation_id);
  const retryCaseRevision = isTestCases && failedHere && review.changes &&
    latest?.conversation_id === artifact?.conversation_id &&
    ["decide_test_cases", "revise_test_cases", "retry_current_step"].includes(latest?.action);
  return { failedHere, retryCaseRevision };
}

function buildStopState({ isBuild, historical, latest, failedHere, showBuildTasks, activeInView, cancellingRun }) {
  const buildingHere = isBuild && !historical && activeInView && isActiveRun(latest);
  const stoppingBuild = cancellingRun.isLoading || Boolean(latest?.cancel_requested_at);
  const waitingForDecision = isBuild && !historical && latest?.error_code === "build_decision_required" && latest?.status === "waiting_human";
  const technicalBuildPause = isBuild && isTechnicalBuildPause(latest);
  const buildNeedsDecision = waitingForDecision || isBuild && failedHere && !technicalBuildPause && latest.message?.startsWith("Build needs a decision");
  const buildStopMessage = technicalBuildPause ? technicalBuildReason(latest) : latest?.message || "Build stopped.";
  const buildFailureMessage = showBuildTasks && failedHere && !buildNeedsDecision ? buildStopMessage : undefined;
  return { buildingHere, stoppingBuild, waitingForDecision, technicalBuildPause, buildNeedsDecision, buildStopMessage, buildFailureMessage };
}

function buildRetryButton({ isBuild, retryAllowed, failedHere, technicalBuildPause,
  retryCommand, artifact, latest, busy, start }) {
  if (!isBuild || !retryAllowed || (!failedHere && latest?.status !== "cancelled")) return null;
  // A saved revision can resume only its own failed conversation.
  if (artifact && !(failedHere && technicalBuildPause && artifact.conversation_id &&
    retryCommand?.action === "retry_current_step" && retryCommand.conversation_id === artifact.conversation_id)) {
    return null;
  }
  return <button type="button" className="btn btn--primary" disabled={busy} onClick={start}>Retry Build</button>;
}

function BlockingBuildQuestions({ systemId, waitingRun, onOpen }) {
  const { currentData, isError, refetch } = useGetBuildDecisionsQuery(
    { systemId, waitingRun }, { refetchOnMountOrArgChange: true },
  );
  if (isError) return <p role="alert">
    Could not load the required Build questions. <button type="button" className="link" onClick={refetch}>Retry</button>
  </p>;
  if (!currentData) return <p role="status">Loading required Build questions…</p>;
  const pending = currentData.decisions?.filter((item) => currentData.blocking_decision_ids?.includes(item.id));
  if (!pending?.length) return <p role="status">No pending Build questions are available.</p>;
  return <section aria-label="Required Build decisions" className="space-y-1 text-ink">
    <p className="font-semibold" role="status">Build needs {pending.length === 1 ? "an answer" : `${pending.length} answers`} to continue.</p>
    <ul className="max-h-32 list-disc space-y-1 overflow-y-auto pl-5 [overflow-wrap:anywhere]">
      {pending.map((item) => <li key={item.id}>{item.question}</li>)}
    </ul>
    {currentData.can_answer
      ? <button type="button" className="link" onClick={onOpen}>Answer in conversation</button>
      : <p className="text-ink-2">The assigned Build reviewer can answer in the conversation.</p>}
  </section>;
}

function PendingSection({ view, base, editable, stage, mapping, repair }) {
  const updating = repair && isActiveRun(repair);
  const pending = mapping?.approvals?.some((item) => item.status === "pending");
  const chooseSources = view.step === "mapping";
  let title = view.step === "model" ? "ER diagram pending" : `No ${view.title.toLowerCase()} available yet`;
  let description = "The results will appear here when this section has finished processing.";
  let action;
  if (stage < 0) {
    title = "Waiting for the previous section";
    description = "This section will become available when the preceding work and required approvals are complete.";
  } else if (stage === 0 && repair && (updating || pending)) {
    title = updating ? "Updating Field Mapping for the ER diagram" : "Review the updated Field Mapping";
    description = updating ? repair.current_message || repair.message || "Checking the fields needed by the approved workflow."
      : "The ER diagram can continue after the revised mapping and data flow are approved.";
    action = { to: `${base}/data/mapping`, label: "View Field Mapping" };
  } else if (chooseSources) {
    description = "Choose the source files to prepare field mapping.";
    if (editable && stage === 0) action = { to: `${base}/data/sources`, label: "Choose source files" };
  }
  return <div role="status" className="flex min-h-full items-center justify-center px-4 py-6">
    <EmptyState icon={ClockIcon} size="sm" className="w-full max-w-xl"
      title={title} description={description} action={action} />
  </div>;
}

export default function LifecycleStage({ system, state, view, files, filesLoading, onOpenFile, onRequestChanges, onReviewNotes, onOpenReviewNotes, onOpenBuildDecisions, reviewAttachments = [], linkedRequirement, linkedTaskId, onRefreshWorkflow, generationMessage }) {
  const user = useSelector(selectAuthUser);
  const editable = canEditSection(system, user, view.kind);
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
    (!view.step || dataDesignRunStep(active, state.artifacts) === view.step);
  const historical = olderRevision || Boolean(selectedVersion && activeInView);
  const versionQuery = useGetReviewVersionsQuery({ systemId: system.id, kind: view.kind }, {
    skip: !latestArtifact,
  });
  const versions = versionQuery.currentData ?? [];
  const artifact = olderRevision ? versions.find((item) => String(item.revision) === selectedVersion) : latestArtifact;
  const artifactId = artifact?.artifact_id;
  const base = `/systems/${system.id}`;
  const navigate = useNavigate();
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
  const [retryPendingBuild, retryingPendingBuild] = useRetryPendingBuildMutation();
  const [submitWorkingDraft, submittingDraft] = useSubmitRequirementWorkingDraftMutation();
  const { notify } = useToast();
  const isMapping = view.kind === "data_mapping_feasibility";
  const fitDiagram = ["data_flow_design", "entity_relationship_design", "architecture_design"].includes(view.kind);
  const sourceRun = state.runs.find((run) => run.action === "start_data_design");
  const sourceFiles = files.filter((file) => file.versionId === system.workingVersionId);
  const sourceInitialIds = artifact?.source_artifact_ids ?? sourceRun?.source_artifact_ids;
  const currentMapping = state.artifacts.data_mapping_feasibility?.approvals?.length > 0;
  const sourceEditable = editable && !historical && currentIndex === stageIndex && !currentMapping && !active;
  const canOpenMapping = currentMapping || Boolean(active && dataDesignRunStep(active) === "mapping");
  const isRequirements = view.kind === "requirement_baseline";
  const isTestCases = view.kind === "test_case_baseline";
  const isPlan = view.kind === "implementation_plan";
  const review = stageReview({ artifact, state, view, system, user, historical });
  const workingCopyAvailable = isRequirements && Boolean(artifactId) && !historical && !review.onHold;
  const workingDraft = useGetRequirementWorkingDraftQuery({ systemId: system.id, artifactId }, {
    skip: !workingCopyAvailable,
  });
  const workingChanges = workingDraft.currentData?.changes ?? [];
  const titleOnly = workingChanges.length > 0 && workingChanges.every((change) => change.title_only);
  const showWorkingDraft = workingCopyAvailable && params.get("draft") === artifactId;
  const toggleWorkingDraft = (open) => setParams((current) => {
    if (open) {
      current.set("draft", artifactId);
      current.delete("version");
    } else current.delete("draft");
    return current;
  });
  const isBuild = view.kind === "build_candidate";
  const latest = latestStageRun(state.runs, view, state.artifacts);
  const mappingRepair = view.step === "model" && dataDesignRunStep(latest) === "mapping";
  const busy = Boolean(active) || sending;
  const workingHere = sending || (!historical && activeInView);
  const { failedHere, retryCaseRevision } = reviewFailureState({
    historical, busy, currentIndex, stageIndex, latest, review, artifact, isTestCases,
  });
  const { approved, reviewWaived, pending, decisions, hasPriorApproval, changes, reviewIsCurrent,
    canDecide, canApprove, prerequisite, waitingOn, decisionAuthor } = review;
  const showBuildTasks = isBuild && !historical && isApproved(state.artifacts.implementation_plan);
  const requestedBuildTab = params.get("buildTab");
  const buildDetail = requestedBuildTab === "checks" ? "checks" : requestedBuildTab === "activity" && showBuildTasks ? "activity" : "tasks";
  const buildTabsId = `build-views-${system.id}`;
  const changeBuildTab = (tab) => {
    if (tab === buildDetail) return;
    setParams((current) => {
      const next = new URLSearchParams(current);
      next.set("buildTab", tab);
      return next;
    }, { replace: false });
  };
  const mayInspectBuild = Boolean(user?.is_workspace_admin);
  const { buildingHere, stoppingBuild, waitingForDecision, technicalBuildPause, buildNeedsDecision, buildStopMessage, buildFailureMessage } =
    buildStopState({ isBuild, historical, latest, failedHere, showBuildTasks, activeInView, cancellingRun });
  const sourceFailure = failedHere && sourceEvidenceFailure(latest);
  const centeredFailure = failedHere && !artifact && !isDataSources && !isHandover && !showBuildTasks;
  const isPrototype = view.kind === "html_prototype";
  const previewElapsed = isPrototype && latest?.started_at && latest?.completed_at
    ? (Date.parse(latest.completed_at) - Date.parse(latest.started_at)) / 1000 : null;
  const previewFailureReference = isPrototype && latest?.id
    ? ["Run " + latest.id, Number.isFinite(previewElapsed) && previewElapsed >= 0
      ? formatElapsed(Math.round(previewElapsed)) : null].filter(Boolean).join(" · ")
    : "";
  const showFailureBanner = waitingForDecision || failedHere && !buildFailureMessage && !centeredFailure;
  const isApplicationTesting = view.kind === "final_test_report" && !isHandover;
  const testVersionQuery = isApplicationTesting && selectedVersion
    ? `?${new URLSearchParams({ version: selectedVersion })}` : "";
  const canRequestFollowUp = editable && !historical && approved && Boolean(view.action) && !isHandover;
  const acceptsFeedback = Boolean(artifactId && (isRequirements || canRequestFollowUp));
  const canRequestChanges = editable && !historical && !review.earlierDataReview && (
    (acceptsFeedback && (approved || !busy)) || (!busy && !isHandover && canDecide && !changes)
  );
  const canEditRequirements = editable && !approved && !review.onHold;
  const canEditCases = isTestCases && !historical && !approved && currentIndex >= stageIndex &&
    editable;
  const canEditPlan = isPlan && !historical && currentIndex >= stageIndex && editable;
  const canConnectRepository = user?.is_workspace_admin || system.currentUserRoles?.includes("technical_owner");
  const preparingBuild = !historical && system.status === "active" && canConnectRepository &&
    currentIndex === stageIndex && stageIndex >= backendStages.indexOf("solution_design") &&
    stageIndex < backendStages.indexOf("build");
  const { currentData: repositoryData } = useGetRepositoryConnectionQuery(system.id, {
    skip: !preparingBuild && !(isBuild && currentIndex === stageIndex) && !(showBuildTasks && canConnectRepository),
    refetchOnMountOrArgChange: 30,
  });
  const repository = unwrapApi(repositoryData);
  const offerConnection = preparingBuild && repository?.build_repository_required &&
    repository.pat_enabled && !repository.connected;
  const repositoryNeeded = isBuild && currentIndex === stageIndex && repository?.connected === false &&
    repository.build_repository_required !== false;
  const {
    currentData: changeRequests = [],
    isError: requestsError,
    refetch: refreshRequests,
  } = useGetArtifactChangeRequestsQuery(
    { systemId: system.id, artifactId },
    { skip: !acceptsFeedback },
  );
  const build = state.artifacts.build_candidate;
  useEffect(() => {
    if (view.kind === "architecture_design" && artifactId) {
      // Start the diagram import alongside the document request. React.lazy handles load errors.
      void loadArchitectureDiagram().catch(() => {});
    }
  }, [view.kind, artifactId]);
  const { saved, retained, loading: documentLoading, retryContent } = useStageDocument({
    systemId: system.id, kind: view.kind, artifactId, historical, olderRevision,
    isHandover, isDataSources, isPrototype,
    sourceArtifactId: isMapping ? state.artifacts.data_source_catalog?.artifact_id : undefined,
    datasetDesignId: view.kind === "synthetic_dataset" ? artifact?.entity_design_artifact_id : undefined,
  });
  const approvalIssue = approvalBlocker({ artifact, kind: view.kind, systemId: system.id, document: saved, loading: documentLoading });
  const hasPrototypePreview = isPrototype && Boolean(retained?.preview);
  const prototypeScreens = isPrototype ? (retained?.data?.plan?.screens ?? saved?.data?.plan?.screens ?? []) : [];
  const reviewScreen = isPrototype && visiblePrototypeScreen?.artifactId === artifactId
    ? prototypeScreens.find((screen) => screen.screen_id === visiblePrototypeScreen.screenId)
    : null;
  const loadingDraft = isRequirements && showWorkingDraft && workingDraft.isFetching && !workingDraft.currentData;
  const loadingOutput = !isBuild && !isDataSources && !isHandover && Boolean(artifact) && !saved;
  const loadingHistory = historical && !artifact && versionQuery.isFetching;
  const showLoader = loadingOutput || loadingHistory || loadingDraft;
  const loaderTitle = loadingHistory ? "Loading version history…" : loadingDraft ? "Loading working draft…" : `Loading ${view.title.toLowerCase()}…`;
  const approvalRun = state.runs.find((run) => run.id === approvalRunId);
  const reviewContent = useMemo(() => {
    if (!isRequirements) return saved?.data;
    if (showWorkingDraft && workingDraft.currentData?.content) return workingDraft.currentData.content;
    const titles = artifact?.requirement_titles;
    if (!titles || typeof saved?.data !== "string") return saved?.data;
    return saved?.data.replace(/^## (REQ-\d+) · [^\n]+/gm,
      (heading, key) => titles[key] ? `## ${key} · ${titles[key]}` : heading);
  }, [isRequirements, showWorkingDraft, workingDraft.currentData?.content, saved?.data, artifact?.requirement_titles]);

  const connectedId = useConnectedRun(system.id);
  const reviewable = supportsReviewNotes(view.kind) && !(view.kind === "context_package" && historical);
  const reviewAnswers = useGetReviewAnswersQuery({ systemId: system.id, artifactId }, {
    skip: !artifactId || !reviewable,
    pollingInterval: streamInterval(state.runs.filter(isActiveRun), connectedId, 1800),
    refetchOnMountOrArgChange: true,
  });
  const reviewRevision = artifact?.revision;
  const reviewSources = saved?.sources;
  const reviewGroups = useMemo(() => reviewContent != null && reviewable
    ? applyReviewAnswers(reviewNoteGroups(reviewContent, view.kind, reviewSources), reviewAnswers.currentData ?? [], {
      kind: view.kind, title: view.title, revision: reviewRevision, draft: showWorkingDraft,
    }) : undefined, [reviewable, reviewContent, view.kind, view.title, reviewSources, reviewAnswers.currentData, reviewRevision, showWorkingDraft]);
  const submission = reviewSubmission(review, artifact?.review_incomplete, reviewGroups, reviewAnswers.isSuccess);

  useEffect(() => {
    if (!supportsReviewNotes(view.kind) || !onReviewNotes) return;
    if (view.kind === "context_package" && !reviewGroups?.some((group) => group.notes.length)) {
      onReviewNotes(null);
      return;
    }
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

  const command = async (payload) => {
    if (!editable) return false;
    if (payload.decision === "approve" && approvalIssue) {
      setError(approvalIssue);
      return false;
    }
    setError("");
    setSending(true);
    try {
      const run = await submit({
        systemId: system.id,
        command: payload,
        toastContext: { intentional: true, section: view.title },
        idempotencyKey: await lifecycleSubmissionKey(payload, artifact, state.runs),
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

  const { retryCommand, resumeRequirements } = reviewRecovery({
    artifact, review, view, latest, currentStage: state.current_stage,
  });
  const start = () => command(failedHere && retryCommand ? retryCommand : { action: view.start });

  const startMapping = async (sourceArtifactIds) => {
    const conversationId = state.artifacts.requirement_baseline?.conversation_id;
    if (await command({
      action: view.start,
      source_artifact_ids: sourceArtifactIds,
      ...(conversationId && { conversation_id: conversationId }),
    })) {
      setSending(true);
      try {
        await onRefreshWorkflow?.();
        navigate(`${base}/${view.next}`);
      } catch (refreshError) {
        setError(getErrorMessage(refreshError, "Your source selection was accepted, but its status could not be refreshed. Refresh the page to continue to field mapping."));
      } finally {
        setSending(false);
      }
    }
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

  const openFeedback = (item, readOnly = false, draft = "", feedbackId, conversationId = null, messageId = null) => {
    const link = new URLSearchParams({ version: artifact.revision });
    if (item?.id) link.set(isPrototype ? "screen" : isTestCases ? "case" : isRequirements ? "requirement" : "item", item.id);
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
    revisionMode: item?.revisionMode,
    onView: item?.onView,
    task: item?.task_id ? item : undefined,
    draft,
    feedbackId,
    conversationId,
    messageId,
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
  const requestPrototypeChanges = (screen, revisionMode) => {
    setShowPreview(false);
    openFeedback(screen ? { id: screen.screen_id, name: screen.title, revisionMode } : undefined);
  };

  const changeTargets = useMemo(() => revisionTargets(view.kind, saved?.data), [view.kind, saved?.data]);

  const saveRequirement = async (row, patch) => {
    await editRequirement({ systemId: system.id, artifactId, requirementId: row.id,
      patch: { ...patch, original_title: row.name } }).unwrap();
    toggleWorkingDraft(true);
  };

  const saveCase = (row, patch) => reviseCase({
    systemId: system.id, artifactId, caseId: row.id, patch,
  }).unwrap();

  const submitDraft = async () => {
    setError("");
    try {
      const result = await submitWorkingDraft({ systemId: system.id, artifactId,
        changeIds: workingChanges.map((change) => change.change_id) }).unwrap();
      if (result.renamed?.length) {
        toggleWorkingDraft(false);
        notify({ level: "success", category: "System", title: "Requirement titles saved",
          detail: "No downstream updates needed." });
      }
    } catch (cause) {
      setError(getErrorMessage(cause, "Could not submit the working draft."));
    }
  };

  const openNotes = onOpenReviewNotes && ((group, noteId) => onOpenReviewNotes({ stage: view.stage, artifactId, group, noteId }));
  const reviewNotesSummary = !showLoader && <ReviewNotesSummary groups={reviewGroups} onOpen={openNotes} />;

  const showingCurrent = Boolean(saved && retained?.artifactId === artifactId);
  const requestCurrent = showingCurrent && canRequestChanges ? openFeedback : undefined;
  const feedback = {
    enabled: acceptsFeedback && !showWorkingDraft,
    changeRequests, requestsError, refreshRequests, revision: artifact?.revision,
    screens: saved?.data?.plan?.screens, historical, openFeedback,
  };
  const loadingSection = <ContentLoadingBoundary active className="min-h-80" loader={<ContentLoader title={`Loading ${view.title}…`} />}>
    <ContentLoadingSkeleton />
  </ContentLoadingBoundary>;
  let output;
  if (isHandover) output = <LiveHandover base={base} buildId={build?.artifact_id} approved={approved} />;
  else if (saved?.error) output = <div className="flex min-h-full items-center justify-center px-4 py-6">
    <EmptyState icon={ExclamationTriangleIcon} size="sm" className="w-full max-w-xl" title="Saved results could not be loaded" description={saved.error}
      action={{label:"Retry loading",onClick:retryContent}} />
  </div>;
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
      const draftContent = workingDraft.currentData?.content;
      const Review = isTestCases ? TestCases : BusinessRequirements;
      output = (!isRequirements || saved) && <Review key={artifactId} value={reviewContent ?? data} artifact={artifact}
        caseReviewStatus={isTestCases ? reviewStatus(review, { historical }) : undefined}
        draftValue={draftContent} draftChanges={workingChanges} showChanges={showWorkingDraft}
        linkedId={params.get(isTestCases ? "case" : "requirement")}
        linkedRequirementId={linkedRequirement?.artifactId === artifactId ? linkedRequirement.item.id : undefined}
        reviewAttachments={reviewAttachments.filter((item) => item.artifactId === artifactId && item.revision === artifact.revision)}
        {...reviewTableEdits({ showingCurrent, canEditCases, isRequirements, canEditRequirements, historical,
          busy, approved, currentIndex, stageIndex, pending, changes, saveCase, saveRequirement })}
        caseActionsDisabled={isTestCases && busy}
        onRequestChanges={showWorkingDraft ? undefined : requestCurrent} />;
    } else if (typeof data === "string" && view.stage === "context") {
      output = <ContextReviewDocument key={retained.artifactId} value={data} files={files} onOpenFile={onOpenFile}
        decisions={showingCurrent ? reviewGroups?.[0]?.notes : undefined}
        onOpenDecision={openNotes && ((note) => openNotes(note.answer ? "answered" : note.section, note.id))}
        systemId={system.id} conversationId={retained.artifactId === artifactId ? artifact?.conversation_id : undefined}
        understandingId={state.artifacts.understanding?.artifact_id}
        understandingPath={`${base}/context/understanding`} />;
    } else if (typeof data === "string") {
      output = <section className="card px-6 py-5"><ReviewDocument value={data} /></section>;
    } else if (isMapping) {
      output = <MappingReview key={retained.artifactId} value={data} sources={retained.sources} files={files} />;
    } else if (view.kind === "data_flow_design") {
      if (saved) output = <DataFlowReview key={artifactId} value={data} artifact={artifact} systemId={system.id} artifactId={artifactId} editable={editable && !historical && !olderRevision} />;
    } else if (view.kind === "entity_relationship_design") {
      output = <SavedEntityDiagram key={artifactId} value={data} />;
    } else if (view.kind === "architecture_design") {
      output = <ArchitectureReview key={retained.artifactId} value={data}
        feedback={feedback} current={retained.artifactId === artifactId} />;
    } else if (view.kind === "synthetic_dataset") {
      output = <DatasetReview value={data} entities={retained.entities} onRequest={data.origin === "generated" ? requestCurrent : undefined} />;
    } else if (isPlan) {
      output = <TaskReview tasks={data.plan.tasks} summary={data.plan.summary}
        testDependencies={data.test_dependencies}
        testCasesHref={!historical && state.artifacts.test_case_baseline ? `${base}/cases/cases` : undefined}
        linkedTaskId={linkedTaskId}
        initialTaskId={new URLSearchParams(search).get("task")}
        onEdit={showingCurrent && canEditPlan ? (taskId, patch) => editPlanTask({ systemId: system.id, artifactId, taskId, patch }).unwrap() : undefined}
        editDisabled={busy}
        onRequestChanges={requestCurrent} />;
    } else if (view.kind === "build_candidate") {
      output = !showBuildTasks ? <TaskReview tasks={data.task_results?.length ? data.task_results : data.project?.tasks ?? []} build /> : null;
    } else if (view.kind === "final_test_report") {
      output = <FinalTestReview value={data} />;
    } else {
      output = <section className="card px-6 py-5"><SavedContent value={data} /></section>;
    }
  }

  const retryAllowed = editable && (!technicalBuildPause || mayInspectBuild) && !repositoryNeeded;
  const retryBuildAction = buildRetryButton({
    isBuild, retryAllowed, failedHere, technicalBuildPause, retryCommand, artifact, latest, busy, start,
  });
  const pageActions = (offerConnection || buildingHere ||
          retryBuildAction ||
          (isHandover && approved && build) || latestArtifact) && <>
        {offerConnection && <Link className="btn btn--secondary" to={`${base}/settings#system-settings-repository`}>
          Connect GitHub for build
        </Link>}
        {buildingHere && editable &&
          <button type="button" className="btn btn--secondary" disabled={stoppingBuild} onClick={stop}>
            {stoppingBuild ? "Stopping build…" : "Stop Build"}
          </button>}
        {(!showBuildTasks || buildDetail === "checks") && retryBuildAction}
        {isHandover && approved && build && <a className="btn btn--primary"
          href={`${previewBase}${base}/builds/${build.artifact_id}/handover.zip`}>Download complete ZIP</a>}
        {latestArtifact && <VersionHistory latestArtifact={latestArtifact} selectedVersion={selectedVersion}
          historical={historical} artifact={artifact} versionQuery={versionQuery} activeInView={activeInView}
          isPrototype={isPrototype} designSystemId={["data_source_catalog","data_mapping_feasibility","data_flow_design","entity_relationship_design","architecture_design"].includes(view.kind) ? system.id : null} />}
        </>;

  return (
    <LifecycleActionsContext.Provider value={<>
      {hasPrototypePreview && showPreview && pageActions}
      {view.kind !== "architecture_design" && <ChangeRequestHistory key={artifactId} feedback={feedback} />}
    </>}>
    <section className={`mx-auto flex h-full min-h-0 w-full min-w-0 flex-col overflow-hidden ${view.kind !== "architecture_design" ? "max-w-[1500px]" : ""} ${isDataSources ? "bg-canvas" : "bg-surface"}`}>
        <PageHeader compact localControls actions={hasPrototypePreview && showPreview ? null : pageActions}
          title={view.title}
          subtitle={view.description}
          children={(showFailureBanner || error) && <>
          {waitingForDecision ? <BlockingBuildQuestions systemId={system.id} waitingRun={latest.id} onOpen={onOpenBuildDecisions} /> : showFailureBanner && (
            <div className="mt-2 text-[13px]">
              <p role={technicalBuildPause ? "status" : "alert"} className={technicalBuildPause ? "text-ink" : "text-danger-700"}>
                {sourceFailure || (retryCaseRevision ? `The revision couldn’t be validated. Version ${artifact.revision} is still available.`
                  : buildNeedsDecision ? <>A project decision is needed. <button type="button" className="link" onClick={onOpenBuildDecisions}>View question</button></>
                  : isPrototype ? latest.current_message ?? latest.message ?? "Preview generation stopped. Retry from the saved inputs."
                  : isBuild ? buildStopMessage
                    : latest?.current_message ?? latest?.message ?? "AIAE could not complete this section. Please try again. Your submitted documents and saved work have been retained.")}
              </p>
              {sourceFailure && <Link className="btn btn--secondary mr-2 mt-3" to={`${base}/context/inputs`}>Review Inputs</Link>}
              {previewFailureReference && <p className="hint mt-1">{previewFailureReference}</p>}
              {!isDataSources && !isBuild && retryCommand && !repositoryNeeded && editable && <button type="button"
                className="btn btn--secondary mt-3" onClick={start}>Retry</button>}
              {isMapping && !artifact && <Link className="btn btn--secondary mt-3" to={`${base}/data/sources`}>Review source selection</Link>}
            </div>
          )}
          {error && <p className="mt-2 text-[13px]" role="status">{error}</p>}
          </>}
        />

      {reviewNotesSummary}

      <div data-lifecycle-scroll={isDataSources ? undefined : ""} className={isDataSources
        ? "flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden"
        : `min-h-0 min-w-0 flex-1 overflow-y-auto ${hasPrototypePreview
          ? "flex flex-col"
          : `px-5 py-5 sm:px-8 sm:pb-6 ${fitDiagram || (isBuild && ["activity", "checks"].includes(buildDetail)) ? "flex flex-col gap-5" : "space-y-5"}`}`}>

      {isTestCases && artifact?.test_coverage && <TestCoverageNotice coverage={artifact.test_coverage} />}
      {isRequirements && !historical && (workingChanges.length > 0 || showWorkingDraft) && !loadingDraft && (
        <RequirementWorkingDraft revision={artifact?.revision} changes={workingChanges} showing={showWorkingDraft}
          onToggle={() => toggleWorkingDraft(!showWorkingDraft)} />
      )}
      {isRequirements && workingDraft.isError && <p role="alert" className="hint">
        Could not load the working draft. <button type="button" className="link" onClick={workingDraft.refetch}>Retry</button>
      </p>}

      {repositoryNeeded && editable && (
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
            <button type="button" className="btn btn--secondary btn--sm ml-auto"
              disabled={retryingPendingBuild.isLoading || sending}
              onClick={async () => {
                setError("");
                try {
                  const res = await retryPendingBuild(system.id).unwrap();
                  setError(res?.queued ? "Build queued." : res?.github_enabled === false
                    ? "GitHub is still disabled in server configuration."
                    : res?.repository_connected === false
                      ? "Connect a GitHub repository to queue pending build tasks."
                      : "Build tasks are already queued or up to date.");
                } catch (err) {
                  setError(getErrorMessage(err, "Could not recheck GitHub and queue build tasks."));
                }
              }}>
              {retryingPendingBuild.isLoading ? "Checking…" : "Retry"}
            </button>
          </div>
        </section>
      )}
      {!repositoryNeeded && isBuild && !historical && editable && !artifact && !workingHere && !failedHere && !showBuildTasks &&
        isApproved(state.artifacts.implementation_plan) && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-ctl border border-line bg-surface px-4 py-3">
            <p className="hint">Implementation plan is approved, but no build tasks are queued yet. Recheck GitHub availability to queue pending tasks.</p>
            <button type="button" className="btn btn--secondary btn--sm"
              disabled={retryingPendingBuild.isLoading || sending}
              onClick={async () => {
                setError("");
                try {
                  const res = await retryPendingBuild(system.id).unwrap();
                  setError(res?.queued ? "Build queued." : res?.github_enabled === false
                    ? "GitHub is still disabled in server configuration."
                    : "No eligible pending build tasks were queued.");
                } catch (err) {
                  setError(getErrorMessage(err, "Could not recheck GitHub and queue build tasks."));
                }
              }}>
              {retryingPendingBuild.isLoading ? "Checking…" : "Retry"}
            </button>
          </div>
        )}
      {isDataSources && <SourceSelection key={system.workingVersionId} system={system} files={sourceFiles}
        loading={filesLoading} initialIds={sourceInitialIds} historical={historical}
        canUpload={!historical && canEditSection(system, user, "context_package")}
        editable={sourceEditable} busy={sending} onOpenFile={onOpenFile} onStartMapping={startMapping}
        mappingUrl={canOpenMapping ? `${base}/${view.next}` : null} />}
      {historical && !artifact && !versionQuery.isFetching && <div className="flex min-h-full items-center justify-center px-4 py-6">
        <EmptyState icon={ClockIcon} size="sm" className="w-full max-w-xl" title="This section version is unavailable" description="Select another section version from the version history above." />
      </div>}
      {centeredFailure && <div className="flex min-h-full items-center justify-center px-4 py-6">
        <EmptyState icon={ExclamationTriangleIcon} size="sm" className="w-full max-w-xl"
          title={`${view.title} could not be completed`}
          description={sourceFailure || (mappingRepair ? "Field Mapping stopped during an ER diagram correction. Retry to resume from the saved workflow."
            : isPrototype ? <>{latest?.current_message ?? latest?.message ?? "Preview generation stopped."}
            <span className="mt-1 block">{previewFailureReference}</span></>
            : latest?.current_message ?? latest?.message ?? "AIAE could not complete this section. Please try again. Your submitted documents and saved work have been retained.")}
          action={(sourceFailure || retryAllowed && retryCommand) && <div className="flex flex-wrap justify-center gap-2">
            {sourceFailure && <Link className="btn btn--secondary" to={`${base}/context/inputs`}>Review Inputs</Link>}
            {retryAllowed && retryCommand &&
              <button type="button" className="btn btn--primary" disabled={busy} onClick={start}>Retry</button>}
          </div>} />
      </div>}
      {!isDataSources && !isHandover && !historical && !artifact && !workingHere && !failedHere && !repositoryNeeded && !showBuildTasks &&
        <PendingSection view={view} base={base} editable={editable} stage={currentIndex - stageIndex}
          mapping={state.artifacts.data_mapping_feasibility} repair={mappingRepair ? latest : null} />}
      {showLoader && !output && <div role="status"><p className="sr-only">{loaderTitle}</p><ContentLoadingSkeleton /></div>}
      {isBuild && (showBuildTasks || artifact) ? <>
        <BuildViewTabs idPrefix={buildTabsId} view={buildDetail} onChange={changeBuildTab} showActivity={showBuildTasks} />
        {buildingHere && generationMessage && <p role="status" className="shrink-0 text-ui text-ink-2">{generationMessage}</p>}
        <div id={`${buildTabsId}-panel-${buildDetail}`} role="tabpanel" aria-labelledby={`${buildTabsId}-tab-${buildDetail}`}
          tabIndex={-1} className={`min-w-0 ${["activity", "checks"].includes(buildDetail) ? "flex min-h-0 flex-1 flex-col" : ""}`}>
          <Suspense fallback={loadingSection}>
            {buildDetail === "checks" ? <div className="flex min-h-0 flex-1 flex-col">
              <BuildValidationResults key={artifactId ?? "pending"} systemId={system.id} value={saved?.data} loading={Boolean(artifact && !saved)}
                error={saved?.error} historical={historical} revision={artifact?.revision} runId={state.runs.find(isBuildExecution)?.id} running={workingHere} />
            </div> : showBuildTasks ? <LiveBuildTasks systemId={system.id} run={state.runs.find(isBuildExecution)} candidate={saved?.data}
              repositoryAccess={canConnectRepository && repository?.connected}
              showActivity={buildDetail === "activity"} failureMessage={buildFailureMessage}
              mayInspectBuild={mayInspectBuild} retryAction={retryBuildAction} onViewChange={changeBuildTab} /> : output}
          </Suspense>
        </div>
      </> : <Suspense key={view.kind} fallback={loadingSection}>{output}</Suspense>}

      </div>

      {showWorkingDraft && workingChanges.length > 0 && <footer className="shrink-0 z-10 flex flex-wrap items-center justify-between gap-3 rounded-b-card border-t border-line bg-surface px-4 py-3">
        <p className="hint">{titleOnly && !changes ? "Save the updated titles in this version. No downstream updates needed."
          : `Submit these changes together as Version ${artifact.revision + 1}.`}</p>
        {canEditRequirements && <button type="button" className="btn btn--primary" disabled={busy || submittingDraft.isLoading}
          onClick={submitDraft}>{busy || submittingDraft.isLoading ? "Submitting…" : titleOnly && !changes ? "Save titles" : "Submit for review"}</button>}
      </footer>}
      {artifact && !isDataSources && !showWorkingDraft && (artifact.approvals.length > 0 || view.next || isHandover) && (
        <footer className="shrink-0 z-10 rounded-b-card border-t border-line bg-surface px-4 py-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
              <StatusIndicator {...reviewStatus(review, {
                historical, isBuild, isApplicationTesting, checkStatus: saved?.data?.status, submission,
              })} />
              {review.testBlocker && !changes && <p className="hint">{review.testBlocker} Use Request changes to revise the test cases.</p>}
              {waitingOn && (
                <p className="hint">One approval required · {waitingOn}</p>
              )}
              {isPlan && reviewIsCurrent && <p className="hint">Code build opens after plan approval.</p>}
              {!isHandover && decisions.length === 1 && !reviewWaived && <p className="hint">{decisionAuthor(decisions[0])}</p>}
            </div>
            {!historical && <div className="ml-auto flex min-w-0 max-w-full flex-wrap justify-end gap-x-2 gap-y-1 max-sm:[&>.btn]:px-2">
              {canRequestChanges && <ReviewChangeAction prototype={isPrototype} expanded={showPreview}
                screen={reviewScreen} screens={prototypeScreens} onPrototype={requestPrototypeChanges} targets={changeTargets} onRequest={openFeedback} />}
              {canRequestChanges && submission && !prerequisite && <button type="button" className="btn btn--primary" disabled={busy}
                onClick={() => command({
                  ...decisionPayload("request_changes"),
                  revise_after_request: true,
                  comment: submission.comment,
                })}>{submission.label}</button>}
              {prerequisite && <Link className="btn btn--primary" to={`${base}/${prerequisite.path}`}>{prerequisite.label}</Link>}
              {canApprove && !changes && <ApprovalAction artifact={artifact} kind={view.kind} systemId={system.id}
                document={saved} loading={documentLoading} reviewAnswers={reviewAnswers} busy={busy} onApprove={() => command(decisionPayload("approve"))}
                recheckAllowed={canRequestChanges} onRecheck={() => command({
                  ...decisionPayload("request_changes"), revise_after_request: true,
                  comment: "Apply the recorded answers to the outstanding Architecture inputs. Keep decisions already covered by the saved design, close the resolved questions, and produce a revised Architecture version for review. Keep any genuinely unresolved decisions explicit.",
                })}>
                {view.kind === "context_package" ? "Approve Context package" : hasPriorApproval ? "Continue with existing approval" : "Approve"}
              </ApprovalAction>}
              {editable && changes && view.action && !isHandover && (
                <button type="button" className="btn btn--secondary" onClick={() => openFeedback(undefined, true)}>View change request</button>
              )}
              {editable && changes && !review.earlierDataReview && !retryBuildAction && (!isRequirements || resumeRequirements) && view.action && view.action !== "final_tests" && artifact.conversation_id && (
                <button type="button" className="btn btn--primary" disabled={busy} onClick={() => command(revisionCommand)}>{retryCaseRevision ? "Retry revision" : "Generate revision"}</button>
              )}
              {view.action === "final_tests" && (changes || (!approved && artifact.approvals.length === 0)) && (
                <button type="button" className="btn btn--primary" disabled={busy || !editable} onClick={start}>Rerun final tests</button>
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

function ChangeRequestHistory({ feedback }) {
  const [open, setOpen] = useState(false);
  const count = feedback.changeRequests.length;
  if (!feedback.enabled || (!count && !feedback.requestsError)) return null;
  return <>
    <button type="button" className="btn btn--secondary btn--sm shrink-0" aria-haspopup="dialog"
      aria-label="Change requests" aria-expanded={open} onClick={() => setOpen(true)}>
      <ChatBubbleLeftRightIcon className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
      Change requests{count > 0 && <> <span className="tabular-nums">({count})</span></>}
    </button>
    {open && <Drawer title="Change requests" onClose={() => setOpen(false)}>
      <ChangeRequests {...feedback} inDrawer />
    </Drawer>}
  </>;
}

function reviewTableEdits({ showingCurrent, canEditCases, isRequirements, canEditRequirements,
  historical, busy, approved, currentIndex, stageIndex, pending, changes, saveCase, saveRequirement }) {
  if (!showingCurrent) return {};
  if (canEditCases) return { onEdit: saveCase, onDelete: saveCase };
  const canEdit = isRequirements && !historical && !approved && canEditRequirements && !busy &&
    (currentIndex === stageIndex && (pending.length > 0 || changes));
  return canEdit ? { onEdit: saveRequirement } : {};
}

function ReviewChangeAction({ prototype, expanded, screen, screens, onPrototype, targets, onRequest }) {
  if (prototype) return expanded ? null : <PrototypeFeedbackActions screen={screen} screens={screens} onRequest={onPrototype} placement="top" />;
  if (!targets.length) return <RequestChangesButton onClick={() => onRequest()} />;
  return <div className="flex items-center gap-1">
    <RequestChangesButton onClick={() => onRequest()} />
    <Dropdown iconOnly label="Choose item to change" ariaLabel="Choose item to change" icon={() => <ChevronDownIcon className="h-4 w-4" aria-hidden="true" />}
      placement="top" align="end" width={320} className="btn--secondary" searchable={targets.length > 8} searchPlaceholder="Find an item"
      items={targets.map((target) => ({ id: target.id, label: target.name || target.id,
        detail: target.name ? target.id : undefined, onSelect: () => onRequest(target) }))} />
  </div>;
}

function ArchitectureReview({ value, feedback, current }) {
  const [open, setOpen] = useState(false);
  const available = current && feedback.enabled;
  const count = available ? feedback.changeRequests.length : 0;
  return <>
    <ArchitectureDiagram value={value} changeRequestCount={count} onOpenChangeRequests={() => setOpen(true)} />
    {available && feedback.requestsError && !count && <p className="hint" role="alert">
      Could not load saved requests. <button type="button" className="link" onClick={feedback.refreshRequests}>Retry</button>
    </p>}
    {open && count > 0 && <Drawer title="Change requests" onClose={() => setOpen(false)}>
      <ChangeRequests {...feedback} inDrawer />
    </Drawer>}
  </>;
}

function ChangeRequests({ enabled, changeRequests, requestsError, refreshRequests, revision, screens, historical, openFeedback, inDrawer = false }) {
  if (!enabled || (!changeRequests.length && !requestsError)) return null;
  return (
    <section className={inDrawer ? "" : "card px-5 py-4"}>
      {!inDrawer && <h3 className="type-section-title">Change requests</h3>}
      <p className="hint mt-1">Feedback on Version {revision}</p>
      {requestsError && <p className="hint mt-2" role="alert">
        Could not load saved requests. <button type="button" className="link" onClick={refreshRequests}>Retry</button>
      </p>}
      <ul className="mt-2 divide-y divide-line">
        {changeRequests.map((item) => {
          const itemId = item.revision_scope?.target_id ?? item.comment.match(/^(REQ-\d+|TC-\d+|SCR-\d+) · /)?.[1];
          const screen = screens?.find((entry) => entry.screen_id === itemId);
          return <li key={item.id} className="py-3">
            <p className="whitespace-pre-wrap break-words text-sm leading-6 text-ink">{item.comment}</p>
            <p className="hint mt-1">{new Date(item.created_at).toLocaleString(undefined, {
              dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata",
            })}</p>
            {!historical && <button type="button" className="link mt-1 text-sm"
              onClick={() => openFeedback(itemId ? { id: itemId, name: screen?.title, revisionMode: item.revision_scope?.revision_mode } : undefined, false, "", item.id, item.conversation_id, item.message_id)}>
              Open change request
            </button>}
          </li>;
        })}
      </ul>
    </section>
  );
}
