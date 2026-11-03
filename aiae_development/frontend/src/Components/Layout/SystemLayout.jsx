import { lazy, Suspense, useCallback, useEffect, useState } from "react";
import { Navigate, useNavigate, useParams } from "react-router-dom";
import TopNav from "./TopNav";
import SystemHeader from "./SystemHeader";
import SystemSidebar from "./SystemSidebar";
import { SidebarToggle } from "./Sidebar";
import ClarificationQuestions from "../System/Context/ClarificationQuestions";
import Understanding from "../System/Context/Understanding";
import ContextPackage from "../System/Context/ContextPackage";
import RequirementReview from "../System/Requirement/RequirementReview";
import useRequirementState, {
  currentDecisions,
} from "../System/Requirement/useRequirementState";
import {
  dataStagePercent,
  flowProgress,
  mappingProgress,
  modelProgress,
  syntheticProgress,
} from "../System/Data/dataProgress";
import {
  designProgress,
  prototypeProgress,
} from "../Design/designProgress";
import SystemOverview from "../System/SystemOverview";
import SystemSettings from "../System/SystemSettings";
import FilesPanel from "../System/FilesPanel";
import FilePreview from "../System/FilePreview";
import ConversationPanel from "../System/ConversationPanel";
import ConversationHistory from "../System/ConversationHistory";
import Toast from "../../util/Toast";
import PageLoader from "../../util/PageLoader";
import { contextProgress } from "../System/Context/contextProgress";
import { useDevMode } from "../../hooks/useDevMode";
import BuildPlan, {
  planProgress,
  planStagePercent,
} from "../System/Plan/BuildPlan";
import Coding, { codingRunProgress } from "../System/Build/Coding";
import BuildSandbox, { sandboxRunProgress } from "../System/Build/BuildSandbox";
import SampleDataGenerator, {
  sampleDataProgress,
} from "../System/Build/SampleDataGenerator";
import ReviewAndApprove, {
  approvedWhen,
  codeReviewProgress,
} from "../System/Build/ReviewAndApprove";
import Testing, { demoProgress, testStagePercent } from "../System/Test/Testing";
import EvidenceReport from "../System/Test/EvidenceReport";
import Handover, {
  handoverProgress,
  handoverStagePercent,
} from "../System/Handover/Handover";
import {
  metlifeProgress,
  openCorrections,
} from "../System/MetLife/metlifeProgress";

