import { useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useClerk, useUser } from "@clerk/react";
import {
  Activity, AlertTriangle, BarChart3, Bell, Camera, ChevronRight, CircleUserRound,
  Cpu, FileImage, LayoutDashboard, LogOut, Menu, Settings, ShieldCheck, Volume2, VolumeX, X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { ModeBadge } from "@/components/ModeBadge";
import { useAIStatus } from "@/lib/useAIStatus";
import { useLiveAlerts } from "@/lib/liveAlerts";

const navItems = [
  { to: "/", label: "Command center", icon: LayoutDashboard },
  { to: "/monitoring", label: "Live monitoring", icon: Activity },
  { to: "/cameras", label: "Camera network", icon: Camera },
  { to: "/incidents", label: "Incident review", icon: AlertTriangle },
  { to: "/evidence", label: "Evidence gallery", icon: FileImage },
  { to: "/analytics", label: "Analytics & reports", icon: BarChart3 },
];

export function AppShell({ children }: { children: ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  const { signOut } = useClerk();
  const { user } = useUser();
  const aiStatus = useAIStatus();
  const live = useLiveAlerts();
  const current = navItems.find((item) => item.to === location.pathname)?.label ?? "Settings";
  const handleSignOut = async () => { await signOut(); navigate("/sign-in"); };

  return (
    <div className="min-h-svh bg-[#0B1120] text-slate-100">
      <aside className={`fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-white/10 bg-[#111827] transition-transform duration-200 lg:translate-x-0 ${mobileOpen ? "translate-x-0" : "-translate-x-full"}`} data-testid="app-sidebar">
        <div className="flex h-16 items-center justify-between border-b border-white/10 px-5">
          <Link to="/" className="flex items-center gap-3" data-testid="brand-home-link">
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-500/15 text-blue-400 ring-1 ring-blue-400/30"><ShieldCheck className="h-5 w-5" /></span>
            <span><span className="block text-sm font-semibold tracking-tight" data-testid="brand-name">ViolenceWatch</span><span className="block text-[10px] font-mono uppercase tracking-[0.2em] text-slate-500" data-testid="brand-suffix">AI / SOC</span></span>
          </Link>
          <Button variant="ghost" size="icon-sm" className="lg:hidden text-slate-400 hover:bg-white/10 hover:text-white" onClick={() => setMobileOpen(false)} data-testid="close-sidebar-button"><X /></Button>
        </div>
        <div className="px-4 pt-6"><div className="mb-3 px-2 text-[10px] font-mono uppercase tracking-[0.18em] text-slate-500" data-testid="primary-navigation-label">Operations</div><nav className="space-y-1" data-testid="primary-navigation">{navItems.map(({ to, label, icon: Icon }) => { const active = location.pathname === to; return <Link key={to} to={to} onClick={() => setMobileOpen(false)} className={`group flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors duration-150 ${active ? "bg-blue-500/15 text-blue-300 ring-1 ring-blue-400/20" : "text-slate-400 hover:bg-white/5 hover:text-slate-100"}`} data-testid={`nav-${label.toLowerCase().replaceAll(" ", "-")}-link`}><Icon className={`h-4 w-4 ${active ? "text-blue-400" : "text-slate-500 group-hover:text-slate-300"}`} /><span>{label}</span>{active && <ChevronRight className="ml-auto h-3.5 w-3.5" />}</Link>; })}</nav></div>
        <div className="mt-auto space-y-1 border-t border-white/10 p-4"><Link to="/settings" className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors ${location.pathname === "/settings" ? "bg-blue-500/15 text-blue-300" : "text-slate-400 hover:bg-white/5 hover:text-slate-100"}`} data-testid="nav-settings-link"><Settings className="h-4 w-4" />Settings</Link><Link to="/profile" className="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm text-slate-400 transition-colors hover:bg-white/5 hover:text-slate-100" data-testid="nav-profile-link"><CircleUserRound className="h-4 w-4" />Admin profile</Link><button onClick={() => void handleSignOut()} className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm text-slate-400 transition-colors hover:bg-red-500/10 hover:text-red-200" data-testid="sign-out-button"><LogOut className="h-4 w-4" />Sign out</button></div>
      </aside>
      {mobileOpen && <button className="fixed inset-0 z-40 bg-black/60 lg:hidden" onClick={() => setMobileOpen(false)} aria-label="Close navigation" data-testid="sidebar-backdrop" />}
      <main className="lg:pl-64"><header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-white/10 bg-[#0B1120]/90 px-4 backdrop-blur-md sm:px-6"><div className="flex items-center gap-3"><Button variant="ghost" size="icon" className="text-slate-400 hover:bg-white/10 hover:text-white lg:hidden" onClick={() => setMobileOpen(true)} data-testid="open-sidebar-button"><Menu /></Button><div><p className="text-[10px] font-mono uppercase tracking-[0.2em] text-slate-500" data-testid="page-context-label">Operations / live environment</p><h1 className="text-sm font-medium text-slate-100" data-testid="page-title">{current}</h1></div></div><div className="flex items-center gap-3"><div className="hidden sm:block"><ModeBadge status={aiStatus.data} testId="ai-mode-banner" /></div><span className={`hidden items-center gap-1.5 font-mono text-[10px] uppercase tracking-wider md:flex ${live.connected ? "text-emerald-300" : "text-slate-500"}`} title={live.connected ? "Real-time alerts connected" : "Real-time alerts reconnecting"} data-testid="realtime-status" data-connected={live.connected ? "true" : "false"}><span className={`h-1.5 w-1.5 rounded-full ${live.connected ? "bg-emerald-400" : "bg-slate-600"}`} />{live.connected ? "Live" : "Offline"}</span><button onClick={live.toggleMute} className="rounded-lg p-2 text-slate-400 transition-colors hover:bg-white/10 hover:text-white" aria-label={live.muted ? "Unmute alert sound" : "Mute alert sound"} data-testid="alert-sound-toggle" data-muted={live.muted ? "true" : "false"}>{live.muted ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4" />}</button><button onClick={() => navigate("/incidents")} className="relative rounded-lg p-2 text-slate-400 transition-colors hover:bg-white/10 hover:text-white" aria-label={`View alerts (${live.alerts.length} new)`} data-testid="alerts-button"><Bell className="h-4 w-4" />{live.alerts.length > 0 && <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-500 px-1 font-mono text-[9px] font-semibold text-white" data-testid="alerts-indicator">{live.alerts.length}</span>}</button><button className="flex items-center gap-2 border-l border-white/10 pl-3" onClick={() => navigate("/profile")} data-testid="profile-menu-button"><span className="hidden text-right sm:block"><span className="block text-xs font-medium text-slate-200" data-testid="header-user-name">{user?.firstName ?? "Admin"}</span><span className="block text-[10px] text-slate-500" data-testid="header-user-role">Security administrator</span></span><span className="flex h-8 w-8 items-center justify-center rounded-full bg-blue-500/20 text-xs font-semibold text-blue-300">{user?.firstName?.[0] ?? "A"}</span></button></div></header><div className="p-4 sm:p-6 lg:p-8">{children}</div></main>
    </div>
  );
}

export function SectionHeading({ eyebrow, title, description, action }: { eyebrow: string; title: string; description: string; action?: ReactNode }) {
  return <div className="mb-7 flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><div className="mb-2 flex items-center gap-2 text-[10px] font-mono uppercase tracking-[0.2em] text-blue-400" data-testid={`eyebrow-${eyebrow.toLowerCase().replaceAll(" ", "-")}`}><span className="h-1.5 w-1.5 rounded-full bg-blue-400" />{eyebrow}</div><h2 className="text-2xl font-semibold tracking-tight text-slate-50 sm:text-3xl" data-testid={`heading-${title.toLowerCase().replaceAll(" ", "-")}`}>{title}</h2><p className="mt-2 max-w-2xl text-sm text-slate-400" data-testid={`description-${title.toLowerCase().replaceAll(" ", "-")}`}>{description}</p></div>{action}</div>;
}