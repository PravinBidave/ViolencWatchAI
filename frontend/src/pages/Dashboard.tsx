import { useQuery } from "@tanstack/react-query";
import { Activity, AlertTriangle, Camera, CheckCircle2, Clock3, Minus, Radio, ShieldAlert, TrendingDown, TrendingUp } from "lucide-react";
import { AreaChart, Area, ResponsiveContainer, Tooltip, XAxis, YAxis } from "@/lib/recharts";
import { apiGet } from "@/lib/api";
import type { AnalyticsData, Camera as CameraType, DashboardStats, Incident } from "@/lib/types";
import { AppShell, SectionHeading } from "@/components/AppShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Link } from "react-router-dom";
import { useAIStatus } from "@/lib/useAIStatus";
import { SourceBadge } from "@/components/ModeBadge";

const statConfig = [
  { key: "total_cameras", label: "Total cameras", icon: Camera, color: "text-blue-300", iconBg: "bg-blue-500/15" },
  { key: "active_cameras", label: "Active now", icon: Radio, color: "text-emerald-300", iconBg: "bg-emerald-500/15" },
  { key: "potential_violence_alerts", label: "Violence alerts", icon: ShieldAlert, color: "text-red-300", iconBg: "bg-red-500/15" },
  { key: "resolved_incidents", label: "Resolved incidents", icon: CheckCircle2, color: "text-amber-300", iconBg: "bg-amber-500/15" },
] as const;

interface Trend { text: string; direction: "up" | "down" | "flat"; tone: "good" | "bad" | "neutral" }

// Last 7 days vs the 7 days before; for violence, "up" is bad.
function weekChange(current: number, previous: number, upIsBad: boolean): Trend {
  if (previous === 0) {
    return current === 0
      ? { text: "none in 7 days", direction: "flat", tone: "neutral" }
      : { text: `${current} new in 7 days`, direction: "up", tone: upIsBad ? "bad" : "good" };
  }
  const change = Math.round(((current - previous) / previous) * 100);
  if (change === 0) return { text: "flat vs prior 7d", direction: "flat", tone: "neutral" };
  return { text: `${change > 0 ? "+" : ""}${change}% vs prior 7d`, direction: change > 0 ? "up" : "down", tone: (change > 0) === upIsBad ? "bad" : "good" };
}

function trendFor(key: (typeof statConfig)[number]["key"], s: DashboardStats | undefined): Trend | null {
  if (!s) return null;
  switch (key) {
    case "total_cameras":
      return s.cameras_added_7d > 0 ? { text: `+${s.cameras_added_7d} added in 7d`, direction: "up", tone: "neutral" } : { text: "no change in 7d", direction: "flat", tone: "neutral" };
    case "active_cameras":
      return { text: `${s.active_cameras}/${s.total_cameras} online`, direction: "flat", tone: s.active_cameras > 0 ? "good" : "neutral" };
    case "potential_violence_alerts":
      return weekChange(s.violence_last_7d, s.violence_prev_7d, true);
    case "resolved_incidents":
      return s.total_incidents > 0
        ? { text: `${Math.round((s.resolved_incidents / s.total_incidents) * 100)}% resolution rate`, direction: "flat", tone: "neutral" }
        : { text: "no incidents yet", direction: "flat", tone: "neutral" };
  }
}

const toneClass = { good: "text-emerald-400", bad: "text-red-400", neutral: "text-slate-500" } as const;

