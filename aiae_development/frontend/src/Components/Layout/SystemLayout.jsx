import { lazy, Suspense, useCallback, useEffect, useState } from "react";
import { Navigate, useNavigate, useParams } from "react-router-dom";
import TopNav from "./TopNav";
import SystemHeader from "./SystemHeader";
import SystemSidebar from "./SystemSidebar";
import { SidebarToggle } from "./Sidebar";
import ClarificationQuestions from "../System/Context/ClarificationQuestions";
import Understanding from "../System/Context/Understanding";
import ContextPackage from "../System/Context/ContextPackage";
import { useToast } from "../ToastNotifications";
import RequirementReview from "../System/Requirement/RequirementReview";
import useRequirementState, {
  currentDecisions,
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
import { contextInputs, understandingApprovalFor, packageApprovalFor, recordContextAnswer, refreshContextCurrentness, approveUnderstanding, approvePackage } from "../System/Context/contextSnapshots";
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
  documentGroups,
  referenceDocuments,
  repositoryBaseline,
  systems,
  testCasesScreen,
} from "../../data/mockData";
import { AZURE_BOARDS_ENABLED } from "../../config/features";
import { countedLifecycleModules, lifecycleModules } from "../../util/Common";
import { asSource, uniqueSources } from "../../util/intake";
import { intakeProgress } from "../System/Intake/intakeProgress";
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
  const { systemId, moduleId, viewId } = useParams();
  const referenceInputFiles = documentGroups.flatMap((group) =>
    (referenceDocuments[group.id] ?? []).map((file) => ({
      ...asSource(file),
      group: group.title,
    })),
  );
  const navigate = useNavigate();
  const [navOpen, setNavOpen] = useState(false);
  const [navRoute, setNavRoute] = useState(null);
  const currentRoute = `${moduleId}/${viewId}`;
  const drawerOpen = navOpen && navRoute === currentRoute;
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [panel, setPanel] = useState(null);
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
  const intakeState = intakeProgress.use(systemId);
  const inputFiles = uniqueSources([
    ...referenceInputFiles,
    ...(intakeState.sources || []),
  ]);
  const linkedNeed =
    moduleId === "build" ? "build" : moduleId === "test" ? "test" : null;
  const linkedBlockers = linkedNeed ? blockersFor(enablerRecords, linkedNeed) : [];
  const linkedPaused =
    linkedBlockers.length > 0 ||
    (linkedNeed === "build" && !baseline.confirmed);
  const linkedLabel = linkedNeed === "build" ? "Build" : "Testing";

  const contextState = contextProgress.use(systemId);
  const contextSystem = systems.find((item) => item.id === systemId);
  const contextSources = contextInputs(systemId);
  const understandingApproval = contextSystem && understandingApprovalFor(contextSystem, contextState, contextSources);
  const contextApproval = contextSystem && packageApprovalFor(contextSystem, contextState, contextSources);
  const contextApproved = Boolean(contextApproval);
  const clarificationAnswers = contextState.answers;
  const finishedViews = contextState.finished.filter((id) => id === "understanding" ? understandingApproval : id === "package" ? contextApproved : true);
  useEffect(() => { refreshContextCurrentness(systemId); }, [systemId, contextState, intakeState]);
  const closeNav = useCallback(() => setNavOpen(false), []);

  const openNav = () => {
    setNavRoute(currentRoute);
    setNavOpen(true);
  };

  const answerQuestion = useCallback(
    (questionKey, option) => recordContextAnswer(systemId, questionKey, option),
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

  const system = systems.find((item) => item.id === systemId);
  if (!system) return <Navigate to="/systems" replace />;
  const onSettings = moduleId === "settings";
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
  const currentStage =
    unfinishedIndex === -1
      ? (rawStageProgress[rawStageProgress.length - 1] ?? null)
      : rawStageProgress[unfinishedIndex];
  const upcomingStage =
    unfinishedIndex === -1
      ? null
      : (rawStageProgress[unfinishedIndex + 1] ?? null);

  const currentStageModule = currentStage
    ? lifecycleModules.find((item) => item.id === currentStage.id)
    : null;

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

  /** How far the stage being read has got. */
  const modulePercent = effectiveProgressById[module?.id] ?? 0;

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

  /**
   * The stage the system is in.
   *
   * Inside a stage it is that stage; on the system home it is the stage being
   * worked on, so the header never says "Context" while the work is further
   * along than that.
   */
  const statusModule = module ?? currentStageModule ?? currentModule;
  const statusPercent =
    moduleIndex < 0
      ? 100
      : module
        ? modulePercent
        : (effectiveProgressById[statusModule?.id] ?? 0);

  const statusLabel = `${statusModule.label} · ${
    moduleIndex < 0 ? "in use" : `${statusPercent}%`
  }`;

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
      label: "System home",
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

  const nextViewId = module?.views[1]?.id ?? "clarification";

  const isPackage = module?.id === "context" && viewId === "package";

  const panelDecision = panel?.decisionId
    ? (currentDecisions(requirements.questions).find(
      (decision) => decision.id === panel.decisionId,
    ) ?? null)
    : null;

  /* Every system is created new, so the baseline step records Not applicable
     before requirements review opens. */
  const baselineLocked =
    module?.id === "requirements" && !devMode && !repository.baselineVerified;

  const showToast = (toastProps) => {
    setToast(toastProps);
    setTimeout(() => setToast(null), 6000);
  };

  const body =
    baselineLocked ? (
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
          onContinueToModel={() => {
            finishView("flow");
            navigate(`/systems/${system.id}/data/model`, {
              state: { startErd: true },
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
          answers={clarificationAnswers}
          onAnswer={answerQuestion}
          completed={isFinished("clarification")}
          onReopen={() => reopenView("clarification")}
          onContinue={() => {
            finishView(viewId);
            navigate(`/systems/${system.id}/${module.id}/${nextViewId}`);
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
          moduleName={currentStage?.label ?? currentModule.label}
          stageIndex={
            currentStage ? rawStageProgress.indexOf(currentStage) + 1 : 1
          }
          stageTotal={countedLifecycleModules.length}
          modulePercent={overallPercent}
          stages={stageProgress}
          completedStages={completedStages}
          upcomingStage={upcomingStage}
          nextView={
            currentStage && currentStageModule
              ? {
                  module: currentStage.id,
                  view: currentStageModule.views?.[0]?.id,
                }
              : null
          }
          onViewFiles={() => setPanel({ kind: "files" })}
        />
      );

  return (
    <div className="min-h-dvh bg-page">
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
          className={`min-w-0 flex-1 ${isPackage ? "flex flex-col lg:h-[calc(100dvh-3.5rem)]" : ""}`}
        >
          <SystemHeader
            title={system.name}
            filesCount={inputFiles.length}
            onFiles={() => setPanel({ kind: "files" })}
            moreItems={moreItems}
            conversationOpen={panel?.kind === "chat"}
            onConversation={() =>
              setPanel({ kind: panel?.kind === "chat" ? null : "chat" })
            }
            status={{
              name: statusModule.label,
              percent: statusPercent,
              inUse: moduleIndex < 0,
              tone: moduleIndex < 0 ? "success" : "blue",
              title: statusLabel,
            }}
            devMode={devMode}
            completedViews={finishedViews}
            doneViews={doneViewsByModule[module?.id] ?? []}
            unlockedModuleIds={Object.keys(openModuleIds)}
            moduleId={module?.id}
            viewId={viewId}
            systemId={systemId}
          />

          <div
            className={
              isPackage
                ? "min-h-0 flex-1 px-4 py-5 sm:px-6 sm:py-6 lg:overflow-y-auto lg:px-8 lg:pb-16"
                : "px-4 py-5 sm:px-6 sm:py-6 lg:px-8"
            }
          >
            {!devMode && linkedPaused ? (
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
          onClose={() => setPanel(null)}
          onPreview={(file) => setPanel({ kind: "preview", file })}
        />
      )}

      {panel?.kind === "chat" && (
        <ConversationPanel
          system={system}
          moduleName={currentModule.label}
          stageIndex={moduleIndex + 1}
          stageTotal={countedLifecycleModules.length}
          modulePercent={moduleIndex < 0 ? 100 : modulePercent}
          decision={panelDecision}
          ask={panel?.ask ?? ""}
          onAnswerDecision={(questionId, value) =>
            value === null
              ? requirements.reopenQuestion(questionId)
              : requirements.answerQuestion(questionId, value)
          }
          onClose={() => setPanel(null)}
          onOpenHistory={() => setPanel({ kind: "history" })}
        />
      )}

      {panel?.kind === "history" && (
        <ConversationHistory
          system={system}
          conversations={[]}
          onClose={() => setPanel(null)}
          onStartNew={() => setPanel({ kind: "chat" })}
        />
      )}

      {panel?.kind === "preview" && (
        <FilePreview
          file={panel.file}
          onClose={() => setPanel({ kind: "files" })}
          onViewUnderstanding={() =>
            navigate(`/systems/${system.id}/context/clarification`)
          }
        />
      )}
    </div>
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
