import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { Navigate, useNavigate, useParams } from "react-router-dom";
import TopNav from "./TopNav";
import SystemHeader from "./SystemHeader";
import { TabHeaderContext } from "./TabHeaderContext";
import SystemSidebar from "./SystemSidebar";
import { SidebarToggle } from "./Sidebar";
import ClarificationQuestions from "../System/Context/ClarificationQuestions";
import { contextReviewState } from "../System/Context/contextReviewState";
import LifecycleStage from "../System/Lifecycle/LifecycleStage";
import { backendStages, isActiveRun, isApproved, lifecycleViews, moduleBackendStages, nextConversationStep } from "../System/Lifecycle/stages";
import { useGetBuildTaskActivityQuery, useGetLifecycleQuery } from "../../features/context/contextApi";
import { buildTaskPercent } from "../System/Build/buildPresentation";
import Understanding from "../System/Context/Understanding";
import ContextPackage from "../System/Context/ContextPackage";
import { useToast } from "../ToastNotifications";
import RequirementReview from "../System/Requirement/RequirementReview";
import useRequirementState, {
} from "../System/Requirement/useRequirementState";
import {
  dataStagePercent,
  flowProgress,
  mappingProgress,
  modelProgress,
} from "../System/Data/dataProgress";
import { designProgress } from "../Design/designProgress";
import SystemOverview from "../System/SystemOverview";
import SystemSettings from "../System/SystemSettings";
import FilesPanel from "../System/FilesPanel";
import FilePreview from "../System/FilePreview";
import ConversationPanel from "../System/ConversationPanel";
import ConversationHistory from "../System/ConversationHistory";

