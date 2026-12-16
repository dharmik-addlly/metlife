import { useSelector } from "react-redux";
import { canEditSection } from "../../features/context/reviewAuthority";
import { guidanceViews, lifecycleGuidance } from "../System/Lifecycle/lifecycleGuidance";
import { RunProgressPanel } from "../../util/ContentLoader";
import useRunProgress from "../../features/context/useRunProgress";
import { selectAuthUser } from "../../features/auth/authSlice";
import { projectSearchEntries } from "../../util/projectSearch";
import { attachChangeRequest, combineChangeRequests, removeChangeRequest } from "../../util/reviewWorkspace";
import { showDockPane } from "../../util/dockedPanels";
import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { Navigate, useLocation, useNavigate, useParams } from "react-router-dom";
import TopNav from "./TopNav";
import SystemHeader from "./SystemHeader";
import { TabHeaderContext } from "./TabHeaderContext";
import SystemSidebar from "./SystemSidebar";
import { SidebarToggle } from "./Sidebar";
import ClarificationQuestions from "../System/Context/ClarificationQuestions";
import ProjectInputs from "../System/ProjectInputs";
import { contextReviewState } from "../System/Context/contextReviewState";
import LifecycleStage from "../System/Lifecycle/LifecycleStage";
import { backendStages, isActiveRun, isApproved, isBuildExecution, lifecycleNavigation, openLifecycleModules, lifecycleViews, moduleBackendStages, nextConversationStep, workingRoute } from "../System/Lifecycle/stages";
import { useCancelAgentRunMutation, useGetBuildTaskActivityQuery } from "../../features/context/contextApi";
import useLifecycle from "../../features/context/useLifecycle";
import { buildTaskPercent } from "../System/Build/buildPresentation";
import SystemOverview from "../System/SystemOverview";
import SystemSettings from "../System/SystemSettings";
import FilesPanel from "../System/FilesPanel";
import FilePreview from "../System/FilePreview";
import ConversationPanel from "../System/ConversationPanel";
import ConversationHistory from "../System/ConversationHistory";