import {
  ClockIcon,
  Cog6ToothIcon,
  FolderOpenIcon,
  HomeIcon,
  ShareIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import {
  documentGroups,
  referenceDocuments,
  repositoryBaseline,
  systems,
  testCasesScreen,
  timeAndBudgetEstimate,
} from "../../data/mockData";
import TimeAndBudget from "../System/Plan/TimeAndBudget";
import { countedLifecycleModules, lifecycleModules } from "../../util/Common";
import { asSource, uniqueSources } from "../../util/intake";
import { intakeProgress } from "../System/Intake/intakeProgress";
import TestCases from "../System/Requirement/TestCases";
import RepositoryBaseline from "../System/Requirement/RepositoryBaseline";
import {
  repositoryProgress,
  verifyBaseline,
} from "../System/Requirement/repositoryProgress";
import { testCasesProgress } from "../System/Requirement/testCasesProgress";
import TaskPipeline from "../System/Build/TaskPipeline";
import EnablerReadiness from "../System/EnablerReadiness";
import {
  addStage04Needs,
  blockersFor,
  enablerStore,
  enablerSummary,
} from "../System/enablerProgress";

const Sources = lazy(() => import("../System/Data/Sources"));
const Boards = lazy(() => import("../AzureBoards/Boards"));
const FieldMapping = lazy(() => import("../System/Data/FieldMapping"));
const DataFlow = lazy(() => import("../System/Data/DataFlow"));
const ERDiagram = lazy(() => import("../System/Data/ERDiagram"));
const SyntheticData = lazy(() => import("../System/Data/SyntheticData"));
const Demonstration = lazy(() => import("../System/Test/Demonstration"));
const Architecture = lazy(() => import("../System/Design/Architecture"));
const PrototypeAndVersions = lazy(
  () => import("../System/Design/PrototypeAndVersions"),
);

// MetLife validation and Corrections only exist after handoff, so neither is
// needed to open a system.
const TestScenarios = lazy(() => import("../System/Plan/TestScenarios"));
const MetLifeValidation = lazy(() => import("../System/MetLife/MetLifeValidation"));
const Corrections = lazy(() => import("../System/MetLife/Corrections"));

const COLLAPSE_KEY = "aiae-system-sidebar-collapsed";
const ICON = { strokeWidth: 1.75 };
const CONTEXT_VIEWS = ["clarification", "understanding", "package"];
const AZURE_VIEWS = ["boards"];
/** Where each Design step hands on to; the last two steps have their own sign-offs. */
const DESIGN_NEXT = {
  architecture: "prototype",
};

const referenceInputFiles = documentGroups.flatMap((group) =>
  (referenceDocuments[group.id] ?? []).map((file) => ({
    ...asSource(file),
    group: group.title,
  })),
);

const readCollapsed = () => {
  try {
    return localStorage.getItem(COLLAPSE_KEY) === "1";
  } catch {
    return false;
  }
};

export default function SystemLayout() {
  const { systemId, moduleId, viewId } = useParams();
  const navigate = useNavigate();
  const [navOpen, setNavOpen] = useState(false);
  const [navRoute, setNavRoute] = useState(null);
  const currentRoute = `${moduleId}/${viewId}`;
  const drawerOpen = navOpen && navRoute === currentRoute;
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [panel, setPanel] = useState(null);
  const [toast, setToast] = useState(null);
  const { on: devMode } = useDevMode();
  const requirements = useRequirementState(systemId);
  const repository = repositoryProgress.use(systemId);
  const testCases = testCasesProgress.use(systemId);
  const flowApproved = flowProgress.use(systemId).approved;
  const mapping = mappingProgress.use(systemId);
  const model = modelProgress.use(systemId);
  const synthetic = syntheticProgress.use(systemId);
  const demo = demoProgress.use(systemId);
  const design = designProgress.use(systemId);
  const prototype = prototypeProgress.use(systemId);
  const plan = planProgress.use(systemId);
  const coding = codingRunProgress.use(systemId);
  const codeReview = codeReviewProgress.use(systemId);
  const sandbox = sandboxRunProgress.use(systemId);
  const sampleData = sampleDataProgress.use(systemId);
  const metlife = metlifeProgress.use(systemId);
  const handoff = handoverProgress.use(systemId);
  const enablerState = enablerStore.use(systemId);
  const { records: enablerRecords, baseline } = enablerState;
  const intakeState = intakeProgress.use(systemId);
  const inputFiles = uniqueSources([
    ...referenceInputFiles,
    ...(intakeState.sources || []),
  ]);
  const enablerInfo = enablerSummary(enablerRecords);
  const linkedNeed =
    moduleId === "build"
      ? "build"
      : moduleId === "test"
        ? viewId === "demo"
          ? "demo"
          : "test"
        : null;
  const linkedBlockers = linkedNeed ? blockersFor(enablerRecords, linkedNeed) : [];
  const linkedPaused =
    linkedBlockers.length > 0 ||
    (linkedNeed === "build" && !baseline.confirmed);
  const linkedLabel =
    linkedNeed === "build"
      ? "Build"
      : linkedNeed === "demo"
        ? "Demonstration"
        : "Testing";

  const {
    finished: finishedViews,
    visited: visitedViews,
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
    if (moduleId !== "context" || !CONTEXT_VIEWS.includes(viewId)) return;

    contextProgress.write(systemId, (current) =>
      current.visited.includes(viewId)
        ? current
        : { ...current, visited: [...current.visited, viewId] },
    );
  }, [moduleId, viewId, systemId]);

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
    contextProgress.write(systemId, (current) => ({
      ...current,
      approved: true,
    }));
    setToast({
      tone: "success",
      title: "Context Package approved!",
      text: "Preparing requirements from the approved package…",
    });
    setTimeout(() => setToast(null), 6000);
  }, [systemId]);

  const system = systems.find((item) => item.id === systemId);
  if (!system) return <Navigate to="/systems" replace />;
  const onSettings = moduleId === "settings";
  const onEnablers = moduleId === "enablers";
  const module = onSettings || onEnablers
    ? null
    : lifecycleModules.find((item) => item.id === moduleId);

  const hasView = module?.views.some((view) => view.id === viewId);

  const viewIndex = module
    ? module.views.findIndex((view) => view.id === viewId)
    : -1;

  const isFinished = (candidateId) => finishedViews.includes(candidateId);
  const isVisited = (candidateId) => visitedViews.includes(candidateId);

  const followsAFinishedStep = (index) =>
    index > 0 && isFinished(module?.views[index - 1]?.id);

  /* Which views have had their work actually completed, per stage.
     A tick says "this was done", so it comes from each stage's own record of
     completion — never from where the reader is standing or which view they
     opened first. It therefore reads the same going forwards or back, and in
     dev mode or out of it. */
  const designDoneViews = [
    design.approved && "architecture",
    prototype.approved && "prototype",
  ].filter(Boolean);
  const doneViewsByModule = {
    context: CONTEXT_VIEWS.filter(isFinished),
    requirements: [
      requirements.approved && "review",
      testCases.locked && "cases",
    ].filter(Boolean),
    data: [
      isFinished("sources") && "sources",
      mapping.approved && "mapping",
      flowApproved && "flow",
      model.approved && "model",
      synthetic.accepted && "synthetic",
    ].filter(Boolean),
    design: designDoneViews,
    plan: [
      plan.approved && "plan",
      plan.budgetApproved && "budget",
      plan.approved && plan.budgetApproved && "tests",
    ].filter(Boolean),
    build: [
      coding.done && "coding",
      codeReview.approved && "review",
      isFinished("pipeline") && "pipeline",
      sandbox.done && "sandbox",
      sampleData.done && "test-data",
    ].filter(Boolean),
    test: ["running", "evidence", "demo"].filter(isFinished),
    handover: ["readiness"].filter(isFinished),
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
    /* Approving the requirements is not the end of the stage: the QA Lead
       still has to lock the test cases before Data design opens. */
    requirements:
      requirements.approved && !testCases.locked
        ? Math.min(requirements.percent, 90)
        : requirements.percent,
    data: dataStagePercent(systemId),
    /* Design is only done once every step has been signed off. */
    design: Math.round(
      (designDoneViews.length /
        (lifecycleModules.find((item) => item.id === "design")?.views.length ||
          1)) *
        100,
    ),
    plan: planStagePercent(systemId),
    build: sampleData.done
      ? 100
      : sandbox.done
        ? 75
        : codeReview.approved
          ? 50
          : coding.done
            ? 25
            : 0,
    /* Approving Testing alone is not the end of the stage: the test report and
       the demonstration still follow. */
    test: isFinished("running")
      ? demo.ready
        ? testStagePercent(systemId)
        : Math.min(testStagePercent(systemId), 90)
      : Math.min(testStagePercent(systemId), 50),
    handover: handoverStagePercent(systemId),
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

  /** Corrections only appear once MetLife has recorded an applicable POC
      correction. Once it is closed the module hides again, unless you are
      still inside it. */
  const hasChange =
    openCorrections(metlife).length > 0 || module?.id === "corrections";

  const openModuleIds = (
    devMode ? lifecycleModules : countedLifecycleModules
  ).reduce((open, item, index) => {
    const previousFinished = Object.values(open).every(
      (progress) => progress >= 100,
    );

    if (!devMode && index > 0 && !previousFinished) return open;

    return { ...open, [item.id]: moduleProgressById[item.id] ?? 0 };
  }, {});

  /** MetLife validation opens once the candidate has been handed to MetLife;
      it runs alongside AIAE's work, not after it. */
  if (handoff.released) openModuleIds.metlife = 0;
  if (!devMode && !hasChange) delete openModuleIds.corrections;
  if (!hasChange) delete openModuleIds.corrections;

  const firstOpenModule =
    countedLifecycleModules.find(
      (item) => openModuleIds[item.id] !== undefined,
    ) ?? countedLifecycleModules[0];

  if (moduleId === "azure" && !AZURE_VIEWS.includes(viewId)) {
    return <Navigate to={`/systems/${system.id}/azure/boards`} replace />;
  }

  if (
    moduleId &&
    !onSettings &&
    !onEnablers &&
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

  const systemTabs = [
    {
      id: "overview",
      label: "Overview",
      onSelect: () => navigate(`/systems/${system.id}`),
    },
    {
      id: "enablers",
      label: "Enabler readiness",
      onSelect: () => navigate(`/systems/${system.id}/enablers`),
    },
    {
      id: "settings",
      label: "Settings",
      onSelect: () => navigate(`/systems/${system.id}/settings`),
    },
  ];

  const onAzure = moduleId === "azure" && AZURE_VIEWS.includes(viewId);

  const tabs =
    moduleId === "azure"
      ? AZURE_VIEWS.map((tab) => ({
        id: tab,
        label: "Boards",
        done: false,
        locked: false,
        onSelect: () => navigate(`/systems/${system.id}/azure/${tab}`),
      }))
      : module
        ? module.views.map((view, index) => ({
      id: view.id,
      label: view.label,
      done: (doneViewsByModule[module.id] ?? []).includes(view.id),
      // Monitor's views are not steps in a sequence: once Connections is set up
      // every one of them is open, whichever you are on. Until then only
      // Connections is.
      locked:
        module.id === "metlife" || module.id === "corrections"
          ? false
          : module.id === "requirements"
            ? /* "review" is also a Build view id, so its finished flag cannot
                 say whether the requirements are signed off. */
              !devMode &&
              index > viewIndex &&
              (!repository.baselineVerified || !requirements.approved)
            : !devMode &&
            index > viewIndex &&
            !isFinished(view.id) &&
            !isVisited(view.id) &&
            !followsAFinishedStep(index),
        onSelect: () =>
          navigate(`/systems/${system.id}/${module.id}/${view.id}`),
      }))
    : systemTabs;

  const activeTab = module
    ? viewId
    : moduleId
      ? moduleId === "azure"
        ? viewId
        : onEnablers
          ? "enablers"
          : "settings"
      : "overview";

  const stage =
    onEnablers
      ? {
        index: 0,
        total: 0,
        name: "Enabler readiness",
        description:
          "Access, registration and environments MetLife provides. Open from every stage; only the work an item is needed before pauses.",
      }
      : moduleId === "azure"
      ? {
        index: 0,
        total: 0,
        name: "AIAE Boards",
        description:
          "Backlog and sprint boards synced from the Azure DevOps project behind this system.",
      }
      : module
        ? {
          index: moduleIndex + 1,
          total: countedLifecycleModules.length,
          name: module.label,
          description:
            module.viewDescriptions?.[viewId] ?? module.description,
        }
        : null;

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
    requirements: { review: RequirementReview, cases: TestCases },
    design: {
      architecture: Architecture,
      prototype: PrototypeAndVersions,
    },
    data: {
      sources: Sources,
      mapping: FieldMapping,
      flow: DataFlow,
      model: ERDiagram,
      synthetic: SyntheticData,
    },
    plan: {
      plan: BuildPlan,
      budget: TimeAndBudget,
      tests: TestScenarios
    },
    build: {
      coding: Coding,
      review: ReviewAndApprove,
      pipeline: TaskPipeline,
      sandbox: BuildSandbox,
      "test-data": SampleDataGenerator,
    },
    test: {
      running: Testing,
      demo: Demonstration,
      evidence: EvidenceReport
    },
    handover: {
      readiness: Handover
    },
    metlife: {
      registration: MetLifeValidation,
      onboard: MetLifeValidation,
      pr: MetLifeValidation,
      sitqa: MetLifeValidation,
      uat: MetLifeValidation,
    },
    corrections: {
      scope: Corrections,
      fix: Corrections,
      recheck: Corrections,
      candidate: Corrections,
      retest: Corrections,
    },
  };

  const nextViewId = module?.views[1]?.id ?? "clarification";

  const isPackage = module?.id === "context" && viewId === "package";

  const panelDecision = panel?.decisionId
    ? (currentDecisions(requirements.questions).find(
      (decision) => decision.id === panel.decisionId,
    ) ?? null)
    : null;

  /* Requirements are drafted from the repository, so until its baseline is
     verified the stage shows that step instead of the requirements. */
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
        onConnected={() =>
          showToast({ tone: "success", ...repositoryBaseline.connectedToast })
        }
        onVerify={() => {
          verifyBaseline(system.id);
          showToast({
            tone: "success",
            ...(repository.scope === "new"
              ? repositoryBaseline.scope.naToast
              : repositoryBaseline.verifiedToast),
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
          onRequestChanges={() => setPanel({ kind: "chat" })}
          onContinue={() => {
            /* Review hands on to the test cases; the test cases hand on to Data. */
            navigate(
              viewId === "review"
                ? `/systems/${system.id}/requirements/cases`
                : `/systems/${system.id}/data/sources`,
            );
          }}
          onApprove={() => {
            showToast({ tone: "success", ...testCasesScreen.gate.approvedToast });
            navigate(`/systems/${system.id}/data/sources`);
          }}
        />
      ) : null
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
          protectionChecked={model.protection}
          onToggleProtection={(itemId) =>
            modelProgress.write(system.id, (current) => ({
              ...current,
              protection: current.protection.includes(itemId)
                ? current.protection.filter((id) => id !== itemId)
                : [...current.protection, itemId],
            }))
          }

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

            if (viewId === "synthetic") {
              syntheticProgress.write(system.id, (current) => ({
                ...current,
                accepted: true,
              }));
              finishView("synthetic");
              setToast({
                tone: "success",
                title: "Synthetic dataset accepted!",
                text: "Data is signed off. Building the architecture now.",
              });
              setTimeout(() => setToast(null), 6000);
              navigate(`/systems/${system.id}/design/architecture`, {
                state: { startArchitecture: true },
              });
              return;
            }

            modelProgress.write(system.id, { approved: true });
            finishView("model");
            setToast({
              tone: "success",
              title: "Data Model approved!",
              text: "Next, AIAE shows the synthetic dataset and mock contracts for acceptance.",
            });
            setTimeout(() => setToast(null), 6000);
            navigate(`/systems/${system.id}/data/synthetic`);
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
              navigate(`/systems/${system.id}/data/synthetic`);
              return;
            }

            navigate(`/systems/${system.id}/design/architecture`, {
              state: { startArchitecture: true },
            });
          }}
        />
      ) : null
    ) : module?.id === "design" ? (
      moduleViews.design[viewId] ? (
        <ModuleView
          view={moduleViews.design[viewId]}
          system={system}
          approved={viewId === "architecture" ? design.approved : prototype.approved}
          onRequestChanges={() => setPanel({ kind: "chat" })}
          onApprove={() => {
            if (viewId === "architecture") {
              designProgress.write(system.id, { approved: true });
              finishView("architecture");
              addStage04Needs(system.id);
              setToast({
                tone: "success",
                title: "Architecture approved!",
                text: "The exact access it needs is now in Enabler readiness for MetLife to raise.",
              });
              setTimeout(() => setToast(null), 6000);
              navigate(`/systems/${system.id}/design/prototype`);
              return;
            }

            prototypeProgress.write(system.id, { approved: true });
            finishView("prototype");
            setToast({
              tone: "success",
              title: "Prototype approved!",
              text: "Design is signed off. Creating the build plan now.",
            });
            setTimeout(() => setToast(null), 6000);
            navigate(`/systems/${system.id}/plan/plan`, {
              state: { startPlan: true },
            });
          }}
          /* Architecture -> Prototype. */
          onContinue={() => {
            const next = DESIGN_NEXT[viewId];

            finishView(viewId);
            if (next) navigate(`/systems/${system.id}/design/${next}`);
          }}
        />
      ) : null
    ) : module?.id === "plan" ? (
      moduleViews.plan[viewId] ? (
        <ModuleView
          view={moduleViews.plan[viewId]}
          system={system}
          approved={
            plan.approved
              ? { by: "Technical Lead and Business Owner", version: 1, at: plan.approvedAt }
              : false
          }
          estimate={{
            ...timeAndBudgetEstimate,
            status: plan.budgetApproved ? "approved" : "pending",
          }}
          onRequestChanges={() => setPanel({ kind: "chat" })}
          onApprove={() => {
            /* Plan -> Time & Budget -> Test scenarios. The estimate is signed
               off on its own, so approving the plan lands on it first; once it
               is approved the test cases run and the scenarios open. */
            const goToScenarios = () => {
              finishView("tests");
              navigate(`/systems/${system.id}/plan/tests`, {
                state: { startCases: true },
              });
            };

            if (viewId === "budget") {
              planProgress.write(system.id, (state) => ({
                ...state,
                budgetApproved: true,
              }));
              finishView("budget");
              setToast({
                tone: "success",
                title: "Time and budget approved!",
                text: plan.approved
                  ? "Running every test case before you review the scenarios."
                  : "Approve the build plan to continue.",
              });
              setTimeout(() => setToast(null), 6000);

              if (plan.approved) goToScenarios();
              else navigate(`/systems/${system.id}/plan/plan`);
              return;
            }

            planProgress.write(system.id, (state) => ({
              ...state,
              created: true,
              testsCreated: true,
              approved: true,
              approvedAt: Date.now(),
            }));
            finishView("plan");
            setToast({
              tone: "success",
              title: "Build plan approved!",
              text: plan.budgetApproved
                ? "Running every test case before you review the scenarios."
                : "Next, review the time and budget estimate.",
            });
            setTimeout(() => setToast(null), 6000);

            if (plan.budgetApproved) goToScenarios();
            else navigate(`/systems/${system.id}/plan/budget`);
          }}
          onContinue={() =>
            navigate(`/systems/${system.id}/plan/tests`, {
              state: { startCases: true },
            })
          }
          onReopen={() => {
            planProgress.write(system.id, (state) => ({
              ...state,
              approved: false,
              approvedAt: null,
              budgetApproved: false,
            }));
            setToast({
              tone: "warning",
              title: "Plan reopened",
              text: "The tasks and scenarios are open for changes again.",
            });
            setTimeout(() => setToast(null), 6000);
          }}
          onStartBuild={() =>
            plan.budgetApproved
              ? navigate(`/systems/${system.id}/build/coding`, {
                  state: { startCoding: true },
                })
              : navigate(`/systems/${system.id}/plan/budget`)
          }
        />
      ) : null
    ) : module?.id === "build" ? (
      moduleViews.build[viewId] ? (
        <ModuleView
          view={moduleViews.build[viewId]}
          system={system}
          approved={
            codeReview.approved
              ? {
                by: "AIAE Technical Reviewer",
                version: "v1",
                when: approvedWhen(codeReview.approvedAt),
              }
              : false
          }
          onRequestChanges={() => setPanel({ kind: "chat" })}
          onApprove={() => {
            codeReviewProgress.write(system.id, (current) => ({
              ...current,
              approved: true,
              approvedAt: Date.now(),
            }));
            finishView("review");
            setToast({
              tone: "success",
              title: "Code changes approved!",
              text: "Next, check the task pipeline, then create the development environment.",
            });
            setTimeout(() => setToast(null), 6000);
          }}
          onContinue={() => {
            /* Every Build screen hands off to the next one — review to the task
               pipeline, pipeline to the development environment, sandbox to the synthetic data
               generator — and the last one hands off to the first screen of the
               module after Build. */
            if (viewId === "pipeline") finishView("pipeline");

            const next =
              module.views[module.views.findIndex((view) => view.id === viewId) + 1];

            if (next) navigate(`/systems/${system.id}/build/${next.id}`);
            else
              navigate(`/systems/${system.id}/test/running`, {
                state: { startTesting: true },
              });
          }}
          onContinueToDev={() => {
            finishView("pipeline");
            navigate(`/systems/${system.id}/build/sandbox`);
          }}
          onReCode={() =>
            codingRunProgress.write(system.id, (current) => ({
              ...current,
              step: 0,
              done: false,
              stopped: false,
              startedAt: Date.now(),
              finishedAt: null,
            }))
          }
        />
      ) : null
    ) : module?.id === "test" ? (
      moduleViews.test[viewId] ? (
        <ModuleView
          view={moduleViews.test[viewId]}
          system={system}
          onRequestChanges={() => setPanel({ kind: "chat" })}
          onApproveTesting={() => {
            finishView("running");
            setToast({
              tone: "success",
              title: "Testing approved!",
              text: "The test report is being prepared for the reviewers.",
            });
            setTimeout(() => setToast(null), 6000);
            navigate(`/systems/${system.id}/test/evidence`, {
              state: { startEvidence: true },
            });
          }}
          onReady={() => {
            finishView("demo");
            setToast({
              tone: "success",
              title: "Candidate cleared to package!",
              text: "Next, package the candidate for MetLife-led validation.",
            });
            setTimeout(() => setToast(null), 6000);
          }}
          onApproveEvidence={() => {
            finishView("evidence");
            setToast({
              tone: "success",
              title: "Test report approved!",
              text: "Next, demonstrate the candidate and record feedback.",
            });
            setTimeout(() => setToast(null), 6000);
          }}
        />
      ) : null
    ) : module?.id === "handover" ? (
      moduleViews.handover[viewId] ? (
        <ModuleView
          view={moduleViews.handover[viewId]}
          system={system}
          onRequestChanges={() => setPanel({ kind: "chat" })}
          onApproveHandover={() => {
            finishView("readiness");
            setToast({
              tone: "success",
              title: "Candidate handed to MetLife!",
              text: "AIAE initial generation ends here. MetLife leads SIT, QA and UAT.",
            });
            setTimeout(() => setToast(null), 6000);
          }}
        />
      ) : null
    )
      : module?.id === "metlife" ? (
        moduleViews.metlife[viewId] ? (
          <ModuleView
            view={moduleViews.metlife[viewId]}
            system={system}
            viewId={viewId}
          />
        ) : null
      ) : module?.id === "corrections" ? (
        moduleViews.corrections[viewId] ? (
          <ModuleView
            view={moduleViews.corrections[viewId]}
            system={system}
            viewId={viewId}
          />
        ) : null
      ) : module?.id === "context" ? (
        <ContextView
          view={moduleViews.context[viewId] ?? ClarificationQuestions}
          system={system}
          answers={clarificationAnswers}
          onAnswer={answerQuestion}
          completed={isFinished("clarification")}
          onReopen={() => reopenView("clarification")}
          onContinue={() => {
            finishView(viewId);
            finishView(nextViewId);
            navigate(`/systems/${system.id}/${module.id}/${nextViewId}`);
          }}
          onEditAnswers={() =>
            navigate(`/systems/${system.id}/${module.id}/clarification`)
          }
          onRequestChanges={() => setPanel({ kind: "chat" })}
          approved={contextApproved}
          onApprove={approveContextPackage}
          onContinueToRequirements={() =>
            navigate(`/systems/${system.id}/requirements/review`)
          }
          onCreatePackage={() => {
            finishView("understanding");
            finishView("package");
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
      ) : onEnablers ? (
        <EnablerReadiness system={system} />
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
          className={`fixed top-14 bottom-0 left-0 z-50 shrink-0 overflow-y-auto overflow-x-hidden border-r border-line bg-sidebar pt-3 pr-2 pb-3 pl-2 transition-[width,transform] duration-200 ease-out lg:sticky lg:top-14 lg:z-auto lg:h-[calc(100dvh-3.5rem)] lg:translate-x-0 ${rail ? "w-14" : "w-[264px] max-w-[85vw] lg:max-w-none"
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
            visitedViews={visitedViews}
            moduleProgress={effectiveProgressById}
            openModuleIds={openModuleIds}
            hiddenModuleIds={hasChange ? [] : ["corrections"]}
            overallPercent={overallPercent}
            inUse={system.stage === "Live"}
            collapsed={collapsed && !drawerOpen}
            devMode={devMode}
            azureViewId={moduleId === "azure" && AZURE_VIEWS.includes(viewId) ? viewId : null}
            enablerView={onEnablers}
            enablerBadge={{
              open: enablerInfo.open,
              expiring: enablerInfo.expiring + enablerInfo.expired,
            }}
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
            tabs={tabs}
            activeTab={activeTab}
            stage={stage}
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
              </div>
            ) : (
              body
            )}
          </div>
        </main>
      </div>

      {toast && (
        <Toast
          tone={toast.tone}
          title={toast.title}
          text={toast.text}
          onClose={() => setToast(null)}
        />
      )}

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
  return <View system={system} onContinue={onContinue} {...rest} />;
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
