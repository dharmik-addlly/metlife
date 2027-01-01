import { runInterval } from "../System/Lifecycle/Shared/state/streamHealth.js";
import useConnectedRun from "../System/Lifecycle/Shared/state/useConnectedRun.js";
import { useSelector } from "react-redux";
import { canEditSection } from "../System/Lifecycle/Shared/state/reviewAuthority.js";
import { RunProgressPanel } from "../../util/ContentLoader";
import useRunProgress from "../System/Lifecycle/Shared/state/useRunProgress.js";
import { currentRunSteps, sourceEvidenceFailure } from "../System/Lifecycle/Shared/state/runProgress.js";
import { selectAuthUser } from "../../features/auth/authSlice";
import { projectSearchEntries } from "../../util/projectSearch";
import { attachChangeRequest, combineChangeRequests, removeChangeRequest } from "../../util/reviewWorkspace";
import { showDockPane } from "../../util/dockedPanels";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Navigate, useLocation, useNavigate, useParams } from "react-router-dom";
import TopNav from "./TopNav";
import SystemHeader from "./SystemHeader";
import { TabHeaderContext } from "./TabHeaderContext";
import SystemSidebar from "./SystemSidebar";
import { SidebarToggle } from "./Sidebar";
import ClarificationQuestions from "../System/Lifecycle/Requirements/ClarificationQuestions.jsx";
import ProjectInputs from "../System/Lifecycle/Requirements/Inputs.jsx";
import { contextReviewState } from "../System/Lifecycle/Requirements/contextReviewState.js";
import LifecycleStage from "../System/Lifecycle/Shared/LifecycleStage.jsx";
import { backendStages, isActiveRun, isApproved, isBuildExecution, lifecycleNavigation, openLifecycleModules, lifecycleViews, moduleBackendStages, needsContextAnswers, nextConversationStep, runStageTitle, withDesignProgress, workingRoute } from "../System/Lifecycle/Shared/stages.js";
import { useCancelAgentRunMutation, useGetBuildTaskActivityQuery } from "../System/Lifecycle/Shared/state/contextApi.js";
import useLifecycle from "../System/Lifecycle/Shared/state/useLifecycle.js";
import { lifecycleProgress } from "../System/Lifecycle/Shared/lifecycleProgress.js";
import SystemOverview from "../System/SystemOverview";
import SystemSettings from "../System/projectSettings/SystemSettings.jsx";
import FilesPanel from "../System/Files/FilesPanel.jsx";
import FilePreview from "../System/Files/FilePreview.jsx";
import ConversationPanel from "../System/conversation/ConversationPanel.jsx";
import ConversationHistory from "../System/conversation/ConversationHistory.jsx";
import { liveBuildOutput } from "../System/Lifecycle/Build/buildPresentation.js";

