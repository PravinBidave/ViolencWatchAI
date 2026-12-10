import { BellRing, Mail, MonitorSmartphone, Volume2, VolumeX } from "lucide-react";
import { useLiveAlerts } from "@/lib/liveAlerts";
import { playAlarm } from "@/lib/alarm";
import { Button } from "@/components/ui/button";

const permissionCopy = {
  granted: "Allowed by this browser",
  default: "Not requested yet",
  denied: "Blocked in browser site settings",
  unsupported: "Not supported in this browser",
} as const;

export function AlertChannels() {
  const live = useLiveAlerts();
  const desktopState = live.desktopEnabled ? "on" : live.desktopPermission === "denied" ? "blocked" : live.desktopPermission === "unsupported" ? "unsupported" : "off";

  return (
    <section className="rounded-xl border border-white/10 bg-[#1E293B] p-5" data-testid="alert-channels">
      <div className="mb-5 flex items-center gap-3">
        <BellRing className="h-4 w-4 text-amber-300" />
        <div>
          <p className="text-sm font-medium text-slate-100" data-testid="settings-alert-title">Alert channels</p>
          <p className="text-xs text-slate-500" data-testid="settings-alert-description">How this browser announces new incidents (saved per device)</p>
        </div>
      </div>
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-white/10 bg-[#0B1120]/50 p-3">
          <div className="flex items-center gap-3">
            {live.muted ? <VolumeX className="h-4 w-4 text-slate-500" /> : <Volume2 className="h-4 w-4 text-emerald-300" />}
            <div>
              <p className="text-xs text-slate-200" data-testid="settings-sound-label">Banner + alarm sound</p>
              <p className="text-[11px] text-slate-500" data-testid="settings-sound-state">{live.muted ? "Banner only - sound muted" : "Banner with three-pulse alarm tone"}</p>
            </div>
          </div>
          <div className="flex gap-2">
            <Button size="sm" variant="ghost" onClick={() => playAlarm()} disabled={live.muted} className="text-slate-400 hover:bg-white/10 hover:text-white" data-testid="settings-sound-test-button">Test sound</Button>
            <Button size="sm" variant="outline" onClick={live.toggleMute} className="border-white/10 bg-transparent text-slate-300 hover:bg-white/10 hover:text-white" data-testid="settings-sound-toggle-button">{live.muted ? "Unmute" : "Mute"}</Button>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-white/10 bg-[#0B1120]/50 p-3" data-testid="settings-desktop-row" data-state={desktopState}>
          <div className="flex items-center gap-3">
            <MonitorSmartphone className={`h-4 w-4 ${live.desktopEnabled ? "text-emerald-300" : "text-slate-500"}`} />
            <div>
              <p className="text-xs text-slate-200" data-testid="settings-desktop-label">Desktop notifications</p>
              <p className="text-[11px] text-slate-500" data-testid="settings-desktop-state">
                {live.desktopEnabled ? "On - shown when this tab is in the background" : permissionCopy[live.desktopPermission]}
              </p>
            </div>
          </div>
          {live.desktopEnabled ? (
            <Button size="sm" variant="outline" onClick={live.disableDesktop} className="border-white/10 bg-transparent text-slate-300 hover:bg-white/10 hover:text-white" data-testid="settings-desktop-disable-button">Turn off</Button>
          ) : (
            <Button size="sm" onClick={() => void live.enableDesktop()} disabled={live.desktopPermission === "unsupported"} className="bg-blue-500 text-white hover:bg-blue-600" data-testid="settings-desktop-enable-button">
              {live.desktopPermission === "denied" ? "Try again" : "Enable"}
            </Button>
          )}
        </div>

        <div className="flex items-center justify-between gap-3 rounded-lg border border-dashed border-white/10 p-3 opacity-70">
          <div className="flex items-center gap-3">
            <Mail className="h-4 w-4 text-slate-600" />
            <div>
              <p className="text-xs text-slate-400" data-testid="settings-email-label">Email escalation</p>
              <p className="text-[11px] text-slate-600" data-testid="settings-email-state">Not available yet</p>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
