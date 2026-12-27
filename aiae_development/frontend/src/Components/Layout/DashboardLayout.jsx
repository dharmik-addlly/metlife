import { useCallback, useEffect, useState } from "react";
import TopNav from "./TopNav";
import Sidebar, { SidebarToggle } from "./Sidebar";

const COLLAPSE_KEY = "aiae-sidebar-collapsed";

const readCollapsed = () => {
  try {
    return localStorage.getItem(COLLAPSE_KEY) !== "0";
  } catch {
    return false;
  }
};

export default function DashboardLayout({ children, fillViewport = false }) {
  const [navOpen, setNavOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(readCollapsed);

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
    const mq = window.matchMedia("(min-width: 1024px)");
    const onWide = (e) => e.matches && closeNav();
    window.addEventListener("keydown", onKey);
    mq.addEventListener("change", onWide);
    return () => {
      window.removeEventListener("keydown", onKey);
      mq.removeEventListener("change", onWide);
    };
  }, [navOpen, closeNav]);

  useEffect(() => {
    document.body.style.overflow = navOpen ? "hidden" : "";
    return () => {
      document.body.style.overflow = "";
    };
  }, [navOpen]);

  return (
    <div className="min-h-dvh bg-page">
      <TopNav navOpen={navOpen} onMenuClick={() => setNavOpen(true)} />

      <div className="flex">
        <Sidebar open={navOpen} collapsed={collapsed} onClose={closeNav} />
        <SidebarToggle collapsed={collapsed} onToggle={toggleCollapsed} />

        <main className={`workspace-page dock-content min-w-0 flex-1 ${fillViewport ? "flex h-[calc(100dvh-3.5rem)] min-h-0 flex-col overflow-hidden" : ""}`}>
          {children}
        </main>
      </div>
    </div>
  );
}
