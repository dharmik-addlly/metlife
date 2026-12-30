import { NavLink } from "react-router-dom";
import { useSelector } from "react-redux";
import {
  ChevronLeftIcon,
  ChevronRightIcon,
  ClipboardDocumentCheckIcon,
  Cog6ToothIcon,
  PresentationChartLineIcon,
  Squares2X2Icon,
  ViewColumnsIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import { useSystems } from "../../features/systems/useSystems";
import { selectAuthUser } from "../../features/auth/authSlice";
import { useGetApprovalInboxQuery } from "../../features/systems/approvalInboxApi";
import { AZURE_BOARDS_ENABLED, MONITORING_ENABLED } from "../../config/features";

const ICON = { strokeWidth: 1.75 };

const navItems = [
  { id: "systems", label: "Projects", to: "/systems", icon: Squares2X2Icon },
  {
    id: "approvals",
    label: "Approvals",
    to: "/approvals",
    icon: ClipboardDocumentCheckIcon,
  },
  ...(MONITORING_ENABLED ? [{
    id: "monitoring",
    label: "Monitoring",
    to: "/monitoring",
    icon: PresentationChartLineIcon,
  }] : []),
  // Azure Boards is switched off for now (see config/features.js).
  ...(AZURE_BOARDS_ENABLED
    ? [
        {
          id: "boards",
          label: "Azure Boards",
          to: "/boards",
          icon: ViewColumnsIcon,
        },
      ]
    : []),
];

const NavIcon = ({ icon: Icon, active, rail }) => (
  <Icon
    className={`shrink-0 ${rail ? "h-5 w-5" : "h-[18px] w-[18px]"} ${active ? "text-blue-700" : "text-n-500"}`}
    aria-hidden="true"
    {...ICON}
  />
);

function NavItem({ icon, label, to, active, onClick, rail, count = 0 }) {
  const rowClass = (isActive) =>
    `relative flex w-full items-center rounded-ctl text-sm transition-colors duration-150 ${
      rail ? "h-[38px] justify-center px-0" : "h-9 gap-2.5 px-2.5"
    } ${
      isActive
        ? "bg-[linear-gradient(90deg,var(--blue-50)_0%,var(--blue-25)_100%)] font-semibold text-blue-800"
        : "font-medium text-n-700 hover:bg-n-100 hover:text-ink"
    }`;

  const row = (isActive) => (
    <>
      {isActive && (
        <span
          aria-hidden="true"
          className={`absolute top-1/2 left-[-8px] -translate-y-1/2 rounded-r-[3px] bg-primary ${
            rail ? "h-5 w-[3px]" : "h-[18px] w-[3px]"
          }`}
        />
      )}
      <NavIcon icon={icon} active={isActive} rail={rail} />
      {rail ? (
        <span className="sr-only">{label}</span>
      ) : (
        <span className="min-w-0 flex-1 truncate text-left">{label}</span>
      )}
      {count > 0 && (
        <span aria-hidden="true" className={`${rail ? "absolute -top-0.5 -right-0.5" : "shrink-0"} min-w-4 rounded-full bg-primary px-1.5 text-center text-[10px] font-semibold leading-4 tabular-nums text-on-solid`}>{count}</span>
      )}
    </>
  );

  if (to) {
    return (
      <li>
        <NavLink
          to={to}
          onClick={onClick}
          aria-label={count > 0 ? `${label}, ${count} pending approvals` : undefined}
          title={rail ? `${label}${count > 0 ? ` (${count})` : ""}` : undefined}
          className={({ isActive }) => rowClass(isActive)}
        >
          {({ isActive }) => row(isActive)}
        </NavLink>
      </li>
    );
  }

  return (
    <li>
      <button
        type="button"
        onClick={onClick}
        aria-current={active ? "page" : undefined}
        title={rail ? label : undefined}
        className={rowClass(active)}
      >
        {row(active)}
      </button>
    </li>
  );
}

export default function Sidebar({ open = false, collapsed = false, onClose }) {
  const user = useSelector(selectAuthUser);
  const rail = collapsed && !open;
  const { systems } = useSystems();
  const { data: approvals } = useGetApprovalInboxQuery(undefined, {
    skip: !user,
    refetchOnMountOrArgChange: true,
    refetchOnFocus: true,
    refetchOnReconnect: true,
    pollingInterval: 30000,
    skipPollingIfUnfocused: true,
  });
  const pendingApprovals = (approvals?.for_you?.length ?? 0) + (approvals?.waiting?.length ?? 0);

  return (
    <>
      <div
        aria-hidden="true"
        onClick={onClose}
        className={`fixed inset-0 z-40 bg-[rgb(16_24_40/0.44)] transition-opacity duration-200 lg:hidden ${
          open ? "opacity-100" : "pointer-events-none opacity-0"
        }`}
      />

      <aside
        id="app-sidebar"
        aria-label="Workspace"
        className={`fixed top-14 bottom-0 left-0 z-50 flex shrink-0 flex-col overflow-y-auto overflow-x-hidden border-r border-line bg-sidebar pt-3 pr-2 pb-3 pl-2 transition-[width,transform] duration-200 ease-out motion-reduce:transition-none lg:sticky lg:bottom-auto lg:z-10 lg:h-[calc(100dvh-3.5rem)] lg:translate-x-0 lg:self-start ${
          rail ? "w-16" : "w-[264px] max-w-[85vw] lg:max-w-none"
        } ${open ? "translate-x-0" : "-translate-x-full"}`}
      >
        {!rail && (
          <div className="mb-1 flex items-center justify-between px-2 lg:hidden">
            <span className="eyebrow">Navigation</span>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close navigation"
              className="icon-btn -mr-1"
            >
              <XMarkIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
            </button>
          </div>
        )}

        <nav className={`flex flex-col ${rail ? "gap-0" : "gap-5"}`}>
          <ul
            className={`flex list-none flex-col p-0 ${rail ? "gap-1" : "gap-0.5"}`}
          >
            {navItems.map((item) => (
              <NavItem
                key={item.id}
                icon={item.icon}
                label={item.label}
                to={item.to}
                onClick={onClose}
                rail={rail}
                count={item.id === "approvals" ? pendingApprovals : 0}
              />
            ))}
          </ul>

          {!rail && systems.length > 0 && (
            <div className="flex flex-col">
              <h2 className="eyebrow mb-1 px-2.5">Recent systems</h2>
              <ul className="flex list-none flex-col gap-0.5 p-0">
                {systems.map((system) => (
                  <li key={system.id}>
                    <NavLink
                      to={`/systems/${system.id}`}
                      onClick={onClose}
                      className="flex h-10 w-full items-center gap-2 rounded-ctl px-2.5 pointer-fine:md:h-[34px] text-[13px] text-n-700 transition-colors duration-150 hover:bg-n-100 hover:text-ink"
                    >
                      <span
                        aria-hidden="true"
                        className="h-2 w-2 shrink-0 rounded-full bg-success-600"
                      />
                      <span className="min-w-0 flex-1 truncate text-left">
                        {system.name}
                      </span>
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </nav>

        {user?.is_workspace_admin === true && <div
          className={`mt-auto border-t border-line ${rail ? "py-2" : "py-2"}`}
        >
          <ul className="flex list-none flex-col p-0">
            <NavItem
              icon={Cog6ToothIcon}
              label="Workspace settings"
              to="/settings"
              onClick={onClose}
              rail={rail}
            />
          </ul>
        </div>}
      </aside>
    </>
  );
}

export function SidebarToggle({ collapsed, onToggle }) {
  const label = collapsed ? "Expand navigation" : "Collapse navigation";
  const Icon = collapsed ? ChevronRightIcon : ChevronLeftIcon;

  return (
    <button
      type="button"
      onClick={onToggle}
      aria-label={label}
      title={label}
      aria-expanded={!collapsed}
      style={{ left: `calc(${collapsed ? "64px" : "264px"} - 13px)` }}
      className="sidebar-toggle"
    >
      <Icon className="h-4 w-4" aria-hidden="true" {...ICON} />
    </button>
  );
}
