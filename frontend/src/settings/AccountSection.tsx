import { useCurrentSession, useLogout } from "../auth";

function formatMonthYear(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, { month: "short", year: "numeric" });
}

function formatDay(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

export function AccountSection() {
  const session = useCurrentSession();
  const logout = useLogout();
  if (!session.data) return null;
  const { user, session: current } = session.data;

  return (
    <section
      id="account"
      className="card settings-section account"
      aria-labelledby="account-heading"
    >
      <span className="avatar account-avatar" aria-hidden="true">
        {user.username.slice(0, 1)}
      </span>
      <div className="account-text">
        <h2 id="account-heading">{user.username}</h2>
        <span>
          Member since {formatMonthYear(user.created_at)} · this session expires{" "}
          {formatDay(current.expires_at)}
        </span>
      </div>
      <button
        type="button"
        className="secondary"
        onClick={() => logout.mutate()}
        disabled={logout.isPending}
      >
        {logout.isPending ? "Signing out…" : "Sign out"}
      </button>
    </section>
  );
}
