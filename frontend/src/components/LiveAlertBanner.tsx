import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Check, ExternalLink, Loader2, Siren, X } from "lucide-react";
import { useLiveAlerts } from "@/lib/liveAlerts";
import { SourceBadge } from "@/components/ModeBadge";
import { Button } from "@/components/ui/button";

// Fixed banner under the header showing the newest unacknowledged live alert.
export function LiveAlertBanner() {
  const { alerts, alarmCount, acknowledge, dismiss } = useLiveAlerts();
  const navigate = useNavigate();
  const [busy, setBusy] = useState<string | null>(null);
  const alert = alerts[0];
  if (!alert) return null;
  const demo = alert.source === "demo";

  return (
    <div className="pointer-events-none fixed inset-x-0 top-16 z-40 px-4 pt-3 sm:px-6 lg:left-64 lg:px-8" data-testid="live-alert-banner" data-alarm-count={alarmCount}>
      <div key={alert.incident_id} role="alert" aria-live="assertive"
        className="animate-alert-in pointer-events-auto flex flex-wrap items-center gap-3 rounded-xl border border-red-400/40 bg-[#2a0f14]/95 px-4 py-3 shadow-2xl shadow-red-950/50 backdrop-blur-md">
        <span className="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-red-500/20 text-red-300">
          <span className="absolute inset-0 animate-ping rounded-lg bg-red-500/25" />
          <Siren className="relative h-4 w-4" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-semibold text-red-50" data-testid="live-alert-title">
            {demo ? "DEMO alert - simulated violence signal" : "Potential violence detected"} · {alert.camera_name}
          </p>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 font-mono text-[11px] text-red-200/75" data-testid="live-alert-meta">
            <span data-testid="live-alert-incident-id">{alert.incident_id}</span>
            <span>{Math.round(alert.confidence * 100)}% · {alert.severity}</span>
            <span>{new Date(alert.timestamp).toLocaleTimeString()}</span>
            <SourceBadge source={alert.source} testId="live-alert-source" />
            <span className="text-red-200/50">human review required</span>
          </p>
        </div>
        {alerts.length > 1 && <span className="rounded-full bg-red-500/20 px-2 py-0.5 font-mono text-[10px] text-red-200" data-testid="live-alert-more-count">+{alerts.length - 1} more</span>}
        <div className="flex items-center gap-2">
          <Button size="sm" disabled={busy === alert.incident_id} onClick={async () => { setBusy(alert.incident_id); await acknowledge(alert); setBusy(null); }}
            className="gap-1.5 bg-red-500 text-white hover:bg-red-600" data-testid="live-alert-acknowledge-button">
            {busy === alert.incident_id ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Check className="h-3.5 w-3.5" />}Acknowledge
          </Button>
          <Button size="sm" variant="outline" onClick={() => navigate("/incidents")} className="gap-1.5 border-red-300/25 bg-transparent text-red-100 hover:bg-red-500/15 hover:text-white" data-testid="live-alert-view-button">
            <ExternalLink className="h-3.5 w-3.5" />View
          </Button>
          <button onClick={() => dismiss(alert.incident_id)} className="rounded-md p-1.5 text-red-200/60 transition-colors hover:bg-red-500/15 hover:text-white" aria-label="Dismiss alert banner" data-testid="live-alert-dismiss-button">
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );
}