import PageLoader from "../../util/PageLoader";
import { finishContextView, reopenClarification } from "../System/Lifecycle/Requirements/contextProgress.js";
import {
  ClockIcon,
  Cog6ToothIcon,
  FolderOpenIcon,
  HomeIcon,
  ShareIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import { useSystem, useWorkspaceInfo } from "../../features/systems/useSystems";
import { useGetArtifactsQuery } from "../../features/systems/systemsApi";
import { mapSourceFile } from "../../features/systems/systemMappers";
import { lifecycleModules, lifecycleSections, sectionForModule } from "../System/Lifecycle/navigation.js";
import { isUsable } from "../../util/intake";

const COLLAPSE_KEY = "aiae-system-sidebar-collapsed";
const ICON = { strokeWidth: 1.75 };

const readCollapsed = () => {
  try {
    return localStorage.getItem(COLLAPSE_KEY) !== "0";
  } catch {
    return false;
  }
};

export default function SystemLayout() {
  const { systemId, moduleId, viewId } = useParams();
  const workspace = useWorkspaceInfo();
  const selected = workspace.raw?.role_screens?.[workspace.currentUserRole];
  const visible = (path) => {
    const screen = path === "context/understanding" ? "context/package" : path;
    return !selected || selected.includes(screen);
  };
  const route = `${moduleId}/${viewId}`;
  if (moduleId && lifecycleModules.some((item) => item.id === moduleId) && !visible(route)) {
    return <Navigate to={`/systems/${systemId}`} replace />;
  }
  return <SystemLayoutContent key={systemId} visible={visible} />;
}

function visibleNavigation(navigation, visible) {
  return navigation.map((section) => ({
    ...section, steps: section.steps.filter(({ path }) => visible(path)),
  })).filter((section) => section.steps.length > 0);
}

function contextRedirect(state, route, viewingSavedVersion) {
  if (route === "context/package" && !viewingSavedVersion && needsContextAnswers(state)) {
    return "context/clarification";
  }
  if (route === "context/understanding" && state && !state.artifacts.understanding) return "context/package";
  return null;
}

function legacyRoute(moduleId, viewId, search) {
  if (moduleId === "planning") return "plan/plan";
  if (moduleId === "prototype") return "interactive-prototype/prototype";
  if (moduleId === "test" && !["final", "handover"].includes(viewId)) return "test/final" + search;
  if (moduleId === "build" && viewId !== "tasks") return "build/tasks";
  if (moduleId === "plan" && viewId === "tests") return "cases/cases";
  if (moduleId === "data" && viewId === "cases") return "cases/cases" + search;
  if (moduleId === "data" && viewId === "synthetic") return "synthetic-data/data";
  return null;
}

function useProjectDocuments(systemId, liveState, contextDraft) {
  const { currentData: artifacts, isLoading: filesLoading, isError: filesError, refetch: refetchFiles } =
    useGetArtifactsQuery({ systemId }, { skip: !systemId });
  const removalRun = liveState?.runs.find((run) => run.removes_artifact_id);
  useEffect(() => {
    if (removalRun?.id) void refetchFiles();
  }, [removalRun?.id, removalRun?.status, contextDraft?.artifact_id, liveState?.current_stage, refetchFiles]);
  const inputFiles = useMemo(
    () => (artifacts?.items ?? [])
      .filter((artifact) => artifact.kind === "source_document")
      .map(mapSourceFile),
    [artifacts],
  );
  return { inputFiles, filesLoading, filesError, refetchFiles };
}

function SourcePreview({ panel, files, editable, versionId, setPanel }) {
  const file = files.find((item) => item.id === panel.file.id) ?? panel.file;
  const back = panel.returnTo === undefined ? () => setPanel({ kind: "files" }) : undefined;
  const canDelete = editable && (!file.versionId || file.versionId === versionId);
  return <FilePreview key={file.id} file={file} onDelete={canDelete ? back : undefined}
    onClose={() => setPanel(panel.returnTo ?? null)} onBack={back} />;
}

function SystemLayoutContent({ visible }) {
  const { systemId, moduleId, viewId } = useParams();
  const principal = useSelector(selectAuthUser);
  const { system: apiSystem, isLoading: systemLoading } = useSystem(systemId);
  const workflow = useLifecycle(systemId, apiSystem?.status);
  const activeWorkflow = workflow.currentData?.runs.find((run) => run.action !== "chat" && isActiveRun(run));
  const { steps: progressEvents, terminal } = useRunProgress(systemId, activeWorkflow);
  const liveState = useMemo(() => withDesignProgress(workflow.currentData, activeWorkflow, progressEvents),
    [workflow.currentData, activeWorkflow, progressEvents]);
  const connectedId = useConnectedRun(systemId);
  const [cancelWorkflow, cancelState] = useCancelAgentRunMutation();
  const [stopError, setStopError] = useState("");
  const workingPath = workingRoute(liveState);
  const latestBuildRun = liveState?.runs.find(isBuildExecution);
  const buildReached = Boolean(liveState && backendStages.indexOf(liveState.current_stage) >= backendStages.indexOf("build"));
  const taskActivity = useGetBuildTaskActivityQuery(systemId, {
    skip: !systemId || !buildReached,
    pollingInterval: latestBuildRun && isActiveRun(latestBuildRun) ? runInterval(connectedId, latestBuildRun, 2500) : 0,
    skipPollingIfUnfocused: true,
    refetchOnFocus: true,
    refetchOnReconnect: true,
    refetchOnMountOrArgChange: true,
  });
  const { refetch: refetchBuildActivity } = taskActivity;
  useEffect(() => {
    if (buildReached && latestBuildRun?.id) void refetchBuildActivity();
  }, [buildReached, latestBuildRun?.id, latestBuildRun?.status, refetchBuildActivity]);
  const buildAwaitingApproval = liveState?.current_stage === "build" && !isApproved(liveState?.artifacts.build_candidate);
  const contextReview = contextReviewState(liveState);
  const contextDraft = liveState?.artifacts.context_package ?? liveState?.artifacts.understanding;
  const canEditContextAnswers = liveState?.current_stage === "context" &&
    liveState.artifacts.context_package?.approvals?.some((approval) => approval.status === "pending");
  const pendingAnswerEdit = canEditContextAnswers && liveState.runs.find((run) =>
    run.replaces_package_id === contextDraft?.artifact_id && run.action === "submit_answers");
  const latestContextRun = liveState?.runs.find((run) =>
    (["start_context", "submit_answers", "refresh_context", "revise_context_package"].includes(run.action) && !run.deferred) ||
    (run.action === "retry_current_step" && (["intake", "context", "clarification", "context_package"].includes(run.current_stage) ||
      (pendingAnswerEdit && run.conversation_id === contextDraft.conversation_id))));
  const contextFailure = ["failed", "cancelled"].includes(latestContextRun?.status)
    ? sourceEvidenceFailure(latestContextRun) || latestContextRun.message || "Context processing stopped before completion."
    : null;
  const contextRun = latestContextRun && isActiveRun(latestContextRun) ? latestContextRun : null;
  const { inputFiles, filesLoading, filesError, refetchFiles } = useProjectDocuments(systemId, liveState, contextDraft);
  const navigate = useNavigate();
  const { search } = useLocation();
  const [navOpen, setNavOpen] = useState(false);
  const [navRoute, setNavRoute] = useState(null);
  const currentRoute = `${moduleId}/${viewId}`;
  const viewingSavedVersion = Boolean(new URLSearchParams(search).get("version"));
  const onRunPage = Boolean(activeWorkflow && currentRoute === workingPath && workingPath !== "build/tasks" && !viewingSavedVersion && !workflow.isError);
  const handingOff = terminal?.status === "waiting" || terminal?.status === "completed";
  const showRunProgress = onRunPage && !handingOff;
  const drawerOpen = navOpen && navRoute === currentRoute;
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [panel, setPanel] = useState(() => new URLSearchParams(search).get("conversation") === "build" ? { kind: "chat", stage: "build" } : null);
  const projectKey = apiSystem ? `${apiSystem.id}:${apiSystem.workingVersionId}` : "";
  const prevStageRef = useRef({ project: projectKey, stage: liveState?.current_stage });
  useEffect(() => {
    const current = liveState?.current_stage;
    const previous = prevStageRef.current;
    if (projectKey && previous.project === projectKey && previous.stage && current && previous.stage !== current) {
      setPanel((existing) => (existing?.kind === "chat" && !existing.conversationId ? null : existing));
    }
    prevStageRef.current = { project: projectKey, stage: current };
  }, [liveState?.current_stage, projectKey]);
  const [conversationLink, setConversationLink] = useState(search);
  if (conversationLink !== search) {
    setConversationLink(search);
    if (new URLSearchParams(search).get("conversation") === "build") {
      setPanel({ kind: "chat", stage: "build" });
    }
  }
  const [reviewNotesSource, setReviewNotesSource] = useState(null);
  const [tabHeaderTarget, setTabHeaderTarget] = useState(null);
  const [tabControlsTarget, setTabControlsTarget] = useState(null);
  const [sectionInfoTarget, setSectionInfoTarget] = useState(null);
  const activePageTitle = lifecycleViews[currentRoute]?.title;
  const tabHeaderTargets = useMemo(() => ({ helper: tabHeaderTarget, controls: tabControlsTarget,
    info: sectionInfoTarget, title: activePageTitle,
  }), [tabHeaderTarget, tabControlsTarget, sectionInfoTarget, activePageTitle]);
  const closeNav = useCallback(() => setNavOpen(false), []);

  const openNav = () => {
    setNavRoute(currentRoute);
    setNavOpen(true);
  };

  const toggleCollapsed = useCallback(() => {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        localStorage.setItem(COLLAPSE_KEY, next ? "1" : "0");
      } catch {
        /* storage unavailable — the choice just won't persist */
      }
      return next;
    });
  }, []);

  useEffect(() => {
    if (!drawerOpen) return;
    const onKey = (e) => e.key === "Escape" && closeNav();
    // The drawer only exists below a desktop. Widening the window while it is
    // open has to close it, or the page stays locked with no drawer in sight.
    const wide = window.matchMedia("(min-width: 1024px)");
    const onWide = (e) => e.matches && closeNav();
    window.addEventListener("keydown", onKey);
    wide.addEventListener("change", onWide);
    return () => {
      window.removeEventListener("keydown", onKey);
      wide.removeEventListener("change", onWide);
    };
  }, [drawerOpen, closeNav]);

  useEffect(() => {
    document.body.style.overflow = drawerOpen ? "hidden" : "";

    return () => {
      document.body.style.overflow = "";
    };
  }, [drawerOpen]);


  const rail = collapsed && !drawerOpen;

  const system = apiSystem;
  if (systemLoading) return <PageLoader fullscreen />;
  if (!system) return <Navigate to="/systems" replace />;
  const onSettings = moduleId === "settings";
  const contextPath = contextRedirect(liveState, currentRoute, viewingSavedVersion);
  if (contextPath) return <Navigate to={`/systems/${system.id}/${contextPath}`} replace />;
  const liveView = lifecycleViews[`${moduleId}/${viewId}`];
  const module = onSettings
    ? null
    : lifecycleModules.find((item) => item.id === moduleId);

  const hasView = module?.views.some((view) => view.id === viewId);
  const onInputs = moduleId === "context" && viewId === "inputs";
  const workingInputs = inputFiles.filter((file) => !file.versionId || file.versionId === system.workingVersionId);
  const intakeReady = workingInputs.some(isUsable);
  const analysisStarted = (liveState?.current_stage ?? system.currentStage) !== "intake" || Boolean(latestContextRun);

  const { doneViewsByModule, moduleProgressById } = lifecycleProgress(liveState, {
    inputsComplete: intakeReady || analysisStarted,
    contextDraft: !needsContextAnswers(liveState) && contextDraft,
    startingDesign: activeWorkflow?.action === "start_data_design",
    buildTasks: buildReached ? taskActivity.currentData?.tasks : undefined,
  });

  const openModuleIds = openLifecycleModules(moduleProgressById, buildAwaitingApproval);

  const firstOpenModule =
    lifecycleModules.find(
      (item) => openModuleIds[item.id] !== undefined,
    ) ?? lifecycleModules[0];
  const canInteract = (kind) => canEditSection(system, principal, kind);
  const progress = lifecycleNavigation({ state: liveState,
    openModuleIds, doneViews: doneViewsByModule, route: currentRoute, search, intakeReady, analysisStarted, canInteract,
    showWorking: !terminal });
  const overallPercent = Math.round(progress.reduce((sum, section) => sum + section.percent, 0) / progress.length);
  const completedStages = progress.filter((section) => section.percent === 100).length;
  const navigation = visibleNavigation(progress, visible);

  const steps = navigation.flatMap((section) => section.steps);
  const routeAccess = steps.find((step) => step.path === currentRoute);
  if (liveState && routeAccess && !routeAccess.open) {
    const available = steps.find((step) => step.open);
    return <Navigate to={available ? `/systems/${system.id}/${available.href}` : `/systems/${system.id}`} replace />;
  }

  const redirect = legacyRoute(moduleId, viewId, search);
  if (redirect) return <Navigate to={`/systems/${system.id}/${redirect}`} replace />;

  if (
    moduleId &&
    !onSettings &&
    moduleId !== "azure" &&
    liveState &&
    currentRoute !== workingPath &&
    (!hasView || (openModuleIds[module?.id] === undefined && !(lifecycleViews[currentRoute] && (
      liveState.artifacts[lifecycleViews[currentRoute].kind] ||
      (panel?.kind === "chat" && liveState.artifacts.context_package?.based_on_artifact_id)
    ))))
  ) {
    const fallback = firstOpenModule;

    return (
      <Navigate
        to={`/systems/${system.id}/${fallback.id}/${fallback.views[0].id}`}
        replace
      />
    );
  }

  const conversationStage = liveState?.current_stage ?? system.currentStage;
  const conversationModule = lifecycleModules.find(
    (item) => moduleBackendStages[item.id] === conversationStage,
  ) ?? lifecycleModules.find((item) => item.id === system.currentModule) ?? module ?? firstOpenModule;
  const panelStage = panel?.stage ?? moduleBackendStages[module?.id] ?? moduleBackendStages[conversationModule.id];
  const panelModule = lifecycleModules.find((item) => moduleBackendStages[item.id] === panelStage) ?? conversationModule;
  const panelSection = sectionForModule(panelModule.id);
  const panelStageIndex = lifecycleSections.indexOf(panelSection) + 1;

  const panelStageOpen = openModuleIds[panelModule.id] !== undefined;
  const attachedKind = panel?.request?.kind;
  const questionPath = attachedKind && Object.entries(lifecycleViews)
    .find(([, view]) => view.kind === attachedKind)?.[0];
  const linkedPath = questionPath ?? (panelStageOpen
    ? (module?.id === panelModule.id && hasView
      ? currentRoute
      : nextConversationStep(liveState, panelModule.id)?.path ?? `${panelModule.id}/${panelModule.views[0].id}`)
    : null);
  const linkedView = linkedPath && lifecycleViews[linkedPath];
  const linkedArtifact = linkedView && liveState?.artifacts[linkedView.kind];
  const linkedContext = {
    kind: linkedView?.kind,
    title: linkedView?.title ?? panelModule.views.find((view) => `${panelModule.id}/${view.id}` === linkedPath)?.label ?? panelModule.label,
    href: linkedPath ? `/systems/${system.id}/${linkedPath}` : undefined,
    revision: linkedArtifact?.revision,
  };

  const openChangeRequest = (request, conversationId) => {
    const resolvedConversationId = conversationId ?? request?.conversationId;
    const answerTarget = request?.messageId ? { id: request.messageId } : undefined;
    setPanel((current) => ({ ...attachChangeRequest(current, request), reviewNotesTarget: undefined,
      ...(resolvedConversationId ? { conversationId: resolvedConversationId } : {}),
      ...(answerTarget ? { answerTarget } : {}) }));
    showDockPane("chat");
  };

  const stageOptions = lifecycleModules.filter((item) =>
    item.views.some((view) => visible(`${item.id}/${view.id}`))).map((item) => ({
    key: moduleBackendStages[item.id],
    label: item.id === "requirements" ? "Business requirements" : item.id === "test" ? "Handover" : item.label,
  }));
  const deliverableLinks = Object.entries(lifecycleViews).flatMap(([path, view]) => {
    const artifact = liveState?.artifacts[view.kind];
    return visible(path) && artifact && (view.action || view.kind === "data_source_catalog") ? [{
      id: artifact.artifact_id,
      href: `/systems/${system.id}/${path}`,
      name: `${view.title} · Version ${artifact.revision}`,
    }] : [];
  });
  const openHistoricalRequest = (entry) => {
    const match = Object.entries(lifecycleViews).find(([, view]) => view.kind === entry.kind && view.action);
    if (!match) return;
    const [path, view] = match;
    const params = new URLSearchParams({ version: entry.revision });
    const itemId = entry.comment.match(/^(REQ-\d+|TC-\d+) · /)?.[1];
    if (itemId) params.set(entry.kind === "test_case_baseline" ? "case" : "requirement", itemId);
    openChangeRequest({
      artifactId: entry.artifact_id,
      revision: entry.revision,
      kind: entry.kind,
      stage: entry.stage_key,
      title: view.title,
      item: entry.kind === "test_case_baseline" && itemId ? { id: itemId } : undefined,
      href: `/systems/${system.id}/${path}?${params}`,
      readOnly: true,
      comments: [entry],
      conversationId: entry.conversation_id,
      messageId: entry.message_id,
    }, entry.conversation_id);
  };

  const openRepositorySection = () => navigate(`/systems/${system.id}/settings#system-settings-repository`);

  const moreItems = [
    {
      id: "home",
      label: "Progress so far",
      icon: HomeIcon,
      onSelect: () => navigate(`/systems/${system.id}`),
    },
    {
      id: "settings",
      label: "Project settings",
      icon: Cog6ToothIcon,
      onSelect: () => navigate(`/systems/${system.id}/settings`),
    },
    {
      id: "repository",
      label: "Code repository",
      icon: ShareIcon,
      onSelect: openRepositorySection,
    },
    { id: "gap", divider: true },
    {
      id: "files",
      label: "Show files",
      icon: FolderOpenIcon,
      onSelect: () => setPanel({ kind: "files" }),
    },
    {
      id: "history",
      label: "Conversation history",
      icon: ClockIcon,
      onSelect: () => setPanel({ kind: "history" }),
    },
  ];

  const isLifecyclePage = Boolean(onInputs || liveView || (module?.id === "context" && viewId === "clarification"));
  const fillsViewport = isLifecyclePage || onSettings || !moduleId;

  const body =
    onInputs ? (
      <ProjectInputs key={`${system.id}:${system.workingVersionId ?? ""}`} system={system} readOnly={!canInteract("context_package")} uploadBlocked={Boolean(activeWorkflow)} files={workingInputs} loading={filesLoading} error={filesError} onRetry={refetchFiles}
        canContinue={analysisStarted || (!filesLoading && !filesError && intakeReady)} analysisStarted={analysisStarted}
        onOpenFile={(file) => setPanel({ kind: "preview", file, returnTo: null })} />
    ) : liveView ? (
      workflow.isError ? (
        <div className="card h-full p-5" role="alert">
          Could not load the saved workflow.
          <button type="button" className="btn btn--secondary ml-3" onClick={workflow.refetch}>Retry</button>
        </div>
      ) : liveState ? (
        <LifecycleStage key={`${system.id}:${viewId}`} system={system} state={liveState}
          generationMessage={liveBuildOutput(activeWorkflow, progressEvents)}
          onRefreshWorkflow={() => workflow.refetch().unwrap()}
          view={liveView} files={inputFiles} filesLoading={filesLoading} onFiles={() => setPanel({ kind: "files" })}
          onOpenFile={(file) => setPanel({ kind: "preview", file, returnTo: null })}
          onOpenBuildDecisions={() => {
            setPanel({ kind: "chat", stage: "build" });
            showDockPane("chat");
          }}
          onRequestChanges={openChangeRequest} onReviewNotes={setReviewNotesSource}
          onOpenReviewNotes={({ stage, artifactId, group, noteId }) => {
            setPanel((current) => {
              const existing = current?.kind === "chat" && (!current.stage || current.stage === stage) ? current : {};
              const compatible = existing.request && existing.request.artifactId !== artifactId ? removeChangeRequest(existing) : existing;
              return { ...compatible, kind: "chat", stage, reviewNotesTarget: { artifactId, group, noteId } };
            });
            showDockPane("chat");
          }}
          reviewAttachments={panel?.kind === "chat" ? panel.attachments ?? (panel.request ? [panel.request] : []) : []}
          linkedRequirement={panel?.request?.item && panel.request}
          linkedTaskId={panel?.request?.task?.task_id} />
      ) : <PageLoader />
    ) : module?.id === "context" ? (
        <ClarificationQuestions
          system={system}
          inputFiles={workingInputs}
          activeContextRun={contextRun}
          contextFailure={contextFailure}
          failedContextRun={["failed", "cancelled"].includes(latestContextRun?.status) ? latestContextRun : null}
          workflowReady={Boolean(liveState)}
          workflowFailed={workflow.isError}
          onRetryWorkflow={workflow.refetch}
          onInputs={() => navigate(`/systems/${system.id}/context/inputs`)}
          contextDraftId={contextDraft?.artifact_id}
          awaitingAnswers={needsContextAnswers(liveState)}
          contextConversationId={contextDraft?.conversation_id}
          canEditAnswers={canEditContextAnswers && canInteract("context_package")}
          editable={canInteract("context_package")}
          answerEditFailure={pendingAnswerEdit && latestContextRun?.status === "failed" ? contextFailure : null}
          contextReviewAction={liveState ? contextReview : undefined}
          canStart={canInteract("context_package") && ["intake", "context"].includes(liveState?.current_stage ?? system.currentStage)}
          filesLoading={filesLoading}
          filesError={filesError}
          onReopen={() => reopenClarification(systemId)}
          onContinue={() => {
            finishContextView(systemId, viewId);
            navigate(`/systems/${system.id}/context/${contextReview.target}`);
          }}
        />
      ) : module ? (
        <StagePlaceholder module={module} viewId={viewId} />
      ) : onSettings ? (
        <SystemSettings system={system} />
      ) : (
        <SystemOverview
          visible={visible}
          system={system}
          state={liveState}
          currentModule={conversationModule}
          overallPercent={overallPercent}
          completedStages={completedStages}
          error={workflow.isError}
          onRetry={workflow.refetch}
        />
      );

  return (
    <TabHeaderContext.Provider value={isLifecyclePage ? tabHeaderTargets : null}>
    <div className="chat-layout min-h-dvh bg-page">
      <TopNav navOpen={drawerOpen} onMenuClick={openNav} projectSearch={{
        systemId: system.id, name: system.name,
        loading: !liveState || filesLoading, error: workflow.isError || filesError,
        entries: projectSearchEntries({ systemId: system.id, navigation: liveState ? navigation : [], files: inputFiles,
          understanding: visible("context/package") && liveState?.artifacts.understanding,
          isAdmin: principal?.is_workspace_admin === true,
          isOwner: system.raw?.owners?.some((owner) => owner.user_id === principal?.user_id && owner.role_key === "project_owner" && owner.status === "active"),
        }),
        onOpenFile: (file) => setPanel({ kind: "preview", file, returnTo: null }),
      }} />
      <div
        aria-hidden="true"
        onClick={closeNav}
        className={`fixed inset-0 z-40 bg-[rgb(16_24_40/0.44)] transition-opacity duration-200 lg:hidden ${drawerOpen ? "opacity-100" : "pointer-events-none opacity-0"
          }`}
      />

      <div className="flex">
        <aside
          id="app-system-sidebar"
          aria-label="System"
          className={`fixed top-14 bottom-0 left-0 z-50 flex min-h-0 flex-col shrink-0 overflow-hidden border-r border-line bg-sidebar pt-2 pr-2 pb-2 pl-2 transition-[width,transform] duration-200 ease-out motion-reduce:transition-none lg:sticky lg:bottom-auto lg:z-10 lg:h-[calc(100dvh-3.5rem)] lg:translate-x-0 lg:self-start ${rail ? "w-16" : "w-[264px] max-w-[85vw] lg:max-w-none"
            } ${drawerOpen ? "translate-x-0" : "-translate-x-full"}`}
        >
          {drawerOpen && (
            <div className="mb-1 flex items-center justify-between px-2 lg:hidden">
              <span className="eyebrow">System</span>
              <button
                type="button"
                onClick={closeNav}
                aria-label="Close navigation"
                className="icon-btn -mr-1"
              >
                <XMarkIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
              </button>
            </div>
          )}

          <SystemSidebar
            system={system}
            navigation={navigation}
            workingSectionId={activeWorkflow && !terminal ? sectionForModule(conversationModule.id)?.id : null}
            overallPercent={overallPercent}
            inUse={system.stage === "Live"}
            collapsed={collapsed && !drawerOpen}
          />
        </aside>

        <SidebarToggle collapsed={collapsed} onToggle={toggleCollapsed} />

        <main
          className={`chat-content dock-content min-w-0 flex-1 ${fillsViewport ? "flex h-[calc(100dvh-3.5rem)] flex-col" : ""}`}
        >
          <SystemHeader
            onHelperTarget={setTabHeaderTarget}
            onControlsTarget={setTabControlsTarget}
            onInfoTarget={setSectionInfoTarget}
            title={system.name}
            pageTitle={onSettings ? "Project settings" : !moduleId ? "Project overview" : activePageTitle}
            pageDescription={onSettings ? "Manage project details, reviewers, versions, and repository settings." : undefined}
            filesCount={inputFiles.length}
            onFiles={() => setPanel({ kind: "files" })}
            moreItems={moreItems}
            conversationOpen={panel?.kind === "chat"}
            onConversation={() =>
              setPanel(panel?.kind === "chat" ? null : { kind: "chat" })
            }
            navigation={navigation}
          />

          <div
            data-content-page
            className={
              fillsViewport
                ? "workspace-page flex min-h-0 min-w-0 flex-1 flex-col"
                : "workspace-page min-w-0"
            }
          >
            <div className="flex min-h-0 flex-1 flex-col" inert={showRunProgress || undefined}>
              {onRunPage && handingOff && <p role="status" className="shrink-0 border-b border-line bg-surface px-5 py-3 text-sm text-ink-2">
                {terminal.message || "Loading the latest workflow status…"}
              </p>}
              {body}
            </div>
            {showRunProgress && <RunProgressPanel
              title={runStageTitle(activeWorkflow, workingPath)}
              steps={currentRunSteps(activeWorkflow, progressEvents)} message={activeWorkflow.message} terminal={terminal}
              startedAt={activeWorkflow.stage_started_at ?? activeWorkflow.started_at} queuedAt={activeWorkflow.created_at}
              onStop={canInteract(lifecycleViews[workingPath]?.kind ?? "context_package") ? async () => {
                setStopError("");
                try { await cancelWorkflow({ systemId, runId: activeWorkflow.id }).unwrap(); }
                catch { setStopError("The workflow could not be stopped. Refresh its status and try again."); }
              } : undefined} stopping={cancelState.isLoading || Boolean(activeWorkflow.cancel_requested_at)} error={stopError} />}
          </div>
        </main>
      </div>


      {panel?.kind === "files" && (
        <FilesPanel
          system={system}
          readOnly={!canInteract("context_package")}
          files={inputFiles}
          loading={filesLoading}
          error={filesError}
          onRetry={refetchFiles}
          onClose={() => setPanel(null)}
          onPreview={(file) => setPanel({ kind: "preview", file })}
        />
      )}

      {panel?.kind === "chat" && (
        <ConversationPanel
          key={`${system.id}:${system.workingVersionId}:${panel.conversationId ?? ""}:${Boolean(panel.startNew)}`}
          system={system}
          stageKey={panelStage}
          moduleName={panelSection?.label ?? panelModule.label}
          stageOptions={stageOptions}
          onChangeStage={(stage) => setPanel({ kind: "chat", stage })}
          stageIndex={panelStageIndex}
          stageTotal={lifecycleSections.length}
          overallPercent={overallPercent}
          next={nextConversationStep(liveState, conversationModule.id)}
          files={[...inputFiles, ...deliverableLinks]}
          ask={panel?.ask ?? ""}
          request={combineChangeRequests(panel.attachments ?? (panel.request ? [panel.request] : []))}
          workflowState={liveState}
          reviewNotesTarget={panel.reviewNotesTarget}
          reviewNotesSource={reviewNotesSource?.stage === panelStage && reviewNotesSource?.systemId === system.id ? reviewNotesSource : null}
          answerTarget={panel.answerTarget}
          onViewAnswer={(answer) => setPanel({ kind: "chat", stage: answer.stage ?? panelStage,
            conversationId: answer.conversationId, answerTarget: { id: answer.id } })}
          linkedContext={linkedContext}
          onClearRequest={(key) => setPanel((current) => removeChangeRequest(current, key))}
          initialConversationId={panel.conversationId}
          startNew={panel.startNew}
          onClose={() => setPanel(null)}
          onOpenHistory={() => setPanel({ kind: "history", stage: panelStage })}
          onOpenFile={(file) => {
            if (file.href) {
              navigate(file.href);
              setPanel(null);
            } else setPanel({ kind: "preview", file, returnTo: panel });
          }}
        />
      )}

      {panel?.kind === "history" && (
        <ConversationHistory
          system={system}
          onClose={() => setPanel(null)}
          stages={stageOptions}
          onStartNew={() => setPanel({ kind: "chat", startNew: true, stage: panelStage })}
          onSelect={(item) => setPanel({ kind: "chat", conversationId: item.id, stage: item.stage_key })}
          onSelectRequest={openHistoricalRequest}
        />
      )}

      {panel?.kind === "preview" && <SourcePreview panel={panel} files={inputFiles}
        editable={canInteract("context_package")} versionId={system.workingVersionId} setPanel={setPanel} />}
    </div>
    </TabHeaderContext.Provider>
  );
}

/** The stages past Plan have no screens yet, so they say so rather than
    borrowing another stage's view. */
function StagePlaceholder({ module, viewId }) {
  const view = module.views.find((entry) => entry.id === viewId);

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <article className="card px-5 py-6 sm:px-6">
        <h2 className="type-page-title">
          {view?.label ?? module.label}
        </h2>
        <p className="type-subtitle mt-1.5 max-w-[560px]">
          This stage opens once {module.gate ?? "the stage before it"} is
          approved. Nothing to review here yet.
        </p>
      </article>
    </div>
  );
}
