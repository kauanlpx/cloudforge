import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  Bell,
  Boxes,
  Cloud,
  Container,
  FileText,
  GitBranch,
  Layers,
  LayoutDashboard,
  LogOut,
  Search,
  Server,
  Settings,
  Shield,
  Terminal,
  Users
} from "lucide-react";
import { useAuth } from "../context/AuthContext";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/applications", label: "Applications", icon: Boxes },
  { to: "/environments", label: "Environments", icon: Layers },
  { to: "/pipelines", label: "CI/CD Pipelines", icon: GitBranch },
  { to: "/docker", label: "Docker", icon: Container },
  { to: "/kubernetes", label: "Kubernetes", icon: Cloud },
  { to: "/infrastructure", label: "Infrastructure", icon: Server },
  { to: "/automation", label: "Automation", icon: Terminal },
  { to: "/monitoring", label: "Monitoring", icon: Activity },
  { to: "/logs", label: "Logs", icon: FileText },
  { to: "/security", label: "Security", icon: Shield },
  { to: "/incidents", label: "Incidents", icon: AlertTriangle },
  { to: "/notifications", label: "Notifications", icon: Bell },
  { to: "/users", label: "Users", icon: Users },
  { to: "/settings", label: "Settings", icon: Settings }
];

export function Layout() {
  const { user, logout } = useAuth();
  const [selectedEnv, setSelectedEnv] = useState("development");
  const [search, setSearch] = useState("");

  return (
    <div className="flex min-h-screen bg-forge-bg text-slate-100">
      <aside className="hidden w-64 shrink-0 flex-col border-r border-forge-border bg-forge-surface lg:flex">
        <div className="flex h-16 items-center gap-3 border-b border-forge-border px-5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-forge-electric font-bold text-white shadow-lg shadow-blue-500/20">
            CF
          </div>
          <div>
            <div className="font-bold tracking-tight text-white">CloudForge</div>
            <div className="text-xs text-slate-400">DevOps &amp; SRE Control</div>
          </div>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto p-3">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-forge-electric/15 text-blue-400 ring-1 ring-forge-electric/40"
                    : "text-slate-400 hover:bg-slate-800/70 hover:text-slate-100"
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-16 items-center justify-between gap-4 border-b border-forge-border bg-forge-surface/80 px-6 backdrop-blur">
          <div className="relative max-w-md flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Buscar aplicações, pipelines ou logs..."
              className="w-full rounded-lg border border-forge-border bg-forge-bg py-1.5 pl-9 pr-3 text-sm text-slate-200 placeholder-slate-500 focus:border-forge-electric focus:outline-none"
            />
          </div>

          <div className="flex items-center gap-3">
            <select
              aria-label="Ambiente selecionado"
              value={selectedEnv}
              onChange={(e) => setSelectedEnv(e.target.value)}
              className="rounded-lg border border-forge-border bg-forge-bg px-3 py-1.5 text-sm text-slate-200 focus:border-forge-electric focus:outline-none"
            >
              <option value="development">Development</option>
              <option value="staging">Staging</option>
              <option value="production">Production</option>
            </select>

            <div className="hidden items-center gap-2 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300 sm:flex">
              <span className="h-2 w-2 rounded-full bg-emerald-400" />
              <span>API Online</span>
            </div>

            <div className="flex items-center gap-2 border-l border-forge-border pl-3">
              <div className="text-right text-xs">
                <div className="font-semibold text-slate-200">{user?.full_name}</div>
                <div className="text-slate-400">{user?.roles.join(", ")}</div>
              </div>
              <button
                type="button"
                onClick={logout}
                title="Sair"
                className="rounded-lg border border-forge-border p-2 text-slate-400 hover:border-rose-500/50 hover:text-rose-300"
              >
                <LogOut className="h-4 w-4" />
              </button>
            </div>
          </div>
        </header>

        <main className="flex-1 p-6">
          <Outlet context={{ selectedEnv, search }} />
        </main>
      </div>
    </div>
  );
}