import PageLoader from "../../util/PageLoader";
import { contextProgress } from "../System/Context/contextProgress";
import {
  ClockIcon,
  Cog6ToothIcon,
  FolderOpenIcon,
  HomeIcon,
  ShareIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import { useSystem } from "../../features/systems/useSystems";
import { useGetArtifactsQuery } from "../../features/systems/systemsApi";
import { mapSourceFile } from "../../features/systems/systemMappers";
import { AZURE_BOARDS_ENABLED } from "../../config/features";
import { countedLifecycleModules, lifecycleModules, lifecycleSections, sectionForModule } from "../../util/Common";
import { isUsable } from "../../util/intake";
const Boards = lazy(() => import("../AzureBoards/Boards"));

const COLLAPSE_KEY = "aiae-system-sidebar-collapsed";
const ICON = { strokeWidth: 1.75 };
const CONTEXT_VIEWS = ["clarification", "understanding", "package"];
const AZURE_VIEWS = AZURE_BOARDS_ENABLED ? ["boards"] : [];

const readCollapsed = () => {
  try {
    return localStorage.getItem(COLLAPSE_KEY) === "1";
  } catch {
    return false;
  }
};

export default function SystemLayout() {
  const { systemId } = useParams();
  return <SystemLayoutContent key={systemId} />;
}

function SystemLayoutContent() {
  const { systemId, moduleId, viewId } = useParams();
  const principal = useSelector(selectAuthUser);
  const { system: apiSystem, isLoading: systemLoading } = useSystem(systemId);
  const workflow = useLifecycle(systemId, apiSystem?.status);
  const liveState = workflow.currentData;
  const activeWorkflow = liveState?.runs.find((run) => run.action !== "chat" && isActiveRun(run));
  const { steps: progressEvents, terminal } = useRunProgress(systemId, activeWorkflow?.id);
  const { refetch: refetchLifecycle } = workflow;
  useEffect(() => {
    if (terminal) void refetchLifecycle();
  }, [terminal, refetchLifecycle]);
  const [cancelWorkflow, cancelState] = useCancelAgentRunMutation();
  const [stopError, setStopError] = useState("");
  const workingPath = workingRoute(liveState);
  const latestBuildRun = liveState?.runs.find(isBuildExecution);
  const buildReached = Boolean(liveState && backendStages.indexOf(liveState.current_stage) >= backendStages.indexOf("build"));
  const taskActivity = useGetBuildTaskActivityQuery(systemId, {
    skip: !systemId || !buildReached,
    pollingInterval: latestBuildRun && isActiveRun(latestBuildRun) ? 2500 : 0,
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
  const contextRun = latestContextRun && isActiveRun(latestContextRun) ? latestContextRun : null;
  const { currentData: artifacts, isLoading: filesLoading, isError: filesError, refetch: refetchFiles } =
    useGetArtifactsQuery({ systemId }, { skip: !systemId });
  const inputFiles = useMemo(
    () => (artifacts?.items ?? [])
      .filter((artifact) => artifact.kind === "source_document")
      .map(mapSourceFile),
    [artifacts],
  );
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
  const activePageTitle = lifecycleViews[currentRoute]?.title;
  const tabHeaderTargets = useMemo(() => ({ helper: tabHeaderTarget, controls: tabControlsTarget, title: activePageTitle }), [tabHeaderTarget, tabControlsTarget, activePageTitle]);
  const closeNav = useCallback(() => setNavOpen(false), []);

  const openNav = () => {
    setNavRoute(currentRoute);
    setNavOpen(true);
  };

  const finishView = useCallback(
    (finishedViewId) =>
      contextProgress.write(systemId, (current) =>
        current.finished.includes(finishedViewId)
          ? current
          : { ...current, finished: [...current.finished, finishedViewId] },
      ),
    [systemId],
  );

  const reopenView = useCallback(
    (reopenedViewId) =>
      contextProgress.write(systemId, (current) => ({
        ...current,
        ...(reopenedViewId === "clarification"
          ? { analysisDone: false, approved: false, signoffs: [] }
          : {}),
        finished: current.finished.filter(
          (finishedId) =>
            finishedId !== reopenedViewId &&
            !CONTEXT_VIEWS.slice(
              CONTEXT_VIEWS.indexOf(reopenedViewId) + 1,
            ).includes(finishedId),
        ),
      })),
    [systemId],
  );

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
  if (liveState && moduleId === "context" && viewId === "understanding" && !liveState.artifacts.understanding) {
    return <Navigate to={`/systems/${system.id}/context/package`} replace />;
  }
  const liveView = lifecycleViews[`${moduleId}/${viewId}`];
  const module = onSettings
    ? null
    : lifecycleModules.find((item) => item.id === moduleId);

  const hasView = module?.views.some((view) => view.id === viewId);
  const onInputs = moduleId === "context" && viewId === "inputs";
  const workingInputs = inputFiles.filter((file) => !file.versionId || file.versionId === system.workingVersionId);
  const intakeReady = workingInputs.some(isUsable);
  const analysisStarted = (liveState?.current_stage ?? system.currentStage) !== "intake" || Boolean(latestContextRun);

  const doneViewsByModule = {};
  const moduleProgressById = {};
  if (liveState) {
    const index = Math.max(backendStages.indexOf(liveState.current_stage), 1);
    for (const item of lifecycleModules) {
      const target = backendStages.indexOf(moduleBackendStages[item.id]);
      if (target < 0) continue;
      const savedViews = item.views.filter(({ id }) => {
        const details = lifecycleViews[`${item.id}/${id}`];
        const artifact = liveState.artifacts[details?.kind];
        return id === "inputs" ? intakeReady || analysisStarted : id === "clarification"
          ? Boolean(contextDraft || (liveState.clarification?.required > 0 &&
              liveState.clarification.answered === liveState.clarification.required))
          : isApproved(artifact) || (id === "sources" && Boolean(artifact || activeWorkflow?.action === "start_data_design"));
      });
      doneViewsByModule[item.id] = savedViews.map(({ id }) => id);
      const handoverReady = item.id === "test" && isApproved(liveState.artifacts.final_test_report);
      moduleProgressById[item.id] = target < index || handoverReady ? 100
        : target === index ? Math.min(99, Math.round(savedViews.length / item.views.length * 100))
          : 0;
    }
    if (buildReached && taskActivity.currentData) {
      moduleProgressById.build = Math.max(moduleProgressById.build, buildTaskPercent(taskActivity.currentData.tasks));
    }
  }

  /* Where the system really is: the stages and how far each one has got, so
     the overview can show the work as it stands rather than where the reader
     happens to be standing. */
  const rawStageProgress = countedLifecycleModules.map((stage) => ({
    id: stage.id,
    label: stage.label,
    percent: moduleProgressById[stage.id] ?? 0,
  }));

  /* The stage being worked on: the first one that is not finished yet. */
  const unfinishedIndex = rawStageProgress.findIndex(
    (stage) => stage.percent < 100,
  );
  /**
   * A stage the system has not reached yet has not been worked on, so the
   * progress sitting in it is not part of the story yet. It is held back until
   * the stage before it is done — otherwise a locked stage would show work
   * that cannot have happened.
   */
  const reachedStageIds = new Set(rawStageProgress.slice(
    0, unfinishedIndex === -1 ? rawStageProgress.length : unfinishedIndex + 1,
  ).map((stage) => stage.id));

  const effectiveProgressById = Object.fromEntries(
    Object.entries(moduleProgressById).map(([id, percent]) => [
      id,
      reachedStageIds.has(id) ? percent : 0,
    ]),
  );

  const openModuleIds = openLifecycleModules(moduleProgressById, buildAwaitingApproval);

  const firstOpenModule =
    countedLifecycleModules.find(
      (item) => openModuleIds[item.id] !== undefined,
    ) ?? countedLifecycleModules[0];
  const canInteract = (kind) => canEditSection(system, principal, kind);
  const navigation = lifecycleNavigation({ state: liveState,
    openModuleIds, doneViews: doneViewsByModule, route: currentRoute, search, intakeReady, analysisStarted, canInteract,
    showWorking: !terminal });
  const overallPercent = Math.round(navigation.reduce((sum, section) => sum + section.percent, 0) / navigation.length);
  const completedStages = navigation.filter((section) => section.percent === 100).length;

  const routeAccess = navigation.flatMap((section) => section.steps).find((step) => step.path === currentRoute);
  if (moduleId && !onSettings && routeAccess && !routeAccess.open) {
    const available = navigation.flatMap((section) => section.steps).find((step) => step.open);
    return <Navigate to={available ? `/systems/${system.id}/${available.href}` : `/systems/${system.id}`} replace />;
  }

  if (moduleId === "planning" || moduleId === "prototype") {
    const destination = moduleId === "planning" ? "plan/plan" : "interactive-prototype/prototype";
    return <Navigate to={`/systems/${system.id}/${destination}`} replace />;
  }

  if (moduleId === "test" && !["final", "handover"].includes(viewId)) {
    return <Navigate to={`/systems/${system.id}/test/final${search}`} replace />;
  }

  if (moduleId === "build" && viewId !== "tasks") {
    return <Navigate to={`/systems/${system.id}/build/tasks`} replace />;
  }

  if (moduleId === "plan" && viewId === "tests") {
    return <Navigate to={`/systems/${system.id}/cases/cases`} replace />;
  }

  if (moduleId === "data" && viewId === "cases") {
    return <Navigate to={`/systems/${system.id}/cases/cases${window.location.search}`} replace />;
  }

  if (moduleId === "data" && viewId === "synthetic") {
    return <Navigate to={`/systems/${system.id}/synthetic-data/data`} replace />;
  }

  if (moduleId === "azure") {
    // Azure Boards is switched off for now (see config/features.js): the route
    // falls through to the system's own first open stage below.
    if (AZURE_BOARDS_ENABLED && !AZURE_VIEWS.includes(viewId)) {
      return <Navigate to={`/systems/${system.id}/azure/boards`} replace />;
    }
    if (!AZURE_BOARDS_ENABLED) {
      return <Navigate to={`/systems/${system.id}`} replace />;
    }
  }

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

  const moduleIndex = module
    ? countedLifecycleModules.findIndex((item) => item.id === module.id)
    : countedLifecycleModules.findIndex(
      (item) => item.id === system.currentModule,
    );

  const onAzure = moduleId === "azure" && AZURE_VIEWS.includes(viewId);

  // MetLife validation and Corrections sit outside the counted stages, so they
  // are not found in that list. Falling back to the first open stage made them say "Context".
  const currentModule =
    countedLifecycleModules[moduleIndex] ?? module ?? firstOpenModule;

  const conversationStage = liveState?.current_stage ?? system.currentStage;
  const conversationModule = countedLifecycleModules.find(
    (item) => moduleBackendStages[item.id] === conversationStage,
  ) ?? countedLifecycleModules.find((item) => item.id === system.currentModule) ?? currentModule;
  const panelStage = panel?.stage ?? moduleBackendStages[module?.id] ?? moduleBackendStages[conversationModule.id];
  const panelModule = countedLifecycleModules.find((item) => moduleBackendStages[item.id] === panelStage) ?? conversationModule;
  const panelSection = sectionForModule(panelModule.id);
  const panelStageIndex = lifecycleSections.indexOf(panelSection) + 1;

  const panelStageOpen = openModuleIds[panelModule.id] !== undefined;
  const linkedPath = panelStageOpen
    ? (module?.id === panelModule.id && hasView
      ? currentRoute
      : nextConversationStep(liveState, panelModule.id)?.path ?? `${panelModule.id}/${panelModule.views[0].id}`)
    : null;
  const linkedView = linkedPath && lifecycleViews[linkedPath];
  const linkedArtifact = linkedView && liveState?.artifacts[linkedView.kind];
  const linkedContext = {
    kind: linkedView?.kind,
    title: linkedView?.title ?? panelModule.views.find((view) => `${panelModule.id}/${view.id}` === linkedPath)?.label ?? panelModule.label,
    href: linkedPath ? `/systems/${system.id}/${linkedPath}` : undefined,
    revision: linkedArtifact?.revision,
  };

  const openChangeRequest = (request, conversationId) => {
    setPanel((current) => ({ ...attachChangeRequest(current, request), reviewNotesTarget: undefined,
      ...(conversationId ? { conversationId } : {}) }));
    showDockPane("chat");
  };

  const stageOptions = countedLifecycleModules.map((item) => ({
    key: moduleBackendStages[item.id],
    label: item.id === "requirements" ? "Business requirements" : item.id === "test" ? "Handover" : item.label,
  }));
  const deliverableLinks = Object.entries(lifecycleViews).flatMap(([path, view]) => {
    const artifact = liveState?.artifacts[view.kind];
    return artifact && (view.action || view.kind === "data_source_catalog") ? [{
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
    });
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

  const isLifecyclePage = Boolean(liveView || onInputs || (module?.id === "context" && viewId === "clarification"));
  const fillsViewport = isLifecyclePage || onSettings || !moduleId;

  const body =
    onInputs ? (
      <ProjectInputs key={`${system.id}:${system.workingVersionId ?? ""}`} system={system} readOnly={!canInteract("context_package")} files={workingInputs} loading={filesLoading} error={filesError} onRetry={refetchFiles}
        guidance={lifecycleGuidance(system, principal, liveState, guidanceViews["context/inputs"])}
        canContinue={analysisStarted || (!filesLoading && !filesError && intakeReady)} analysisStarted={analysisStarted}
        onOpenFile={(file) => setPanel({ kind: "preview", file, returnTo: null })} />
    ) : liveView ? (
      workflow.isError && !liveState ? (
        <div className="card h-full p-5" role="alert">
          Could not load the saved workflow.
          <button type="button" className="btn btn--secondary ml-3" onClick={workflow.refetch}>Retry</button>
        </div>
      ) : liveState ? (
        <LifecycleStage key={`${system.id}:${viewId}`} system={system} state={liveState}
          workflowRefreshFailed={workflow.isError}
          onRefreshWorkflow={() => workflow.refetch().unwrap()}
          view={liveView} files={inputFiles} filesLoading={filesLoading} onFiles={() => setPanel({ kind: "files" })}
          onOpenFile={(file) => setPanel({ kind: "preview", file, returnTo: null })}
          onOpenBuildDecisions={() => {
            setPanel({ kind: "chat", stage: "build" });
            showDockPane("chat");
          }}
          onRequestChanges={openChangeRequest} onReviewNotes={setReviewNotesSource}
          onOpenReviewNotes={({ stage, artifactId, group }) => {
            setPanel((current) => {
              const existing = current?.kind === "chat" && (!current.stage || current.stage === stage) ? current : {};
              const compatible = existing.request && existing.request.artifactId !== artifactId ? removeChangeRequest(existing) : existing;
              return { ...compatible, kind: "chat", stage, reviewNotesTarget: { artifactId, group } };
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
          guidance={lifecycleGuidance(system, principal, liveState, guidanceViews["context/clarification"])}
          activeContextRun={contextRun}
          contextFailure={["failed", "cancelled"].includes(latestContextRun?.status) ? latestContextRun.message || "Context processing stopped before completion." : null}
          failedContextRun={["failed", "cancelled"].includes(latestContextRun?.status) ? latestContextRun : null}
          workflowReady={Boolean(liveState)}
          workflowFailed={workflow.isError}
          onRetryWorkflow={workflow.refetch}
          onInputs={() => navigate(`/systems/${system.id}/context/inputs`)}
          contextDraftId={contextDraft?.artifact_id}
          contextConversationId={contextDraft?.conversation_id}
          canEditAnswers={canEditContextAnswers && canInteract("context_package")}
          editable={canInteract("context_package")}
          answerEditFailure={pendingAnswerEdit && latestContextRun?.status === "failed" ? latestContextRun.message : null}
          contextReviewAction={liveState ? contextReview : undefined}
          canStart={canInteract("context_package") && ["intake", "context"].includes(liveState?.current_stage ?? system.currentStage)}
          filesLoading={filesLoading}
          filesError={filesError}
          onReopen={() => reopenView("clarification")}
          onContinue={() => {
            finishView(viewId);
            navigate(`/systems/${system.id}/context/${contextReview.target}`);
          }}
        />
      ) : module ? (
        <StagePlaceholder module={module} viewId={viewId} />
      ) : onAzure ? (
        <Suspense fallback={<PageLoader />}>
          <Boards moduleProgress={effectiveProgressById} systemId={system.id} />
        </Suspense>
      ) : onSettings ? (
        <SystemSettings system={system} />
      ) : (
        <SystemOverview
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
    <TabHeaderContext.Provider value={onInputs || liveView || (module?.id === "context" && viewId === "clarification") ? tabHeaderTargets : null}>
    <div className="chat-layout min-h-dvh bg-page">
      <TopNav navOpen={drawerOpen} onMenuClick={openNav} projectSearch={{
        systemId: system.id, name: system.name,
        loading: !liveState || filesLoading, error: workflow.isError || filesError,
        entries: projectSearchEntries({ systemId: system.id, navigation: liveState ? navigation : [], files: inputFiles,
          understanding: liveState?.artifacts.understanding,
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
          className={`fixed top-14 bottom-0 left-0 z-50 flex min-h-0 flex-col shrink-0 overflow-hidden border-r border-line bg-sidebar pt-2 pr-2 pb-2 pl-2 transition-[width,transform] duration-200 ease-out lg:sticky lg:top-14 lg:z-auto lg:h-[calc(100dvh-3.5rem)] lg:translate-x-0 ${rail ? "w-16" : "w-[264px] max-w-[85vw] lg:max-w-none"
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
            azureViewId={moduleId === "azure" && AZURE_VIEWS.includes(viewId) ? viewId : null}
          />
        </aside>

        <SidebarToggle collapsed={collapsed} onToggle={toggleCollapsed} />

        <main
          className={`chat-content dock-content min-w-0 flex-1 ${fillsViewport ? "flex h-[calc(100dvh-3.5rem)] flex-col" : ""}`}
        >
          <SystemHeader
            onHelperTarget={setTabHeaderTarget}
            onControlsTarget={setTabControlsTarget}
            title={system.name}
            pageTitle={onSettings ? "Project settings" : !moduleId ? "Project overview" : undefined}
            pageDescription={onSettings ? "Manage project details, reviewers, versions, and repository settings." : undefined}
            filesCount={inputFiles.length}
            onFiles={() => setPanel({ kind: "files" })}
            moreItems={moreItems}
            conversationOpen={panel?.kind === "chat"}
            onConversation={() =>
              setPanel(panel?.kind === "chat" ? null : { kind: "chat" })
            }
            navigation={navigation}
            systemId={systemId}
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
            {showRunProgress && <RunProgressPanel title={lifecycleViews[workingPath]?.title ?? "Clarification questions"} steps={progressEvents} message={activeWorkflow.message} terminal={terminal}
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
          onClose={() => setPanel(null)}
          onPreview={(file) => setPanel({ kind: "preview", file })}
        />
      )}

      {panel?.kind === "chat" && (
        <ConversationPanel
          key={`${system.id}:${system.workingVersionId}:${panelStage}:${panel.conversationId ?? ""}:${linkedContext.kind ?? "general"}`}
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

      {panel?.kind === "preview" && (
        <FilePreview
          key={panel.file.id}
          file={panel.file}
          onClose={() => setPanel(panel.returnTo ?? null)}
          onBack={panel.returnTo === undefined ? () => setPanel({ kind: "files" }) : undefined}
        />
      )}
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
