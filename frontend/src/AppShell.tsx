import { Link, NavLink, Outlet } from "react-router-dom";

import { useCurrentSession, useLogout } from "./auth";
import { useDueFlashcards } from "./flashcards";

export function AppShell() {
  const session = useCurrentSession();
  const logout = useLogout();
  const isAuthenticated = Boolean(session.data);
  // Polled count of due cards so the nav can surface "Flashcards (3)"
  // without requiring the user to visit the page first.
  const due = useDueFlashcards({ enabled: isAuthenticated });
  const dueCount = due.data?.total ?? 0;

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="app-header-left">
          <Link to="/" className="brand">
            Productivity System
          </Link>
          {isAuthenticated ? (
            <nav className="app-nav" aria-label="Primary">
              <NavLink
                to="/tickets"
                className={({ isActive }) => (isActive ? "app-nav-link is-active" : "app-nav-link")}
              >
                Tickets
              </NavLink>
              <NavLink
                to="/news"
                className={({ isActive }) => (isActive ? "app-nav-link is-active" : "app-nav-link")}
              >
                News
              </NavLink>
              <NavLink
                to="/flashcards"
                className={({ isActive }) => (isActive ? "app-nav-link is-active" : "app-nav-link")}
              >
                Flashcards{dueCount > 0 ? ` (${dueCount})` : ""}
              </NavLink>
            </nav>
          ) : null}
        </div>
        {isAuthenticated && session.data ? (
          <div className="app-header-right">
            <span className="muted">{session.data.user.username}</span>
            <NavLink
              to="/settings"
              className={({ isActive }) =>
                isActive ? "app-icon-button is-active" : "app-icon-button"
              }
              aria-label="Settings"
              title="Settings"
            >
              <span aria-hidden="true">⚙</span>
            </NavLink>
            <button
              type="button"
              className="secondary"
              onClick={() => logout.mutate()}
              disabled={logout.isPending}
            >
              {logout.isPending ? "Signing out…" : "Sign out"}
            </button>
          </div>
        ) : null}
      </header>
      <main className="app-main">
        <Outlet />
      </main>
    </div>
  );
}