function StatCard({ label, value, icon: Icon, color, iconBg, trend }: { label: string; value: number | undefined; icon: typeof Camera; color: string; iconBg: string; trend: Trend | null }) {
  const slug = label.toLowerCase().replaceAll(" ", "-");
  const TrendIcon = trend?.direction === "up" ? TrendingUp : trend?.direction === "down" ? TrendingDown : Minus;
  return <div className="rounded-xl border border-white/10 bg-[#1E293B] p-5 shadow-lg shadow-black/10 transition-colors duration-200 hover:border-white/20" data-testid={`stat-card-${slug}`}><div className="flex items-start justify-between gap-2"><span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${iconBg} ${color}`}><Icon className="h-4 w-4" /></span>{trend && <span className={`flex items-center gap-1 text-right font-mono text-[10px] ${toneClass[trend.tone]}`} data-testid={`stat-trend-${slug}`}><TrendIcon className="h-3 w-3 shrink-0" />{trend.text}</span>}</div><div className="mt-5 text-3xl font-semibold tracking-tight text-white" data-testid={`stat-value-${slug}`}>{value ?? "—"}</div><div className="mt-1 text-xs text-slate-400" data-testid={`stat-label-${slug}`}>{label}</div></div>;
}

function greeting(): string {
  const hour = new Date().getHours();
  return hour < 5 ? "Good evening, operator" : hour < 12 ? "Good morning, operator" : hour < 18 ? "Good afternoon, operator" : "Good evening, operator";
}

export default function Dashboard() {
  const stats = useQuery({ queryKey: ["dashboard"], queryFn: () => apiGet<DashboardStats>("/dashboard"), retry: false });
  const cameras = useQuery({ queryKey: ["cameras"], queryFn: () => apiGet<CameraType[]>("/cameras"), retry: false });
  const incidents = useQuery({ queryKey: ["incidents", "recent"], queryFn: () => apiGet<Incident[]>("/incidents"), retry: false });
  const analytics = useQuery({ queryKey: ["analytics"], queryFn: () => apiGet<AnalyticsData>("/analytics"), retry: false });
  const aiStatus = useAIStatus();
  const chartData = analytics.data?.daily ?? [];
  const weekTotal = chartData.reduce((sum, point) => sum + point.incidents, 0);
  const weekTrend = stats.data ? weekChange(stats.data.incidents_last_7d, stats.data.incidents_prev_7d, true) : null;
  return <AppShell><SectionHeading eyebrow="Command center" title={greeting()} description="Monitor the network, triage anomalies, and keep human review in the loop." action={<Link to="/monitoring" data-testid="dashboard-open-monitoring-link"><Button className="gap-2 bg-blue-500 text-white hover:bg-blue-600"><Activity className="h-4 w-4" />Open live feed</Button></Link>} />{aiStatus.data?.mode === "model" ? (
    <div className="mb-6 flex flex-wrap items-center gap-3 rounded-xl border border-emerald-400/20 bg-emerald-400/[0.05] px-4 py-3" data-testid="dashboard-model-notice"><div className="flex h-7 w-7 items-center justify-center rounded-full bg-emerald-400/15 text-emerald-300"><CpuIcon /></div><div><p className="text-xs font-medium text-emerald-100" data-testid="dashboard-model-title">Trained CNN+LSTM model active · {aiStatus.data.dataset}</p><p className="mt-0.5 text-[11px] text-emerald-200/60" data-testid="dashboard-model-copy">Live frames are classified by the model. Every alert still requires human review.</p></div></div>
  ) : (
    <div className="mb-6 flex flex-wrap items-center gap-3 rounded-xl border border-amber-400/20 bg-amber-400/[0.06] px-4 py-3" data-testid="dashboard-demo-notice"><div className="flex h-7 w-7 items-center justify-center rounded-full bg-amber-400/15 text-amber-300"><CpuIcon /></div><div><p className="text-xs font-medium text-amber-100" data-testid="dashboard-demo-title">DEMO MODE - no trained model loaded</p><p className="mt-0.5 text-[11px] text-amber-200/60" data-testid="dashboard-demo-copy">Live webcam frames are not classified. Only explicit demo simulations create (DEMO-tagged) alerts. Upload trained weights in Settings.</p></div></div>
  )}<div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">{statConfig.map(({ key, ...config }) => <StatCard key={key} {...config} value={stats.data?.[key]} trend={trendFor(key, stats.data)} />)}</div><div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-12"><div className="rounded-xl border border-white/10 bg-[#1E293B] p-5 xl:col-span-8"><div className="mb-5 flex items-start justify-between"><div><p className="text-sm font-medium text-slate-100" data-testid="dashboard-incident-trend-title">Incident activity</p><p className="mt-1 text-xs text-slate-500" data-testid="dashboard-incident-trend-description"><span className="text-slate-300" data-testid="dashboard-week-total">{weekTotal} incident{weekTotal === 1 ? "" : "s"}</span> in the last 7 days{weekTrend && <span className={`ml-2 font-mono text-[10px] ${toneClass[weekTrend.tone]}`} data-testid="dashboard-week-trend">{weekTrend.text}</span>}</p></div><Badge variant="outline" className="border-blue-400/20 text-blue-300" data-testid="dashboard-trend-badge">LIVE WINDOW</Badge></div><div className="relative h-64" data-testid="dashboard-incident-chart">{analytics.isError && <div className="absolute inset-0 z-10 flex items-center justify-center text-xs text-red-300" data-testid="dashboard-chart-error">Could not load incident activity.</div>}{analytics.isSuccess && weekTotal === 0 && <div className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center text-xs text-slate-500" data-testid="dashboard-chart-empty">No incidents in the last 7 days</div>}<ResponsiveContainer width="100%" height="100%"><AreaChart data={chartData}><defs><linearGradient id="incidentFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#3B82F6" stopOpacity={0.35} /><stop offset="100%" stopColor="#3B82F6" stopOpacity={0} /></linearGradient><linearGradient id="violenceFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#EF4444" stopOpacity={0.3} /><stop offset="100%" stopColor="#EF4444" stopOpacity={0} /></linearGradient></defs><XAxis dataKey="label" axisLine={false} tickLine={false} tick={{ fill: "#64748B", fontSize: 11 }} /><YAxis allowDecimals={false} axisLine={false} tickLine={false} width={28} tick={{ fill: "#64748B", fontSize: 11 }} /><Tooltip contentStyle={{ background: "#111827", border: "1px solid rgba(255,255,255,.1)", borderRadius: 8, color: "#F8FAFC" }} /><Area type="monotone" name="All incidents" dataKey="incidents" stroke="#3B82F6" fill="url(#incidentFill)" strokeWidth={2} /><Area type="monotone" name="Violence" dataKey="violence" stroke="#EF4444" fill="url(#violenceFill)" strokeWidth={2} /></AreaChart></ResponsiveContainer></div></div><div className="rounded-xl border border-white/10 bg-[#1E293B] p-5 xl:col-span-4"><div className="mb-5 flex items-start justify-between"><div><p className="text-sm font-medium text-slate-100" data-testid="dashboard-camera-health-title">Camera health</p><p className="mt-1 text-xs text-slate-500" data-testid="dashboard-camera-health-description">Connection status</p></div><Link to="/cameras" className="text-xs text-blue-400 hover:text-blue-300" data-testid="dashboard-manage-cameras-link">Manage</Link></div><div className="space-y-4">{(cameras.data ?? []).slice(0, 4).map((camera) => <div className="flex items-center justify-between" key={camera.id} data-testid={`dashboard-camera-${camera.id}`}><div className="flex min-w-0 items-center gap-3"><span className={`h-2 w-2 rounded-full ${camera.status === "active" ? "bg-emerald-400" : "bg-slate-600"}`} /><div className="min-w-0"><p className="truncate text-xs font-medium text-slate-200" data-testid={`dashboard-camera-name-${camera.id}`}>{camera.camera_name}</p><p className="truncate text-[11px] text-slate-500" data-testid={`dashboard-camera-location-${camera.id}`}>{camera.location}</p></div></div><span className="text-[10px] font-mono uppercase text-slate-500" data-testid={`dashboard-camera-status-${camera.id}`}>{camera.status}</span></div>)}{!cameras.data?.length && <p className="text-xs text-slate-500" data-testid="dashboard-camera-empty">Camera inventory will appear after connecting the feed.</p>}</div></div></div><div className="mt-6 rounded-xl border border-white/10 bg-[#1E293B] p-5"><div className="mb-5 flex items-center justify-between"><div><p className="text-sm font-medium text-slate-100" data-testid="dashboard-recent-title">Recent activity</p><p className="mt-1 text-xs text-slate-500" data-testid="dashboard-recent-description">Human-review queue from the latest detections</p></div><Link to="/incidents" className="text-xs text-blue-400 hover:text-blue-300" data-testid="dashboard-view-all-incidents-link">View all incidents</Link></div><div className="space-y-1">{(incidents.data ?? []).slice(0, 4).map((incident) => <div className="flex items-center gap-4 rounded-lg px-3 py-3 transition-colors hover:bg-white/[0.03]" key={incident.id} data-testid={`dashboard-incident-${incident.id}`}><span className={`flex h-8 w-8 items-center justify-center rounded-lg ${incident.activity === "Violence" ? "bg-red-500/15 text-red-300" : "bg-emerald-500/15 text-emerald-300"}`}><AlertTriangle className="h-4 w-4" /></span><div className="min-w-0 flex-1"><p className="text-xs font-medium text-slate-200" data-testid={`dashboard-incident-activity-${incident.id}`}>{incident.activity} detected on {incident.camera_name}</p><p className="mt-1 text-[11px] text-slate-500" data-testid={`dashboard-incident-meta-${incident.id}`}>{incident.incident_id} · {Math.round(incident.confidence * 100)}% confidence <SourceBadge source={incident.source} testId={`dashboard-incident-source-${incident.id}`} /></p></div><span className="hidden items-center gap-1 text-[10px] font-mono text-slate-500 sm:flex" data-testid={`dashboard-incident-time-${incident.id}`}><Clock3 className="h-3 w-3" />{new Date(incident.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span><Badge variant={incident.status === "resolved" ? "secondary" : "destructive"} data-testid={`dashboard-incident-status-${incident.id}`}>{incident.status}</Badge></div>)}{!incidents.data?.length && <div className="flex items-center gap-3 rounded-lg border border-dashed border-white/10 px-4 py-8 text-sm text-slate-500" data-testid="dashboard-activity-empty"><AlertTriangle className="h-4 w-4" />No incidents yet. Start the live feed to populate the review queue.</div>}</div></div></AppShell>;
}

function CpuIcon() { return <span className="font-mono text-[10px] font-bold">AI</span>; }