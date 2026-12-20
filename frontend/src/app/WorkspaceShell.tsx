import { useRef, type ReactNode } from "react";
import {
  Activity,
  BookOpen,
  FileText,
  FlaskConical,
  GitFork,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Menu,
  Plus,
  ScanLine,
  Settings2,
  ShieldCheck,
  Sparkles,
  Target,
  X,
  Layers3,
} from "lucide-react";
import type { Role } from "../api/client";

const primary = [
  ["overview", "Overview", LayoutDashboard],
  ["targets", "Targets", Target],
  ["assessments", "Assessments", ListChecks],
  ["findings", "Findings", ScanLine],
  ["validation", "Remediation", ShieldCheck],
  ["training", "VulnArena", FlaskConical],
  ["reports", "Reports", FileText],
] as const;
const more = [
  ["assistant", "AI Assistant", Sparkles],
  ["analytics", "Analytics", Activity],
  ["attack-paths", "Attack Paths", GitFork],
  ["settings", "Settings", Settings2],
] as const;
export type Screen = (typeof primary)[number][0] | (typeof more)[number][0] | "target-detail" | "compare";
export function Brand() {
  return (
    <span className="brand-lockup">
      <span className="brand-icon">
        <Layers3 size={24} />
      </span>
      <span>
        Arena.ai<small>red team ops</small>
      </span>
    </span>
  );
}
type Props = {
  screen: Screen;
  email: string;
  role: Role;
  navigate: (page: Screen) => void;
  signOut: () => void;
  children: ReactNode;
  createTarget: () => void;
};
export function WorkspaceShell({
  screen,
  email,
  role,
  navigate,
  signOut,
  children,
  createTarget,
}: Props) {
  const menu = useRef<HTMLDialogElement>(null);
  const current = screen === "target-detail" ? "targets" : screen === "compare" ? "validation" : screen;
  const go = (page: Screen) => {
    menu.current?.close();
    navigate(page);
  };
  function links(items: typeof primary | typeof more, icons: boolean) {
    return items.map(([page, label, Icon]) => (
      <button
        key={page}
        className="nav-item"
        aria-current={current === page ? "page" : undefined}
        onClick={() => go(page)}
      >
        {icons && <Icon size={17} />}
        {label}
      </button>
    ));
  }
  return (
    <div className="app-shell">
      <header className="topbar">
        <button aria-label="Red Team Arena home" onClick={() => go("overview")}>
          <Brand />
        </button>
        <nav aria-label="Workspace" className="pill-nav">
          {links(primary, false)}
        </nav>
        <div className="nav-actions">
          {role === "owner" && (
            <button className="primary-button" onClick={createTarget} aria-label="New Target">
              <Plus size={17} />
              <span>New Target</span>
            </button>
          )}
          <button
            className="profile-button"
            title={email}
            aria-label="Open navigation and account"
            aria-haspopup="dialog"
            onClick={() => menu.current?.showModal()}
          >
            <span>{email[0]?.toUpperCase()}</span>
            <Menu size={18} />
          </button>
        </div>
      </header>
      <dialog
        className="account-menu"
        aria-label="Navigation"
        ref={menu}
        onClick={(e) => {
          if (e.target === e.currentTarget) menu.current?.close();
        }}
      >
        <div>
          <div className="panel-header">
            <button onClick={() => go("settings")}>
              {email}
              <small>{role}</small>
            </button>
            <button
              className="icon-button"
              aria-label="Close navigation"
              onClick={() => menu.current?.close()}
            >
              <X size={18} />
            </button>
          </div>
          <nav className="mobile-links">{links(primary, true)}</nav>
          <nav>
            {links(more, true)}
            <a className="nav-item" href="/docs" target="_blank" rel="noreferrer">
              <BookOpen size={17} />
              API documentation
            </a>
            <button className="nav-item" onClick={signOut}>
              <LogOut size={17} />
              Sign out
            </button>
          </nav>
        </div>
      </dialog>
      <main className="main-area">{children}</main>
    </div>
  );
}
