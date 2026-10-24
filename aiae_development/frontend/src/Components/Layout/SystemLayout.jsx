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
import Testing, { testStagePercent } from "../System/Test/Testing";
import EvidenceReport from "../System/Test/EvidenceReport";
import Connections, {
  useConnectionsReady,
} from "../System/Monitor/Connections";
import UserTesting, { uatStagePercent } from "../System/UT/UserTesting";
import Handover, { handoverStagePercent } from "../System/Handover/Handover";
import {
  answeredCount,
  answerQuestion as answerChangeQuestion,
  changeStagePercent,
  defFor,
  fill,
  latest,
  openChange,
  scopeApproved,
  sendScopeMessage,
  signedOff,
  useChanges,
} from "../../util/changeKit";

import {
  ClockIcon,
  Cog6ToothIcon,
  FolderOpenIcon,
  HomeIcon,
  ShareIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import {
  countedLifecycleModules,
  documentGroups,
  lifecycleModules,
  referenceDocuments,
  systems,
} from "../../data/mockData";

const Sources = lazy(() => import("../System/Data/Sources"));
const Boards = lazy(() => import("../AzureBoards/Boards"));
const FieldMapping = lazy(() => import("../System/Data/FieldMapping"));
const DataFlow = lazy(() => import("../System/Data/DataFlow"));
const ERDiagram = lazy(() => import("../System/Data/ERDiagram"));
const Architecture = lazy(() => import("../System/Design/Architecture"));
const PrototypeAndVersions = lazy(
  () => import("../System/Design/PrototypeAndVersions"),
);

// Monitor draws its charts with a charting library, and Change is only reached
// from a monitoring suggestion, so neither is needed to open a system.
const TestScenarios = lazy(() => import("../System/Plan/TestScenarios"));
const Overview = lazy(() => import("../System/Monitor/Overview"));
const SystemHealth = lazy(() => import("../System/Monitor/SystemHealth"));
const CampaignPerformance = lazy(() => import("../System/Monitor/CampaignPerformance"));
const ChangeScope = lazy(() => import("../System/Change/ChangeScope"));
const ChangeBuildTest = lazy(() => import("../System/Change/ChangeBuildTest"));
const ChangeUserCheck = lazy(() => import("../System/Change/ChangeUserCheck"));
const ChangeRelease = lazy(() => import("../System/Change/ChangeRelease"));

const COLLAPSE_KEY = "aiae-system-sidebar-collapsed";
const ICON = { strokeWidth: 1.75 };
const CONTEXT_VIEWS = ["clarification", "understanding", "package"];
const AZURE_VIEWS = ["boards"];

const inputFiles = documentGroups.flatMap((group) =>
  (referenceDocuments[group.id] ?? []).map((file) => ({
    ...file,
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
  const flowApproved = flowProgress.use(systemId).approved;
  const mapping = mappingProgress.use(systemId);
  const model = modelProgress.use(systemId);
  const design = designProgress.use(systemId);
  const prototype = prototypeProgress.use(systemId);
  const plan = planProgress.use(systemId);
  const coding = codingRunProgress.use(systemId);
  const codeReview = codeReviewProgress.use(systemId);
  const sandbox = sandboxRunProgress.use(systemId);
  const sampleData = sampleDataProgress.use(systemId);
  const monitorReady = useConnectionsReady(systemId);
  useChanges(systemId);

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
  const module = onSettings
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
  const changeRecord = openChange(system) || latest(system);
  const doneViewsByModule = {
    context: CONTEXT_VIEWS.filter(isFinished),
    requirements: requirements.approved ? ["review"] : [],
    data: [
      isFinished("sources") && "sources",
      mapping.approved && "mapping",
      flowApproved && "flow",
      model.approved && "model",
    ].filter(Boolean),
    design: [
      design.approved && "architecture",
      prototype.approved && "prototype",
    ].filter(Boolean),
    plan: plan.approved ? ["plan", "tests"] : [],
    build: [
      coding.done && "coding",
      codeReview.approved && "review",
      sandbox.done && "sandbox",
      sampleData.done && "test-data",
    ].filter(Boolean),
    test: ["running", "evidence"].filter(isFinished),
    uat: ["testing"].filter(isFinished),
    handover: ["readiness"].filter(isFinished),
    monitor: monitorReady ? ["connections"] : [],
    change: [
      scopeApproved(changeRecord) && "scope",
      changeRecord?.reviews?.code === "approved" && "build-test",
      signedOff(changeRecord) && "user-check",
      changeRecord?.status === "released" && "release",
    ].filter(Boolean),
  };

  const finishedContextSteps = CONTEXT_VIEWS.filter((stepId) =>
    isFinished(stepId),
  ).length;

  const contextPercent = Math.round(
    (finishedContextSteps / CONTEXT_VIEWS.length) * 100,
  );

  const moduleProgressById = {
    context: contextPercent,
    requirements: requirements.percent,
    data: dataStagePercent(systemId),
    design:
      design.approved && prototype.approved
        ? 100
        : design.approved
          ? 50
          : 0,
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
    test: testStagePercent(systemId),
    uat: uatStagePercent(systemId),
    handover: handoverStagePercent(systemId),
    change: changeStagePercent(system),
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

  /** Change only appears while a change is in progress. Once it is released the
      module hides again — unless you are still inside it, so the release view
      is not yanked away before you finish reading it. */
  const hasOpenChange = Boolean(openChange(system));
  const hasChange = hasOpenChange || module?.id === "change";

  const openModuleIds = (
    devMode ? lifecycleModules : countedLifecycleModules
  ).reduce((open, item, index) => {
    const previousFinished = Object.values(open).every(
      (progress) => progress >= 100,
    );

    if (!devMode && index > 0 && !previousFinished) return open;

    return { ...open, [item.id]: moduleProgressById[item.id] ?? 0 };
  }, {});

  /** Monitor runs alongside a live system, so it opens once every counted
      stage is finished — no dev mode needed. */
  if (!devMode) {
    const countedFinished = countedLifecycleModules.every(
      (item) => (moduleProgressById[item.id] ?? 0) >= 100,
    );

    if (countedFinished) {
      openModuleIds.monitor = moduleProgressById.monitor ?? 100;
    }
  }

  /** Change is not a lifecycle stage — it appears only when a change exists. */
  if (!hasChange) delete openModuleIds.change;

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
        module.id === "monitor"
          ? !devMode && !monitorReady && index > 0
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
        : "settings"
      : "overview";

  const stage =
    moduleId === "azure"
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

  // Monitor and Change sit outside the counted stages, so they are not found in
  // that list. Falling back to the first open stage made them say "Context".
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
      prototype: PrototypeAndVersions,
    },
    data: {
      sources: Sources,
      mapping: FieldMapping,
      flow: DataFlow,
      model: ERDiagram,
    },
    plan: {
      plan: BuildPlan,
      tests: TestScenarios
    },
    build: {
      coding: Coding,
      review: ReviewAndApprove,
      sandbox: BuildSandbox,
      "test-data": SampleDataGenerator,
    },
    test: {
      running: Testing,
      evidence: EvidenceReport
    },
    uat: {
      testing: UserTesting
    },
    handover: {
      readiness: Handover
    },
    monitor: {
      connections: Connections,
      overview: Overview,
      health: SystemHealth,
      campaigns: CampaignPerformance
    },
    change: {
      scope: ChangeScope,
      "build-test": ChangeBuildTest,
      "user-check": ChangeUserCheck,
      release: ChangeRelease,
    }
  };

  const nextViewId = module?.views[1]?.id ?? "clarification";

  const isPackage = module?.id === "context" && viewId === "package";

  const panelDecision = panel?.decisionId
    ? (currentDecisions(requirements.questions).find(
      (decision) => decision.id === panel.decisionId,
    ) ?? null)
    : null;

  const activeChange = module?.id === "change" ? openChange(system) || latest(system) : null;
  const activeChangeDef = activeChange ? defFor(system, activeChange.recId) : null;
  const changeScope =
    activeChange && activeChangeDef
      ? {
        change: activeChange,
        def: activeChangeDef,
        allAnswered:
          answeredCount(activeChangeDef, activeChange) ===
          activeChangeDef.questions.length,
        fill: (text) => fill(system, activeChange, text),
      }
      : null;

  const body =
    module?.id === "requirements" ? (
      <RequirementReview
        system={system}
        requirements={requirements}
        onOpenContextPackage={() =>
          navigate(`/systems/${system.id}/context/package`)
        }
        onMakeDecision={(decision) =>
          setPanel({ kind: "chat", decisionId: decision.id })
        }
        onRequestChanges={() => setPanel({ kind: "chat" })}
        onContinueToData={() =>
          navigate(`/systems/${system.id}/data/sources`)
        }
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

            modelProgress.write(system.id, { approved: true });
            finishView("model");
            setToast({
              tone: "success",
              title: "Data Model approved!",
              text: "Phase 3 is signed off. Building the architecture now.",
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
            finishView("model");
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
          onContinue={() => {
            finishView("architecture");
            navigate(`/systems/${system.id}/design/prototype`);
          }}
          onContinueToPlan={() =>
            navigate(`/systems/${system.id}/plan/plan`)
          }
        />
      ) : null
    ) : module?.id === "plan" ? (
      moduleViews.plan[viewId] ? (
        <ModuleView
          view={moduleViews.plan[viewId]}
          system={system}
          approved={
            plan.approved
              ? { by: "Priya Sharma", version: 1, at: plan.approvedAt }
              : false
          }
          onRequestChanges={() => setPanel({ kind: "chat" })}
          onApprove={() => {
            planProgress.write(system.id, (state) => ({
              ...state,
              created: true,
              testsCreated: true,
              approved: true,
              approvedAt: Date.now(),
            }));
            finishView("plan");
            finishView("tests");
            setToast({
              tone: "success",
              title: "Build plan approved!",
              text: "Running every test case before you review the scenarios.",
            });
            setTimeout(() => setToast(null), 6000);
            navigate(`/systems/${system.id}/plan/tests`, {
              state: { startCases: true },
            });
          }}
          onReopen={() => {
            planProgress.write(system.id, (state) => ({
              ...state,
              approved: false,
              approvedAt: null,
            }));
            setToast({
              tone: "warning",
              title: "Plan reopened",
              text: "The tasks and scenarios are open for changes again.",
            });
            setTimeout(() => setToast(null), 6000);
          }}
          onStartBuild={() =>
            navigate(`/systems/${system.id}/build/coding`, {
              state: { startCoding: true },
            })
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
                by: "Priya Sharma",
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
              text: "Next, create the test sandbox and seed the sample data.",
            });
            setTimeout(() => setToast(null), 6000);
          }}
          onContinue={() => {
            /* Every Build screen hands off to the next one — review to sandbox,
               sandbox to the sample data generator — and the last one hands off
               to the first screen of the module after Build. */
            const next =
              module.views[module.views.findIndex((view) => view.id === viewId) + 1];

            if (next) navigate(`/systems/${system.id}/build/${next.id}`);
            else
              navigate(`/systems/${system.id}/test/running`, {
                state: { startTesting: true },
              });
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
              text: "The evidence report is being prepared for approvers.",
            });
            setTimeout(() => setToast(null), 6000);
            navigate(`/systems/${system.id}/test/evidence`, {
              state: { startEvidence: true },
            });
          }}
          onApproveEvidence={() => {
            finishView("evidence");
            setToast({
              tone: "success",
              title: "Evidence report approved!",
              text: "User testing is unlocked for this system.",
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
              title: "Handover approved!",
              text: "Version 1 is ready in Monitoring.",
            });
            setTimeout(() => setToast(null), 6000);
          }}
        />
      ) : null
    )
      : module?.id === "uat" ? (
        moduleViews.uat[viewId] ? (
          <ModuleView
            view={moduleViews.uat[viewId]}
            system={system}
            onRequestChanges={() => setPanel({ kind: "chat" })}
            onApproveUat={() => {
              finishView("testing");
              setToast({
                tone: "success",
                title: "User testing approved!",
                text: "Handover is ready for review.",
              });
              setTimeout(() => setToast(null), 6000);
              navigate(`/systems/${system.id}/handover/readiness`, {
                state: { startHandover: true },
              });
            }}
          />
        ) : null
      ) : module?.id === "monitor" ? (
        viewId !== "connections" && !devMode && !monitorReady ? (
          <Navigate to={`/systems/${system.id}/monitor/connections`} replace />
        ) : moduleViews.monitor[viewId] ? (
          <ModuleView
            view={moduleViews.monitor[viewId]}
            system={system}
            onRequestChanges={() => setPanel({ kind: "chat" })}
            onContinue={() =>
              navigate(`/systems/${system.id}/monitor/overview`)
            }
            onStartChange={(viewIdToOpen) =>
              navigate(
                `/systems/${system.id}/change/${viewIdToOpen || "scope"}`,
              )
            }
          />
        ) : null
      ) : module?.id === "change" ? (
        moduleViews.change[viewId] ? (
          <ModuleView
            view={moduleViews.change[viewId]}
            system={system}
            onRequestChanges={() => setPanel({ kind: "chat" })}
            onChangeView={(nextView, nextModule = "change") =>
              navigate(
                nextModule === "change"
                  ? `/systems/${system.id}/change/${nextView}`
                  : `/systems/${system.id}/${nextModule}/${nextView}`,
              )
            }
            onOpenConversation={() => setPanel({ kind: "chat" })}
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
          <Boards moduleProgress={effectiveProgressById} />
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
            hiddenModuleIds={hasChange ? [] : ["change"]}
            unlockedModuleIds={
              monitorReady ? ["monitor"] : []
            }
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
            {body}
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
          scope={changeScope}
          ask={panel?.ask ?? ""}
          onAnswerDecision={(questionId, value) =>
            value === null
              ? requirements.reopenQuestion(questionId)
              : requirements.answerQuestion(questionId, value)
          }
          onAnswerScope={(questionId, value) => {
            const change = openChange(system) || latest(system);
            if (!change) return false;

            if (questionId) {
              answerChangeQuestion(system, change.id, questionId, value);
              return true;
            }

            return sendScopeMessage(system, change.id, value);
          }}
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
