import { NavLink, useNavigate } from "react-router-dom";

import { useAuth } from "../lib/auth-context";

const items = [
  { to: "/dashboard", label: "Dashboard" },
  { to: "/upload", label: "Resume Upload" },
  { to: "/applications", label: "Applications" },
];

export default function Sidebar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate("/");
  };

  return (
    <aside className="glass-panel mesh-card h-fit rounded-[32px] p-5">
      <div className="mb-8 flex items-center gap-3">
        <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-coral to-violet font-display text-lg font-bold text-white shadow-coral">
          RA
        </div>
        <div>
          <p className="font-display text-lg font-bold text-white">Resume Auto-Apply</p>
          <p className="text-xs text-white/[0.45]">All services included</p>
        </div>
      </div>

      <div className="mb-6 rounded-[28px] border border-white/10 bg-black/20 p-4">
        <p className="text-xs uppercase tracking-[0.22em] text-white/[0.35]">Profile</p>
        <h3 className="mt-3 text-xl font-bold text-white">{user?.name || "New user"}</h3>
        <p className="mt-1 text-sm text-white/[0.45]">{user?.email}</p>
        <div className="mt-4 flex items-center gap-2">
          <span className="pill-chip border-violet/25 bg-violet/10 text-white">
            Free access
          </span>
          {user?.hasResume ? (
            <span className="pill-chip border-emerald-400/20 bg-emerald-400/10 text-emerald-300">Resume ready</span>
          ) : (
            <span className="pill-chip border-amber-400/20 bg-amber-400/10 text-amber-200">Resume missing</span>
          )}
        </div>
      </div>

      <nav className="space-y-2">
        {items.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) => `${isActive ? "sidebar-link sidebar-link-active" : "sidebar-link"}`}
          >
            <span>{item.label}</span>
            <span className="text-xs text-white/[0.35]">/</span>
          </NavLink>
        ))}
      </nav>

      <button
        type="button"
        onClick={handleLogout}
        className="mt-6 w-full rounded-2xl border border-white/10 px-4 py-3 text-sm font-semibold text-white/70 transition hover:border-white/20 hover:text-white"
      >
        Sign out
      </button>
    </aside>
  );
}
