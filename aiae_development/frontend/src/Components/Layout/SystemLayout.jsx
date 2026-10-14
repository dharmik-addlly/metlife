import { useCallback, useEffect, useState } from "react";
import { Navigate, useNavigate, useParams } from "react-router-dom";
import TopNav from "./TopNav";
import SystemHeader from "./SystemHeader";
import SystemSidebar from "./SystemSidebar";
import { SidebarToggle } from "./Sidebar";
import ClarificationQuestions from "../System/Context/ClarificationQuestions";
import Understanding from "../System/Context/Understanding";
import ContextPackage from "../System/Context/ContextPackage";
import SystemOverview from "../System/SystemOverview";
import SystemSettings from "../System/SystemSettings";
import FilesPanel from "../System/FilesPanel";
import FilePreview from "../System/FilePreview";
import ConversationPanel from "../System/ConversationPanel";
import ConversationHistory from "../System/ConversationHistory";
import {
  ClockIcon,
  Cog6ToothIcon,
  FolderOpenIcon,
  HomeIcon,
  ShareIcon,
} from "@heroicons/react/24/outline";
import {
  countedLifecycleModules,
  documentGroups,
  lifecycleModules,
  referenceDocuments,
  systems,
} from "../../data/mockData";

const COLLAPSE_KEY = "aiae-system-sidebar-collapsed";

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
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [panel, setPanel] = useState(null);
  const closeNav = useCallback(() => setNavOpen(false), []);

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
    if (!navOpen) return;
    const onKey = (e) => e.key === "Escape" && closeNav();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [navOpen, closeNav]);

  const system = systems.find((item) => item.id === systemId);
  if (!system) return <Navigate to="/systems" replace />;
  const onSettings = moduleId === "settings";
  const module = onSettings
    ? null
    : lifecycleModules.find((item) => item.id === moduleId);
  const firstBuilt = lifecycleModules.find((item) => item.built);
  const hasView = module?.views.some((view) => view.id === viewId);

  if (moduleId && !onSettings && (!module?.built || !hasView)) {
    return (
      <Navigate
        to={`/systems/${system.id}/${firstBuilt.id}/${firstBuilt.views[0].id}`}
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

  const tabs = module
    ? module.views.map((view) => ({
        id: view.id,
        label: view.label,
        locked: view.id !== viewId,
        onSelect: () =>
          navigate(`/systems/${system.id}/${module.id}/${view.id}`),
      }))
    : systemTabs;

  const activeTab = module ? viewId : moduleId ? "settings" : "overview";

  const stage = module
    ? {
        index: moduleIndex + 1,
        total: countedLifecycleModules.length,
        name: module.label,
        description: module.description,
      }
    : null;

  const currentModule = countedLifecycleModules[moduleIndex] ?? firstBuilt;

  const statusLabel = `${currentModule.label} · ${
    moduleIndex < 0 ? "in use" : `${system.contextPercent}%`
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

  const contextViews = {
    clarification: ClarificationQuestions,
    understanding: Understanding,
    package: ContextPackage,
  };

  const body = module ? (
    <ContextView
      view={contextViews[viewId] ?? ClarificationQuestions}
      onContinue={() =>
        navigate(
          `/systems/${system.id}/${module.id}/${module.views[1]?.id ?? "clarification"}`,
        )
      }
    />
  ) : onSettings ? (
    <SystemSettings system={system} />
  ) : (
    <SystemOverview
      system={system}
      moduleName={currentModule.label}
      stageIndex={moduleIndex + 1}
      stageTotal={countedLifecycleModules.length}
      modulePercent={system.contextPercent}
    />
  );

  return (
    <div className="min-h-screen bg-page">
      <TopNav navOpen={navOpen} onMenuClick={() => setNavOpen(true)} />

      <div className="flex">
        <aside
          id="app-system-sidebar"
          aria-label="System"
          className={`fixed top-14 bottom-0 left-0 z-50 shrink-0 overflow-y-auto overflow-x-hidden border-r border-line bg-sidebar pt-3 pr-2 pb-3 pl-2 transition-[width,transform] duration-200 ease-out lg:sticky lg:top-14 lg:z-auto lg:h-[calc(100vh-3.5rem)] lg:translate-x-0 ${
            collapsed ? "w-14" : "w-[264px] max-w-[85vw] lg:max-w-none"
          } ${navOpen ? "translate-x-0" : "-translate-x-full"}`}
        >
          <SystemSidebar
            system={system}
            moduleId={module?.id}
            viewId={viewId}
            modulePercent={system.contextPercent}
            overallPercent={system.contextPercent}
            inUse={system.stage === "Live"}
            collapsed={collapsed && !navOpen}
          />
        </aside>

        <SidebarToggle collapsed={collapsed} onToggle={toggleCollapsed} />

        <main className="min-w-0 flex-1">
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
              name: currentModule.label,
              percent: moduleIndex < 0 ? 100 : system.contextPercent,
              inUse: moduleIndex < 0,
              tone: moduleIndex < 0 ? "success" : "blue",
              title: statusLabel,
            }}
            tabs={tabs}
            activeTab={activeTab}
            stage={stage}
          />

          <div className="px-4 py-5 sm:px-6 sm:py-6 lg:px-8">{body}</div>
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
          modulePercent={system.contextPercent}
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

function ContextView({ view: View, onContinue }) {
  return <View onContinue={onContinue} />;
}
