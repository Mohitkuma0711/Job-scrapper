import { NavLink, useNavigate } from "react-router-dom";

import BrandLogo from "./BrandLogo";
import { useAuth } from "../lib/auth-context";

const items = [
  { to: "/dashboard", label: "Dashboard" },
  { to: "/upload", label: "Resume Upload" },
  { to: "/applications", label: "Applications" },
];

export default function Sidebar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate("/");
  };

  return (
    <aside className="glass-panel mesh-card h-fit rounded-3xl p-4 lg:sticky lg:top-6 lg:p-5">
      <div className="flex items-center justify-between gap-3 lg:mb-6">
        <div className="flex min-w-0 items-center gap-3">
          <BrandLogo className="brand-logo-sidebar" />
        </div>
        <button
          type="button"
          onClick={handleLogout}
          className="rounded-lg border border-white/10 px-3 py-2 text-xs font-medium text-white/65 transition-colors hover:border-white/20 hover:text-white lg:hidden"
        >
          Sign out
        </button>
      </div>

      <div className="mb-6 hidden rounded-2xl border border-white/10 bg-black/20 p-4 lg:block">
        <h3 className="text-xl font-bold text-white">{user?.name || "New user"}</h3>
        <p className="mt-1 text-sm text-white/[0.45]">{user?.email}</p>
        <div className="mt-4 flex items-center gap-2">
          {user?.hasResume ? (
            <span className="pill-chip border-emerald-400/20 bg-emerald-400/10 text-emerald-300">Resume ready</span>
          ) : (
            <span className="pill-chip border-amber-400/20 bg-amber-400/10 text-amber-200">Resume missing</span>
          )}
        </div>
      </div>

      <nav className="flex gap-2 overflow-x-auto lg:block lg:space-y-2" aria-label="Main navigation">
        {items.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) =>
              `${isActive ? "sidebar-link sidebar-link-active" : "sidebar-link"} shrink-0 lg:shrink`
            }
          >
            <span>{item.label}</span>
          </NavLink>
        ))}
      </nav>

      <button
        type="button"
        onClick={handleLogout}
        className="secondary-button mt-6 hidden w-full lg:inline-flex"
      >
        Sign out
      </button>
    </aside>
  );
}
