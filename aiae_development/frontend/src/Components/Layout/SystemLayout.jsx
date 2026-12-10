import { useSelector } from "react-redux";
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
import { backendStages, isActiveRun, isApproved, isBuildExecution, lifecycleNavigation, lifecycleViews, moduleBackendStages, nextConversationStep } from "../System/Lifecycle/stages";
import { useGetBuildTaskActivityQuery } from "../../features/context/contextApi";
import useLifecycle from "../../features/context/useLifecycle";
import { buildTaskPercent } from "../System/Build/buildPresentation";
import RequirementReview from "../System/Requirement/RequirementReview";
import useRequirementState, {
} from "../System/Requirement/useRequirementState";
import {
  dataStagePercent,
  flowProgress,
  mappingProgress,
  modelProgress,
} from "../System/Data/dataProgress";
import SystemOverview from "../System/SystemOverview";
import SystemSettings from "../System/SystemSettings";
import FilesPanel from "../System/FilesPanel";
import FilePreview from "../System/FilePreview";
import ConversationPanel from "../System/ConversationPanel";
import ConversationHistory from "../System/ConversationHistory";

import PageLoader from "../../util/PageLoader";
import { contextProgress } from "../System/Context/contextProgress";
import { useDevMode } from "../../hooks/useDevMode";
import BuildPlan, {
  planProgress,
  planStagePercent,
} from "../System/Plan/BuildPlan";
import BuildTasks from "../System/Build/BuildTasks";
import { buildProgress, buildPercent } from "../System/Build/buildProgress";
// What Changed (ReviewAndApprove.jsx) is retained, intentionally unregistered.
import FinalSystemTesting from "../System/Test/FinalSystemTesting";
import { testStagePercentFrom } from "../System/Test/testProgress";
import { testingState, currentRun, currentApproval, finalPassed } from "../System/Test/testingState";
import Handover from "../System/Handover/Handover";
import {
  ClockIcon,
  Cog6ToothIcon,
  FolderOpenIcon,
  HomeIcon,
  ShareIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import {
  buildPlan,
  currentUser,
  repositoryBaseline,
  testCasesScreen,
} from "../../data/mockData";
import { useSystem } from "../../features/systems/useSystems";
import { useGetArtifactsQuery } from "../../features/systems/systemsApi";
import { mapSourceFile } from "../../features/systems/systemMappers";
import { AZURE_BOARDS_ENABLED } from "../../config/features";
import { countedLifecycleModules, lifecycleModules, lifecycleSections, sectionForModule } from "../../util/Common";
import { isUsable } from "../../util/intake";
import TestCases from "../System/Requirement/TestCases";
import { lockTestCases, testCasesProgress } from "../System/Requirement/testCasesProgress";
import RepositoryBaseline from "../System/Requirement/RepositoryBaseline";
import {
  repositoryProgress,
  verifyBaseline,
} from "../System/Requirement/repositoryProgress";
import {
  blockersFor,
  enablerStore,
} from "../System/enablerProgress";

const Sources = lazy(() => import("../System/Data/Sources"));
const Boards = lazy(() => import("../AzureBoards/Boards"));
const FieldMapping = lazy(() => import("../System/Data/FieldMapping"));
const DataFlow = lazy(() => import("../System/Data/DataFlow"));
const ERDiagram = lazy(() => import("../System/Data/ERDiagram"));
const SyntheticData = lazy(() => import("../System/Data/SyntheticData"));
/* The legacy Demonstration remains unregistered. */
const InteractivePrototype = lazy(() => import("../System/Design/InteractivePrototype"));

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
  const activeWorkflow = liveState?.runs.find(isActiveRun);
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
    (pendingAnswerEdit && run.action === "retry_current_step" && run.conversation_id === contextDraft.conversation_id));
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
  const drawerOpen = navOpen && navRoute === currentRoute;
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [panel, setPanel] = useState(null);
  const [reviewNotesSource, setReviewNotesSource] = useState(null);
  const [tabHeaderTarget, setTabHeaderTarget] = useState(null);
  const [tabControlsTarget, setTabControlsTarget] = useState(null);
  const activePageTitle = lifecycleViews[currentRoute]?.title;
  const tabHeaderTargets = useMemo(() => ({ helper: tabHeaderTarget, controls: tabControlsTarget, title: activePageTitle }), [tabHeaderTarget, tabControlsTarget, activePageTitle]);
  const [, setToast] = useState(null);
  const { on: devMode } = useDevMode();
  const requirements = useRequirementState(systemId);
  const repository = repositoryProgress.use(systemId);
  const flowApproved = flowProgress.use(systemId).approved;
  const mapping = mappingProgress.use(systemId);
  const model = modelProgress.use(systemId);
  const testCases = testCasesProgress.use(systemId);
  const plan = planProgress.use(systemId);
  const build = buildProgress.use(systemId);
  const finalState = testingState.use(systemId);
  const finalRun = currentRun(finalState, build);
  const buildCompletion = buildPercent(buildPlan.tasks, build.tasks);
  const enablerState = enablerStore.use(systemId);
  const { records: enablerRecords, baseline } = enablerState;
  const linkedNeed =
    moduleId === "build" ? "build" : moduleId === "test" ? "test" : null;
  const linkedBlockers = linkedNeed ? blockersFor(enablerRecords, linkedNeed) : [];
  const linkedPaused =
    linkedBlockers.length > 0 ||
    (linkedNeed === "build" && !baseline.confirmed);
  const linkedLabel = linkedNeed === "build" ? "Build" : "Testing";

  const { finished: finishedViews } = contextProgress.use(systemId);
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

  const isFinished = (candidateId) => finishedViews.includes(candidateId);

  /* Which views have had their work actually completed, per stage.
     A tick says "this was done", so it comes from each stage's own record of
     completion — never from where the reader is standing or which view they
     opened first. It therefore reads the same going forwards or back, and in
     dev mode or out of it. */
  const doneViewsByModule = {
    context: CONTEXT_VIEWS.filter(isFinished),
    requirements: [requirements.approved && "review"].filter(Boolean),
    data: [
      isFinished("sources") && "sources",
      mapping.approved && "mapping",
      flowApproved && "flow",
      model.approved && "model",
    ].filter(Boolean),
    design: [],
    cases: [testCases.locked && "cases"].filter(Boolean),
    "interactive-prototype": [],
    "synthetic-data": [],
    plan: [
      plan.approved && "plan",
    ].filter(Boolean),
    build: buildCompletion === 100 ? ["tasks"] : [],
    test: [finalPassed(finalRun) && "final", currentApproval(finalState.evidenceApproval, finalRun) && "evidence", currentApproval(finalState.handoverApproval, finalRun) && "handover"].filter(Boolean),
    metlife: [],
    corrections: [],
  };

  const finishedContextSteps = CONTEXT_VIEWS.filter((stepId) =>
    isFinished(stepId),
  ).length;

  const contextPercent = Math.round(
    (finishedContextSteps / CONTEXT_VIEWS.length) * 100,
  );

  const moduleProgressById = {
    context: contextPercent,
    /* Requirements has a single view, so approval completes the stage and
       unlocks Data. Reviewing every card is not approval, so it stays under
       100 until the baseline is approved. */
    requirements: requirements.approved
      ? 100
      : Math.min(requirements.percent, 99),
    data: dataStagePercent(systemId),
    design: 0,
    plan: planStagePercent(systemId),
    cases: testCases.locked ? 100 : 0,
    // A real preview must be supplied before this stage can be approved.
    "interactive-prototype": 0,
    // Sample preview rows do not constitute a prepared, approved dataset.
    "synthetic-data": 0,
    build: buildCompletion,
    /* Final regression, evidence approval and handover approval each count
       toward the current build's final stage. */
    test: testStagePercentFrom(finalState, build),
  };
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
  const reachedStageIds = new Set(
    (devMode
      ? rawStageProgress
      : rawStageProgress.slice(
          0,
          unfinishedIndex === -1 ? rawStageProgress.length : unfinishedIndex + 1,
        )
    ).map((stage) => stage.id),
  );

  const effectiveProgressById = Object.fromEntries(
    Object.entries(moduleProgressById).map(([id, percent]) => [
      id,
      reachedStageIds.has(id) ? percent : 0,
    ]),
  );

  const openModuleIds = (
    devMode ? lifecycleModules : countedLifecycleModules
  ).reduce((open, item, index) => {
    if (!devMode && buildAwaitingApproval && item.id === "test") return open;
    const previousFinished = Object.values(open).every(
      (progress) => progress >= 100,
    );

    if (!devMode && index > 0 && !previousFinished) return open;

    return { ...open, [item.id]: moduleProgressById[item.id] ?? 0 };
  }, {});

  const firstOpenModule =
    countedLifecycleModules.find(
      (item) => openModuleIds[item.id] !== undefined,
    ) ?? countedLifecycleModules[0];
  const navigation = lifecycleNavigation({ state: liveState,
    openModuleIds, doneViews: doneViewsByModule, route: currentRoute, search, intakeReady, analysisStarted, devMode });
  const overallPercent = Math.round(navigation.reduce((sum, section) => sum + section.percent, 0) / navigation.length);
  const completedStages = navigation.filter((section) => section.percent === 100).length;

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
    (!hasView || (openModuleIds[module?.id] === undefined && !(lifecycleViews[currentRoute] && (
      liveState.artifacts[lifecycleViews[currentRoute].kind] ||
      (panel?.kind === "chat" && liveState.artifacts.context_package?.based_on_artifact_id)
    ))))
  ) {
    const fallback =
      devMode && module && openModuleIds[module.id] !== undefined
        ? module
        : firstOpenModule;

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
    title: linkedView?.title ?? panelModule.views.find((view) => `${panelModule.id}/${view.id}` === linkedPath)?.label ?? panelModule.label,
    href: linkedPath ? `/systems/${system.id}/${linkedPath}` : undefined,
    revision: linkedArtifact?.revision,
  };

  const openChangeRequest = (request, conversationId) => {
    setPanel((current) => ({ ...attachChangeRequest(current, request),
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

  const moduleViews = {
    requirements: { review: RequirementReview },
    cases: { cases: TestCases },
    "interactive-prototype": { prototype: InteractivePrototype },
    "synthetic-data": { data: SyntheticData },
    data: {
      sources: Sources,
      mapping: FieldMapping,
      flow: DataFlow,
      model: ERDiagram,
    },
    plan: {
      plan: BuildPlan,
    },
    build: { tasks: BuildTasks },
    test: {
      final: FinalSystemTesting,
      handover: Handover,
    },
  };

  const isLifecyclePage = Boolean(liveView || onInputs || (module?.id === "context" && viewId === "clarification"));
  const fillsViewport = isLifecyclePage || onSettings || !moduleId;

  /* Every system is created new, so the baseline step records Not applicable
     before requirements review opens. */
  const baselineLocked =
    module?.id === "requirements" && !devMode && !repository.baselineVerified;

  const showToast = (toastProps) => {
    setToast(toastProps);
    setTimeout(() => setToast(null), 6000);
  };

  const body =
    onInputs ? (
      <ProjectInputs key={`${system.id}:${system.workingVersionId ?? ""}`} system={system} files={workingInputs} loading={filesLoading} error={filesError} onRetry={refetchFiles}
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
    ) : baselineLocked ? (
      <RepositoryBaseline
        system={system}
        onVerify={() => {
          verifyBaseline(system.id);
          showToast({
            tone: "success",
            ...repositoryBaseline.scope.naToast,
          });
        }}
      />
    ) : module?.id === "requirements" ? (
      moduleViews.requirements[viewId] ? (
        <ModuleView
          view={moduleViews.requirements[viewId]}
          system={system}
          requirements={requirements}
          onOpenContextPackage={() =>
            navigate(`/systems/${system.id}/context/package`)
          }
          onMakeDecision={(decision) =>
            setPanel({ kind: "chat", decisionId: decision.id })
          }
          onRequestChanges={(ask) => setPanel({ kind: "chat", ask: ask ?? "" })}
          onContinue={() => navigate(`/systems/${system.id}/data/sources`)}
          onApprove={() => {
            showToast({ tone: "success", ...testCasesScreen.gate.approvedToast });
            navigate(`/systems/${system.id}/data/sources`);
          }}
        />
      ) : null
    ) : module?.id === "cases" ? (
      <ModuleView
        key={system.id}
        view={moduleViews.cases[viewId]}
        system={system}
        requirements={requirements}
        onRequestChanges={() => setPanel({ kind: "chat", ask: "Review the test cases and expected results." })}
        onApprove={() => {
          lockTestCases(system.id);
          finishView("cases");
        }}
      />
    ) : module?.id === "interactive-prototype" ? (
      <ModuleView
        view={moduleViews["interactive-prototype"][viewId]}
        system={system}
      />
    ) : module?.id === "synthetic-data" ? (
      <ModuleView
        key={system.id}
        view={moduleViews["synthetic-data"][viewId]}
        system={system}
      />
    ) : module?.id === "data" ? (
      moduleViews.data[viewId] ? (
        <ModuleView
          view={moduleViews.data[viewId]}
          system={system}
          onRequestChanges={() => setPanel({ kind: "chat" })}
          onAskAiae={(field) =>
            setPanel({
              kind: "chat",
              ask: `Which target field should ${field.label} (${field.ref}) map to?`,
            })
          }
          onContinueToMapping={() => {
            finishView("sources");
            navigate(`/systems/${system.id}/data/mapping`, {
              state: { startMapping: true },
            });
          }}
          onContinueToModel={() => {
            if (viewId === "mapping") {
              finishView("mapping");
              navigate(`/systems/${system.id}/data/flow`, {
                state: { startFlow: true },
              });
              return;
            }
            finishView("flow");
            navigate(`/systems/${system.id}/data/model`, {
              state: { startErd: true },
            });
          }}
          approved={viewId === "flow" ? flowApproved : model.approved}

          requirements={requirements}
          onApprove={() => {
            if (viewId === "mapping") {
              finishView("mapping");
              navigate(`/systems/${system.id}/data/flow`, {
                state: { startFlow: true },
              });
              return;
            }

            if (viewId === "flow") {
              flowProgress.write(system.id, { approved: true });
              finishView("flow");
              navigate(`/systems/${system.id}/data/model`, {
                state: { startErd: true },
              });
              return;
            }

            modelProgress.write(system.id, { approved: true });
            finishView("model");
            setToast({
              tone: "success",
              title: "Data Model approved!",
              text: "Solution Design is next: review infrastructure and AI architecture.",
            });
            setTimeout(() => setToast(null), 6000);
            navigate(`/systems/${system.id}/design/architecture`);
          }}
          onContinueToDesign={() => {
            if (viewId === "model") {
              finishView("model");
              navigate(`/systems/${system.id}/design/architecture`);
              return;
            }

            navigate(`/systems/${system.id}/plan/plan`, {
              state: { startPlan: true },
            });
          }}
        />
      ) : null
    ) : module?.id === "plan" ? (
      moduleViews.plan[viewId] ? (
        <ModuleView
          key={system.id}
          view={moduleViews.plan[viewId]}
          system={system}
          approved={
            plan.approved
              ? { by: plan.approvedBy, version: buildPlan.version, at: plan.approvedAt }
              : false
          }
          onRequestChanges={() => setPanel({ kind: "chat" })}
          onApprove={() => {
            planProgress.write(system.id, (current) => ({
              ...current,
              created: true,
              approved: true,
              approvedAt: Date.now(),
              approvedBy: currentUser.name,
            }));
            finishView("plan");
          }}
        />
      ) : null
    ) : module?.id === "build" ? (
      <ModuleView view={BuildTasks} system={system} />
    ) : module?.id === "test" ? (
      moduleViews.test[viewId] ? <ModuleView view={moduleViews.test[viewId]} system={system} requirements={requirements} /> : null
    ) : module?.id === "context" ? (
        <ClarificationQuestions
          system={system}
          inputFiles={workingInputs}
          activeContextRun={contextRun}
          contextFailure={latestContextRun?.status === "failed" ? latestContextRun.message : null}
          workflowReady={Boolean(liveState)}
          workflowFailed={workflow.isError}
          onRetryWorkflow={workflow.refetch}
          onInputs={() => navigate(`/systems/${system.id}/context/inputs`)}
          contextDraftId={contextDraft?.artifact_id}
          contextConversationId={contextDraft?.conversation_id}
          canEditAnswers={canEditContextAnswers}
          answerEditFailure={pendingAnswerEdit && latestContextRun?.status === "failed" ? latestContextRun.message : null}
          contextReviewAction={liveState ? contextReview : undefined}
          canStart={["intake", "context"].includes(liveState?.current_stage ?? system.currentStage)}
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
            workingSectionId={activeWorkflow ? sectionForModule(conversationModule.id)?.id : null}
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
            {!liveView && !devMode && linkedPaused ? (
              <div className="banner" data-tone="warning" role="status">
                <p className="text-[13px] font-semibold text-ink">
                  {linkedBlockers.length
                    ? `${linkedLabel} is paused: waiting on ${linkedBlockers.map((item) => item.id).join(", ")}`
                    : "Build is paused: platform baseline not confirmed"}
                </p>
                <p className="mt-1 text-[12px] leading-5 text-ink-2">
                  {linkedBlockers.length
                    ? `${linkedLabel} starts when MetLife has verified the access it needs. A ticket or target date is not enough.`
                    : "Confirm the applicable AIAE platform-readiness baseline once with MetLife in Enabler readiness."}{" "}
                  Planning, design and review carry on in the meantime.
                </p>
                <button
                  type="button"
                  className="btn btn--secondary btn--sm mt-3"
                  onClick={() => navigate(`/systems/${system.id}/enablers`)}
                >
                  Open Enabler readiness
                </button>
                <button
                  type="button"
                  className="btn btn--primary btn--sm mt-3"
                  onClick={() => {
                    try { localStorage.setItem("aiae-dev-mode", "on"); } catch { /* storage may be unavailable */ }
                    navigate(`/systems/${system.id}/build/tasks`);
                    window.location.reload();
                  }}
                >
                  Move into build section (temp)
                </button>
              </div>
            ) : (
              body
            )}
          </div>
        </main>
      </div>


      {panel?.kind === "files" && (
        <FilesPanel
          system={system}
          files={inputFiles}
          loading={filesLoading}
          error={filesError}
          onClose={() => setPanel(null)}
          onPreview={(file) => setPanel({ kind: "preview", file })}
        />
      )}

      {panel?.kind === "chat" && (
        <ConversationPanel
          key={`${system.id}:${system.workingVersionId}:${panelStage}:${panel.conversationId ?? ""}`}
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

function ModuleView({ view: View, ...rest }) {
  return (
    <Suspense fallback={<PageLoader />}>
      <View {...rest} />
    </Suspense>
  );
}
