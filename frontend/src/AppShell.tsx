import { Link, NavLink, Outlet } from "react-router-dom";

import { useCurrentSession, useLogout } from "./auth";
import { useDueFlashcards } from "./flashcards";
import { useMaterials } from "./knowledge";
import { useEvaluations } from "./learning";
import { AppMark } from "./AppMark";
import { Icon, type IconName } from "./Icon";

interface NavItem {
  to: string;
  label: string;
  icon: IconName;
  /** Match the path exactly so `/tickets` doesn't light up on `/tickets/timeline`. */
  end?: boolean;
  /** Badge count; hidden when zero. */
  count?: number;
  /** What the count counts, for screen readers. */
  countLabel?: string;
}

function navClass({ isActive }: { isActive: boolean }): string {
  return isActive ? "app-nav-link is-active" : "app-nav-link";
}

function NavGroup({ label, items }: { label: string; items: NavItem[] }) {
  return (
    <div className="app-nav-group">
      <span className="app-nav-group-label">{label}</span>
      {items.map((item) => (
        <NavLink key={item.to} to={item.to} end={item.end} className={navClass}>
          <Icon name={item.icon} />
          <span className="app-nav-link-label">{item.label}</span>
          {item.count ? (
            <span className="nav-count" aria-label={`${item.count} ${item.countLabel ?? "due"}`}>
              {item.count}
            </span>
          ) : null}
        </NavLink>
      ))}
    </div>
  );
}

export function AppShell() {
  const session = useCurrentSession();
  const logout = useLogout();
  const isAuthenticated = Boolean(session.data);
  // Polled count of due cards so the sidebar can badge Review without
  // requiring the user to visit the page first.
  const due = useDueFlashcards({ enabled: isAuthenticated });
  const dueCount = due.data?.total ?? 0;
  // Open answers waiting for a score or for the user to confirm ChatGPT's.
  const evaluations = useEvaluations({ enabled: isAuthenticated });
  const evaluateCount = evaluations.data?.items.length ?? 0;
  // New and changed materials: ChatGPT saves them from another app.
  const unread = useMaterials({ read: "unread", limit: 1 }, { enabled: isAuthenticated });
  const unreadCount = unread.data?.total ?? 0;

  if (!session.data) {
    return (
      <div className="app-shell is-guest">
        <main className="app-main">
          <Outlet />
        </main>
      </div>
    );
  }

  const username = session.data.user.username;
  const work: NavItem[] = [
    { to: "/tickets", label: "Board", icon: "board", end: true },
    { to: "/backlog", label: "Backlog", icon: "backlog" },
    { to: "/sprint", label: "Sprint", icon: "sprint" },
    { to: "/tickets/timeline", label: "Timeline", icon: "timeline" },
    { to: "/progress", label: "Progress", icon: "progress" },
    { to: "/tickets/archive", label: "Archive", icon: "archive" },
  ];
  const learn: NavItem[] = [
    { to: "/learn", label: "Goals", icon: "goal", end: true },
    {
      to: "/learn/evaluate",
      label: "Evaluate",
      icon: "evaluate",
      count: evaluateCount,
      countLabel: "to evaluate",
    },
    { to: "/flashcards/review", label: "Review", icon: "review", count: dueCount },
    { to: "/flashcards", label: "Library", icon: "library", end: true },
    { to: "/flashcards/stats", label: "Stats", icon: "stats" },
  ];

  const knowledge: NavItem[] = [
    {
      to: "/knowledge",
      label: "Materials",
      icon: "book",
      count: unreadCount,
      countLabel: "unread",
    },
  ];

  return (
    <div className="app-shell">
      <aside className="app-sidebar">
        <Link to="/" className="brand">
          <AppMark />
          Productivity
        </Link>
        <nav className="app-nav" aria-label="Primary">
          <NavGroup label="Work" items={work} />
          <NavGroup label="Learn" items={learn} />
          <NavGroup label="Knowledge" items={knowledge} />
        </nav>
        <div className="app-sidebar-footer">
          <span className="avatar" aria-hidden="true">
            {username.slice(0, 1)}
          </span>
          <span className="app-sidebar-user">{username}</span>
          <NavLink
            to="/settings"
            className={({ isActive }) => (isActive ? "app-icon-link is-active" : "app-icon-link")}
            aria-label="Settings"
            title="Settings"
          >
            <Icon name="settings" size={18} />
          </NavLink>
          <button
            type="button"
            className="ghost icon-button"
            onClick={() => logout.mutate()}
            disabled={logout.isPending}
            aria-label={logout.isPending ? "Signing out" : "Sign out"}
            title="Sign out"
          >
            <Icon name="logout" size={18} />
          </button>
        </div>
      </aside>
      <main className="app-main">
        <Outlet />
      </main>
    </div>
  );
}
