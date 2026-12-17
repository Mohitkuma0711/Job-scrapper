import { NavLink, useNavigate } from "react-router-dom";

import BrandLogo from "./BrandLogo";
import { useAuth } from "../lib/auth-context";

const items = [
  { to: "/dashboard", label: "Dashboard" },
  { to: "/upload", label: "Resume" },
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
    <aside className="glass-panel h-fit p-4 lg:sticky lg:top-6">
      <div className="flex items-center justify-between gap-3 lg:mb-6">
        <div className="flex min-w-0 items-center gap-3">
          <BrandLogo className="brand-logo-sidebar" />
        </div>
        <button
          type="button"
          onClick={handleLogout}
          className="rounded-lg border border-white/[0.08] px-3 py-2 text-xs text-[#a3a9b8] transition-colors hover:text-white lg:hidden"
        >
          Sign out
        </button>
      </div>

      <div className="mb-4 hidden border-b border-white/[0.08] pb-4 lg:block">
        <p className="truncate text-sm font-medium text-white">{user?.name || "New user"}</p>
        <p className="mt-1 truncate text-xs text-[#7a8296]">{user?.email}</p>
        <p className="mt-3 inline-flex items-center gap-2 text-xs text-[#a3a9b8]">
          <span className={`h-1.5 w-1.5 rounded-full ${user?.hasResume ? "bg-[#12b8aa]" : "bg-[#e0b45c]"}`} aria-hidden="true" />
          {user?.hasResume ? "Resume ready" : "Resume missing"}
        </p>
      </div>

      <nav className="flex gap-1 overflow-x-auto lg:block lg:space-y-1" aria-label="Main navigation">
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
        className="secondary-button mt-4 hidden min-h-9 w-full py-2 lg:inline-flex"
      >
        Sign out
      </button>
    </aside>
  );
}