import PageLoader from "../../util/PageLoader";
import { contextProgress } from "../System/Context/contextProgress";
import { approveUnderstanding, approvePackage } from "../System/Context/contextSnapshots";
import { useDevMode } from "../../hooks/useDevMode";
import BuildPlan, {
  planProgress,
  planStagePercent,
} from "../System/Plan/BuildPlan";
import BuildTasks from "../System/Build/BuildTasks";
import { buildProgress, buildPercent } from "../System/Build/buildProgress";
// What Changed (ReviewAndApprove.jsx) is retained, intentionally unregistered.
import FinalSystemTesting from "../System/Test/FinalSystemTesting";
import EvidenceReport from "../System/Test/EvidenceReport";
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
import { countedLifecycleModules, lifecycleModules } from "../../util/Common";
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
const Architecture = lazy(() => import("../System/Design/Architecture"));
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
  const { system: apiSystem, isLoading: systemLoading } = useSystem(systemId);
  const workflow = useGetLifecycleQuery(systemId, { skip: !systemId, pollingInterval: 2000 });
  const liveState = workflow.currentData;
  const activeWorkflow = liveState?.runs.find(isActiveRun);
  const latestBuildRun = liveState?.runs.find((run) => ["start_build", "revise_build"].includes(run.action));
  const buildReached = Boolean(liveState && backendStages.indexOf(liveState.current_stage) >= backendStages.indexOf("build"));
  const taskActivity = useGetBuildTaskActivityQuery(systemId, {
    skip: !systemId || !buildReached,
    pollingInterval: latestBuildRun && isActiveRun(latestBuildRun) ? 2500 : 0,
    refetchOnMountOrArgChange: true,
  });
  const { refetch: refetchBuildActivity } = taskActivity;
  useEffect(() => {
    if (buildReached && latestBuildRun?.id) void refetchBuildActivity();
  }, [buildReached, latestBuildRun?.id, latestBuildRun?.status, refetchBuildActivity]);
  const buildAwaitingApproval = liveState?.current_stage === "build" && !isApproved(liveState?.artifacts.build_candidate);
  const latestContextRun = liveState?.runs.find((run) =>
    ["start_context", "submit_answers"].includes(run.action));
  const contextReview = contextReviewState(liveState);
  const contextRun = latestContextRun && isActiveRun(latestContextRun) ? latestContextRun : null;
  const { currentData: artifacts, isLoading: filesLoading, isError: filesError } =
    useGetArtifactsQuery({ systemId }, { skip: !systemId });
  const inputFiles = useMemo(
    () => (artifacts?.items ?? [])
      .filter((artifact) => artifact.kind === "source_document")
      .map(mapSourceFile),
    [artifacts],
  );
  const navigate = useNavigate();
  const [navOpen, setNavOpen] = useState(false);
  const [navRoute, setNavRoute] = useState(null);
  const currentRoute = `${moduleId}/${viewId}`;
  const drawerOpen = navOpen && navRoute === currentRoute;
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [panel, setPanel] = useState(null);
  const [tabHeaderTarget, setTabHeaderTarget] = useState(null);
  const [tabControlsTarget, setTabControlsTarget] = useState(null);
  const tabHeaderTargets = useMemo(() => ({ helper: tabHeaderTarget, controls: tabControlsTarget }), [tabHeaderTarget, tabControlsTarget]);
  const [, setToast] = useState(null);
  const { notifyScenario } = useToast();
  const { on: devMode } = useDevMode();
  const requirements = useRequirementState(systemId);
  const repository = repositoryProgress.use(systemId);
  const flowApproved = flowProgress.use(systemId).approved;
  const mapping = mappingProgress.use(systemId);
  const model = modelProgress.use(systemId);
  const design = designProgress.use(systemId);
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

  const {
    finished: finishedViews,
    approved: contextApproved,
    answers: clarificationAnswers,
  } = contextProgress.use(systemId);
  const closeNav = useCallback(() => setNavOpen(false), []);

  const openNav = () => {
    setNavRoute(currentRoute);
    setNavOpen(true);
  };

  const answerQuestion = useCallback(
    (questionKey, option) =>
      contextProgress.write(systemId, (current) => ({
        ...current,
        answers: { ...current.answers, [questionKey]: option },
      })),
    [systemId],
  );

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

  const approveContextPackage = useCallback(() => {
    approvePackage(systemId, currentUser.name);
    notifyScenario("context_approved", { detail: "Preparing requirements from the approved package…" });
  }, [systemId, notifyScenario]);

  const system = apiSystem;
  if (systemLoading) return <PageLoader fullscreen />;
  if (!system) return <Navigate to="/systems" replace />;
  const onSettings = moduleId === "settings";
  const liveView = lifecycleViews[`${moduleId}/${viewId}`];
  const module = onSettings
    ? null
    : lifecycleModules.find((item) => item.id === moduleId);

  const hasView = module?.views.some((view) => view.id === viewId);

  const isFinished = (candidateId) => finishedViews.includes(candidateId);

  /* Which views have had their work actually completed, per stage.
     A tick says "this was done", so it comes from each stage's own record of
     completion — never from where the reader is standing or which view they
     opened first. It therefore reads the same going forwards or back, and in
     dev mode or out of it. */
  const designDoneViews = [
    design.approved && "architecture",
  ].filter(Boolean);
  const doneViewsByModule = {
    context: CONTEXT_VIEWS.filter(isFinished),
    requirements: [requirements.approved && "review"].filter(Boolean),
    data: [
      isFinished("sources") && "sources",
      mapping.approved && "mapping",
      flowApproved && "flow",
      model.approved && "model",
    ].filter(Boolean),
    design: designDoneViews,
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
    /* Design is only done once every step has been signed off. */
    design: Math.round(
      (designDoneViews.length /
        (lifecycleModules.find((item) => item.id === "design")?.views.length ||
          1)) *
        100,
    ),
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
        return id === "clarification"
          ? Boolean(liveState.artifacts.understanding)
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

  /**
   * The overall progress of the system.
   *
   * The whole lifecycle is the yardstick: the stages that have been reached
   * are counted, and what is still ahead is not.
   */
  const countedProgress = countedLifecycleModules.reduce(
    (total, countedModule) =>
      total + (effectiveProgressById[countedModule.id] ?? 0),
    0,
  );
  const overallPercent = Math.round(
    countedProgress / countedLifecycleModules.length,
  );

  /* The stages as they are shown: what has been reached, and how far. */
  const stageProgress = rawStageProgress.map((stage) => ({
    ...stage,
    percent: effectiveProgressById[stage.id] ?? 0,
  }));

  const completedStages = stageProgress.filter(
    (stage) => stage.percent >= 100,
  ).length;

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

  if (moduleId === "planning" || moduleId === "prototype") {
    const destination = moduleId === "planning" ? "plan/plan" : "interactive-prototype/prototype";
    return <Navigate to={`/systems/${system.id}/${destination}`} replace />;
  }

  if (moduleId === "test" && !["final", "evidence", "handover"].includes(viewId)) {
    return <Navigate to={`/systems/${system.id}/test/final`} replace />;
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
    (openModuleIds[module?.id] === undefined || !hasView)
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
  const panelStageIndex = countedLifecycleModules.indexOf(panelModule) + 1;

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

  const openRequirementProposal = (proposal, conversationId) => {
    const requirementPath = `/systems/${system.id}/requirements/review`;
    const requirement = `requirement=${encodeURIComponent(proposal.requirement_id)}`;
    navigate(requirementPath);
    setPanel({
      kind: "chat", stage: "requirements", conversationId,
      returnTo: { kind: "chat", stage: panelStage, conversationId },
      request: {
        stage: "requirements",
        kind: "requirement_baseline",
        title: "Requirements",
        artifactId: proposal.artifact_id,
        revision: proposal.revision,
        item: { id: proposal.requirement_id, title: proposal.title },
        href: `${requirementPath}?${requirement}&version=${proposal.revision}`,
        revisionHref: `${requirementPath}?${requirement}`,
        draft: proposal.change,
        canDraftRequirement: system.currentUserRoles.some((role) => role === "business_owner" || role === "technical_owner"),
      },
    });
  };

  const stageOptions = countedLifecycleModules.map((item) => ({
    key: moduleBackendStages[item.id],
    label: item.label,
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
    setPanel({ kind: "chat", stage: entry.stage_key, request: {
      artifactId: entry.artifact_id,
      revision: entry.revision,
      kind: entry.kind,
      stage: entry.stage_key,
      title: view.title,
      item: entry.kind === "test_case_baseline" && itemId ? { id: itemId } : undefined,
      href: `/systems/${system.id}/${path}?${params}`,
      readOnly: true,
      comments: [entry],
    } });
  };

  const openRepositorySection = () => {
    navigate(`/systems/${system.id}/settings`);
    setTimeout(() => {
      document
        .getElementById("system-settings-repository")
        ?.scrollIntoView({ behavior: "smooth", block: "start" });
    }, 120);
  };

  const moreItems = [
    {
      id: "home",
      label: "Progress so far",
      icon: HomeIcon,
      onSelect: () => navigate(`/systems/${system.id}`),
    },
    {
      id: "settings",
      label: "System settings",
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
    context: {
      clarification: ClarificationQuestions,
      understanding: Understanding,
      package: ContextPackage,
    },
    requirements: { review: RequirementReview },
    design: {
      architecture: Architecture,
    },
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
      evidence: EvidenceReport,
      handover: Handover,
    },
  };

  const isLifecyclePage = Boolean(liveView || (module?.id === "context" && viewId === "clarification"));

  /* Every system is created new, so the baseline step records Not applicable
     before requirements review opens. */
  const baselineLocked =
    module?.id === "requirements" && !devMode && !repository.baselineVerified;

  const showToast = (toastProps) => {
    setToast(toastProps);
    setTimeout(() => setToast(null), 6000);
  };

  const body =
    liveView ? (
      workflow.isError ? (
        <div className="card h-full p-5" role="alert">
          Could not load the saved workflow.
          <button type="button" className="btn btn--secondary ml-3" onClick={workflow.refetch}>Retry</button>
        </div>
      ) : liveState ? (
        <LifecycleStage key={`${system.id}:${viewId}`} system={system} state={liveState}
          view={liveView} files={inputFiles} filesLoading={filesLoading} onFiles={() => setPanel({ kind: "files" })}
          onOpenFile={(file) => setPanel({ kind: "preview", file, returnTo: null })}
          onRequestChanges={(request) => setPanel({ kind: "chat", request, stage: request.stage })}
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
            navigate(`/systems/${system.id}/design/architecture`, {
              state: { startArchitecture: true },
            });
          }}
          onContinueToDesign={() => {
            if (viewId === "model") {
              finishView("model");
              navigate(`/systems/${system.id}/design/architecture`, {
                state: { startArchitecture: true },
              });
              return;
            }

            navigate(`/systems/${system.id}/plan/plan`, {
              state: { startPlan: true },
            });
          }}
        />
      ) : null
    ) : module?.id === "design" ? (
      moduleViews.design[viewId] ? (
        <ModuleView
          view={moduleViews.design[viewId]}
          system={system}
          approved={design.approved}
          onRequestChanges={() => setPanel({ kind: "chat" })}
          onApprove={() => {
            designProgress.write(system.id, (current) => ({
              ...current,
              approved: true,
              approvedAt: Date.now(),
            }));
            finishView("architecture");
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
        <ContextView
          view={moduleViews.context[viewId] ?? ClarificationQuestions}
          system={system}
          inputFilesCount={inputFiles.length}
          inputFiles={inputFiles}
          activeContextRun={contextRun}
          contextFailure={latestContextRun?.status === "failed" ? latestContextRun.message : null}
          workflowReady={Boolean(liveState)}
          workflowFailed={workflow.isError}
          onRetryWorkflow={workflow.refetch}
          onFiles={() => setPanel({ kind: "files" })}
          understandingId={liveState?.artifacts.understanding?.artifact_id}
          contextConversationId={liveState?.artifacts.understanding?.conversation_id}
          contextReviewAction={liveState ? contextReview : undefined}
          canStart={["intake", "context"].includes(liveState?.current_stage ?? system.currentStage)}
          filesLoading={filesLoading}
          filesError={filesError}
          answers={clarificationAnswers}
          onAnswer={answerQuestion}
          completed={isFinished("clarification")}
          onReopen={() => reopenView("clarification")}
          onContinue={() => {
            if (liveState && contextReview.disabled) return;
            finishView(viewId);
            navigate(`/systems/${system.id}/context/${liveState ? contextReview.target : "understanding"}`);
          }}
          onEditAnswers={() =>
            navigate(`/systems/${system.id}/${module.id}/clarification`, {
              state: { editAnswers: true },
            })
          }
          onRequestChanges={() => setPanel({ kind: "chat" })}
          approved={contextApproved}
          onApprove={approveContextPackage}
          onContinueToRequirements={() =>
            navigate(`/systems/${system.id}/requirements/review`)
          }
          onCreatePackage={() => {
            approveUnderstanding(system.id, currentUser.name);
            navigate(
              `/systems/${system.id}/${module.id}/${module.views[2]?.id ?? "package"}`,
              { state: { redraftContextPackage: true } },
            );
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
          filesCount={inputFiles.length}
          error={workflow.isError}
          onRetry={workflow.refetch}
          onViewFiles={() => setPanel({ kind: "files" })}
        />
      );

  return (
    <TabHeaderContext.Provider value={liveView || (module?.id === "context" && viewId === "clarification") ? tabHeaderTargets : null}>
    <div className="chat-layout min-h-dvh bg-page">
      <TopNav navOpen={drawerOpen} onMenuClick={openNav} />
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
            moduleId={module?.id}
            viewId={viewId}
            completedViews={finishedViews}
            doneViewsByModule={doneViewsByModule}
            moduleProgress={effectiveProgressById}
            buildAwaitingApproval={buildAwaitingApproval}
            contextReviewTarget={liveState ? contextReview.target : undefined}
            contextPackageApproved={liveState ? contextReview.packageApproved : undefined}
            workingModuleId={activeWorkflow ? conversationModule.id : null}
            openModuleIds={openModuleIds}
            hiddenModuleIds={[]}
            overallPercent={overallPercent}
            inUse={system.stage === "Live"}
            collapsed={collapsed && !drawerOpen}
            devMode={devMode}
            azureViewId={moduleId === "azure" && AZURE_VIEWS.includes(viewId) ? viewId : null}
          />
        </aside>

        <SidebarToggle collapsed={collapsed} onToggle={toggleCollapsed} />

        <main
          className={`chat-content dock-content min-w-0 flex-1 ${isLifecyclePage ? "flex h-[calc(100dvh-3.5rem)] flex-col" : ""}`}
        >
          <SystemHeader
            onHelperTarget={setTabHeaderTarget}
            onControlsTarget={setTabControlsTarget}
            title={system.name}
            filesCount={inputFiles.length}
            onFiles={() => setPanel({ kind: "files" })}
            moreItems={moreItems}
            conversationOpen={panel?.kind === "chat"}
            onConversation={() =>
              setPanel(panel?.kind === "chat" ? null : { kind: "chat" })
            }
            devMode={devMode}
            completedViews={finishedViews}
            doneViews={doneViewsByModule[module?.id] ?? []}
            contextReviewTarget={liveState ? contextReview.target : undefined}
            contextPackageApproved={liveState ? contextReview.packageApproved : undefined}
            unlockedModuleIds={Object.keys(openModuleIds)}
            moduleId={module?.id}
            viewId={viewId}
            systemId={systemId}
          />

          <div
            className={
              isLifecyclePage
                ? "flex min-h-0 flex-1 flex-col px-4 py-5 sm:px-6 sm:py-6 lg:px-8"
                : "px-4 py-5 sm:px-6 sm:py-6 lg:px-8"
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
          key={`${system.id}:${system.workingVersionId}:${panelStage}:${panel.conversationId ?? ""}:${panel.request?.artifactId ?? ""}:${panel.request?.feedbackId ?? panel.request?.item?.id ?? panel.request?.task?.task_id ?? ""}`}
          system={system}
          stageKey={panelStage}
          moduleName={panelModule.label}
          stageOptions={stageOptions}
          onChangeStage={(stage) => setPanel({ kind: "chat", stage })}
          stageIndex={panelStageIndex}
          stageTotal={countedLifecycleModules.length}
          overallPercent={overallPercent}
          next={nextConversationStep(liveState, conversationModule.id)}
          files={[...inputFiles, ...deliverableLinks]}
          ask={panel?.ask ?? ""}
          request={panel.request}
          workflowState={liveState}
          linkedContext={linkedContext}
          onClearRequest={() => setPanel(panel.returnTo ?? { kind: "chat", stage: panelStage })}
          onRequirementProposal={openRequirementProposal}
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

function ContextView({ view: View, system, onContinue, ...rest }) {
  return <View key={system.id} system={system} onContinue={onContinue} {...rest} />;
}

/** The stages past Plan have no screens yet, so they say so rather than
    borrowing another stage's view. */
function StagePlaceholder({ module, viewId }) {
  const view = module.views.find((entry) => entry.id === viewId);

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <article className="card px-5 py-6 sm:px-6">
        <p className="eyebrow">
          Stage {countedLifecycleModules.findIndex((item) => item.id === module.id) + 1}{" "}
          of {countedLifecycleModules.length} · {module.label}
        </p>
        <h2 className="mt-2 text-[20px] leading-7 font-semibold tracking-[-0.02em] text-ink">
          {view?.label ?? module.label}
        </h2>
        <p className="mt-1.5 max-w-[560px] text-[13px] leading-5 text-ink-2">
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
